import unittest
from types import SimpleNamespace

from core.router import CommandRouter


class FakeKnowledge:
    def search(self, query, limit=10):
        return [
            {
                "id": 4,
                "category": "project",
                "content": "ROOTRONIX crop-row detection notes.",
                "tags": "robotics",
            }
        ]


class MemoryCommandTests(unittest.TestCase):
    def setUp(self):
        self.router = CommandRouter.__new__(CommandRouter)
        self.router.memory = SimpleNamespace(
            memory={"project": "ROOTRONIX", "semester": "third semester"}
        )
        self.router.brain = SimpleNamespace(knowledge=FakeKnowledge())

    def test_search_includes_knowledge_and_legacy_memories(self):
        result = self.router.search_memories("ROOTRONIX")
        self.assertIn("#4 [project]", result)
        self.assertIn("#legacy:project [legacy]", result)
        self.assertNotIn("semester", result)

    def test_empty_search_shows_usage(self):
        self.assertIn("memory search", self.router.search_memories(""))


if __name__ == "__main__":
    unittest.main()
