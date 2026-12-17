# Pipeline3D

De una **imagen** o una **descripcion** a un modelo 3D **mid-poly con texturas PBR, listo para Unreal**.
Todo en local (AMD Radeon 8060S + ROCm). Un agente LangGraph revisa la calidad en cada etapa y
reintenta por su cuenta. El "cerebro" del agente se elige: **Claude**, **LM Studio** (local) o **ninguno** (reglas fijas).

## Uso rapido
1. Deja una imagen en `01_entrada\imagenes\` o un `.txt` con la descripcion en `01_entrada\textos\`.
2. Doble clic en **`Procesar.cmd`** (o `Vigilar-Carpeta.cmd` para que procese solo lo que vayas dejando).
3. Recoge el resultado en `04_listo_unreal\<nombre>\`: `SM_<nombre>.fbx` + `texturas\` (o el `.glb`, que Unreal 5.8 importa con materiales).

Cambiar cerebro o motor sin tocar nada: `Procesar.cmd --llm claude`, `--llm ninguno`, `--motor hunyuan`.
Para Claude: `ant auth login` una vez (o define `ANTHROPIC_API_KEY`).

Desde OpenCode, abre esta carpeta y usa `/generar3d un barril de madera estilo fantasia`.

### Desde VS Code
Abre la carpeta en VS Code (`code .`):
- **Ctrl+Shift+B**: procesar todo `01_entrada`.
- **Ctrl+Shift+P > Run Task**: procesar el archivo abierto, elegir cerebro/motor, vigilar la carpeta, iniciar ComfyUI.
- **F5**: depurar `pipeline.py` con puntos de ruptura (por ejemplo dentro de un nodo del grafo).

### Instalacion en otro equipo
```
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe scripts\descargar_modelos.py
```
Ajusta las rutas de ComfyUI y Blender en `config.yaml` e `Iniciar-ComfyUI.cmd`.

## Arquitectura
```mermaid
graph TD
  E[01_entrada: imagen o texto] --> P[preparar]
  P -->|texto| M[mejorar_prompt - LLM]
  P -->|imagen| R
  M --> R[generar_referencia - FLUX.2 Klein]
  R --> RR{revisar_referencia - reglas + LLM vision}
  RR -->|mala: ajusta prompt/semilla| R
  RR -->|ok| G[generar_3d - TRELLIS.2 / Hunyuan3D en ComfyUI]
  G --> RG{revisar_3d - triangulos, piezas, textura}
  RG -->|mala: otra semilla / otro motor| G
  RG -->|ok| B[limpiar_blender - escala cm, pivote, FBX/GLB, render]
  B --> RF{revisar_final - LLM compara render vs referencia}
  RF -->|reintentar 3D| G
  RF -->|regenerar referencia| R
  RF -->|ok| F[finalizar - informe.json]
```

| Etapa | Herramienta | Detalle |
|---|---|---|
| Referencia | FLUX.2 Klein 4B (ComfyUI) | texto->imagen, o imagen->imagen pulida (fondo blanco, centrado) |
| Fondo | BiRefNet | recorte del objeto antes del 3D |
| 3D | TRELLIS.2 (por defecto) | forma + textura PBR (color, metal, rugosidad) + normal + AO |
| Mid-poly | ComfyUI Remesh + Decimate + Unwrap | ~25k triangulos, UVs, bake desde la malla densa |
| Unreal | Blender 5.2 sin interfaz | escala en cm, pivote en la base, FBX + GLB, render de control |
| Agente | LangGraph | revisiones con reglas + LLM, reintentos y plan B automaticos |

## Por que asi
- **Sin RAG**: el flujo es fijo y su conocimiento cabe en `config.yaml` + `AGENTS.md`.
- **LangGraph**: el grafo hace explicitas las decisiones (reintentar, cambiar de motor, aceptar con avisos);
  cada decision queda en `informe.json -> historial`.
- **El LLM nunca es imprescindible**: si Claude o LM Studio no responden, el agente sigue con reglas fijas.
- **Hunyuan3D 2.1** se mantiene como motor alternativo (solo forma): su texturizado necesita CUDA y no funciona en AMD.

## Archivos
- `config.yaml`: todo lo ajustable (triangulos, altura en cm, modelos, cerebro, reintentos).
- `scripts/pipeline.py`: grafo LangGraph y CLI.  `scripts/workflows.py`: workflows de ComfyUI.
- `scripts/brain.py`: Claude / LM Studio / ninguno.  `scripts/checks.py`: reglas de calidad.
- `scripts/blender_cleanup.py`: limpieza y exportacion.  `scripts/descargar_modelos.py`: modelos.
- `logs/`: registro de cada ejecucion.
