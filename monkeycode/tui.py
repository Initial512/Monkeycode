from __future__ import annotations

import random
import sys
from pathlib import Path
from typing import TextIO

from monkeycode.agent import AgentRunner
from monkeycode.config import AppConfig
from monkeycode.events import AgentConfig, AgentEvent, AgentMode, CancellationToken
from monkeycode.errors import MonkeyCodeError
from monkeycode.permissions import HumanDecision, PermissionDecision, PermissionRequest
from monkeycode.providers.base import ChatProvider
from monkeycode.session import ChatSession
from monkeycode.tools.executor import ToolExecutor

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


class TuiPermissionPrompter:
    def __init__(self, stdin: TextIO, stdout: TextIO) -> None:
        self.stdin = stdin
        self.stdout = stdout

    def prompt(self, request: PermissionRequest, decision: PermissionDecision) -> HumanDecision:
        _write_text(self.stdout, "\n[permission] 需要确认工具调用\n")
        _write_text(self.stdout, f"tool: {request.tool_name}\n")
        _write_text(self.stdout, f"target: {_compact(request.target or '-')}\n")
        _write_text(self.stdout, f"mode: {request.mode.value}\n")
        _write_text(self.stdout, f"risk: {_risk_text(request)}\n")
        _write_text(self.stdout, f"reason: {decision.reason}\n")
        _write_text(self.stdout, "[y] 本次允许 / [s] 本会话允许 / [p] 永久允许 / [n] 拒绝 > ")
        self.stdout.flush()
        choice = self.stdin.readline()
        if choice == "":
            _write_text(self.stdout, "\n")
            self.stdout.flush()
            return HumanDecision.DENY
        normalized = choice.strip().lower()
        if normalized in {"y", "yes"}:
            return HumanDecision.ALLOW_ONCE
        if normalized in {"s", "session"}:
            return HumanDecision.ALLOW_SESSION
        if normalized in {"p", "permanent"}:
            return HumanDecision.ALLOW_PERMANENT
        return HumanDecision.DENY


def run_chat_loop(
    config: AppConfig,
    provider: ChatProvider,
    *,
    tool_executor: ToolExecutor | None = None,
    stdin: TextIO = sys.stdin,
    stdout: TextIO = sys.stdout,
) -> int:
    session = ChatSession()
    mode = AgentMode.EXECUTE
    if tool_executor is not None:
        tool_executor.permission_manager.set_prompter(TuiPermissionPrompter(stdin, stdout))
    agent = AgentRunner(
        provider,
        tool_executor=tool_executor,
        config=AgentConfig(
            default_tool_timeout_seconds=(
                tool_executor.context.default_timeout_seconds if tool_executor else 10.0
            ),
            max_output_chars=(tool_executor.context.max_output_chars if tool_executor else 12000),
        ),
    )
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
        if content == "/plan":
            mode = AgentMode.PLAN
            _consume_event(AgentEvent(type="mode_changed", mode=mode), stdout)
            _write_text(stdout, "\n")
            stdout.flush()
            continue
        if content == "/do":
            mode = AgentMode.EXECUTE
            _consume_event(AgentEvent(type="mode_changed", mode=mode), stdout)
            _write_text(stdout, "\n")
            stdout.flush()
            continue
        if content == "/cancel":
            _consume_event(AgentEvent(type="cancelled", stop_reason="cancelled"), stdout)
            _write_text(stdout, "\n")
            stdout.flush()
            continue

        try:
            for event in agent.run_turn(
                content,
                session,
                mode=mode,
                cancel_token=CancellationToken(),
            ):
                _consume_event(event, stdout)
        except MonkeyCodeError as exc:
            _write_text(stdout, f"\nError: {exc}\n")
            stdout.flush()
            continue

        _write_text(stdout, "\n")
        stdout.flush()


def _consume_event(event: AgentEvent, stdout: TextIO) -> None:
    if event.type == "text_delta" and event.text:
        _write_text(stdout, event.text)
        stdout.flush()
        return
    if event.type == "tool_call_started" and event.tool_call:
        _write_text(stdout, f"\n[tool] {event.tool_call.name} running...\n")
        stdout.flush()
        return
    if event.type == "tool_result" and event.tool_call and event.tool_result:
        status = "done" if event.tool_result.success else "failed"
        _write_text(stdout, f"[tool] {event.tool_call.name} {status}\n")
        if not event.tool_result.success and event.tool_result.error_message:
            _write_text(stdout, f"{event.tool_result.error_message}\n")
        stdout.flush()
        return
    if event.type == "mode_changed" and event.mode:
        label = "plan" if event.mode == AgentMode.PLAN else "execute"
        _write_text(stdout, f"[mode] {label}\n")
        stdout.flush()
        return
    if event.type == "cancelled":
        _write_text(stdout, "[agent] cancelled\n")
        stdout.flush()
        return
    if event.type == "usage":
        cache_summary = _cache_summary(event.metadata.get("cache_usage"))
        if cache_summary:
            _write_text(stdout, f"\n[cache] {cache_summary}\n")
            stdout.flush()
        return
    if event.type == "error":
        _write_text(stdout, f"\nError: {event.error_message or event.error_type}\n")
        stdout.flush()
        return
    if event.type == "done" and event.stop_reason == "max_iterations":
        _write_text(stdout, "\n[agent] reached max iterations\n")
        stdout.flush()


def _cache_summary(cache_usage: object) -> str | None:
    if not isinstance(cache_usage, dict):
        return None
    if not cache_usage.get("available"):
        return None
    provider = cache_usage.get("provider") or "provider"
    read = cache_usage.get("cache_read_tokens")
    creation = cache_usage.get("cache_creation_tokens")
    cached = cache_usage.get("cached_tokens")
    if creation is not None:
        return f"{provider} read={read or 0} created={creation}"
    if cached is not None:
        return f"{provider} cached={cached}"
    return f"{provider} available"


def _compact(text: str, *, limit: int = 160) -> str:
    normalized = " ".join(text.split())
    if len(normalized) <= limit:
        return normalized
    return normalized[: limit - 3] + "..."


def _risk_text(request: PermissionRequest) -> str:
    labels = {
        "run_command": "会在当前 workspace 执行 shell 命令",
        "write_file": "会创建或覆盖 workspace 内文件",
        "edit_file": "会修改 workspace 内文件",
    }
    return labels.get(request.tool_name, request.risk_summary)
