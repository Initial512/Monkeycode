from io import StringIO
from io import BytesIO, TextIOWrapper

import pytest

from monkeycode.config import AppConfig, SecretValue
from monkeycode.errors import AuthenticationError
from monkeycode.messages import StreamEvent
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
        stdin=StringIO("/plan\n/do\n/cancel\nquit\n"),
        stdout=stdout,
    )

    output = stdout.getvalue()
    assert code == 0
    assert provider.calls == []
    assert "[mode] plan" in output
    assert "[mode] execute" in output
    assert "[agent] cancelled" in output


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
