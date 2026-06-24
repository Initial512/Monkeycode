from __future__ import annotations

import sys
import random
from pathlib import Path
from typing import TextIO

from monkeycode.config import AppConfig
from monkeycode.errors import MonkeyCodeError
from monkeycode.messages import StreamEvent
from monkeycode.providers.base import ChatProvider
from monkeycode.session import ChatSession

EXIT_COMMANDS = {"/exit", "/quit", "exit", "quit"}
POWERSHELL_MOJIBAKE_EXIT_COMMANDS = {"\u9518\u7e2cuit"}
ORANGE = "\033[38;5;208m"
DIM = "\033[2m"
RESET = "\033[0m"
ACCENT_CODES = [202, 208, 214, 179, 141, 111, 79, 203]


def _visible_len(text: str) -> int:
    length = 0
    in_escape = False
    for char in text:
        if char == "\033":
            in_escape = True
            continue
        if in_escape:
            if char == "m":
                in_escape = False
            continue
        length += 1
    return length


def _panel_line(content: str, width: int) -> str:
    padding = max(0, width - 2 - _visible_len(content))
    return f"|{content}{' ' * padding}|"


def _center(content: str, width: int) -> str:
    available = width - 2
    padding = max(0, available - _visible_len(content))
    left = padding // 2
    right = padding - left
    return f"|{' ' * left}{content}{' ' * right}|"


def _pixel_monkey(accent_code: int) -> list[str]:
    pixel = f"\033[48;5;{accent_code}m  {RESET}"
    blank = "  "
    patterns = [
        "00111100",
        "01111110",
        "11011011",
        "11111111",
        "10111101",
        "00100100",
    ]
    return ["".join(pixel if cell == "1" else blank for cell in row) for row in patterns]


def render_startup_banner(
    config: AppConfig,
    *,
    cwd: str | None = None,
    accent_code: int | None = None,
) -> str:
    current_dir = cwd or str(Path.cwd())
    selected_accent = accent_code or random.choice(ACCENT_CODES)
    accent = f"\033[38;5;{selected_accent}m"
    monkey_icon = _pixel_monkey(selected_accent)
    width = 70
    title = f" {accent}MonkeyCode{RESET} {DIM}v0.1.0{RESET} "
    title_width = _visible_len(title)
    top = f"+--{title}{'-' * max(0, width - title_width - 4)}+"
    bottom = f"+{'-' * (width - 2)}+"
    lines = [
        f"{accent}{top}{RESET}",
        _center("Welcome back!", width),
        _center("", width),
        *[_center(f"{accent}{line}{RESET}", width) for line in monkey_icon],
        _center("", width),
        _center(f"{DIM}{config.model} - {config.protocol}{RESET}", width),
        _center(f"{DIM}{current_dir}{RESET}", width),
        f"{accent}{bottom}{RESET}",
        "",
    ]
    return "\n".join(lines)


def _write_text(stdout: TextIO, text: str) -> None:
    try:
        stdout.write(text)
    except UnicodeEncodeError:
        encoding = getattr(stdout, "encoding", None) or "utf-8"
        safe_text = text.encode(encoding, errors="replace").decode(encoding, errors="replace")
        stdout.write(safe_text)


def run_chat_loop(
    config: AppConfig,
    provider: ChatProvider,
    *,
    stdin: TextIO = sys.stdin,
    stdout: TextIO = sys.stdout,
) -> int:
    session = ChatSession()
    _write_text(stdout, render_startup_banner(config))
    stdout.flush()

    while True:
        _write_text(stdout, "You > ")
        stdout.flush()
        user_input = stdin.readline()
        if user_input == "":
            _write_text(stdout, "\n")
            stdout.flush()
            return 0

        content = user_input.lstrip("\ufeff").strip()
        if content in POWERSHELL_MOJIBAKE_EXIT_COMMANDS:
            content = "quit"
        if not content:
            continue
        if content in EXIT_COMMANDS:
            return 0

        session.add_user_message(content)
        assistant_parts: list[str] = []
        try:
            for event in provider.stream_chat(session.messages):
                if isinstance(event, StreamEvent) and event.type == "text_delta" and event.text:
                    assistant_parts.append(event.text)
                    _write_text(stdout, event.text)
                    stdout.flush()
        except MonkeyCodeError as exc:
            _write_text(stdout, f"\nError: {exc}\n")
            stdout.flush()
            continue

        _write_text(stdout, "\n")
        stdout.flush()
        session.add_assistant_message("".join(assistant_parts))
