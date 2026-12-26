"""Kids Study Chart — 개인 서버용 동기화 백엔드 (Flask + SQLite).

- public/index.html 정적 서빙
- GET  /api/health  -> {"ok": true}
- GET  /api/state   -> {"ok": true, "state": {key: value, ...}}
- PUT  /api/state   -> 요청 JSON의 키-값을 kv 테이블에 upsert (값이 null이면 삭제)
                        -> {"ok": true, "updated": N}

DB 파일 경로는 환경변수 DB_PATH 로 바꿀 수 있습니다. (기본값: /data/study_chart.db)
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
from datetime import datetime, timedelta, timezone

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
                updated_at TEXT NOT NULL
            )
            """
        )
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
        ensure_db()
        conn = connect()
        try:
            rows = conn.execute("SELECT key, value FROM kv ORDER BY key").fetchall()
        finally:
            conn.close()
    except Exception:  # pragma: no cover
        app.logger.exception("Failed to read state from SQLite")
        return jsonify({"ok": False, "error": "internal server error"}), 500
    state = {}
    for key, raw in rows:
        try:
            state[key] = json.loads(raw)
        except (TypeError, ValueError):
            state[key] = raw
    return jsonify({"ok": True, "state": state})


@app.put("/api/state")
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

    ts = now_iso()
    try:
        ensure_db()
        conn = connect()
        try:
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
    except Exception:  # pragma: no cover
        app.logger.exception("Failed to write state to SQLite")
        return jsonify({"ok": False, "error": "internal server error"}), 500
    return jsonify({"ok": True, "updated": len(items)})


if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "8090")))
