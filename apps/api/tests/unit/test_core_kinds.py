import re
from pathlib import Path

from kadr_api.domain.notifications import TOPICS, topic_of

SRC = Path(__file__).parents[2] / "src" / "kadr_api"
CORE = {
    "approval_requested",
    "mention",
    "offer_decision",
    "interview_assigned",
    "candidate_step",
    "application_received",
    "automation",
    "agent_run",
    "message",
    "job_match",
    "deadline",
    "learning",
}
OWN = {"large_export"}


def test_every_notice_belongs_to_a_topic_a_person_can_choose_in_core() -> None:
    found = set()
    for path in SRC.rglob("*.py"):
        found |= set(
            re.findall(
                r"(?:ctx|c)\.notify\(\s*(?:\[[^\]]*\]|[\w.]+(?:\[[^\]]*\])?),\s*\"(\w+)\"",
                path.read_text(encoding="utf-8"),
            )
        )
    assert {"new_application", "offer_result", "candidate_silent"} <= found
    assert {k for k in found - OWN if topic_of(k) not in CORE} == set()
    assert set(TOPICS.values()) <= CORE
    assert topic_of("large_export") is None
