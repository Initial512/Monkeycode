from pathlib import Path

from monkeycode.agent import AgentRunner
from monkeycode.agent_tool import AgentTool, _SUB_AGENT_CONTEXT
from monkeycode.config import AppConfig, SecretValue
from monkeycode.messages import StreamEvent
from monkeycode.providers.openai import OpenAIProvider
from monkeycode.session import ChatSession
from monkeycode.subagent.catalog import Catalog
from monkeycode.subagent.definition import Definition, Source
from monkeycode.task.manager import Manager
from monkeycode.tools import create_default_executor, create_default_registry
from monkeycode.tools.base import ToolContext


class TextProvider:
    def __init__(self, text: str = "child done") -> None:
        self.text = text
        self.calls = []

    def stream_chat(self, messages, tools=None, *, allow_tool_calls=True, prompt_payload=None):
        self.calls.append((list(messages), tools, prompt_payload))
        yield StreamEvent(type="text_delta", text=self.text)
        yield StreamEvent(type="done")


def make_tool(tmp_path: Path):
    catalog = Catalog()
    catalog.add(
        Definition(
            name="tester",
            description="test agent",
            system_prompt="always answer as tester",
            source=Source.PROJECT,
        )
    )
    manager = Manager()
    registry = create_default_registry()
    executor = create_default_executor(tmp_path, registry=registry, permission_mode="allow")
    parent = AgentRunner(TextProvider(), tool_executor=executor)
    return AgentTool(catalog, manager, parent=parent), manager, parent


def test_agent_tool_missing_prompt(tmp_path: Path) -> None:
    tool, _, _ = make_tool(tmp_path)

    result = tool.execute({}, ToolContext(tmp_path))

    assert result.success is False
    assert result.error_type == "missing_prompt"


def test_agent_tool_definition_exposes_available_subagents(tmp_path: Path) -> None:
    tool, _, _ = make_tool(tmp_path)

    assert "Available subagents (1)" in tool.description
    assert "tester: test agent" in tool.description
    assert tool.parameters_schema["properties"]["subagent_type"]["enum"] == ["tester"]


def test_agent_tool_unknown_subagent(tmp_path: Path) -> None:
    tool, _, _ = make_tool(tmp_path)

    result = tool.execute({"prompt": "hi", "subagent_type": "missing"}, ToolContext(tmp_path))

    assert result.success is False
    assert result.error_type == "unknown_subagent_type"


def test_agent_tool_runs_known_subagent(tmp_path: Path) -> None:
    tool, _, parent = make_tool(tmp_path)

    result = tool.execute({"prompt": "hi", "subagent_type": "tester"}, ToolContext(tmp_path))

    assert result.success is True
    assert result.output["result"] == "child done"
    assert "always answer as tester" in parent.provider.calls[0][2].stable_system_text


def test_agent_tool_background(tmp_path: Path) -> None:
    tool, manager, _ = make_tool(tmp_path)

    result = tool.execute(
        {"prompt": "hi", "subagent_type": "tester", "run_in_background": True},
        ToolContext(tmp_path),
    )

    assert result.success is True
    assert result.output["status"] == "async_launched"
    task_id = result.output["task_id"]
    manager.subscribe_done().get(timeout=2)
    assert manager.get(task_id).result == "child done"


def test_agent_tool_nested_blocked(tmp_path: Path) -> None:
    tool, _, _ = make_tool(tmp_path)
    token = _SUB_AGENT_CONTEXT.set(True)
    try:
        result = tool.execute({"prompt": "hi"}, ToolContext(tmp_path))
    finally:
        _SUB_AGENT_CONTEXT.reset(token)

    assert result.success is False
    assert result.error_type == "nested_agent_blocked"


def test_build_runner_uses_definition_model(tmp_path: Path) -> None:
    tool, _, parent = make_tool(tmp_path)
    parent.provider = OpenAIProvider(
        AppConfig(
            protocol="openai",
            model="deepseek-v4-pro",
            base_url="https://example.invalid",
            api_key=SecretValue("test"),
        )
    )
    definition = tool.catalog.resolve("tester")

    runner = tool._build_runner(
        definition,
        tmp_path,
        background=False,
        model="deepseek-v4-flash",
    )

    assert runner.provider.config.model == "deepseek-v4-flash"
    assert parent.provider.config.model == "deepseek-v4-pro"


def test_build_runner_inherit_reuses_parent_provider(tmp_path: Path) -> None:
    tool, _, parent = make_tool(tmp_path)
    definition = tool.catalog.resolve("tester")

    runner = tool._build_runner(definition, tmp_path, background=False)

    assert runner.provider is parent.provider
