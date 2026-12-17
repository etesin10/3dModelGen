@echo off
REM Arranca ComfyUI (instalacion de Comfy Desktop) en modo servidor, sin ventana de la app.
REM El pipeline lo arranca solo si no esta activo. La salida se guarda en logs\comfyui.log.
title ComfyUI servidor (Pipeline3D) - no cierres esta ventana
set LOG=%~dp0logs\comfyui.log
if not exist "%~dp0logs" mkdir "%~dp0logs"
echo ==== %date% %time% arranque ==== >> "%LOG%"
cd /d "C:\Users\ETE\AppData\Local\Comfy-Desktop\ComfyUI-Installs\ETEComfyUI"
"ComfyUI\.venv\Scripts\python.exe" -s ComfyUI\main.py --listen 127.0.0.1 --port 8188 --disable-dynamic-vram --highvram ^
  --extra-model-paths-config "C:\Users\ETE\AppData\Roaming\Comfy Desktop\instance-model-paths\inst-1789501582605.yaml" ^
  --input-directory "C:\Users\ETE\AppData\Local\Comfy-Desktop\ComfyUI-Shared\input" ^
  --output-directory "C:\Users\ETE\AppData\Local\Comfy-Desktop\ComfyUI-Shared\output" >> "%LOG%" 2>&1
