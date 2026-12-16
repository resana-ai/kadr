import asyncio

import httpx

from kadr_common.worker import Handler, Loop, Runtime, run_worker
from kadr_intake.handler import TOPICS, Intake
from kadr_intake.settings import IntakeSettings


def main() -> None:
    settings = IntakeSettings()

    async def setup(
        runtime: Runtime,
    ) -> tuple[list[str], Handler, list[Loop]]:
        intake = Intake(
            runtime.platform,
            runtime.internal,
            httpx.AsyncClient(timeout=30),
            max_file_bytes=settings.max_file_bytes,
            max_zip_files=settings.max_zip_files,
            zip_parallelism=settings.zip_parallelism,
            shared_sources=settings.shared_sources,
        )
        return TOPICS, intake, []

    asyncio.run(run_worker("kadr-intake", "kadr_intake", settings, setup))


if __name__ == "__main__":
    main()
