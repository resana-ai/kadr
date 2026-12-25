import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "apps" / "platform" / "src" / "kadr_platform"
STATIC_KEY = re.compile(r"""\bt\(\s*['"]([a-z_]+(?:\.[a-z_0-9]+)+)['"](?!\s*~)""")


def flatten(node: object, prefix: str = "") -> dict[str, str]:
    out: dict[str, str] = {}
    if isinstance(node, dict):
        for key, value in node.items():
            out.update(flatten(value, f"{prefix}.{key}" if prefix else key))
    else:
        out[prefix] = str(node)
    return out


def main() -> int:
    catalogs = {
        locale: flatten(
            json.loads((ROOT / "web" / "locales" / f"{locale}.json").read_text(encoding="utf-8"))
        )
        for locale in ("fa", "en")
    }
    problems = [f"missing in en: {k}" for k in sorted(set(catalogs["fa"]) - set(catalogs["en"]))]
    problems += [f"missing in fa: {k}" for k in sorted(set(catalogs["en"]) - set(catalogs["fa"]))]
    for path in [*ROOT.rglob("*.html"), *ROOT.rglob("*.py")]:
        for match in STATIC_KEY.finditer(path.read_text(encoding="utf-8")):
            key = match.group(1)
            if key not in catalogs["fa"]:
                problems.append(f"{path.relative_to(ROOT)}: unknown key {key}")
    for message in problems:
        print(message)
    print(f"{len(catalogs['fa'])} keys per locale, {len(problems)} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
