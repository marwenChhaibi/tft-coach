# TFT coach API. Build from the repo root: docker build -f backend/Dockerfile -t tft-coach-api .
# It imports the tftcoach package as is; it reads the recorders and data/ (mount them read-only) and writes
# only the notes after a game, in TFT_NOTES_DIR (/notes).
FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app:/app/backend \
    TFT_DATA_DIR=/data TFT_ACADEMY_DB=/academy/tft-events.db TFT_METATFT_DIR=/metatft
COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir -r /app/backend/requirements.txt
COPY tftcoach /app/tftcoach
COPY tests /app/tests
COPY backend /app/backend
WORKDIR /app/backend
EXPOSE 8765
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8765"]
