"""Settings for tests. See conftest.py."""

import os

from app.core.config import Settings

WEBHOOK_TOKEN = "test-webhook-token-123"
DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://incidentiq:incidentiq@localhost:5432/incidentiq_test",
)
REDIS_URL = os.environ.get("TEST_REDIS_URL", "redis://localhost:6379/15")


def make_settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "app_env": "test",
        "database_url": DATABASE_URL,
        "redis_url": REDIS_URL,
        "jwt_secret_key": "test-secret-key-that-is-long-enough-1234",
        "alert_webhook_token": WEBHOOK_TOKEN,
        "llm_provider": "fake",
        "embedding_provider": "hash",
        "rag_min_similarity": 0.1,
        "rate_limit_enabled": False,
        "log_level": "WARNING",
    }
    return Settings(_env_file=None, **{**values, **overrides})  # type: ignore[arg-type]
