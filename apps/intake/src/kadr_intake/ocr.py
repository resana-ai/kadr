import io
import subprocess

from PIL import Image

_LAYOUTS = {"eng": {"6", "11"}, "fas": {"6", "7", "8", "11", "13"}}


def read_png(pixels: bytes, language: str, mode: str) -> bytes:
    if mode not in _LAYOUTS.get(language, set()):
        raise ValueError("Unsupported OCR layout")
    if not pixels.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("Expected a PNG crop")
    return _run(pixels, language, mode)


def _run(pixels: bytes, language: str, mode: str) -> bytes:
    return subprocess.run(
        ["/usr/bin/tesseract", "stdin", "stdout", "-l", language, "--psm", mode],
        input=pixels,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        check=True,
        timeout=2,
        env={"LANG": "C.UTF-8", "OMP_THREAD_LIMIT": "1"},
    ).stdout


def read_cells(tiles: list[Image.Image]) -> list[str]:
    if not 1 <= len(tiles) <= 36:
        return []
    total = 0
    for tile in tiles:
        count = tile.width * tile.height
        total += count
        if (
            tile.mode != "L"
            or not 0 < count <= 1_600_000
            or max(tile.size) > 4096
            or total > 7_000_000
        ):
            return []
    pages = [Image.frombytes("L", tile.size, tile.tobytes()) for tile in tiles]
    stream = io.BytesIO()
    pages[0].save(stream, format="TIFF", save_all=True, append_images=pages[1:])
    try:
        output = _run(stream.getvalue(), "fas", "7")
        if len(output) > 40_000:
            return []
        cells = output.decode().split("\f")
    except UnicodeDecodeError, OSError, subprocess.SubprocessError:
        return []
    if len(cells) == len(pages) + 1 and not cells[-1].strip():
        cells.pop()
    if len(cells) != len(pages):
        return []
    return [cell.strip() for cell in cells]
