@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" -m scamsentinel.mobile_api
pause
