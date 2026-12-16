import asyncio
from datetime import timedelta

from kadr_common.worker import Handler, Loop, Runtime, every, run_worker, until_ok
from kadr_screening.handler import TOPICS, Screening
from kadr_screening.settings import ScreeningSettings


def main() -> None:
    settings = ScreeningSettings()

    async def setup(
        runtime: Runtime,
    ) -> tuple[list[str], Handler, list[Loop]]:
        screening = Screening(
            runtime.platform,
            runtime.internal,
            retry_interval=timedelta(seconds=settings.retry_interval_seconds),
            retry_window=timedelta(hours=settings.retry_window_hours),
            rescreen_per_minute=settings.rescreen_per_minute,
        )

        async def retry_loop() -> None:
            await until_ok(screening.recover, name="recover_pending_ai")
            await every(60, screening.retry_pending, name="retry_pending_ai")

        return TOPICS, screening, [retry_loop]

    asyncio.run(run_worker("kadr-screening", "kadr_screening", settings, setup))


if __name__ == "__main__":
    main()
