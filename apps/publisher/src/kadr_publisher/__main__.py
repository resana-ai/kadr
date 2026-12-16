import asyncio

from kadr_common.worker import Handler, Loop, Runtime, every, run_worker, until_ok
from kadr_publisher.handler import TOPICS, CareersCache, Publisher
from kadr_publisher.settings import PublisherSettings


def main() -> None:
    settings = PublisherSettings()

    async def setup(
        runtime: Runtime,
    ) -> tuple[list[str], Handler, list[Loop]]:
        publisher = Publisher(
            runtime.platform,
            runtime.internal,
            attempts=settings.attempts,
            careers=CareersCache(
                settings.careers_revalidate_url,
                settings.careers_revalidate_secret.get_secret_value(),
            ),
        )

        async def due_loop() -> None:
            await until_ok(publisher.load_scheduled, name="load_scheduled")
            await every(
                settings.schedule_interval_seconds, publisher.run_due, name="scheduled_publish"
            )

        async def stats_loop() -> None:
            await every(
                settings.stats_interval_seconds, publisher.refresh_stats, name="refresh_stats"
            )

        async def sync_loop() -> None:
            await every(
                settings.companion_sync_interval_seconds,
                publisher.sync_due,
                name="companion_applicants",
            )

        return TOPICS, publisher, [due_loop, stats_loop, sync_loop]

    asyncio.run(run_worker("kadr-publisher", "kadr_publisher", settings, setup))


if __name__ == "__main__":
    main()
