"""HTTP-эндпоинты процессинга платежей."""

import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session
from app.repositories.payment import PaymentRepository
from app.domain.schemas import PaymentAccepted, PaymentCreate, PaymentRead
from app.core.security import require_api_key

router = APIRouter(
    prefix="/api/v1/payments",
    tags=["payments"],
    dependencies=[Depends(require_api_key)],
)


@router.post(
    "",
    response_model=PaymentAccepted,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Создать платёж",
)
async def create_payment(
    data: PaymentCreate,
    idempotency_key: str = Header(
        ..., alias="Idempotency-Key", min_length=1, max_length=255
    ),
    session: AsyncSession = Depends(get_session),
) -> PaymentAccepted:
    """
    Принять платёж и поставить его в очередь на обработку.

    Args:
        data: Данные создаваемого платежа.
        idempotency_key: Значение заголовка Idempotency-Key для защиты от дублей.
        session: Текущая сессия БД.

    Returns:
        payment: Подтверждение приёма платежа (id, статус, время создания).
    """
    payment, created = await PaymentRepository.create_with_outbox(
        session, data, idempotency_key
    )

    return PaymentAccepted(
        payment_id=payment.id,
        status=payment.status,
        created_at=payment.created_at,
    )


@router.get(
    "/{payment_id}",
    response_model=PaymentRead,
    summary="Получить платёж",
)
async def get_payment(
    payment_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
) -> PaymentRead:
    """
    Вернуть платёж по его id.

    Args:
        payment_id: Идентификатор платежа.
        session: Текущая сессия БД.

    Returns:
        payment: Полная информация о платеже.

    Raises:
        HTTPException: 404, если платёж не найден.
    """
    payment = await PaymentRepository.get_by_id(session, payment_id)
    if payment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found"
        )
    return PaymentRead.model_validate(payment)
