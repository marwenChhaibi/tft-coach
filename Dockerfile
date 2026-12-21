FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 TFT_DATA_DIR=/data
# the official Claude SDK, used only by the debrief command (everything else is the standard library)
RUN pip install --no-cache-dir anthropic==2.23.0
COPY tftcoach /app/tftcoach
COPY tests /app/tests
ENTRYPOINT ["python", "-m", "tftcoach"]
