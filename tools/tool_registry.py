"""Registry of explicitly permitted JARVIS tools and their permission levels."""
import inspect
from pathlib import Path
from typing import Any

from tools.file_tools import FileTools
from tools.system_tools import SystemTools


class ToolRegistry:
    # Permission is defined by the application, never by a model-generated plan.
    # New tools must be explicitly classified before task execution can use them.
    TOOL_POLICIES = {
        "list_files": "read_only",
        "system_info": "read_only",
        "current_time": "read_only",
        "create_text_file": "approval_required",
    }

    def __init__(self, workspace_root: Path | None = None):
        default_root = Path(__file__).resolve().parents[1]
        self.workspace_root = (workspace_root or default_root).resolve()
        self.tools = {
            "list_files": self.list_files,
            "system_info": self.system_info,
            "current_time": self.current_time,
            "create_text_file": self.create_text_file,
        }

    def list_files(self, directory: str = "."):
        requested = Path(directory)
        target = (self.workspace_root / requested).resolve()
        try:
            target.relative_to(self.workspace_root)
        except ValueError:
            return {"error": "Path is outside the JARVIS workspace and is not allowed."}
        return FileTools.list_files(str(target))

    def create_text_file(self, path: str, content: str):
        """Create a new text artifact inside generated/; never overwrite."""
        if not isinstance(path, str) or not path.strip():
            return {"error": "A relative file path is required."}
        if not isinstance(content, str):
            return {"error": "File content must be text."}
        if len(content) > 20000:
            return {"error": "Generated file content is limited to 20,000 characters."}

        requested = Path(path)
        if requested.is_absolute() or ".." in requested.parts:
            return {"error": "Only safe relative paths inside generated/ are allowed."}
        if requested.suffix.lower() not in {".md", ".txt", ".json"}:
            return {"error": "Only .md, .txt, and .json files can be generated."}

        generated_candidate = self.workspace_root / "generated"
        generated_candidate.mkdir(parents=True, exist_ok=True)
        generated_root = generated_candidate.resolve()
        try:
            generated_root.relative_to(self.workspace_root)
        except ValueError:
            return {"error": "The generated/ directory must remain inside the JARVIS workspace."}
        target = (generated_root / requested).resolve()
        try:
            target.relative_to(generated_root)
        except ValueError:
            return {"error": "The target path escapes the generated/ directory."}
        if not target.parent.is_dir():
            return {"error": "The target subdirectory does not exist inside generated/."}

        try:
            with target.open("x", encoding="utf-8", newline="\n") as file:
                file.write(content)
        except FileExistsError:
            return {"error": "That file already exists; JARVIS will not overwrite it."}
        except OSError as error:
            return {"error": f"Could not create the file: {error}"}

        return {
            "created": str(target.relative_to(self.workspace_root)),
            "characters": len(content),
        }

    def system_info(self):
        return SystemTools.get_system_info()

    def current_time(self):
        return SystemTools.get_time()

    def execute(self, tool_name: str, arguments: dict[str, Any] | None = None, *, approved: bool = False):
        tool = self.tools.get(tool_name)
        if tool is None:
            return {"error": f"Unknown tool: {tool_name}"}
        policy = self.get_tool_policy(tool_name)
        if policy == "blocked":
            return {"error": f"Tool {tool_name} is blocked by policy."}
        if policy == "approval_required" and not approved:
            return {"error": f"Tool {tool_name} requires explicit user approval."}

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
                    "name": "create_text_file",
                    "description": (
                        "Create a new .md, .txt, or .json artifact under the JARVIS "
                        "workspace generated/ directory. Never overwrite an existing file. "
                        "This action requires explicit user approval."
                    ),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "path": {
                                "type": "string",
                                "description": "Relative path under generated/, including an allowed file extension.",
                            },
                            "content": {
                                "type": "string",
                                "description": "Text content to write; maximum 20,000 characters.",
                            },
                        },
                        "required": ["path", "content"],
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

    def get_tool_policy(self, tool_name: str) -> str:
        """Return a trusted policy label; unknown tools are blocked by default."""
        if tool_name not in self.tools:
            return "blocked"
        return self.TOOL_POLICIES.get(tool_name, "blocked")

    def get_task_tool_catalog(self):
        """Return only tools that the task planner is allowed to propose."""
        catalog = []
        for definition in self.get_tool_definitions():
            function = definition["function"]
            name = function["name"]
            policy = self.get_tool_policy(name)
            if policy == "blocked":
                continue
            catalog.append({
                "name": name,
                "description": function["description"],
                "parameters": function["parameters"],
                "permission": policy,
            })
        return catalog

    def get_task_tool_names(self):
        return {item["name"] for item in self.get_task_tool_catalog()}
