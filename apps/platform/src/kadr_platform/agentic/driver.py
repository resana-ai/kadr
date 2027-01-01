import asyncio

import structlog

from kadr_platform.agentic import deep, runner
from kadr_platform.agentic.bench import Bench, now, report_to_parent, settings_for, tell_owner
from kadr_platform.errors import ProblemError
from kadr_platform.models import CopilotRun, Org, User
from kadr_platform.providers.llm import LlmUnavailableError
from kadr_platform.runtime import Runtime

log = structlog.get_logger(__name__)

STEPS = "steps"
DEEP = "deep"
MODES = (STEPS, DEEP)
_tasks: set[asyncio.Task[None]] = set()


def spawn(rt: Runtime, run_id: str, *, mode: str | None = None) -> None:
    task = asyncio.create_task(drive(rt, run_id, mode=mode))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


async def _inline(rt: Runtime, run_id: str) -> None:
    await drive(rt, run_id, inline=True)


async def _forget(rt: Runtime, run_id: str, *, deep_run: bool) -> None:
    store = runner.checkpoints(rt)
    try:
        await store.forget(run_id)
        if deep_run:
            await store.forget(deep.deep_thread(run_id))
    except Exception:
        log.exception("copilot.checkpoint_cleanup_failed", run_id=run_id)


async def drive(rt: Runtime, run_id: str, *, inline: bool = False, mode: str | None = None) -> None:
    resume: str | None = None
    deep_run = mode == DEEP
    await runner.compiled(rt)
    async with rt.sessionmaker() as session:
        run = await session.get(CopilotRun, run_id)
        if run is None or run.status != "running":
            return
        user = await session.get(User, run.user_id)
        org = await session.get(Org, run.org_id)
        if user is None or org is None:
            run.status = "failed"
            run.answer = "the person or the organization no longer exists"
            await session.commit()
            return
        config = await settings_for(session, run.org_id)
        bench = Bench(
            rt=rt, session=session, run=run, user=user, org=org, config=config, launch=_inline
        )
        failure = None
        try:
            if not deep_run and run.steps and not run.parent_id:
                deep_run = await deep.parked(rt, run.id)
            if await (deep.advance(bench) if deep_run else runner.advance(bench)):
                return
        except LlmUnavailableError:
            failure = "The AI service did not answer; try again in a moment."
        except ProblemError as exc:
            failure = f"The run stopped: {exc.detail}"
        except Exception as exc:
            log.exception("copilot.run_failed", run_id=run_id)
            failure = f"The run stopped: {type(exc).__name__}"
        if failure is not None:
            await session.rollback()
            await session.refresh(run)
            if run.status != "running":
                return
            run.status = "failed"
            run.answer = failure
        run.updated_at = now()
        if run.status in ("done", "failed"):
            await tell_owner(session, rt, run, "copilot_done", run.answer or run.status)
        resume = await report_to_parent(session, run)
        await session.commit()
    await _forget(rt, run_id, deep_run=deep_run)
    if resume is not None:
        if inline:
            await drive(rt, resume, inline=True)
        else:
            spawn(rt, resume)
