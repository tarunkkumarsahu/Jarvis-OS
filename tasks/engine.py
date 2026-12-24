"""Bounded sequential task runner with explicit permission checkpoints."""
from typing import Any

from tasks.models import StepStatus, TaskPlan, TaskStatus
from tasks.store import TaskStore


class TaskEngine:
    def __init__(self, store: TaskStore, tool_registry: Any):
        self.store = store
        self.tool_registry = tool_registry

    def create(self, plan: TaskPlan) -> str:
        return self.store.create(plan)

    def get(self, task_id: str):
        return self.store.get(task_id)

    def list_recent(self, limit: int = 10):
        return self.store.list_recent(limit)

    def approve_next_step(self, task_id: str) -> tuple[bool, str]:
        task = self.store.get(task_id)
        if task is None:
            return False, "I couldn't find that task."
        if task["status"] != TaskStatus.AWAITING_APPROVAL.value:
            return False, "This task is not waiting for an approval."

        for step in task["steps"]:
            policy = self.tool_registry.get_tool_policy(step["tool_name"])
            if policy == "approval_required" and not step["approved"]:
                self.store.approve_step(step["step_id"])
                self.store.set_task_status(task_id, TaskStatus.PLANNED)
                return True, (
                    f"Approval recorded for step {step['position']}: "
                    f"{step['title']}. Run 'task run {task_id}' to continue."
                )
        return False, "No pending approval checkpoint was found."

    def cancel(self, task_id: str) -> bool:
        return self.store.cancel(task_id)

    def run(self, task_id: str) -> dict[str, Any]:
        task = self.store.get(task_id)
        if task is None:
            return {"ok": False, "message": "I couldn't find that task."}
        if task["status"] == TaskStatus.COMPLETED.value:
            return {"ok": True, "message": "This task is already completed.", "task": task}
        if task["status"] == TaskStatus.CANCELLED.value:
            return {"ok": False, "message": "This task was cancelled.", "task": task}
        if task["status"] == TaskStatus.AWAITING_APPROVAL.value:
            return {
                "ok": False,
                "message": "This task is waiting for approval. Use task approve <id> first.",
                "task": task,
            }

        self.store.set_task_status(task_id, TaskStatus.RUNNING)
        for step in task["steps"]:
            if step["status"] == StepStatus.COMPLETED.value:
                continue

            policy = self.tool_registry.get_tool_policy(step["tool_name"])
            if policy == "blocked":
                error = f"Tool '{step['tool_name']}' is blocked by policy."
                self.store.set_step_status(
                    step["step_id"], StepStatus.FAILED, error=error
                )
                self.store.set_task_status(task_id, TaskStatus.FAILED, error=error)
                return {"ok": False, "message": error, "task": self.store.get(task_id)}

            if policy == "approval_required" and not step["approved"]:
                self.store.set_task_status(
                    task_id, TaskStatus.AWAITING_APPROVAL
                )
                return {
                    "ok": True,
                    "message": (
                        f"Approval required before step {step['position']}: "
                        f"{step['title']}."
                    ),
                    "task": self.store.get(task_id),
                }

            self.store.set_step_status(step["step_id"], StepStatus.RUNNING)
            result = self.tool_registry.execute(
                step["tool_name"], step["arguments"], approved=step["approved"]
            )
            if isinstance(result, dict) and "error" in result:
                error = str(result["error"])
                self.store.set_step_status(
                    step["step_id"], StepStatus.FAILED, error=error
                )
                self.store.set_task_status(task_id, TaskStatus.FAILED, error=error)
                return {
                    "ok": False,
                    "message": f"Step {step['position']} failed: {error}",
                    "task": self.store.get(task_id),
                }

            self.store.set_step_status(
                step["step_id"], StepStatus.COMPLETED, result=result
            )
            task = self.store.get(task_id)

        self.store.set_task_status(task_id, TaskStatus.COMPLETED)
        return {
            "ok": True,
            "message": "All task steps completed.",
            "task": self.store.get(task_id),
        }
