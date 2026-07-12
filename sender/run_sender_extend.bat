@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" server.py --mode extend
echo.
echo Sender stopped. Press any key to close this window.
pause >nul
