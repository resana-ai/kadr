import base64
import hashlib
import hmac
import json
import secrets
import time
from dataclasses import dataclass

from kadr_api.settings import get_settings
from kadr_common.text import to_ascii_digits, to_fa_digits


@dataclass(frozen=True, slots=True)
class Challenge:
    token: str
    difficulty: int
    expires_at: int


def _key() -> bytes:
    return hashlib.sha256(
        b"captcha|" + get_settings().encryption_master_key.get_secret_value().encode()
    ).digest()


def issue(ttl: int = 600) -> Challenge:
    difficulty = get_settings().captcha_difficulty
    expires_at = int(time.time()) + ttl
    payload = {"n": secrets.token_hex(12), "d": difficulty, "e": expires_at}
    raw = (
        base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode())
        .decode()
        .rstrip("=")
    )
    sig = hmac.new(_key(), raw.encode(), hashlib.sha256).hexdigest()[:32]
    return Challenge(token=f"{raw}.{sig}", difficulty=difficulty, expires_at=expires_at)


@dataclass(frozen=True, slots=True)
class TextChallenge:
    token: str
    question: str
    expires_at: int


def _answer_mac(nonce: str, answer: str) -> str:
    return hmac.new(_key(), f"answer|{nonce}|{answer}".encode(), hashlib.sha256).hexdigest()[:32]


def issue_text(locale: str = "en", ttl: int = 900) -> TextChallenge:
    a, b = secrets.randbelow(8) + 2, secrets.randbelow(8) + 2
    nonce = secrets.token_hex(12)
    expires_at = int(time.time()) + ttl
    payload = {"n": nonce, "m": "text", "h": _answer_mac(nonce, str(a + b)), "e": expires_at}
    raw = (
        base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode())
        .decode()
        .rstrip("=")
    )
    sig = hmac.new(_key(), raw.encode(), hashlib.sha256).hexdigest()[:32]
    question = (
        f"حاصل {to_fa_digits(f'{a} + {b}')} چند است؟" if locale == "fa" else f"What is {a} + {b}?"
    )
    return TextChallenge(token=f"{raw}.{sig}", question=question, expires_at=expires_at)


def _leading_zero_bits(digest: bytes) -> int:
    bits = 0
    for byte in digest:
        if byte == 0:
            bits += 8
            continue
        bits += 8 - byte.bit_length()
        break
    return bits


def solve(token: str, difficulty: int) -> str:
    counter = 0
    while True:
        if _leading_zero_bits(hashlib.sha256(f"{token}:{counter}".encode()).digest()) >= difficulty:
            return str(counter)
        counter += 1


def fingerprint(solution: str) -> str:
    return "captcha:" + hashlib.sha256(solution.rpartition(":")[0].encode()).hexdigest()


def verify(solution: str | None, *, used: set[str] | None = None) -> bool:
    if not solution or ":" not in solution:
        return False
    token, _, counter = solution.rpartition(":")
    raw, _, sig = token.partition(".")
    expected = hmac.new(_key(), raw.encode(), hashlib.sha256).hexdigest()[:32]
    if not hmac.compare_digest(sig, expected):
        return False
    try:
        payload = json.loads(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)))
    except ValueError:
        return False
    if int(payload["e"]) < time.time():
        return False
    if used is not None:
        if token in used:
            return False
        used.add(token)
    if payload.get("m") == "text":
        answer = to_ascii_digits(counter).strip()
        return hmac.compare_digest(_answer_mac(str(payload["n"]), answer), str(payload["h"]))
    digest = hashlib.sha256(f"{token}:{counter}".encode()).digest()
    return _leading_zero_bits(digest) >= int(payload["d"])
