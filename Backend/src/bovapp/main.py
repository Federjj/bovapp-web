import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select

from bovapp.api import (
    auth,
    business,
    buses,
    calendar,
    chat_ws,
    conversations,
    dashboard,
    documents,
    expenses,
    extra_incomes,
    home,
    invoices,
    library,
    monthly_notes,
    monthly_rates,
    notifications,
    payroll,
    records,
    reports,
    share,
    slide_previews,
    stt_ws,
    tarifas,
    tts,
    uploads,
    voice,
)
from bovapp.config import get_settings
from bovapp.db import SessionLocal
from bovapp.models import BusinessProfile, User
from bovapp.services.security import hash_password

logger = logging.getLogger(__name__)

settings = get_settings()

# Logging de bovapp.* a stdout siempre.
#
# El problema: `logging.basicConfig` se puede romper si uvicorn arranca después
# y reconfigura el root logger. Para evitar pelearnos con el orden de inicia-
# lización, le adjuntamos UN handler propio al logger raíz "bovapp" con
# `propagate=False`. Así nuestros logs salen siempre, sin importar qué haga
# uvicorn con su propio logging.
import sys as _sys

_bovapp_logger = logging.getLogger("bovapp")
_bovapp_logger.setLevel(logging.INFO)
if not any(isinstance(h, logging.StreamHandler) for h in _bovapp_logger.handlers):
    _h = logging.StreamHandler(_sys.stdout)
    _h.setFormatter(
        logging.Formatter(
            "[%(asctime)s] [%(levelname)s] %(name)s: %(message)s",
            datefmt="%H:%M:%S",
        )
    )
    _bovapp_logger.addHandler(_h)
    _bovapp_logger.propagate = False  # no duplicar via root logger


async def _invoice_draft_cleanup_loop(interval_minutes: int) -> None:
    """Loop en background que borra borradores de facturas abandonados.

    Corre una vez al arrancar y después cada `interval_minutes`. Cada pasada
    elimina los borradores (guardada=False) más viejos que `invoice_draft_ttl_hours`.
    """
    from bovapp.services.invoices import cleanup_orphan_invoice_drafts

    interval = max(60, interval_minutes * 60)
    ttl = settings.invoice_draft_ttl_hours
    while True:
        try:
            async with SessionLocal() as db:
                n = await cleanup_orphan_invoice_drafts(db, older_than_hours=ttl)
            if n:
                logger.info("Limpieza de borradores de facturas: %d eliminados", n)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            logger.warning("Falla en la limpieza de borradores de facturas: %s", exc)
        await asyncio.sleep(interval)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Bootstrap del primer admin en startup.

    Si BOOTSTRAP_ADMIN_EMAIL y BOOTSTRAP_ADMIN_PASSWORD están definidas en el .env
    y NO hay ningún superadmin en BD, creamos el primer admin con esos datos.
    Si ya existe un superadmin, ignoramos las env vars (no las re-aplicamos).
    """
    # Inicializar object storage en el startup (no lazy) para que el log
    # "Object storage: ..." aparezca al arrancar y sepamos sin ambigüedad qué
    # backend está activo (R2 vs disco local).
    from bovapp.services import object_storage as _object_storage
    _object_storage.get_backend()
    if settings.bootstrap_admin_email and settings.bootstrap_admin_password:
        async with SessionLocal() as db:
            existing_super = (
                await db.execute(
                    select(User).where(User.is_superadmin.is_(True)).limit(1)
                )
            ).scalar_one_or_none()
            if existing_super is not None:
                logger.info(
                    "Bootstrap admin: ya existe un superadmin (%s), no creo otro.",
                    existing_super.email or existing_super.display_name,
                )
            else:
                # ¿El email ya existe pero como user no-admin? Si sí, lo upgradeamos.
                # Si no, lo creamos desde cero.
                target = (
                    await db.execute(
                        select(User).where(User.email == settings.bootstrap_admin_email)
                    )
                ).scalar_one_or_none()
                if target is None:
                    # Si hay un user `is_default=true` sin email, lo reusamos para
                    # no crear dos rows (el original de Fase 5.6 + el nuevo admin).
                    target = (
                        await db.execute(
                            select(User).where(User.is_default.is_(True)).limit(1)
                        )
                    ).scalar_one_or_none()
                if target is None:
                    target = User(
                        email=settings.bootstrap_admin_email,
                        display_name=settings.bootstrap_admin_display_name,
                    )
                    db.add(target)
                    await db.flush()
                target.email = settings.bootstrap_admin_email
                target.display_name = settings.bootstrap_admin_display_name
                target.password_hash = hash_password(settings.bootstrap_admin_password)
                target.is_superadmin = True
                # Asegurar BusinessProfile asociado
                bp_exists = (
                    await db.execute(
                        select(BusinessProfile).where(BusinessProfile.user_id == target.id)
                    )
                ).scalar_one_or_none()
                if bp_exists is None:
                    db.add(BusinessProfile(user_id=target.id))
                await db.commit()
                logger.warning(
                    "Bootstrap admin creado: email=%s id=%s. "
                    "Borra BOOTSTRAP_ADMIN_PASSWORD del .env después del primer login.",
                    target.email, target.id,
                )
    else:
        logger.info(
            "Bootstrap admin saltado: define BOOTSTRAP_ADMIN_EMAIL y "
            "BOOTSTRAP_ADMIN_PASSWORD en el .env para crear el primer superadmin."
        )

    # Limpieza periódica de borradores de facturas huérfanos (Fase 6).
    cleanup_task: asyncio.Task | None = None
    interval_min = settings.invoice_draft_cleanup_interval_minutes
    if interval_min and interval_min > 0:
        cleanup_task = asyncio.create_task(_invoice_draft_cleanup_loop(interval_min))
        logger.info(
            "Limpieza de borradores de facturas activa: cada %d min, TTL %d h.",
            interval_min, settings.invoice_draft_ttl_hours,
        )

    # Reconciliación periódica de notificaciones de vencimiento (Fase 10.4).
    from bovapp.services.notifications_scheduler import notifications_scheduler_loop
    notif_task = asyncio.create_task(notifications_scheduler_loop(interval_hours=6))
    logger.info("Scheduler de notificaciones activo: cada 6 h.")

    yield

    # Shutdown: cancelar tareas background.
    for t in (cleanup_task, notif_task):
        if t is None:
            continue
        t.cancel()
        try:
            await t
        except asyncio.CancelledError:
            pass


app = FastAPI(
    title="BovApp API",
    version="0.1.0",
    debug=settings.app_debug,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


app.include_router(auth.router, prefix="/api/auth", tags=["auth"])
app.include_router(buses.router, prefix="/api/buses", tags=["buses"])
app.include_router(tarifas.router, prefix="/api/tarifas", tags=["tarifas"])
app.include_router(records.router, prefix="/api/records", tags=["records"])
app.include_router(expenses.router, prefix="/api/expenses", tags=["expenses"])
app.include_router(extra_incomes.router, prefix="/api/extra-incomes", tags=["extra-incomes"])
app.include_router(calendar.router, prefix="/api/calendar", tags=["calendar"])
app.include_router(monthly_notes.router, prefix="/api/monthly-notes", tags=["monthly-notes"])
app.include_router(monthly_rates.router, prefix="/api/monthly-rates", tags=["monthly-rates"])
app.include_router(payroll.router, prefix="/api/payroll", tags=["payroll"])
app.include_router(dashboard.router, prefix="/api/dashboard", tags=["dashboard"])
app.include_router(reports.router, prefix="/api/reports", tags=["reports"])
app.include_router(conversations.router, prefix="/api/conversations", tags=["conversations"])
app.include_router(chat_ws.router, prefix="/api/chat", tags=["chat"])
app.include_router(tts.router, prefix="/api/tts", tags=["tts"])
app.include_router(stt_ws.router, prefix="/api/stt", tags=["stt"])
app.include_router(documents.router, prefix="/api/documents", tags=["documents"])
app.include_router(library.router, prefix="/api/library", tags=["library"])
app.include_router(notifications.router, prefix="/api/notifications", tags=["notifications"])
app.include_router(slide_previews.router, prefix="/api/slide-previews", tags=["slide-previews"])
app.include_router(share.router, prefix="/api/share", tags=["share"])
app.include_router(uploads.router, prefix="/api/uploads", tags=["uploads"])
app.include_router(invoices.router, prefix="/api/invoices", tags=["invoices"])
app.include_router(voice.router, prefix="/api/voice", tags=["voice"])
app.include_router(business.router, prefix="/api/business", tags=["business"])
app.include_router(home.router, prefix="/api/home", tags=["home"])
