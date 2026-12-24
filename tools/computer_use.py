"""Guarded Windows computer-use tools.

The module exposes semantic UI Automation, not arbitrary shell or coordinate
automation. Mutating desktop actions are marked approval_required in ToolRegistry.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any


class ComputerUseError(RuntimeError):
    """Raised when a computer-use operation cannot be completed safely."""


APPLICATIONS = {
    "notepad": ("notepad.exe",),
    "calculator": ("calc.exe",),
    "file explorer": ("explorer.exe",),
    "paint": ("mspaint.exe",),
    "task manager": ("taskmgr.exe",),
    "edge": ("msedge.exe",),
    "chrome": ("chrome.exe",),
    "vscode": ("code.exe",),
}


class WindowsUIBackend:
    """Thin pywinauto UIA adapter, imported only when a UI action is requested."""

    @staticmethod
    def _desktop():
        if sys.platform != "win32":
            raise ComputerUseError("Windows UI Automation is available only on Windows.")
        try:
            from pywinauto import Desktop
        except ImportError as error:
            raise ComputerUseError(
                "Windows UI Automation is not installed. Run: "
                "pip install -r requirements-computer.txt"
            ) from error
        return Desktop(backend="uia")

    def list_open_windows(self) -> list[dict[str, Any]]:
        desktop = self._desktop()
        results = []
        for window in desktop.windows(visible_only=True):
            try:
                title = window.window_text().strip()
                if not title:
                    continue
                results.append({
                    "title": title[:250],
                    "process_id": int(window.process_id()),
                    "control_type": str(window.element_info.control_type),
                })
            except Exception:
                continue
        return results[:80]

    def _active_window(self):
        import ctypes

        handle = ctypes.windll.user32.GetForegroundWindow()
        if not handle:
            raise ComputerUseError("There is no active foreground window.")
        return self._desktop().window(handle=handle).wrapper_object()

    def inspect_active_window(self) -> dict[str, Any]:
        window = self._active_window()
        title = window.window_text().strip()
        controls = []
        try:
            descendants = window.descendants()
        except Exception as error:
            raise ComputerUseError(f"Could not inspect active window: {error}") from error

        for control in descendants[:120]:
            try:
                info = control.element_info
                name = (info.name or "").strip()
                control_type = str(info.control_type or "")
                automation_id = str(info.automation_id or "")
                if not name and not automation_id:
                    continue
                controls.append({
                    "name": name[:160],
                    "control_type": control_type[:40],
                    "automation_id": automation_id[:100],
                    "enabled": bool(control.is_enabled()),
                    "visible": bool(control.is_visible()),
                })
            except Exception:
                continue
        return {
            "title": title[:250],
            "process_id": int(window.process_id()),
            "controls": controls,
            "truncated": len(controls) >= 120,
        }

    def focus_window(self, title: str) -> dict[str, Any]:
        desktop = self._desktop()
        matches = [
            window for window in desktop.windows(visible_only=True)
            if window.window_text().strip() == title
        ]
        if len(matches) != 1:
            raise ComputerUseError(
                f"Expected one visible window titled {title!r}; found {len(matches)}."
            )
        matches[0].set_focus()
        active = self._active_window()
        active_title = active.window_text().strip()
        return {"focused": active_title == title, "title": active_title}

    def click_control(self, name: str, expected_window_title: str) -> dict[str, Any]:
        window = self._active_window()
        actual_title = window.window_text().strip()
        if actual_title != expected_window_title:
            raise ComputerUseError(
                f"Active window changed: expected {expected_window_title!r}, found {actual_title!r}."
            )
        matches = []
        clickable_types = {
            "Button", "Hyperlink", "MenuItem", "TabItem", "CheckBox",
            "RadioButton", "TreeItem", "ListItem",
        }
        for control in window.descendants():
            try:
                info = control.element_info
                if (
                    (info.name or "").strip() == name
                    and str(info.control_type or "") in clickable_types
                    and control.is_visible()
                    and control.is_enabled()
                ):
                    matches.append(control)
            except Exception:
                continue

        if len(matches) != 1:
            raise ComputerUseError(
                f"Expected one enabled clickable control named {name!r}; "
                f"found {len(matches)}. Inspect the active window first."
            )
        matches[0].click_input()
        return {
            "clicked": name,
            "window": window.window_text().strip(),
            "verification": "input_dispatched",
        }

    def set_text(self, control_name: str, text: str, expected_window_title: str) -> dict[str, Any]:
        window = self._active_window()
        actual_title = window.window_text().strip()
        if actual_title != expected_window_title:
            raise ComputerUseError(
                f"Active window changed: expected {expected_window_title!r}, found {actual_title!r}."
            )
        matches = []
        for control in window.descendants():
            try:
                info = control.element_info
                is_password = bool(getattr(info, "is_password", False))
                if (
                    (info.name or "").strip() == control_name
                    and str(info.control_type or "") == "Edit"
                    and control.is_visible()
                    and control.is_enabled()
                    and not is_password
                ):
                    matches.append(control)
            except Exception:
                continue

        if len(matches) != 1:
            raise ComputerUseError(
                f"Expected one enabled non-password edit control named "
                f"{control_name!r}; found {len(matches)}."
            )

        matches[0].set_edit_text(text)
        observed = matches[0].get_value()
        if observed != text:
            raise ComputerUseError("The edit control did not retain the requested text.")
        return {
            "control": control_name,
            "window": window.window_text().strip(),
            "value": observed,
            "verification": "readback_match",
        }


class ComputerUseService:
    def __init__(
        self,
        backend: Any | None = None,
        application_paths: dict[str, str] | None = None,
        popen=None,
    ):
        self.backend = backend
        self._popen = popen or subprocess.Popen
        self.application_paths = application_paths or self._discover_applications()

    @staticmethod
    def _candidate_paths(executable: str) -> list[Path]:
        candidates: list[Path] = []
        found = shutil.which(executable)
        if found:
            candidates.append(Path(found))

        if sys.platform == "win32":
            windows = Path(os.environ.get("WINDIR", r"C:\Windows"))
            candidates.append(windows / "System32" / executable)
            candidates.append(windows / executable)

            for env_key in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
                root_value = os.environ.get(env_key)
                if not root_value:
                    continue
                root = Path(root_value)
                if executable == "msedge.exe":
                    candidates.extend([
                        root / "Microsoft/Edge/Application/msedge.exe",
                    ])
                elif executable == "chrome.exe":
                    candidates.extend([
                        root / "Google/Chrome/Application/chrome.exe",
                    ])
                elif executable == "code.exe":
                    candidates.extend([
                        root / "Programs/Microsoft VS Code/Code.exe",
                    ])
        return candidates

    @classmethod
    def _discover_applications(cls) -> dict[str, str]:
        available = {}
        for name, executables in APPLICATIONS.items():
            for executable in executables:
                candidate = next(
                    (item for item in cls._candidate_paths(executable) if item.is_file()),
                    None,
                )
                if candidate is not None:
                    available[name] = str(candidate)
                    break
        return available

    def _backend(self):
        if self.backend is None:
            self.backend = WindowsUIBackend()
        return self.backend

    def list_available_applications(self) -> list[dict[str, str]]:
        return [
            {"name": name, "path": path}
            for name, path in sorted(self.application_paths.items())
        ]

    def list_running_processes(self, limit: int = 40) -> list[dict[str, Any]]:
        try:
            import psutil
        except ImportError as error:
            raise ComputerUseError("Install psutil to inspect running applications.") from error

        results = []
        for process in psutil.process_iter(["pid", "name"]):
            try:
                name = process.info.get("name") or ""
                if not name:
                    continue
                results.append({
                    "pid": int(process.info["pid"]),
                    "name": name[:120],
                })
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue
        results.sort(key=lambda item: item["name"].lower())
        return results[:max(1, min(int(limit), 100))]

    def list_open_windows(self) -> list[dict[str, Any]]:
        return self._backend().list_open_windows()

    def inspect_active_window(self) -> dict[str, Any]:
        return self._backend().inspect_active_window()

    def launch_application(self, application: str) -> dict[str, Any]:
        key = application.strip().lower()
        executable = self.application_paths.get(key)
        if not executable:
            available = ", ".join(sorted(self.application_paths)) or "none detected"
            raise ComputerUseError(
                f"Application {application!r} is not in the available app catalog. "
                f"Detected applications: {available}."
            )
        try:
            process = self._popen(
                [executable],
                shell=False,
                close_fds=True,
                creationflags=(
                    getattr(subprocess, "DETACHED_PROCESS", 0)
                    | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
                ) if sys.platform == "win32" else 0,
            )
        except OSError as error:
            raise ComputerUseError(f"Could not launch {key}: {error}") from error
        return {
            "application": key,
            "executable": executable,
            "pid": int(process.pid),
            "started": True,
        }

    def focus_window(self, title: str) -> dict[str, Any]:
        if not title.strip() or len(title) > 250:
            raise ComputerUseError("Provide an exact window title (1–250 characters).")
        return self._backend().focus_window(title.strip())

    def click_ui_control(
        self, control_name: str, expected_window_title: str
    ) -> dict[str, Any]:
        if not control_name.strip() or len(control_name) > 160:
            raise ComputerUseError("Provide an exact UI control name.")
        if not expected_window_title.strip() or len(expected_window_title) > 250:
            raise ComputerUseError("Provide the exact inspected window title.")
        return self._backend().click_control(
            control_name.strip(), expected_window_title.strip()
        )

    def set_text_in_control(
        self, control_name: str, text: str, expected_window_title: str
    ) -> dict[str, Any]:
        if not control_name.strip() or len(control_name) > 160:
            raise ComputerUseError("Provide the exact name of an edit control.")
        if not isinstance(text, str) or len(text) > 4000:
            raise ComputerUseError("Text must be at most 4,000 characters.")
        if not expected_window_title.strip() or len(expected_window_title) > 250:
            raise ComputerUseError("Provide the exact inspected window title.")
        return self._backend().set_text(
            control_name.strip(), text, expected_window_title.strip()
        )
