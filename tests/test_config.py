from pathlib import Path

import pytest

from monkeycode.config import load_config
from monkeycode.errors import ConfigError, UnsupportedProtocolError


def write_config(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "config.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def test_loads_valid_config_and_masks_api_key(tmp_path: Path) -> None:
    path = write_config(
        tmp_path,
        """
protocol: openai
model: gpt-test
base_url: https://example.test/v1
api_key: sk-secret-value
options:
  temperature: 0.2
  thinking:
    type: adaptive
    effort: medium
""",
    )

    config = load_config(path)

    assert config.protocol == "openai"
    assert config.model == "gpt-test"
    assert config.base_url == "https://example.test/v1"
    assert config.api_key.get_secret_value() == "sk-secret-value"
    assert config.options["temperature"] == 0.2
    assert config.options["thinking"]["type"] == "adaptive"
    assert "sk-secret-value" not in str(config)
    assert "***" in str(config)


@pytest.mark.parametrize("field", ["protocol", "model", "base_url", "api_key"])
def test_requires_core_fields(tmp_path: Path, field: str) -> None:
    values = {
        "protocol": "openai",
        "model": "gpt-test",
        "base_url": "https://example.test/v1",
        "api_key": "sk-test",
    }
    values.pop(field)
    body = "\n".join(f"{key}: {value}" for key, value in values.items())
    path = write_config(tmp_path, body)

    with pytest.raises(ConfigError, match=field):
        load_config(path)


def test_rejects_unsupported_protocol(tmp_path: Path) -> None:
    path = write_config(
        tmp_path,
        """
protocol: unknown
model: test
base_url: https://example.test
api_key: sk-test
""",
    )

    with pytest.raises(UnsupportedProtocolError, match="anthropic.*openai"):
        load_config(path)


def test_rejects_empty_api_key(tmp_path: Path) -> None:
    path = write_config(
        tmp_path,
        """
protocol: openai
model: test
base_url: https://example.test
api_key: ""
""",
    )

    with pytest.raises(ConfigError, match="api_key"):
        load_config(path)


def test_missing_config_file_is_config_error(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="not found"):
        load_config(tmp_path / "missing.yaml")
