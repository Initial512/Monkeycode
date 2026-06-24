from pathlib import Path

from monkeycode.cli import resolve_config_path


def test_default_config_uses_config_yaml_when_monkeycode_yaml_missing(tmp_path: Path) -> None:
    config = tmp_path / "config.yaml"
    config.write_text("protocol: openai\n", encoding="utf-8")

    assert resolve_config_path(None, cwd=tmp_path) == config


def test_default_config_prefers_monkeycode_yaml(tmp_path: Path) -> None:
    monkeycode = tmp_path / "monkeycode.yaml"
    config = tmp_path / "config.yaml"
    monkeycode.write_text("protocol: openai\n", encoding="utf-8")
    config.write_text("protocol: anthropic\n", encoding="utf-8")

    assert resolve_config_path(None, cwd=tmp_path) == monkeycode


def test_explicit_config_path_wins(tmp_path: Path) -> None:
    explicit = tmp_path / "custom.yaml"

    assert resolve_config_path(explicit, cwd=tmp_path) == explicit
