@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo 未找到虚拟环境，请先按 README.md 安装依赖。
  pause
  exit /b 1
)
".venv\Scripts\python.exe" check_deps.py
echo.
".venv\Scripts\python.exe" app.py
pause
