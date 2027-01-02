#!/bin/sh
# 컨테이너는 root로 켜져서 데이터 폴더의 소유자만 맞추고, 앱은 곧바로 비특권 사용자(10001)로 실행한다.
# ./data는 바인드 마운트라 이미지 안의 권한이 적용되지 않고, 예전 버전이 만든 DB는 root 소유로 남아 있다.
set -e

if [ "$(id -u)" = "0" ]; then
  find /data ! \( -user 10001 -group 10001 \) -exec chown -h 10001:10001 {} + \
    || echo "경고: /data 소유자를 바꾸지 못했습니다. 저장이 실패하면 호스트에서 sudo chown -R 10001:10001 data 를 실행하세요." >&2
  export HOME=/tmp
  exec setpriv --reuid=10001 --regid=10001 --clear-groups --no-new-privs "$@"
fi

# docker run --user 처럼 이미 다른 사용자로 켜졌으면 그대로 실행한다.
exec "$@"
