from __future__ import annotations

from typing import Protocol

from monkeycode.events import AgentMode


class UI(Protocol):
    def println(self, msg: str) -> None: ...
    def error(self, msg: str) -> None: ...
    def mode(self) -> AgentMode: ...
    def set_mode(self, mode: AgentMode) -> None: ...
    def inject_and_send(self, label: str, preset: str) -> None: ...
    def usage_in(self) -> int: ...
    def usage_out(self) -> int: ...
    def usage_total(self) -> int: ...
    def model_name(self) -> str: ...
    def cwd(self) -> str: ...
    def tool_count(self) -> int: ...
    def memory_files(self) -> list[str]: ...
    def session_path(self) -> str: ...
    def session_id(self) -> str: ...
    def quit(self) -> None: ...
    def force_compact(self) -> None: ...
    def open_resume_menu(self) -> None: ...
    def clear_and_new_session(self) -> None: ...
    def cancel(self) -> None: ...
    def idle(self) -> bool: ...


class NopUI:
    def __init__(self) -> None:
        self.messages: list[str] = []
        self.errors: list[str] = []
        self.injected: list[tuple[str, str]] = []
        self.mode_value = AgentMode.EXECUTE
        self.quit_called = False
        self.compact_called = False
        self.resume_called = False
        self.clear_called = False
        self.cancel_called = False
        self.idle_value = True

    def println(self, msg: str) -> None:
        self.messages.append(msg)

    def error(self, msg: str) -> None:
        self.errors.append(msg)

    def mode(self) -> AgentMode:
        return self.mode_value

    def set_mode(self, mode: AgentMode) -> None:
        self.mode_value = mode

    def inject_and_send(self, label: str, preset: str) -> None:
        self.injected.append((label, preset))

    def usage_in(self) -> int:
        return 0

    def usage_out(self) -> int:
        return 0

    def usage_total(self) -> int:
        return 0

    def model_name(self) -> str:
        return ""

    def cwd(self) -> str:
        return ""

    def tool_count(self) -> int:
        return 0

    def memory_files(self) -> list[str]:
        return []

    def session_path(self) -> str:
        return ""

    def session_id(self) -> str:
        return ""

    def quit(self) -> None:
        self.quit_called = True

    def force_compact(self) -> None:
        self.compact_called = True

    def open_resume_menu(self) -> None:
        self.resume_called = True

    def clear_and_new_session(self) -> None:
        self.clear_called = True

    def cancel(self) -> None:
        self.cancel_called = True

    def idle(self) -> bool:
        return self.idle_value
