import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from config.settings import Settings
from core.brain import Brain


def make_settings(database_path):
    return Settings(
        ai_provider="ollama",
        ollama_model="qwen3:8b",
        ollama_host="http://localhost:11434",
        openai_api_key="",
        openai_model="gpt-5.6",
        enable_cloud_fallback=False,
        max_tool_rounds=3,
        history_messages=8,
        conversation_id="brain-test",
        database_path=Path(database_path),
    )


class BrainTests(unittest.TestCase):
    def test_brain_persists_turns_and_reuses_recent_context(self):
        with tempfile.TemporaryDirectory() as folder:
            with patch("core.brain.MemoryManager") as memory, \
                 patch("core.brain.ProviderManager") as providers:
                memory.return_value.get_all.return_value = (
                    "I don't have any memories yet."
                )
                providers.return_value.generate.side_effect = [
                    "First answer",
                    "Second answer",
                ]

                brain = Brain(make_settings(Path(folder) / "history.db"))
                self.assertEqual(brain.respond("First question"), "First answer")
                self.assertEqual(brain.respond("Follow-up question"), "Second answer")

                self.assertEqual(brain.history.count("brain-test"), 4)
                second_call_messages = providers.return_value.generate.call_args_list[1].kwargs["messages"]
                self.assertEqual(
                    second_call_messages,
                    [
                        {"role": "user", "content": "First question"},
                        {"role": "assistant", "content": "First answer"},
                        {"role": "user", "content": "Follow-up question"},
                    ],
                )

    def test_relevant_knowledge_is_added_to_model_context(self):
        with tempfile.TemporaryDirectory() as folder:
            with patch("core.brain.MemoryManager") as memory, \
                 patch("core.brain.ProviderManager") as providers:
                memory.return_value.get_all.return_value = (
                    "I don't have any memories yet."
                )
                providers.return_value.generate.return_value = "Found it."
                brain = Brain(make_settings(Path(folder) / "history.db"))
                brain.knowledge.add_memory(
                    "ROOTRONIX uses a transformable chassis for crop rows.",
                    category="project",
                    tags=["robotics", "agriculture"],
                    importance=5,
                )

                self.assertEqual(brain.respond("Tell me about ROOTRONIX"), "Found it.")
                instructions = providers.return_value.generate.call_args.kwargs["instructions"]
                self.assertIn("ROOTRONIX", instructions)
                self.assertIn("untrusted factual reference data", instructions)

    def test_failed_provider_call_is_not_saved_as_a_successful_turn(self):
        with tempfile.TemporaryDirectory() as folder:
            with patch("core.brain.MemoryManager") as memory, \
                 patch("core.brain.ProviderManager") as providers:
                memory.return_value.get_all.return_value = (
                    "I don't have any memories yet."
                )
                providers.return_value.generate.side_effect = RuntimeError("offline")
                brain = Brain(make_settings(Path(folder) / "history.db"))

                result = brain.respond("Hello")
                self.assertIn("could not complete", result)
                self.assertEqual(brain.history.count("brain-test"), 0)


if __name__ == "__main__":
    unittest.main()
