@echo off
cd /d "%~dp0"
python scripts\import_exports.py %*
echo.
pause
