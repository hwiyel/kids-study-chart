FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TZ=Asia/Seoul \
    DB_PATH=/data/study_chart.db

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY server.py ./
COPY public ./public

RUN mkdir -p /data
VOLUME ["/data"]
EXPOSE 8090

CMD ["gunicorn", "-w", "1", "--threads", "4", "--worker-class", "gthread", "-b", "0.0.0.0:8090", "server:app"]
