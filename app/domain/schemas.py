"""Pydantic v2 схемы: вход/выход API и контракт события в очереди."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.domain.models import Currency, PaymentStatus


class PaymentCreate(BaseModel):
    """Тело запроса POST /payments."""

    amount: Decimal = Field(gt=0, max_digits=20, decimal_places=2)
    currency: Currency
    description: str | None = Field(default=None, max_length=1024)
    metadata: dict[str, Any] | None = None
    webhook_url: str = Field(min_length=1, max_length=2048)


class PaymentAccepted(BaseModel):
    """Ответ 202 Accepted — подтверждаем приём, обработка ещё впереди."""

    payment_id: uuid.UUID
    status: PaymentStatus
    created_at: datetime


class PaymentRead(BaseModel):
    """Полная информация о платеже для GET /payments/{id}."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    amount: Decimal
    currency: str
    description: str | None
    metadata: dict[str, Any] | None = Field(
        default=None, validation_alias="extra_metadata"
    )
    status: str
    idempotency_key: str
    webhook_url: str
    created_at: datetime
    processed_at: datetime | None


class PaymentEvent(BaseModel):
    """Контракт сообщения в очереди payments.new."""

    payment_id: uuid.UUID
    idempotency_key: str


class WebhookPayload(BaseModel):
    """Тело уведомления, которое мы POST-им на webhook_url клиента."""

    payment_id: uuid.UUID
    status: PaymentStatus
    amount: Decimal
    currency: str
    processed_at: datetime | None
