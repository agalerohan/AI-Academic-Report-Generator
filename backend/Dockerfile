FROM python:3.11-slim

WORKDIR /app

# Install system dependencies for LibreOffice headless PDF, Tesseract OCR, Graphviz, and fonts
RUN apt-get update && apt-get install -y --no-install-recommends \
    libreoffice-writer \
    fonts-liberation \
    tesseract-ocr \
    graphviz \
    libgl1 \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir -r /app/backend/requirements.txt

COPY college_templates /app/college_templates
COPY backend /app/backend

WORKDIR /app/backend
RUN mkdir -p /app/backend/storage /app/backend/data

EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 2"]
