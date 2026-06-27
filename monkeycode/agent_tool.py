from __future__ import annotations

import contextvars
from dataclasses import replace
from pathlib import Path
from typing import Any

from monkeycode.agent import AgentRunner
from monkeycode.agent_fork import build_forked_messages, is_fork_context
from monkeycode.events import AgentConfig
from monkeycode.permissions import PermissionManager, PermissionMode
from monkeycode.providers.factory import create_provider
from monkeycode.session import ChatSession
from monkeycode.subagent.catalog import Catalog
from monkeycode.task.manager import Manager
from monkeycode.tools.base import ToolContext, ToolPolicy, ToolResult
from monkeycode.tools.executor import ToolExecutor
from monkeycode.tools.filter import FilterParams, apply_agent_tool_filter

AUTO_BACKGROUND_SECONDS = 120
_SUB_AGENT_CONTEXT: contextvars.ContextVar[bool] = contextvars.ContextVar("sub_agent_context", default=False)


def is_sub_agent_context() -> bool:
    return _SUB_AGENT_CONTEXT.get()


class AgentTool:
    name = "Agent"

    def __init__(
        self,
        catalog: Catalog,
        task_mgr: Manager,
        *,
        parent: AgentRunner | None = None,
        bg_enabled: bool = True,
    ) -> None:
        self.catalog = catalog
        self.task_mgr = task_mgr
        self.parent = parent
        self.bg_enabled = bg_enabled

    @property
    def description(self) -> str:
        available = "; ".join(
            f"{definition.name}: {definition.description}"
            for definition in self.catalog.list()
        )
        return (
            "Launch a SubAgent. Use subagent_type for a named agent, or omit it "
            f"to fork current context. Available subagents ({len(self.catalog.list())}): "
            f"{available or 'none'}."
        )

    @property
    def parameters_schema(self) -> dict[str, Any]:
        names = [definition.name for definition in self.catalog.list()]
        return {
            "type": "object",
            "properties": {
                "prompt": {"type": "string"},
                "description": {"type": "string"},
                "subagent_type": {
                    "type": "string",
                    "enum": names,
                    "description": "Named SubAgent to launch. Omit to fork current context.",
                },
                "model": {"type": "string"},
                "run_in_background": {"type": "boolean"},
                "name": {"type": "string"},
            },
            "required": ["prompt"],
        }

    @property
    def policy(self) -> ToolPolicy:
        return ToolPolicy(tool_name=self.name, category="side_effect", has_side_effects=True)

    def set_parent(self, parent: AgentRunner) -> None:
        self.parent = parent

    def execute(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        if is_sub_agent_context():
            return _error("nested_agent_blocked", "Fork 子 Agent 不能再启动 Agent")
        if self.parent is None or self.parent.tool_executor is None:
            return _error("agent_parent_missing", "Agent tool has no parent runner")
        prompt = str(arguments.get("prompt") or "").strip()
        if not prompt:
            return _error("missing_prompt", "prompt is required")

        subagent_type = str(arguments.get("subagent_type") or "").strip()
        definition = self.catalog.resolve(subagent_type)
        if definition is None:
            return _error("unknown_subagent_type", f"unknown subagent_type: {subagent_type}")

        background = bool(arguments.get("run_in_background") or definition.background or definition.is_fork())
        if background and not self.bg_enabled:
            return _error("background_disabled", "SubAgent background execution is disabled")

        child_session = ChatSession()
        if definition.is_fork():
            if is_fork_context(self.parent_session_messages()):
                return _error("nested_agent_blocked", "Fork 子 Agent 不能再启动 Agent")
            child_session.replace_messages(build_forked_messages(self.parent_session_messages(), prompt))
            prompt_for_run = ""
        else:
            prompt_for_run = prompt

        requested_model = str(arguments.get("model") or definition.model or "inherit").strip()
        runner = self._build_runner(
            definition,
            context.workspace_root,
            background=background,
            model=requested_model,
        )
        guarded_runner = _SubAgentRunner(runner)
        task_name = str(arguments.get("name") or arguments.get("description") or definition.name)
        if background:
            task_id = self.task_mgr.launch(guarded_runner, child_session, task_name, prompt_for_run)
            return ToolResult(self.name, True, output={"task_id": task_id, "status": "async_launched"})

        try:
            text = guarded_runner.run_to_completion(prompt_for_run, child_session)
        except Exception as exc:
            return _error("subagent_error", f"{exc.__class__.__name__}: {exc}")
        return ToolResult(self.name, True, output={"result": text})

    def parent_session_messages(self):
        return getattr(self.parent, "current_messages", []) if self.parent is not None else []

    def _build_runner(
        self,
        definition,
        workspace_root: Path,
        *,
        background: bool,
        model: str = "inherit",
    ) -> AgentRunner:
        parent_executor = self.parent.tool_executor
        all_names = parent_executor.registry.names()
        allowed = apply_agent_tool_filter(
            FilterParams(
                all=all_names,
                source=int(definition.source),
                background=background,
                allowed=definition.tools,
                disallowed=definition.disallowed_tools,
            )
        )
        permission_mode = PermissionMode.ALLOW if definition.dont_ask else definition.permission_mode
        pm = PermissionManager(
            mode=permission_mode,
            rule_store=parent_executor.permission_manager.rule_store,
            prompter=parent_executor.permission_manager.prompter,
        )
        child_executor = ToolExecutor(
            parent_executor.registry,
            workspace_root=workspace_root,
            default_timeout_seconds=parent_executor.context.default_timeout_seconds,
            max_output_chars=parent_executor.context.max_output_chars,
            permission_manager=pm,
        )
        max_iterations = definition.max_turns or self.parent.config.max_iterations
        provider = self.parent.provider
        if model and model != "inherit":
            parent_config = getattr(provider, "config", None)
            if parent_config is None:
                raise ValueError("SubAgent model override requires a configurable provider")
            provider = create_provider(replace(parent_config, model=model))
        return AgentRunner(
            provider,
            tool_executor=child_executor,
            config=AgentConfig(
                max_iterations=max_iterations,
                default_tool_timeout_seconds=child_executor.context.default_timeout_seconds,
                max_output_chars=child_executor.context.max_output_chars,
            ),
            context_config=self.parent.context_manager.config,
            skill_catalog=self.parent.skill_catalog,
            active_skills=None,
            allowed_tool_names=allowed,
            hook_engine=self.parent.hook_engine,
            system_prompt=definition.system_prompt,
        )


class _SubAgentRunner:
    def __init__(self, runner: AgentRunner) -> None:
        self.runner = runner

    def run_to_completion(self, *args, **kwargs) -> str:
        token = _SUB_AGENT_CONTEXT.set(True)
        try:
            return self.runner.run_to_completion(*args, **kwargs)
        finally:
            _SUB_AGENT_CONTEXT.reset(token)


def _error(error_type: str, message: str) -> ToolResult:
    return ToolResult("Agent", False, error_type=error_type, error_message=message)
