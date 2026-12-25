"""Intranet remote print service."""

from __future__ import annotations

from flask import Flask

from config import ensure_config, temp_dir

CONFIG = ensure_config()

app = Flask(__name__)
app.secret_key = CONFIG["secret_key"]
app.config["MAX_CONTENT_LENGTH"] = CONFIG["max_file_size_mb"] * 1024 * 1024
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

temp_dir(CONFIG)


@app.get("/health")
def health():
    return {"ok": True, "service": "intranet-printer"}


def main() -> None:
    from waitress import serve

    host = CONFIG["host"]
    port = CONFIG["port"]
    print(f"内网打印服务已启动: http://{host}:{port}")
    print("请在浏览器打开本机 IP 与端口，例如 http://192.168.x.x:8080")
    serve(app, host=host, port=port, threads=8)


if __name__ == "__main__":
    main()
