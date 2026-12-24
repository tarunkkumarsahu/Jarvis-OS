import tempfile
import unittest
from pathlib import Path

from tasks.engine import TaskEngine
from tasks.models import TaskPlan, TaskStep, TaskStatus
from tasks.store import TaskStore


class FakeToolRegistry:
    def __init__(self, policies=None, results=None):
        self.policies = policies or {}
        self.results = results or {}
        self.calls = []

    def get_tool_policy(self, tool_name):
        return self.policies.get(tool_name, "blocked")

    def execute(self, tool_name, arguments, *, approved=False):
        if self.get_tool_policy(tool_name) == "approval_required" and not approved:
            return {"error": "approval required"}
        self.calls.append((tool_name, arguments))
        return self.results.get(tool_name, {"tool": tool_name, "ok": True})


def make_plan(*tool_names):
    steps = [
        TaskStep(
            step_id=f"step-{index}",
            title=f"Run {tool_name}",
            tool_name=tool_name,
            arguments={},
            rationale="Test step",
        )
        for index, tool_name in enumerate(tool_names, start=1)
    ]
    return TaskPlan(goal="Test goal", title="Test task", steps=steps)


class TaskEngineTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        database = Path(self.temp_dir.name) / "jarvis.db"
        self.registry = FakeToolRegistry(
            policies={
                "read_tool": "read_only",
                "write_tool": "approval_required",
                "blocked_tool": "blocked",
            }
        )
        self.store = TaskStore(database)
        self.engine = TaskEngine(self.store, self.registry)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_task_and_step_state_persist_after_execution(self):
        task_id = self.engine.create(make_plan("read_tool"))
        outcome = self.engine.run(task_id)
        task = self.engine.get(task_id)

        self.assertTrue(outcome["ok"])
        self.assertEqual(task["status"], TaskStatus.COMPLETED.value)
        self.assertEqual(task["steps"][0]["status"], "completed")
        self.assertEqual(len(self.registry.calls), 1)

    def test_approval_gate_pauses_before_protected_tool(self):
        task_id = self.engine.create(make_plan("read_tool", "write_tool"))
        first = self.engine.run(task_id)
        task = self.engine.get(task_id)

        self.assertTrue(first["ok"])
        self.assertEqual(task["status"], TaskStatus.AWAITING_APPROVAL.value)
        self.assertEqual(task["steps"][0]["status"], "completed")
        self.assertEqual(task["steps"][1]["status"], "pending")
        self.assertEqual(len(self.registry.calls), 1)

        approved, message = self.engine.approve_next_step(task_id)
        self.assertTrue(approved)
        self.assertIn("Approval recorded", message)

        second = self.engine.run(task_id)
        final_task = self.engine.get(task_id)
        self.assertTrue(second["ok"])
        self.assertEqual(final_task["status"], TaskStatus.COMPLETED.value)
        self.assertEqual(len(self.registry.calls), 2)

    def test_blocked_tool_never_executes(self):
        task_id = self.engine.create(make_plan("blocked_tool"))
        outcome = self.engine.run(task_id)

        self.assertFalse(outcome["ok"])
        self.assertEqual(self.registry.calls, [])
        self.assertEqual(
            self.engine.get(task_id)["status"], TaskStatus.FAILED.value
        )

    def test_step_identifiers_are_unique_between_tasks(self):
        first_id = self.engine.create(make_plan("read_tool"))
        second_id = self.engine.create(make_plan("read_tool"))
        first_step = self.engine.get(first_id)["steps"][0]["step_id"]
        second_step = self.engine.get(second_id)["steps"][0]["step_id"]
        self.assertNotEqual(first_step, second_step)

    def test_unknown_task_is_reported(self):
        outcome = self.engine.run("missing-task")
        self.assertFalse(outcome["ok"])
        self.assertIn("couldn't find", outcome["message"])


if __name__ == "__main__":
    unittest.main()
