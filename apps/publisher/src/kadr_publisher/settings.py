from typing import Self

from pydantic import SecretStr, model_validator
from pydantic_settings import SettingsConfigDict

from kadr_common.secrets import in_production, weak_secret
from kadr_common.worker import WorkerSettings


class PublisherSettings(WorkerSettings):
    model_config = SettingsConfigDict(
        env_prefix="KADR_PUBLISHER_", extra="ignore", hide_input_in_errors=True
    )

    client_id: str = "kadr-publisher"
    client_secret: SecretStr = SecretStr("kadr-publisher-dev-secret")
    port: int = 8013
    stats_interval_seconds: int = 3600
    schedule_interval_seconds: int = 30
    companion_sync_interval_seconds: int = 900
    attempts: int = 3
    careers_revalidate_url: str | None = None
    careers_revalidate_secret: SecretStr = SecretStr("")

    @model_validator(mode="after")
    def refuse_open_revalidation(self) -> Self:
        if (
            in_production(self.env)
            and self.careers_revalidate_url
            and weak_secret(self.careers_revalidate_secret.get_secret_value())
        ):
            raise ValueError("careers_revalidate_secret is missing, short or a development value")
        return self
