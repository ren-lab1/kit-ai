@echo off
setlocal
cd /d "%~dp0"
set "PYTHONPATH="
set "PYTHONHOME="
if not exist ".venv\Scripts\python.exe" (
    py -3.12 -m venv .venv
    if errorlevel 1 exit /b 1
)
if exist "requirements.local-lock.txt" (
    ".venv\Scripts\python.exe" -m pip install -r requirements.local-lock.txt
) else (
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
)
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m pip check
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m unittest discover -s tests -v
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" scripts\check_environment.py
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m pip freeze > requirements.local-lock.txt
if errorlevel 1 exit /b 1
rem Optional voice model: never download in the background or overwrite an existing model.
".venv\Scripts\python.exe" scripts\install_whisper.py
if errorlevel 2 exit /b 1
if not errorlevel 1 goto setup_done
choice /C YN /N /M "Install local multilingual Whisper model (~486 MB, Hugging Face)? [Y/N] "
if errorlevel 255 exit /b 1
if errorlevel 2 goto voice_skipped
if not errorlevel 1 goto voice_skipped
".venv\Scripts\python.exe" scripts\install_whisper.py --download
if errorlevel 1 exit /b 1
goto setup_done
:voice_skipped
echo Whisper skipped. Chat works; voice recognition needs the model.
:setup_done
echo RC4.4 SETUP OK
