from tools.system_tools import SystemTools
from memory.memory_manager import MemoryManager
from core.brain import Brain


class CommandRouter:
    def __init__(self):
        self.memory = MemoryManager()
        self.brain = Brain()

    def route(self, user_input):
        command = user_input.lower().strip()

        if command in {"hello", "hi", "hey"}:
            return self.greeting()

        if command in {"help", "commands"}:
            return self.help()

        if command in {"time", "what time is it", "current time"}:
            return self.current_time()

        if command in {"who are you", "what are you", "your name"}:
            return self.identity()

        if command in {"system", "system info", "system information"}:
            return self.system_info()

        if command in {"list files", "files", "show files"}:
            return self.list_files()

        if command in {"status", "provider status"}:
            return self.status()

        if command in {"memories", "memory list"}:
            return self.list_memories()

        if command.startswith("memory search "):
            return self.search_memories(user_input[14:].strip())

        if command.startswith("memory forget "):
            return self.forget_knowledge(user_input[14:].strip())

        if command.startswith("remember "):
            content = user_input[9:].strip()
            if not content:
                return "Use: remember your note, or remember key = value"
            if "=" in content:
                key, value = content.split("=", 1)
                key, value = key.strip(), value.strip()
                if not key or not value:
                    return "Both the memory key and value are required."
                return self.memory.remember(key, value)
            memory_id = self.brain.knowledge.add_memory(
                content,
                category="general",
                source="user",
                importance=3,
            )
            return f"I saved that as searchable memory #{memory_id}."

        if command.startswith("recall "):
            return self.recall_memory(user_input[7:].strip())

        if command.startswith("forget "):
            key = user_input[7:].strip()
            return self.memory.forget(key)

        return self.brain.respond(user_input)

    def greeting(self):
        return "Hello. I am JARVIS. How can I help you?"

    def help(self):
        return (
            "JARVIS commands:\n"
            "  hello / hi\n"
            "  time\n"
            "  system info\n"
            "  list files\n"
            "  status\n"
            "  remember your note\n"
            "  remember key = value\n"
            "  recall search terms\n"
            "  memories / memory list\n"
            "  memory search <terms>\n"
            "  memory forget <id>\n"
            "  forget key\n"
            "  help\n"
            "  exit\n\n"
            "You can also ask JARVIS questions in natural language."
        )

    def system_info(self):
        info = SystemTools.get_system_info()
        return (
            f"System: {info['system']}\n"
            f"Release: {info['release']}\n"
            f"Machine: {info['machine']}\n"
            f"Processor: {info['processor']}"
        )

    def current_time(self):
        return f"The current time is {SystemTools.get_time()}."

    def identity(self):
        return "I am JARVIS, your personal AI system."

    def list_files(self):
        return self.brain.tools.list_files()

    def status(self):
        info = self.brain.providers.status()
        active = info["last_used"] or "not used yet"
        fallback = "enabled" if info["cloud_fallback_enabled"] else "disabled"
        return (
            f"Configured provider: {info['configured']}\n"
            f"Last used provider: {active}\n"
            f"Local model: {info['local_model']}\n"
            f"Cloud model: {info['cloud_model']}\n"
            f"Cloud fallback: {fallback}"
        )

    @staticmethod
    def _format_memories(items):
        if not items:
            return "I couldn't find a matching saved memory."
        lines = []
        for item in items:
            tags = f" | tags: {item['tags']}" if item.get("tags") else ""
            lines.append(
                f"#{item['id']} [{item['category']}] {item['content']}{tags}"
            )
        return "\n".join(lines)

    def list_memories(self):
        legacy = self.memory.get_all()
        recent = self.brain.knowledge.list_recent(limit=25)
        parts = []
        if legacy != "I don't have any memories yet.":
            parts.append("Legacy key/value memories:\n" + legacy)
        if recent:
            parts.append(
                "Searchable knowledge memories:\n"
                + self._format_memories(recent)
            )
        return "\n\n".join(parts) or "I don't have any memories yet."

    def search_memories(self, query):
        if not query:
            return "Use: memory search <terms>"

        results = self.brain.knowledge.search(query, limit=10)
        query_terms = [
            token for token in query.lower().split()
            if len(token) >= 2
        ]
        for key, value in self.memory.memory.items():
            searchable = f"{key} {value}".lower()
            if any(term in searchable for term in query_terms):
                results.append({
                    "id": f"legacy:{key}",
                    "category": "legacy",
                    "content": f"{key}: {value}",
                    "tags": "key/value",
                    "importance": 3,
                })
        return self._format_memories(results)

    def recall_memory(self, query):
        exact = self.memory.recall(query)
        if exact != "I don't remember that yet.":
            return exact
        return self.search_memories(query)

    def forget_knowledge(self, memory_id):
        try:
            identifier = int(memory_id)
        except (TypeError, ValueError):
            return "Use: memory forget <numeric-id>"
        if self.brain.knowledge.delete(identifier):
            return f"Deleted searchable memory #{identifier}."
        return f"I couldn't find searchable memory #{identifier}."
