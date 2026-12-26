from typing import Any

import pytest
from pydantic import ValidationError

from kadr_api.settings import Settings
from kadr_common.worker import WorkerSettings
from kadr_publisher.settings import PublisherSettings

DATABASE = "postgresql+asyncpg://kadr_app:a-long-synthetic-word@db:5432/kadr"
GOOD: dict[str, Any] = {
    "env": "production",
    "database_url": DATABASE,
    "redis_url": "redis://cache:6379/0",
    "platform_client_secret": "a-synthetic-service-value",
    "encryption_master_key": "k" * 40,
}
WORKER: dict[str, Any] = {
    "env": "production",
    "database_url": DATABASE,
    "client_secret": "a-synthetic-service-value",
}


def test_production_starts_with_its_own_values() -> None:
    assert Settings(_env_file=None, **GOOD).env == "production"
    assert WorkerSettings(**WORKER).env == "production"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("platform_client_secret", ""),
        ("platform_client_secret", "short"),
        ("platform_client_secret", "kadr-dev-secret"),
        ("encryption_master_key", "k" * 31),
        ("encryption_master_key", "dev-only-master-key-change-me-0123456789"),
        ("database_url", "postgresql+asyncpg://kadr_app:kadr_app@db:5432/kadr"),
        ("redis_url", None),
    ],
)
def test_the_api_refuses(field: str, value: str | None) -> None:
    with pytest.raises(ValidationError, match=field) as refused:
        Settings(_env_file=None, **{**GOOD, field: value})
    assert GOOD["encryption_master_key"] not in str(refused.value)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("client_secret", "kadr-intake-dev-secret"),
        ("client_secret", ""),
        ("database_url", None),
        ("database_url", "postgresql+asyncpg://kadr:kadr@db:5432/kadr"),
    ],
)
def test_a_worker_refuses(field: str, value: str | None) -> None:
    with pytest.raises(ValidationError, match=field):
        WorkerSettings(**{**WORKER, field: value})


def test_the_publisher_needs_a_secret_to_refresh_the_careers_site() -> None:
    open_door = {**WORKER, "careers_revalidate_url": "http://careers:3100/api/revalidate"}
    with pytest.raises(ValidationError, match="careers_revalidate_secret"):
        PublisherSettings(**open_door)
    assert PublisherSettings(**open_door, careers_revalidate_secret="r" * 32).careers_revalidate_url


def test_the_shared_environment_name_switches_the_guard_on(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ENVIRONMENT", "production")
    with pytest.raises(ValidationError, match="platform_client_secret"):
        Settings(_env_file=None)
    with pytest.raises(ValidationError, match="client_secret"):
        WorkerSettings()
