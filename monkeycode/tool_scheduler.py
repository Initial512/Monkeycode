from __future__ import annotations

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import TYPE_CHECKING

from monkeycode.events import AgentConfig, AgentEvent, AgentMode, CancellationToken
from monkeycode.messages import ToolCall
from monkeycode.tools.base import ToolResult
from monkeycode.tools.executor import ToolExecutor

if TYPE_CHECKING:
    from monkeycode.hooks.engine import HookEngine


class ToolScheduler:
    def __init__(
        self,
        executor: ToolExecutor,
        config: AgentConfig | None = None,
        hook_engine: HookEngine | None = None,
    ) -> None:
        self.executor = executor
        self.config = config or AgentConfig()
        self.hook_engine = hook_engine
        self.results: list[tuple[ToolCall, ToolResult]] = []

    def run_tool_calls(
        self,
        tool_calls: list[ToolCall],
        *,
        mode: AgentMode,
        cancel_token: CancellationToken,
        iteration: int,
        turn_index: int = 0,
    ) -> Iterator[AgentEvent]:
        self.results = []
        ordered_results: dict[int, tuple[ToolCall, ToolResult]] = {}

        for batch in _split_batches(tool_calls, self.executor):
            if cancel_token.cancelled:
                yield AgentEvent(
                    type="cancelled",
                    turn_index=turn_index,
                    iteration=iteration,
                    stop_reason="cancelled",
                )
                break

            if len(batch) > 1 and all(_can_run_parallel(call, self.executor, mode) for _, call in batch):
                yield from self._run_parallel(batch, mode, cancel_token, iteration, turn_index, ordered_results)
            else:
                for original_index, tool_call in batch:
                    if cancel_token.cancelled:
                        yield AgentEvent(
                            type="cancelled",
                            turn_index=turn_index,
                            iteration=iteration,
                            stop_reason="cancelled",
                        )
                        break
                    yield from self._run_one(
                        original_index,
                        tool_call,
                        mode,
                        iteration,
                        turn_index,
                        ordered_results,
                    )

        self.results = [ordered_results[index] for index in sorted(ordered_results)]

    def _run_parallel(
        self,
        batch: list[tuple[int, ToolCall]],
        mode: AgentMode,
        cancel_token: CancellationToken,
        iteration: int,
        turn_index: int,
        ordered_results: dict[int, tuple[ToolCall, ToolResult]],
    ) -> Iterator[AgentEvent]:
        max_workers = max(1, self.config.max_parallel_tools)
        for _, tool_call in batch:
            yield AgentEvent(
                type="tool_call_started",
                turn_index=turn_index,
                iteration=iteration,
                tool_call=tool_call,
            )

        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            futures = {
                pool.submit(self._execute_or_reject, tool_call, mode, iteration, turn_index): (index, tool_call)
                for index, tool_call in batch
                if not cancel_token.cancelled
            }
            for future in as_completed(futures):
                index, tool_call = futures[future]
                result = future.result()
                ordered_results[index] = (tool_call, result)
                yield AgentEvent(
                    type="tool_result",
                    turn_index=turn_index,
                    iteration=iteration,
                    tool_call=tool_call,
                    tool_result=result,
                )

    def _run_one(
        self,
        original_index: int,
        tool_call: ToolCall,
        mode: AgentMode,
        iteration: int,
        turn_index: int,
        ordered_results: dict[int, tuple[ToolCall, ToolResult]],
    ) -> Iterator[AgentEvent]:
        yield AgentEvent(
            type="tool_call_started",
            turn_index=turn_index,
            iteration=iteration,
            tool_call=tool_call,
        )
        result = self._execute_or_reject(tool_call, mode, iteration, turn_index)
        ordered_results[original_index] = (tool_call, result)
        yield AgentEvent(
            type="tool_result",
            turn_index=turn_index,
            iteration=iteration,
            tool_call=tool_call,
            tool_result=result,
        )

    def _execute_or_reject(
        self,
        tool_call: ToolCall,
        mode: AgentMode,
        iteration: int,
        turn_index: int,
    ) -> ToolResult:
        if self.hook_engine is not None:
            decision = self.hook_engine.before_tool(
                tool_call,
                mode=mode,
                turn_index=turn_index,
                iteration=iteration,
            )
            if not decision.allowed:
                result = ToolResult(
                    tool_name=tool_call.name,
                    success=False,
                    error_type="hook_intercepted",
                    error_message=decision.reason or "tool call intercepted by hook",
                    metadata={"hook_rule": decision.rule_id},
                )
                self.hook_engine.after_tool(
                    "tool.error",
                    tool_call,
                    result,
                    mode=mode,
                    turn_index=turn_index,
                    iteration=iteration,
                )
                return result

        tool = self.executor.registry.get(tool_call.name)
        if tool is None:
            result = ToolResult(
                tool_name=tool_call.name,
                success=False,
                error_type="unknown_tool",
                error_message=f"unknown tool: {tool_call.name}",
            )
            self._dispatch_tool_result_hook(tool_call, result, mode, iteration, turn_index)
            return result
        if mode == AgentMode.PLAN and not self.executor.registry.policy(tool_call.name).allowed_in_plan_mode:
            result = ToolResult(
                tool_name=tool_call.name,
                success=False,
                error_type="tool_not_allowed_in_plan_mode",
                error_message=(
                    f"tool {tool_call.name} is not allowed in plan mode; "
                    "only read_file, find_files, and search_code are allowed"
                ),
            )
            self._dispatch_tool_result_hook(tool_call, result, mode, iteration, turn_index)
            return result
        result = self.executor.execute(tool_call)
        self._dispatch_tool_result_hook(tool_call, result, mode, iteration, turn_index)
        return result

    def _dispatch_tool_result_hook(
        self,
        tool_call: ToolCall,
        result: ToolResult,
        mode: AgentMode,
        iteration: int,
        turn_index: int,
    ) -> None:
        if self.hook_engine is None:
            return
        self.hook_engine.after_tool(
            "tool.after" if result.success else "tool.error",
            tool_call,
            result,
            mode=mode,
            turn_index=turn_index,
            iteration=iteration,
        )


def _split_batches(
    tool_calls: list[ToolCall],
    executor: ToolExecutor,
) -> list[list[tuple[int, ToolCall]]]:
    batches: list[list[tuple[int, ToolCall]]] = []
    current_read_batch: list[tuple[int, ToolCall]] = []
    for index, tool_call in enumerate(tool_calls):
        policy = executor.registry.policy(tool_call.name)
        if policy.can_run_parallel and not policy.has_side_effects:
            current_read_batch.append((index, tool_call))
            continue
        if current_read_batch:
            batches.append(current_read_batch)
            current_read_batch = []
        batches.append([(index, tool_call)])
    if current_read_batch:
        batches.append(current_read_batch)
    return batches


def _can_run_parallel(tool_call: ToolCall, executor: ToolExecutor, mode: AgentMode) -> bool:
    policy = executor.registry.policy(tool_call.name)
    if mode == AgentMode.PLAN and not policy.allowed_in_plan_mode:
        return False
    return policy.can_run_parallel and not policy.has_side_effects
