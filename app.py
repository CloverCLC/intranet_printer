"""Intranet remote print service."""

from __future__ import annotations

import hmac
from functools import wraps

from flask import (
    Flask,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from config import ensure_config, temp_dir

CONFIG = ensure_config()

app = Flask(__name__)
app.secret_key = CONFIG["secret_key"]
app.config["MAX_CONTENT_LENGTH"] = CONFIG["max_file_size_mb"] * 1024 * 1024
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

temp_dir(CONFIG)


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("authed"):
            if request.path.startswith("/print") or request.path.startswith("/api/"):
                return jsonify({"ok": False, "error": "请先登录"}), 401
            return redirect(url_for("login"))
        return view(*args, **kwargs)

    return wrapped


def _password_ok(candidate: str) -> bool:
    expected = str(CONFIG.get("password") or "").encode("utf-8")
    given = candidate.encode("utf-8")
    if len(given) != len(expected):
        hmac.compare_digest(expected, expected)
        return False
    return hmac.compare_digest(given, expected)


@app.get("/health")
def health():
    return {"ok": True, "service": "intranet-printer"}


@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("authed"):
        return redirect(url_for("index"))

    error = None
    if request.method == "POST":
        password = request.form.get("password") or ""
        if _password_ok(password):
            session["authed"] = True
            return redirect(url_for("index"))
        error = "密码不正确"

    return render_template("login.html", error=error)


@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.get("/")
@login_required
def index():
    return render_template(
        "index.html",
        printers=[],
        warnings=[],
        max_file_size_mb=CONFIG["max_file_size_mb"],
        host_hint=f"{CONFIG['host']}:{CONFIG['port']}",
    )


@app.post("/print")
@login_required
def print_file():
    uploaded = request.files.get("file")
    if uploaded is None or not uploaded.filename:
        return jsonify({"ok": False, "error": "请选择要打印的文件"}), 400
    return jsonify({"ok": False, "error": "打印功能尚未接通"}), 501


@app.errorhandler(413)
def too_large(_error):
    return jsonify({"ok": False, "error": f"文件超过 {CONFIG['max_file_size_mb']} MB 上限"}), 413


def main() -> None:
    from waitress import serve

    host = CONFIG["host"]
    port = CONFIG["port"]
    print(f"内网打印服务已启动: http://{host}:{port}")
    print("请在浏览器打开本机 IP 与端口，例如 http://192.168.x.x:8080")
    serve(app, host=host, port=port, threads=8)


if __name__ == "__main__":
    main()
