from __future__ import annotations

from monkeycode.events import AgentMode
from monkeycode.prompting import PromptBuilder, PromptContext


SYSTEM_PROMPT = PromptBuilder().build(
    PromptContext(
        workspace_root=".",
        cwd=".",
        mode=AgentMode.EXECUTE,
    )
).stable_system_text
