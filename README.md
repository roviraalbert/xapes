Scripts:
- JAVASCRIPT:
  
- JAVASCRIPT + SQL:
  - [Extreure info de totes les xapes visibles de la pàgina:](scripts/codi_totes.txt) Extreu URLs d'enllaç i d'imatge juntament amb el seu codi de totes les xapes que es veuen per pantalla i crea la sentència SQL per inserir-ho (només s'insereix la infomació dels codis ja creats a la DB).
  - [Extreure la info dels codis incorporats a l'script:](scripts/codi_xapaaxapa.txt) Extreu URLs d'enllaç i d'imatge dels codis introduïts al script i crea la sentència SQL per inserir-ho (només s'insereix la infomació dels codis ja creats a la DB).
  - [Extreure dades i crear xapes de marca ja creada i NO actualitzar aquelles que ja existeixen a la DB:](scripts/codi_extreureicrearxapesdemarcajacreada.txt)
  - [Extreure dades i crear xapes de marca ja creada i SÍ actualitzar aquelles que ja existeixen a la DB:](scripts/codi_extreureicrearxapesdemarcajacreadaONCONFLICTDOUPDATE.txt)

- SQL:
  - [Crear xapes de marca ja creada:](scripts/codi_crearxapesdemarcajacreada.txt) Insereix noves xapes d'una marca que ja existeixi (INPUTS: 'CODI XAPA', 'IMATGE_URL', 'URL_EXTERNA', 'NOM MARCA').
  - [Fer backup de la DB:](scripts/FerBackup) Fa un backup de les diferents taules de la base de dades.
  - [Actualitzar URLs d'un codi concret:](scripts/UpdateUrl) Actualitza les URLs d'enllaç i d'imatge d'un codi concret que ja existeixi (INPUTS: 'CODI XAPA', 'IMATGE_URL', 'URL_EXTERNA').

Altres:
- [Backup:](backup_DB.json) Última versió de backup de la DB.
