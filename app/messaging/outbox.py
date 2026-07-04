"""Outbox relay: публикация накопленных событий из БД в RabbitMQ."""

import asyncio
import logging
from datetime import datetime, timezone

from faststream.rabbit import RabbitBroker
from sqlalchemy import select

from app.core.config import settings
from app.core.database import async_session
from app.messaging.topology import PAYMENTS_ROUTING_KEY, payments_exchange
from app.domain.models import OutboxMessage, OutboxStatus

logger = logging.getLogger("payments.outbox")


async def _publish_batch(broker: RabbitBroker) -> int:
    """
    Опубликовать одну пачку неотправленных outbox-событий в брокер.

    Args:
        broker: Подключённый брокер RabbitMQ для публикации событий.

    Returns:
        count: Количество опубликованных за итерацию событий; 0, если очередь пуста.
    """
    async with async_session() as session:
        result = await session.execute(
            select(OutboxMessage)
            .where(OutboxMessage.status == OutboxStatus.PENDING.value)
            .order_by(OutboxMessage.created_at)
            .limit(settings.outbox_batch_size)
            .with_for_update(skip_locked=True)
        )
        messages = result.scalars().all()
        if not messages:
            return 0

        for message in messages:
            await broker.publish(
                message.payload,
                exchange=payments_exchange,
                routing_key=PAYMENTS_ROUTING_KEY,
            )
            message.status = OutboxStatus.SENT.value
            message.sent_at = datetime.now(timezone.utc)
            message.attempts += 1

        await session.commit()
        return len(messages)


async def run_outbox_relay(broker: RabbitBroker) -> None:
    """
    Запустить бесконечный цикл публикации outbox-событий.

    Args:
        broker: Подключённый брокер RabbitMQ, передаётся в ``_publish_batch``.

    Returns:
        None: Функция работает до отмены задачи и штатно не возвращается.
    """
    logger.info("outbox relay запущен")
    while True:
        try:
            published = await _publish_batch(broker)
            if published:
                logger.info("outbox опубликовал пачку batch=%s", published)
        except asyncio.CancelledError:
            logger.info("outbox relay остановлен")
            raise
        except Exception:
            logger.exception("ошибка итерации outbox relay")
        await asyncio.sleep(settings.outbox_poll_interval_seconds)
