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
class ContextConfig:
    enabled: bool = True
    context_window_tokens: int = 32000
    auto_safety_margin_tokens: int = 13000
    manual_safety_margin_tokens: int = 3000
    recent_tail_tokens: int = 10000
    recent_tail_min_messages: int = 5
    single_tool_result_tokens: int = 6000
    turn_tool_results_tokens: int = 12000
    archive_dir: str = ".monkeycode/context"


@dataclass(frozen=True)
class AppConfig:
    protocol: Literal["anthropic", "openai"] | str
    model: str
    base_url: str
    api_key: SecretValue
    options: dict[str, Any] = field(default_factory=dict)
    context: ContextConfig = field(default_factory=ContextConfig)
    enable_subagent_background: bool | None = None

    def __repr__(self) -> str:
        return (
            "AppConfig("
            f"protocol={self.protocol!r}, "
            f"model={self.model!r}, "
            f"base_url={self.base_url!r}, "
            "api_key=***, "
            f"options={self.options!r}, "
            f"context={self.context!r}, "
            f"enable_subagent_background={self.enable_subagent_background!r})"
        )

    __str__ = __repr__

    def effective_enable_subagent_background(self) -> bool:
        if self.enable_subagent_background is None:
            return True
        return self.enable_subagent_background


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
    context = _parse_context_config(raw.get("context", {}))
    enable_subagent_background = raw.get("enableSubAgentBackground")
    if enable_subagent_background is not None and not isinstance(enable_subagent_background, bool):
        raise ConfigError("enableSubAgentBackground must be a boolean")

    return AppConfig(
        protocol=protocol,
        model=str(raw["model"]).strip(),
        base_url=str(raw["base_url"]).strip().rstrip("/"),
        api_key=SecretValue(str(raw["api_key"]).strip()),
        options=dict(options),
        context=context,
        enable_subagent_background=enable_subagent_background,
    )


def _parse_context_config(raw: Any) -> ContextConfig:
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise ConfigError("context must be a YAML mapping when provided")

    defaults = ContextConfig()
    values: dict[str, Any] = {
        field_name: getattr(defaults, field_name)
        for field_name in ContextConfig.__dataclass_fields__
    }

    if "enabled" in raw:
        if not isinstance(raw["enabled"], bool):
            raise ConfigError("context.enabled must be a boolean")
        values["enabled"] = raw["enabled"]

    integer_fields = [
        "context_window_tokens",
        "auto_safety_margin_tokens",
        "manual_safety_margin_tokens",
        "recent_tail_tokens",
        "recent_tail_min_messages",
        "single_tool_result_tokens",
        "turn_tool_results_tokens",
    ]
    for field_name in integer_fields:
        if field_name not in raw:
            continue
        value = raw[field_name]
        if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
            raise ConfigError(f"context.{field_name} must be a positive integer")
        values[field_name] = value

    if "archive_dir" in raw:
        archive_dir = raw["archive_dir"]
        if not isinstance(archive_dir, str) or not archive_dir.strip():
            raise ConfigError("context.archive_dir must be a non-empty string")
        values["archive_dir"] = archive_dir.strip()

    if values["context_window_tokens"] <= values["auto_safety_margin_tokens"]:
        raise ConfigError(
            "context.context_window_tokens must be greater than context.auto_safety_margin_tokens"
        )
    if values["context_window_tokens"] <= values["manual_safety_margin_tokens"]:
        raise ConfigError(
            "context.context_window_tokens must be greater than context.manual_safety_margin_tokens"
        )
    if values["turn_tool_results_tokens"] < values["single_tool_result_tokens"]:
        raise ConfigError(
            "context.turn_tool_results_tokens must be greater than or equal to context.single_tool_result_tokens"
        )

    return ContextConfig(**values)
