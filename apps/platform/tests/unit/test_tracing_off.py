import json
import os
import subprocess
import sys

import langsmith
import pytest
from langsmith.utils import tracing_is_enabled

from kadr_platform.agentic import tracing

PROGRAM = """
import json, threading
import kadr_platform.main
from langsmith.utils import tracing_is_enabled
from langchain_core.tracers.langchain import LangChainTracer
from langchain_core.callbacks.manager import CallbackManager

seen = []

def look():
    handlers = CallbackManager.configure().handlers
    seen.append(tracing_is_enabled() or any(isinstance(h, LangChainTracer) for h in handlers))

look()
other = threading.Thread(target=look)
other.start()
other.join()
print("RESULT " + json.dumps(seen))
"""


@pytest.mark.parametrize("name", tracing.SWITCHES)
def test_no_switch_can_turn_tracing_on(name: str) -> None:
    done = subprocess.run(
        [sys.executable, "-c", PROGRAM],
        env={**os.environ, name: "true"},
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert done.returncode == 0, done.stderr[-2000:]
    [result] = [line for line in done.stdout.splitlines() if line.startswith("RESULT ")]
    assert json.loads(result.removeprefix("RESULT ")) == [False, False]
    assert (done.stdout + done.stderr).count("tracing.refused") == 1


def test_a_switch_that_is_off_gives_no_warning(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LANGSMITH_TRACING", "false")
    assert tracing.turn_off() == []
    assert "LANGSMITH_TRACING" not in os.environ


def test_the_order_is_repeated_when_somebody_turned_it_on(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LANGCHAIN_TRACING_V2", "true")
    langsmith.configure(enabled=True)
    try:
        assert tracing.turn_off() == ["LANGCHAIN_TRACING_V2"]
        assert not tracing_is_enabled()
    finally:
        langsmith.configure(enabled=False)
