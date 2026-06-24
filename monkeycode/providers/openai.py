from __future__ import annotations

import json
from collections.abc import Iterable

import httpx

from monkeycode.config import AppConfig
from monkeycode.errors import StreamParseError
from monkeycode.messages import ChatMessage, StreamEvent
from monkeycode.providers.base import HTTPProviderBase
from monkeycode.sse import iter_sse_events


class OpenAIProvider(HTTPProviderBase):
    def __init__(self, config: AppConfig, client: httpx.Client | None = None) -> None:
        super().__init__(config, client)

    def stream_chat(self, messages: list[ChatMessage]) -> Iterable[StreamEvent]:
        payload = {
            "model": self.config.model,
            "messages": [message.__dict__ for message in messages],
            "stream": True,
        }
        payload.update(self.config.options)
        payload.pop("thinking", None)

        headers = {
            "Authorization": f"Bearer {self.config.api_key.get_secret_value()}",
            "Content-Type": "application/json",
        }

        try:
            with self.client.stream(
                "POST",
                f"{self.config.base_url}/chat/completions",
                headers=headers,
                json=payload,
            ) as response:
                self._handle_status(response)
                for event in iter_sse_events(response.iter_lines()):
                    if event.data == "[DONE]":
                        yield StreamEvent(type="done")
                        return
                    try:
                        chunk = json.loads(event.data)
                    except json.JSONDecodeError as exc:
                        raise StreamParseError("invalid OpenAI stream JSON") from exc
                    for choice in chunk.get("choices", []):
                        text = choice.get("delta", {}).get("content")
                        if text:
                            yield StreamEvent(type="text_delta", text=text)
        except httpx.HTTPError as exc:
            raise self._map_network_error(exc) from exc

        yield StreamEvent(type="done")
