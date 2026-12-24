"""Ollama adapter with bounded, iterative tool calling."""
import importlib
import json
from typing import Any

from config.settings import Settings
from providers.ai_provider import AIProvider, ToolExecutor


def _as_text(value: Any) -> str:
    if isinstance(value, str):
        return value
    try:
        return json.dumps(value, ensure_ascii=False, default=str)
    except TypeError:
        return str(value)


class OllamaProvider(AIProvider):
    name = "ollama"

    def __init__(self, settings: Settings):
        self.model = settings.ollama_model
        ollama = importlib.import_module("ollama")
        self.client = ollama.Client(host=settings.ollama_host)

    def generate(
        self,
        messages: list[dict[str, str]],
        instructions: str,
        tools: list[dict[str, Any]] | None = None,
        executor: ToolExecutor | None = None,
        max_tool_rounds: int = 5,
    ) -> str:
        conversation: list[Any] = [
            {"role": "system", "content": instructions},
            *[dict(item) for item in messages],
        ]
        tool_definitions = tools or []
        total_tool_calls = 0
        max_tool_calls = 12

        for round_index in range(max_tool_rounds + 1):
            response = self.client.chat(
                model=self.model,
                messages=conversation,
                tools=tool_definitions,
                stream=False,
            )
            assistant_message = response.message
            tool_calls = getattr(assistant_message, "tool_calls", None) or []

            if not tool_calls:
                return (getattr(assistant_message, "content", "") or "").strip()

            if round_index >= max_tool_rounds or executor is None:
                return (
                    "I reached the tool-execution limit or the tool executor "
                    "is unavailable. The task was stopped safely."
                )

            if hasattr(assistant_message, "model_dump"):
                conversation.append(
                    assistant_message.model_dump(exclude_none=True)
                )
            else:
                conversation.append(assistant_message)

            for call in tool_calls:
                total_tool_calls += 1
                if total_tool_calls > max_tool_calls:
                    return (
                        "I reached the maximum number of tool calls for this "
                        "request. The task was stopped safely."
                    )

                function = getattr(call, "function", None)
                tool_name = getattr(function, "name", None)
                arguments = getattr(function, "arguments", {}) or {}
                if not tool_name:
                    continue
                if not isinstance(arguments, dict):
                    try:
                        arguments = json.loads(arguments)
                    except (TypeError, json.JSONDecodeError):
                        arguments = {}

                result = executor(tool_name, arguments)
                conversation.append({
                    "role": "tool",
                    "tool_name": tool_name,
                    "content": _as_text(result),
                })

        return "The request ended without a final response."
