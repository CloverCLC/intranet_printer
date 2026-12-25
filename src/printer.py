"""Enumerate Windows printers and send files through SumatraPDF."""

from __future__ import annotations

import shutil
import subprocess
import time
from pathlib import Path

import win32print

BASE_DIR = Path(__file__).resolve().parent.parent

PRINTER_STATUS_PAUSED = 0x00000001
PRINTER_STATUS_ERROR = 0x00000002
PRINTER_STATUS_PAPER_JAM = 0x00000008
PRINTER_STATUS_PAPER_OUT = 0x00000010
PRINTER_STATUS_OFFLINE = 0x00000080
PRINTER_STATUS_NOT_AVAILABLE = 0x00001000
PRINTER_STATUS_NO_TONER = 0x00040000
PRINTER_STATUS_DOOR_OPEN = 0x00400000

BLOCKING_STATUS = {
    PRINTER_STATUS_PAUSED: "打印机已暂停",
    PRINTER_STATUS_ERROR: "打印机报错",
    PRINTER_STATUS_PAPER_JAM: "打印机卡纸",
    PRINTER_STATUS_PAPER_OUT: "打印机缺纸",
    PRINTER_STATUS_OFFLINE: "打印机离线",
    PRINTER_STATUS_NOT_AVAILABLE: "打印机不可用",
    PRINTER_STATUS_NO_TONER: "打印机缺粉",
    PRINTER_STATUS_DOOR_OPEN: "打印机盖板打开",
}


class PrintError(RuntimeError):
    """Raised when a job cannot be submitted to the printer."""


JOB_STATUS_ERROR = 0x00000002
JOB_STATUS_SPOOLING = 0x00000008
JOB_STATUS_PRINTING = 0x00000010
JOB_STATUS_OFFLINE = 0x00000020
JOB_STATUS_PAPEROUT = 0x00000040
JOB_STATUS_PRINTED = 0x00000080
JOB_STATUS_DELETED = 0x00000100
JOB_STATUS_USER_INTERVENTION = 0x00000400
JOB_STATUS_COMPLETE = 0x00001000
JOB_STATUS_RENDERING_LOCALLY = 0x00004000


def find_sumatra(configured: str = "") -> Path | None:
    candidates: list[Path] = []
    if configured:
        candidates.append(Path(configured))
    candidates.extend(
        [
            BASE_DIR / "tools" / "SumatraPDF.exe",
            Path.home() / "AppData" / "Local" / "SumatraPDF" / "SumatraPDF.exe",
            Path(r"C:\Program Files\SumatraPDF\SumatraPDF.exe"),
            Path(r"C:\Program Files (x86)\SumatraPDF\SumatraPDF.exe"),
        ]
    )
    which = shutil.which("SumatraPDF.exe") or shutil.which("SumatraPDF")
    if which:
        candidates.append(Path(which))
    for path in candidates:
        if path and path.is_file():
            return path
    return None


def _default_printer() -> str:
    try:
        return win32print.GetDefaultPrinter()
    except Exception:
        return ""


def list_printers() -> list[dict]:
    flags = win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS
    default_name = _default_printer()
    printers = []
    for info in win32print.EnumPrinters(flags, None, 2):
        name = info.get("pPrinterName") or ""
        if not name:
            continue
        status = int(info.get("Status") or 0)
        printers.append(
            {
                "name": name,
                "is_default": name == default_name,
                "status": status,
                "status_text": describe_status(status),
            }
        )
    printers.sort(key=lambda item: (not item["is_default"], item["name"].lower()))
    return printers


def describe_status(status: int) -> str:
    messages = [text for flag, text in BLOCKING_STATUS.items() if status & flag]
    return "，".join(messages) if messages else "就绪"


def get_printer_status(printer_name: str) -> int:
    handle = win32print.OpenPrinter(printer_name)
    try:
        info = win32print.GetPrinter(handle, 2)
        return int(info.get("Status") or 0)
    finally:
        win32print.ClosePrinter(handle)


def ensure_printer_ready(printer_name: str) -> None:
    names = {item["name"] for item in list_printers()}
    if printer_name not in names:
        raise PrintError(f"找不到打印机：{printer_name}")
    try:
        status = get_printer_status(printer_name)
    except Exception as exc:
        raise PrintError(f"无法读取打印机状态：{exc}") from exc
    blocked = describe_status(status)
    if blocked != "就绪":
        raise PrintError(blocked)


def print_file(
    file_path: Path,
    printer_name: str,
    copies: int = 1,
    color: str = "color",
    sumatra_path: str = "",
) -> None:
    sumatra = find_sumatra(sumatra_path)
    if sumatra is None:
        raise PrintError("未找到 SumatraPDF，请先安装或在 config.json 中设置 sumatra_path")

    ensure_printer_ready(printer_name)

    copies = max(1, min(int(copies), 9))
    settings = [f"{copies}x", "fit"]
    settings.append("monochrome" if color == "mono" else "color")

    cmd = [
        str(sumatra),
        "-print-to",
        printer_name,
        "-silent",
        "-exit-when-done",
        "-print-settings",
        ",".join(settings),
        str(file_path),
    ]
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=120,
            creationflags=creationflags,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise PrintError("提交打印任务超时") from exc

    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        raise PrintError(f"SumatraPDF 打印失败{('：' + detail) if detail else ''}")


def list_jobs(printer_name: str) -> list[dict]:
    handle = win32print.OpenPrinter(printer_name)
    try:
        return list(win32print.EnumJobs(handle, 0, 256, 2))
    finally:
        win32print.ClosePrinter(handle)


def wait_for_document(printer_name: str, document_path: Path, timeout: int = 90) -> bool:
    """Wait until the spooler finishes with this document, or timeout.

    Returns True when it is safe to delete the source file.
    """
    needle = str(document_path).lower()
    deadline = time.time() + timeout
    seen = False
    idle_rounds = 0

    while time.time() < deadline:
        matching = []
        for job in list_jobs(printer_name):
            document = str(job.get("pDocument") or "")
            if needle in document.lower():
                matching.append(job)

        if matching:
            seen = True
            idle_rounds = 0
            busy = False
            for job in matching:
                status = int(job.get("Status") or 0)
                pages_printed = int(job.get("PagesPrinted") or 0)
                if status & (
                    JOB_STATUS_ERROR
                    | JOB_STATUS_OFFLINE
                    | JOB_STATUS_PAPEROUT
                    | JOB_STATUS_USER_INTERVENTION
                ):
                    raise PrintError("打印队列报告错误，请检查打印机是否缺纸、离线或需要人工处理")
                finished = bool(
                    status & (JOB_STATUS_PRINTED | JOB_STATUS_COMPLETE | JOB_STATUS_DELETED)
                ) or pages_printed > 0
                if (not finished) and (
                    status
                    & (
                        JOB_STATUS_SPOOLING
                        | JOB_STATUS_PRINTING
                        | JOB_STATUS_RENDERING_LOCALLY
                    )
                    or status == 0
                ):
                    busy = True
            if not busy:
                return True
        elif seen:
            return True
        else:
            idle_rounds += 1
            # Some drivers accept the job and finish before we can observe it.
            if idle_rounds >= 6:
                return True
        time.sleep(0.5)
    return False
