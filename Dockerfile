FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 TFT_DATA_DIR=/data
COPY tftcoach /app/tftcoach
COPY tests /app/tests
ENTRYPOINT ["python", "-m", "tftcoach"]
