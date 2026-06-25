from pathlib import Path

from monkeycode.tools.commands import RunCommandTool
from monkeycode.tools.executor import ToolExecutor
from monkeycode.tools.files import EditFileTool, ReadFileTool, WriteFileTool
from monkeycode.tools.registry import ToolRegistry
from monkeycode.tools.search import FindFilesTool, SearchCodeTool


def create_default_registry() -> ToolRegistry:
    registry = ToolRegistry()
    for tool in [
        ReadFileTool(),
        WriteFileTool(),
        EditFileTool(),
        RunCommandTool(),
        FindFilesTool(),
        SearchCodeTool(),
    ]:
        registry.register(tool)
    return registry


def create_default_executor(
    workspace_root: str | Path,
    *,
    default_timeout_seconds: float = 10.0,
    max_output_chars: int = 12000,
) -> ToolExecutor:
    return ToolExecutor(
        create_default_registry(),
        workspace_root=Path(workspace_root),
        default_timeout_seconds=default_timeout_seconds,
        max_output_chars=max_output_chars,
    )
