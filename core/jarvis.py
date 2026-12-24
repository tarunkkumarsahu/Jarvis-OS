from .router import CommandRouter


class Jarvis:
    def __init__(self):
        self.name = "JARVIS"
        self.version = "0.2.0"
        self.router = CommandRouter()

    def start(self):
        print("=" * 58)
        print("                    J A R V I S")
        print("=" * 58)
        print(f"Version : {self.version}")
        print("Status  : ONLINE")
        try:
            status = self.router.brain.providers.status()
            print(f"Provider: {status['configured']}")
            print(f"Local   : {status['local_model']}")
            print(
                "Cloud fallback: "
                + ("ENABLED" if status["cloud_fallback_enabled"] else "DISABLED")
            )
        except Exception:
            pass
        print("Type 'help' for commands.")
        print("Type 'exit' to shutdown.\n")

        while True:
            try:
                user_input = input("You: ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\nJARVIS: Shutting down.")
                break

            if not user_input:
                continue

            if user_input.lower() in {"exit", "quit", "shutdown"}:
                print("JARVIS: Shutting down. Good night.")
                break

            response = self.process(user_input)
            print(f"JARVIS: {response}\n")

    def process(self, user_input):
        response = self.router.route(user_input)
        if response is not None:
            return response
        return "I don't understand that command yet. Type 'help' for available commands."
