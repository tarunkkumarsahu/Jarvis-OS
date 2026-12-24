import tempfile
import unittest
from pathlib import Path

from tools.tool_registry import ToolRegistry


class TaskToolPermissionTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.workspace = Path(self.temp_dir.name)
        self.registry = ToolRegistry(self.workspace)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_file_creation_requires_explicit_approval(self):
        result = self.registry.execute(
            "create_text_file",
            {"path": "brief.md", "content": "# Draft"},
        )
        target = self.workspace / "generated" / "brief.md"
        self.assertIn("approval", result["error"].lower())
        self.assertFalse(target.exists())

    def test_approved_creation_is_confined_and_does_not_overwrite(self):
        arguments = {"path": "brief.md", "content": "# First version"}
        result = self.registry.execute(
            "create_text_file", arguments, approved=True
        )
        target = self.workspace / "generated" / "brief.md"
        self.assertEqual(Path(result["created"]).as_posix(), "generated/brief.md")
        self.assertEqual(target.read_text(encoding="utf-8"), "# First version")

        second = self.registry.execute(
            "create_text_file",
            {"path": "brief.md", "content": "# Replacement"},
            approved=True,
        )
        self.assertIn("already exists", second["error"])
        self.assertEqual(target.read_text(encoding="utf-8"), "# First version")

    def test_path_traversal_is_rejected(self):
        result = self.registry.execute(
            "create_text_file",
            {"path": "../outside.md", "content": "No"},
            approved=True,
        )
        self.assertIn("relative paths", result["error"])

    def test_disallowed_extension_is_rejected(self):
        result = self.registry.execute(
            "create_text_file",
            {"path": "script.py", "content": "print('no')"},
            approved=True,
        )
        self.assertIn("Only .md", result["error"])


if __name__ == "__main__":
    unittest.main()
