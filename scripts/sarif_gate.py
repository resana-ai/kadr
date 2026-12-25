import json
import sys
from pathlib import Path


def findings(path: Path) -> list[str]:
    out = []
    for run in json.loads(path.read_text(encoding="utf-8")).get("runs", []):
        for result in run.get("results", []):
            if result.get("level", "warning") != "error":
                continue
            where = result.get("locations", [{}])[0].get("physicalLocation", {})
            file = where.get("artifactLocation", {}).get("uri", "?")
            line = where.get("region", {}).get("startLine", "?")
            text = result.get("message", {}).get("text", "")
            out.append(f"{file}:{line} {result.get('ruleId')}: {text}")
    return out


def main(folder: str) -> int:
    reports = sorted(Path(folder).glob("*.sarif"))
    if not reports:
        print(f"no SARIF reports in {folder}")
        return 1
    problems = [item for report in reports for item in findings(report)]
    for item in problems:
        print(item)
    print(f"{len(problems)} error-level findings in {len(reports)} report(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "codeql-results"))
