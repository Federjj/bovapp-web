from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from bovapp.api import (
    buses,
    calendar,
    chat_ws,
    conversations,
    dashboard,
    expenses,
    extra_incomes,
    monthly_notes,
    records,
    reports,
    tarifas,
    tts,
)
from bovapp.config import get_settings

settings = get_settings()

app = FastAPI(
    title="BovApp API",
    version="0.1.0",
    debug=settings.app_debug,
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


app.include_router(buses.router, prefix="/api/buses", tags=["buses"])
app.include_router(tarifas.router, prefix="/api/tarifas", tags=["tarifas"])
app.include_router(records.router, prefix="/api/records", tags=["records"])
app.include_router(expenses.router, prefix="/api/expenses", tags=["expenses"])
app.include_router(extra_incomes.router, prefix="/api/extra-incomes", tags=["extra-incomes"])
app.include_router(calendar.router, prefix="/api/calendar", tags=["calendar"])
app.include_router(monthly_notes.router, prefix="/api/monthly-notes", tags=["monthly-notes"])
app.include_router(dashboard.router, prefix="/api/dashboard", tags=["dashboard"])
app.include_router(reports.router, prefix="/api/reports", tags=["reports"])
app.include_router(conversations.router, prefix="/api/conversations", tags=["conversations"])
app.include_router(chat_ws.router, prefix="/api/chat", tags=["chat"])
app.include_router(tts.router, prefix="/api/tts", tags=["tts"])
