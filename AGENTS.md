# Pipeline3D: instrucciones para agentes (OpenCode, Claude Code, etc.)

Este proyecto convierte una **imagen** o una **descripcion de texto** en un modelo 3D **mid-poly listo para Unreal**.
Responde al usuario en espanol.

## Como ejecutarlo (no reimplementes el pipeline: usa el script)

```
.venv\Scripts\python.exe scripts\pipeline.py                     # procesa todo 01_entrada
.venv\Scripts\python.exe scripts\pipeline.py --archivo cofre.txt  # un archivo
.venv\Scripts\python.exe scripts\pipeline.py --llm ninguno        # cerebro: claude | lmstudio | ninguno
.venv\Scripts\python.exe scripts\pipeline.py --motor hunyuan      # motor: trellis | hunyuan
```
Tarda varios minutos por modelo: ejecutalo en segundo plano y revisa `logs/` si hace falta.

## Carpetas
- `01_entrada/imagenes/` imagen de referencia (png/jpg). Opcional: `foo.txt` junto a `foo.png` con la descripcion.
- `01_entrada/textos/` un `.txt` por objeto con la descripcion.
- `02_referencia/<nombre>/` imagenes de referencia generadas (una por intento).
- `03_malla_bruta/` GLB tal como sale de ComfyUI.
- `04_listo_unreal/<nombre>/` `SM_<nombre>.fbx`, `SM_<nombre>.glb`, `texturas/`, `preview_<nombre>.png`, `informe.json`.
- `05_procesados/` entradas ya procesadas.

## Flujo (LangGraph, `scripts/pipeline.py`)
preparar -> (texto: mejorar_prompt) -> generar_referencia (FLUX.2 Klein) -> revisar_referencia
-> generar_3d (TRELLIS.2 o Hunyuan3D 2.1 en ComfyUI, con remesh+decimate+UV+bake) -> revisar_3d
-> limpiar_blender (Blender sin interfaz: escala cm, pivote, FBX/GLB) -> revisar_final -> finalizar.
Cada revision combina reglas fijas (`scripts/checks.py`) y, si hay, un LLM (`scripts/brain.py`).
Si algo falla, el grafo reintenta con otra semilla, ajusta el prompt o cambia de motor.

## Servicios
- ComfyUI en http://127.0.0.1:8188 (`Iniciar-ComfyUI.cmd`, el pipeline lo arranca si no esta).
- LM Studio en http://127.0.0.1:1234 (opcional).
- Blender 5.2 con el addon MCP en el puerto 9876 (opcional) para retoques manuales de un modelo
  en `04_listo_unreal` despues del pipeline. El pipeline NO necesita el MCP.

## Reglas
- Configuracion en `config.yaml`; no cambies rutas de modelos sin comprobar que existen.
- No borres nada de `04_listo_unreal` ni `05_procesados` sin preguntar.
- Para revisar un resultado, lee `04_listo_unreal/<nombre>/informe.json` y mira `preview_<nombre>.png`.
