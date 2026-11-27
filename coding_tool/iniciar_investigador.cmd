@echo off
setlocal
cd /d "%~dp0.."
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -m coding_tool.investigador.servidor_web --abrir
) else (
  python -m coding_tool.investigador.servidor_web --abrir
)
if errorlevel 1 pause
