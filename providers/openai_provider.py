"""OpenAI Responses API adapter with bounded function-calling rounds."""
import json
from typing import Any

from config.settings import Settings
from providers.ai_provider import AIProvider, ToolExecutor


def _as_text(value: Any) -> str:
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False, default=str)


class OpenAIProvider(AIProvider):
    name = "openai"

    def __init__(self, settings: Settings):
        if not settings.openai_api_key:
            raise RuntimeError("OPENAI_API_KEY is not configured.")
        from openai import OpenAI

        self.client = OpenAI(api_key=settings.openai_api_key)
        self.model = settings.openai_model

    @staticmethod
    def _responses_tools(
        tools: list[dict[str, Any]] | None
    ) -> list[dict[str, Any]]:
        converted = []
        for item in tools or []:
            function = item.get("function", {})
            converted.append({
                "type": "function",
                "name": function.get("name"),
                "description": function.get("description", ""),
                "parameters": function.get("parameters", {
                    "type": "object",
                    "properties": {},
                    "additionalProperties": False,
                }),
                "strict": False,
            })
        return converted

    def generate(
        self,
        messages: list[dict[str, str]],
        instructions: str,
        tools: list[dict[str, Any]] | None = None,
        executor: ToolExecutor | None = None,
        max_tool_rounds: int = 5,
    ) -> str:
        input_items: list[Any] = [
            {
                "role": item["role"],
                "content": item["content"],
            }
            for item in messages
            if item.get("role") in {"user", "assistant"}
        ]
        response_tools = self._responses_tools(tools)
        total_tool_calls = 0
        max_tool_calls = 12

        for round_index in range(max_tool_rounds + 1):
            response = self.client.responses.create(
                model=self.model,
                instructions=instructions,
                input=input_items,
                tools=response_tools,
            )
            calls = [
                item for item in response.output
                if getattr(item, "type", None) == "function_call"
            ]
            if not calls:
                return (response.output_text or "").strip()

            if round_index >= max_tool_rounds or executor is None:
                return (
                    "I reached the tool-execution limit or the tool executor "
                    "is unavailable. The task was stopped safely."
                )

            input_items.extend(response.output)
            for call in calls:
                total_tool_calls += 1
                if total_tool_calls > max_tool_calls:
                    return (
                        "I reached the maximum number of tool calls for this "
                        "request. The task was stopped safely."
                    )
                try:
                    arguments = json.loads(call.arguments or "{}")
                    if not isinstance(arguments, dict):
                        raise ValueError("Tool arguments must be a JSON object.")
                    result = executor(call.name, arguments)
                except Exception as exc:
                    result = {"error": str(exc)}

                input_items.append({
                    "type": "function_call_output",
                    "call_id": call.call_id,
                    "output": _as_text(result),
                })

        return "The request ended without a final response."
