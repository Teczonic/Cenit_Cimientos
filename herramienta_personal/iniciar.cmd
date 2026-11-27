@echo off
rem CENIT v3 - herramienta personal. Doble clic para abrir http://127.0.0.1:7373
rem La primera vez crea su entorno .venv e instala el paquete. Datos en %USERPROFILE%\.cenit
rem El vault se lee de CENIT_VAULT; por defecto Documents\GitHub\segundo-cerebro
rem Nota: este archivo DEBE tener saltos de linea CRLF; con LF cmd lo lee mal (medido 2026-11-27).
title CENIT
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" goto instalado
echo Creando el entorno de CENIT, solo la primera vez...
python -m venv .venv
if errorlevel 1 goto error
".venv\Scripts\python.exe" -m pip install -q --upgrade pip
:instalado
".venv\Scripts\python.exe" -c "import cenit_personal" 2>nul
if errorlevel 1 ".venv\Scripts\python.exe" -m pip install -q -e .
if errorlevel 1 goto error
".venv\Scripts\python.exe" -m cenit_personal servir
if errorlevel 1 pause
goto fin
:error
echo.
echo No se pudo preparar CENIT. Revisa que Python 3.12 o superior este instalado.
pause
:fin
