import io
import os
import time
import numpy as np
import requests
from PIL import Image
from supabase import create_client

SUPABASE_URL = os.environ["SUPABASE_URL"]
SUPABASE_SERVICE_KEY = os.environ["SUPABASE_SERVICE_ROLE_KEY"]
LIMIT = int(os.environ.get("LIMIT", "2000"))
PAGE_SIZE = 1000

sb = create_client(SUPABASE_URL, SUPABASE_SERVICE_KEY)


def fetch_all(table: str, select_cols: str, not_null_col: str | None = None):
    rows = []
    start = 0
    while True:
        q = sb.table(table).select(select_cols)
        if not_null_col:
            q = q.not_.is_(not_null_col, "null")
        res = q.range(start, start + PAGE_SIZE - 1).execute()
        chunk = res.data or []
        rows.extend(chunk)
        if len(chunk) < PAGE_SIZE:
            break
        start += PAGE_SIZE
    return rows


def calcular_fitxa_visual_pil(img: Image.Image) -> dict:
    img = img.convert("RGBA")
    sw, sh = img.size
    size = 64
    crop = min(sw, sh) * 0.86
    sx = (sw - crop) / 2.0
    sy = (sh - crop) / 2.0

    cropped = img.crop((
        max(0, int(round(sx))),
        max(0, int(round(sy))),
        min(sw, int(round(sx + crop))),
        min(sh, int(round(sy + crop))),
    ))
    canvas = cropped.resize((size, size), Image.Resampling.BILINEAR)

    arr = np.asarray(canvas, dtype=np.float32)
    alpha = arr[:, :, 3]
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]

    mask = alpha >= 20
    hist = np.zeros(27, dtype=np.float64)
    gris = np.full((size, size), 128.0, dtype=np.float32)

    if np.any(mask):
        br = np.minimum(2, (r[mask] // 86).astype(np.int32))
        bg = np.minimum(2, (g[mask] // 86).astype(np.int32))
        bb = np.minimum(2, (b[mask] // 86).astype(np.int32))
        idx = br * 9 + bg * 3 + bb
        hist = (np.bincount(idx, minlength=27) / float(mask.sum())).round(6)
        gris[mask] = 0.299 * r[mask] + 0.587 * g[mask] + 0.114 * b[mask]

    grid = []
    step = size // 8
    for gy in range(8):
        for gx in range(8):
            bloque = gris[gy * step:(gy + 1) * step, gx * step:(gx + 1) * step]
            grid.append(round(float(bloque.mean()) / 255.0, 6))

    return {"hist": hist.tolist(), "grid": grid}


def descarregar_imatge(url: str, intents: int = 3) -> Image.Image:
    headers = {"User-Agent": "XapesCavaIndexer/1.0"}
    last_err = None
    for i in range(intents):
        try:
            resp = requests.get(url, timeout=15, headers=headers)
            resp.raise_for_status()
            return Image.open(io.BytesIO(resp.content))
        except Exception as exc:
            last_err = exc
            time.sleep(1.5 * (i + 1))
    raise last_err


def obtenir_pendents(limit: int):
    xapes = fetch_all("xapes", "id,imatge_url,updated_at", not_null_col="imatge_url")
    fitxes = fetch_all("xapes_fitxes_visuals", "xapa_id,updated_at,imatge_url_processada")
    mapa_fitxes = {f["xapa_id"]: f for f in fitxes}

    pendents = []
    for x in xapes:
        f = mapa_fitxes.get(x["id"])
        if (
            not f
            or f.get("imatge_url_processada") != x["imatge_url"]
            or (x.get("updated_at") and f.get("updated_at") and x["updated_at"] > f["updated_at"])
        ):
            pendents.append(x)
            if len(pendents) >= limit:
                break
    return pendents


def main():
    pendents = obtenir_pendents(LIMIT)
    print(f"Pendents a processar: {len(pendents)} (limit={LIMIT})")
    lot = []
    ok = 0
    errors = 0

    for x in pendents:
        url = x["imatge_url"]
        try:
            img = descarregar_imatge(url)
            fitxa = calcular_fitxa_visual_pil(img)
            lot.append({
                "xapa_id": x["id"],
                "hist": fitxa["hist"],
                "grid": fitxa["grid"],
                "imatge_url_processada": url,
            })
            ok += 1
        except Exception as exc:
            errors += 1
            print(f"Error xapa {x['id']} ({url}): {exc}")

        if len(lot) >= 100:
            sb.table("xapes_fitxes_visuals").upsert(lot, on_conflict="xapa_id").execute()
            lot = []

    if lot:
        sb.table("xapes_fitxes_visuals").upsert(lot, on_conflict="xapa_id").execute()

    print(f"Finalitzat. OK={ok}, Errors={errors}")


if __name__ == "__main__":
    main()
