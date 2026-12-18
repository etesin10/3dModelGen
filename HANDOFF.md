# HANDOFF: Pipeline3D (para continuar con otra IA)

> Ultima actualizacion: 2026-12-17. Lee tambien `README.md` (uso) y `AGENTS.md` (reglas para agentes).
> Usuario: Ernesto (responder en espanol). Es una **demo para una entrevista de trabajo**: la idea es
> lucir el uso de un agente (LangGraph) con revisiones de calidad y reintentos autonomos.

## 1. Objetivo
Carpeta en el escritorio con un flujo completo:
**imagen o texto** -> **referencia pulida** -> **modelo 3D** (ComfyUI) -> **mid-poly limpio para Unreal**.
Debe funcionar con o sin IA de pago: el "cerebro" se elige entre Claude API, LM Studio local o ninguno (reglas).
Se puede lanzar con doble clic (`Procesar.cmd`), desde OpenCode (`/generar3d`) o desde cualquier agente.

## 2. Decisiones tomadas (con el usuario)
- **Textura: TRELLIS.2 nativo de ComfyUI** (forma + PBR). El texturizado de Hunyuan3D 2.1 ("Paint")
  **no funciona en AMD**: falla con `No module named 'custom_rasterizer'` (es solo CUDA). Hunyuan queda como
  motor alternativo de solo forma (`--motor hunyuan`), y es el plan B automatico si TRELLIS da error.
- **BiRefNet** para quitar fondo antes del 3D.
- **Mid-poly 15k-30k triangulos** (objetivo 25k), altura por defecto 100 cm (`config.yaml`).
- **Sin RAG**: no aporta en un flujo fijo.
- **LangGraph** si (lo pidio el usuario): grafo con nodos de revision y reintentos.
- **LLM intercambiable**: `llm.proveedor` en `config.yaml` o `--llm claude|lmstudio|ninguno`.
  Claude usa el SDK oficial `anthropic` (modelo `claude-opus-5-5`, credenciales por `ant auth login`
  o `ANTHROPIC_API_KEY`). LM Studio usa `google/gemma-4-e4b` (texto y vision): los modelos grandes no
  cargan porque `qwen/qwen3-coder-next` (48 GB) ya ocupa memoria y el usuario lo quiere cargado.
  Si el LLM falla, el pipeline sigue con reglas fijas (`scripts/checks.py`).

## 3. Equipo y rutas clave
- PC EVO-X3: Ryzen AI Max+ 395, Radeon 8060S (memoria unificada), Windows 11. Python 3.12 en PATH.
- **ComfyUI** (instalacion de Comfy Desktop, ROCm): `C:\Users\ETE\AppData\Local\Comfy-Desktop\ComfyUI-Installs\ETEComfyUI`
  - Python: `ComfyUI\.venv\Scripts\python.exe`. Arranque sin ventana: `Pipeline3D\Iniciar-ComfyUI.cmd` (puerto 8188).
  - Modelos/entrada/salida compartidos: `C:\Users\ETE\AppData\Local\Comfy-Desktop\ComfyUI-Shared\{models,input,output}`.
- **Blender 5.2**: `C:\Program Files\Blender Foundation\Blender 5.2\blender.exe` (addon MCP en puerto 9876, opcional).
- **Unreal 5.8**: `C:\Program Files\Epic Games\UE_5.8\`.
- **LM Studio**: http://127.0.0.1:1234 (CLI `C:\Users\ETE\.lmstudio\bin\lms.exe`).
- **OpenCode 2.0.11**: config global `C:\Users\ETE\.config\opencode\opencode.json` (MCP `blender` ya configurado).
- **Pipeline**: `C:\Users\ETE\Desktop\Pipeline3D` con su propio venv `.venv` (langgraph, anthropic, trimesh, scipy, networkx, pillow, pyyaml, requests).

## 4. Modelos (en ComfyUI-Shared\models)
Ya estaban: `diffusion_models/flux-2-klein-4b-fp8`, `text_encoders/qwen_3_4b`, `vae/flux2-vae`,
`checkpoints/hunyuan_3d_v2.1`. Descargados el 2026-12-17 (`scripts/descargar_modelos.py`, rehace lo que falte):
`diffusion_models/trellis_2_int8_convrot` (5.25 GB), `vae/trellis_2_shape_vae_bf16`, `vae/trellis_2_texture_vae_bf16`,
`clip_vision/dino_v3_L_naf_fp32`, `background_removal/birefnet`.
Nota: HuggingFace limita cada conexion a ~1 MB/s; el script usa 16 conexiones en paralelo.

## 5. Como funciona (scripts/)
- `pipeline.py`: grafo LangGraph. Nodos: preparar -> mejorar_prompt (solo texto) -> generar_referencia ->
  revisar_referencia -> generar_3d -> revisar_3d -> limpiar_blender -> revisar_final -> finalizar.
  Decisiones: reintentar referencia (ajusta prompt + semilla), reintentar 3D (otra semilla), cambiar a Hunyuan
  si TRELLIS falla por error, volver a la referencia si el LLM ve que el 3D no se parece. Todo queda en
  `04_listo_unreal/<nombre>/informe.json -> historial`. `--grafo` guarda el diagrama en `docs/grafo.md`.
- `workflows.py`: workflows de ComfyUI en formato API generados en codigo. El de TRELLIS replica la
  plantilla oficial `3d_pixal3d_trellis2_image_to_model` (rama TRELLIS.2) pero con decimado a mid-poly.
  Ojo: las entradas "dynamic combo" van planas con punto (`"sign_mode": "solid", "sign_mode.fill": 20`).
- `comfy_client.py`: subir imagen, encolar, esperar historial, recoger salidas, liberar VRAM (`/free`).
- `brain.py`: Claude / LM Studio / ninguno. `checks.py`: reglas de imagen y malla.
- `blender_cleanup.py`: une piezas, limpia, decimate de seguridad (con voxel-remesh si la malla es no-manifold
  y sin UVs), UV smart project si no hay UVs, escala a cm, pivote en base, exporta FBX + GLB + texturas, render.

## 6. Estado actual (2026-12-17, tarde)
- [x] Auditoria, carpeta, venv, config, launchers, AGENTS.md, README, comando OpenCode `.opencode/commands/generar3d.md`.
- [x] Modelos TRELLIS.2/BiRefNet descargados y verificados.
- [x] **Prueba de punta a punta OK** con `cofre_tesoro.txt`: FLUX (~30 s) -> revision LM Studio OK -> TRELLIS.2 en AMD
      (**~21 min**, 25k tris, PBR, 1 pieza estanca) -> Blender (FBX/GLB, texturas BaseColor/MetalRough/Normal, 107x117x100 cm)
      -> revision final OK. Resultado en `04_listo_unreal/cofre_tesoro/`.
- [x] Modo imagen (FLUX edit con ReferenceLatent) probado: 43 s.
- [x] Cerebro `lmstudio` y `ninguno` probados. `claude` escrito pero **sin probar** (faltan credenciales del usuario).
- Problemas encontrados y resueltos:
  - "paging file is too small" al cargar TRELLIS: LM Studio tenia `qwen3-coder-next` (48 GB). Ahora `scripts/memoria.py`
    descarga LM Studio antes del 3D y lo recarga al terminar (`memoria:` en config.yaml). Si se mata el proceso a mano
    no se restaura: `lms load qwen/qwen3-coder-next -c 262144 -y`.
  - El chequeo de "piezas" contaba islas UV como piezas: ahora suelda vertices por posicion antes de contar.
  - Mallas no-manifold de Hunyuan no se dejan decimar en Blender: voxel remesh + decimate si no hay UVs.
- [x] Imagen de punta a punta OK (denver.png): FLUX pulio el dibujo a figura 3D, TRELLIS **5.4 min** con LM Studio
      descargado (antes 21 min con memoria llena), 25k tris, 1 pieza. Salida tambien en `.blend` (doble clic).
  - ComfyUI se caia al cargar FLUX con qwen3-coder-next cargado (RAM libre 1.7 GB): ahora se libera LM Studio antes de
    CUALQUIER paso de ComfyUI, ComfyUI se reinicia solo si se cae y el trabajo se reenvia. Log en `logs/comfyui.log`.
- Pendiente / ideas:
  - [ ] Probar `--llm claude` (`ant auth login` o ANTHROPIC_API_KEY).
  - [ ] Acelerar TRELLIS: `trellis.resolucion_forma` 1024 -> 768/512, o menos pasos.
  - [ ] Opcional: importacion automatica a un proyecto Unreal (UnrealEditor-Cmd + Python) para la demo.
  - [ ] Opcional: incluir la descripcion `.txt` lateral de una imagen en el prompt de edicion de FLUX.
- Retomar desde una malla ya hecha (sin regenerar): `pipeline.py --archivo X.txt --malla 03_malla_bruta/X.glb --referencia 02_referencia/X/ref_1.png`.
- Acabado hard-surface (2026-12-17 noche): antes la malla salia "plastilina" por smooth_iters=20 en RemeshMesh, decimado midpoint y Blender perdiendo las normales partidas al fusionar vertices. Ahora: TRELLIS upsample 1536, RemeshMesh solid con QEF, 2 pasadas de suavizado, project_back 0.5, resolucion 1024; DecimateMesh QEM con peso en aristas; Blender aplica suavizado por angulo (35) + Weighted Normal. Comparativa en docs/antes_despues_hardsurface.png. Coste: el 3D pasa de ~5 a ~15 min (bajar trellis.resolucion_forma a 1024 si hace falta velocidad).

## 7. Repositorio y VS Code
- Repo: https://github.com/etesin10/3dModelGen (rama `main`). La carpeta `Desktop\Pipeline3D` ES el clon.
  `.gitignore` deja fuera `.venv`, modelos, entradas/salidas y logs.
- VS Code: `.vscode/tasks.json` (Ctrl+Shift+B procesa todo; "Run Task" para archivo abierto, vigilar, ComfyUI),
  `launch.json` (F5 depura `pipeline.py` con el venv), `settings.json` (interprete `.venv`).

- Hay dos clones del mismo repo y los dos funcionan: `Desktop\Pipeline3D` y `Desktop\SC\3dModelGen` (cada uno con su `.venv`; modelos y ComfyUI son compartidos por rutas absolutas en config.yaml). Sincronizar con git pull/push.
- Todas las tareas y los .cmd pasan por `scripts\py.cmd`, que crea `.venv` e instala requirements.txt si falta (clon nuevo). Tarea "Pipeline3D: instalar entorno (.venv)" para hacerlo a mano; F5 la usa como preLaunchTask.

## 8. Comandos utiles
```
cd C:\Users\ETE\Desktop\Pipeline3D
.venv\Scripts\python.exe scripts\pipeline.py --archivo cofre_tesoro.txt
.venv\Scripts\python.exe scripts\pipeline.py --llm ninguno --motor hunyuan
.venv\Scripts\python.exe scripts\descargar_modelos.py --comprobar
Iniciar-ComfyUI.cmd
```
Logs: `logs\pipeline_AAAAMMDD.log`, `logs\blender_<nombre>.log`.
