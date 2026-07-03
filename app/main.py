"""Точка входа API-сервиса."""

from fastapi import FastAPI

from app.api.v1.payments import router as payments_router

app = FastAPI(
    title="Payment Processing Service",
    description="Асинхронный процессинг платежей: API + outbox.",
)

app.include_router(payments_router)


@app.get("/health", tags=["system"], summary="Healthcheck")
async def health() -> dict[str, str]:
    """Liveness-проба сервиса."""
    return {"status": "ok"}
