from fastapi import FastAPI
from app.api.health import router as health_router
from app.core.logging import setup_logging
from app.database.connection import (
    migrate_orders_payment_columns,
    migrate_promos_quota_columns,
    migrate_store_status_table,
)

setup_logging()
migrate_orders_payment_columns()
migrate_promos_quota_columns()
migrate_store_status_table()
from app.api.admin_ui import router as admin_ui_router
from app.api.webhook import router as webhook_router

app = FastAPI(
    title="WhatsApp Chatbot - PD. Daging Sapi HE Bungsu",
    description="Backend chatbot WhatsApp PD. Daging Sapi HE Bungsu.",
    version="2.0.0",
)

app.include_router(health_router)
app.include_router(webhook_router)
app.include_router(admin_ui_router)


@app.get("/")
async def root():
    return {
        "message": "PD. Daging Sapi HE Bungsu WhatsApp Chatbot API",
        "status": "running",
    }