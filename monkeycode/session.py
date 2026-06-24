from monkeycode.messages import ChatMessage


def _sanitize_message_content(content: str) -> str:
    return content.encode("utf-8", errors="replace").decode("utf-8")


class ChatSession:
    def __init__(self) -> None:
        self._messages: list[ChatMessage] = []

    @property
    def messages(self) -> list[ChatMessage]:
        return list(self._messages)

    def add_user_message(self, content: str) -> None:
        self._messages.append(ChatMessage(role="user", content=_sanitize_message_content(content)))

    def add_assistant_message(self, content: str) -> None:
        self._messages.append(ChatMessage(role="assistant", content=_sanitize_message_content(content)))
