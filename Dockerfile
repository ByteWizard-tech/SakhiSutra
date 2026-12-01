# One process: Core API + dashboard + Telegram bot (python -m app). SQLite lives on the /data volume.
FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOST=0.0.0.0 PORT=8000 STORE=sqlite SQLITE_PATH=/data/sakhisutra.db SARVAM_CACHE_DIR=/data/sarvam_cache
WORKDIR /app
# ffmpeg: Channel's voice output may convert audio; text replies work without it
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY core core
COPY shared shared
COPY channel channel
COPY dashboard dashboard
COPY db db
COPY demo demo
COPY app.py .
RUN useradd --create-home --uid 10001 sakhi && mkdir -p /data/sarvam_cache && chown -R sakhi:sakhi /data && chmod -R u+rwX /data
USER sakhi
VOLUME /data
EXPOSE 8000
HEALTHCHECK --interval=60s --timeout=5s CMD python -c "import urllib.request,os;urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"PORT\"]}/healthz')"
CMD ["python", "-m", "app"]
