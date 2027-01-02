FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TZ=Asia/Seoul \
    DB_PATH=/data/study_chart.db

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# 고정 UID/GID로 비특권 실행한다. 호스트의 ./data도 같은 번호로 맞춰야 한다(README 참고).
RUN groupadd -g 10001 app \
    && useradd -u 10001 -g app --no-create-home app \
    && mkdir -p /data \
    && chown 10001:10001 /data

COPY --chown=10001:10001 server.py ./
COPY --chown=10001:10001 public ./public

VOLUME ["/data"]
EXPOSE 8090
USER 10001:10001

CMD ["gunicorn", "-w", "1", "--threads", "4", "--worker-class", "gthread", "-b", "0.0.0.0:8090", "server:app"]
