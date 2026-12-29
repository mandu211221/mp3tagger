@echo off
cd /d "%~dp0"
if not exist .venv py -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt pyinstaller
.venv\Scripts\python -m PyInstaller --noconfirm --windowed --collect-submodules keyring --collect-submodules syncedlyrics --collect-data ytmusicapi --copy-metadata keyring --icon assets\mp3tagger.ico --add-data "assets;assets" --name Mp3Tagger app.py
echo Output: dist\Mp3Tagger\Mp3Tagger.exe
pause
