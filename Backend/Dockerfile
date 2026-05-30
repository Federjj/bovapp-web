FROM python:3.12-slim AS base

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app/src \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    # Playwright dependencies for headless Chromium (renderer PDF/PPTX)
    libnss3 libnspr4 libatk1.0-0 libatk-bridge2.0-0 libcups2 libdrm2 \
    libdbus-1-3 libxkbcommon0 libxcomposite1 libxdamage1 libxfixes3 \
    libxrandr2 libgbm1 libpango-1.0-0 libcairo2 libasound2 \
    fonts-liberation fonts-noto-color-emoji \
    # LibreOffice headless:
    #   - impress: conversión PDF→PPTX (modo editable)
    #   - writer: conversión DOCX→PDF (business documents Fase 6).
    #     SIN writer, soffice falla con "source file could not be loaded" al
    #     intentar abrir cualquier .docx — Impress solo entiende PPTX.
    #   - calc: conversión XLSX/XLS/CSV/ODS → PDF para preview de documentos
    #     del usuario (Fase 10.2.3). Sin calc tira el mismo "source file could
    #     not be loaded" para spreadsheets.
    #   - core: comparte runtime entre módulos
    libreoffice-impress libreoffice-writer libreoffice-calc libreoffice-core \
    # Java runtime: algunos filtros de LibreOffice lo requieren (charts, fórmulas embebidas).
    # Sin Java tira warning "failed to launch javaldx" pero el filter explícito pptx:Impress
    # MS PowerPoint 2007 XML funciona igual. Por estabilidad lo incluimos.
    default-jre-headless \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:0.5.11 /uv /uvx /usr/local/bin/

COPY pyproject.toml ./
COPY src ./src
RUN uv pip install --system -e .
# Install Playwright Chromium binary (~150MB) into the image
RUN playwright install chromium

COPY . .

EXPOSE 8000

CMD ["uvicorn", "bovapp.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
