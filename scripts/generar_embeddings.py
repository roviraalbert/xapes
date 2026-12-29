import argparse
import io
import json
import os
import time
from typing import Any

import numpy as np
import requests
import torch
from PIL import Image, ImageOps
from supabase import create_client
from transformers import AutoImageProcessor, AutoModel

MODEL_NAME = "facebook/dinov2-small"
MODEL_TAG = "dinov2-vits14"
CROP_VERSION = "disc-v1"


def load_checkpoint(path: str) -> int:
    if not path or not os.path.exists(path):
        return 0
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return int(data.get("last_id", 0))


def save_checkpoint(path: str, last_id: int, processed: int) -> None:
    if not path:
        return
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"last_id": last_id, "processed": processed, "updated_at": int(time.time())}, f)
    os.replace(tmp, path)


def crop_disc_center(img: Image.Image, out_size: int = 224) -> Image.Image:
    """Retall circular interior (92%) per reduir faldilla metàl·lica i vores fosques."""
    img = ImageOps.exif_transpose(img).convert("RGB")
    w, h = img.size
    side = min(w, h)
    left = (w - side) // 2
    top = (h - side) // 2
    sq = img.crop((left, top, left + side, top + side)).resize((out_size, out_size), Image.Resampling.BICUBIC)

    arr = np.asarray(sq, dtype=np.float32)
    yy, xx = np.ogrid[:out_size, :out_size]
    center = out_size / 2.0
    radius = center * 0.92
    mask = (xx - center) ** 2 + (yy - center) ** 2 <= radius ** 2

    mean_color = arr[mask].mean(axis=0) if np.any(mask) else np.array([128.0, 128.0, 128.0], dtype=np.float32)
    out = np.broadcast_to(mean_color, arr.shape).copy()
    out[mask] = arr[mask]
    return Image.fromarray(out.astype(np.uint8), mode="RGB")


def download_image(url: str, timeout: float = 8.0, retries: int = 2) -> Image.Image | None:
    headers = {"User-Agent": "XapesCavaIndexer/1.0"}
    for attempt in range(retries + 1):
        try:
            resp = requests.get(url, timeout=timeout, headers=headers)
            if resp.status_code != 200 or not resp.content:
                continue
            return Image.open(io.BytesIO(resp.content))
        except Exception:
            if attempt == retries:
                return None
            time.sleep(0.5 * (attempt + 1))
    return None


def flush_upsert(sb: Any, rows: list[dict[str, Any]], chunk_size: int = 50) -> None:
    for i in range(0, len(rows), chunk_size):
        batch = rows[i : i + chunk_size]
        sb.table("xapes_embeddings").upsert(batch, on_conflict="xapa_id").execute()


def main() -> None:
    parser = argparse.ArgumentParser(description="Genera embeddings visuals per lots amb represa.")
    parser.add_argument("--batch-size", type=int, default=64)
    parser.add_argument("--max-items", type=int, default=1500)
    parser.add_argument("--max-seconds", type=int, default=900)
    parser.add_argument("--checkpoint", type=str, default=".cache/embeddings_checkpoint.json")
    parser.add_argument("--start-after-id", type=int, default=None)
    args = parser.parse_args()

    url = os.environ["SUPABASE_URL"]
    key = os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    sb = create_client(url, key)

    device = "cuda" if torch.cuda.is_available() else "cpu"
    processor = AutoImageProcessor.from_pretrained(MODEL_NAME)
    model = AutoModel.from_pretrained(MODEL_NAME).to(device).eval()

    last_id = args.start_after_id if args.start_after_id is not None else load_checkpoint(args.checkpoint)
    t0 = time.monotonic()
    processed = 0
    pending_rows: list[dict[str, Any]] = []

    while processed < args.max_items:
        if (time.monotonic() - t0) >= args.max_seconds:
            print(f"[STOP] Límit de temps assolit a last_id={last_id}", flush=True)
            break

        res = (
            sb.table("xapes")
            .select("id,imatge_url")
            .gt("id", last_id)
            .not_.is_("imatge_url", "null")
            .order("id")
            .limit(args.batch_size)
            .execute()
        )
        items = res.data or []
        if not items:
            print("[DONE] No queden més plaques pendents.", flush=True)
            break

        imgs: list[Image.Image] = []
        valid_items: list[dict[str, Any]] = []

        for row in items:
            xapa_id = int(row["id"])
            img_url = (row.get("imatge_url") or "").strip()
            last_id = xapa_id
            if not img_url:
                continue
            img = download_image(img_url)
            if img is None:
                continue
            imgs.append(crop_disc_center(img))
            valid_items.append({"id": xapa_id, "imatge_url": img_url})

        if imgs:
            inputs = processor(images=imgs, return_tensors="pt").to(device)
            with torch.inference_mode():
                outputs = model(**inputs)
                emb = outputs.last_hidden_state[:, 0]
                emb = torch.nn.functional.normalize(emb, p=2, dim=-1).cpu().numpy()

            for meta, vec in zip(valid_items, emb):
                pending_rows.append(
                    {
                        "xapa_id": meta["id"],
                        "model": MODEL_TAG,
                        "crop_version": CROP_VERSION,
                        "imatge_url": meta["imatge_url"],
                        "embedding": [round(float(x), 6) for x in vec.tolist()],
                    }
                )
                processed += 1

        if len(pending_rows) >= 50:
            flush_upsert(sb, pending_rows, chunk_size=50)
            pending_rows.clear()
            save_checkpoint(args.checkpoint, last_id, processed)
            print(f"[PROGRESS] processades={processed} last_id={last_id}", flush=True)

    if pending_rows:
        flush_upsert(sb, pending_rows, chunk_size=50)
        save_checkpoint(args.checkpoint, last_id, processed)

    print(f"[SUMMARY] total_processades={processed} last_id={last_id}", flush=True)


if __name__ == "__main__":
    main()
