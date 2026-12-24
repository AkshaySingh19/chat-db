# syntax=docker/dockerfile:1

# Stage 1: install Python dependencies into a virtual environment
FROM python:3.11-slim AS deps
WORKDIR /app
ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
COPY requirements.txt ./
RUN python -m venv /opt/venv \
    && /opt/venv/bin/pip install --upgrade pip \
    && /opt/venv/bin/pip install -r requirements.txt

# Stage 2: small runtime image with only the app, the UI and the virtual environment
FROM python:3.11-slim AS runtime
ENV PATH="/opt/venv/bin:$PATH" \
    HOME=/home/appuser \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
WORKDIR /app

RUN groupadd --system appgroup \
    && useradd --system --gid appgroup --create-home appuser

COPY --from=deps /opt/venv /opt/venv
COPY --chown=appuser:appgroup app ./app
COPY --chown=appuser:appgroup ui ./ui

USER appuser
EXPOSE 8000 8501

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import os, urllib.request; ui = os.environ.get('APP_ROLE') == 'ui'; path = '/_stcore/health' if ui else '/health'; port = os.environ.get('PORT') or ('8501' if ui else '8000'); urllib.request.urlopen(f'http://127.0.0.1:{port}{path}', timeout=3)"

# APP_ROLE=ui runs the Streamlit interface; otherwise the FastAPI service.
CMD ["sh", "-c", "if [ \"$APP_ROLE\" = \"ui\" ]; then exec streamlit run ui/streamlit_app.py --server.port \"${PORT:-8501}\" --server.address 0.0.0.0 --server.headless true --browser.gatherUsageStats false; else exec uvicorn app.main:app --host 0.0.0.0 --port \"${PORT:-8000}\"; fi"]
