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

# Install Python deps en una capa separada que cachea bien — solo se re-bakea
# cuando cambia pyproject.toml, no en cada cambio de código fuente.
COPY pyproject.toml ./
COPY src ./src
RUN uv pip install --system -e .
# Install Playwright Chromium binary (~150MB) into the image
RUN playwright install chromium

# Copia el resto del contexto (alembic/, alembic.ini, scripts/, templates/).
# El .dockerignore excluye .env, data/, media/, __pycache__, etc.
COPY . .

# Entrypoint script: corre `alembic upgrade head` antes de arrancar uvicorn.
# Esto garantiza que las migraciones se aplican en cada deploy de prod sin
# tener que hacerlo manualmente. En dev local, docker-compose.yml override
# el command para usar --reload (ver docker-compose.yml).
RUN chmod +x /app/entrypoint.sh

EXPOSE 8000

# 2 workers de uvicorn es el sweet spot para Railway Hobby (8GB RAM, 8 vCPU
# compartidos). Para más tráfico subir a 4 workers o usar gunicorn.
# `--proxy-headers` y `--forwarded-allow-ips` son necesarios cuando hay un
# load balancer/proxy delante (Railway, Cloudflare, etc.) para que el
# backend vea la IP real del cliente y NO el localhost del proxy.
CMD ["/app/entrypoint.sh"]
