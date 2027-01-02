FROM python:3.14-slim AS build
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN pip install --no-cache-dir uv && UV_COMPILE_BYTECODE=1 uv sync --frozen --no-dev

FROM python:3.14-slim
# F09 worker tools: OCR (five languages), backup copy and encryption, database dump.
# postgresql-client comes from the PostgreSQL project: pg_dump refuses a server newer than itself,
# and Debian's own package is older than the server in deploy/compose.yml.
RUN apt-get update && apt-get install -y --no-install-recommends postgresql-common \
    && /usr/share/postgresql-common/pgdg/apt.postgresql.org.sh -y \
    && apt-get install -y --no-install-recommends \
    tesseract-ocr tesseract-ocr-eng tesseract-ocr-hin tesseract-ocr-pan tesseract-ocr-urd \
    tesseract-ocr-pus rclone age postgresql-client-19 libheif1 \
    && rm -rf /var/lib/apt/lists/*
# tessdata_best models (research R8) replace the distribution's fast models when mounted or copied
# into /usr/share/tesseract-ocr/5/tessdata; the benchmark command reports which are in use.
RUN useradd --system --uid 10001 --create-home app
WORKDIR /app
COPY --from=build /app/.venv /app/.venv
COPY . .
# Debug stays off unless the environment turns it on; with it off a secret key is required.
ENV PATH="/app/.venv/bin:$PATH" DJANGO_DEBUG=0 PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PFM_OUTPUT_DIR=/tmp
# The code stays owned by root, so the running app cannot change it.
USER app
EXPOSE 8000
# ASGI. WEB_CONCURRENCY sets the number of worker processes.
CMD ["uvicorn", "config.asgi:application", "--host", "0.0.0.0", "--port", "8000"]
