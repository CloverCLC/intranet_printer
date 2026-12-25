"""Create venv, install deps, prepare config, check, then start the service."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV_DIR = ROOT / ".venv"
REQUIREMENTS = ROOT / "requirements.txt"
CONFIG_PATH = ROOT / "config.json"
EXAMPLE_PATH = ROOT / "config.example.json"


def venv_python() -> Path:
    if os.name == "nt":
        return VENV_DIR / "Scripts" / "python.exe"
    return VENV_DIR / "bin" / "python"


def run(command: list[str]) -> None:
    subprocess.check_call(command, cwd=ROOT)


def ensure_venv() -> Path:
    python_path = venv_python()
    if python_path.is_file():
        return python_path
    print("正在创建虚拟环境 .venv ...")
    venv.EnvBuilder(with_pip=True).create(VENV_DIR)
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
    python_path = ensure_venv()
    print("正在安装依赖 ...")
    run([str(python_path), "-m", "pip", "install", "-r", str(REQUIREMENTS)])
    ensure_config()

    print("正在检查依赖 ...")
    check = subprocess.run([str(python_path), "check_deps.py"], cwd=ROOT)
    if check.returncode != 0:
        print("依赖检查未全部通过，仍继续启动。请按上面的提示处理。")

    print("正在启动服务 ...")
    return subprocess.call([str(python_path), "app.py"], cwd=ROOT)


if __name__ == "__main__":
    sys.exit(main())
