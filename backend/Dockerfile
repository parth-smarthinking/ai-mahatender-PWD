FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Tesseract finds English and Marathi words on scanned pages (app/modules/documents/highlights.py).
# The Marathi font is for the PDFs the app makes (app/infrastructure/pdf/fonts.py).
# LibreOffice Writer turns the Word documents of a new tender into PDF
# (app/infrastructure/office/convert.py); Liberation has the widths of Times New Roman and Arial,
# P052 (urw-base35) those of Palatino Linotype, Carlito those of Calibri. The Word editor needs
# the same fonts: office/Dockerfile.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        tesseract-ocr tesseract-ocr-mar fonts-lohit-deva \
        libreoffice-writer-nogui fonts-liberation fonts-urw-base35 fonts-crosextra-carlito \
    && rm -rf /var/lib/apt/lists/*

# RapidOCR reads what Tesseract can't (app/infrastructure/ocr/page_reader.py). Its English model comes with
# the package; this is the Marathi one, so that no page and no model is fetched while running.
ADD --chmod=644 --checksum=sha256:d6f0a906580e3fa6b324a318718f1f31f268b6ea8ef985f91c2012a37f52c91e \
    https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/onnx/PP-OCRv5/rec/devanagari_PP-OCRv5_rec_mobile.onnx \
    /opt/devanagari_PP-OCRv5_rec_mobile.onnx

# Install dependencies first so code changes don't re-install them
COPY pyproject.toml ./
COPY app/__init__.py app/__init__.py
RUN pip install .

COPY app ./app

RUN useradd --create-home --uid 1000 appuser
USER appuser

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
