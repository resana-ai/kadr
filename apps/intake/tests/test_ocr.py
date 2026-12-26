import subprocess
from unittest.mock import Mock

import pytest

from kadr_intake.ocr import read_png

CROP = b"\x89PNG\r\n\x1a\n"


@pytest.mark.parametrize(
    ("pixels", "language", "layout"),
    [(b"other", "eng", "6"), (CROP, "fra", "6"), (CROP, "eng", "7"), (CROP, "fas", "0")],
)
def test_rejects_unexpected_inputs_before_start(
    pixels: bytes, language: str, layout: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    invoke = Mock()
    monkeypatch.setattr(subprocess, "run", invoke)
    with pytest.raises(ValueError, match=r"Unsupported OCR layout|Expected a PNG crop"):
        read_png(pixels, language, layout)
    invoke.assert_not_called()


@pytest.mark.parametrize(("language", "layout"), [("eng", "6"), ("fas", "13")])
def test_ocr_process_is_bounded_and_receives_only_the_crop(
    language: str, layout: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    invoke = Mock(return_value=subprocess.CompletedProcess([], 0, stdout=b"recognized"))
    monkeypatch.setattr(subprocess, "run", invoke)
    assert read_png(CROP, language, layout) == b"recognized"
    invoke.assert_called_once_with(
        ["/usr/bin/tesseract", "stdin", "stdout", "-l", language, "--psm", layout],
        input=CROP,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        check=True,
        timeout=2,
        env={"LANG": "C.UTF-8", "OMP_THREAD_LIMIT": "1"},
    )
