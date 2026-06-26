from __future__ import annotations

import logging
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from monkeycode.hooks.actions import HookActionRunner
from monkeycode.hooks.logging import REDACTED, redact
from monkeycode.hooks.types import HookActionSpec, HookEventContext, HookRule
from monkeycode.permissions import PermissionMode
from monkeycode.tools import create_default_executor


def rule(action_type: str, params: dict, *, timeout: float | None = None) -> HookRule:
    from monkeycode.hooks.types import HookExecutionControl

    return HookRule(
        id="r1",
        event="turn.started",
        action=HookActionSpec(type=action_type, params=params),
        control=HookExecutionControl(timeout_seconds=timeout),
    )


def test_redact_masks_sensitive_values() -> None:
    assert redact({"Authorization": "Bearer secret", "nested": {"api_key": "sk"}}) == {
        "Authorization": REDACTED,
        "nested": {"api_key": REDACTED},
    }


def test_prompt_and_subagent_actions() -> None:
    runner = HookActionRunner()

    prompt = runner.run(rule("prompt", {"content": "hello", "target": "next_prompt"}), HookEventContext())
    subagent = runner.run(rule("subagent", {"name": "worker"}), HookEventContext())

    assert prompt.success is True
    assert prompt.prompt_content == "hello"
    assert subagent.success is True
    assert "not connected" in subagent.output["message"]


def test_command_action_uses_tool_executor(tmp_path: Path) -> None:
    runner = HookActionRunner(
        tool_executor=create_default_executor(tmp_path, permission_mode=PermissionMode.ALLOW)
    )

    result = runner.run(rule("command", {"command": 'python -c "print(123)"'}), HookEventContext())

    assert result.success is True
    assert result.output["output"]["exit_code"] == 0
    assert "123" in result.output["output"]["stdout"]


def test_command_action_timeout_continues(tmp_path: Path) -> None:
    runner = HookActionRunner(
        tool_executor=create_default_executor(tmp_path, permission_mode=PermissionMode.ALLOW)
    )

    result = runner.run(
        rule("command", {"command": 'python -c "import time; time.sleep(1)"'}, timeout=0.1),
        HookEventContext(),
    )

    assert result.success is False
    assert result.output["error_type"] == "command_timeout"


def test_http_action_sends_request() -> None:
    received: list[str] = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            length = int(self.headers.get("Content-Length", "0"))
            received.append(self.rfile.read(length).decode("utf-8"))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"ok")

        def log_message(self, format, *args):  # noqa: A002
            return

    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        url = f"http://127.0.0.1:{server.server_port}/hook"
        result = HookActionRunner().run(
            rule("http", {"url": url, "method": "POST", "body": {"ok": True}}),
            HookEventContext(),
        )
    finally:
        server.shutdown()

    assert result.success is True
    assert result.output["status"] == 200
    assert received == ['{"ok": true}']


def test_action_failure_is_logged(caplog) -> None:
    caplog.set_level(logging.INFO, logger="monkeycode.hooks")

    result = HookActionRunner().run(rule("command", {"command": "echo hi"}), HookEventContext())

    assert result.success is False
    assert "command action requires a tool executor" in caplog.text
