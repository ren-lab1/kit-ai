@echo off
setlocal
cd /d "%~dp0"
set "PYTHONPATH="
set "PYTHONHOME="
if not exist ".venv\Scripts\python.exe" (
    echo Run setup.cmd first.
    exit /b 1
)
if not exist "client\kit_activation_config.json" (
    echo Prepare the local staging configuration first. See README.md.
    exit /b 1
)
".venv\Scripts\python.exe" -c "import sys; sys.path.insert(0,'client'); from activation_config import open_config; from pathlib import Path; config,_=open_config(Path('client/kit_activation_config.json')); sys.exit(0 if config['mode']=='staging' else 1)"
if errorlevel 1 exit /b 1
set "KIT_DIRECT_TEST=1"
set "PYTHONPATH="
".venv\Scripts\python.exe" -X faulthandler client\kit.py --participant-test
exit /b %errorlevel%
