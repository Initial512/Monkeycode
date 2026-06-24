from collections.abc import Iterable
from typing import Protocol

import httpx

from monkeycode.config import AppConfig
from monkeycode.errors import ApiStatusError, AuthenticationError, NetworkError
from monkeycode.messages import ChatMessage, StreamEvent


class ChatProvider(Protocol):
    def stream_chat(self, messages: list[ChatMessage]) -> Iterable[StreamEvent]:
        ...


class HTTPProviderBase:
    def __init__(self, config: AppConfig, client: httpx.Client | None = None) -> None:
        self.config = config
        self.client = client or httpx.Client(timeout=None)

    def _handle_status(self, response: httpx.Response) -> None:
        if response.status_code < 400:
            return
        if response.status_code in {401, 403}:
            raise AuthenticationError(f"authentication failed with status {response.status_code}")
        raise ApiStatusError(f"API request failed with status {response.status_code}")

    def _map_network_error(self, exc: httpx.HTTPError) -> NetworkError:
        return NetworkError(f"network error: {exc.__class__.__name__}")
