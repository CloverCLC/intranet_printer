"""Convert uploaded files into printable PDF or pass through printable sources."""

from __future__ import annotations

import shutil
import subprocess
import time
from pathlib import Path

from PIL import Image
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

BASE_DIR = Path(__file__).resolve().parent.parent

PDF_EXTS = {".pdf"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".gif"}
WEBP_EXTS = {".webp"}
TEXT_EXTS = {".txt"}
WORD_EXTS = {".doc", ".docx"}
EXCEL_EXTS = {".xls", ".xlsx"}
OFFICE_EXTS = WORD_EXTS | EXCEL_EXTS

FONT_CANDIDATES = [
    Path(r"C:\Windows\Fonts\msyh.ttc"),
    Path(r"C:\Windows\Fonts\msyh.ttf"),
    Path(r"C:\Windows\Fonts\simsun.ttc"),
    Path(r"C:\Windows\Fonts\simhei.ttf"),
]

_FONT_NAME = "IntranetPrintCJK"
_FONT_READY = False


class ConvertError(RuntimeError):
    """Raised when a file cannot be converted for printing."""


def find_libreoffice(configured: str = "") -> Path | None:
    candidates = []
    if configured:
        candidates.append(Path(configured))
    candidates.extend(
        [
            Path(r"C:\Program Files\LibreOffice\program\soffice.exe"),
            Path(r"C:\Program Files (x86)\LibreOffice\program\soffice.exe"),
        ]
    )
    which = shutil.which("soffice") or shutil.which("soffice.exe")
    if which:
        candidates.append(Path(which))
    for path in candidates:
        if path and path.is_file():
            return path
    return None


def office_com_available() -> dict[str, bool]:
    available = {"word": False, "excel": False}
    try:
        import win32com.client

        word = win32com.client.DispatchEx("Word.Application")
        word.Quit()
        available["word"] = True
    except Exception:
        pass
    try:
        import win32com.client

        excel = win32com.client.DispatchEx("Excel.Application")
        excel.Quit()
        available["excel"] = True
    except Exception:
        pass
    return available


def _ensure_font() -> str:
    global _FONT_READY
    if _FONT_READY:
        return _FONT_NAME
    for font_path in FONT_CANDIDATES:
        if not font_path.is_file():
            continue
        try:
            if font_path.suffix.lower() == ".ttc":
                pdfmetrics.registerFont(TTFont(_FONT_NAME, str(font_path), subfontIndex=0))
            else:
                pdfmetrics.registerFont(TTFont(_FONT_NAME, str(font_path)))
            _FONT_READY = True
            return _FONT_NAME
        except Exception:
            continue
    raise ConvertError("未找到可用的中文字体，无法转换 TXT 文件")


def _read_text(path: Path) -> str:
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "utf-8", "gbk", "gb18030"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def text_to_pdf(src: Path, dst: Path) -> Path:
    font_name = _ensure_font()
    text = _read_text(src).replace("\r\n", "\n").replace("\r", "\n")
    page_width, page_height = A4
    margin = 48
    font_size = 11
    line_height = 16
    max_width = page_width - margin * 2

    pdf = canvas.Canvas(str(dst), pagesize=A4)
    pdf.setTitle(src.stem)
    y = page_height - margin

    def new_page() -> None:
        nonlocal y
        pdf.showPage()
        y = page_height - margin
        pdf.setFont(font_name, font_size)

    pdf.setFont(font_name, font_size)
    lines = text.split("\n") or [""]
    for raw_line in lines:
        remaining = raw_line if raw_line else " "
        while remaining:
            fit = remaining
            while fit and pdf.stringWidth(fit, font_name, font_size) > max_width:
                fit = fit[:-1]
            if not fit:
                fit = remaining[0]
            if y < margin:
                new_page()
            pdf.drawString(margin, y, fit)
            y -= line_height
            remaining = remaining[len(fit) :]
    pdf.save()
    return dst


def webp_to_pdf(src: Path, dst: Path) -> Path:
    with Image.open(src) as image:
        converted = image.convert("RGB")
        converted.save(dst, "PDF", resolution=150.0)
    return dst


def _run(cmd: list[str], timeout: int) -> subprocess.CompletedProcess:
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=timeout,
        creationflags=creationflags,
        check=False,
    )


def libreoffice_to_pdf(src: Path, dst: Path, soffice: Path) -> Path:
    out_dir = dst.parent
    profile_dir = out_dir / "lo_profile"
    profile_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        str(soffice),
        "--headless",
        "--nologo",
        "--nolockcheck",
        "--norestore",
        f"-env:UserInstallation={profile_dir.resolve().as_uri()}",
        "--convert-to",
        "pdf",
        "--outdir",
        str(out_dir),
        str(src),
    ]
    try:
        result = _run(cmd, timeout=120)
    except subprocess.TimeoutExpired as exc:
        raise ConvertError("LibreOffice 转换超时") from exc

    produced = out_dir / f"{src.stem}.pdf"
    if result.returncode != 0 or not produced.is_file():
        detail = (result.stderr or result.stdout or "").strip()
        raise ConvertError(f"LibreOffice 转换失败{('：' + detail) if detail else ''}")
    if produced.resolve() != dst.resolve():
        produced.replace(dst)
    return dst


def _com_init():
    import pythoncom

    pythoncom.CoInitialize()
    return pythoncom


def word_to_pdf(src: Path, dst: Path) -> Path:
    pythoncom = _com_init()
    word = None
    doc = None
    try:
        import win32com.client

        word = win32com.client.DispatchEx("Word.Application")
        word.Visible = False
        word.DisplayAlerts = 0
        doc = word.Documents.Open(str(src.resolve()), ReadOnly=True)
        doc.ExportAsFixedFormat(str(dst.resolve()), 17)
    except Exception as exc:
        raise ConvertError(f"Word 转换失败：{exc}") from exc
    finally:
        if doc is not None:
            try:
                doc.Close(False)
            except Exception:
                pass
        if word is not None:
            try:
                word.Quit()
            except Exception:
                pass
        pythoncom.CoUninitialize()

    if not dst.is_file():
        raise ConvertError("Word 转换后未生成 PDF")
    return dst


def excel_to_pdf(src: Path, dst: Path) -> Path:
    pythoncom = _com_init()
    excel = None
    workbook = None
    try:
        import win32com.client

        excel = win32com.client.DispatchEx("Excel.Application")
        excel.Visible = False
        excel.DisplayAlerts = False
        workbook = excel.Workbooks.Open(str(src.resolve()), ReadOnly=True)
        workbook.ExportAsFixedFormat(0, str(dst.resolve()))
    except Exception as exc:
        raise ConvertError(f"Excel 转换失败：{exc}") from exc
    finally:
        if workbook is not None:
            try:
                workbook.Close(False)
            except Exception:
                pass
        if excel is not None:
            try:
                excel.Quit()
            except Exception:
                pass
        pythoncom.CoUninitialize()

    if not dst.is_file():
        raise ConvertError("Excel 转换后未生成 PDF")
    return dst


def office_to_pdf(src: Path, dst: Path, libreoffice_path: str = "") -> Path:
    soffice = find_libreoffice(libreoffice_path)
    if soffice is not None:
        return libreoffice_to_pdf(src, dst, soffice)

    suffix = src.suffix.lower()
    if suffix in WORD_EXTS:
        return word_to_pdf(src, dst)
    if suffix in EXCEL_EXTS:
        return excel_to_pdf(src, dst)
    raise ConvertError("当前主机未安装 LibreOffice 或 Microsoft Office，无法转换该文档")


def prepare_print_file(src: Path, work_dir: Path, libreoffice_path: str = "") -> Path:
    """Return a file SumatraPDF can print: original PDF/image, or a converted PDF."""
    suffix = src.suffix.lower()
    if suffix in PDF_EXTS or suffix in IMAGE_EXTS:
        return src

    dst = work_dir / f"{src.stem}.pdf"
    if suffix in WEBP_EXTS:
        return webp_to_pdf(src, dst)
    if suffix in TEXT_EXTS:
        return text_to_pdf(src, dst)
    if suffix in OFFICE_EXTS:
        started = time.time()
        result = office_to_pdf(src, dst, libreoffice_path)
        # Keep a short pause so COM servers fully release the file handle.
        if time.time() - started < 0.2:
            time.sleep(0.2)
        return result
    raise ConvertError(f"不支持的文件类型：{suffix}")


def conversion_backends(libreoffice_path: str = "") -> dict:
    soffice = find_libreoffice(libreoffice_path)
    com = {"word": False, "excel": False}
    if soffice is None:
        # Avoid launching Office during every page load; probe registry-less via COM only when needed.
        com = {"word": _com_progid_exists("Word.Application"), "excel": _com_progid_exists("Excel.Application")}
    return {
        "libreoffice": str(soffice) if soffice else "",
        "word_com": com["word"],
        "excel_com": com["excel"],
    }


def _com_progid_exists(prog_id: str) -> bool:
    try:
        import winreg

        winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, prog_id)
        return True
    except OSError:
        return False


def missing_office_support(libreoffice_path: str = "") -> list[str]:
    backends = conversion_backends(libreoffice_path)
    warnings = []
    if backends["libreoffice"]:
        return warnings
    if not backends["word_com"]:
        warnings.append("未检测到 LibreOffice 或 Word，无法打印 .doc/.docx")
    if not backends["excel_com"]:
        warnings.append("未检测到 LibreOffice 或 Excel，无法打印 .xls/.xlsx")
    return warnings
