"""Tests for benchmarks/reproduce.py, the script that lets others compare their counts with ours."""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("mcp")

_PATH = Path(__file__).resolve().parent.parent / "benchmarks" / "reproduce.py"
_spec = importlib.util.spec_from_file_location("reproduce", _PATH)
assert _spec is not None and _spec.loader is not None
reproduce = importlib.util.module_from_spec(_spec)
sys.modules["reproduce"] = reproduce
_spec.loader.exec_module(reproduce)


def _run(monkeypatch: pytest.MonkeyPatch, *names: str) -> int:
    monkeypatch.setattr(sys, "argv", ["reproduce.py", "--only", *names])
    for name in ("STATEGUARD_TELEMETRY", "STATEGUARD_ACTIVITY"):
        monkeypatch.setenv(name, os.environ.get(name, "off"))
    code = reproduce.main()
    assert isinstance(code, int)
    return code


def test_the_smallest_test_gives_the_published_numbers(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _run(monkeypatch, "refund-twice") == 0
    out = capsys.readouterr().out
    assert "| 9998 | 9998 | same |" in out
    assert "| 4999 | 4999 | same |" in out
    assert "template=reproduction.yml" in out


def test_a_different_count_is_shown_and_fails(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def other(work: Path) -> list[reproduce.Row]:
        return [reproduce.Row("refund-twice", "refunds", "0 of 5", "2 of 5")]

    monkeypatch.setitem(reproduce.TESTS, "refund-twice", other)
    assert _run(monkeypatch, "refund-twice") == 1
    out = capsys.readouterr().out
    assert "| 0 of 5 | 2 of 5 | **different** |" in out
    assert "Something is different on your machine" in out


def test_a_test_that_cannot_run_says_why(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def broken(work: Path) -> list[reproduce.Row]:
        reproduce.run(sys.executable, "-c", "raise SystemExit('no such thing')")
        return []

    monkeypatch.setitem(reproduce.TESTS, "refund-twice", broken)
    assert _run(monkeypatch, "refund-twice") == 2
    assert "not run:" in (out := capsys.readouterr().out)
    assert "no such thing" in out


def test_it_also_runs_without_the_rest_of_the_repository(tmp_path: Path) -> None:
    """As with `uv run https://.../reproduce.py`: it fetches the rest, here from this checkout."""
    alone = tmp_path / "reproduce.py"
    text = _PATH.read_text(encoding="utf-8")
    assert reproduce.HOME in text
    checkout = _PATH.parent.parent.as_uri()
    alone.write_text(text.replace(reproduce.HOME, checkout, 1), encoding="utf-8")
    command = [sys.executable, str(alone), "--only", "refund-twice"]
    done = subprocess.run(command, capture_output=True, text=True, cwd=tmp_path)
    assert done.returncode == 0, done.stderr
    assert "| 9998 | 9998 | same |" in done.stdout
    assert list(tmp_path.iterdir()) == [alone]


def test_the_link_opens_a_form_that_exists() -> None:
    form = reproduce.REPORT.partition("template=")[2]
    assert (_PATH.parent.parent / ".github" / "ISSUE_TEMPLATE" / form).is_file()
