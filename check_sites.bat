@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe echo Run run.bat first. && pause && exit /b
set PYTHONUTF8=1
.venv\Scripts\python check_sites.py
