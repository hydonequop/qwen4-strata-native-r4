@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
python -B -u r4_lan.py
if errorlevel 1 pause
