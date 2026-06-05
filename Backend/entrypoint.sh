#!/usr/bin/env bash
# Entrypoint de producción para BovApp Backend.
#
# Orden de arranque:
#   1) Aplica migraciones Alembic pendientes (`alembic upgrade head`).
#      Si falla, NO arranca el server — un schema desactualizado puede
#      corromper datos. Mejor crash y revisar logs.
#   2) Arranca Uvicorn en modo producción (sin --reload, 2 workers,
#      proxy-headers habilitados para que vea el client IP real cuando
#      hay un LB delante como Railway/Cloudflare).
#
# Dev local: docker-compose.yml override este CMD con --reload + 1 worker.
set -euo pipefail

echo "▶ Running database migrations..."
alembic upgrade head
echo "✓ Migrations applied."

echo "▶ Starting Uvicorn (production: 2 workers, no reload)..."
exec uvicorn bovapp.main:app \
  --host 0.0.0.0 \
  --port 8000 \
  --workers 2 \
  --proxy-headers \
  --forwarded-allow-ips='*'
