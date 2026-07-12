@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" server.py --mode mirror
echo.
echo Sender stopped. Press any key to close this window.
pause >nul
