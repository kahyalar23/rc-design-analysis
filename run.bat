@echo off
setlocal
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
python main.py
if %ERRORLEVEL% NEQ 0 (
    echo.
    echo Application exited with code %ERRORLEVEL%.
    pause
)
