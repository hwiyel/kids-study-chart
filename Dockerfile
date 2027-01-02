FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TZ=Asia/Seoul \
    DB_PATH=/data/study_chart.db

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# 앱은 고정 UID/GID의 비특권 사용자로 실행한다(docker-entrypoint.sh가 /data 소유자를 맞춘 뒤 전환).
RUN groupadd -g 10001 app \
    && useradd -u 10001 -g app --no-create-home app \
    && mkdir -p /data \
    && chown 10001:10001 /data

COPY server.py docker-entrypoint.sh ./
COPY public ./public

VOLUME ["/data"]
EXPOSE 8090

ENTRYPOINT ["sh", "/app/docker-entrypoint.sh"]
CMD ["gunicorn", "-w", "1", "--threads", "4", "--worker-class", "gthread", "-b", "0.0.0.0:8090", "server:app"]
