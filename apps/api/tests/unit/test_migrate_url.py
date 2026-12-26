from unittest.mock import patch

from sqlalchemy.engine import make_url

from kadr_api import migrate
from kadr_api.settings import Settings


def test_migration_preserves_percent_encoded_credentials() -> None:
    url = "postgresql+asyncpg://fixture:one%40two%25%2F%3A@db.example.test/kadr"
    settings = Settings(_env_file=None, migration_database_url=url)
    with (
        patch.object(migrate, "get_settings", return_value=settings),
        patch.object(migrate.command, "upgrade") as upgrade,
    ):
        assert migrate.main() == 0
    config, revision = upgrade.call_args.args
    assert revision == "head"
    assert config.get_main_option("sqlalchemy.url") == url
    assert make_url(config.get_section("alembic")["sqlalchemy.url"]).password == "one@two%/:"
