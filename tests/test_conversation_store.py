import tempfile
import unittest
from pathlib import Path

from memory.conversation_store import ConversationStore


class ConversationStoreTests(unittest.TestCase):
    def test_messages_persist_and_return_in_order(self):
        with tempfile.TemporaryDirectory() as folder:
            store = ConversationStore(Path(folder) / "history.db")
            store.add_message("test", "user", "Hello")
            store.add_message("test", "assistant", "Hi")
            self.assertEqual(
                store.get_recent("test", limit=10),
                [
                    {"role": "user", "content": "Hello"},
                    {"role": "assistant", "content": "Hi"},
                ],
            )
            self.assertEqual(store.count("test"), 2)

    def test_history_is_isolated_by_conversation(self):
        with tempfile.TemporaryDirectory() as folder:
            store = ConversationStore(Path(folder) / "history.db")
            store.add_message("one", "user", "First")
            store.add_message("two", "user", "Second")
            self.assertEqual(
                store.get_recent("one"),
                [{"role": "user", "content": "First"}],
            )

    def test_invalid_role_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            store = ConversationStore(Path(folder) / "history.db")
            with self.assertRaises(ValueError):
                store.add_message("test", "system", "Not allowed")


if __name__ == "__main__":
    unittest.main()
