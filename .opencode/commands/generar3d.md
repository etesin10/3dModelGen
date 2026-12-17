---
description: Genera un modelo 3D mid-poly para Unreal a partir de una imagen o una descripcion
---
Genera un modelo 3D con el pipeline de este proyecto (lee AGENTS.md).

Peticion del usuario: $ARGUMENTS

Pasos:
1. Si la peticion es una descripcion, guardala en `01_entrada/textos/<nombre_corto>.txt`.
   Si es una ruta de imagen, copiala a `01_entrada/imagenes/`.
   Si esta vacia, procesa lo que ya haya en `01_entrada`.
2. Ejecuta `.venv\Scripts\python.exe scripts\pipeline.py --archivo <archivo>` (o sin `--archivo` para todo).
3. Al terminar, lee `04_listo_unreal/<nombre>/informe.json` y resume en espanol: estado, triangulos,
   medidas en cm, reintentos y decisiones del agente, y la ruta del FBX.
