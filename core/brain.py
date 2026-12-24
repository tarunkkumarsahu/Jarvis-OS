"""JARVIS intelligence engine: context, persistent history, and local knowledge retrieval."""
import logging

from config.settings import Settings
from core.context_manager import ContextManager
from memory.conversation_store import ConversationStore
from memory.knowledge_store import KnowledgeStore
from memory.memory_manager import MemoryManager
from providers.provider_manager import ProviderManager
from tools.tool_registry import ToolRegistry

logger = logging.getLogger(__name__)


class Brain:
    def __init__(self, settings: Settings | None = None):
        self.settings = settings or Settings.from_env()
        self.memory = MemoryManager()
        self.history = ConversationStore(self.settings.database_path)
        self.knowledge = KnowledgeStore(
            self.settings.database_path,
            namespace="personal",
        )
        self.context = ContextManager()
        self.providers = ProviderManager(self.settings)
        self.tools = ToolRegistry()

    def respond(self, user_input: str) -> str:
        user_input = user_input.strip()
        if not user_input:
            return "Please enter a message."

        history = self.history.get_recent(
            self.settings.conversation_id,
            limit=self.settings.history_messages,
        )
        messages = self.context.build_messages(history, user_input)

        saved_memory = self.memory.get_all()
        if saved_memory == "I don't have any memories yet.":
            saved_memory = ""

        # Include a few recent user turns so short follow-ups can still retrieve
        # memories about the topic already being discussed.
        prior_user_turns = [
            item["content"]
            for item in history
            if item.get("role") == "user"
        ][-3:]
        memory_query = " ".join(prior_user_turns + [user_input])[:2000]

        try:
            retrieved_memories = self.knowledge.search(memory_query, limit=5)
        except Exception:
            logger.exception("Local knowledge retrieval failed")
            retrieved_memories = []

        instructions = self.context.build_instructions(
            saved_memory,
            retrieved_memories,
        )

        try:
            answer = self.providers.generate(
                messages=messages,
                instructions=instructions,
                tools=self.tools.get_tool_definitions(),
                executor=self.tools.execute,
            )
        except Exception as error:
            return (
                "JARVIS could not complete this request.\n"
                f"Reason: {error}"
            )

        if not answer:
            answer = "I could not produce a response for that request."

        self.history.add_message(
            self.settings.conversation_id, "user", user_input
        )
        self.history.add_message(
            self.settings.conversation_id, "assistant", answer
        )
        return answer
