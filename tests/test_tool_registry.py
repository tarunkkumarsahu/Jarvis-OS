import tempfile
import unittest
from pathlib import Path

from tools.tool_registry import ToolRegistry


class ToolRegistryTests(unittest.TestCase):
    def test_unknown_tool_is_rejected(self):
        registry = ToolRegistry()
        result = registry.execute("delete_everything")
        self.assertIn("error", result)

    def test_file_listing_cannot_escape_workspace(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "workspace"
            root.mkdir()
            outside = Path(folder) / "outside"
            outside.mkdir()
            registry = ToolRegistry(workspace_root=root)
            result = registry.execute("list_files", {"directory": str(outside)})
            self.assertIn("error", result)

    def test_invalid_tool_arguments_are_reported(self):
        registry = ToolRegistry()
        result = registry.execute("current_time", {"unexpected": "value"})
        self.assertIn("error", result)


if __name__ == "__main__":
    unittest.main()
