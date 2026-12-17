import asyncio
import sys

from kadr_api.careers_cache import KadrSession
from kadr_api.jobs.core import Scheduler, run_named
from kadr_api.platform_client import build_platform
from kadr_api.settings import get_settings
from kadr_common.bus import install_signal_handlers
from kadr_common.db import create_sessionmaker
from kadr_common.telemetry import setup_logging


async def _run(name: str) -> int:
    settings = get_settings()
    engine, sessionmaker = create_sessionmaker(
        settings.database_url, pool_size=2, session_class=KadrSession
    )
    platform = build_platform(settings)
    try:
        if name == "scheduler":
            scheduler = Scheduler(sessionmaker, platform)

            install_signal_handlers(scheduler.stop)
            await scheduler.run()
            return 0
        return await run_named(name, sessionmaker, platform)
    finally:
        await platform.aclose()
        await engine.dispose()


def main(name: str | None = None) -> None:
    job = name or (sys.argv[1] if len(sys.argv) > 1 else "scheduler")
    setup_logging(f"kadr-api.jobs.{job}", get_settings().log_level, json=get_settings().log_json)
    asyncio.run(_run(job))


if __name__ == "__main__":
    main()
