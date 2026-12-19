import os
from functools import lru_cache
from typing import Literal

from pydantic import BaseModel, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class LlmModel(BaseModel):
    id: str
    structured: Literal["json_schema", "json_object", "tools"] = "json_schema"
    input_cost_per_mtok: float = 0.0
    output_cost_per_mtok: float = 0.0
    reasoning_effort: Literal["low", "medium", "high"] | None = None
    use_provider_temperature: bool = False


class LlmProvider(BaseModel):
    name: str
    kind: Literal["openai", "anthropic"] = "openai"
    base_url: str
    models: list[LlmModel]
    api_key: SecretStr = SecretStr("")
    api_key_env: str | None = None
    external: bool = True
    require_free: bool = False
    timeout_seconds: float = 120.0
    max_concurrency: int = 4
    headers: dict[str, str] = Field(default_factory=dict)
    data_collection: Literal["allow", "deny"] = "deny"
    tagging: bool = False

    @model_validator(mode="after")
    def _free_only(self) -> LlmProvider:
        if self.require_free:
            paid = [m.id for m in self.models if not m.id.endswith(":free")]
            if paid:
                raise ValueError(f"provider {self.name} only allows free models, got {paid}")
        return self

    def key(self) -> str:
        if self.api_key_env:
            return os.environ.get(self.api_key_env, "")
        return self.api_key.get_secret_value()

    def ready(self) -> bool:
        return not self.api_key_env or bool(self.key())


class EmbeddingProvider(BaseModel):
    name: str
    base_url: str
    models: list[str]
    api_key: SecretStr = SecretStr("")
    api_key_env: str | None = None
    external: bool = True
    require_free: bool = False
    timeout_seconds: float = 30.0

    @model_validator(mode="after")
    def _free_only(self) -> EmbeddingProvider:
        if self.require_free:
            paid = [m for m in self.models if not m.endswith(":free")]
            if paid:
                raise ValueError(
                    f"embedding provider {self.name} only allows free models, got {paid}"
                )
        return self

    def key(self) -> str:
        if self.api_key_env:
            return os.environ.get(self.api_key_env, "")
        return self.api_key.get_secret_value()

    def ready(self) -> bool:
        return not self.api_key_env or bool(self.key())


class ClientConfig(BaseModel):
    id: str
    name: str
    kind: Literal["service", "web", "agent", "public"]
    secret: SecretStr | None = None
    redirect_uris: list[str] = Field(default_factory=list)
    post_logout_redirect_uris: list[str] = Field(default_factory=list)
    product: str | None = None
    first_party: bool = True
    allowed_scopes: list[str] = Field(default_factory=list)


class SsoProvider(BaseModel):
    name: str = "Resana SSO"
    issuer: str
    internal_issuer: str | None = None
    client_id: str
    client_secret: SecretStr = SecretStr("")
    client_secret_env: str | None = None
    scopes: str = "openid profile email organization"
    auto_redirect: bool = False
    link_by_email: bool = True
    require_verified_email: bool = True
    sync_orgs: bool = True
    create_orgs: bool = False
    default_role: str = "viewer"
    org_claim: str = "organization"
    end_session: bool = True
    timeout_seconds: float = 10.0

    def secret(self) -> str:
        if self.client_secret_env:
            return os.environ.get(self.client_secret_env, "")
        return self.client_secret.get_secret_value()

    def backchannel(self, url: str) -> str:
        if self.internal_issuer and url.startswith(self.issuer.rstrip("/")):
            return self.internal_issuer.rstrip("/") + url[len(self.issuer.rstrip("/")) :]
        return url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="PLATFORM_",
        env_file=".env",
        extra="ignore",
        env_nested_delimiter="__",
        hide_input_in_errors=True,
    )

    env: Literal["dev", "test", "e2e", "staging", "production"] = "dev"
    issuer: str = "http://localhost:8080"
    public_url: str = "http://localhost:8080"
    brand_name_fa: str = "رسانا"
    brand_name_en: str = "Resana"
    support_email: str = "support@localhost"

    database_url: str = "postgresql+asyncpg://platform:platform@localhost:5432/platform"
    redis_url: str | None = None
    kafka_bootstrap: str | None = None

    secret_key: SecretStr = SecretStr("")
    session_cookie: str = "resana_session"
    session_days: int = 30
    access_token_ttl: int = 900
    refresh_token_days: int = 30
    service_token_ttl: int = 3600
    login_code_ttl_minutes: int = 10
    otp_ttl_minutes: int = 5
    secure_cookies: bool = False
    clients: list[ClientConfig] = Field(default_factory=list)
    allow_dynamic_registration: bool = True
    staff_emails: list[str] = Field(default_factory=list)

    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None
    smtp_starttls: bool = True
    smtp_tls: bool = False
    mail_from: str = "Resana <no-reply@localhost>"
    inbound_domain: str = "in.localhost"
    inbound_smtp_host: str = "0.0.0.0"
    inbound_smtp_port: int = 2525
    inbound_max_bytes: int = 15 * 1024 * 1024

    sms_provider: Literal["kavenegar", "smsir"] | None = None
    sms_api_key: SecretStr | None = None
    sms_sender: str | None = None
    sms_template: str | None = None

    telegram_api_base: str = "https://api.telegram.org"
    bale_api_base: str = "https://tapi.bale.ai"
    eitaa_api_base: str = "https://eitaayar.ir/api"
    integration_apps: dict[str, dict[str, str]] = Field(default_factory=dict)
    integration_urls: dict[str, str] = Field(default_factory=dict)
    integration_return_origins: list[str] = Field(default_factory=list)

    storage_backend: Literal["filesystem", "s3"] = "filesystem"
    storage_path: str = "./var/files"
    s3_endpoint: str | None = None
    s3_bucket: str = "resana-files"
    s3_region: str = "us-east-1"
    s3_access_key: SecretStr | None = None
    s3_secret_key: SecretStr | None = None
    max_upload_bytes: int = 15 * 1024 * 1024
    clamd_host: str | None = None
    clamd_port: int = 3310
    require_malware_scan: bool = False

    llm_providers: list[LlmProvider] = Field(default_factory=list)
    llm_patience_seconds: float = 20.0
    llm_deadline_seconds: float = Field(default=100.0, gt=0, allow_inf_nan=False)
    embedding_provider: EmbeddingProvider | None = None
    qdrant_url: str | None = None
    qdrant_api_key: SecretStr | None = None
    qdrant_collection: str = "resana_vectors"
    ai_pii_masking: bool = True
    ai_max_retries: int = 1
    ai_assist_budget_seconds: float = Field(default=20.0, gt=0, le=120)
    copilot_engine: Literal["structured", "native"] = "structured"
    copilot_mode: Literal["steps", "deep"] = "steps"
    copilot_checkpointer: Literal["postgres", "memory"] = "postgres"
    prompts_dir: str | None = None
    migrations_root: str | None = None
    ocr_command: str | None = "tesseract"
    ocr_languages: str = "fas+eng"

    zarinpal_merchant_id: SecretStr | None = None
    zarinpal_sandbox: bool = True
    google_client_id: str | None = None
    google_client_secret: SecretStr | None = None
    sso: SsoProvider | None = None
    product_gateway_timeout_seconds: float = 8.0

    webhook_allow_private: bool = False
    webhook_timeout_seconds: float = 10.0
    webhook_max_age_hours: int = 24
    cors_origins: list[str] = Field(default_factory=list)
    ratelimit_login_per_minute: int = 10
    log_level: str = "INFO"
    log_json: bool = True
    otel_endpoint: str | None = None
    workers_embedded: bool = False

    @model_validator(mode="after")
    def _guard_production(self) -> Settings:
        key = self.secret_key.get_secret_value()
        if self.env in ("staging", "production"):
            if len(key) < 32:
                raise ValueError("PLATFORM_SECRET_KEY must be at least 32 characters")
            if not self.secure_cookies:
                raise ValueError("PLATFORM_SECURE_COOKIES must be true outside dev")
            if not self.smtp_host:
                raise ValueError("PLATFORM_SMTP_HOST is required outside dev")
            if self.require_malware_scan and not self.clamd_host:
                raise ValueError("PLATFORM_CLAMD_HOST is required when scanning is mandatory")
        elif len(key) < 32:
            raise ValueError("PLATFORM_SECRET_KEY must be set to at least 32 characters")
        return self

    @property
    def is_dev(self) -> bool:
        return self.env in ("dev", "test", "e2e")


@lru_cache
def get_settings() -> Settings:
    return Settings()
