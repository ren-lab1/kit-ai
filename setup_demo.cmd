@echo off
setlocal
cd /d "%~dp0"
set "PYTHONPATH="
set "PYTHONHOME="
if not exist ".demo-venv\Scripts\pythonw.exe" (
  py -3.12 -m venv .demo-venv
  if errorlevel 1 exit /b 1
)
if exist "requirements.demo-local-lock.txt" (
  ".demo-venv\Scripts\python.exe" -m pip install -r requirements.demo-local-lock.txt
) else (
  ".demo-venv\Scripts\python.exe" -m pip install PySide6
)
if errorlevel 1 exit /b 1
".demo-venv\Scripts\python.exe" -m pip check
if errorlevel 1 exit /b 1
".demo-venv\Scripts\python.exe" -m pip freeze > requirements.demo-local-lock.txt
if errorlevel 1 exit /b 1
echo DEMO SETUP OK
