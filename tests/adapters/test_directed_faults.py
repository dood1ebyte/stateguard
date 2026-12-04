"""
TEST-ONLY directed crash points (Phase 2 S6): ``STATEGUARD_FAULT=directed`` fires a point for one
key's attempt, named by a directive file, as often as a fault injector writes one.
"""

from __future__ import annotations

from pathlib import Path

import anyio
import pytest

from stateguard.adapters.mcp.idempotency_async import at_point, point_key, with_point_key
from stateguard.adapters.mcp.inject import DIRECTED, Faults, fault_directive_name


def _faults(tmp_path: Path) -> Faults:
    env = {"STATEGUARD_FAULT": DIRECTED, "STATEGUARD_FAULT_DIR": str(tmp_path)}
    return Faults(env, ["write"])


def _direct(tmp_path: Path, key: str, point: str) -> Path:
    path = tmp_path / fault_directive_name(key)
    path.write_text(point + "\n")
    return path


def test_a_directive_fires_once_at_its_point_for_its_key_only(tmp_path: Path) -> None:
    faults = _faults(tmp_path)
    path = _direct(tmp_path, "k1", "after_effect")
    assert not faults.fires("after_effect", "write")  # no keyed call: no point key
    assert with_point_key("k2", lambda: faults.fires("after_effect", "write")) is False
    assert with_point_key("k1", lambda: faults.fires("after_begin", "write")) is False
    assert with_point_key("k1", lambda: faults.fires("after_effect", "read")) is False
    assert path.exists()
    assert with_point_key("k1", lambda: faults.fires("after_effect", "write")) is True
    assert not path.exists()  # consumed: the same attempt never fires twice
    assert with_point_key("k1", lambda: faults.fires("after_effect", "write")) is False
    _direct(tmp_path, "k1", "after_effect")  # a later attempt of the same key, directed again
    assert with_point_key("k1", lambda: faults.fires("after_effect", "write")) is True


def test_the_point_key_is_set_only_around_the_hook() -> None:
    seen: list[tuple[str, str, str | None]] = []

    async def hook(where: str, tool: str) -> None:
        seen.append((where, tool, point_key()))

    async def main() -> None:
        await at_point(hook, "after_begin", "write", "k9")  # type: ignore[arg-type]
        await at_point(None, "after_effect", "write", "k9")

    anyio.run(main)
    assert seen == [("after_begin", "write", "k9")]
    assert point_key() is None


def test_directed_needs_a_directory_and_other_faults_are_unchanged(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="needs a FAULT_DIR"):
        Faults({"STATEGUARD_FAULT": DIRECTED}, ["write"])
    once = Faults(
        {"STATEGUARD_FAULT": "after_record", "STATEGUARD_FAULT_FILE": str(tmp_path / "f")},
        ["write"],
    )
    assert once.fires("after_record", "write") and not once.fires("after_record", "write")
