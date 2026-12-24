import json
import unittest

from tasks.models import TaskPlan, TaskValidationError


class TaskPlanTests(unittest.TestCase):
    def setUp(self):
        self.allowed_tools = {"list_files", "system_info", "current_time"}

    def test_parse_valid_plan(self):
        payload = {
            "title": "Inspect workspace",
            "goal": "Inspect the project files",
            "steps": [
                {
                    "title": "List project files",
                    "tool": "list_files",
                    "arguments": {"directory": "."},
                    "rationale": "Understand the project structure.",
                }
            ],
        }
        plan = TaskPlan.from_model_output(json.dumps(payload), self.allowed_tools)
        self.assertEqual(plan.title, "Inspect workspace")
        self.assertEqual(plan.steps[0].tool_name, "list_files")
        self.assertEqual(plan.steps[0].arguments, {"directory": "."})
        self.assertEqual(plan.steps[0].depends_on, [])

    def test_parse_fenced_json(self):
        fence = chr(96) * 3
        raw = (
            fence + "json\n"
            + '{"goal":"Check time","steps":[{"tool":"current_time","arguments":{}}]}'
            + "\n" + fence
        )
        plan = TaskPlan.from_model_output(raw, self.allowed_tools)
        self.assertEqual(plan.steps[0].tool_name, "current_time")

    def test_prior_result_reference_creates_dependency(self):
        payload = {
            "goal": "Use the first result in the second step",
            "steps": [
                {"tool": "system_info", "arguments": {}},
                {
                    "tool": "list_files",
                    "arguments": {
                        "directory": {"$ref": "step-1.result.machine"}
                    },
                },
            ],
        }
        plan = TaskPlan.from_model_output(json.dumps(payload), self.allowed_tools)
        self.assertEqual(plan.steps[1].depends_on, ["step-1"])

    def test_explicit_dependency_is_preserved(self):
        payload = {
            "goal": "Ordered operation",
            "steps": [
                {"tool": "system_info", "arguments": {}},
                {
                    "tool": "current_time",
                    "arguments": {},
                    "depends_on": ["step-1"],
                },
            ],
        }
        plan = TaskPlan.from_model_output(json.dumps(payload), self.allowed_tools)
        self.assertEqual(plan.steps[1].depends_on, ["step-1"])

    def test_reject_unknown_tool(self):
        raw = '{"goal":"Do anything","steps":[{"tool":"run_shell","arguments":{}}]}'
        with self.assertRaises(TaskValidationError):
            TaskPlan.from_model_output(raw, self.allowed_tools)

    def test_reject_empty_steps(self):
        raw = '{"goal":"Do something","steps":[]}'
        with self.assertRaises(TaskValidationError):
            TaskPlan.from_model_output(raw, self.allowed_tools)

    def test_reject_more_than_eight_steps(self):
        steps = [{"tool": "current_time", "arguments": {}} for _ in range(9)]
        raw = json.dumps({"goal": "Check repeatedly", "steps": steps})
        with self.assertRaises(TaskValidationError):
            TaskPlan.from_model_output(raw, self.allowed_tools)

    def test_reject_non_object_arguments(self):
        raw = (
            '{"goal":"Check files","steps":'
            '[{"tool":"list_files","arguments":"C:/"}]}'
        )
        with self.assertRaises(TaskValidationError):
            TaskPlan.from_model_output(raw, self.allowed_tools)

    def test_reject_forward_or_missing_reference(self):
        payload = {
            "goal": "Use a result that does not exist yet",
            "steps": [
                {
                    "tool": "list_files",
                    "arguments": {"directory": {"$ref": "step-2.result.path"}},
                }
            ],
        }
        with self.assertRaises(TaskValidationError):
            TaskPlan.from_model_output(json.dumps(payload), self.allowed_tools)

    def test_reject_malformed_reference(self):
        payload = {
            "goal": "Bad reference",
            "steps": [
                {"tool": "system_info", "arguments": {}},
                {
                    "tool": "list_files",
                    "arguments": {"directory": {"$ref": "step-1.arguments.path"}},
                },
            ],
        }
        with self.assertRaises(TaskValidationError):
            TaskPlan.from_model_output(json.dumps(payload), self.allowed_tools)


if __name__ == "__main__":
    unittest.main()
