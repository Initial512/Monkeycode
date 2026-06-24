from __future__ import annotations

import json
from collections.abc import Iterable

import httpx

from monkeycode.config import AppConfig
from monkeycode.errors import StreamParseError
from monkeycode.messages import ChatMessage, StreamEvent
from monkeycode.providers.base import HTTPProviderBase
from monkeycode.sse import iter_sse_events


class AnthropicProvider(HTTPProviderBase):
    def __init__(self, config: AppConfig, client: httpx.Client | None = None) -> None:
        super().__init__(config, client)

    def stream_chat(self, messages: list[ChatMessage]) -> Iterable[StreamEvent]:
        options = dict(self.config.options)
        thinking = options.pop("thinking", None)
        payload = {
            "model": self.config.model,
            "messages": [message.__dict__ for message in messages],
            "stream": True,
            "max_tokens": options.pop("max_tokens", 1024),
        }
        payload.update(options)
        if thinking:
            payload["thinking"] = thinking

        headers = {
            "x-api-key": self.config.api_key.get_secret_value(),
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        }

        try:
            with self.client.stream(
                "POST",
                f"{self.config.base_url}/v1/messages",
                headers=headers,
                json=payload,
            ) as response:
                self._handle_status(response)
                for event in iter_sse_events(response.iter_lines()):
                    if event.event == "message_stop":
                        yield StreamEvent(type="done")
                        return
                    try:
                        chunk = json.loads(event.data)
                    except json.JSONDecodeError as exc:
                        raise StreamParseError("invalid Anthropic stream JSON") from exc
                    delta = chunk.get("delta", {})
                    if delta.get("type") == "text_delta" and delta.get("text"):
                        yield StreamEvent(type="text_delta", text=delta["text"])
        except httpx.HTTPError as exc:
            raise self._map_network_error(exc) from exc

        yield StreamEvent(type="done")
