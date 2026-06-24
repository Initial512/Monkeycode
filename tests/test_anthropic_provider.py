import httpx
import pytest

from monkeycode.config import AppConfig, SecretValue
from monkeycode.errors import ApiStatusError, AuthenticationError, NetworkError
from monkeycode.messages import ChatMessage
from monkeycode.providers.anthropic import AnthropicProvider


def config() -> AppConfig:
    return AppConfig(
        protocol="anthropic",
        model="claude-test",
        base_url="https://api.anthropic.test",
        api_key=SecretValue("sk-ant-secret"),
        options={
            "max_tokens": 512,
            "thinking": {"type": "adaptive", "effort": "medium"},
        },
    )


def test_streams_text_delta_and_transmits_thinking_config() -> None:
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["api_key"] = request.headers["x-api-key"]
        captured["json"] = dict(__import__("json").loads(request.content))
        return httpx.Response(
            200,
            headers={"content-type": "text/event-stream"},
            content=(
                'event: content_block_delta\n'
                'data: {"delta":{"type":"text_delta","text":"Hi"}}\n\n'
                'event: content_block_delta\n'
                'data: {"delta":{"type":"thinking_delta","thinking":"hidden"}}\n\n'
                'event: message_stop\n'
                "data: {}\n\n"
            ),
        )

    provider = AnthropicProvider(config(), client=httpx.Client(transport=httpx.MockTransport(handler)))

    events = list(provider.stream_chat([ChatMessage(role="user", content="hi")]))

    assert [event.text for event in events if event.type == "text_delta"] == ["Hi"]
    assert captured["url"] == "https://api.anthropic.test/v1/messages"
    assert captured["api_key"] == "sk-ant-secret"
    assert captured["json"]["stream"] is True
    assert captured["json"]["model"] == "claude-test"
    assert captured["json"]["max_tokens"] == 512
    assert captured["json"]["thinking"] == {"type": "adaptive", "effort": "medium"}


def test_maps_authentication_errors_without_leaking_key() -> None:
    client = httpx.Client(
        transport=httpx.MockTransport(lambda request: httpx.Response(403, text="bad key"))
    )
    provider = AnthropicProvider(config(), client=client)

    with pytest.raises(AuthenticationError) as error:
        list(provider.stream_chat([ChatMessage(role="user", content="hi")]))

    assert "sk-ant-secret" not in str(error.value)


def test_maps_server_errors() -> None:
    client = httpx.Client(
        transport=httpx.MockTransport(lambda request: httpx.Response(500, text="boom"))
    )
    provider = AnthropicProvider(config(), client=client)

    with pytest.raises(ApiStatusError, match="500"):
        list(provider.stream_chat([ChatMessage(role="user", content="hi")]))


def test_maps_network_errors() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route", request=request)

    provider = AnthropicProvider(config(), client=httpx.Client(transport=httpx.MockTransport(handler)))

    with pytest.raises(NetworkError):
        list(provider.stream_chat([ChatMessage(role="user", content="hi")]))
