import re
from pathlib import Path

from kadr_api.mcp import TOOL_CLASSES
from kadr_api.mcp.coverage import document
from kadr_api.registration import MANIFEST

ROOT = Path(__file__).parents[1]


def replaced(path: Path, key: str) -> None:
    text = path.read_text(encoding="utf-8")
    rows = "".join(f"  {name}: {kind}\n" for name, kind in TOOL_CLASSES.items())
    path.write_text(re.sub(rf"(?m)^{key}:\n(?:  .*\n)+", f"{key}:\n{rows}", text), encoding="utf-8")


def main() -> None:
    (ROOT / "docs" / "agent-actions.md").write_text(document(), encoding="utf-8")
    replaced(MANIFEST, "actions")
    replaced(ROOT / "deploy" / "resana" / "product.yaml", "tools")


if __name__ == "__main__":
    main()
