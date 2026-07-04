"""Топология RabbitMQ: обменники, очереди и Dead Letter Queue."""

from faststream.rabbit import (
    ExchangeType,
    RabbitExchange,
    RabbitQueue,
)

PAYMENTS_ROUTING_KEY = "payments.new"
DLQ_ROUTING_KEY = "payments.dlq"


payments_exchange = RabbitExchange(
    "payments",
    type=ExchangeType.DIRECT,
    durable=True,
)


dead_letter_exchange = RabbitExchange(
    "payments.dlx",
    type=ExchangeType.DIRECT,
    durable=True,
)


new_payments_queue = RabbitQueue(
    "payments.new",
    durable=True,
    routing_key=PAYMENTS_ROUTING_KEY,
    arguments={
        "x-dead-letter-exchange": "payments.dlx",
        "x-dead-letter-routing-key": DLQ_ROUTING_KEY,
    },
)


dead_letter_queue = RabbitQueue(
    "payments.dlq",
    durable=True,
    routing_key=DLQ_ROUTING_KEY,
)
