import tempfile
import unittest
from pathlib import Path

from memory.knowledge_store import KnowledgeStore


class KnowledgeStoreTests(unittest.TestCase):
    def test_search_returns_relevant_local_memories(self):
        with tempfile.TemporaryDirectory() as folder:
            store = KnowledgeStore(Path(folder) / "knowledge.db")
            store.add_memory(
                "ROOTRONIX uses crop row detection for field navigation.",
                category="project",
                tags=["robotics", "vision"],
                importance=5,
            )
            store.add_memory(
                "The DBMS practical includes SQL joins.",
                category="study",
                tags=["college"],
            )

            results = store.search("ROOTRONIX crop row", limit=5)
            self.assertTrue(results)
            self.assertIn("ROOTRONIX", results[0]["content"])
            self.assertEqual(results[0]["category"], "project")

    def test_search_isolated_by_namespace(self):
        with tempfile.TemporaryDirectory() as folder:
            database = Path(folder) / "knowledge.db"
            personal = KnowledgeStore(database, namespace="personal")
            team = KnowledgeStore(database, namespace="team")
            personal.add_memory("Private project note about a sensor.")
            team.add_memory("Shared project note about a sensor.")

            self.assertEqual(len(personal.search("sensor")), 1)
            self.assertEqual(len(team.search("sensor")), 1)
            self.assertIn("Private", personal.search("sensor")[0]["content"])
            self.assertIn("Shared", team.search("sensor")[0]["content"])

    def test_search_ignores_common_question_words(self):
        with tempfile.TemporaryDirectory() as folder:
            store = KnowledgeStore(Path(folder) / "knowledge.db")
            store.add_memory("ROOTRONIX is the agriculture robot project.")
            results = store.search("tell me about ROOTRONIX")
            self.assertEqual(len(results), 1)
            self.assertIn("ROOTRONIX", results[0]["content"])

    def test_like_fallback_works_without_fts(self):
        with tempfile.TemporaryDirectory() as folder:
            store = KnowledgeStore(Path(folder) / "knowledge.db")
            store._fts_enabled = False
            store.add_memory("Offline edge AI deployment notes.")
            results = store.search("edge deployment")
            self.assertEqual(len(results), 1)
            self.assertIn("Offline edge AI", results[0]["content"])

    def test_delete_removes_memory_from_search(self):
        with tempfile.TemporaryDirectory() as folder:
            store = KnowledgeStore(Path(folder) / "knowledge.db")
            memory_id = store.add_memory("Unique phrase for deletion testing.")
            self.assertTrue(store.delete(memory_id))
            self.assertEqual(store.search("deletion testing"), [])
            self.assertFalse(store.delete(memory_id))

    def test_empty_memory_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            store = KnowledgeStore(Path(folder) / "knowledge.db")
            with self.assertRaises(ValueError):
                store.add_memory("   ")


if __name__ == "__main__":
    unittest.main()
