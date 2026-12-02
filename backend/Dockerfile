FROM python:3.13-slim
# F09 worker tools: OCR (five languages), backup copy and encryption, database dump.
RUN apt-get update && apt-get install -y --no-install-recommends     tesseract-ocr tesseract-ocr-eng tesseract-ocr-hin tesseract-ocr-pan tesseract-ocr-urd     tesseract-ocr-pus rclone age postgresql-client libheif1     && rm -rf /var/lib/apt/lists/*
# tessdata_best models (research R8) replace the distribution's fast models when mounted or copied
# into /usr/share/tesseract-ocr/5/tessdata; the benchmark command reports which are in use.
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN pip install --no-cache-dir uv && uv sync --frozen --no-dev
COPY . .
ENV PATH="/app/.venv/bin:$PATH"
