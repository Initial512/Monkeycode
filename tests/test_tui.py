from io import StringIO
from io import BytesIO, TextIOWrapper
import json
import sys
from types import SimpleNamespace

import pytest

import monkeycode.tui as tui
from monkeycode.config import AppConfig, SecretValue
from monkeycode.errors import AuthenticationError
from monkeycode.messages import StreamEvent
from monkeycode.permissions import PermissionMode
from monkeycode.tools import create_default_executor
from monkeycode.tui import render_startup_banner, run_chat_loop


class FakeProvider:
    def __init__(self) -> None:
        self.calls = []

    def stream_chat(self, messages):
        self.calls.append(list(messages))
        yield StreamEvent(type="text_delta", text="Hel")
        yield StreamEvent(type="text_delta", text="lo")
        yield StreamEvent(type="done")


class FailingProvider:
    def __init__(self) -> None:
        self.calls = []

    def stream_chat(self, messages):
        self.calls.append(list(messages))
        raise AuthenticationError("authentication failed")


class EmojiProvider:
    def stream_chat(self, messages):
        yield StreamEvent(type="text_delta", text="hello ")
        yield StreamEvent(type="text_delta", text="😊")
        yield StreamEvent(type="done")


class CacheProvider:
    def stream_chat(self, messages, *, prompt_payload=None):
        yield StreamEvent(
            type="usage",
            usage={"total_tokens": 10},
            cache_usage={"provider": "openai", "available": True, "cached_tokens": 4},
        )
        yield StreamEvent(type="text_delta", text="ok")
        yield StreamEvent(type="done")


class ModeCaptureProvider:
    def __init__(self) -> None:
        self.calls = []

    def stream_chat(self, messages, tools=None, *, allow_tool_calls=True, prompt_payload=None):
        self.calls.append(
            {
                "messages": list(messages),
                "tool_names": [tool.name for tool in tools or []],
                "dynamic_system_messages": list(prompt_payload.dynamic_system_messages),
            }
        )
        yield StreamEvent(type="text_delta", text="ok")
        yield StreamEvent(type="done")


def config() -> AppConfig:
    return AppConfig(
        protocol="openai",
        model="gpt-test",
        base_url="https://example.test",
        api_key=SecretValue("sk-secret"),
        options={},
    )


def test_prints_streaming_reply_and_preserves_context() -> None:
    provider = FakeProvider()
    stdin = StringIO("hi\nagain\n/exit\n")
    stdout = StringIO()

    code = run_chat_loop(config(), provider, stdin=stdin, stdout=stdout)

    output = stdout.getvalue()
    assert code == 0
    assert "sk-secret" not in output
    assert "Hello" in output
    assert len(provider.calls) == 2
    assert provider.calls[1][0].content == "hi"
    assert provider.calls[1][1].content == "Hello"
    assert provider.calls[1][2].content == "again"


def test_startup_banner_contains_claude_style_panel_and_pixel_monkey() -> None:
    banner = render_startup_banner(config(), cwd="C:\\Users\\ROG", accent_code=208)

    assert "\x1b[38;5;208m" in banner
    assert "\x1b[48;5;208m" in banner
    assert "MonkeyCode" in banner
    assert "Welcome back!" in banner
    assert "gpt-test" in banner
    assert "C:\\Users\\ROG" in banner
    assert "+" in banner
    assert "|" in banner
    assert "-" in banner


def test_exit_command_does_not_call_provider() -> None:
    provider = FakeProvider()

    code = run_chat_loop(config(), provider, stdin=StringIO("quit\n"), stdout=StringIO())

    assert code == 0
    assert provider.calls == []


def test_exit_command_ignores_leading_bom() -> None:
    provider = FakeProvider()

    code = run_chat_loop(config(), provider, stdin=StringIO("\ufeffquit\n"), stdout=StringIO())

    assert code == 0
    assert provider.calls == []


def test_exit_command_ignores_powershell_mojibake_bom() -> None:
    provider = FakeProvider()

    code = run_chat_loop(config(), provider, stdin=StringIO("\u9518\u7e2cuit\n"), stdout=StringIO())

    assert code == 0
    assert provider.calls == []


def test_mode_commands_are_printed_without_calling_provider() -> None:
    provider = FakeProvider()
    stdout = StringIO()

    code = run_chat_loop(
        config(),
        provider,
        stdin=StringIO("/plan\n/default\n/cancel\nquit\n"),
        stdout=stdout,
    )

    output = stdout.getvalue()
    assert code == 0
    assert provider.calls == []
    assert "[mode] plan" in output
    assert "[mode] execute" in output
    assert "[agent] cancelled" in output


def test_compact_command_prints_status_without_calling_provider() -> None:
    provider = FakeProvider()
    stdout = StringIO()

    code = run_chat_loop(
        config(),
        provider,
        stdin=StringIO("/compact\nquit\n"),
        stdout=stdout,
    )

    assert code == 0
    assert provider.calls == []
    assert "[context] no compression needed" in stdout.getvalue()


def test_plan_mode_confirmation_can_switch_back_to_execute_mode(tmp_path) -> None:
    provider = ModeCaptureProvider()
    stdout = StringIO()

    code = run_chat_loop(
        config(),
        provider,
        tool_executor=create_default_executor(tmp_path),
        stdin=StringIO("/plan\ninspect\ny\nquit\n"),
        stdout=stdout,
    )

    output = stdout.getvalue()
    assert code == 0
    assert "[mode] plan" in output
    assert "You [plan | Default permissions] >" in output
    assert "确认执行这个计划吗？[y/n] >" in output
    assert "[mode] execute" in output
    assert len(provider.calls) == 2
    assert provider.calls[0]["tool_names"] == ["read_file", "find_files", "search_code"]
    assert "write_file" in provider.calls[1]["tool_names"]
    assert "run_command" in provider.calls[1]["tool_names"]
    assert any("mode: plan" in message for message in provider.calls[0]["dynamic_system_messages"])
    assert any("mode: execute" in message for message in provider.calls[1]["dynamic_system_messages"])
    assert provider.calls[1]["messages"][-1].content == "用户已确认计划，请按刚才的计划执行。"


def test_plan_mode_confirmation_no_keeps_plan_mode(tmp_path) -> None:
    provider = ModeCaptureProvider()
    stdout = StringIO()

    code = run_chat_loop(
        config(),
        provider,
        tool_executor=create_default_executor(tmp_path),
        stdin=StringIO("/plan\ninspect\nn\nquit\n"),
        stdout=stdout,
    )

    output = stdout.getvalue()
    assert code == 0
    assert len(provider.calls) == 1
    assert "[plan] 未确认，保持计划模式" in output
    assert "[mode] execute" not in output


def test_shift_tab_cycles_permission_modes(tmp_path) -> None:
    provider = FakeProvider()
    executor = create_default_executor(tmp_path)
    stdout = StringIO()

    code = run_chat_loop(
        config(),
        provider,
        tool_executor=executor,
        stdin=StringIO("\x1b[Z\n\x1b[Z\n\x1b[Z\nquit\n"),
        stdout=stdout,
    )

    output = stdout.getvalue()
    assert code == 0
    assert provider.calls == []
    assert "[permissions] Auto-review" in output
    assert "[permissions] Full access" in output
    assert "[permissions] Default permissions" in output
    assert "You [Default permissions] >" in output
    assert executor.permission_manager.mode == PermissionMode.DEFAULT


def test_tab_fallback_cycles_permission_modes(tmp_path) -> None:
    provider = FakeProvider()
    executor = create_default_executor(tmp_path)
    stdout = StringIO()

    code = run_chat_loop(
        config(),
        provider,
        tool_executor=executor,
        stdin=StringIO("\t\nquit\n"),
        stdout=stdout,
    )

    output = stdout.getvalue()
    assert code == 0
    assert provider.calls == []
    assert "[permissions] Auto-review" in output
    assert executor.permission_manager.mode == PermissionMode.STRICT


def test_windows_console_shift_tab_cycles_permission_without_enter(monkeypatch, tmp_path) -> None:
    provider = FakeProvider()
    executor = create_default_executor(tmp_path)
    stdout = StringIO()
    keys = iter(["\x00", "\x0f", "q", "u", "i", "t", "\r"])
    monkeypatch.setitem(sys.modules, "msvcrt", SimpleNamespace(getwch=lambda: next(keys)))
    monkeypatch.setattr(tui, "_should_use_console_reader", lambda stdin: True)

    code = tui.run_chat_loop(
        config(),
        provider,
        tool_executor=executor,
        stdin=StringIO(),
        stdout=stdout,
    )

    output = stdout.getvalue()
    assert code == 0
    assert provider.calls == []
    assert "[permissions] Auto-review" in output
    assert executor.permission_manager.mode == PermissionMode.STRICT


def test_windows_console_vt_shift_tab_cycles_permission(monkeypatch, tmp_path) -> None:
    provider = FakeProvider()
    executor = create_default_executor(tmp_path)
    stdout = StringIO()
    keys = iter(["\x1b", "[", "Z", "q", "u", "i", "t", "\r"])
    monkeypatch.setitem(
        sys.modules,
        "msvcrt",
        SimpleNamespace(getwch=lambda: next(keys), kbhit=lambda: True),
    )
    monkeypatch.setattr(tui, "_should_use_console_reader", lambda stdin: True)

    code = tui.run_chat_loop(
        config(),
        provider,
        tool_executor=executor,
        stdin=StringIO(),
        stdout=stdout,
    )

    output = stdout.getvalue()
    assert code == 0
    assert provider.calls == []
    assert "[permissions] Auto-review" in output
    assert executor.permission_manager.mode == PermissionMode.STRICT


def test_provider_error_does_not_add_failed_assistant_history() -> None:
    provider = FailingProvider()
    stdin = StringIO("hi\n/exit\n")
    stdout = StringIO()

    code = run_chat_loop(config(), provider, stdin=stdin, stdout=stdout)

    assert code == 0
    assert "authentication failed" in stdout.getvalue()
    assert len(provider.calls) == 1
    assert [message.role for message in provider.calls[0]] == ["user"]


def test_non_gbk_model_output_does_not_crash_windows_stdout() -> None:
    stdout = TextIOWrapper(BytesIO(), encoding="gbk", errors="strict")

    code = run_chat_loop(
        config(),
        EmojiProvider(),
        stdin=StringIO("hi\nquit\n"),
        stdout=stdout,
    )

    assert code == 0


def test_prints_cache_summary_when_provider_reports_cache_usage() -> None:
    stdout = StringIO()

    code = run_chat_loop(
        config(),
        CacheProvider(),
        stdin=StringIO("hi\nquit\n"),
        stdout=stdout,
    )

    assert code == 0
    assert "[cache] openai cached=4" in stdout.getvalue()


def test_local_state_writes_session_archive_and_status(tmp_path) -> None:
    (tmp_path / "MONKEYCODE.md").write_text("project instructions", encoding="utf-8")
    stdout = StringIO()

    code = run_chat_loop(
        config(),
        FakeProvider(),
        workspace_root=tmp_path,
        enable_local_state=True,
        stdin=StringIO("hi\nquit\n"),
        stdout=stdout,
    )

    output = stdout.getvalue()
    assert code == 0
    assert "[session]" in output
    assert "instructions=1" in output
    sessions = list((tmp_path / ".monkeycode" / "sessions").glob("*.jsonl"))
    assert len(sessions) == 1
    event_types = [json.loads(line)["type"] for line in sessions[0].read_text(encoding="utf-8").splitlines()]
    assert "session_started" in event_types
    assert "user_message" in event_types
    assert "assistant_message" in event_types
    assert "session_ended" in event_types


def test_resume_missing_session_starts_with_diagnostic(tmp_path) -> None:
    stdout = StringIO()

    code = run_chat_loop(
        config(),
        FakeProvider(),
        workspace_root=tmp_path,
        enable_local_state=True,
        resume_session_id="missing-session",
        stdin=StringIO("quit\n"),
        stdout=stdout,
    )

    assert code == 0
    assert "restore_diagnostics=1" in stdout.getvalue()
