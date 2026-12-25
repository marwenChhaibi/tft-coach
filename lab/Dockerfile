# The deep-analysis lab. Build from the repository root: docker build -f lab/Dockerfile -t tft-lab .
FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app:/app/lab
COPY lab/requirements.txt /app/lab/requirements.txt
RUN pip install --no-cache-dir -r /app/lab/requirements.txt
COPY tftcoach /app/tftcoach
COPY lab /app/lab
WORKDIR /app/lab
