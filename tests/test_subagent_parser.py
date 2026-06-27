from pathlib import Path

import pytest

from monkeycode.permissions import PermissionMode
from monkeycode.subagent.definition import Definition, Source
from monkeycode.subagent.parser import parse_definition, parse_file


def test_definition_fields() -> None:
    fields = set(Definition.__dataclass_fields__)
    assert {
        "name",
        "description",
        "tools",
        "disallowed_tools",
        "model",
        "max_turns",
        "permission_mode",
        "dont_ask",
        "background",
        "system_prompt",
        "file_path",
        "source",
    } <= fields


def test_parse_definition_full_frontmatter() -> None:
    data = b"""---\nname: Explore\ndescription: read only\ntools:\n- read_file\ndisallowedTools:\n- write_file\nmodel: haiku\nmaxTurns: 7\npermissionMode: dontAsk\nbackground: true\n---\n\nbody text\n"""

    definition = parse_definition(data, "agent.md", Source.PROJECT)

    assert definition.name == "Explore"
    assert definition.tools == ["read_file"]
    assert definition.disallowed_tools == ["write_file"]
    assert definition.model == "haiku"
    assert definition.max_turns == 7
    assert definition.dont_ask is True
    assert definition.permission_mode == PermissionMode.DEFAULT
    assert definition.background is True
    assert definition.system_prompt == "body text\n"


def test_parse_definition_invalid_model_warns(capsys) -> None:
    definition = parse_definition(
        b"---\nname: bad\ndescription: bad model\nmodel: gpt-4\n---\nbody\n",
        "bad.md",
        Source.USER,
    )

    assert definition.model == "inherit"
    assert "unknown model" in capsys.readouterr().err


@pytest.mark.parametrize(
    "body,match",
    [
        (b"---\ndescription: missing name\n---\nbody\n", "invalid agent name"),
        (b"---\nname: ok\n---\nbody\n", "description"),
        (b"---\nname: ok\ndescription: nope\nbody\n", "closed"),
    ],
)
def test_parse_definition_errors(body: bytes, match: str) -> None:
    with pytest.raises(ValueError, match=match):
        parse_definition(body, "bad.md", Source.USER)


def test_parse_file(tmp_path: Path) -> None:
    path = tmp_path / "agent.md"
    path.write_text("---\nname: tester\ndescription: demo\n---\nhello\n", encoding="utf-8")

    assert parse_file(path, Source.USER).system_prompt == "hello\n"
