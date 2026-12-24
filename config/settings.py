"""Environment-backed settings for JARVIS OS.

Cloud fallback is deliberately opt-in. Local conversations stay on the
configured Ollama server unless the user enables cloud fallback.
"""
from dataclasses import dataclass
import os
from pathlib import Path


def _as_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    ai_provider: str
    ollama_model: str
    ollama_host: str
    openai_api_key: str
    openai_model: str
    enable_cloud_fallback: bool
    max_tool_rounds: int
    history_messages: int
    conversation_id: str
    database_path: Path

    @classmethod
    def from_env(cls) -> "Settings":
        provider = os.getenv("AI_PROVIDER", "ollama").strip().lower()
        if provider not in {"ollama", "openai", "auto"}:
            raise ValueError(
                "AI_PROVIDER must be one of: ollama, openai, auto."
            )

        project_root = Path(__file__).resolve().parents[1]
        database_path = Path(
            os.getenv("JARVIS_DB_PATH", "memory/data/conversations.db")
        )
        if not database_path.is_absolute():
            database_path = project_root / database_path

        return cls(
            ai_provider=provider,
            ollama_model=os.getenv("OLLAMA_MODEL", "qwen3:8b").strip(),
            ollama_host=os.getenv(
                "OLLAMA_HOST", "http://localhost:11434"
            ).strip(),
            openai_api_key=os.getenv("OPENAI_API_KEY", "").strip(),
            openai_model=os.getenv(
                "OPENAI_MODEL", os.getenv("AI_MODEL", "gpt-5.6")
            ).strip(),
            enable_cloud_fallback=_as_bool(
                os.getenv("ENABLE_CLOUD_FALLBACK"), False
            ),
            max_tool_rounds=max(
                1, min(10, int(os.getenv("JARVIS_MAX_TOOL_ROUNDS", "5")))
            ),
            history_messages=max(
                0, min(100, int(os.getenv("JARVIS_HISTORY_MESSAGES", "16")))
            ),
            conversation_id=os.getenv(
                "JARVIS_CONVERSATION_ID", "default"
            ).strip() or "default",
            database_path=database_path,
        )
