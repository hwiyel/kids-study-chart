"""Kids Study Chart — 개인 서버용 동기화 백엔드 (Flask + SQLite).

- public/index.html 정적 서빙
- GET  /api/health  -> {"ok": true}, DB를 열 수 없거나 kv 테이블이 없으면 503 {"ok": false}
- GET  /api/state   -> {"ok": true, "state": {key: value, ...}, "versions": {key: N, ...},
                         "pin_is_default": bool}
                        (sc_* 키만 반환하고 parent_pin·_server_* 내부 키는 절대 내려보내지 않는다)
- PUT  /api/state   -> 요청 JSON의 키-값을 kv 테이블에 upsert (값이 null이면 삭제)
                        -> {"ok": true, "updated": N, "versions": {key: N, ...}} (삭제한 키는 0)
                        본문에 "base_versions": {key: N}을 넣으면 그 키들의 현재 버전이
                        다를 때 아무것도 쓰지 않고 409 {"ok": false, "error": "conflict",
                        "keys": [...], "versions": {...}}를 돌려준다(동시 수정 감지).
                        base_versions가 없는 키는 검사하지 않는다(구버전 클라이언트 호환).
                        (sc_* 외 키는 400. sc_settings.parent_pin은 무시하며 이 경로로 PIN을 바꿀 수 없다)
- POST /api/pin/verify -> {"pin": "1234"} -> {"ok": true, "valid": bool}
- POST /api/pin/change -> {"current_pin": "0000", "new_pin": "1234"} -> {"ok": true, "pin_is_default": false}

선택적 API 토큰 인증: 환경변수 APP_API_TOKEN을 설정하면 /api/state와 /api/pin/*에
Authorization: Bearer <토큰> (또는 X-API-Token 헤더)이 필요하다. 설정하지 않으면
기존처럼 인증 없이 동작한다(가족용 VPN 등 접근 제어가 따로 있는 배포용).
/api/health는 모니터링용이라 토큰 없이도 열려 있다(데이터를 반환하지 않는다).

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
import threading
from datetime import datetime, timedelta, timezone
from functools import wraps
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory
from werkzeug.exceptions import BadRequest, RequestEntityTooLarge, UnsupportedMediaType

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PUBLIC_DIR = os.path.join(BASE_DIR, "public")
DEFAULT_DB_PATH = "/data/study_chart.db"
DEFAULT_MAX_CONTENT_LENGTH = 5 * 1024 * 1024  # 요청 본문 최대 크기(바이트), 기본 5MB
DEFAULT_MAX_VALUE_BYTES = 512 * 1024  # 키 하나의 값 최대 크기(UTF-8 바이트), 기본 512KB
KST = timezone(timedelta(hours=9))


def _env_int(name: str, default: int, minimum: int = 1) -> int:
    """환경변수를 정수로 읽는다. 없거나 잘못된 값이어도 import 시점에 죽지 않고 기본값을 쓴다."""
    raw = os.environ.get(name)
    if raw is None:
        return default
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return default
    return value if value >= minimum else default


app = Flask(__name__, static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = _env_int("MAX_CONTENT_LENGTH", DEFAULT_MAX_CONTENT_LENGTH)


def max_value_bytes() -> int:
    return _env_int("MAX_VALUE_BYTES", DEFAULT_MAX_VALUE_BYTES)


def db_path() -> str:
    return os.environ.get("DB_PATH", DEFAULT_DB_PATH)


def now_iso() -> str:
    return datetime.now(KST).isoformat(timespec="seconds")


_DB_INIT_LOCK = threading.RLock()
_DB_READY: set[str] = set()


def init_db() -> None:
    """DB 디렉터리·파일을 만들고 WAL과 kv 테이블을 한 번만 준비한다.

    모듈 import 시점이 아니라 ensure_db()(첫 요청) 또는 __main__ 기동 시점에 부릅니다.
    """
    path = db_path()
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    conn = sqlite3.connect(path, timeout=15)
    try:
        conn.execute("PRAGMA busy_timeout=8000")
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS kv (
                key        TEXT PRIMARY KEY,
                value      TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                version    INTEGER NOT NULL DEFAULT 1
            )
            """
        )
        # 예전 DB에는 version 컬럼이 없다 — 동시 수정 감지용으로 한 번만 추가한다.
        cols = {row[1] for row in conn.execute("PRAGMA table_info(kv)").fetchall()}
        if "version" not in cols:
            conn.execute("ALTER TABLE kv ADD COLUMN version INTEGER NOT NULL DEFAULT 1")
        conn.commit()
    finally:
        conn.close()
    with _DB_INIT_LOCK:
        _DB_READY.add(_abs_db_path())


def _abs_db_path() -> str:
    return os.path.abspath(db_path())


def ensure_db() -> None:
    """프로세스·DB 경로당 한 번만 init_db()를 실행한다. DB 파일이 사라졌으면 다시 준비한다."""
    path = _abs_db_path()
    if path in _DB_READY and os.path.exists(path):
        return
    with _DB_INIT_LOCK:
        if path in _DB_READY and os.path.exists(path):
            return
        _DB_READY.discard(path)
        init_db()


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(db_path(), timeout=15)
    conn.execute("PRAGMA busy_timeout=8000")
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


def _upsert_kv(conn, key: str, raw: str, ts: str) -> int:
    """키를 upsert하고 새 버전을 돌려준다(처음 쓰면 1, 덮어쓸 때마다 +1)."""
    row = conn.execute(
        "INSERT INTO kv (key, value, updated_at, version) VALUES (?, ?, ?, 1) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value, "
        "updated_at = excluded.updated_at, version = kv.version + 1 "
        "RETURNING version",
        (key, raw, ts),
    ).fetchone()
    return int(row[0])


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


@app.errorhandler(400)
def bad_request(_exc):
    return jsonify({"ok": False, "error": "bad request"}), 400


@app.errorhandler(413)
def payload_too_large(_exc):
    return jsonify({"ok": False, "error": "payload too large"}), 413


@app.errorhandler(500)
def internal_error(_exc):
    return jsonify({"ok": False, "error": "internal server error"}), 500


def require_api_auth(fn):
    """APP_API_TOKEN이 설정된 경우에만 토큰을 검사한다(미설정 시 기존 동작 유지)."""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        expected = os.environ.get("APP_API_TOKEN", "")
        if expected:
            auth = request.headers.get("Authorization", "")
            token = auth[7:] if auth.startswith("Bearer ") else request.headers.get("X-API-Token", "")
            if not token or not hmac.compare_digest(token, expected):
                return jsonify({"ok": False, "error": "unauthorized"}), 401
        return fn(*args, **kwargs)
    return wrapper


@app.get("/")
def index():
    return send_from_directory(PUBLIC_DIR, "index.html")


@app.get("/favicon.ico")
def favicon():
    return ("", 204)


@app.get("/api/health")
def health():
    """DB 파일을 열 수 있고 kv 테이블이 있는지 확인한다(읽기만 하므로 디스크 꽉 참은 잡지 못한다).

    없는 DB를 새로 만들어 장애를 가리지 않도록 connect()·ensure_db() 대신 mode=rw로 연다.
    """
    try:
        conn = sqlite3.connect(Path(_abs_db_path()).as_uri() + "?mode=rw", uri=True, timeout=5)
        try:
            conn.execute("SELECT 1 FROM kv LIMIT 1").fetchone()
        finally:
            conn.close()
    except Exception:
        app.logger.exception("Health check failed")
        return jsonify({"ok": False}), 503
    return jsonify({"ok": True})


@app.get("/api/state")
@require_api_auth
def get_state():
    try:
        ensure_db()
        conn = connect()
        try:
            migrate_legacy_pin(conn)
            rows = conn.execute("SELECT key, value, version FROM kv ORDER BY key").fetchall()
            pin_is_default = _pin_is_default(conn)
        finally:
            conn.close()
    except Exception:  # pragma: no cover
        app.logger.exception("Failed to read state from SQLite")
        return jsonify({"ok": False, "error": "internal server error"}), 500
    state = {}
    versions = {}
    for key, raw, version in rows:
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
        versions[key] = int(version)
    return jsonify({"ok": True, "state": state, "versions": versions, "pin_is_default": pin_is_default})


@app.put("/api/state")
@require_api_auth
def put_state():
    if not request.is_json:
        return jsonify({"ok": False, "error": "JSON object body required"}), 400
    try:
        if request.content_length is None:
            # chunked 본문은 get_data()가 상한에서 잘린 바이트를 예외 없이 돌려줄 수 있어,
            # 상한만큼 읽은 뒤 한 바이트를 더 시도해 초과(413)를 잡는다.
            limit = app.config.get("MAX_CONTENT_LENGTH")
            if isinstance(limit, int) and limit > 0:
                raw = request.stream.read(limit)
                if len(raw) >= limit:
                    # 한도를 다 채웠으면 더 읽을 때 on_exhausted가 413을 올린다.
                    # (chunked 본문은 Content-Length가 없어 상한을 미리 비교할 수 없다.)
                    request.stream.read(1)
                    raise RequestEntityTooLarge()
            else:
                raw = request.get_data(cache=True)
        else:
            raw = request.get_data(cache=True)
        body = json.loads(raw)
    except RequestEntityTooLarge:
        raise
    except (BadRequest, UnsupportedMediaType, UnicodeDecodeError, ValueError):
        return jsonify({"ok": False, "error": "JSON object body required"}), 400
    if not isinstance(body, dict):
        return jsonify({"ok": False, "error": "JSON object body required"}), 400
    # 동시 수정 검사용 base_versions는 저장할 키가 아니므로 먼저 꺼낸다.
    base_versions = body.pop("base_versions", None)
    if base_versions is not None:
        if not isinstance(base_versions, dict) or any(
            not isinstance(k, str) or not isinstance(v, int) or isinstance(v, bool) or v < 0
            for k, v in base_versions.items()
        ):
            return jsonify({"ok": False, "error": "invalid base_versions"}), 400
    else:
        base_versions = {}
    # {"state": {...}} 형태도 허용
    if set(body.keys()) == {"state"} and isinstance(body["state"], dict):
        body = body["state"]
    if len(body) > 5000:
        return jsonify({"ok": False, "error": "too many keys"}), 413

    items = []
    max_len = max_value_bytes()
    for key, value in body.items():
        if not isinstance(key, str) or not key or len(key) > 200:
            return jsonify({"ok": False, "error": "invalid key"}), 400
        if value is not None:
            try:
                size = len(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
            except (TypeError, ValueError):
                return jsonify({"ok": False, "error": "invalid value"}), 400
            if size > max_len:
                return jsonify({"ok": False, "error": "value too large"}), 413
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
        ensure_db()
        conn = connect()
        try:
            migrate_legacy_pin(conn)
            # 충돌 검사와 쓰기를 한 트랜잭션으로 묶는다(BEGIN IMMEDIATE로 쓰기 락을 먼저 잡음).
            conn.execute("BEGIN IMMEDIATE")
            try:
                current = {}
                conflicts = []
                for key, _value in items:
                    row = conn.execute("SELECT version FROM kv WHERE key = ?", (key,)).fetchone()
                    current[key] = int(row[0]) if row else 0
                    if key in base_versions and base_versions[key] != current[key]:
                        conflicts.append(key)
                if conflicts:
                    conn.rollback()
                    return jsonify({
                        "ok": False, "error": "conflict", "keys": conflicts, "versions": current,
                    }), 409
                new_versions = {}
                for key, value in items:
                    if value is None:
                        conn.execute("DELETE FROM kv WHERE key = ?", (key,))
                        new_versions[key] = 0
                    else:
                        raw = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
                        new_versions[key] = _upsert_kv(conn, key, raw, ts)
                conn.commit()
            except Exception:
                conn.rollback()
                raise
        finally:
            conn.close()
    except Exception:  # pragma: no cover
        app.logger.exception("Failed to write state to SQLite")
        return jsonify({"ok": False, "error": "internal server error"}), 500
    return jsonify({"ok": True, "updated": len(items), "versions": new_versions})


@app.post("/api/pin/verify")
@require_api_auth
def verify_pin():
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or not isinstance(body.get("pin"), str):
        return jsonify({"ok": False, "error": "JSON object with pin required"}), 400
    pin = body["pin"]
    try:
        ensure_db()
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
@require_api_auth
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
        ensure_db()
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
    init_db()
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "8090")))
