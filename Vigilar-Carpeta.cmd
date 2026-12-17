@echo off
REM Se queda vigilando 01_entrada: todo lo que dejes ahi se procesa solo. Cierra la ventana para parar.
title Pipeline3D - vigilando 01_entrada
cd /d "%~dp0"
call scripts\py.cmd -u scripts\pipeline.py --vigilar %*
pause
