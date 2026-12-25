import ast
import io
import re
import sys
import tokenize
from pathlib import Path

ROOTS = (
    "apps",
    "packages",
    "scripts",
    "prompts",
    "docs",
    "load",
    "e2e",
    "deploy",
    "contracts",
    ".github",
)
ROOT_FILES = ("pyproject.toml", "compose.yaml", "Makefile", ".env.example", "docker-bake.hcl")
SKIP = {
    "node_modules",
    ".next",
    ".venv",
    "__pycache__",
    "dist",
    "build",
    "playwright-report",
    "test-results",
    "coverage",
    "charts",
    ".import_linter_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".pytest_cache",
}
SCRIPT_COMMENT = re.compile(r"^\s*(//|/\*|\*/|\{/\*)|^\s*\*\s.*\*/\s*$|\s//\s")
CSS_COMMENT = re.compile(r"/\*")
MARKUP_COMMENT = re.compile(r"<!--|\{#")
HASH_COMMENT = re.compile(r"^\s*#(?!!)")
HASH_SUFFIXES = (".yaml", ".yml", ".toml", ".sh", ".hcl", ".ini", ".cfg", ".conf", ".tpl")
HASH_NAMES = ("Dockerfile", "Makefile", ".env.example", ".gitignore", ".dockerignore")


def python_issues(path: Path) -> list[str]:
    source = path.read_text(encoding="utf-8")
    issues = [
        f"{path}:{tok.start[0]}: comment"
        for tok in tokenize.generate_tokens(io.StringIO(source).readline)
        if tok.type == tokenize.COMMENT and not (tok.start[0] == 1 and tok.string.startswith("#!"))
    ]
    tree = ast.parse(source)
    for node in [tree, *ast.walk(tree)]:
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            body = node.body
            if (
                body
                and isinstance(body[0], ast.Expr)
                and isinstance(body[0].value, ast.Constant)
                and isinstance(body[0].value.value, str)
            ):
                issues.append(f"{path}:{body[0].lineno}: docstring")
    return issues


def line_issues(path: Path, pattern: re.Pattern[str]) -> list[str]:
    out = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        scrubbed = re.sub(r"https?://\S+|\"[^\"]*\"|'[^']*'|`[^`]*`", "", line)
        if pattern.search(scrubbed):
            out.append(f"{path}:{number}: comment")
    return out


def issues_for(path: Path) -> list[str]:
    name = path.name
    suffix = path.suffix
    if suffix == ".py":
        return python_issues(path)
    if suffix in (".ts", ".tsx", ".js", ".mjs", ".cjs"):
        return line_issues(path, SCRIPT_COMMENT)
    if suffix == ".css":
        return line_issues(path, CSS_COMMENT)
    if suffix in (".html", ".svg", ".xml", ".jinja", ".j2"):
        return line_issues(path, MARKUP_COMMENT)
    if suffix in HASH_SUFFIXES or name in HASH_NAMES or name.endswith(".Dockerfile"):
        return line_issues(path, HASH_COMMENT)
    return []


def candidates(base: Path) -> list[Path]:
    files = [base / name for name in ROOT_FILES if (base / name).is_file()]
    for root in ROOTS:
        folder = base / root
        if folder.exists():
            files.extend(
                p
                for p in folder.rglob("*")
                if p.is_file() and not SKIP & set(p.parts) and p.name != "next-env.d.ts"
            )
    return files


def main(base: Path) -> int:
    issues = [issue for path in candidates(base) for issue in issues_for(path)]
    for issue in issues:
        print(issue)
    return 1 if issues else 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path.cwd()))
