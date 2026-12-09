@echo off
setlocal
cd /d "%~dp0"
set "PYTHONPATH="
set "PYTHONHOME="
if not exist ".demo-venv\Scripts\pythonw.exe" (
  echo Run setup_demo.cmd first.
  exit /b 1
)
start "" ".demo-venv\Scripts\pythonw.exe" "%~dp0launch.pyw" --demo
