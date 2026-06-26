from __future__ import annotations

import random
import sys
import time
from pathlib import Path
from typing import TextIO

from monkeycode.agent import AgentRunner
from monkeycode.config import AppConfig
from monkeycode.context import ContextStatus
from monkeycode.events import AgentConfig, AgentEvent, AgentMode, CancellationToken
from monkeycode.errors import MonkeyCodeError
from monkeycode.instructions import load_project_instructions
from monkeycode.memory import MemoryStore
from monkeycode.permissions import HumanDecision, PermissionDecision, PermissionMode, PermissionRequest
from monkeycode.providers.base import ChatProvider
from monkeycode.session import ChatSession
from monkeycode.session_archive import SessionArchive, cleanup_expired_sessions
from monkeycode.tools.executor import ToolExecutor

EXIT_COMMANDS = {"/exit", "/quit", "exit", "quit"}
PLAN_COMMANDS = {"/plan"}
DEFAULT_COMMANDS = {"/default"}
COMPACT_COMMANDS = {"/compact"}
SHIFT_TAB_SEQUENCE = "\x1b[Z"
PERMISSION_TOGGLE_SEQUENCES = {SHIFT_TAB_SEQUENCE, "\t"}
PERMISSION_MODE_LABELS = {
    PermissionMode.DEFAULT: "Default permissions",
    PermissionMode.STRICT: "Auto-review",
    PermissionMode.ALLOW: "Full access",
}
PERMISSION_MODE_CYCLE = (PermissionMode.DEFAULT, PermissionMode.STRICT, PermissionMode.ALLOW)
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
        _write_text(self.stdout, "[y] 本次允许 / [s] 本会话允许 / [n] 拒绝 > ")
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
        return HumanDecision.DENY


def run_chat_loop(
    config: AppConfig,
    provider: ChatProvider,
    *,
    tool_executor: ToolExecutor | None = None,
    stdin: TextIO = sys.stdin,
    stdout: TextIO = sys.stdout,
    workspace_root: Path | None = None,
    resume_session_id: str | None = None,
    enable_local_state: bool = False,
) -> int:
    root = (workspace_root or Path.cwd()).resolve()
    session = ChatSession()
    archive: SessionArchive | None = None
    memory_store: MemoryStore | None = None
    startup_status: list[str] = []
    if enable_local_state:
        cleanup_count = cleanup_expired_sessions(root)
        memory_store = MemoryStore(root)
        instruction_bundle = load_project_instructions(root)
        startup_status.append(f"instructions={len(instruction_bundle.sources)}")
        if instruction_bundle.diagnostics:
            startup_status.append(f"instruction_diagnostics={len(instruction_bundle.diagnostics)}")
        if cleanup_count:
            startup_status.append(f"cleaned_sessions={cleanup_count}")
        if resume_session_id:
            archive = SessionArchive.open(root, resume_session_id)
            restore = archive.restore()
            if restore.messages:
                session.replace_messages(restore.messages)
            if restore.diagnostics:
                startup_status.append(f"restore_diagnostics={len(restore.diagnostics)}")
            if restore.skipped_bad_lines:
                startup_status.append(f"skipped_bad_lines={restore.skipped_bad_lines}")
            if restore.truncated_incomplete_tail:
                startup_status.append("truncated_incomplete_tail")
        else:
            archive = SessionArchive.create(root)
        startup_status.append(f"session={archive.session_id}")
        project_index = memory_store.load_index("project")
        user_index = memory_store.load_index("user")
        if project_index.strip() or user_index.strip():
            startup_status.append(
                f"memory_index={'project' if project_index.strip() else ''}{'+' if project_index.strip() and user_index.strip() else ''}{'user' if user_index.strip() else ''}"
            )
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
        context_config=config.context,
        session_archive=archive,
        memory_store=memory_store,
    )
    if enable_local_state and resume_session_id and session.messages:
        status = agent.compact_now(session)
        if status.changed or status.error_message:
            startup_status.append("restored_context_checked")
    _write_text(stdout, render_startup_banner(config))
    if startup_status:
        _write_text(stdout, f"[session] {' '.join(startup_status)}\n")
    stdout.flush()

    while True:
        _write_text(stdout, _prompt_for_mode(mode, tool_executor))
        stdout.flush()
        user_input = _read_user_input(stdin, stdout, mode, tool_executor)
        if user_input == "":
            if archive is not None:
                archive.end()
            _write_text(stdout, "\n")
            stdout.flush()
            return 0

        raw_content = user_input.lstrip("\ufeff").rstrip("\r\n")
        if raw_content in PERMISSION_TOGGLE_SEQUENCES:
            _write_permission_toggle(stdout, tool_executor)
            continue

        content = raw_content.strip()
        if content in POWERSHELL_MOJIBAKE_EXIT_COMMANDS:
            content = "quit"
        if not content:
            continue
        command = content.lower()
        if command in EXIT_COMMANDS:
            if archive is not None:
                archive.end()
            return 0
        if command in PLAN_COMMANDS:
            mode = AgentMode.PLAN
            _consume_event(AgentEvent(type="mode_changed", mode=mode), stdout)
            _write_text(stdout, "\n")
            stdout.flush()
            continue
        if command in DEFAULT_COMMANDS:
            mode = AgentMode.EXECUTE
            _consume_event(AgentEvent(type="mode_changed", mode=mode), stdout)
            _write_text(stdout, "\n")
            stdout.flush()
            continue
        if command in COMPACT_COMMANDS:
            status = agent.compact_now(session)
            _write_context_status(status, stdout, manual=True)
            _write_text(stdout, "\n")
            stdout.flush()
            continue
        if command == "/cancel":
            _consume_event(AgentEvent(type="cancelled", stop_reason="cancelled"), stdout)
            _write_text(stdout, "\n")
            stdout.flush()
            continue

        stop_reason = None
        try:
            for event in agent.run_turn(
                content,
                session,
                mode=mode,
                cancel_token=CancellationToken(),
            ):
                if event.type == "done":
                    stop_reason = event.stop_reason
                _consume_event(event, stdout)
        except MonkeyCodeError as exc:
            _write_text(stdout, f"\nError: {exc}\n")
            stdout.flush()
            continue

        _write_text(stdout, "\n")
        stdout.flush()

        if mode == AgentMode.PLAN and stop_reason == "model_done":
            if _confirm_plan(stdout, stdin):
                mode = AgentMode.EXECUTE
                _consume_event(AgentEvent(type="mode_changed", mode=mode), stdout)
                _write_text(stdout, "\n")
                stdout.flush()
                try:
                    for event in agent.run_turn(
                        "用户已确认计划，请按刚才的计划执行。",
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
            else:
                _write_text(stdout, "[plan] 未确认，保持计划模式\n")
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
    if event.type == "context":
        status = event.metadata.get("context_status")
        if isinstance(status, ContextStatus):
            _write_context_status(status, stdout, manual=False)
        return
    if event.type == "error":
        _write_text(stdout, f"\nError: {event.error_message or event.error_type}\n")
        stdout.flush()
        return
    if event.type == "done" and event.stop_reason == "max_iterations":
        _write_text(stdout, "\n[agent] reached max iterations\n")
        stdout.flush()


def _read_user_input(
    stdin: TextIO,
    stdout: TextIO,
    mode: AgentMode,
    tool_executor: ToolExecutor | None,
) -> str:
    if _should_use_console_reader(stdin):
        return _read_console_line(stdout, mode, tool_executor)
    return stdin.readline()


def _should_use_console_reader(stdin: TextIO) -> bool:
    return sys.platform == "win32" and stdin is sys.stdin and stdin.isatty()


def _read_console_line(
    stdout: TextIO,
    mode: AgentMode,
    tool_executor: ToolExecutor | None,
) -> str:
    import msvcrt

    buffer: list[str] = []
    while True:
        char = msvcrt.getwch()
        if char in {"\x00", "\xe0"}:
            key = msvcrt.getwch()
            if key == "\x0f":
                _handle_permission_toggle(stdout, mode, tool_executor, buffer)
            continue
        if char == "\t":
            _handle_permission_toggle(stdout, mode, tool_executor, buffer)
            continue
        if char == "\x1b":
            sequence = _read_console_escape_sequence(msvcrt, char)
            if sequence == SHIFT_TAB_SEQUENCE:
                _handle_permission_toggle(stdout, mode, tool_executor, buffer)
                continue
            buffer.append(sequence)
            _write_text(stdout, sequence)
            stdout.flush()
            continue
        if char in {"\r", "\n"}:
            _write_text(stdout, "\n")
            stdout.flush()
            return "".join(buffer) + "\n"
        if char in {"\b", "\x7f"}:
            if buffer:
                buffer.pop()
                _write_text(stdout, "\b \b")
                stdout.flush()
            continue
        if char == "\x03":
            raise KeyboardInterrupt
        if char == "\x1a":
            return ""
        buffer.append(char)
        _write_text(stdout, char)
        stdout.flush()


def _read_console_escape_sequence(msvcrt_module, first: str) -> str:
    sequence = first
    deadline = time.monotonic() + 0.03
    while time.monotonic() < deadline:
        if msvcrt_module.kbhit():
            sequence += msvcrt_module.getwch()
            if sequence == SHIFT_TAB_SEQUENCE or len(sequence) >= len(SHIFT_TAB_SEQUENCE):
                break
            deadline = time.monotonic() + 0.03
            continue
        time.sleep(0.001)
    return sequence


def _handle_permission_toggle(
    stdout: TextIO,
    mode: AgentMode,
    tool_executor: ToolExecutor | None,
    buffer: list[str] | None = None,
) -> None:
    _write_text(stdout, "\n")
    _write_permission_toggle(stdout, tool_executor)
    _write_text(stdout, _prompt_for_mode(mode, tool_executor))
    if buffer:
        _write_text(stdout, "".join(buffer))
    stdout.flush()


def _write_permission_toggle(stdout: TextIO, tool_executor: ToolExecutor | None) -> None:
    if tool_executor is None:
        _write_text(stdout, "[permissions] tools are not enabled\n")
    else:
        label = _cycle_permission_mode(tool_executor)
        _write_text(stdout, f"[permissions] {label}\n")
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


def _write_context_status(status: ContextStatus, stdout: TextIO, *, manual: bool) -> None:
    message = _context_status_text(status, manual=manual)
    if not message:
        return
    _write_text(stdout, f"\n[context] {message}\n")
    stdout.flush()


def _context_status_text(status: ContextStatus, *, manual: bool) -> str | None:
    if not status.enabled:
        return "context management disabled" if manual else None
    parts: list[str] = []
    if status.archived_count:
        parts.append(f"archived {status.archived_count} tool result(s)")
    if status.summary_created:
        parts.append("summary created")
    elif status.breaker_active:
        parts.append("summary breaker active")
    elif status.error_message:
        parts.append(f"summary failed: {status.error_message}")
    if status.estimated_tokens:
        parts.append(f"estimated {status.estimated_tokens} tokens")
    if not parts and manual:
        if status.skipped_reason == "within_budget":
            return "no compression needed"
        if status.skipped_reason == "nothing_to_summarize":
            return "nothing to summarize"
        return status.skipped_reason or "no compression needed"
    return "; ".join(parts) if parts else None


def _prompt_for_mode(mode: AgentMode, tool_executor: ToolExecutor | None = None) -> str:
    permission_label = ""
    if tool_executor is not None:
        permission_label = f" | {_permission_mode_label(tool_executor.permission_manager.mode)}"
    if mode == AgentMode.PLAN:
        return f"You [plan{permission_label}] > "
    if permission_label:
        return f"You [{permission_label.removeprefix(' | ')}] > "
    return "You > "


def _cycle_permission_mode(tool_executor: ToolExecutor) -> str:
    current = PermissionMode(tool_executor.permission_manager.mode)
    index = PERMISSION_MODE_CYCLE.index(current)
    next_mode = PERMISSION_MODE_CYCLE[(index + 1) % len(PERMISSION_MODE_CYCLE)]
    tool_executor.permission_manager.mode = next_mode
    return _permission_mode_label(next_mode)


def _permission_mode_label(mode: PermissionMode | str) -> str:
    return PERMISSION_MODE_LABELS[PermissionMode(mode)]


def _confirm_plan(stdout: TextIO, stdin: TextIO) -> bool:
    _write_text(stdout, "确认执行这个计划吗？[y/n] > ")
    stdout.flush()
    answer = stdin.readline()
    if answer == "":
        _write_text(stdout, "\n")
        stdout.flush()
        return False
    return answer.strip().lower() in {"y", "yes"}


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
