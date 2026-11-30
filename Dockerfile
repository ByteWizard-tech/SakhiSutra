# One process: Core API + dashboard + Telegram bot (python -m app). SQLite lives on the /data volume.
FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOST=0.0.0.0 PORT=8000 STORE=sqlite SQLITE_PATH=/data/sakhisutra.db
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY core core
COPY shared shared
COPY channel channel
COPY dashboard dashboard
COPY db db
COPY demo demo
COPY app.py .
RUN useradd --create-home --uid 10001 sakhi && mkdir -p /data && chown sakhi /data
USER sakhi
VOLUME /data
EXPOSE 8000
HEALTHCHECK --interval=60s --timeout=5s CMD python -c "import urllib.request,os;urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"PORT\"]}/healthz')"
CMD ["python", "-m", "app"]
