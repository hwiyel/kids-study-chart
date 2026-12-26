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

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PUBLIC_DIR = os.path.join(BASE_DIR, "public")
DEFAULT_DB_PATH = "/data/study_chart.db"
KST = timezone(timedelta(hours=9))

app = Flask(__name__, static_folder=None)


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
    except Exception as exc:  # pragma: no cover
        return jsonify({"ok": False, "error": str(exc)}), 500
    state = {}
    for key, raw in rows:
        try:
            state[key] = json.loads(raw)
        except (TypeError, ValueError):
            state[key] = raw
    return jsonify({"ok": True, "state": state})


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
    except Exception as exc:  # pragma: no cover
        return jsonify({"ok": False, "error": str(exc)}), 500
    return jsonify({"ok": True, "updated": len(items)})


if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "8090")))
