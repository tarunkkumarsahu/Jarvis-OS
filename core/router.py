from tools.system_tools import SystemTools
from tools.file_tools import FileTools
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

        if command == "memories":
            return self.memory.get_all()

        if command.startswith("remember "):
            content = user_input[9:].strip()
            if "=" in content:
                key, value = content.split("=", 1)
                return self.memory.remember(key.strip(), value.strip())
            return "Use: remember key = value"

        if command.startswith("recall "):
            return self.memory.recall(user_input[7:].strip())

        if command.startswith("forget "):
            return self.memory.forget(user_input[7:].strip())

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
            "  remember key = value\n"
            "  recall key\n"
            "  memories\n"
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
        return FileTools.list_files()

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
