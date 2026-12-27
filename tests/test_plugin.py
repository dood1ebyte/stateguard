"""The plugin and its skills: what an agent installs with one command."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from stateguard.cli import main

ROOT = Path(__file__).resolve().parents[1]
MARKETPLACE = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text("utf-8"))
SKILLS = sorted((ROOT / "plugins").glob("*/skills/*/SKILL.md"))


def test_the_marketplace_leads_to_the_plugin() -> None:
    (entry,) = MARKETPLACE["plugins"]
    plugin = json.loads(
        (ROOT / entry["source"] / ".claude-plugin" / "plugin.json").read_text("utf-8")
    )
    assert plugin["name"] == entry["name"]
    assert plugin["description"] == entry["description"]
    assert [path.parent.name for path in SKILLS] == ["guard-mcp-servers", "tool-outcome-unknown"]


@pytest.mark.parametrize("path", SKILLS, ids=lambda path: path.parent.name)
def test_a_skill_can_be_read_by_every_installer(path: Path) -> None:
    _, front, body = path.read_text("utf-8").split("---\n", 2)
    fields = dict(line.split(": ", 1) for line in front.splitlines())
    assert fields["name"] == path.parent.name
    description = fields["description"]
    if description.startswith("'"):  # YAML: a colon and a space need the quotes
        assert description.endswith("'")
        assert "'" not in description[1:-1].replace("''", "")
    else:
        assert ": " not in description
        assert " #" not in description
    assert len(description) <= 1024  # the skill format's limit
    assert body.strip()


@pytest.mark.parametrize("path", SKILLS, ids=lambda path: path.parent.name)
def test_a_skill_names_only_commands_that_exist(
    path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    commands = set(re.findall(r"uvx --from sguard stateguard (\w+)", path.read_text("utf-8")))
    for command in commands:
        with pytest.raises(SystemExit) as stopped:
            main([command, "--help"])
        assert stopped.value.code == 0, command
    options = set(re.findall(r"(--[a-z-]+)`", path.read_text("utf-8")))
    if options:
        with pytest.raises(SystemExit):
            main(["install", "--help"])
        assert options <= set(re.findall(r"--[a-z-]+", capsys.readouterr().out))
