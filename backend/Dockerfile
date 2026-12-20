FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000

WORKDIR /app/backend

# System runtime libraries required by OpenCV, Ultralytics, and Eclipse SUMO
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 \
    libglib2.0-0 \
    libgomp1 \
    libxext6 \
    libsm6 \
    libxrender1 \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir torch torchvision --index-url https://download.pytorch.org/whl/cpu && \
    pip install --no-cache-dir -r requirements.txt && \
    pip install --no-cache-dir psycopg2-binary==2.9.10

COPY backend/ /app/backend/
COPY scripts/download_models.py /app/scripts/download_models.py
COPY sample_data/ /app/sample_data/

# Pre-download yolov8n.pt weights at build time by default for Render/cloud containers
ARG DOWNLOAD_YOLO=true
RUN if [ "$DOWNLOAD_YOLO" = "true" ]; then python /app/scripts/download_models.py; fi

RUN mkdir -p /app/backend/data/storage /app/backend/data/simulations /app/backend/data/ultralytics /app/backend/models

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=10s --start-period=20s --retries=3 \
    CMD curl -fsS http://127.0.0.1:${PORT}/api/health || exit 1

CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
