@echo off
cd /d "%~dp0\.."
uv run python start.py
if errorlevel 1 pause
