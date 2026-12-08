@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo [ThesisAgent AI] No se encontro .venv\Scripts\python.exe
  echo Crea el entorno con: uv venv --python 3.12.16 .venv
  echo Luego instala: uv pip install --python .venv\Scripts\python.exe -r requirements.txt
  pause
  exit /b 1
)
".venv\Scripts\python.exe" "main.py" --gui
if errorlevel 1 pause
endlocal