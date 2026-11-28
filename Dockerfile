FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN useradd --create-home --shell /bin/bash appuser

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app/ ./app/
COPY wsgi.py ./wsgi.py
COPY scripts/ ./scripts/

RUN mkdir -p /app/data && chown -R appuser:appuser /app
USER appuser

CMD ["python", "-m", "app.main"]
