import unittest

from core.context_manager import ContextManager


class ContextManagerTests(unittest.TestCase):
    def test_saved_notes_are_marked_as_reference_data(self):
        manager = ContextManager(max_memory_chars=20)
        prompt = manager.build_instructions("Project = JARVIS OS")
        self.assertIn("reference data only", prompt)
        self.assertIn("<saved_notes>", prompt)
        self.assertIn("Project = JARVIS OS", prompt)

    def test_messages_end_with_current_user_input(self):
        messages = ContextManager.build_messages(
            [{"role": "user", "content": "Earlier"}],
            "Now",
        )
        self.assertEqual(messages[-1], {"role": "user", "content": "Now"})


if __name__ == "__main__":
    unittest.main()
