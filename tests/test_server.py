"""server.py의 저장·불러오기 테스트. 임시 폴더의 DB만 쓰고 실제 데이터는 건드리지 않는다."""
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

import server

RECORD = {"id": "rec_1", "child_id": "k1", "item_id": "i1", "date": "2026-03-17", "status": "done",
          "progress_to": 12, "memo": "가나다 \"따옴표\" ⭐"}


@pytest.fixture
def db_file(tmp_path, monkeypatch):
    path = tmp_path / "data" / "test.db"
    monkeypatch.setenv("DB_PATH", str(path))
    return path


@pytest.fixture
def client(db_file):
    return server.app.test_client()


def load(client):
    res = client.get("/api/state")
    assert res.status_code == 200
    return res.get_json()["state"]


def save(client, body):
    res = client.put("/api/state", json=body)
    assert res.status_code == 200, res.get_json()
    return res.get_json()


def raw_rows(db_file):
    conn = sqlite3.connect(db_file)
    try:
        return dict(conn.execute("SELECT key, value FROM kv").fetchall())
    finally:
        conn.close()


# ---------- 저장하고 다시 불러오기 ----------

def test_saved_state_comes_back_unchanged(client):
    body = {
        "sc_seeded": "1",
        "sc_children": [{"id": "k1", "name": "첫째", "sort_order": 0}],
        "sc_rec_2026-03-17": [RECORD],
        "sc_day_offs": {"2026-03-01": ""},
        "sc_removed_items": [],
    }
    res = save(client, body)
    assert res["updated"] == 5
    assert res["versions"] == {k: 1 for k in body}
    assert load(client) == body


def test_saving_one_key_keeps_the_others(client):
    save(client, {"sc_rec_2026-03-16": [], "sc_rec_2026-03-17": [RECORD]})
    changed = [dict(RECORD, progress_to=20)]
    save(client, {"sc_rec_2026-03-17": changed})
    assert load(client) == {"sc_rec_2026-03-16": [], "sc_rec_2026-03-17": changed}


def test_null_deletes_only_that_key(client):
    save(client, {"sc_rec_2026-03-16": [RECORD], "sc_rec_2026-03-17": [RECORD]})
    save(client, {"sc_rec_2026-03-16": None, "sc_rec_2026-01-01": None})
    assert load(client) == {"sc_rec_2026-03-17": [RECORD]}


def test_state_wrapper_is_accepted(client):
    save(client, {"state": {"sc_sound": "0"}})
    assert load(client) == {"sc_sound": "0"}


def test_state_survives_a_server_restart(client, monkeypatch):
    save(client, {"sc_rec_2026-03-17": [RECORD]})
    monkeypatch.setattr(server, "_DB_READY", set())  # 프로세스를 새로 띄운 상태
    assert load(server.app.test_client()) == {"sc_rec_2026-03-17": [RECORD]}


def test_simultaneous_saves_of_different_days_are_all_kept(client):
    days = [f"sc_rec_2026-03-{d:02d}" for d in range(1, 21)]
    load(client)
    with ThreadPoolExecutor(max_workers=4) as pool:
        codes = list(pool.map(
            lambda k: server.app.test_client().put("/api/state", json={k: [RECORD]}).status_code, days))
    assert codes == [200] * len(days)
    assert sorted(load(client)) == days


# ---------- 잘못된 요청은 거부하고, 있던 기록은 그대로 ----------

@pytest.mark.parametrize("kwargs, status", [
    ({"data": "hello", "content_type": "text/plain"}, 400),
    ({"data": "{broken", "content_type": "application/json"}, 400),
    ({"json": ["sc_items"]}, 400),
    ({"json": {"sc_items": [], "other_key": 1}}, 400),
    ({"json": {"sc_items": [], "_server_pin_hash": {}}}, 400),
    ({"json": {"sc_items": [], "sc_" + "x" * 200: 1}}, 400),
    ({"json": {"sc_items": [], "sc_settings": "text"}}, 400),
    ({"json": {f"sc_{i}": 1 for i in range(5001)}}, 413),
], ids=["not-json", "broken-json", "array", "foreign-key", "protected-key", "long-key", "bad-settings", "too-many-keys"])
def test_rejected_request_changes_nothing(client, kwargs, status):
    before = {"sc_items": [{"id": "i1"}], "sc_rec_2026-03-17": [RECORD]}
    save(client, before)
    res = client.put("/api/state", **kwargs)
    assert res.status_code == status
    assert res.get_json()["ok"] is False
    assert load(client) == before


def test_too_large_value_changes_nothing(client, monkeypatch):
    save(client, {"sc_items": [1]})
    monkeypatch.setenv("MAX_VALUE_BYTES", "100")
    assert client.put("/api/state", json={"sc_items": [], "sc_memo": "가" * 40}).status_code == 413
    assert load(client) == {"sc_items": [1]}


def test_too_large_body_changes_nothing(client, monkeypatch):
    save(client, {"sc_items": [1]})
    monkeypatch.setitem(server.app.config, "MAX_CONTENT_LENGTH", 100)
    assert client.put("/api/state", json={"sc_items": ["x" * 200]}).status_code == 413
    assert load(client) == {"sc_items": [1]}


def test_failed_write_is_rolled_back_and_hides_details(client, db_file):
    save(client, {"sc_a": 1})
    conn = sqlite3.connect(db_file)
    conn.execute("CREATE TRIGGER stop BEFORE INSERT ON kv WHEN NEW.key = 'sc_z' "
                 "BEGIN SELECT RAISE(ABORT, 'secret detail'); END")
    conn.commit()
    conn.close()
    res = client.put("/api/state", json={"sc_a": 2, "sc_z": 1})
    assert res.status_code == 500
    assert res.get_json() == {"ok": False, "error": "internal server error"}
    assert load(client) == {"sc_a": 1}


# ---------- 상태 확인·페이지 ----------

def test_health_reports_a_missing_database_without_creating_it(client, db_file):
    db_file.parent.mkdir()
    assert client.get("/api/health").status_code == 503
    assert not db_file.exists()
    load(client)
    res = client.get("/api/health")
    assert (res.status_code, res.get_json()) == (200, {"ok": True})


def test_page_is_served_and_api_is_not_cached(client):
    page = client.get("/")
    assert page.status_code == 200
    assert "StudyCheckRewards" in page.get_data(as_text=True)
    assert client.get("/api/state").headers["Cache-Control"] == "no-store"


# ---------- 부모 PIN ----------

def verify(client, pin):
    return client.post("/api/pin/verify", json={"pin": pin}).get_json()["valid"]


def test_pin_change_needs_the_current_pin(client):
    assert client.get("/api/state").get_json()["pin_is_default"] is True
    assert verify(client, "0000") and not verify(client, "4821")
    change = lambda cur, new: client.post("/api/pin/change", json={"current_pin": cur, "new_pin": new}).status_code
    assert change("9999", "4821") == 403
    assert change("0000", "12") == 400
    assert verify(client, "0000")
    assert change("0000", "4821") == 200
    assert verify(client, "4821") and not verify(client, "0000")
    assert client.get("/api/state").get_json()["pin_is_default"] is False


def test_pin_never_leaves_the_server_and_state_cannot_change_it(client, db_file):
    load(client)
    client.post("/api/pin/change", json={"current_pin": "0000", "new_pin": "4821"})
    save(client, {"sc_settings": {"week_start_day": 1, "parent_pin": "1111"}})
    assert verify(client, "4821") and not verify(client, "1111")
    assert load(client) == {"sc_settings": {"week_start_day": 1}}
    assert "parent_pin" not in raw_rows(db_file)["sc_settings"]


def test_old_plain_pin_is_moved_to_a_hash(client, db_file):
    server.init_db()
    conn = sqlite3.connect(db_file)
    conn.execute("INSERT INTO kv (key, value, updated_at) VALUES ('sc_settings', ?, '')",
                 (json.dumps({"week_start_day": 0, "parent_pin": "4821"}),))
    conn.commit()
    conn.close()
    assert load(client) == {"sc_settings": {"week_start_day": 0}}
    assert verify(client, "4821") and not verify(client, "0000")
    assert "parent_pin" not in raw_rows(db_file)["sc_settings"]


# ---------- Docker 비특권 실행 (#10) ----------

def test_container_drops_root_before_starting_the_app():
    # 실제 컨테이너 동작은 Docker가 있어야 볼 수 있어, 여기서는 전환 단계가 빠지지 않았는지만 지킨다
    root = Path(__file__).resolve().parent.parent
    dockerfile = (root / "Dockerfile").read_text(encoding="utf-8")
    entry = (root / "docker-entrypoint.sh").read_text(encoding="utf-8")
    assert 'ENTRYPOINT ["sh", "/app/docker-entrypoint.sh"]' in dockerfile
    assert "useradd -u 10001" in dockerfile
    assert "exec setpriv --reuid=10001 --regid=10001 --clear-groups" in entry


# ---------- 동시 수정 감지 (낙관적 잠금, #2) ----------

def test_versions_grow_on_each_write_and_reset_on_delete(client):
    assert save(client, {"sc_items": [1]})["versions"] == {"sc_items": 1}
    assert save(client, {"sc_items": [2]})["versions"] == {"sc_items": 2}
    got = client.get("/api/state").get_json()
    assert got["versions"] == {"sc_items": 2}
    assert save(client, {"sc_items": None})["versions"] == {"sc_items": 0}
    assert client.get("/api/state").get_json()["versions"] == {}


def test_stale_base_version_conflicts_and_writes_nothing(client):
    save(client, {"sc_rec_2026-03-17": [RECORD], "sc_items": [{"id": "i1"}]})
    # 다른 기기가 먼저 같은 날짜를 바꿨다(버전 1 -> 2)
    save(client, {"sc_rec_2026-03-17": [dict(RECORD, progress_to=20)]})
    res = client.put("/api/state", json={
        "sc_rec_2026-03-17": [dict(RECORD, progress_to=99)],
        "sc_items": [{"id": "i2"}],
        "base_versions": {"sc_rec_2026-03-17": 1, "sc_items": 1},
    })
    assert res.status_code == 409
    body = res.get_json()
    assert body["error"] == "conflict" and body["keys"] == ["sc_rec_2026-03-17"]
    assert body["versions"]["sc_rec_2026-03-17"] == 2
    state = load(client)
    assert state["sc_rec_2026-03-17"][0]["progress_to"] == 20, "충돌한 키는 덮지 않는다"
    assert state["sc_items"] == [{"id": "i1"}], "충돌이 있으면 다른 키도 함께 쓰지 않는다(원자적)"
    assert "base_versions" not in state, "base_versions 자체는 저장하지 않는다"


def test_base_version_zero_means_the_key_must_not_exist_yet(client):
    save(client, {"sc_rec_2026-03-17": [RECORD]})
    res = client.put("/api/state", json={"sc_rec_2026-03-17": [], "base_versions": {"sc_rec_2026-03-17": 0}})
    assert res.status_code == 409
    res = client.put("/api/state", json={"sc_rec_2026-03-18": [], "base_versions": {"sc_rec_2026-03-18": 0}})
    assert res.status_code == 200
    assert res.get_json()["versions"] == {"sc_rec_2026-03-18": client.get("/api/state").get_json()["versions"]["sc_rec_2026-03-18"]}


def test_matching_base_version_and_missing_base_both_save(client):
    save(client, {"sc_items": [1]})
    res = client.put("/api/state", json={"sc_items": [2], "base_versions": {"sc_items": 1}})
    assert res.status_code == 200 and res.get_json()["versions"] == {"sc_items": 2}
    # base_versions가 없는 구버전 클라이언트는 검사 없이 저장된다
    assert save(client, {"sc_items": [3]})["versions"] == {"sc_items": 3}
    assert client.put("/api/state", json={"sc_items": [], "base_versions": {"sc_items": "1"}}).status_code == 400
    assert load(client) == {"sc_items": [3]}


def test_old_database_without_version_column_is_migrated(client, db_file):
    db_file.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_file)
    conn.execute("CREATE TABLE kv (key TEXT PRIMARY KEY, value TEXT NOT NULL, updated_at TEXT NOT NULL)")
    conn.execute("INSERT INTO kv VALUES ('sc_items', '[1]', '')")
    conn.commit()
    conn.close()
    got = client.get("/api/state").get_json()
    assert got["state"] == {"sc_items": [1]} and got["versions"] == {"sc_items": 1}
    assert save(client, {"sc_items": [2]})["versions"] == {"sc_items": 2}


# ---------- 지웠다 다시 만든 키 (#2) ----------

def test_recreated_key_never_reuses_an_old_version(client):
    old = save(client, {"sc_items": [1]})["versions"]["sc_items"]
    save(client, {"sc_items": None})
    save(client, {"sc_items": [2]})
    res = client.put("/api/state", json={"sc_items": [3], "base_versions": {"sc_items": old}})
    assert res.status_code == 409
    assert load(client) == {"sc_items": [2]}


def test_versions_keep_growing_after_upgrading_an_old_database(client, db_file):
    db_file.parent.mkdir()
    conn = sqlite3.connect(db_file)
    conn.execute("CREATE TABLE kv (key TEXT PRIMARY KEY, value TEXT NOT NULL, updated_at TEXT NOT NULL)")
    conn.execute("INSERT INTO kv VALUES ('sc_items', '[1]', '')")
    conn.commit()
    conn.close()
    old = client.get("/api/state").get_json()["versions"]["sc_items"]
    save(client, {"sc_items": None})
    assert save(client, {"sc_items": [2]})["versions"]["sc_items"] > old


def test_pin_works_on_a_server_that_has_no_database_yet(client):
    assert verify(client, "0000")
