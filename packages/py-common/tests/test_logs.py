from contextlib import redirect_stdout
from io import StringIO

import pytest
import structlog

from kadr_common.telemetry import setup_logging


def test_a_traceback_shows_no_local_values(capsys: pytest.CaptureFixture[str]) -> None:
    structlog.reset_defaults()
    setup_logging("kadr-test")
    held = "a-value-only-the-program-holds"
    try:
        [].pop(len(held))
    except IndexError:
        structlog.get_logger().exception("job_failed")
    out = capsys.readouterr().out
    assert "job_failed" in out
    assert "IndexError" in out
    assert held not in out


def test_bound_logger_follows_the_current_output_stream() -> None:
    previous = structlog.get_config()
    context = structlog.contextvars.get_contextvars()
    try:
        with StringIO() as first, redirect_stdout(first):
            setup_logging("kadr-test")
            log = structlog.get_logger().bind(operation="import")
            log.info("started")
            assert "started" in first.getvalue()
        with StringIO() as second, redirect_stdout(second):
            log.info("finished", email="candidate@example.test")
            assert "finished" in second.getvalue()
            assert "candidate@example.test" not in second.getvalue()
            assert "[redacted]" in second.getvalue()
    finally:
        structlog.configure(**previous)
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(**context)
