"""Эмуляция обработки платежа и переход статуса."""

import asyncio
import logging
import random
import uuid
from datetime import datetime, timezone

from sqlalchemy import update

from app.core.config import settings
from app.core.database import async_session
from app.domain.models import Payment, PaymentStatus
from app.domain.schemas import WebhookPayload
from app.services.webhook import send_webhook

logger = logging.getLogger("payments.processing")


async def _emulate_gateway() -> PaymentStatus:
    """Имитация вызова внешнего шлюза: задержка + вероятностный исход."""
    delay = random.uniform(
        settings.processing_min_seconds, settings.processing_max_seconds
    )
    await asyncio.sleep(delay)
    if random.random() < settings.processing_success_rate:
        return PaymentStatus.SUCCEEDED
    return PaymentStatus.FAILED


async def process_payment(payment_id: uuid.UUID) -> None:
    """
    Обработать платёж и уведомить клиента webhook'ом.

    Args:
        payment_id: Идентификатор платежа из полученного события.

    Returns:
        None: Ничего не возвращает; результат — обновлённый статус и доставленный webhook.

    Raises:
        WebhookDeliveryError: Webhook не доставлен за все попытки; consumer
            отправит сообщение в DLQ.
    """
    async with async_session() as session:
        payment = await session.get(Payment, payment_id)
        if payment is None:
            logger.warning("платёж не найден, пропускаем payment=%s", payment_id)
            return
        needs_processing = payment.status == PaymentStatus.PENDING.value

    if needs_processing:
        new_status = await _emulate_gateway()
        async with async_session() as session:
            # Атомарный «claim»: статус сменит только тот, кто увидит pending.
            result = await session.execute(
                update(Payment)
                .where(
                    Payment.id == payment_id,
                    Payment.status == PaymentStatus.PENDING.value,
                )
                .values(
                    status=new_status.value,
                    processed_at=datetime.now(timezone.utc),
                )
            )
            await session.commit()
        if result.rowcount == 0:
            logger.info(
                "платёж уже обработан параллельно payment=%s", payment_id
            )
        else:
            logger.info(
                "платёж обработан payment=%s status=%s",
                payment_id, new_status.value,
            )

    async with async_session() as session:
        payment = await session.get(Payment, payment_id)
    if payment is None:
        logger.warning("платёж исчез перед отправкой webhook, пропускаем payment=%s", payment_id)
        return

    payload = WebhookPayload(
        payment_id=payment.id,
        status=PaymentStatus(payment.status),
        amount=payment.amount,
        currency=payment.currency,
        processed_at=payment.processed_at,
    )
    await send_webhook(payment.webhook_url, payload)
