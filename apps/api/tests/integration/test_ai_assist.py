import asyncio
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from api_harness import Stack
from sqlalchemy import select
from test_copilot import ScriptedLlm, _core

pytestmark = [pytest.mark.anyio, pytest.mark.integration]

ASSIST = "/platform/v1/ai/assist"
CLASSIFY = "/platform/v1/ai/classify"
PIPELINE: dict[str, Any] = {
    "open_roles": 4,
    "candidates": 37,
    "stalled": 6,
    "hiring_paused": False,
    "owner": "sara.rezaei@diginow.example",
    "stages": [{"name": "Interview", "count": 9}, {"name": "Offer", "count": 2}],
}
LABELS = [
    {"value": "healthy", "description": "moving at the usual pace"},
    {"value": "at_risk", "description": "candidates are waiting too long"},
]


def answer(headline: str, **fields: Any) -> dict[str, Any]:
    return {
        "headline": headline,
        "points": [],
        "label": "",
        "confidence": 0,
        "rationale": "",
        "actions": [],
        "draft": "",
        **fields,
    }


def ask(task: str = "summarize", **fields: Any) -> dict[str, Any]:
    return {
        "product": "kadr",
        "surface": "pipeline",
        "task": task,
        "title": "Hiring pipeline",
        "context": PIPELINE,
        **fields,
    }


class Broken:
    configured = True

    def __init__(self) -> None:
        self.requests: list[Any] = []

    async def complete(self, request: Any) -> Any:
        from kadr_platform.providers.llm import LlmUnavailableError

        self.requests.append(request)
        raise LlmUnavailableError("every route is down")


class Slow(Broken):
    async def complete(self, request: Any) -> Any:
        self.requests.append(request)
        await asyncio.sleep(5)
        return SimpleNamespace(output=answer("too late"), model="slow", provider="test")


async def _other(stack: Stack) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        base_url=stack.platform_url,
        headers={
            "Authorization": f"Bearer {await stack.token('parisa')}",
            "X-Resana-Org": stack.other_org,
        },
        timeout=30,
    )


async def test_a_page_gets_a_summary_grounded_in_what_it_shows(
    stack: Stack, platform_env: dict[str, Any]
) -> None:
    from kadr_platform.models import AiCall, AuditEvent

    rt = platform_env["__app"].state.rt
    original = rt.llm
    llm = ScriptedLlm(
        [
            answer(
                "6 of 37 candidates are stalled across 4 open roles.",
                points=[
                    {"text": "9 candidates are in interviews and 2 have offers.", "tone": "good"},
                    {"text": "Stalled candidates waited 21 days on average.", "tone": "risk"},
                    {"text": "Ask [EMAIL_1] to clear the 6 stalled ones.", "tone": "loud"},
                ],
                label="healthy",
                confidence=0.9,
                rationale="looks fine",
                actions=[
                    {"label": "Nudge reviewers", "prompt": "Remind the reviewers of the 6 stalled"},
                    {"label": "Close 99 roles", "prompt": "Close 99 roles today"},
                ],
                draft="not asked for",
            ),
            answer("Fresh look: 4 roles are open."),
        ]
    )
    rt.llm = llm
    try:
        core = await _core(stack, "leila")
        body = ask(instruction="What needs my attention?")
        first = await core.post(ASSIST, json=body)
        assert first.status_code == 200, first.text
        out = first.json()
        assert out["task"] == "summarize"
        assert out["headline"] == "6 of 37 candidates are stalled across 4 open roles."
        assert out["points"] == [
            {"text": "9 candidates are in interviews and 2 have offers.", "tone": "good"},
            {
                "text": "Ask sara.rezaei@diginow.example to clear the 6 stalled ones.",
                "tone": "neutral",
            },
        ]
        assert out["label"] is None
        assert out["draft"] is None
        assert out["actions"] == [
            {"label": "Nudge reviewers", "prompt": "Remind the reviewers of the 6 stalled"}
        ]
        assert (out["source"], out["model"], out["cached"]) == ("model", "scripted", False)
        assert out["generated_at"].endswith("+00:00")
        request = llm.requests[0]
        assert "sara.rezaei@diginow.example" not in request.user
        assert "[EMAIL_1]" in request.user
        assert "What the person asked: What needs my attention?" in request.user
        assert "Kadr, the applicant tracking system" in request.system
        assert "Write in English" in request.system
        assert request.schema_name == "resana_assist"
        assert f"org:{stack.org}" in request.tags
        assert "feature:assist" in request.tags
        assert request.end_user == stack.org

        again = await core.post(ASSIST, json=body)
        assert again.status_code == 200
        assert again.json() == {**out, "cached": True}
        assert len(llm.requests) == 1
        fresh = await core.post(ASSIST, json={**body, "refresh": True})
        assert fresh.json()["headline"] == "Fresh look: 4 roles are open."
        assert fresh.json()["cached"] is False
        assert len(llm.requests) == 2

        async with stack.prt.sessionmaker() as session:
            events = (
                await session.scalars(
                    select(AuditEvent)
                    .where(
                        AuditEvent.org_id == stack.org,
                        AuditEvent.action == "ai.assist",
                        AuditEvent.actor["id"].astext == stack.uid("leila"),
                    )
                    .order_by(AuditEvent.id)
                )
            ).all()
            assert [e.meta for e in events] == [
                {"product": "kadr", "surface": "pipeline", "task": "summarize", "source": "model"},
                {"product": "kadr", "surface": "pipeline", "task": "summarize", "source": "model"},
            ]
            calls = (
                await session.scalars(
                    select(AiCall)
                    .where(
                        AiCall.org_id == stack.org, AiCall.prompt_id == "resana/assist/summarize"
                    )
                    .order_by(AiCall.created_at.desc())
                )
            ).all()
            assert len(calls) >= 2
            assert (calls[0].status, calls[0].model, calls[0].product) == ("ok", "scripted", "kadr")
            assert calls[0].masked_entities == 1
            assert calls[0].input_tokens + calls[0].output_tokens == 2
    finally:
        rt.llm = original


async def test_every_task_answers_in_its_own_shape(
    stack: Stack, platform_env: dict[str, Any]
) -> None:
    rt = platform_env["__app"].state.rt
    original = rt.llm
    llm = ScriptedLlm(
        [
            answer(
                "The pipeline is at risk.",
                label="at_risk",
                confidence=1.7,
                rationale="6 of 37 candidates are stalled.",
            ),
            answer("It is something else.", label="on_fire", confidence=0.8, rationale="x"),
            answer(
                "Clear the stalled candidates first.",
                points=[{"text": "6 candidates are stalled.", "tone": "warn"}],
                actions=[
                    {"label": "Review stalled", "prompt": "List the 6 stalled candidates in Kadr"}
                ],
            ),
            answer("این صفحه وضعیت جذب را نشان می‌دهد.", points=[{"text": "۳۷ نامزد", "tone": "x"}]),
            answer(
                "A note to the team",
                draft="Hi team,\n\nWe have 4 open roles and 6 stalled candidates.\n\nThanks",
            ),
        ]
    )
    rt.llm = llm
    try:
        core = await _core(stack, "leila")
        verdict = (await core.post(ASSIST, json=ask("classify", labels=LABELS))).json()
        assert verdict["label"] == {
            "value": "at_risk",
            "confidence": 1.0,
            "rationale": "6 of 37 candidates are stalled.",
        }
        assert "- at_risk: candidates are waiting too long" in llm.requests[0].user
        unknown = await core.post(ASSIST, json=ask("classify", labels=LABELS, refresh=True))
        assert unknown.json()["label"] is None
        assert unknown.json()["source"] == "model"
        suggested = (await core.post(ASSIST, json=ask("suggest"))).json()
        assert suggested["points"] == [{"text": "6 candidates are stalled.", "tone": "warn"}]
        assert suggested["actions"][0]["label"] == "Review stalled"
        explained = (await core.post(ASSIST, json=ask("explain", locale="fa"))).json()
        assert explained["points"] == [{"text": "۳۷ نامزد", "tone": "neutral"}]
        assert "Write in Persian" in llm.requests[3].system
        drafted = (await core.post(ASSIST, json=ask("draft", instruction="A note"))).json()
        assert drafted["draft"].startswith("Hi team,\n\nWe have 4 open roles")
        assert drafted["label"] is None
        assert len(llm.requests) == 5
    finally:
        rt.llm = original


async def test_a_request_is_checked_before_any_model_is_asked(
    stack: Stack, platform_env: dict[str, Any]
) -> None:
    rt = platform_env["__app"].state.rt
    original = rt.llm
    llm = ScriptedLlm([])
    rt.llm = llm
    try:
        core = await _core(stack, "leila")
        big = await core.post(ASSIST, json=ask(context={"page_text": "x" * 16_001}))
        assert big.status_code == 413
        assert big.headers["content-type"].startswith("application/problem+json")
        assert big.json()["code"] == "CORE_PAYLOAD_TOO_LARGE"
        unlabeled = await core.post(ASSIST, json=ask("classify"))
        assert unlabeled.status_code == 422
        assert unlabeled.json()["field"] == "labels"
        twice = [LABELS[0], LABELS[0]]
        assert (await core.post(ASSIST, json=ask("classify", labels=twice))).status_code == 422
        for wrong in (
            ask(surface="Pipeline Page"),
            ask(product="payroll"),
            ask("translate"),
            ask("classify", labels=LABELS[:1]),
            ask(title="t" * 201),
        ):
            assert (await core.post(ASSIST, json=wrong)).status_code == 422, wrong
        same_ids = {
            "product": "kadr",
            "surface": "inbox",
            "labels": LABELS,
            "items": [{"id": "a", "text": "one"}, {"id": "a", "text": "two"}],
        }
        assert (await core.post(CLASSIFY, json=same_ids)).status_code == 422
        too_many = {**same_ids, "items": [{"id": str(n), "text": "t"} for n in range(26)]}
        assert (await core.post(CLASSIFY, json=too_many)).status_code == 422
        async with httpx.AsyncClient(base_url=stack.platform_url) as http:
            service = (
                await http.post(
                    "/oauth/token",
                    data={"grant_type": "client_credentials", "scope": "platform"},
                    auth=("fori", "fori-dev-secret"),
                )
            ).json()["access_token"]
            machine = await http.post(
                ASSIST,
                json=ask(),
                headers={"Authorization": f"Bearer {service}", "X-Resana-Org": stack.org},
            )
            assert machine.status_code in (401, 403)
            assert (await http.post(ASSIST, json=ask())).status_code == 401
        outsider = await _other(stack)
        foreign = await outsider.post(ASSIST, json=ask(), headers={"X-Resana-Org": stack.org})
        assert foreign.status_code == 404
        assert llm.requests == []
    finally:
        rt.llm = original


async def test_the_page_still_gets_an_answer_when_the_model_does_not(
    stack: Stack, platform_env: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    from kadr_platform.models import AiCall, AuditEvent

    rt = platform_env["__app"].state.rt
    original = rt.llm
    core = await _core(stack, "ali")
    rules = {
        "task": "summarize",
        "headline": "Hiring pipeline",
        "points": [
            {"text": "Open roles: 4", "tone": "neutral"},
            {"text": "Candidates: 37", "tone": "neutral"},
            {"text": "Stalled: 6", "tone": "neutral"},
            {"text": "Hiring paused: no", "tone": "neutral"},
            {"text": "Owner: sara.rezaei@diginow.example", "tone": "neutral"},
        ],
        "label": None,
        "actions": [],
        "draft": None,
        "source": "rules",
        "model": None,
        "cached": False,
    }
    try:
        rt.llm = Broken()
        down = await core.post(ASSIST, json=ask())
        assert down.status_code == 200, down.text
        assert {k: v for k, v in down.json().items() if k != "generated_at"} == rules
        retried = await core.post(ASSIST, json=ask())
        assert retried.json()["cached"] is False
        assert len(rt.llm.requests) == 2
        untitled = await core.post(ASSIST, json=ask(title=None, surface="new_hire", locale="fa"))
        assert untitled.json()["headline"] == "New hire"
        assert untitled.json()["points"][3] == {"text": "Hiring paused: خیر", "tone": "neutral"}

        rt.llm = ScriptedLlm(
            [
                answer(""),
                answer("We lost 41 candidates this week."),
                answer("", points=[{"text": "37 candidates", "tone": "good"}]),
                answer("37 candidates are in the pipeline."),
            ]
        )
        invalid = await core.post(ASSIST, json=ask(instruction="first"))
        assert invalid.json()["source"] == "rules"
        assert invalid.json()["headline"] == "Hiring pipeline"
        assert len(rt.llm.requests) == 2
        assert "could not be used: the headline is empty" in rt.llm.requests[1].user
        repaired = await core.post(ASSIST, json=ask(instruction="second"))
        assert repaired.json()["source"] == "model"
        assert repaired.json()["headline"] == "37 candidates are in the pipeline."
        assert len(rt.llm.requests) == 4

        monkeypatch.setattr(rt.settings, "ai_assist_budget_seconds", 0.2)
        rt.llm = Slow()
        late = await core.post(ASSIST, json=ask(instruction="third"))
        assert late.status_code == 200
        assert late.json()["source"] == "rules"
        batch = await core.post(
            CLASSIFY,
            json={
                "product": "kadr",
                "surface": "inbox",
                "labels": LABELS,
                "items": [{"id": "m1", "text": "one"}, {"id": "m2", "text": "two"}],
            },
        )
        assert batch.status_code == 200
        assert batch.json() == {
            "items": [
                {"id": "m1", "label": None, "confidence": 0.0, "rationale": ""},
                {"id": "m2", "label": None, "confidence": 0.0, "rationale": ""},
            ],
            "source": "rules",
            "model": None,
            "cached": False,
        }
        async with stack.prt.sessionmaker() as session:
            statuses = (
                await session.scalars(
                    select(AiCall.status)
                    .where(AiCall.org_id == stack.org, AiCall.prompt_id.like("resana/%"))
                    .order_by(AiCall.created_at.desc())
                    .limit(5)
                )
            ).all()
            assert statuses == ["timeout", "timeout", "ok", "number_check", "unavailable"]
            sources = (
                await session.scalars(
                    select(AuditEvent.meta["source"].astext).where(
                        AuditEvent.org_id == stack.org,
                        AuditEvent.action.in_(("ai.assist", "ai.classify")),
                        AuditEvent.actor["id"].astext == stack.uid("ali"),
                    )
                )
            ).all()
            assert sorted(sources) == ["model", *["rules"] * 6]
    finally:
        rt.llm = original


async def test_answers_are_kept_per_person_and_per_company(
    stack: Stack, platform_env: dict[str, Any]
) -> None:
    rt = platform_env["__app"].state.rt
    original = rt.llm
    llm = ScriptedLlm(
        [
            answer("For DigiNow: 4 open roles."),
            answer("For ParsianTech: 4 open roles."),
            answer("For Sara: 4 open roles."),
        ]
    )
    rt.llm = llm
    try:
        body = ask(instruction="Whose answer is this?")
        mine = await _core(stack, "maryam")
        theirs = await _other(stack)
        colleague = await _core(stack, "reza")
        assert (await mine.post(ASSIST, json=body)).json()["headline"].startswith("For DigiNow")
        other = await theirs.post(ASSIST, json=body)
        assert other.status_code == 200, other.text
        assert other.json()["headline"] == "For ParsianTech: 4 open roles."
        assert other.json()["cached"] is False
        third = (await colleague.post(ASSIST, json=body)).json()
        assert (third["headline"], third["cached"]) == ("For Sara: 4 open roles.", False)
        assert (await mine.post(ASSIST, json=body)).json()["cached"] is True
        assert (await theirs.post(ASSIST, json=body)).json()["headline"].startswith("For Parsian")
        assert len(llm.requests) == 3
        assert f"org:{stack.other_org}" in llm.requests[1].tags
    finally:
        rt.llm = original


async def test_a_person_can_only_ask_so_often(
    stack: Stack, platform_env: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    from kadr_platform.services import assist

    rt = platform_env["__app"].state.rt
    original = rt.llm
    rt.llm = ScriptedLlm([answer("One."), answer("Two."), answer("Three.")])
    monkeypatch.setattr(assist, "RATE_PER_MINUTE", 2)
    try:
        core = await _core(stack, "amir")
        codes = [
            (await core.post(ASSIST, json=ask(instruction=f"question {n}"))).status_code
            for n in range(3)
        ]
        assert codes == [200, 200, 429]
        limited = await core.post(ASSIST, json=ask(instruction="question 0"))
        assert limited.status_code == 429
        assert limited.headers["content-type"].startswith("application/problem+json")
        assert int(limited.headers["retry-after"]) >= 1
        assert limited.json()["code"] == "CORE_RATE_LIMITED"
        assert len(rt.llm.requests) == 2
    finally:
        rt.llm = original


async def test_a_batch_of_texts_is_sorted_in_one_call(
    stack: Stack, platform_env: dict[str, Any]
) -> None:
    from kadr_platform.models import AuditEvent

    rt = platform_env["__app"].state.rt
    original = rt.llm
    labels = [
        {"value": "question", "description": "asks something"},
        {"value": "complaint", "description": "is unhappy"},
        {"value": "thanks", "description": ""},
    ]
    items = [
        {"id": "msg_1", "text": "When does the interview start? Call me on 09121234567."},
        {"id": "msg_2", "text": "Nobody answered me for 3 weeks."},
        {"id": "msg_3", "text": "Thank you so much!"},
    ]
    llm = ScriptedLlm(
        [
            {
                "items": [
                    {"n": 3, "label": "thanks", "confidence": 0.99, "rationale": "Says thanks."},
                    {
                        "n": 1,
                        "label": "question",
                        "confidence": 0.8,
                        "rationale": "Asks when it starts and gives [PHONE_1].",
                    },
                    {
                        "n": 2,
                        "label": "angry",
                        "confidence": 0.9,
                        "rationale": "Waited 3 weeks and 2 days.",
                    },
                    {"n": 9, "label": "thanks", "confidence": 1, "rationale": "not asked"},
                ]
            },
            {"items": [{"n": 2, "label": "complaint", "confidence": 0.7, "rationale": ""}]},
            {"items": [{"n": 2, "label": "complaint", "confidence": 0.6, "rationale": "3 weeks"}]},
        ]
    )
    rt.llm = llm
    try:
        core = await _core(stack, "kian")
        body = {"product": "pazira", "surface": "inbox", "labels": labels, "items": items}
        first = await core.post(CLASSIFY, json=body)
        assert first.status_code == 200, first.text
        assert first.json() == {
            "items": [
                {
                    "id": "msg_1",
                    "label": "question",
                    "confidence": 0.8,
                    "rationale": "Asks when it starts and gives 09121234567.",
                },
                {"id": "msg_2", "label": None, "confidence": 0.0, "rationale": ""},
                {"id": "msg_3", "label": "thanks", "confidence": 0.99, "rationale": "Says thanks."},
            ],
            "source": "model",
            "model": "scripted",
            "cached": False,
        }
        request = llm.requests[0]
        assert len(llm.requests) == 1
        assert request.schema_name == "resana_classify"
        assert "1. When does the interview start? Call me on [PHONE_1]." in request.user
        assert "- thanks: no description" in request.user
        assert "msg_1" not in request.user
        assert "Pazira, onboarding for new hires" in request.system
        assert (await core.post(CLASSIFY, json=body)).json()["cached"] is True
        assert len(llm.requests) == 1

        partial = await core.post(CLASSIFY, json={**body, "instruction": "Sort the inbox"})
        assert [i["label"] for i in partial.json()["items"]] == [None, "complaint", None]
        assert partial.json()["items"][1]["rationale"] == "3 weeks"
        assert partial.json()["source"] == "model"
        assert len(llm.requests) == 3
        assert "2 of the 3 items are missing" in llm.requests[2].user
        async with stack.prt.sessionmaker() as session:
            events = (
                await session.scalars(
                    select(AuditEvent).where(
                        AuditEvent.org_id == stack.org,
                        AuditEvent.action == "ai.classify",
                        AuditEvent.actor["id"].astext == stack.uid("kian"),
                    )
                )
            ).all()
            assert [e.meta for e in events] == [
                {"product": "pazira", "surface": "inbox", "task": "classify", "source": "model"}
            ] * 2
            assert all(e.subject is None for e in events)
    finally:
        rt.llm = original
