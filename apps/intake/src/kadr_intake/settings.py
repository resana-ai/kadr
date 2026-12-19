from pydantic import Field, SecretStr
from pydantic_settings import SettingsConfigDict

from kadr_common.import_issues import DEFAULT_INTAKE_FILES
from kadr_common.worker import WorkerSettings


class IntakeSettings(WorkerSettings):
    model_config = SettingsConfigDict(
        env_prefix="KADR_INTAKE_", extra="ignore", hide_input_in_errors=True
    )

    client_id: str = "kadr-intake"
    client_secret: SecretStr = SecretStr("kadr-intake-dev-secret")
    port: int = 8011
    max_file_bytes: int = 10 * 1024 * 1024
    max_zip_files: int = Field(default=DEFAULT_INTAKE_FILES, ge=1)
    zip_parallelism: int = Field(default=2, ge=1, le=4)
    vaght_source: str = "https://vaght.resana.ai"
    sohbat_source: str = "https://sohbat.resana.ai"
    pazira_source: str = "https://pazira.resana.ai"
    tavan_source: str = "https://tavan.resana.ai"

    @property
    def shared_sources(self) -> dict[str, str]:
        return {
            "vaght": self.vaght_source,
            "sohbat": self.sohbat_source,
            "pazira": self.pazira_source,
            "tavan": self.tavan_source,
        }
