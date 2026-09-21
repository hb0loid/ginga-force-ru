@echo off
rem Opens textures/inventory.html on the project server (starts it if needed, picks a free port).
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\open_page.ps1" -Page textures/inventory.html
