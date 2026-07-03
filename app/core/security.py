"""Аутентификация по статическому API-ключу."""

import secrets

from fastapi import HTTPException, Security, status
from fastapi.security import APIKeyHeader

from app.core.config import settings

_api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


async def require_api_key(provided: str | None = Security(_api_key_header)) -> None:
    """
    Проверить статический API-ключ из заголовка X-API-Key.

    Args:
        provided: Значение заголовка X-API-Key или None, если он не передан.

    Returns:
        None: Ничего не возвращает; при успехе запрос пропускается дальше.

    Raises:
        HTTPException: 401, если заголовок отсутствует или ключ не совпадает.
    """
    if provided is None or not secrets.compare_digest(provided, settings.api_key):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing X-API-Key",
        )
