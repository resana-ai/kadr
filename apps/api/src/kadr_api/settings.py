from functools import lru_cache
from typing import Self

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from kadr_api.domain.money import LIMITS
from kadr_common.import_issues import DEFAULT_INTAKE_FILES
from kadr_common.secrets import in_production, weak_database, weak_secret


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="KADR_", env_file=".env", extra="ignore", hide_input_in_errors=True
    )

    env: str = "dev"
    root_path: str = ""
    public_base_url: str = "http://localhost:3000"
    prompts_dir: str | None = None
    migrations_root: str | None = None
    register_with_platform: bool = True
    video_meeting_base: str = "https://meet.jit.si"
    careers_base_url: str = "http://localhost:3100"
    shafaf_api_url: str | None = None
    sohbat_web_url: str | None = None
    tavan_web_url: str | None = None
    api_public_url: str = "http://localhost:8000"
    gateway_base_url: str | None = None

    database_url: str = "postgresql+asyncpg://kadr_app:kadr_app@localhost:5432/kadr"
    migration_database_url: str = "postgresql+asyncpg://kadr:kadr@localhost:5432/kadr"
    db_pool_size: int = Field(default=10, ge=1, le=100)
    db_max_overflow: int = Field(default=5, ge=0, le=100)
    redis_url: str | None = None
    kafka_bootstrap: str = "localhost:9092"
    bus: str = "kafka"

    oidc_issuer: str = "http://localhost:8080"
    oidc_jwks_url: str = "http://localhost:8080/.well-known/jwks.json"
    oidc_audience: str = "kadr"
    platform_api_url: str = "http://localhost:8080/platform/v1"
    platform_token_url: str = "http://localhost:8080/oauth/token"
    platform_client_id: str = "kadr"
    platform_client_secret: SecretStr = SecretStr("kadr-dev-secret")
    platform_ai_timeout: float = 120.0
    compact_job_draft: bool = False
    trusted_service_clients: list[str] = Field(
        default_factory=lambda: ["kadr", "kadr-publisher", "kadr-intake", "kadr-screening"]
    )

    encryption_master_key: SecretStr = SecretStr("dev-only-master-key-change-me-0123456789")
    portal_token_ttl_days: int = 90
    embedded_relay: bool = True
    otel_endpoint: str | None = None
    log_level: str = "INFO"
    log_json: bool = True
    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:3000", "http://localhost:3100"]
    )
    intake_max_zip_files: int = Field(default=DEFAULT_INTAKE_FILES, ge=1)
    captcha_difficulty: int = 16
    ratelimit_read_per_minute: int = 600
    ratelimit_write_per_minute: int = 120
    ratelimit_apply_per_minute: int = 5
    ratelimit_uploads_per_apply: int = 4
    ratelimit_portal_links_per_hour: int = 10
    ratelimit_tracking_per_minute: int = 120
    ratelimit_captcha_per_minute: int = 60
    ratelimit_portal_per_minute: int = 30
    ratelimit_public_read_per_minute: int = 240
    ratelimit_ai_per_minute: int = 20
    pay_limits_toman: dict[str, tuple[int, int]] = Field(default_factory=lambda: dict(LIMITS))
    trusted_proxy_cidrs: list[str] = Field(
        default_factory=lambda: [
            "127.0.0.0/8",
            "10.0.0.0/8",
            "172.16.0.0/12",
            "192.168.0.0/16",
            "::1/128",
            "fc00::/7",
        ]
    )

    @field_validator("pay_limits_toman")
    @classmethod
    def complete_pay_limits(cls, given: dict[str, tuple[int, int]]) -> dict[str, tuple[int, int]]:
        if unknown := sorted(set(given) - set(LIMITS)):
            raise ValueError(f"unknown kind of pay: {', '.join(unknown)}")
        if any(not 0 <= least < most for least, most in given.values()):
            raise ValueError("each limit is [least, most] in toman")
        return {**LIMITS, **given}

    @model_validator(mode="after")
    def refuse_unsafe_production(self) -> Self:
        if not in_production(self.env):
            return self
        weak = [
            name
            for name, shortest in (("platform_client_secret", 16), ("encryption_master_key", 32))
            if weak_secret(getattr(self, name).get_secret_value(), shortest)
        ]
        if weak_database(self.database_url):
            weak.append("database_url")
        if weak:
            raise ValueError(f"missing, short or development value for: {', '.join(weak)}")
        if not self.redis_url:
            raise ValueError("redis_url is required in production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
