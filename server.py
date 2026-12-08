import os
import csv
import logging
import secrets
from functools import wraps
from datetime import datetime, timezone

import bcrypt
from flask import (Flask, render_template, request, jsonify, redirect,
                   url_for, session, send_file)
from flask_sqlalchemy import SQLAlchemy

from common import APP_DIR, RES_DIR, REPORTS_DIR, LOGS_DIR, config

HIGH_RISK_EXTS = set(config["high_risk_extensions"])
DB_PATH = os.path.join(APP_DIR, "database.db")
CREDS_PATH = os.path.join(APP_DIR, "initial_passwords.txt")

logger = logging.getLogger("server")
_h = logging.FileHandler(os.path.join(LOGS_DIR, "server.log"), encoding="utf-8")
_h.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
logger.addHandler(_h)
logger.setLevel(logging.INFO)

app = Flask(
    __name__,
    template_folder=os.path.join(RES_DIR, "templates"),
    static_folder=os.path.join(RES_DIR, "static"),
)
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///" + DB_PATH.replace("\\", "/")
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.secret_key = config["secret_key"]

db = SQLAlchemy(app)


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(128), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="Viewer")


class FileLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    timestamp = db.Column(db.DateTime, default=utcnow, nullable=False)
    event_type = db.Column(db.String(50), nullable=False)
    file_path = db.Column(db.String(255), nullable=False)
    file_hash = db.Column(db.String(64), nullable=True)
    integrity_status = db.Column(db.String(50), nullable=False, default="Verified")
    risk_level = db.Column(db.String(20), nullable=False, default="Low")


class AuditLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    timestamp = db.Column(db.DateTime, default=utcnow, nullable=False)
    username = db.Column(db.String(80), nullable=False)
    action = db.Column(db.String(255), nullable=False)
    details = db.Column(db.String(255), nullable=True)


def record_audit(username, action, details=""):
    db.session.add(AuditLog(username=username, action=action, details=details))
    db.session.commit()
    logger.info(f"AUDIT | user={username} | action={action} | details={details}")


def login_required(f):
    @wraps(f)
    def wrapper(*a, **kw):
        if "username" not in session:
            return redirect(url_for("login"))
        return f(*a, **kw)
    return wrapper


def role_required(*allowed_roles):
    def decorator(f):
        @wraps(f)
        def wrapper(*a, **kw):
            if "username" not in session:
                return redirect(url_for("login"))
            if session.get("role") not in allowed_roles:
                record_audit(session.get("username", "unknown"), "UNAUTHORIZED_ACCESS",
                             f"Attempted access to {request.path} with role {session.get('role')}")
                return "Хандах эрх хүрэлцэхгүй байна (RBAC Forbidden).", 403
            return f(*a, **kw)
        return wrapper
    return decorator


def evaluate_risk_and_integrity(event_type, file_path, new_hash):
    prev = (FileLog.query.filter_by(file_path=file_path)
            .order_by(FileLog.id.desc()).first())
    prev_hash = prev.file_hash if prev else None
    _, ext = os.path.splitext(file_path.lower())

    if event_type == "deleted":
        status, risk = "Deleted", "Medium"
    elif event_type == "created":
        status, risk = ("New Hash Recorded", "Low") if new_hash else ("Hash Missing", "Low")
    else:  # modified (the agent only reports real content changes)
        if new_hash is None:
            status = "Hash Missing"
        elif prev_hash and prev_hash == new_hash:
            status = "Unchanged Hash"
        else:
            status = "Hash Changed (Tampered/Modified)"
        risk = "Medium"

    if ext in HIGH_RISK_EXTS:
        risk = "High"
    return status, risk


def _hash_pw(pw):
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt()).decode()


def init_db():
    """Create tables. On first run create admin/viewer with RANDOM passwords.
    Returns a dict {username: password} of newly created accounts (else {})."""
    created = {}
    with app.app_context():
        db.create_all()
        for name, role in (("admin", "Admin"), ("viewer", "Viewer")):
            if not User.query.filter_by(username=name).first():
                pw = secrets.token_urlsafe(9)
                db.session.add(User(username=name, password_hash=_hash_pw(pw), role=role))
                created[name] = pw
        db.session.commit()
    if created:
        with open(CREDS_PATH, "w", encoding="utf-8") as f:
            f.write("First-run login details. Delete this file after you've saved them.\n\n")
            for k, v in created.items():
                f.write(f"username: {k}\npassword: {v}\n\n")
    return created


def reset_password(username):
    with app.app_context():
        user = User.query.filter_by(username=username).first()
        if not user:
            return None
        pw = secrets.token_urlsafe(9)
        user.password_hash = _hash_pw(pw)
        db.session.commit()
        return pw


@app.route("/")
@login_required
def index():
    logs = FileLog.query.order_by(FileLog.id.desc()).limit(1000).all()
    audits = AuditLog.query.order_by(AuditLog.id.desc()).limit(25).all()
    return render_template("index.html", logs=logs, audits=audits,
                           username=session.get("username"), role=session.get("role"))


@app.route("/login", methods=["GET", "POST"])
def login():
    error = None
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = User.query.filter_by(username=username).first()
        if user and bcrypt.checkpw(password.encode(), user.password_hash.encode()):
            session["username"] = user.username
            session["role"] = user.role
            record_audit(user.username, "LOGIN_SUCCESS", f"Role: {user.role}")
            return redirect(url_for("index"))
        record_audit(username or "anonymous", "LOGIN_FAILED", "Invalid credentials")
        error = "Нэвтрэх нэр эсвэл нууц үг буруу байна!"
    return render_template("login.html", error=error)


@app.route("/logout")
@login_required
def logout():
    record_audit(session.get("username", "unknown"), "LOGOUT", "User logged out")
    session.clear()
    return redirect(url_for("login"))


@app.route("/api/log", methods=["POST"])
def receive_log():
    data = request.get_json(silent=True) or {}
    event_type, file_path, file_hash = data.get("event_type"), data.get("file_path"), data.get("file_hash")
    if event_type not in {"created", "modified", "deleted"} or not file_path:
        return jsonify({"status": "error", "message": "Invalid log payload"}), 400
    status, risk = evaluate_risk_and_integrity(event_type, file_path, file_hash)
    db.session.add(FileLog(event_type=event_type, file_path=file_path[:255], file_hash=file_hash,
                           integrity_status=status, risk_level=risk))
    db.session.commit()
    return jsonify({"status": "success", "risk_level": risk, "integrity": status}), 201


@app.route("/export/<fmt>")
@role_required("Admin")
def export_report(fmt):
    fmt = fmt.lower()
    if fmt not in {"csv", "xlsx"}:
        return "Дэмжигдэхгүй тайлангийн формат.", 400

    header = ["ID", "Timestamp (UTC)", "Event Type", "File Path",
              "SHA-256 Hash", "Integrity Status", "Risk Level"]
    rows = [[r.id, r.timestamp.strftime("%Y-%m-%d %H:%M:%S"), r.event_type, r.file_path,
             r.file_hash or "N/A", r.integrity_status, r.risk_level]
            for r in FileLog.query.order_by(FileLog.id.asc()).all()]

    filename = f"file_monitor_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.{fmt}"
    filepath = os.path.join(REPORTS_DIR, filename)

    if fmt == "csv":
        with open(filepath, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(header)
            w.writerows(rows)
    else:
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        ws.title = "Report"
        ws.append(header)
        for r in rows:
            ws.append(r)
        for col, width in zip("ABCDEFG", (8, 20, 12, 40, 66, 34, 12)):
            ws.column_dimensions[col].width = width
        wb.save(filepath)

    record_audit(session.get("username", "admin"), "EXPORT_REPORT", f"Exported {filename}")
    return send_file(filepath, as_attachment=True)
