FROM python:3.13-slim
# F09 worker tools: OCR (five languages), backup copy and encryption, database dump.
RUN apt-get update && apt-get install -y --no-install-recommends     tesseract-ocr tesseract-ocr-eng tesseract-ocr-hin tesseract-ocr-pan tesseract-ocr-urd     tesseract-ocr-pus rclone age postgresql-client libheif1     && rm -rf /var/lib/apt/lists/*
# tessdata_best models (research R8) replace the distribution's fast models when mounted or copied
# into /usr/share/tesseract-ocr/5/tessdata; the benchmark command reports which are in use.
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN pip install --no-cache-dir uv && uv sync --frozen --no-dev
COPY . .
# Debug stays off unless the environment turns it on; with it off a secret key is required.
ENV PATH="/app/.venv/bin:$PATH" DJANGO_DEBUG=0
EXPOSE 8000
# ASGI. WEB_CONCURRENCY sets the number of worker processes.
CMD ["uvicorn", "config.asgi:application", "--host", "0.0.0.0", "--port", "8000"]
