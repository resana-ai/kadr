import sys
from pathlib import Path

from alembic import command
from alembic.config import Config

from kadr_api.settings import get_settings


def main() -> int:
    settings = get_settings()
    root = (
        Path(settings.migrations_root)
        if settings.migrations_root
        else Path(__file__).resolve().parents[2]
    )
    config = Config(str(root / "alembic.ini"))
    config.set_main_option("script_location", str(root / "migrations"))
    config.set_main_option("sqlalchemy.url", settings.migration_database_url.replace("%", "%%"))
    command.upgrade(config, "head")
    return 0


if __name__ == "__main__":
    sys.exit(main())
