"""Intranet remote print service."""

from __future__ import annotations

import hmac
import shutil
import socket
import threading
import uuid
from functools import wraps
from pathlib import Path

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
from converter import ConvertError, missing_office_support, prepare_print_file
from printer import (
    PrintError,
    find_sumatra,
    list_printers,
    print_file as send_to_printer,
    wait_for_document,
)
from validate import ValidationError, ensure_allowed_extension, ensure_file_signature, ensure_non_empty

CONFIG = ensure_config()
WORK_ROOT = temp_dir(CONFIG)
PRINT_LOCK = threading.Lock()


def cleanup_job_dir(job_dir: Path, printer_name: str, printable: Path | None) -> None:
    safe_to_delete = printable is None
    if printable is not None:
        try:
            safe_to_delete = wait_for_document(printer_name, printable, timeout=90)
        except PrintError:
            safe_to_delete = True
        except Exception:
            app.logger.exception("wait for print job failed")
            safe_to_delete = False
    if safe_to_delete:
        shutil.rmtree(job_dir, ignore_errors=True)


def schedule_cleanup(job_dir: Path, printer_name: str, printable: Path | None) -> None:
    thread = threading.Thread(
        target=cleanup_job_dir,
        args=(job_dir, printer_name, printable),
        daemon=True,
    )
    thread.start()


def cleanup_temp_root() -> None:
    if not WORK_ROOT.exists():
        return
    for child in WORK_ROOT.iterdir():
        try:
            if child.is_dir():
                shutil.rmtree(child, ignore_errors=True)
            else:
                child.unlink(missing_ok=True)
        except OSError:
            continue


cleanup_temp_root()

ROOT_DIR = Path(__file__).resolve().parent.parent
app = Flask(
    __name__,
    template_folder=str(ROOT_DIR / "templates"),
    static_folder=str(ROOT_DIR / "static"),
)
app.secret_key = CONFIG["secret_key"]
app.config["MAX_CONTENT_LENGTH"] = CONFIG["max_file_size_mb"] * 1024 * 1024
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"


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


def lan_addresses() -> list[str]:
    addresses = []
    hostname = socket.gethostname()
    try:
        for item in socket.getaddrinfo(hostname, None, socket.AF_INET):
            ip = item[4][0]
            if (
                ip not in addresses
                and not ip.startswith("127.")
                and not ip.startswith("169.254.")
            ):
                addresses.append(ip)
    except socket.gaierror:
        pass
    return addresses


def startup_warnings() -> list[str]:
    warnings = []
    if find_sumatra(CONFIG.get("sumatra_path") or "") is None:
        warnings.append("未找到 SumatraPDF，当前无法提交打印任务")
    warnings.extend(missing_office_support(CONFIG.get("libreoffice_path") or ""))
    if not list_printers():
        warnings.append("未检测到本机打印机")
    return warnings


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
    addresses = lan_addresses()
    host_hint = ", ".join(f"http://{ip}:{CONFIG['port']}" for ip in addresses) or (
        f"http://127.0.0.1:{CONFIG['port']}"
    )
    return render_template(
        "index.html",
        printers=list_printers(),
        warnings=startup_warnings(),
        max_file_size_mb=CONFIG["max_file_size_mb"],
        host_hint=host_hint,
    )


@app.post("/print")
@login_required
def print_job():
    uploaded = request.files.get("file")
    if uploaded is None or not uploaded.filename:
        return jsonify({"ok": False, "error": "请选择要打印的文件"}), 400

    printer_name = (request.form.get("printer") or "").strip()
    if not printer_name:
        return jsonify({"ok": False, "error": "请选择打印机"}), 400

    try:
        copies = int(request.form.get("copies") or 1)
    except ValueError:
        return jsonify({"ok": False, "error": "份数必须是数字"}), 400
    if copies < 1 or copies > 9:
        return jsonify({"ok": False, "error": "份数需在 1 到 9 之间"}), 400

    color = request.form.get("color") or "color"
    if color not in {"color", "mono"}:
        return jsonify({"ok": False, "error": "颜色参数无效"}), 400

    job_dir = WORK_ROOT / uuid.uuid4().hex
    job_dir.mkdir(parents=True, exist_ok=True)
    display_name = Path(uploaded.filename).name or "未命名文件"
    printable = None
    submitted = False

    try:
        suffix = ensure_allowed_extension(
            uploaded.filename,
            CONFIG.get("allowed_extensions") or [],
        )
        saved = job_dir / f"source{suffix}"
        uploaded.save(saved)
        ensure_non_empty(saved)
        ensure_file_signature(saved, suffix)

        with PRINT_LOCK:
            printable = prepare_print_file(
                saved,
                job_dir,
                CONFIG.get("libreoffice_path") or "",
            )
            send_to_printer(
                printable,
                printer_name,
                copies=copies,
                color=color,
                sumatra_path=CONFIG.get("sumatra_path") or "",
            )
            submitted = True
        return jsonify(
            {
                "ok": True,
                "message": f"已将 {display_name} 送入打印机「{printer_name}」队列",
            }
        )
    except (ValidationError, ConvertError, PrintError) as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400
    except Exception:
        app.logger.exception("print job failed")
        return jsonify({"ok": False, "error": "处理失败，请稍后重试"}), 500
    finally:
        if submitted:
            schedule_cleanup(job_dir, printer_name, printable)
        else:
            shutil.rmtree(job_dir, ignore_errors=True)


@app.errorhandler(413)
def too_large(_error):
    if request.path.startswith("/print"):
        return jsonify({"ok": False, "error": f"文件超过 {CONFIG['max_file_size_mb']} MB 上限"}), 413
    return "文件过大", 413


def main() -> None:
    from waitress import serve

    host = CONFIG["host"]
    port = CONFIG["port"]
    print(f"内网打印服务已启动: http://127.0.0.1:{port}")
    for ip in lan_addresses():
        print(f"内网访问: http://{ip}:{port}")
    for warning in startup_warnings():
        print(f"注意: {warning}")
    password = str(CONFIG.get("password") or "")
    if not password or password == "请修改此密码":
        print("注意: 请先在 config.json 中修改共享密码")
    serve(app, host=host, port=port, threads=8)


if __name__ == "__main__":
    main()
