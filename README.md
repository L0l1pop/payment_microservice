# Payment Microservice

Микросервис для **асинхронной обработки платежей**. Принимает запросы на оплату,
обрабатывает их через эмуляцию внешнего платёжного шлюза и уведомляет клиента о
результате через webhook.


### Ключевые паттерны и почему они здесь

- **Outbox pattern.** API в одной транзакции пишет и платёж, и событие в таблицу
  `outbox`. Отдельный relay публикует события в RabbitMQ и помечает их `sent`.
  Это исключает рассинхрон «платёж в БД есть, а события в очереди нет».
- **Идемпотентность.** Заголовок `Idempotency-Key` уникален в БД: повторный
  запрос с тем же ключом не создаёт дубль, а возвращает существующий платёж.
  Переход статуса `pending → succeeded/failed` делается атомарным `UPDATE ...
  WHERE status='pending'`, поэтому повторная доставка сообщения безопасна.
- **Retry + DLQ.** Webhook отправляется с экспоненциальной задержкой (по умолчанию
  3 попытки: 1с, 2с). Если доставка не удалась — сообщение отвергается и через
  `x-dead-letter-exchange` уходит в очередь `payments.dlq`.

## Стек

FastAPI + Pydantic v2 · SQLAlchemy 2.0 (async) · PostgreSQL · RabbitMQ (FastStream)
· Alembic · Docker Compose.

## Запуск

Нужен только Docker (с Compose v2).

```bash
docker compose up --build
```

Поднимутся 4 сервиса: `postgres`, `rabbitmq`, `api`, `worker`. API применяет
миграции при старте, воркер ждёт его готовности.

- API:           http://localhost:8000
- Swagger UI:     http://localhost:8000/docs
- RabbitMQ UI:    http://localhost:15672

API-ключ по умолчанию: `local-dev-secret-key` (см. `docker-compose.yml`).

## Примеры запросов

### Создать платёж

```bash
curl -i -X POST http://localhost:8000/api/v1/payments \
  -H "X-API-Key: local-dev-secret-key" \
  -H "Idempotency-Key: order-12345" \
  -H "Content-Type: application/json" \
  -d '{
        "amount": "1500.00",
        "currency": "RUB",
        "description": "Подписка Pro",
        "metadata": {"user_id": 42, "plan": "pro"},
        "webhook_url": "https://webhook.site/your-uuid"
      }'
```

Ответ `202 Accepted`:

```json
{
  "payment_id": "f1a2...",
  "status": "pending",
  "created_at": "2026-06-30T20:00:00Z"
}
```

### Получить платёж

```bash
curl http://localhost:8000/api/v1/payments/<payment_id> \
  -H "X-API-Key: local-dev-secret-key"
```

Через 2–5 секунд `status` станет `succeeded` (90%) или `failed` (10%), а на
`webhook_url` придёт POST с результатом.


## Как проверить ключевые механизмы

- **Идемпотентность:** отправьте два POST с одинаковым `Idempotency-Key` —
  вернётся один и тот же `payment_id`, второй платёж не создастся.
- **Аутентификация:** запрос без `X-API-Key` или с неверным ключом → `401`.
- **Retry + DLQ:** укажите заведомо нерабочий `webhook_url`
  (например `http://localhost:9/none`). После 3 неудачных попыток сообщение
  окажется в очереди `payments.dlq` — видно в RabbitMQ UI.
- **Outbox:** таблица `outbox` хранит события; после публикации `status=sent`.

## Структура

```
app/
  main.py                  # FastAPI-приложение (API-процесс)
  worker.py                # FastStream-приложение (consumer + relay)
  core/
    config.py              # настройки из env (pydantic-settings)
    database.py            # async engine + сессии
    security.py            # аутентификация по API-ключу
  domain/
    models.py              # ORM: Payment, OutboxMessage + enums
    schemas.py             # Pydantic-схемы (вход/выход, событие, webhook)
  repositories/
    payment.py             # создание платежа + outbox в одной транзакции
  services/
    processing.py          # эмуляция шлюза + смена статуса
    webhook.py             # доставка webhook с ретраями
  messaging/
    topology.py            # топология RabbitMQ (обменники, очереди, DLQ)
    outbox.py              # relay: outbox → RabbitMQ
  api/
    v1/
      payments.py          # эндпоинты создания и получения платежа
alembic/                   # миграции
docker-compose.yml
```
