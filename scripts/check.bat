@echo off
cd /d "%~dp0\.."
uv run python src\check_deps.py
pause
