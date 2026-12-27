import json
import os
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx
import pytest
import yaml
from dotenv import dotenv_values
from pydantic import TypeAdapter

from kadr_common.model_catalog import ModelCatalogSettings, resolve
from kadr_platform.providers.llm import LlmRequest, LlmRouter, LlmUnavailableError
from kadr_platform.services.ai import Masker, render_prompt
from kadr_platform.settings import LlmProvider

ROOT = Path(__file__).parent
REPORT = Path(os.environ.get("EVAL_REPORT", ROOT.parent / "var" / "evals" / "report.json"))


def _providers() -> list[LlmProvider]:
    configured = os.environ.get("EVAL_LLM_PROVIDERS") or os.environ.get("PLATFORM_LLM_PROVIDERS")
    if not configured:
        dev = dotenv_values(ROOT.parent / ".env.dev")
        providers = json.loads(str(dev["PLATFORM_LLM_PROVIDERS"]))
        for provider in providers:
            provider.update(max_concurrency=2, headers={"X-Title": "Kadr evals"})
        configured = json.dumps(providers)
    with httpx.Client(timeout=30) as client:
        resolved = resolve(
            {"PLATFORM_LLM_PROVIDERS": configured}, client, ModelCatalogSettings(required=True)
        )
    return TypeAdapter(list[LlmProvider]).validate_json(resolved["PLATFORM_LLM_PROVIDERS"])


def load_golden(eval_file: str) -> list[dict[str, Any]]:
    lines = (Path(eval_file).parent / "golden.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


@dataclass(slots=True)
class Answer:
    output: dict[str, Any]
    model: str


@dataclass(slots=True)
class PromptRunner:
    router: LlmRouter
    calls: int = 0

    def spec(self, prompt_id: str) -> dict[str, Any]:
        path = ROOT / prompt_id.removeprefix("prompts/") / "prompt.yaml"
        return dict(yaml.safe_load(path.read_text(encoding="utf-8")))

    async def run(self, prompt_id: str, payload: dict[str, Any], locale: str = "en") -> Answer:
        spec = self.spec(prompt_id)
        params = spec.get("params") or {}
        system, user = render_prompt(spec["system"], spec["user"], payload, locale)
        masker = Masker.new()
        if self.router.any_external() and params.get("mask_pii", True):
            user = masker.mask(user)
        request = LlmRequest(
            system=system,
            user=user,
            schema=spec["output_schema"],
            schema_name=prompt_id.rsplit("/", 1)[-1][:60],
            temperature=float(params.get("temperature", 0.0)),
            max_tokens=int(params.get("max_tokens", 2048)),
        )
        try:
            result = await self.router.complete(request)
        except LlmUnavailableError as exc:
            pytest.fail(f"no free model answered {prompt_id}: {exc}")
        self.calls += 1
        return Answer(masker.unmask(result.output), f"{result.provider}/{result.model}")


@dataclass(slots=True)
class Scoreboard:
    rows: list[dict[str, Any]] = field(default_factory=list)

    def record(
        self, prompt: str, metric: str, value: float, threshold: float, *, higher: bool = True
    ) -> bool:
        passed = value >= threshold if higher else value <= threshold
        self.rows.append(
            {
                "prompt": prompt,
                "metric": metric,
                "value": round(value, 4),
                "threshold": threshold,
                "direction": ">=" if higher else "<=",
                "passed": passed,
            }
        )
        return passed


_BOARD = Scoreboard()


@pytest.fixture(scope="session")
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(scope="session")
def scoreboard() -> Scoreboard:
    return _BOARD


@pytest.fixture(scope="session")
async def runner() -> AsyncIterator[PromptRunner]:
    providers = _providers()
    if not any(p.key() for p in providers):
        pytest.skip("evals need a model key such as OPENROUTER_API_KEY")
    patience = float(os.environ.get("EVAL_PATIENCE_SECONDS", "240"))
    async with httpx.AsyncClient() as http:
        router = LlmRouter(http, providers, repair_attempts=1, patience_seconds=patience)
        yield PromptRunner(router)


@pytest.fixture(scope="session")
def golden() -> Any:
    return load_golden


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    if not _BOARD.rows:
        return
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(_BOARD.rows, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = ["| Prompt | Metric | Value | Threshold | |", "|---|---|---|---|---|"]
    for row in _BOARD.rows:
        mark = "pass" if row["passed"] else "FAIL"
        lines.append(
            f"| `{row['prompt']}` | {row['metric']} | {row['value']} | "
            f"{row['direction']} {row['threshold']} | {mark} |"
        )
    REPORT.with_suffix(".md").write_text("\n".join(lines) + "\n", encoding="utf-8")
