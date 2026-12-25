"""Validate uploaded print jobs before conversion."""

from __future__ import annotations

from pathlib import Path

SIGNATURES = {
    ".pdf": [b"%PDF"],
    ".jpg": [b"\xff\xd8\xff"],
    ".jpeg": [b"\xff\xd8\xff"],
    ".png": [b"\x89PNG\r\n\x1a\n"],
    ".gif": [b"GIF87a", b"GIF89a"],
    ".bmp": [b"BM"],
    ".webp": [b"RIFF"],
    ".doc": [b"\xd0\xcf\x11\xe0"],
    ".xls": [b"\xd0\xcf\x11\xe0"],
    ".docx": [b"PK"],
    ".xlsx": [b"PK"],
}


class ValidationError(ValueError):
    """Raised when an upload fails type or size checks."""


def normalize_extension(filename: str) -> str:
    suffix = Path(filename).suffix.lower()
    if not suffix:
        raise ValidationError("文件缺少扩展名")
    return suffix


def ensure_allowed_extension(filename: str, allowed: list[str] | set[str]) -> str:
    suffix = normalize_extension(filename)
    allowed_set = {item.lower() for item in allowed}
    if suffix not in allowed_set:
        raise ValidationError("不支持的文件类型，请上传 PDF、图片、Office 或 TXT")
    return suffix


def ensure_file_signature(path: Path, suffix: str) -> None:
    if suffix == ".txt":
        return

    header = path.read_bytes()[:16]
    expected = SIGNATURES.get(suffix)
    if not expected:
        return
    if suffix == ".webp":
        if not (header.startswith(b"RIFF") and path.read_bytes()[8:12] == b"WEBP"):
            raise ValidationError("文件内容与扩展名不符")
        return
    if not any(header.startswith(sig) for sig in expected):
        raise ValidationError("文件内容与扩展名不符")


def ensure_non_empty(path: Path) -> None:
    if not path.is_file() or path.stat().st_size <= 0:
        raise ValidationError("上传文件为空")
