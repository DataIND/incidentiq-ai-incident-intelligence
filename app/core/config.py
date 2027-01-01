"""Typed application configuration, loaded from the environment."""

from functools import lru_cache
from typing import Annotated, Literal, Self

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

from app.core.constants import Severity

LLMProviderName = Literal["ollama", "openai", "anthropic", "gemini", "fake"]
EmbeddingProviderName = Literal["ollama", "openai", "gemini", "hash"]

_INSECURE_SECRETS = {"", "replace-with-a-secure-secret", "changeme", "secret"}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

    # Application
    app_env: Literal["development", "test", "production"] = "development"
    app_name: str = "IncidentIQ"
    debug: bool = False
    log_level: str = "INFO"
    cors_origins: Annotated[list[str], NoDecode] = []
    max_request_bytes: int = 30 * 1024 * 1024

    # PostgreSQL
    database_url: str = "postgresql+asyncpg://incidentiq:incidentiq@localhost:5432/incidentiq"
    db_pool_size: int = 10
    db_max_overflow: int = 10
    db_statement_timeout_ms: int = 30_000

    # Redis and RabbitMQ
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "amqp://guest:guest@localhost:5672//"

    # Authentication
    jwt_secret_key: SecretStr = SecretStr("replace-with-a-secure-secret")
    jwt_algorithm: Literal["HS256", "HS384", "HS512"] = "HS256"
    access_token_minutes: int = 15
    refresh_token_days: int = 7
    alert_webhook_token: SecretStr = SecretStr("")

    # Rate limits
    rate_limit_enabled: bool = True
    login_attempts_per_minute: int = 10
    ai_requests_per_minute: int = 20

    # Object storage
    object_storage_provider: Literal["local", "minio", "s3"] = "local"
    local_storage_path: str = "./data/storage"
    minio_endpoint: str = "localhost:9000"
    minio_access_key: str = ""
    minio_secret_key: SecretStr = SecretStr("")
    minio_bucket: str = "incidentiq-documents"
    minio_secure: bool = False
    s3_bucket: str = ""
    aws_region: str = "us-east-1"
    max_upload_bytes: int = 25 * 1024 * 1024

    # LLM: the primary provider plus an explicit, opt-in fallback chain.
    llm_provider: LLMProviderName = "ollama"
    llm_fallback_providers: Annotated[list[LLMProviderName], NoDecode] = []
    # Per-task override, e.g. {"root_cause": "anthropic"}
    llm_task_routes: dict[str, LLMProviderName] = {}
    llm_temperature: float = 0.1
    llm_timeout_seconds: float = 300
    llm_max_retries: int = 2
    llm_max_concurrency: int = 2
    llm_context_tokens: int = Field(default=8192, ge=2048)
    llm_daily_budget_usd: float | None = None
    # USD per million tokens, e.g. {"my-model": [0.5, 1.5]} (input, output)
    llm_pricing: dict[str, tuple[float, float]] = {}

    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen3:4b"
    openai_api_key: SecretStr = SecretStr("")
    openai_model: str = ""
    openai_base_url: str | None = None  # any OpenAI-compatible server: vLLM, LM Studio, ...
    anthropic_api_key: SecretStr = SecretStr("")
    anthropic_model: str = "claude-opus-5-6"
    anthropic_effort: Literal["low", "medium", "high", "xhigh", "max"] = "medium"
    gemini_api_key: SecretStr = SecretStr("")
    gemini_model: str = ""

    # Embeddings are configured separately: not every LLM vendor offers them.
    embedding_provider: EmbeddingProviderName = "ollama"
    embedding_model: str = "nomic-embed-text"
    embedding_batch_size: int = 32

    # RAG
    rag_candidates: int = 20
    rag_top_k: int = 5
    rag_min_similarity: float = 0.5
    rag_reranker: Literal["none", "lexical", "llm"] = "lexical"
    chunk_tokens: int = 350
    chunk_overlap_tokens: int = 50

    # Agents
    agent_max_iterations: int = Field(default=3, ge=0, le=10)
    agent_max_tools_per_iteration: int = Field(default=3, ge=1, le=5)
    agent_lookback_minutes: int = 60
    agent_stale_after_seconds: int = 300
    auto_investigate_severities: Annotated[list[Severity], NoDecode] = []

    # Remediation
    remediation_mode: Literal["dry_run", "webhook"] = "dry_run"
    remediation_webhook_url: str | None = None
    remediation_webhook_secret: SecretStr = SecretStr("")
    approval_ttl_hours: int = 24

    # Alert grouping
    alert_group_window_minutes: int = 60

    # Integrations
    prometheus_url: str | None = None
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: SecretStr = SecretStr("")
    smtp_from: str = "incidentiq@localhost"
    smtp_starttls: bool = True
    oncall_email: str | None = None

    # Retention and telemetry
    log_retention_days: int = 30
    otel_exporter_otlp_endpoint: str | None = None
    worker_metrics_port: int | None = None  # needs PROMETHEUS_MULTIPROC_DIR

    @field_validator(
        "cors_origins", "llm_fallback_providers", "auto_investigate_severities", mode="before"
    )
    @classmethod
    def _split_csv(cls, value: object) -> object:
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def active_llm_providers(self) -> set[str]:
        return {self.llm_provider, *self.llm_fallback_providers, *self.llm_task_routes.values()}

    @model_validator(mode="after")
    def _check_llm(self) -> Self:
        required = {
            "openai": ("openai_model",),
            "gemini": ("gemini_api_key", "gemini_model"),
            "anthropic": ("anthropic_api_key",),
        }
        missing = [
            name.upper()
            for provider in self.active_llm_providers
            for name in required.get(provider, ())
            if not _plain(getattr(self, name))
        ]
        # A self-hosted OpenAI-compatible server may not need a key; OpenAI itself does.
        if (
            "openai" in self.active_llm_providers
            and not self.openai_base_url
            and not _plain(self.openai_api_key)
        ):
            missing.append("OPENAI_API_KEY")
        if missing:
            raise ValueError(f"Selected LLM providers need: {', '.join(sorted(missing))}")
        if self.remediation_mode == "webhook" and not (
            self.remediation_webhook_url and _plain(self.remediation_webhook_secret)
        ):
            raise ValueError(
                "REMEDIATION_MODE=webhook needs REMEDIATION_WEBHOOK_URL and "
                "REMEDIATION_WEBHOOK_SECRET"
            )
        return self

    @model_validator(mode="after")
    def _check_production(self) -> Self:
        if not self.is_production:
            return self
        problems = []
        secret = _plain(self.jwt_secret_key)
        if secret in _INSECURE_SECRETS or len(secret) < 32:
            problems.append("JWT_SECRET_KEY must be a random value of at least 32 characters")
        if len(_plain(self.alert_webhook_token)) < 16:
            problems.append("ALERT_WEBHOOK_TOKEN must be at least 16 characters")
        if self.debug:
            problems.append("DEBUG must be false")
        if "*" in self.cors_origins:
            problems.append("CORS_ORIGINS must list explicit origins")
        if self.object_storage_provider == "local":
            problems.append("OBJECT_STORAGE_PROVIDER must be minio or s3")
        if "fake" in self.active_llm_providers or self.embedding_provider == "hash":
            problems.append("the fake LLM and hash embeddings are for tests only")
        if problems:
            raise ValueError("Unsafe production configuration: " + "; ".join(problems))
        return self


def _plain(value: SecretStr | str) -> str:
    return value.get_secret_value() if isinstance(value, SecretStr) else value


@lru_cache
def get_settings() -> Settings:
    return Settings()
