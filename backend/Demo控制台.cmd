@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" -m scamsentinel.demo_control
if errorlevel 1 pause
