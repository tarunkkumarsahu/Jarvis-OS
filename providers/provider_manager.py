"""Select an AI provider and apply an explicit, privacy-aware fallback policy."""
import logging
from typing import Any

from config.settings import Settings
from providers.ollama_provider import OllamaProvider
from providers.openai_provider import OpenAIProvider

logger = logging.getLogger(__name__)


class ProviderUnavailableError(RuntimeError):
    """Raised when no configured provider can complete a request."""


class ProviderManager:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._instances: dict[str, Any] = {}
        self.last_provider: str | None = None
        self.last_error: str | None = None

    def _get(self, name: str):
        if name not in self._instances:
            if name == "ollama":
                self._instances[name] = OllamaProvider(self.settings)
            elif name == "openai":
                self._instances[name] = OpenAIProvider(self.settings)
            else:
                raise ValueError(f"Unsupported provider: {name}")
        return self._instances[name]

    def _candidates(self) -> list[str]:
        if self.settings.ai_provider == "openai":
            return ["openai"]

        candidates = ["ollama"]
        cloud_is_allowed = (
            self.settings.enable_cloud_fallback
            and bool(self.settings.openai_api_key)
        )
        if cloud_is_allowed:
            candidates.append("openai")
        return candidates

    def generate(
        self,
        messages: list[dict[str, str]],
        instructions: str,
        tools: list[dict[str, Any]] | None = None,
        executor=None,
    ) -> str:
        errors: list[str] = []
        for provider_name in self._candidates():
            try:
                provider = self._get(provider_name)
                result = provider.generate(
                    messages=messages,
                    instructions=instructions,
                    tools=tools,
                    executor=executor,
                    max_tool_rounds=self.settings.max_tool_rounds,
                )
                self.last_provider = provider_name
                self.last_error = None
                return result
            except Exception as exc:
                self.last_error = f"{provider_name}: {exc}"
                errors.append(self.last_error)
                logger.exception("JARVIS provider %s failed", provider_name)

        detail = " | ".join(errors) or "No provider is configured."
        if (
            self.settings.ai_provider != "openai"
            and not self.settings.enable_cloud_fallback
        ):
            detail += (
                " Cloud fallback is disabled. Start Ollama or explicitly "
                "enable ENABLE_CLOUD_FALLBACK=true in .env."
            )
        elif (
            self.settings.ai_provider != "openai"
            and self.settings.enable_cloud_fallback
            and not self.settings.openai_api_key
        ):
            detail += " Cloud fallback needs OPENAI_API_KEY in .env."
        raise ProviderUnavailableError(detail)

    def status(self) -> dict[str, str | bool | None]:
        return {
            "configured": self.settings.ai_provider,
            "last_used": self.last_provider,
            "cloud_fallback_enabled": self.settings.enable_cloud_fallback,
            "local_model": self.settings.ollama_model,
            "cloud_model": self.settings.openai_model,
        }
