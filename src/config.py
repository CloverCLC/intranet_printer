"""Load and persist runtime configuration."""

from __future__ import annotations

import json
import secrets
import shutil
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
BASE_DIR = SRC_DIR.parent
EXAMPLE_PATH = BASE_DIR / "config.example.json"
CONFIG_PATH = BASE_DIR / "config.json"

DEFAULTS = {
    "host": "0.0.0.0",
    "port": 8080,
    "password": "请修改此密码",
    "secret_key": "",
    "max_file_size_mb": 20,
    "temp_dir": "tmp",
    "sumatra_path": "",
    "libreoffice_path": "",
    "allowed_extensions": [
        ".pdf",
        ".jpg",
        ".jpeg",
        ".png",
        ".bmp",
        ".gif",
        ".webp",
        ".txt",
        ".doc",
        ".docx",
        ".xls",
        ".xlsx",
    ],
}


def _read_json(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"{path.name} 必须是 JSON 对象")
    return data


def ensure_config() -> dict:
    """Create config.json from the example file on first run."""
    if not CONFIG_PATH.exists():
        if EXAMPLE_PATH.exists():
            shutil.copyfile(EXAMPLE_PATH, CONFIG_PATH)
        else:
            CONFIG_PATH.write_text(
                json.dumps(DEFAULTS, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )

    data = {**DEFAULTS, **_read_json(CONFIG_PATH)}
    changed = False

    if not str(data.get("secret_key") or "").strip():
        data["secret_key"] = secrets.token_hex(32)
        changed = True

    data["port"] = int(data["port"])
    data["max_file_size_mb"] = int(data["max_file_size_mb"])
    data["allowed_extensions"] = [
        ext.lower() if str(ext).startswith(".") else f".{str(ext).lower()}"
        for ext in data["allowed_extensions"]
    ]

    if changed:
        save_config(data)
    return data


def save_config(data: dict) -> None:
    CONFIG_PATH.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def temp_dir(config: dict) -> Path:
    path = Path(config["temp_dir"])
    if not path.is_absolute():
        path = BASE_DIR / path
    path.mkdir(parents=True, exist_ok=True)
    return path
