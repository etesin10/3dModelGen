@echo off
REM Procesa todo lo que haya en 01_entrada (imagenes y textos).
REM Opciones extra se pasan tal cual, p.ej.:  Procesar.cmd --llm claude   /   Procesar.cmd --motor hunyuan
title Pipeline3D
cd /d "%~dp0"
".venv\Scripts\python.exe" -u scripts\pipeline.py %*
echo.
pause
