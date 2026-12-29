FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY scripts ./scripts
COPY knowledge ./knowledge

RUN mkdir -p /app/data /app/logs

EXPOSE 8000

CMD ["sh", "-c", "python -m scripts.init_database && python -m scripts.seed_products && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
