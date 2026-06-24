import httpx
import pytest

from monkeycode.config import AppConfig, SecretValue
from monkeycode.errors import ApiStatusError, AuthenticationError, NetworkError
from monkeycode.messages import ChatMessage
from monkeycode.providers.openai import OpenAIProvider


def config() -> AppConfig:
    return AppConfig(
        protocol="openai",
        model="gpt-test",
        base_url="https://api.example.test/v1",
        api_key=SecretValue("sk-secret-openai"),
        options={"temperature": 0.1},
    )


def test_streams_text_deltas_and_sends_chat_completion_request() -> None:
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["auth"] = request.headers["authorization"]
        captured["json"] = dict(__import__("json").loads(request.content))
        return httpx.Response(
            200,
            headers={"content-type": "text/event-stream"},
            content=(
                'data: {"choices":[{"delta":{"content":"Hel"}}]}\n\n'
                'data: {"choices":[{"delta":{"content":"lo"}}]}\n\n'
                "data: [DONE]\n\n"
            ),
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    provider = OpenAIProvider(config(), client=client)

    events = list(provider.stream_chat([ChatMessage(role="user", content="hi")]))

    assert [event.text for event in events if event.type == "text_delta"] == ["Hel", "lo"]
    assert captured["url"] == "https://api.example.test/v1/chat/completions"
    assert captured["auth"] == "Bearer sk-secret-openai"
    assert captured["json"]["stream"] is True
    assert captured["json"]["model"] == "gpt-test"
    assert captured["json"]["messages"] == [{"role": "user", "content": "hi"}]
    assert captured["json"]["temperature"] == 0.1


def test_maps_authentication_errors_without_leaking_key() -> None:
    client = httpx.Client(
        transport=httpx.MockTransport(lambda request: httpx.Response(401, text="bad key"))
    )
    provider = OpenAIProvider(config(), client=client)

    with pytest.raises(AuthenticationError) as error:
        list(provider.stream_chat([ChatMessage(role="user", content="hi")]))

    assert "sk-secret-openai" not in str(error.value)


def test_maps_server_errors() -> None:
    client = httpx.Client(
        transport=httpx.MockTransport(lambda request: httpx.Response(500, text="boom"))
    )
    provider = OpenAIProvider(config(), client=client)

    with pytest.raises(ApiStatusError, match="500"):
        list(provider.stream_chat([ChatMessage(role="user", content="hi")]))


def test_maps_network_errors() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route", request=request)

    provider = OpenAIProvider(config(), client=httpx.Client(transport=httpx.MockTransport(handler)))

    with pytest.raises(NetworkError):
        list(provider.stream_chat([ChatMessage(role="user", content="hi")]))
