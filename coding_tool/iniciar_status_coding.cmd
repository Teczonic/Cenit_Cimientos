@echo off
setlocal
cd /d "%~dp0"
if exist "..\.venv\Scripts\python.exe" (
  "..\.venv\Scripts\python.exe" -m errores_endpoint web
) else (
  python -m errores_endpoint web
)
if errorlevel 1 pause
