"""Create a uv virtualenv, install deps, prepare config, check, then start."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV_DIR = ROOT / ".venv"
REQUIREMENTS = ROOT / "requirements.txt"
CONFIG_PATH = ROOT / "config.json"
EXAMPLE_PATH = ROOT / "config.example.json"
CHECK_SCRIPT = ROOT / "src" / "check_deps.py"
APP_SCRIPT = ROOT / "src" / "app.py"


def venv_python() -> Path:
    if os.name == "nt":
        return VENV_DIR / "Scripts" / "python.exe"
    return VENV_DIR / "bin" / "python"


def find_uv() -> str:
    uv = shutil.which("uv")
    if not uv:
        raise SystemExit("未找到 uv。请先安装：https://docs.astral.sh/uv/getting-started/installation/")
    return uv


def run(command: list[str]) -> None:
    subprocess.check_call(command, cwd=ROOT)


def ensure_venv(uv: str) -> Path:
    python_path = venv_python()
    if python_path.is_file():
        return python_path
    print("正在用 uv 创建虚拟环境 .venv ...")
    run([uv, "venv", str(VENV_DIR), "--python", "3.12"])
    if not python_path.is_file():
        raise SystemExit("虚拟环境创建失败")
    return python_path


def ensure_config() -> None:
    if CONFIG_PATH.exists():
        return
    if not EXAMPLE_PATH.is_file():
        raise SystemExit("缺少 config.example.json，无法生成 config.json")
    shutil.copyfile(EXAMPLE_PATH, CONFIG_PATH)
    print("已从 config.example.json 生成 config.json，请尽快修改共享密码。")


def main() -> int:
    os.chdir(ROOT)
    uv = find_uv()
    python_path = ensure_venv(uv)

    print("正在用 uv 安装依赖 ...")
    run([uv, "pip", "install", "-r", str(REQUIREMENTS), "--python", str(python_path)])
    ensure_config()

    print("正在检查依赖 ...")
    check = subprocess.run([uv, "run", "python", str(CHECK_SCRIPT)], cwd=ROOT)
    if check.returncode != 0:
        print("依赖检查未全部通过，仍继续启动。请按上面的提示处理。")

    print("正在启动服务 ...")
    return subprocess.call([uv, "run", "python", str(APP_SCRIPT)], cwd=ROOT)


if __name__ == "__main__":
    sys.exit(main())
