from __future__ import annotations

import argparse
import sys
from pathlib import Path

from monkeycode.config import load_config
from monkeycode.errors import MonkeyCodeError
from monkeycode.providers.factory import create_provider
from monkeycode.tools import create_default_executor
from monkeycode.tui import run_chat_loop


def resolve_config_path(path: Path | None, *, cwd: Path | None = None) -> Path:
    if path is not None:
        return path
    base = cwd or Path.cwd()
    monkeycode_config = base / "monkeycode.yaml"
    if monkeycode_config.exists():
        return monkeycode_config
    return base / "config.yaml"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="monkeycode")
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="Path to YAML config file",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        config = load_config(resolve_config_path(args.config))
        provider = create_provider(config)
        tool_executor = create_default_executor(Path.cwd())
    except MonkeyCodeError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    return run_chat_loop(config, provider, tool_executor=tool_executor)
