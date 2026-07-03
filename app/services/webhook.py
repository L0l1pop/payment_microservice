"""Доставка webhook-уведомлений с ретраями и экспоненциальной задержкой."""

import asyncio
import logging

import httpx

from app.core.config import settings
from app.domain.schemas import WebhookPayload

logger = logging.getLogger("payments.webhook")


class WebhookDeliveryError(Exception):
    """Webhook не удалось доставить за все попытки."""


async def send_webhook(url: str, payload: WebhookPayload) -> None:
    """
    Доставить webhook на эндпоинт клиента с ретраями и backoff.

    Args:
        url: URL эндпоинта клиента для доставки уведомления.
        payload: Данные события платежа, отправляемые в теле запроса.

    Returns:
        None: Возвращается при первом успешном (2xx) ответе.

    Raises:
        WebhookDeliveryError: Все попытки доставки исчерпаны без успеха.
    """
    delays = settings.webhook_backoff_delays
    body = payload.model_dump(mode="json")
    last_error: str = ""

    for attempt in range(1, settings.webhook_max_attempts + 1):
        try:
            async with httpx.AsyncClient(
                timeout=settings.webhook_timeout_seconds
            ) as client:
                response = await client.post(url, json=body)
            if 200 <= response.status_code < 300:
                logger.info(
                    "webhook доставлен payment=%s attempt=%s status=%s",
                    payload.payment_id, attempt, response.status_code,
                )
                return
            last_error = f"HTTP {response.status_code}"
        except httpx.HTTPError as exc:
            last_error = f"{type(exc).__name__}: {exc}"

        logger.warning(
            "неудачная попытка webhook payment=%s attempt=%s/%s error=%s",
            payload.payment_id, attempt, settings.webhook_max_attempts, last_error,
        )
        # Спим только между попытками, после последней — сразу падаем.
        if attempt <= len(delays):
            await asyncio.sleep(delays[attempt - 1])

    raise WebhookDeliveryError(
        f"failed to deliver webhook for payment {payload.payment_id}: {last_error}"
    )
