FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    BH_VALIDATOR_DATABASE_PATH=/var/lib/bh-validator/validator.sqlite3 \
    BH_VALIDATOR_CONFIG_PATH=/app/config/validation_rules.json

WORKDIR /app

COPY pyproject.toml README.md ./
COPY src/ ./src/
COPY config/ ./config/
COPY data/sample/validation_request.json ./data/sample/validation_request.json
COPY scripts/ ./scripts/

RUN groupadd --system --gid 10001 app \
    && useradd --system --uid 10001 --gid app --home-dir /home/app app \
    && mkdir -p /var/lib/bh-validator \
    && chown 10001:10001 /var/lib/bh-validator \
    && python -m pip install --no-cache-dir .

USER 10001:10001

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=3s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)"

CMD ["python", "-m", "uvicorn", "bh_doc_validator.api:app", "--host", "0.0.0.0", "--port", "8000"]
