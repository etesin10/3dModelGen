@echo off
REM Ejecuta el Python del entorno .venv del proyecto. Si no existe (clon nuevo), lo crea
REM e instala requirements.txt la primera vez. Uso: scripts\py.cmd scripts\pipeline.py [opciones]
setlocal
set "RAIZ=%~dp0.."
set "VPY=%RAIZ%\.venv\Scripts\python.exe"
if exist "%VPY%" goto :ejecutar

echo [Pipeline3D] No hay entorno .venv en "%RAIZ%". Creandolo (solo la primera vez, 1-3 min)...
set "BASE="
where py >nul 2>nul && set "BASE=py -3.12"
if not defined BASE (where python >nul 2>nul && set "BASE=python")
if not defined BASE (
  echo [Pipeline3D] ERROR: no encuentro Python. Instala Python 3.12 desde python.org y vuelve a ejecutar.
  exit /b 1
)
%BASE% -m venv "%RAIZ%\.venv" || (echo [Pipeline3D] ERROR creando .venv & exit /b 1)
"%VPY%" -m pip install --upgrade pip -q
"%VPY%" -m pip install -r "%RAIZ%\requirements.txt" || (echo [Pipeline3D] ERROR instalando requirements.txt & exit /b 1)
echo [Pipeline3D] Entorno listo.
if "%~1"=="--solo-instalar" exit /b 0

:ejecutar
if "%~1"=="--solo-instalar" (echo [Pipeline3D] El entorno .venv ya existe. & exit /b 0)
cd /d "%RAIZ%"
"%VPY%" %*
exit /b %ERRORLEVEL%
