FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOST=0.0.0.0 \
    PORT=8080 \
    TT_NO_BROWSER=1 \
    ERP_HTTPS=1 \
    TT_DB=/app/data/school.db

WORKDIR /app

# Copy dependency manifests and install optional Google Antigravity SDK for Smart Owl AI
COPY requirements.txt agent_requirements.txt ./
RUN pip install --no-cache-dir -r agent_requirements.txt

# Copy Python backend modules and static SPA assets
COPY app.py admin_modules.py class9_engine.py database.py db_health.py eduportal_agent.py hs_engine.py scheduler.py tt_intelligence.py v2_engine.py xlsx_writer.py ./
COPY erp ./erp
COPY scripts ./scripts
COPY static ./static

# Ensure persistent volume subdirectories (e.g. /app/data mount on Railway / Cloud Run)
RUN mkdir -p /app/data/vault /app/data/backups

EXPOSE 8080

CMD ["sh", "-c", "mkdir -p /app/data/vault /app/data/backups && exec python app.py --no-browser"]
