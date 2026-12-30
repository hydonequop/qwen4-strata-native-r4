@echo off
setlocal
title Qwen4 - STRATA Native R4
cd /d "%~dp0"
chcp 65001 >nul
"runtime\python\python.exe" -B -X utf8 -u "runtime\start.py"
if errorlevel 1 pause

