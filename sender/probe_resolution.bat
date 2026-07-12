@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" "probe_resolution.py"
echo(
echo Done. Check probe_resolution_log.txt
pause
