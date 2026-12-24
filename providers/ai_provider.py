"""Provider contract used by the JARVIS intelligence layer."""
from abc import ABC, abstractmethod
from typing import Any, Callable


ToolExecutor = Callable[[str, dict[str, Any]], Any]


class AIProvider(ABC):
    name = "unknown"

    @abstractmethod
    def generate(
        self,
        messages: list[dict[str, str]],
        instructions: str,
        tools: list[dict[str, Any]] | None = None,
        executor: ToolExecutor | None = None,
        max_tool_rounds: int = 5,
    ) -> str:
        """Generate an assistant response, executing permitted tools as needed."""
        raise NotImplementedError
