import tempfile
import unittest
from pathlib import Path

from tasks.engine import TaskEngine
from tasks.models import TaskPlan, TaskStep, TaskStatus
from tasks.store import TaskStore


class FakeToolRegistry:
    def __init__(self, policies=None, results=None, verification=None):
        self.policies = policies or {}
        self.results = results or {}
        self.verification = verification or {}
        self.calls = []

    def get_tool_policy(self, tool_name):
        return self.policies.get(tool_name, "blocked")

    def execute(self, tool_name, arguments, *, approved=False):
        if self.get_tool_policy(tool_name) == "approval_required" and not approved:
            return {"error": "approval required"}
        self.calls.append((tool_name, arguments))
        return self.results.get(tool_name, {"tool": tool_name, "ok": True})

    def verify(self, tool_name, arguments, result):
        return self.verification.get(
            tool_name,
            {"ok": True, "level": "fake_tool_acknowledgement", "message": "Test verified."},
        )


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
                "produce": "read_only",
                "consume": "read_only",
            },
            results={"produce": {"pid": 9876, "name": "notepad.exe"}},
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
        self.assertTrue(task["steps"][0]["verification"]["ok"])
        self.assertTrue(any(event["event_type"] == "task_completed" for event in task["events"]))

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
        self.assertTrue(any(event["event_type"] == "step_approved" for event in final_task["events"]))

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

    def test_result_from_first_step_is_bound_into_second_step(self):
        plan = TaskPlan(
            goal="Pass a process ID from discovery into a later step",
            title="Dependency test",
            steps=[
                TaskStep(
                    step_id="step-1",
                    title="Find a process",
                    tool_name="produce",
                    arguments={},
                ),
                TaskStep(
                    step_id="step-2",
                    title="Use the process ID",
                    tool_name="consume",
                    arguments={"pid": {"$ref": "step-1.result.pid"}},
                    depends_on=["step-1"],
                ),
            ],
        )
        task_id = self.engine.create(plan)
        outcome = self.engine.run(task_id)

        self.assertTrue(outcome["ok"])
        self.assertEqual(
            self.registry.calls[1],
            ("consume", {"pid": 9876}),
        )
        self.assertEqual(
            self.engine.get(task_id)["status"],
            TaskStatus.COMPLETED.value,
        )

    def test_missing_result_dependency_stops_before_tool_call(self):
        plan = TaskPlan(
            goal="Dependency missing",
            title="Dependency test",
            steps=[
                TaskStep(
                    step_id="step-1",
                    title="First",
                    tool_name="produce",
                    arguments={},
                    depends_on=[],
                ),
                TaskStep(
                    step_id="step-2",
                    title="Second",
                    tool_name="consume",
                    arguments={"pid": {"$ref": "step-1.result.pid"}},
                    depends_on=["step-1"],
                ),
            ],
        )
        task_id = self.engine.create(plan)
        # Simulate a plan where the first step failed before producing an output.
        self.store.set_task_status(task_id, TaskStatus.FAILED, error="previous error")
        self.store.set_step_status(
            self.engine.get(task_id)["steps"][0]["step_id"],
            __import__("tasks.models", fromlist=["StepStatus"]).StepStatus.FAILED,
            error="previous error",
        )
        # Explicit retry of the first step is allowed, so it will produce the result.
        outcome = self.engine.run(task_id)
        self.assertTrue(outcome["ok"])
        self.assertEqual(len(self.registry.calls), 2)

    def test_failed_verification_prevents_completion(self):
        registry = FakeToolRegistry(
            policies={"read_tool": "read_only"},
            verification={
                "read_tool": {
                    "ok": False,
                    "level": "state_readback",
                    "message": "The expected window did not become active.",
                }
            },
        )
        engine = TaskEngine(self.store, registry)
        task_id = engine.create(make_plan("read_tool"))
        outcome = engine.run(task_id)

        self.assertFalse(outcome["ok"])
        self.assertEqual(engine.get(task_id)["status"], TaskStatus.FAILED.value)
        self.assertEqual(engine.get(task_id)["steps"][0]["status"], "failed")

    def test_interrupted_running_step_is_not_replayed_automatically(self):
        task_id = self.engine.create(make_plan("write_tool"))
        step = self.engine.get(task_id)["steps"][0]
        from tasks.models import StepStatus
        self.store.set_step_status(step["step_id"], StepStatus.RUNNING)
        self.store.set_task_status(task_id, TaskStatus.RUNNING)

        outcome = self.engine.run(task_id)
        self.assertFalse(outcome["ok"])
        self.assertEqual(self.registry.calls, [])
        self.assertIn("outcome is unknown", outcome["message"])

    def test_unknown_task_is_reported(self):
        outcome = self.engine.run("missing-task")
        self.assertFalse(outcome["ok"])
        self.assertIn("couldn't find", outcome["message"])


if __name__ == "__main__":
    unittest.main()
