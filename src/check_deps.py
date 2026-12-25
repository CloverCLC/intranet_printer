"""Check runtime dependencies for the intranet print service."""

from __future__ import annotations

import sys
from pathlib import Path

from config import ensure_config
from converter import conversion_backends, missing_office_support
from printer import find_sumatra, list_printers

ROOT_DIR = Path(__file__).resolve().parent.parent
VENV_DIR = ROOT_DIR / ".venv"


def main() -> int:
    config = ensure_config()
    problems: list[str] = []

    print("Python:", sys.version.split()[0])
    print("解释器:", sys.executable)
    try:
        Path(sys.executable).resolve().relative_to(VENV_DIR.resolve())
        print("虚拟环境: uv / .venv")
    except ValueError:
        problems.append("当前不是项目的 uv 虚拟环境，请在项目根目录执行 uv run python src/check_deps.py")

    try:
        import flask  # noqa: F401
        import waitress  # noqa: F401
        import win32print  # noqa: F401
        from PIL import Image  # noqa: F401
        from reportlab.pdfgen import canvas  # noqa: F401

        print("Python 依赖: 已安装")
    except Exception as exc:
        problems.append(f"Python 依赖缺失: {exc}")

    sumatra = find_sumatra(config.get("sumatra_path") or "")
    if sumatra:
        print("SumatraPDF:", sumatra)
    else:
        problems.append("未找到 SumatraPDF。请安装，或把便携版放到 tools\\SumatraPDF.exe，或在 config.json 设置 sumatra_path")

    backends = conversion_backends(config.get("libreoffice_path") or "")
    if backends["libreoffice"]:
        print("LibreOffice:", backends["libreoffice"])
    else:
        print("LibreOffice: 未安装，将尝试 Microsoft Word/Excel")
        print("Word COM:", "可用" if backends["word_com"] else "不可用")
        print("Excel COM:", "可用" if backends["excel_com"] else "不可用")
    problems.extend(missing_office_support(config.get("libreoffice_path") or ""))

    printers = list_printers()
    if printers:
        print("打印机:")
        for item in printers:
            mark = "默认" if item["is_default"] else "    "
            print(f"  [{mark}] {item['name']} ({item['status_text']})")
    else:
        problems.append("未检测到打印机，请先安装打印机驱动")

    password = str(config.get("password") or "")
    if not password or password == "请修改此密码":
        problems.append("请先在 config.json 中修改共享密码")

    if problems:
        print("\n需要处理:")
        for item in problems:
            print(" -", item)
        return 1

    print("\n依赖检查通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
