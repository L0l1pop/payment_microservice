"""Конфигурация сервиса."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Настройки приложения, читаются из .env."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    db_user: str = "payments"
    db_password: str = "payments"
    db_host: str = "postgres"
    db_port: int = 5432
    db_name: str = "payments"

    rabbitmq_user: str = "guest"
    rabbitmq_password: str = "guest"
    rabbitmq_host: str = "rabbitmq"
    rabbitmq_port: int = 5672
    rabbitmq_vhost: str = ""

    api_key: str = "local-dev-secret-key"

    processing_min_seconds: float = 2.0
    processing_max_seconds: float = 5.0
    processing_success_rate: float = 0.9  # 90% успех, 10% ошибка

    webhook_timeout_seconds: float = 10.0
    webhook_max_attempts: int = 3
    webhook_backoff_base_seconds: float = 1.0

    outbox_poll_interval_seconds: float = 1.0
    outbox_batch_size: int = 50

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+asyncpg://{self.db_user}:{self.db_password}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}"
        )

    @property
    def rabbitmq_url(self) -> str:
        return (
            f"amqp://{self.rabbitmq_user}:{self.rabbitmq_password}"
            f"@{self.rabbitmq_host}:{self.rabbitmq_port}/{self.rabbitmq_vhost}"
        )

    @property
    def webhook_backoff_delays(self) -> list[float]:
        """Задержки между попытками: base * 2**i для каждой повторной попытки."""
        return [
            self.webhook_backoff_base_seconds * (2**i)
            for i in range(self.webhook_max_attempts - 1)
        ]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
