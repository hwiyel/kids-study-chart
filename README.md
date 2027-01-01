# 아이 학습 체크 · 보상 차트 (Kids Study Chart)

우리 집 아이들의 학습 습관을 체크하고 별(⭐) 포인트·보상으로 이어 주는 **가족용 학습 키오스크 웹앱**입니다.
외부 의존성이 없는 단일 HTML 프론트엔드와 **Docker + SQLite** 동기화 백엔드로 구성되어 있어, 개인 서버(NAS·홈서버·VPS)에 바로 띄워 태블릿·휴대폰·PC에서 함께 쓸 수 있습니다.

- 개인정보 없음 · 외부 CDN/폰트/추적 없음 · 모든 파일이 이 저장소 안에 들어 있습니다.
- 처음 열면 범용 예시(첫째·둘째, 책읽기·숙제·수학)로 시작하고, **관리 탭**에서 이름·과목을 우리 집에 맞게 바꿀 수 있습니다.
- 기본 부모 PIN은 **`0000`** 입니다. 관리 탭에서 바로 바꿔 주세요.

---

## 기능

- **6가지 세계관 테마** — 🚀 우주 · 🦕 공룡 · ⚽ 축구 · 🦄 판타지 · 🏎️ 레이싱 · 🐱 고양이. 아이마다 자기 세계를 고르면 아이 화면의 배경·색·배지·축하 문구·효과음이 테마를 따라 바뀝니다. (차분하게 톤다운된 색감, 라이트/다크 모드 대응)
- **오늘의 할 일 체크** — 반복형(매일/평일/요일별)과 진도형(쪽·문제·단원·강 등 단위) 항목. **필수 진도형 항목도 요일을 고르면 그 요일에만** 오늘 할 일에 나타납니다(선택 진도형은 요일 구분 없이 매일). 부모 화면과 아이 키오스크 화면을 각각 제공합니다.
- **집중 타이머** — 관리 탭에서 항목에 타이머(분)를 설정(0이면 사용 안 함, 10·20·30·45·60분 프리셋 또는 직접 입력)하면 아이 화면 카드에 `⏱ 30분 집중` 버튼이 생깁니다. 누르면 큰 원형 프로그레스 링과 `MM:SS` 카운트다운이 있는 집중 타이머 모달이 열리고, 시작/일시정지·리셋·지금 완료하기를 쓸 수 있어요. 시간이 다 되면 효과음·축하와 함께 해당 항목이 오늘 완료로 자동 체크됩니다. (항목 필드 `timer_minutes`)
- **진도형 · 하루 분량(단순 일일 진도)** — 진도형 항목(쪽·문제·단원·강·Day)은 관리 탭 항목 폼에서 **하루 분량**(`daily_step`, 기본 1, 정수 ≥ 1)을 정해요. 오늘 목표는 ① 부모가 **오늘** 탭에서 그날 직접 지정한 오늘 목표(`daily_target_to`) → ② 없으면 가장 최근 과거 기록의 도달 숫자(`progress_to`) + 하루 분량(예: 어제 3쪽 + 하루 1쪽 → 오늘 4쪽, 어제 10쪽 + 하루 4쪽 → 오늘 14쪽) → ③ 기록이 없는 첫날은 목표 없음(부모가 오늘 목표를 직접 넣거나 아이가 숫자를 기록하면 다음 날부터 자동) 순으로 정해집니다. 요일을 고른 필수 진도형은 그 요일에만 보이고, 요일이 아닌 날에는 목표를 계산하지 않아요. 아이 화면에서 진도형 항목을 체크하면 오늘 목표(자동 계산 또는 부모가 직접 넣은 오늘 목표)가 있을 때 그 지점까지 한 것으로 `progress_to`가 자동 기록되고(목표가 없으면 체크만 기록), 부모는 **오늘** 탭에서 오늘 도달 숫자와 오늘 목표를 더하거나 줄여 고칠 수 있습니다. 아이가 누른 자동 기록(`progress_auto`)은 한 번 더 눌러 풀 수 있지만, 부모가 숫자를 직접 고치면 풀 수 없습니다. (예전 주간 목표 `sc_goals` 데이터가 저장소·SQLite에 남아 있어도 앱은 그냥 무시해요.)
- **주간표 · 달력** — 주간표 탭에서 아이별·항목별 7일 완료 여부와 진도 숫자(오늘 +N단위)·하루 분량을 한눈에 보고, 달력으로 한 달 기록을 조회·수정할 수 있습니다.
- **필수 · 선택 할 일** — 관리 탭에서 항목마다 필수/선택을 고릅니다. 필수 항목(반복형·진도형 모두)은 요일을 고를 수 있고, 고른 요일에만 그날의 필수 항목으로 셉니다. 아이 화면은 필수 항목이 있으면 선택 항목이 없어도 `필수 할 일` 블록을 항상 먼저 보여 주고, `선택 할 일`은 따로 아래에 둡니다. **오늘 진행도**·연속 달성·하루 +10점은 그날의 활성 필수 항목만 기준으로 세며, 선택 항목을 완료해도 별은 늘지 않습니다(선택 항목의 카드·축하 문구에 별 표기를 붙이지 않음). 아이 화면의 축포(폭죽·효과음)와 완료 배너도 그날의 필수 항목을 모두 채운 순간에 터지며, 선택 항목이 남아 있어도 터집니다(이미 필수 100%인 뒤 선택 항목을 더 체크해도 축포가 다시 터지지 않음). 완료 배너는 **오늘 진행도·레벨** 요약 카드 바로 아래, `필수 할 일` 위에 표시되고, 화면 가운데 축하 팝업 없이 하단 토스트로 알립니다.
- **별 포인트 · 레벨 · 연속 달성** — 항목별 개별 별 대신 하루 필수 항목을 모두 완료한 날마다 +10점이 쌓이고, 9단계 레벨과 🔥 연속 달성 일수를 함께 보여 줍니다. 레벨은 쓴 별과 무관하게 지금까지 모은 별(누적 별) 기준입니다. 필수 항목을 추가·수정(필수/선택, 요일)하거나 끄기·삭제해도 **바뀐 규칙은 그날부터만** 적용되고, 어제까지의 별·레벨·연속 달성은 그대로 유지됩니다. 예전에 항목을 추가해서 사라졌던 별도 항목 id에 든 추가 시각을 기준으로 다시 셉니다.
- **별 적립 히스토리** — 아이 화면의 **레벨 카드**를 누르면 별이 쌓인 날이 달별로, 최근 날짜부터 나옵니다. 날짜마다 필수 완료 +10과 칭찬 별을 나눠 보여 주고 그날까지의 누적 별을 함께 적습니다(보상에 쓴 별이 있으면 쓴 별·남은 별도 표시). 별도로 저장하는 값은 없고 누적 별과 같은 기준으로 기록에서 계산합니다.
- **쉬는 날(Day Off)** — 가족 공통으로 정하는 쉬는 날입니다(아이별 개별 설정 없음). 부모 **오늘** 탭의 **`오늘 쉬는 날`** 원터치 토글로 오늘을 바로 쉬는 날로 정하거나 풀 수 있고, **달력** 탭에서 날짜를 고르면 날짜 패널의 **`이 날 쉬는 날`** 토글로 미래 날짜(크리스마스·새해·가족여행 등)를 미리 지정·해제할 수 있습니다. 둘 다 선택 메모(예: `크리스마스`)를 곁들일 수 있으나 입력을 강제하지 않습니다. **쉬는 날 규칙**: ① 쉬는 날은 별(⭐) 기본 0점이고 연속 달성 스트릭을 끊지 않고 건너뜁니다(일수는 늘지 않음, 하루만이 아니라 여행처럼 여러 날 연속이어도 이어짐). ② 쉬는 날에도 아이가 자발적으로 그날 필수 항목을 모두 완료하면 평소처럼 **+10⭐ · 연속 +1일**이 정상 반영됩니다. ③ 쉬는 날이 아닌 빈 날은 기존처럼 스트릭이 끊깁니다. 아이 화면에는 요약 카드 아래 `🌙 오늘은 쉬는 날` 안내 배너(메모가 있으면 메모, 없으면 `푹 쉬어도 연속 기록은 이어져요!`)가 뜨지만 오늘 할 일 목록은 그대로 남아 자발적으로 체크할 수 있고, 달력 셀과 주간표 날짜 칸에는 작은 `쉼` 배지가 붙습니다. `sc_day_offs`로 SQLite에 동기화되며 JSON 내보내기에도 `day_offs`로 포함됩니다.
- **부모 전용 추가 칭찬 포인트(+1)** — 부모 화면 **오늘** 탭의 아이 카드에 있는 `🌟 칭찬 별` 바에서 `+1 칭찬` 버튼을 누를 때마다 그 아이의 별이 +1점씩 추가됩니다. 바로 옆 `−1` 버튼으로 오늘 누른 것만 되돌릴 수 있고, `오늘 +N · 누적 +N`으로 오늘 준 만큼과 전체 보너스를 보여 줍니다. 추가 점수는 누적 별·보유 별·레벨·가족 공동 목표·보상 상점 차감에 그대로 반영되고 `sc_bonus_points`(날짜·아이별 기록)로 SQLite에 동기화됩니다. 아이 화면에는 버튼·조작 UI가 전혀 보이지 않습니다.
- **보상 상점** — 아이가 모은 별로 보상을 요청하면 부모가 승인/거절. 승인하면 별이 차감됩니다.
- **가족 공동 목표** — 가족이 함께 모은 별로 채우는 팀 목표.
- **부모 PIN 관리** — 아이 화면에서 부모 화면으로 돌아올 때 PIN 확인. 기본 PIN은 `0000`.
- **관리 탭** — 아이 추가·수정·삭제, 항목 추가·수정·삭제, 보상 상점 편집, 아이별 테마, 가족 목표, PIN 변경, JSON/CSV 내보내기, JSON 백업 가져오기(복원).
- **기기 간 자동 동기화** — Docker 서버에서는 모든 변경이 SQLite에 바로 저장되고 다른 기기와 자동으로 맞춰집니다. 정적 파일로만 열면 이 브라우저(localStorage)에만 저장됩니다.

---

## 빠른 시작 (Docker)

```bash
git clone https://github.com/hwiyel/kids-study-chart.git
cd kids-study-chart
mkdir -p data
sudo chown -R 10001:10001 data
docker compose up -d
```

컨테이너는 비특권 사용자(UID/GID `10001`)로 실행됩니다. 데이터 폴더(`./data`)는 바인드 마운트라 이미지 안 권한이 적용되지 않으므로, 위처럼 호스트에서 소유자를 맞춰야 합니다. **기존 설치를 업데이트할 때도** 컨테이너를 내린 뒤 `sudo chown -R 10001:10001 data`를 한 번 실행하세요. 지금까지 root로 만들어진 DB 파일은 그대로 두면 새 컨테이너가 쓰지 못해 저장이 실패합니다.

브라우저에서 `http://<서버 IP>:18090` 을 엽니다.

| 항목 | 값 |
| --- | --- |
| 접속 주소 | `http://<서버 IP>:18090` |
| 기본 부모 PIN | `0000` (관리 탭 → 부모 PIN, 또는 우측 상단 ⚙) |
| 데이터 파일 | `./data/study_chart.db` (컨테이너 안 `/data/study_chart.db`, 소유자 UID/GID `10001`) |
| 타임존 | `TZ=Asia/Seoul` |

처음 열면 범용 예시 데이터가 채워집니다. **관리 탭**에서

1. 아이 관리 → 이름·메모·색을 우리 아이로 수정하거나 아이를 추가/삭제
2. 각 아이 카드에서 과목 항목을 추가·수정·끄기·삭제
3. 부모 PIN을 `0000`에서 다른 숫자로 변경

하면 바로 우리 집 학습 체크판이 됩니다.

### Docker 없이 실행

```bash
pip install -r requirements.txt
DB_PATH=./data/study_chart.db gunicorn -w 1 --threads 4 --worker-class gthread -b 0.0.0.0:8090 server:app
```

### 정적 파일로만 쓰기

`public/index.html` 을 그대로 열거나 아무 정적 호스팅에 올려도 됩니다. 서버 API가 없으면 자동으로 이 브라우저(localStorage) 저장 모드로 동작합니다.

---

## HTTP API

| 메서드 | 경로 | 설명 |
| --- | --- | --- |
| `GET` | `/` | 앱 페이지(`public/index.html`) |
| `GET` | `/api/health` | 상태 확인 → `{"ok": true}`. DB 파일을 열 수 없거나 테이블이 없으면 `503`과 `{"ok": false}`(새로 설치한 뒤 앱을 한 번 열기 전에도 503) |
| `GET` | `/api/state` | 앱 상태(`sc_*` 키만) → `{"ok": true, "state": {키: 값, ...}, "versions": {키: 버전, ...}, "pin_is_default": bool}`. `parent_pin`·`_server_*` 내부 키는 내려주지 않습니다. |
| `PUT` | `/api/state` | 키-값 upsert. 값이 `null`이면 해당 키 삭제 → `{"ok": true, "updated": N, "versions": {키: 새 버전, ...}}`(삭제한 키는 `0`). 본문에 `"base_versions": {키: 버전}`을 넣으면 현재 버전과 다를 때 아무것도 쓰지 않고 `409 conflict`를 돌려줍니다. `sc_*` 외 키는 400 `reserved key`, `sc_settings.parent_pin`은 저장하지 않습니다(PIN은 `/api/pin/change`로만 변경). |
| `POST` | `/api/pin/verify` | `{"pin": "1234"}` → `{"ok": true, "valid": true/false}`. 서버 해시(또는 아직 안 바꿨으면 기본 `0000`)와 비교 |
| `POST` | `/api/pin/change` | `{"current_pin": "0000", "new_pin": "1234"}` → `{"ok": true, "pin_is_default": false}`. 현재 PIN이 틀리면 403 |

```bash
curl http://localhost:8090/api/health
# {"ok":true}

curl http://localhost:8090/api/state
# {"ok":true,"state":{"sc_children":[...],"sc_items":[...], ...}}

curl -X PUT http://localhost:8090/api/state \
  -H 'Content-Type: application/json' \
  -d '{"sc_children":[{"id":"c_first","name":"첫째","note":"초등","color":"#3B6FD8","sort_order":0}]}'
# {"ok":true,"updated":1}
```

- SQLite 테이블: `kv(key TEXT PRIMARY KEY, value TEXT NOT NULL, updated_at TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1)` — 예전 DB는 기동 후 첫 요청 때 `version` 컬럼이 자동으로 추가됩니다.
- DB 경로는 환경변수 `DB_PATH` 로 바꿀 수 있습니다. (기본값 `/data/study_chart.db`)
- **부모 PIN 저장**: 서버는 PIN을 평문으로 저장·반환하지 않습니다. `kv`의 보호 키 `_server_pin_hash`에 PBKDF2-HMAC-SHA256(랜덤 salt, 120,000회) 해시만 저장하고, `/api/pin/verify`·`/api/pin/change`로만 검증·변경합니다. 예전 DB에 `sc_settings.parent_pin` 평문이 있으면 기동 후 첫 요청·PIN 요청 때 자동으로 해시로 옮기고 평문을 지웁니다(기본값 `0000`이면 해시 없이 기본 PIN으로 유지). JSON 내보내기(`buildExportJSON`)에도 `parent_pin`은 포함되지 않습니다.
- 요청 본문 크기 상한은 환경변수 `MAX_CONTENT_LENGTH`(바이트, 기본 `5242880` = 5MB), 키 하나의 값 크기 상한은 `MAX_VALUE_BYTES`(바이트, 기본 `524288` = 512KB)입니다. 넘으면 `413`과 `{"ok": false, "error": "payload too large"}`(또는 `"value too large"`)를 돌려줍니다.
- 잘못된 JSON·형식은 `400`, 서버 내부 오류는 `500`과 `{"ok": false, "error": "internal server error"}`로만 응답합니다. 오류 상세(트레이스백)는 서버 로그에만 남습니다.
- 프론트엔드는 로드 시 `GET /api/state`, 변경 시 180ms 디바운스로 `PUT /api/state`, 창 포커스/15초 주기로 `GET` 을 호출해 다른 기기의 변경을 반영합니다. 저장할 때는 알고 있는 키별 버전(`base_versions`)을 함께 보내고, 다른 기기가 먼저 바꿨으면 서버가 `409`로 거절합니다. 그러면 최신 상태를 받아 기록은 (날짜·아이·항목) 단위로, 그 밖의 목록은 id 단위로, 설정류는 키 단위로 병합해 다시 보내므로 동시 체크가 서로를 덮지 않습니다. 단, 한쪽이 지우고 다른 쪽이 고친 항목은 고친 쪽이 남습니다.

---

## 백업

모든 기록은 `./data/study_chart.db` 파일 하나에 들어 있습니다. 주기적으로 복사해 두세요.

관리 탭에서 내보낸 JSON 백업은 같은 관리 탭의 **JSON 가져오기**로 다시 불러올 수 있습니다. 가져오면 아이·항목·기록·쉬는 날·보상 상점이 백업 내용으로 바뀌고(서버 동기화 중이면 서버에도 반영), 부모 PIN은 백업 파일에 들어 있지 않아 지금 PIN이 그대로 유지됩니다.

```bash
sqlite3 data/study_chart.db ".backup 'backup-$(date +%F).db'"
```

---

## 리버스 프록시 · HTTPS · 외부 접근 팁

부모 PIN은 아이가 부모 화면으로 못 들어가게 막는 **자녀 보호용 잠금**이지, 인터넷에 열어 둘 인증 수단이 아닙니다. 외부에 공개할 때는 반드시 HTTPS와 접근 제어를 함께 두세요.

> 참고: 부모 PIN은 서버에 해시로만 저장되고 `/api/state` 응답에 나오지 않습니다. `/api/state`와 `/api/pin/*`는 기본적으로 인증이 없는 가족용 API이지만, 환경변수 `APP_API_TOKEN`을 설정하면 토큰 인증을 켤 수 있습니다(아래 참고). 4자리 PIN은 추측하기 쉬운 자녀 잠금용이니, 공개 호스트에서는 토큰이나 VPN·Access List 같은 접근 제한을 함께 두세요.

### 선택적 API 토큰 인증 (`APP_API_TOKEN`)

서버 환경변수 `APP_API_TOKEN`에 긴 임의 문자열을 넣으면 `/api/state`와 `/api/pin/*` 요청에 `Authorization: Bearer <토큰>` 헤더가 필요해집니다(`/api/health`는 데이터가 없어 그대로 열려 있습니다). 설정하지 않으면 기존처럼 인증 없이 동작합니다.

```bash
APP_API_TOKEN='길고-임의의-문자열' docker compose up -d
```

- 각 기기에서 앱을 처음 열면 토큰 입력 화면이 뜹니다. 입력한 토큰은 그 기기 브라우저(localStorage)에만 저장되고, 이후 자동으로 붙습니다. 관리 탭 → 데이터 저장·동기화에서 바꾸거나 지울 수 있습니다.
- 토큰이 없거나 틀리면 조용히 로컬 모드로 떨어지지 않고 인증 실패 상태로 표시되며, 밀린 변경은 토큰을 고친 뒤 이어서 동기화됩니다.
- 토큰을 아는 기기는 가족 데이터 전체를 읽고 쓸 수 있습니다. 기기 브라우저 저장소를 볼 수 있는 사람은 토큰도 볼 수 있으니, 공용 기기에서는 쓰지 마세요. HTTPS 없이 토큰을 보내면 네트워크에서 그대로 보일 수 있습니다.

### Caddy (자동 HTTPS)

```caddyfile
study.example.com {
    reverse_proxy localhost:18090
}
```

### Nginx

```nginx
server {
    listen 443 ssl;
    server_name study.example.com;

    ssl_certificate     /etc/letsencrypt/live/study.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/study.example.com/privkey.pem;

    location / {
        proxy_pass http://127.0.0.1:18090;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

### 외부에 노출하지 않고 쓰기

- **Tailscale / WireGuard** 같은 VPN·메시 망으로 가족 기기만 접속하게 하면 공인 포트를 열 필요가 없습니다.
- 공유기 포트 포워딩을 쓸 때는 HTTPS(TLS)와 함께 Nginx/Caddy의 Basic Auth 등 추가 인증을 권장합니다.

---

## 태블릿 홈 화면에 추가 (키오스크처럼 쓰기)

- **iPad / iPhone (Safari)** — 공유(↑) → **홈 화면에 추가**
- **Android (Chrome)** — 우측 상단 ⋮ → **홈 화면에 추가**

홈 화면 아이콘으로 열면 주소창 없는 전체 화면으로 떠서 아이가 쓰기 편합니다. 태블릿의 화면 고정(키오스크 모드)·자동 잠금 해제 설정을 함께 써 두면 더 편리합니다.

---

## 테스트

별 적립·지난 별 보존·별 적립 히스토리와 서버의 저장·불러오기를 확인합니다. Python 3와 Node.js 22 이상이 필요하고, 처음 한 번 준비합니다.

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
npm ci
```

그다음부터는 한 줄이면 됩니다.

```bash
npm test
```

- `tests/test_server.py` — `server.py` API(저장·삭제·거부·재시작·PIN)
- `tests/stars.test.js` · `tests/storage.test.js` — `public/index.html` 안의 계산·저장 로직을 그대로 꺼내 실행
- `tests/app.test.js` — 화면을 가상 브라우저(jsdom)로 열고 임시 서버에 이어, 버튼을 누른 결과를 확인
- 임시 폴더의 DB와 지어낸 데이터만 쓰므로 `./data`의 기록은 건드리지 않습니다. 테스트용 패키지는 앱이나 Docker 이미지에 들어가지 않습니다.
- `main`에 올리거나 PR을 열면 GitHub Actions(`.github/workflows/test.yml`)가 같은 명령을 실행합니다.

---

## 프로젝트 구조

```text
.
├── public/
│   └── index.html        # 프론트엔드 (단일 파일, 외부 의존성 없음)
├── server.py             # Flask + SQLite 동기화 API
├── tests/                # 자동 테스트 (별 계산 · 저장 · 화면 · 서버)
├── requirements.txt      # flask>=3.0, gunicorn>=21.0
├── requirements-dev.txt  # 테스트용 pytest
├── package.json          # 테스트용 jsdom (앱은 쓰지 않음)
├── Dockerfile            # python:3.12-slim, 포트 8090
├── docker-compose.yml    # 18090:8090, ./data:/data, TZ=Asia/Seoul
├── .gitignore
├── .dockerignore
└── README.md
```

## 데이터 저장 키 (localStorage / SQLite kv)

| 키 | 내용 |
| --- | --- |
| `sc_seeded` | 최초 시드 완료 표시 |
| `sc_children` | 아이 목록(이름·메모·색) |
| `sc_items` | 학습 항목(반복형·진도형, 요일·단위·하루 분량 `daily_step`·필수/선택 `required`·타이머 분 `timer_minutes`·추가한 날 `start_date`·지난 규칙 `rule_log`) |
| `sc_removed_items` | 삭제한 항목의 별 계산용 흔적(필수 여부·요일·완료 날짜 `done_dates`만, 이름·숫자·메모 없음) — 삭제해도 지난 별이 바뀌지 않게 한다 |
| `sc_rec_YYYY-MM-DD` | 날짜별 기록(도달 숫자 `progress_to`·오늘 목표 `daily_target_to`·자동 기록 `progress_auto`) |
| `sc_settings` | 주간 시작 요일·보상 상점/가족 목표 사용 여부 (부모 PIN은 서버 해시 `_server_pin_hash`로 분리 저장) |
| `sc_themes` | 아이별 세계관 테마 |
| `sc_rewards` · `sc_reward_reqs` | 보상 상점·요청 |
| `sc_family_goal` | 가족 공동 목표 |
| `sc_bonus_points` | 부모가 준 추가 칭찬 포인트(+1) 기록 — `[{ id, child_id, date, delta, created_at }]` |
| `sc_day_offs` | 쉬는 날(가족 공통) — `{ "YYYY-MM-DD": "메모" }`. 키가 있으면 그날이 쉬는 날이고 값은 선택 메모(빈 문자열 `""`도 쉬는 날). 없으면 `{}`로 동작 |
| `sc_kid_sound` | 아이 화면 효과음 설정 |

> 예전 주간 목표(`sc_goals`) 키가 저장소·SQLite에 남아 있어도 앱은 더 이상 읽지 않고 그냥 무시합니다.
