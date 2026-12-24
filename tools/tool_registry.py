"""Registry of explicitly permitted, read-only JARVIS tools."""
import inspect
from pathlib import Path
from typing import Any

from tools.file_tools import FileTools
from tools.system_tools import SystemTools


class ToolRegistry:
    def __init__(self, workspace_root: Path | None = None):
        default_root = Path(__file__).resolve().parents[1]
        self.workspace_root = (workspace_root or default_root).resolve()
        self.tools = {
            "list_files": self.list_files,
            "system_info": self.system_info,
            "current_time": self.current_time,
        }

    def list_files(self, directory: str = "."):
        requested = Path(directory)
        target = (self.workspace_root / requested).resolve()
        try:
            target.relative_to(self.workspace_root)
        except ValueError:
            return {"error": "Path is outside the JARVIS workspace and is not allowed."}
        return FileTools.list_files(str(target))

    def system_info(self):
        return SystemTools.get_system_info()

    def current_time(self):
        return SystemTools.get_time()

    def execute(self, tool_name: str, arguments: dict[str, Any] | None = None):
        tool = self.tools.get(tool_name)
        if tool is None:
            return {"error": f"Unknown tool: {tool_name}"}

        arguments = arguments or {}
        if not isinstance(arguments, dict):
            return {"error": "Tool arguments must be a JSON object."}

        try:
            inspect.signature(tool).bind(**arguments)
            return tool(**arguments)
        except TypeError as error:
            return {"error": f"Invalid arguments for {tool_name}: {error}"}
        except Exception as error:
            return {"error": f"Tool execution failed: {error}"}

    def get_tool_definitions(self):
        return [
            {
                "type": "function",
                "function": {
                    "name": "list_files",
                    "description": (
                        "List files and directories inside the JARVIS workspace. "
                        "Absolute paths and paths outside the workspace are blocked."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "directory": {
                                "type": "string",
                                "description": "Workspace-relative directory; defaults to the workspace root.",
                            }
                        },
                        "required": [],
                        "additionalProperties": False,
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "system_info",
                    "description": "Get operating system and basic hardware information.",
                    "parameters": {
                        "type": "object",
                        "properties": {},
                        "required": [],
                        "additionalProperties": False,
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "current_time",
                    "description": "Get the computer's current local time.",
                    "parameters": {
                        "type": "object",
                        "properties": {},
                        "required": [],
                        "additionalProperties": False,
                    },
                },
            },
        ]

    def get_tool_names(self):
        return list(self.tools)
