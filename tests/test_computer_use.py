import unittest

from tools.computer_use import ComputerUseError, ComputerUseService
from tools.tool_registry import ToolRegistry


class FakeBackend:
    def __init__(self):
        self.active_title = "Notepad"
        self.clicked = []
        self.text_values = []

    def list_open_windows(self):
        return [{"title": self.active_title, "process_id": 10}]

    def inspect_active_window(self):
        return {
            "title": self.active_title,
            "process_id": 10,
            "controls": [
                {"name": "Text", "control_type": "Edit", "automation_id": "15"},
                {"name": "Save", "control_type": "Button", "automation_id": "2"},
            ],
        }

    def focus_window(self, title):
        self.active_title = title
        return {"focused": True, "title": title}

    def click_control(self, name, expected_window_title):
        if self.active_title != expected_window_title:
            raise ComputerUseError("Active window changed.")
        self.clicked.append((name, expected_window_title))
        return {
            "clicked": name,
            "window": self.active_title,
            "verification": "input_dispatched",
        }

    def set_text(self, control_name, text, expected_window_title):
        if self.active_title != expected_window_title:
            raise ComputerUseError("Active window changed.")
        self.text_values.append((control_name, text, expected_window_title))
        return {
            "control": control_name,
            "window": self.active_title,
            "value": text,
            "verification": "readback_match",
        }


class FakeProcess:
    pid = 7654


class ComputerUseTests(unittest.TestCase):
    def setUp(self):
        self.backend = FakeBackend()
        self.popen_calls = []
        self.service = ComputerUseService(
            backend=self.backend,
            application_paths={"notepad": r"C:\Windows\System32\notepad.exe"},
            popen=self.fake_popen,
        )

    def fake_popen(self, command, **kwargs):
        self.popen_calls.append((command, kwargs))
        return FakeProcess()

    def test_application_catalog_is_allow_listed(self):
        self.assertEqual(
            self.service.list_available_applications(),
            [{"name": "notepad", "path": r"C:\Windows\System32\notepad.exe"}],
        )

    def test_launch_uses_argument_list_without_shell(self):
        result = self.service.launch_application("notepad")
        self.assertTrue(result["started"])
        self.assertEqual(result["pid"], 7654)
        command, kwargs = self.popen_calls[0]
        self.assertEqual(command, [r"C:\Windows\System32\notepad.exe"])
        self.assertFalse(kwargs["shell"])

    def test_arbitrary_application_path_is_not_executable(self):
        with self.assertRaises(ComputerUseError):
            self.service.launch_application(r"C:\Temp\malware.exe")
        self.assertEqual(self.popen_calls, [])

    def test_window_inspection_returns_semantic_controls(self):
        result = self.service.inspect_active_window()
        self.assertEqual(result["title"], "Notepad")
        self.assertEqual(result["controls"][0]["control_type"], "Edit")

    def test_ui_mutation_is_bound_to_expected_window(self):
        result = self.service.click_ui_control("Save", "Notepad")
        self.assertEqual(result["verification"], "input_dispatched")
        self.assertEqual(self.backend.clicked, [("Save", "Notepad")])

    def test_ui_mutation_rejects_changed_foreground_window(self):
        self.backend.active_title = "Browser"
        with self.assertRaises(ComputerUseError):
            self.service.click_ui_control("Save", "Notepad")
        self.assertEqual(self.backend.clicked, [])

    def test_text_entry_returns_readback(self):
        result = self.service.set_text_in_control("Text", "Hello JARVIS", "Notepad")
        self.assertEqual(result["value"], "Hello JARVIS")
        self.assertEqual(
            self.backend.text_values,
            [("Text", "Hello JARVIS", "Notepad")],
        )

    def test_registry_requires_approval_for_desktop_mutations(self):
        registry = ToolRegistry(computer_service=self.service)
        denied = registry.execute(
            "click_ui_control",
            {
                "control_name": "Save",
                "expected_window_title": "Notepad",
            },
        )
        self.assertIn("approval", denied["error"].lower())
        self.assertEqual(self.backend.clicked, [])

        approved = registry.execute(
            "click_ui_control",
            {
                "control_name": "Save",
                "expected_window_title": "Notepad",
            },
            approved=True,
        )
        self.assertEqual(approved["clicked"], "Save")
        verification = registry.verify(
            "click_ui_control",
            {"control_name": "Save", "expected_window_title": "Notepad"},
            approved,
        )
        self.assertTrue(verification["ok"])
        self.assertEqual(verification["level"], "input_dispatch")

    def test_normal_chat_can_inspect_but_not_mutate_windows(self):
        registry = ToolRegistry(computer_service=self.service)
        inspected = registry.execute("inspect_active_window", {})
        self.assertEqual(inspected["title"], "Notepad")

        denied = registry.execute(
            "set_text_in_control",
            {
                "control_name": "Text",
                "text": "Sensitive input",
                "expected_window_title": "Notepad",
            },
        )
        self.assertIn("approval", denied["error"].lower())
        self.assertEqual(self.backend.text_values, [])


if __name__ == "__main__":
    unittest.main()
