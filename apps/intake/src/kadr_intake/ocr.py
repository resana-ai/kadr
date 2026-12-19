import subprocess

_LAYOUTS = {"eng": {"6", "11"}, "fas": {"6", "7", "8", "11", "13"}}


def read_png(pixels: bytes, language: str, mode: str) -> bytes:
    if mode not in _LAYOUTS.get(language, set()):
        raise ValueError("Unsupported OCR layout")
    if not pixels.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("Expected a PNG crop")
    return subprocess.run(
        ["/usr/bin/tesseract", "stdin", "stdout", "-l", language, "--psm", mode],
        input=pixels,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        check=True,
        timeout=2,
        env={"LANG": "C.UTF-8", "OMP_THREAD_LIMIT": "1"},
    ).stdout
