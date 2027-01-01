import pytest
from pydantic import ValidationError

from tests.settings import make_settings

PRODUCTION = {
    "app_env": "production",
    "object_storage_provider": "s3",
    "s3_bucket": "docs",
    "llm_provider": "ollama",
    "embedding_provider": "ollama",
}


def test_valid_production_settings() -> None:
    assert make_settings(**PRODUCTION).is_production


@pytest.mark.parametrize(
    "override",
    [
        {"jwt_secret_key": "replace-with-a-secure-secret"},
        {"jwt_secret_key": "short"},
        {"alert_webhook_token": ""},
        {"debug": True},
        {"cors_origins": "*"},
        {"object_storage_provider": "local"},
        {"llm_provider": "fake"},
        {"llm_fallback_providers": "fake"},
        {"embedding_provider": "hash"},
    ],
)
def test_unsafe_production_settings_are_refused(override: dict[str, object]) -> None:
    with pytest.raises(ValidationError, match="Unsafe production"):
        make_settings(**{**PRODUCTION, **override})


@pytest.mark.parametrize(
    ("override", "missing"),
    [
        ({"llm_provider": "openai", "openai_model": "m"}, "OPENAI_API_KEY"),
        ({"llm_provider": "openai", "openai_api_key": "k"}, "OPENAI_MODEL"),
        ({"llm_provider": "anthropic"}, "ANTHROPIC_API_KEY"),
        ({"llm_task_routes": {"root_cause": "anthropic"}}, "ANTHROPIC_API_KEY"),
        ({"llm_fallback_providers": "gemini"}, "GEMINI_MODEL"),
    ],
)
def test_selected_providers_must_be_configured(override: dict[str, object], missing: str) -> None:
    with pytest.raises(ValidationError, match=missing):
        make_settings(**override)


def test_self_hosted_server_needs_no_key() -> None:
    settings = make_settings(
        llm_provider="openai", openai_model="qwen", openai_base_url="http://vllm:8000/v1"
    )
    assert settings.active_llm_providers == {"openai"}


def test_webhook_mode_needs_a_secret() -> None:
    with pytest.raises(ValidationError, match="REMEDIATION_WEBHOOK_SECRET"):
        make_settings(remediation_mode="webhook", remediation_webhook_url="https://x")


def test_errors_do_not_contain_secrets() -> None:
    with pytest.raises(ValidationError) as caught:
        make_settings(**{**PRODUCTION, "jwt_secret_key": "my-short-secret"})
    assert "my-short-secret" not in str(caught.value)
