import asyncio
import os
import time
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import pytest
from api_harness import Factory, Stack
from sqlalchemy import func, select
from test_mcp import _agent

from kadr_api.db import system_session
from kadr_api.models import JobPosting
from kadr_common.platform import PlatformError

pytestmark = [pytest.mark.anyio, pytest.mark.integration]

NOTES = "Answer customers by phone and chat.\nFollow problems until they are solved."
WRITTEN = "You answer our customers by phone and chat and follow each problem until it is solved."
ANSWERS: dict[str, dict[str, Any]] = {
    "prompts/kadr/job_writer": {"description_en": WRITTEN, "missing_fields": []},
    "prompts/kadr/criteria_suggester": {
        "criteria": [{"text": "Two years with customers", "kind": "must", "weight": 3}],
        "knockouts": [],
    },
    "prompts/kadr/inclusive_check": {"flags": []},
}


def model(
    stack: Stack, monkeypatch: pytest.MonkeyPatch, answer: Callable[[str], Awaitable[Any]]
) -> list[str]:
    asked: list[str] = []

    async def ai(prompt: str, *_: Any, **__: Any) -> Any:
        asked.append(prompt)
        return await answer(prompt)

    monkeypatch.setattr(stack.app.state.platform, "ai", ai)
    return asked


async def writes(prompt: str) -> Any:
    return SimpleNamespace(
        output=ANSWERS[prompt], prompt_version=f"{prompt}@1", model_version="test"
    )


async def silent(prompt: str) -> Any:
    await asyncio.sleep(3600)


async def fails(prompt: str) -> Any:
    raise PlatformError(503, "the model does not answer")


async def ask(stack: Stack, title: str = "Customer Support Specialist") -> dict[str, Any]:
    client = await _agent(stack)
    return dict(
        await client.call(
            "create_job",
            title=title,
            raw_text=NOTES,
            city="Tehran",
            languages=["en"],
            salary_min_toman=25_000_000,
            salary_max_toman=35_000_000,
        )
    )


@pytest.mark.parametrize("answer", [silent, fails], ids=["silent", "error"])
async def test_the_draft_is_saved_without_the_model(
    stack: Stack, monkeypatch: pytest.MonkeyPatch, answer: Any
) -> None:
    asked = model(stack, monkeypatch, answer)
    started = time.monotonic()
    title = f"Customer Support {answer.__name__}"
    made = await ask(stack, title)
    assert time.monotonic() - started < 10
    assert asked == [], "the tool itself waits for no model"
    assert made["draft"]["state"] == "preparing"
    assert "Do not create the job again" in made["saved"]
    assert made["edit_url"].endswith(f"/jobs/{made['job_id']}/edit")
    sara = await stack.as_user("sara")
    listed = (await sara.get("/v1/jobs", params={"status": "draft", "q": title})).json()
    assert [j["id"] for j in listed["items"]] == [made["job_id"]], "exactly one draft"
    job = (await sara.get(f"/v1/jobs/{made['job_id']}")).json()
    assert job["description_en"] == NOTES
    assert job["salary"]["min"]["amount"] == 250_000_000
    assert job["salary"]["max"]["amount"] == 350_000_000
    assert job["city"] == "Tehran"

    if answer is silent:
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(stack.run_job("job_drafts"), 1)
        assert (await sara.get(f"/v1/jobs/{job['id']}")).json()["description_en"] == NOTES
        assert await stack.run_job("job_drafts") == 0, "a running try is not started twice"
        model(stack, monkeypatch, writes)
        assert await stack.run_job("job_drafts", datetime.now(UTC) + timedelta(minutes=11)) == 1
        return

    now = datetime.now(UTC)
    for wait in (0, 2, 10):
        assert await stack.run_job("job_drafts", now + timedelta(minutes=wait)) == 0
    assert len(asked) == 3
    failed = (await sara.get(f"/v1/jobs/{job['id']}")).json()
    assert failed["draft"]["state"] == "failed"
    assert failed["description_en"] == NOTES
    client = await _agent(stack)
    assert "prepare_job_draft" in (await client.call("get_job", job_id=job["id"]))["draft_note"]

    model(stack, monkeypatch, writes)
    again = await client.call("prepare_job_draft", job_id=job["id"])
    assert "error" not in again, again
    assert await stack.run_job("job_drafts") == 1
    assert (await sara.get(f"/v1/jobs/{job['id']}")).json()["description_en"] == WRITTEN


async def test_a_slow_model_fills_the_same_draft(
    stack: Stack, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def slow(prompt: str) -> Any:
        await asyncio.sleep(0.3)
        return await writes(prompt)

    model(stack, monkeypatch, slow)
    made = await ask(stack)
    assert await stack.run_job("job_drafts") == 1
    client = await _agent(stack)
    job = await client.call("get_job", job_id=made["job_id"])
    assert job["draft"]["state"] == "ready"
    assert job["description_en"] == WRITTEN
    assert [c["text"] for c in job["suggested_criteria"]] == ["Two years with customers"]
    assert job["criteria"] == [], "a suggestion counts only after a person confirms it"
    assert await stack.run_job("job_drafts") == 0


async def test_what_a_person_wrote_meanwhile_stays(
    stack: Stack, monkeypatch: pytest.MonkeyPatch
) -> None:
    sara = await stack.as_user("sara")
    model(stack, monkeypatch, writes)
    made = await ask(stack)
    job = (await sara.get(f"/v1/jobs/{made['job_id']}")).json()
    own = "I wrote this text myself and it has to stay exactly like this in the ad."
    res = await sara.patch(
        f"/v1/jobs/{job['id']}",
        json={
            "description_en": own,
            "criteria": [{"text": "Calm on the phone", "kind": "must"}],
        },
        headers={"If-Match": f'"{job["version"]}"'},
    )
    assert res.status_code == 200, res.text
    assert await stack.run_job("job_drafts") == 1
    after = (await sara.get(f"/v1/jobs/{job['id']}")).json()
    assert after["description_en"] == own
    assert [c["text"] for c in after["criteria"]] == ["Calm on the phone"]
    assert after["draft"] | {"asked_at": ""} == {
        "state": "ready",
        "asked_at": "",
        "missing": [],
        "kept": ["criteria", "text"],
    }


async def test_what_a_person_writes_while_the_model_is_writing_stays(
    stack: Stack, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked, let = asyncio.Event(), asyncio.Event()

    async def held(prompt: str) -> Any:
        asked.set()
        await let.wait()
        return await writes(prompt)

    model(stack, monkeypatch, held)
    made = await ask(stack)
    writing = asyncio.create_task(stack.run_job("job_drafts"))
    await asyncio.wait_for(asked.wait(), 10)
    sara = await stack.as_user("sara")
    job = (await sara.get(f"/v1/jobs/{made['job_id']}")).json()
    own = "This is my own text, written while the model was still busy with the same draft."
    res = await asyncio.wait_for(
        sara.patch(
            f"/v1/jobs/{job['id']}",
            json={"description_en": own},
            headers={"If-Match": f'"{job["version"]}"'},
        ),
        5,
    )
    assert res.status_code == 200, res.text
    let.set()
    assert await writing == 1
    after = (await sara.get(f"/v1/jobs/{job['id']}")).json()
    assert after["description_en"] == own
    assert after["draft"]["kept"] == ["text"]
    assert after["version"] > res.json()["version"]


async def test_missing_criteria_do_not_lose_the_text(
    stack: Stack, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def half(prompt: str) -> Any:
        if prompt.endswith("job_writer"):
            return await writes(prompt)
        raise PlatformError(503, "the model does not answer")

    model(stack, monkeypatch, half)
    made = await ask(stack)
    assert await stack.run_job("job_drafts") == 1
    sara = await stack.as_user("sara")
    job = (await sara.get(f"/v1/jobs/{made['job_id']}")).json()
    assert job["description_en"] == WRITTEN
    assert job["criteria"] == []
    assert job["draft"]["missing"] == ["criteria", "wording"]


async def test_publishing_waits_for_no_model(
    stack: Stack, factory: Factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    cutoff = datetime.now(UTC)
    model(stack, monkeypatch, fails)
    pending = select(func.count()).select_from(JobPosting).where(JobPosting.text_due_at <= cutoff)
    previous: int | None = None
    while True:
        async with system_session(stack.app.state.sessionmaker) as session:
            remaining = await session.scalar(pending)
        if not remaining:
            break
        assert previous is None or remaining < previous
        previous = remaining
        await stack.run_job("posting_texts", cutoff)
    job = await factory.open_job(title="Board Text Role")
    asked = model(stack, monkeypatch, silent)
    sara = await stack.as_user("sara")
    res = await sara.post(
        f"/v1/jobs/{job['id']}/publications",
        json={"channels": [{"channel": "karboom", "mode": "guided_manual"}]},
    )
    assert res.status_code == 201, res.text
    assert asked == []

    async def shorter(prompt: str) -> Any:
        return SimpleNamespace(
            output={"text": "A short text for the board."}, prompt_version="p@1", model_version="t"
        )

    asked = model(stack, monkeypatch, shorter)
    assert await stack.run_job("posting_texts") == 1
    rows = (await sara.get(f"/v1/jobs/{job['id']}/publications")).json()["items"]
    [row] = [r for r in rows if r["channel"] == "karboom"]
    assert row["manual_kit"]["text"].startswith("A short text for the board.")
    assert row["tracking_url"] in row["manual_kit"]["text"]
    assert await stack.run_job("posting_texts") == 0


async def test_a_useless_answer_costs_only_its_own_part(
    stack: Stack, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def odd(prompt: str) -> Any:
        if not prompt.endswith("criteria_suggester"):
            return await writes(prompt)
        output = {
            "criteria": [
                {"text": "Two years with customers", "kind": "must_have"},
                {"text": "Calm on the phone", "kind": "must", "weight": 2},
            ],
            "knockouts": "none",
        }
        return SimpleNamespace(output=output, prompt_version="1", model_version="test")

    model(stack, monkeypatch, odd)
    made = await ask(stack, "Customer Support Odd")
    assert await stack.run_job("job_drafts") == 1
    job = await (await _agent(stack)).call("get_job", job_id=made["job_id"])
    assert job["description_en"] == WRITTEN
    assert [c["text"] for c in job["suggested_criteria"]] == ["Calm on the phone"]


async def test_title_saved_during_generation_has_a_durable_comparison(
    stack: Stack, monkeypatch: pytest.MonkeyPatch
) -> None:
    entered, resume = asyncio.Event(), asyncio.Event()

    async def paused(prompt: str) -> Any:
        entered.set()
        await resume.wait()
        return await writes(prompt)

    model(stack, monkeypatch, paused)
    made = await ask(stack, "Original title")
    path = f"/v1/jobs/{made['job_id']}"
    worker = asyncio.create_task(stack.run_job("job_drafts"))
    try:
        await asyncio.wait_for(entered.wait(), 5)
        sara = await stack.as_user("sara")
        original = await sara.get(path)
        edited = await sara.patch(
            path,
            json={"title": "Revised role"},
            headers={"If-Match": original.headers["etag"]},
        )
        assert edited.status_code == 200
    finally:
        resume.set()
        assert await worker == 1
    current = (await sara.get(path)).json()
    assert current["title"] == "Revised role"
    assert current["description_en"] == NOTES
    assert current["criteria"] == []
    comparison = current["draft_comparison"]
    assert comparison["based_on_title"] == "Original title"
    assert comparison["original_text"] == NOTES
    assert comparison["suggestion"]["description_en"] == WRITTEN
    assert comparison["suggestion"]["suggested_criteria"][0]["weight"] == 3
    assert current["draft"]["kept"] == ["criteria", "text", "title"]
    assert (await sara.get(path)).json()["draft_comparison"] == comparison
    assert (await (await stack.as_user("sara", stack.other_org)).get(path)).status_code in (
        403,
        404,
    )


async def test_expired_lease_cannot_replace_already_saved_suggestions(
    stack: Stack, monkeypatch: pytest.MonkeyPatch
) -> None:
    entered, release = asyncio.Event(), asyncio.Event()

    async def late(prompt: str) -> Any:
        entered.set()
        await release.wait()
        raise PlatformError(503, "earlier worker timed out")

    model(stack, monkeypatch, late)
    made = await ask(stack, "Lease reclaim")
    old = asyncio.create_task(stack.run_job("job_drafts"))
    try:
        await asyncio.wait_for(entered.wait(), 5)
        model(stack, monkeypatch, writes)
        assert await stack.run_job("job_drafts", datetime.now(UTC) + timedelta(minutes=11)) == 1
    finally:
        release.set()
        assert await old == 0
    current = (await (await stack.as_user("sara")).get(f"/v1/jobs/{made['job_id']}")).json()
    assert current["draft"]["state"] == "ready"
    assert current["description_en"] == WRITTEN
    assert await stack.run_job("job_drafts", datetime.now(UTC) + timedelta(hours=1)) == 0


def _observe_draft(
    stack: Stack,
    monkeypatch: pytest.MonkeyPatch,
    began: asyncio.Event | None = None,
) -> list[str]:
    import httpx

    from kadr_platform.providers.llm import (
        LlmOutputError,
        LlmUnavailableError,
        OpenAiCompatible,
    )

    observations: list[str] = []
    phases = {"job_writer", "criteria_suggester", "inclusive_check", "job_brief"}

    async def observe(layer: str, phase: str, work: Awaitable[Any]) -> Any:
        safe_phase = phase if phase in phases else "other"
        started = time.monotonic()
        outcome = "interrupted"
        try:
            result = await work
        except LlmOutputError:
            outcome = "schema_rejected"
            raise
        except LlmUnavailableError as exc:
            outcome = (
                "provider_timeout"
                if isinstance(exc.__cause__, httpx.TimeoutException)
                else "unavailable"
            )
            raise
        except PlatformError as exc:
            outcome = f"platform_{int(exc.status)}"
            raise
        except asyncio.CancelledError:
            outcome = "cancelled"
            raise
        else:
            outcome = "ok"
            return result
        finally:
            observations.append(f"{layer}.{safe_phase}={outcome}/{time.monotonic() - started:.1f}s")

    send = OpenAiCompatible.complete
    client = stack.app.state.platform
    chat = client.ai

    async def timed_provider(self: Any, model: Any, request: Any, **options: Any) -> Any:
        return await observe(
            "repair" if options.get("repair") else "provider",
            request.schema_name,
            send(self, model, request, **options),
        )

    async def timed_platform(prompt_id: str, *args: Any, **options: Any) -> Any:
        if began:
            began.set()
        return await observe(
            "platform", prompt_id.rsplit("/", 1)[-1], chat(prompt_id, *args, **options)
        )

    monkeypatch.setattr(OpenAiCompatible, "complete", timed_provider)
    monkeypatch.setattr(client, "ai", timed_platform)
    return observations


@pytest.mark.ai
async def test_live_mcp_draft_without_publication(
    stack: Stack, monkeypatch: pytest.MonkeyPatch
) -> None:
    from kadr_api.settings import get_settings

    client = await _agent(stack)
    made = await asyncio.wait_for(
        client.call(
            "create_job",
            title="Customer Support Representative",
            raw_text=NOTES,
            city="Tehran",
            languages=["en"],
        ),
        timeout=10,
    )
    assert made["draft"]["state"] == "preparing"
    job_id = made["job_id"]
    path = f"/v1/jobs/{job_id}"
    sara = await stack.as_user("sara")
    before = (await sara.get(path)).json()
    assert before["status"] == "draft"
    assert before["description_en"] == NOTES
    trace = _observe_draft(stack, monkeypatch)
    try:
        done = await asyncio.wait_for(stack.run_job("job_drafts"), 180)
    finally:
        print("KADR_DRAFT_TIMING", *trace, flush=True)
    assert done == 1, trace
    completed = await client.call("get_job", job_id=job_id)
    assert completed["draft"]["state"] == "ready"
    assert completed["description_en"]
    assert completed["description_en"] != NOTES
    assert completed["suggested_criteria"]
    assert not completed["criteria"]
    after = (await sara.get(path)).json()
    assert after["status"] == "draft"
    assert not after["published_at"]
    assert after["draft_comparison"]["suggestion"]["description_en"] == after["description_en"]
    assert after["ai_meta"]["model"]
    assert not after["draft"]["missing"], trace
    if os.getenv("KADR_TEST_FREE_CHAT_ONLY") == "1":
        assert after["ai_meta"]["model"].startswith("openrouter/")
        assert after["ai_meta"]["model"].endswith(":free")
    if get_settings().compact_job_draft:
        assert [entry.split("=")[0] for entry in trace if entry.startswith("platform.")] == [
            "platform.job_brief"
        ], trace
        assert after["draft_comparison"]["suggestion"]["prompt_version"].startswith(
            "prompts/kadr/job_brief@"
        )
        suggestions = after["description_en"].splitlines()
        assert suggestions[0] == "## What you will do"
        assert sorted(row[2:] for row in suggestions if row.startswith("- ")) == sorted(
            NOTES.splitlines()
        )
        assert {item["text"] for item in completed["suggested_criteria"]} == set(NOTES.splitlines())
        assert all(item["kind"] == "nice" for item in completed["suggested_criteria"])


async def test_compact_draft_modes_preserve_manual_work_and_reject_invented_lines(
    stack: Stack, monkeypatch: pytest.MonkeyPatch
) -> None:
    from kadr_api.settings import get_settings

    monkeypatch.setattr(get_settings(), "compact_job_draft", True)
    selected = [1, 7]

    async def choose(prompt: str) -> Any:
        assert prompt == "prompts/kadr/job_brief"
        return SimpleNamespace(
            output={"duties": selected, "required": [], "preferred": [], "omit": []},
            prompt_version=prompt + "@1",
            model_version="case",
        )

    asked = model(stack, monkeypatch, choose)
    made = await ask(stack)
    path = f"/v1/jobs/{made['job_id']}"
    sara = await stack.as_user("sara")
    now = datetime.now(UTC)
    assert await stack.run_job("job_drafts", now) == 0
    saved = (await sara.get(path)).json()
    assert saved["description_en"] == NOTES
    assert not saved["criteria"]
    assert saved["draft"]["state"] == "preparing"
    own = "Edited by a person after the first draft."
    update = await sara.patch(
        path, json={"description_en": own}, headers={"If-Match": f'"{saved["version"]}"'}
    )
    assert update.status_code == 200
    selected[:] = [2, 1]
    assert await stack.run_job("job_drafts", now + timedelta(minutes=2)) == 1
    final = (await sara.get(path)).json()
    assert final["description_en"] == own
    assert final["draft"]["state"] == "ready"
    assert final["draft"]["kept"] == ["text"]
    client = await _agent(stack)
    job = await client.call("get_job", job_id=made["job_id"])
    assert not job["criteria"]
    assert len(job["suggested_criteria"]) == 2
    assert final["ai_meta"]["model"] == "case"
    assert final["draft_comparison"]["suggestion"]["prompt_version"] == "prompts/kadr/job_brief@1"
    suggested = final["draft_comparison"]["suggestion"]["description_en"]
    one, two = NOTES.splitlines()
    assert suggested.index(two) < suggested.index(one)
    assert final["draft_comparison"]["original_text"] == NOTES
    assert await stack.run_job("job_drafts", now + timedelta(hours=1)) == 0
    assert asked == ["prompts/kadr/job_brief"] * 2


FA_NOTES = (
    "به درخواست‌های مشتریان پاسخ دهید.\n"
    "درخواست‌های باز را تا زمان حل مشکل پیگیری کنید.\n"
    "تسلط به نگارش فارسی الزامی است."
)


async def _edit_persian_draft(
    stack: Stack, began: asyncio.Event, trace: list[str], *, hosted: bool
) -> None:
    client = await _agent(stack)
    original = "کارشناس پشتیبانی مشتریان"
    title = "کارشناس پشتیبانی نوشتاری"
    revised = "پیگیری پیام‌های مشتریان و مستندسازی پاسخ‌ها در سامانه شرکت."
    made = await asyncio.wait_for(
        client.call(
            "create_job", title=original, raw_text=FA_NOTES, city="تهران", languages=["fa"]
        ),
        timeout=10,
    )
    assert made["draft"]["state"] == "preparing"
    job_id = made["job_id"]
    path = f"/v1/jobs/{job_id}"
    sara = await stack.as_user("sara")
    before = (await sara.get(path)).json()
    assert before["status"] == "draft"
    assert before["description_fa"] == FA_NOTES
    task = asyncio.create_task(stack.run_job("job_drafts"))
    try:
        await asyncio.wait_for(began.wait(), 8)
        assert not task.done()
        edited = await sara.patch(
            path,
            json={"title": title, "description_fa": revised},
            headers={"If-Match": f'"{before["version"]}"'},
        )
        assert edited.status_code == 200
        assert not task.done()
        assert await asyncio.wait_for(task, 180) == 1, trace
    finally:
        if not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        if hosted:
            print("KADR_DRAFT_TIMING", *trace, flush=True)
    after = (await sara.get(path)).json()
    assert after["status"] == "draft"
    assert not after["published_at"]
    assert after["title"] == title
    assert after["description_fa"] == revised
    assert after["draft"]["state"] == "ready"
    assert after["draft"]["kept"] == ["criteria", "text", "title"]
    comparison = after["draft_comparison"]
    assert comparison["original_text"] == FA_NOTES
    assert comparison["based_on_title"] == original
    suggested = comparison["suggestion"]
    assert suggested["prompt_version"].startswith("prompts/kadr/job_brief@")
    assert "کارهایی که انجام می‌دهید" in suggested["description_fa"]
    assert "آنچه لازم دارید" in suggested["description_fa"]
    tasks = FA_NOTES.splitlines()
    assert sorted(
        line[2:] for line in suggested["description_fa"].splitlines() if line.startswith("- ")
    ) == sorted(tasks)
    assert {c["text"]: c["kind"] for c in suggested["suggested_criteria"]} == {
        tasks[0]: "nice",
        tasks[1]: "nice",
        tasks[2]: "must",
    }
    completed = await client.call("get_job", job_id=job_id)
    assert completed["description_fa"] == revised
    assert not completed["criteria"]
    assert not completed["suggested_criteria"]
    assert await stack.run_job("job_drafts") == 0
    if hosted:
        assert after["ai_meta"]["model"].startswith("openrouter/")
        assert after["ai_meta"]["model"].endswith(":free")
        assert [entry.split("=")[0] for entry in trace if entry.startswith("platform.")] == [
            "platform.job_brief"
        ]


async def test_persian_draft_retains_edits_in_flight(
    stack: Stack, monkeypatch: pytest.MonkeyPatch
) -> None:
    from kadr_api.settings import get_settings

    monkeypatch.setattr(get_settings(), "compact_job_draft", True)
    began = asyncio.Event()

    async def answer(prompt: str) -> Any:
        assert prompt == "prompts/kadr/job_brief"
        began.set()
        await asyncio.sleep(0.8)
        return SimpleNamespace(
            output={"duties": [2, 1], "required": [3], "preferred": [], "omit": []},
            prompt_version=prompt + "@1",
            model_version="case",
        )

    model(stack, monkeypatch, answer)
    await _edit_persian_draft(stack, began, [], hosted=False)


@pytest.mark.ai
async def test_live_persian_draft_retains_edits(
    stack: Stack, monkeypatch: pytest.MonkeyPatch
) -> None:
    from kadr_api.settings import get_settings

    if os.getenv("KADR_TEST_FREE_CHAT_ONLY") != "1" or not get_settings().compact_job_draft:
        pytest.skip("opt in to compact drafting on the free-only test provider")
    began = asyncio.Event()
    trace = _observe_draft(stack, monkeypatch, began)
    await _edit_persian_draft(stack, began, trace, hosted=True)
