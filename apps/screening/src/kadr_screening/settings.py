from pydantic import SecretStr
from pydantic_settings import SettingsConfigDict

from kadr_common.worker import WorkerSettings


class ScreeningSettings(WorkerSettings):
    model_config = SettingsConfigDict(
        env_prefix="KADR_SCREENING_", extra="ignore", hide_input_in_errors=True
    )

    client_id: str = "kadr-screening"
    client_secret: SecretStr = SecretStr("kadr-screening-dev-secret")
    port: int = 8012
    retry_interval_seconds: int = 300
    retry_window_hours: int = 24
    rescreen_per_minute: int = 60
