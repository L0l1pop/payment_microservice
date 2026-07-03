"""Воркер: FastStream-приложение (faststream run app.worker:app).

Один процесс делает две вещи (как в задаче — «один consumer делает всё»):
  1. Подписан на payments.new и обрабатывает платежи.
  2. В фоне крутит outbox relay, публикующий события из БД в брокер.
"""
import asyncio
import logging

from faststream import FastStream
from faststream.rabbit import RabbitBroker

from app.core.config import settings
from app.messaging.topology import (
    DLQ_ROUTING_KEY,
    dead_letter_exchange,
    dead_letter_queue,
    new_payments_queue,
    payments_exchange,
)
from app.messaging.outbox import run_outbox_relay
from app.services.processing import process_payment
from app.domain.schemas import PaymentEvent

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("payments.worker")

broker = RabbitBroker(settings.rabbitmq_url)
app = FastStream(broker)

_relay_task: asyncio.Task | None = None


@broker.subscriber(new_payments_queue, payments_exchange, retry=False)
async def consume_payment(event: PaymentEvent) -> None:
    """
    Обработать сообщение из очереди payments.new.

    Args:
        event: Десериализованное событие платежа из тела сообщения.
    """
    logger.info("обработка платежа payment=%s", event.payment_id)
    await process_payment(event.payment_id)


@app.after_startup
async def on_startup() -> None:
    """
    Подготовить инфраструктуру воркера после подключения брокера.

    Объявляет DLX и DLQ и связывает их (иначе отвергнутые сообщения теряются),
    затем запускает фоновую задачу outbox-реле.
    """
    dlx = await broker.declare_exchange(dead_letter_exchange)
    dlq = await broker.declare_queue(dead_letter_queue)
    await dlq.bind(dlx, routing_key=DLQ_ROUTING_KEY)

    global _relay_task
    _relay_task = asyncio.create_task(run_outbox_relay(broker))


@app.after_shutdown
async def on_shutdown() -> None:
    """Корректно остановить фоновую задачу outbox-реле."""
    if _relay_task is not None:
        _relay_task.cancel()
        try:
            await _relay_task
        except asyncio.CancelledError:
            pass
