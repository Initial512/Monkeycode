from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import yaml

from monkeycode.errors import ConfigError, UnsupportedProtocolError


class SecretValue:
    def __init__(self, value: str) -> None:
        self._value = value

    def get_secret_value(self) -> str:
        return self._value

    def __repr__(self) -> str:
        return "SecretValue(***)"

    def __str__(self) -> str:
        return "***"


@dataclass(frozen=True)
class AppConfig:
    protocol: Literal["anthropic", "openai"] | str
    model: str
    base_url: str
    api_key: SecretValue
    options: dict[str, Any] = field(default_factory=dict)

    def __repr__(self) -> str:
        return (
            "AppConfig("
            f"protocol={self.protocol!r}, "
            f"model={self.model!r}, "
            f"base_url={self.base_url!r}, "
            "api_key=***, "
            f"options={self.options!r})"
        )

    __str__ = __repr__


def load_config(path: str | Path) -> AppConfig:
    config_path = Path(path)
    if not config_path.exists():
        raise ConfigError(f"config file not found: {config_path}")

    try:
        raw = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ConfigError(f"invalid YAML config: {exc}") from exc

    if not isinstance(raw, dict):
        raise ConfigError("config must be a YAML mapping")

    required = ["protocol", "model", "base_url", "api_key"]
    for field_name in required:
        value = raw.get(field_name)
        if value is None or (isinstance(value, str) and not value.strip()):
            raise ConfigError(f"missing required config field: {field_name}")

    protocol = str(raw["protocol"]).strip()
    if protocol not in {"anthropic", "openai"}:
        raise UnsupportedProtocolError(
            f"unsupported protocol {protocol!r}; supported values: anthropic, openai"
        )

    options = raw.get("options", {})
    if options is None:
        options = {}
    if not isinstance(options, dict):
        raise ConfigError("options must be a YAML mapping when provided")

    return AppConfig(
        protocol=protocol,
        model=str(raw["model"]).strip(),
        base_url=str(raw["base_url"]).strip().rstrip("/"),
        api_key=SecretValue(str(raw["api_key"]).strip()),
        options=dict(options),
    )
