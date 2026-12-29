@echo off
cd /d "%~dp0"
if not exist .venv py -m venv .venv || goto err
.venv\Scripts\python -m pip install -q -r requirements.txt || goto err
start "" .venv\Scripts\pythonw app.py
exit /b
:err
echo Install failed. Check that Python is installed.
pause
