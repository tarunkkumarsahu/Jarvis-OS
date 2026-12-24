"""Registry of explicitly permitted JARVIS tools and their permission levels."""
import inspect
from pathlib import Path
from typing import Any

from tools.computer_use import ComputerUseService
from tools.file_tools import FileTools
from tools.system_tools import SystemTools


class ToolRegistry:
    # Permissions are application-owned. Model output cannot elevate privileges.
    TOOL_POLICIES = {
        "list_files": "read_only",
        "system_info": "read_only",
        "current_time": "read_only",
        "list_available_applications": "read_only",
        "list_running_processes": "read_only",
        "list_open_windows": "read_only",
        "inspect_active_window": "read_only",
        "create_text_file": "approval_required",
        "launch_application": "approval_required",
        "focus_window": "approval_required",
        "click_ui_control": "approval_required",
        "set_text_in_control": "approval_required",
    }

    def __init__(
        self,
        workspace_root: Path | None = None,
        computer_service: ComputerUseService | None = None,
    ):
        default_root = Path(__file__).resolve().parents[1]
        self.workspace_root = (workspace_root or default_root).resolve()
        self.computer = computer_service or ComputerUseService()
        self.tools = {
            "list_files": self.list_files,
            "system_info": self.system_info,
            "current_time": self.current_time,
            "create_text_file": self.create_text_file,
            "list_available_applications": self.list_available_applications,
            "list_running_processes": self.list_running_processes,
            "list_open_windows": self.list_open_windows,
            "inspect_active_window": self.inspect_active_window,
            "launch_application": self.launch_application,
            "focus_window": self.focus_window,
            "click_ui_control": self.click_ui_control,
            "set_text_in_control": self.set_text_in_control,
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

    def list_available_applications(self):
        return self.computer.list_available_applications()

    def list_running_processes(self, limit: int = 40):
        return self.computer.list_running_processes(limit=limit)

    def list_open_windows(self):
        return self.computer.list_open_windows()

    def inspect_active_window(self):
        return self.computer.inspect_active_window()

    def launch_application(self, application: str):
        return self.computer.launch_application(application)

    def focus_window(self, title: str):
        return self.computer.focus_window(title)

    def click_ui_control(self, control_name: str, expected_window_title: str):
        return self.computer.click_ui_control(control_name, expected_window_title)

    def set_text_in_control(
        self, control_name: str, text: str, expected_window_title: str
    ):
        return self.computer.set_text_in_control(
            control_name, text, expected_window_title
        )

    def execute(
        self,
        tool_name: str,
        arguments: dict[str, Any] | None = None,
        *,
        approved: bool = False,
    ):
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
            result = tool(**arguments)
            return result
        except TypeError as error:
            return {"error": f"Invalid arguments for {tool_name}: {error}"}
        except Exception as error:
            return {"error": f"Tool execution failed: {error}"}

    def verify(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        result: Any,
    ) -> dict[str, Any]:
        """Report the strength of verification without overstating action success."""
        if isinstance(result, dict) and "error" in result:
            return {
                "ok": False,
                "level": "failed",
                "message": str(result["error"]),
            }

        if tool_name == "focus_window":
            try:
                active = self.computer.inspect_active_window()
                title = active.get("title", "")
                expected = arguments.get("title", "")
                matched = title == expected
                return {
                    "ok": matched,
                    "level": "state_readback",
                    "message": (
                        f"Active window is {title!r}."
                        if matched else f"Expected {expected!r}, active window is {title!r}."
                    ),
                }
            except Exception as error:
                return {"ok": False, "level": "state_readback", "message": str(error)}

        if tool_name == "set_text_in_control":
            matched = (
                isinstance(result, dict)
                and result.get("value") == arguments.get("text")
                and result.get("verification") == "readback_match"
            )
            return {
                "ok": matched,
                "level": "state_readback",
                "message": (
                    "The edit control returned the requested text."
                    if matched else "Text read-back did not match the requested value."
                ),
            }

        if tool_name == "launch_application":
            return {
                "ok": isinstance(result, dict) and bool(result.get("started")),
                "level": "launch_acknowledgement",
                "message": (
                    "Windows accepted the application launch request; "
                    "the application window should be checked separately."
                ),
            }

        if tool_name == "click_ui_control":
            return {
                "ok": isinstance(result, dict) and result.get("verification") == "input_dispatched",
                "level": "input_dispatch",
                "message": (
                    "The click input was dispatched. The resulting application "
                    "state was not independently verified."
                ),
            }

        return {
            "ok": True,
            "level": "tool_acknowledgement",
            "message": "The registered tool returned without an error.",
        }

    def get_tool_definitions(self):
        no_args = {
            "type": "object",
            "properties": {},
            "required": [],
            "additionalProperties": False,
        }

        def definition(name, description, properties, required=None):
            return {
                "type": "function",
                "function": {
                    "name": name,
                    "description": description,
                    "parameters": {
                        "type": "object",
                        "properties": properties,
                        "required": required or [],
                        "additionalProperties": False,
                    },
                },
            }

        return [
            definition(
                "list_files",
                "List files and directories inside the JARVIS workspace. "
                "Absolute paths and paths outside the workspace are blocked.",
                {"directory": {"type": "string", "description": "Workspace-relative directory."}},
            ),
            definition(
                "system_info",
                "Get operating system, CPU, architecture, and NVIDIA GPU information (name, VRAM, temperature, and utilization when available).",
                {},
            ),
            definition(
                "current_time",
                "Get the computer's current local time.",
                {},
            ),
            definition(
                "create_text_file",
                "Create a new .md, .txt, or .json artifact under generated/. "
                "Never overwrite an existing file. Requires user approval.",
                {
                    "path": {"type": "string", "description": "Relative path inside generated/."},
                    "content": {"type": "string", "description": "Text content, max 20,000 characters."},
                },
                ["path", "content"],
            ),
            definition(
                "list_available_applications",
                "List the safe, supported desktop application catalog detected on this computer.",
                {},
            ),
            definition(
                "list_running_processes",
                "List running process names and PIDs. Does not expose command lines or file paths.",
                {"limit": {"type": "integer", "minimum": 1, "maximum": 100}},
            ),
            definition(
                "list_open_windows",
                "List visible desktop windows and their process IDs using Windows UI Automation.",
                {},
            ),
            definition(
                "inspect_active_window",
                "Inspect the foreground window and its visible semantic UI controls. "
                "Use this before attempting a UI interaction.",
                {},
            ),
            definition(
                "launch_application",
                "Launch one application from the detected allow-list. No shell commands or arbitrary paths. Requires approval.",
                {
                    "application": {
                        "type": "string",
                        "enum": sorted(self.computer.application_paths.keys()),
                    }
                },
                ["application"],
            ),
            definition(
                "focus_window",
                "Focus a visible window by exact title. Requires approval.",
                {"title": {"type": "string", "maxLength": 250}},
                ["title"],
            ),
            definition(
                "click_ui_control",
                "Click exactly one visible enabled semantic UI control by exact accessible name, "
                "only when the foreground window title still matches expected_window_title. "
                "Requires approval. Inspect the active window first.",
                {
                    "control_name": {"type": "string", "maxLength": 160},
                    "expected_window_title": {"type": "string", "maxLength": 250},
                },
                ["control_name", "expected_window_title"],
            ),
            definition(
                "set_text_in_control",
                "Set text in exactly one visible, enabled, non-password Edit control only when the "
                "foreground window title still matches expected_window_title. Requires approval. "
                "Inspect the active window first.",
                {
                    "control_name": {"type": "string", "maxLength": 160},
                    "text": {"type": "string", "maxLength": 4000},
                    "expected_window_title": {"type": "string", "maxLength": 250},
                },
                ["control_name", "text", "expected_window_title"],
            ),
        ]

    def get_tool_names(self):
        return list(self.tools)

    def get_tool_policy(self, tool_name: str) -> str:
        if tool_name not in self.tools:
            return "blocked"
        return self.TOOL_POLICIES.get(tool_name, "blocked")

    def get_task_tool_catalog(self):
        catalog = []
        for definition_item in self.get_tool_definitions():
            function = definition_item["function"]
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
