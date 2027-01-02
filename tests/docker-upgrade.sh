#!/bin/sh
# 사용법: sh tests/docker-upgrade.sh <이미지>
# 예전 버전이 root로 만든 DB(version 컬럼 없음) 위에 새 이미지를 띄워, 읽기·쓰기와 실행 사용자를 확인한다.
set -eu
image=$1
dir=$(mktemp -d)
chmod 755 "$dir"
name=study-chart-upgrade-test
trap 'docker logs "$name" 2>&1 | tail -20; docker rm -f "$name" >/dev/null 2>&1' EXIT

docker run --rm --entrypoint python -v "$dir:/data" "$image" -c '
import sqlite3
c = sqlite3.connect("/data/study_chart.db")
c.execute("PRAGMA journal_mode=WAL")
c.execute("CREATE TABLE kv (key TEXT PRIMARY KEY, value TEXT NOT NULL, updated_at TEXT NOT NULL)")
c.execute("INSERT INTO kv VALUES (?, ?, ?)", ("sc_items", "[1]", ""))
c.commit()
'
test "$(stat -c %u "$dir/study_chart.db")" = 0

docker run -d --name "$name" -p 127.0.0.1:18091:8090 -v "$dir:/data" "$image" >/dev/null
url=http://127.0.0.1:18091/api/state
curl -fsS --retry 20 --retry-delay 1 --retry-all-errors "$url" | grep -q '"sc_items":\[1\]'
curl -fsS -X PUT -H 'Content-Type: application/json' -d '{"sc_items":[2]}' "$url" | grep -q '"ok":true'
curl -fsS "$url" | grep -q '"sc_items":\[2\]'
curl -fsS http://127.0.0.1:18091/api/health | grep -q '"ok":true'

docker exec "$name" grep -E '^Uid:[[:space:]]+10001[[:space:]]+10001' /proc/1/status
test "$(stat -c %u "$dir/study_chart.db")" = 10001
echo "통과: 예전 데이터가 남아 있고, 비특권 사용자로 저장된다"
