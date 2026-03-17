FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Системные зависимости (для psycopg2, Pillow, cryptography, healthcheck)
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq-dev \
    gcc \
    libffi-dev \
    libssl-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Python зависимости
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Исходный код
COPY . .

# Права на entrypoint
RUN chmod +x /app/entrypoint.sh

# ── Least Privilege ───────────────────────────────────────────────────────────
# Запуск от root внутри контейнера нарушает принцип минимальных привилегий.
# Непривилегированный пользователь ограничивает ущерб при RCE-атаке.
RUN addgroup --system kpe_group && \
    adduser --system --ingroup kpe_group --no-create-home kpe_user && \
    chown -R kpe_user:kpe_group /app

USER kpe_user

EXPOSE 8000

ENTRYPOINT ["/app/entrypoint.sh"]
