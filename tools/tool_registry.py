"""Registry of explicitly permitted JARVIS tools."""
import inspect
from typing import Any

from tools.file_tools import FileTools
from tools.system_tools import SystemTools


class ToolRegistry:
    def __init__(self):
        self.tools = {
            "list_files": self.list_files,
            "system_info": self.system_info,
            "current_time": self.current_time,
        }

    def list_files(self, directory: str = "."):
        return FileTools.list_files(directory)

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
                        "List files and directories in a directory. "
                        "Use a path relative to the JARVIS working directory."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "directory": {
                                "type": "string",
                                "description": "Directory path; defaults to the current directory.",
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
