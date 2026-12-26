"""Kids Study Chart — 개인 서버용 동기화 백엔드 (Flask + SQLite).

- public/index.html 정적 서빙
- GET  /api/health  -> {"ok": true}
- GET  /api/state   -> {"ok": true, "state": {key: value, ...}, "pin_is_default": bool}
                        (sc_* 키만 반환하고 parent_pin·_server_* 내부 키는 절대 내려보내지 않는다)
- PUT  /api/state   -> 요청 JSON의 키-값을 kv 테이블에 upsert (값이 null이면 삭제)
                        -> {"ok": true, "updated": N}
                        (sc_* 외 키는 400. sc_settings.parent_pin은 무시하며 이 경로로 PIN을 바꿀 수 없다)
- POST /api/pin/verify -> {"pin": "1234"} -> {"ok": true, "valid": bool}
- POST /api/pin/change -> {"current_pin": "0000", "new_pin": "1234"} -> {"ok": true, "pin_is_default": false}

부모 PIN은 평문으로 저장·반환하지 않는다. 서버 kv의 보호 키(_server_pin_hash)에
PBKDF2-HMAC-SHA256 해시(랜덤 salt)로 저장하고 /api/pin/verify·/api/pin/change로만 검증·변경한다.
예전에 sc_settings.parent_pin에 저장된 평문 PIN은 마이그레이션 때 해시로 옮기고 지운다.

DB 파일 경로는 환경변수 DB_PATH 로 바꿀 수 있습니다. (기본값: /data/study_chart.db)
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone

from flask import Flask, jsonify, request, send_from_directory

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PUBLIC_DIR = os.path.join(BASE_DIR, "public")
DEFAULT_DB_PATH = "/data/study_chart.db"
KST = timezone(timedelta(hours=9))

app = Flask(__name__, static_folder=None)


def db_path() -> str:
    return os.environ.get("DB_PATH", DEFAULT_DB_PATH)


def now_iso() -> str:
    return datetime.now(KST).isoformat(timespec="seconds")


def connect() -> sqlite3.Connection:
    path = db_path()
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    conn = sqlite3.connect(path, timeout=15)
    conn.execute("PRAGMA busy_timeout=8000")
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS kv (
            key        TEXT PRIMARY KEY,
            value      TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    return conn


PIN_HASH_KEY = "_server_pin_hash"
DEFAULT_PARENT_PIN = "0000"
PIN_PBKDF2_ITERATIONS = 120_000
PIN_PATTERN = re.compile(r"^\d{4}$")


def _json_dumps(value) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _hash_pin(pin: str) -> dict:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), salt, PIN_PBKDF2_ITERATIONS)
    return {
        "algo": "pbkdf2_sha256",
        "iterations": PIN_PBKDF2_ITERATIONS,
        "salt": salt.hex(),
        "hash": digest.hex(),
    }


def _verify_pin_hash(pin: str, record) -> bool:
    if not isinstance(record, dict) or not isinstance(pin, str):
        return False
    if record.get("algo") != "pbkdf2_sha256":
        return False
    try:
        salt = bytes.fromhex(str(record["salt"]))
        expected = bytes.fromhex(str(record["hash"]))
        iterations = int(record["iterations"])
    except (KeyError, TypeError, ValueError):
        return False
    if iterations < 1 or iterations > 2_000_000:
        return False
    digest = hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), salt, iterations)
    return hmac.compare_digest(digest, expected)


def _read_pin_record(conn):
    row = conn.execute("SELECT value FROM kv WHERE key = ?", (PIN_HASH_KEY,)).fetchone()
    if not row:
        return None
    try:
        record = json.loads(row[0])
    except (TypeError, ValueError):
        return None
    return record if isinstance(record, dict) else None


def _upsert_kv(conn, key: str, raw: str, ts: str) -> None:
    conn.execute(
        "INSERT INTO kv (key, value, updated_at) VALUES (?, ?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
        (key, raw, ts),
    )


def _strip_parent_pin(settings):
    """sc_settings에서 parent_pin을 제거한 사본과 제거 여부를 돌려준다."""
    if not isinstance(settings, dict) or "parent_pin" not in settings:
        return settings, False
    cleaned = dict(settings)
    cleaned.pop("parent_pin", None)
    return cleaned, True


def _pin_is_default(conn) -> bool:
    return _read_pin_record(conn) is None


def _pin_matches(conn, pin) -> bool:
    if not isinstance(pin, str) or not PIN_PATTERN.match(pin):
        return False
    record = _read_pin_record(conn)
    if record is None:
        return hmac.compare_digest(pin, DEFAULT_PARENT_PIN)
    return _verify_pin_hash(pin, record)


def migrate_legacy_pin(conn) -> None:
    """예전 평문 sc_settings.parent_pin을 해시(_server_pin_hash)로 옮기고 평문은 지운다."""
    row = conn.execute("SELECT value FROM kv WHERE key = 'sc_settings'").fetchone()
    if not row:
        return
    try:
        settings = json.loads(row[0])
    except (TypeError, ValueError):
        return
    if not isinstance(settings, dict) or "parent_pin" not in settings:
        return
    legacy_pin = settings.pop("parent_pin")
    ts = now_iso()
    with conn:
        if (_read_pin_record(conn) is None and isinstance(legacy_pin, str)
                and PIN_PATTERN.match(legacy_pin) and legacy_pin != DEFAULT_PARENT_PIN):
            _upsert_kv(conn, PIN_HASH_KEY, _json_dumps(_hash_pin(legacy_pin)), ts)
        conn.execute(
            "UPDATE kv SET value = ?, updated_at = ? WHERE key = 'sc_settings'",
            (_json_dumps(settings), ts),
        )


@app.after_request
def no_cache_api(resp):
    if request.path.startswith("/api/"):
        resp.headers["Cache-Control"] = "no-store"
    return resp


@app.get("/")
def index():
    return send_from_directory(PUBLIC_DIR, "index.html")


@app.get("/favicon.ico")
def favicon():
    return ("", 204)


@app.get("/api/health")
def health():
    return jsonify({"ok": True})


@app.get("/api/state")
def get_state():
    try:
        conn = connect()
        try:
            migrate_legacy_pin(conn)
            rows = conn.execute("SELECT key, value FROM kv ORDER BY key").fetchall()
            pin_is_default = _pin_is_default(conn)
        finally:
            conn.close()
    except Exception as exc:  # pragma: no cover
        return jsonify({"ok": False, "error": str(exc)}), 500
    state = {}
    for key, raw in rows:
        # 내부 보호 키(_server_*)와 앱 상태가 아닌 키는 내보내지 않는다.
        if not key.startswith("sc_"):
            continue
        try:
            value = json.loads(raw)
        except (TypeError, ValueError):
            value = raw
        if key == "sc_settings":
            value, _ = _strip_parent_pin(value)
        state[key] = value
    return jsonify({"ok": True, "state": state, "pin_is_default": pin_is_default})


@app.put("/api/state")
def put_state():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify({"ok": False, "error": "JSON object body required"}), 400
    # {"state": {...}} 형태도 허용
    if set(body.keys()) == {"state"} and isinstance(body["state"], dict):
        body = body["state"]
    if len(body) > 5000:
        return jsonify({"ok": False, "error": "too many keys"}), 413

    items = []
    for key, value in body.items():
        if not isinstance(key, str) or not key or len(key) > 200:
            return jsonify({"ok": False, "error": "invalid key"}), 400
        items.append((key, value))

    # 보호 키(_server_*) 등 sc_ 밖의 키는 거부하고, sc_settings.parent_pin은 이 경로로 바꿀 수 없다.
    sanitized = []
    for key, value in items:
        if not key.startswith("sc_"):
            return jsonify({"ok": False, "error": "reserved key"}), 400
        if key == "sc_settings":
            if value is not None and not isinstance(value, dict):
                return jsonify({"ok": False, "error": "sc_settings must be an object"}), 400
            if isinstance(value, dict):
                cleaned, had_pin = _strip_parent_pin(value)
                if had_pin and not cleaned:
                    return jsonify({"ok": False, "error": "parent_pin can only be changed via /api/pin/change"}), 400
                value = cleaned
        sanitized.append((key, value))
    items = sanitized

    ts = now_iso()
    try:
        conn = connect()
        try:
            migrate_legacy_pin(conn)
            with conn:
                for key, value in items:
                    if value is None:
                        conn.execute("DELETE FROM kv WHERE key = ?", (key,))
                    else:
                        raw = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
                        conn.execute(
                            "INSERT INTO kv (key, value, updated_at) VALUES (?, ?, ?) "
                            "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
                            (key, raw, ts),
                        )
        finally:
            conn.close()
    except Exception as exc:  # pragma: no cover
        return jsonify({"ok": False, "error": str(exc)}), 500
    return jsonify({"ok": True, "updated": len(items)})


@app.post("/api/pin/verify")
def verify_pin():
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or not isinstance(body.get("pin"), str):
        return jsonify({"ok": False, "error": "JSON object with pin required"}), 400
    pin = body["pin"]
    try:
        conn = connect()
        try:
            migrate_legacy_pin(conn)
            valid = _pin_matches(conn, pin)
        finally:
            conn.close()
    except Exception:  # pragma: no cover
        app.logger.exception("Failed to verify parent PIN")
        return jsonify({"ok": False, "error": "internal server error"}), 500
    return jsonify({"ok": True, "valid": valid})


@app.post("/api/pin/change")
def change_pin():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify({"ok": False, "error": "JSON object body required"}), 400
    current_pin = body.get("current_pin")
    new_pin = body.get("new_pin")
    if not isinstance(new_pin, str) or not PIN_PATTERN.match(new_pin):
        return jsonify({"ok": False, "error": "new_pin must be 4 digits"}), 400
    if not isinstance(current_pin, str):
        return jsonify({"ok": False, "error": "current_pin required"}), 400
    try:
        conn = connect()
        try:
            migrate_legacy_pin(conn)
            if not _pin_matches(conn, current_pin):
                return jsonify({"ok": False, "error": "invalid current pin"}), 403
            ts = now_iso()
            with conn:
                _upsert_kv(conn, PIN_HASH_KEY, _json_dumps(_hash_pin(new_pin)), ts)
        finally:
            conn.close()
    except Exception:  # pragma: no cover
        app.logger.exception("Failed to change parent PIN")
        return jsonify({"ok": False, "error": "internal server error"}), 500
    return jsonify({"ok": True, "pin_is_default": False})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "8090")))
