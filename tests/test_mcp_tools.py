from __future__ import annotations

from monkeycode.mcp.client import McpRemoteTool
from monkeycode.mcp.tools import McpTool, make_mcp_tool_name
from monkeycode.tools.base import ToolContext


class FakeSession:
    def __init__(self, result):
        self.result = result
        self.calls = []

    def call_tool(self, name, arguments):
        self.calls.append((name, arguments))
        return self.result


def test_mcp_tool_name_uses_server_prefix_and_normalizes() -> None:
    assert make_mcp_tool_name("docs", "search") == "docs__search"
    assert make_mcp_tool_name("my server", "read.file") == "my_server__read_file"


def test_mcp_tool_maps_schema_description_and_success_result(tmp_path) -> None:
    remote = McpRemoteTool(
        name="search",
        description="Search docs.",
        input_schema={"type": "object", "properties": {"query": {"type": "string"}}},
        raw={},
    )
    session = FakeSession({"content": [{"type": "text", "text": "hello"}]})
    tool = McpTool("docs__search", "docs", remote, session)

    result = tool.execute({"query": "hi"}, ToolContext(workspace_root=tmp_path))

    assert "Search docs." in tool.description
    assert "MCP server: docs" in tool.description
    assert tool.parameters_schema["properties"]["query"]["type"] == "string"
    assert result.success is True
    assert result.output == "hello"
    assert result.metadata["mcp_server"] == "docs"
    assert session.calls == [("search", {"query": "hi"})]


def test_mcp_tool_maps_remote_error(tmp_path) -> None:
    remote = McpRemoteTool(name="write", description="", input_schema={"type": "object"}, raw={})
    session = FakeSession({"isError": True, "content": [{"type": "text", "text": "denied"}]})
    tool = McpTool("fs__write", "fs", remote, session)

    result = tool.execute({}, ToolContext(workspace_root=tmp_path))

    assert result.success is False
    assert result.error_type == "mcp_tool_error"
    assert result.error_message == "denied"
