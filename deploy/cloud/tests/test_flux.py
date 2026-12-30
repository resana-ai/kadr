from __future__ import annotations

import json
import os
import runpy
import stat
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

CLOUD = Path(__file__).resolve().parents[1]
CHART = json.loads((CLOUD / "product.json").read_text(encoding="utf-8"))["chart"]
ARGS = [
    "--namespace",
    "review",
    "--source",
    "example-source",
    "--service-account",
    "reviewer",
    "--values-secret",
    "review-values",
]


main = runpy.run_path(str(CLOUD / "run.py"))["main"]


@pytest.fixture(autouse=True)
def isolated_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PATH", "")
    monkeypatch.setenv("KUBECONFIG", str(tmp_path / "absent"))


def test_pipe_and_private_file_match(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    main(["flux", *ARGS])
    stream = capsys.readouterr()
    assert not stream.err
    assert not list(tmp_path.iterdir())
    main(["flux", *ARGS[:-2], "--values-ref", ARGS[-1]])
    assert capsys.readouterr().out == stream.out
    resource = json.loads(stream.out)
    assert resource["kind"] == "HelmRelease"
    assert resource["metadata"] == {"name": CHART, "namespace": "review"}
    spec = resource["spec"]
    assert spec["suspend"] is True
    assert spec["serviceAccountName"] == "reviewer"
    chart = spec["chart"]["spec"]
    assert chart["sourceRef"] == {"kind": "GitRepository", "name": "example-source"}
    assert chart["chart"] == "./deploy/helm/" + CHART
    reference = {"kind": "Secret", "name": "review-values", "valuesKey": "values.yaml"}
    assert spec["valuesFrom"] == [reference]
    assert "values" not in spec

    target = tmp_path / "release review.json"
    main(["flux", *ARGS, "--output", target.name])
    assert capsys.readouterr() == ("", "")
    assert target.read_bytes() == stream.out.encode()
    if os.name == "posix":
        assert stat.S_IMODE(target.stat().st_mode) == 0o600
    assert list(tmp_path.iterdir()) == [target]


def test_existing_paths_are_preserved(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    current = tmp_path / "release.json"
    current.write_bytes(b"previous version")
    for path in (current, tmp_path, tmp_path / "missing" / "new.json"):
        with pytest.raises(SystemExit, match=r"already exists|writable directory"):
            main(["flux", *ARGS, "--output", str(path)])
        assert capsys.readouterr() == ("", "")
        assert current.read_bytes() == b"previous version"
        assert list(tmp_path.iterdir()) == [current]


@pytest.mark.skipif(os.name != "posix", reason="symlink creation may require privileges")
def test_refuses_both_link_types(tmp_path: Path) -> None:
    actual = tmp_path / "actual.json"
    pointer = tmp_path / "release.json"
    pointer.symlink_to(actual)
    with pytest.raises(SystemExit, match="already exists"):
        main(["flux", *ARGS, "--output", pointer.name])
    assert pointer.is_symlink()
    assert not actual.exists()
    actual.write_bytes(b"existing")
    with pytest.raises(SystemExit, match="already exists"):
        main(["flux", *ARGS, "--output", pointer.name])
    assert pointer.is_symlink()
    assert actual.read_bytes() == b"existing"


def test_only_one_creator_wins(tmp_path: Path) -> None:
    target = tmp_path / "release.json"

    def create(reference: str) -> str | None:
        try:
            main(["flux", *ARGS[:-1], reference, "--output", target.name])
        except SystemExit as exc:
            if "already exists" not in str(exc):
                raise
            return None
        return reference

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(create, ("first", "second")))
    assert results.count(None) == 1
    winner = next(v for v in results if v is not None)
    assert json.loads(target.read_bytes())["spec"]["valuesFrom"][0]["name"] == winner
    assert list(tmp_path.iterdir()) == [target]


def test_invalid_reference_never_emitted(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    invalid = "ignored/invalid"
    with pytest.raises(SystemExit) as rejected:
        main(["flux", *ARGS[:-1], invalid, "--output", "new.json"])
    assert rejected.value.code == 2
    output = capsys.readouterr()
    assert not output.out
    assert invalid not in output.err
    assert not list(tmp_path.iterdir())
    with pytest.raises(SystemExit) as help_text:
        main(["flux", "--help"])
    assert help_text.value.code == 0
    text = capsys.readouterr().out
    assert "--values-secret SECRET_NAME" in text
    assert "--output FILE" in text
