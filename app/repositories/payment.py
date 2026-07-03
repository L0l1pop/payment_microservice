"""Доступ к данным платежей и outbox."""

import uuid
from typing import Optional

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.models import OutboxMessage, Payment
from app.domain.schemas import PaymentCreate

PAYMENT_CREATED_EVENT = "payment.created"


class PaymentRepository:
    """Доступ к данным платежей и связанных outbox-событий в БД."""

    @staticmethod
    async def get_by_id(
        session: AsyncSession, payment_id: uuid.UUID
    ) -> Optional[Payment]:
        """
        Вернуть платёж по его id.

        Args:
            session: Текущая сессия БД.
            payment_id: Идентификатор платежа.

        Returns:
            payment: Платёж или None, если не найден.
        """
        payment = await session.get(Payment, payment_id)
        return payment

    @staticmethod
    async def get_by_idempotency_key(
        session: AsyncSession, key: str
    ) -> Optional[Payment]:
        """
        Вернуть платёж по ключу идемпотентности.

        Args:
            session: Текущая сессия БД.
            key: Значение Idempotency-Key.

        Returns:
            payment: Платёж или None, если не найден.
        """
        request = select(Payment).where(Payment.idempotency_key == key)
        result = await session.execute(request)
        payment = result.scalar_one_or_none()
        return payment

    @staticmethod
    async def create_with_outbox(
        session: AsyncSession,
        data: PaymentCreate,
        idempotency_key: str,
    ) -> tuple[Payment, bool]:
        """
        Создать платёж и outbox-событие атомарно.

        Args:
            session: Текущая сессия БД.
            data: Валидированные данные создаваемого платежа.
            idempotency_key: Значение Idempotency-Key для защиты от дублей.

        Returns:
            result: Кортеж (payment, created); created=False означает, что платёж
                с таким Idempotency-Key уже существовал и возвращён существующий.

        Raises:
            IntegrityError: Нарушение целостности БД, не связанное с дублем ключа.
        """
        existing = await PaymentRepository.get_by_idempotency_key(
            session, idempotency_key
        )
        if existing is not None:
            return existing, False

        payment = Payment(
            amount=data.amount,
            currency=data.currency.value,
            description=data.description,
            extra_metadata=data.metadata,
            idempotency_key=idempotency_key,
            webhook_url=data.webhook_url,
        )
        session.add(payment)
        await session.flush()

        outbox = OutboxMessage(
            aggregate_id=payment.id,
            event_type=PAYMENT_CREATED_EVENT,
            payload={
                "payment_id": str(payment.id),
                "idempotency_key": payment.idempotency_key,
            },
        )
        session.add(outbox)

        try:
            await session.commit()
        except IntegrityError:
            await session.rollback()
            existing = await PaymentRepository.get_by_idempotency_key(
                session, idempotency_key
            )
            if existing is None:
                raise
            return existing, False

        await session.refresh(payment)
        return payment, True
