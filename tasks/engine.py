"""Sequential task executor with dependencies, result binding, and verifiable steps."""
import re
from typing import Any

from tasks.models import StepStatus, TaskPlan, TaskStatus
from tasks.store import TaskStore


_REFERENCE_RE = re.compile(
    r"^(step-[1-8])\.result(?:\.([A-Za-z_][A-Za-z0-9_]*))*$"
)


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
            if (
                step["status"] != StepStatus.COMPLETED.value
                and policy == "approval_required"
                and not step["approved"]
            ):
                self.store.approve_step(step["step_id"])
                message = (
                    f"Approval recorded for step {step['position']}: "
                    f"{step['title']}. Run 'task run {task_id}' to continue."
                )
                self.store.log_event(
                    task_id,
                    "step_approved",
                    message,
                    step["step_id"],
                    {"tool": step["tool_name"]},
                )
                self.store.set_task_status(task_id, TaskStatus.PLANNED)
                return True, message
        return False, "No pending approval checkpoint was found."

    def cancel(self, task_id: str) -> bool:
        return self.store.cancel(task_id)

    @staticmethod
    def _resolve_reference(reference: str, results: dict[str, Any]) -> Any:
        if not isinstance(reference, str) or not _REFERENCE_RE.fullmatch(reference):
            raise ValueError(f"Invalid task result reference: {reference!r}")

        parts = reference.split(".")
        step_key = parts[0]
        if step_key not in results:
            raise ValueError(
                f"{step_key} has no completed result available for this step."
            )
        value = results[step_key]
        for key in parts[2:]:
            if not isinstance(value, dict) or key not in value:
                raise ValueError(
                    f"Result reference {reference!r} could not resolve field {key!r}."
                )
            value = value[key]
        return value

    @classmethod
    def _resolve_value(cls, value: Any, results: dict[str, Any]) -> Any:
        if isinstance(value, dict):
            if set(value) == {"$ref"}:
                return cls._resolve_reference(value["$ref"], results)
            return {
                key: cls._resolve_value(item, results)
                for key, item in value.items()
            }
        if isinstance(value, list):
            return [cls._resolve_value(item, results) for item in value]
        return value

    @classmethod
    def _resolve_arguments(
        cls,
        arguments: dict[str, Any],
        results: dict[str, Any],
    ) -> dict[str, Any]:
        resolved = cls._resolve_value(arguments, results)
        if not isinstance(resolved, dict):
            raise ValueError("Resolved step arguments must remain a JSON object.")
        return resolved

    def _fail(
        self,
        task_id: str,
        step: dict[str, Any],
        message: str,
        verification: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        self.store.set_step_status(
            step["step_id"],
            StepStatus.FAILED,
            error=message,
            verification=verification,
        )
        self.store.log_event(
            task_id,
            "step_failed",
            message,
            step["step_id"],
            {"tool": step["tool_name"], "verification": verification or {}},
        )
        self.store.set_task_status(task_id, TaskStatus.FAILED, error=message)
        self.store.log_event(task_id, "task_failed", message, step["step_id"])
        return {
            "ok": False,
            "message": f"Step {step['position']} failed: {message}",
            "task": self.store.get(task_id),
        }

    def run(self, task_id: str) -> dict[str, Any]:
        task = self.store.get(task_id)
        if task is None:
            return {"ok": False, "message": "I couldn't find that task."}
        if task["status"] == TaskStatus.COMPLETED.value:
            return {
                "ok": True,
                "message": "This task is already completed.",
                "task": task,
            }
        if task["status"] == TaskStatus.CANCELLED.value:
            return {"ok": False, "message": "This task was cancelled.", "task": task}
        if task["status"] == TaskStatus.AWAITING_APPROVAL.value:
            return {
                "ok": False,
                "message": "This task is waiting for approval. Approve the pending step first.",
                "task": task,
            }

        # A process can be interrupted after an external action but before its
        # result is persisted. Never silently replay such a non-idempotent step.
        interrupted = next(
            (
                step for step in task["steps"]
                if step["status"] == StepStatus.RUNNING.value
            ),
            None,
        )
        if interrupted is not None:
            return self._fail(
                task_id,
                interrupted,
                "The previous run was interrupted while this action was in progress. "
                "Its external outcome is unknown; inspect the desktop before retrying.",
                {"ok": False, "level": "interrupted", "message": "Outcome unknown."},
            )

        self.store.set_task_status(task_id, TaskStatus.RUNNING)
        self.store.log_event(task_id, "task_started", "Task execution started.")
        results_by_step: dict[str, Any] = {}

        for step in task["steps"]:
            if step["status"] == StepStatus.COMPLETED.value:
                results_by_step[step["step_key"]] = step["result"]
        
        for step in task["steps"]:
            if step["status"] == StepStatus.COMPLETED.value:
                continue

            policy = self.tool_registry.get_tool_policy(step["tool_name"])
            if policy == "blocked":
                return self._fail(
                    task_id, step,
                    f"Tool '{step['tool_name']}' is blocked by policy.",
                )

            missing_dependencies = [
                dependency for dependency in step.get("depends_on", [])
                if dependency not in results_by_step
            ]
            if missing_dependencies:
                return self._fail(
                    task_id,
                    step,
                    "Required earlier steps have no completed result: "
                    + ", ".join(missing_dependencies),
                )

            if policy == "approval_required" and not step["approved"]:
                message = (
                    f"Approval required before step {step['position']}: "
                    f"{step['title']}."
                )
                self.store.set_task_status(task_id, TaskStatus.AWAITING_APPROVAL)
                self.store.log_event(
                    task_id,
                    "approval_requested",
                    message,
                    step["step_id"],
                    {"tool": step["tool_name"], "arguments": step["arguments"]},
                )
                return {
                    "ok": True,
                    "message": message,
                    "task": self.store.get(task_id),
                }

            try:
                resolved_arguments = self._resolve_arguments(
                    step["arguments"], results_by_step
                )
            except ValueError as error:
                return self._fail(task_id, step, str(error))

            self.store.set_step_status(step["step_id"], StepStatus.RUNNING)
            self.store.log_event(
                task_id,
                "step_started",
                f"Executing step {step['position']}: {step['title']}.",
                step["step_id"],
                {
                    "tool": step["tool_name"],
                    "resolved_arguments": resolved_arguments,
                    "dependencies": step.get("depends_on", []),
                },
            )

            try:
                result = self.tool_registry.execute(
                    step["tool_name"],
                    resolved_arguments,
                    approved=step["approved"],
                )
            except Exception as error:
                return self._fail(task_id, step, f"Tool execution raised: {error}")

            if isinstance(result, dict) and "error" in result:
                return self._fail(task_id, step, str(result["error"]))

            try:
                verification = self.tool_registry.verify(
                    step["tool_name"], resolved_arguments, result
                )
            except Exception as error:
                verification = {
                    "ok": False,
                    "level": "verification_error",
                    "message": f"Verification raised: {error}",
                }

            if not isinstance(verification, dict) or not verification.get("ok"):
                message = (
                    verification.get("message", "Tool result did not pass verification.")
                    if isinstance(verification, dict)
                    else "Tool returned an invalid verification response."
                )
                return self._fail(task_id, step, message, verification)

            self.store.set_step_status(
                step["step_id"],
                StepStatus.COMPLETED,
                result=result,
                verification=verification,
            )
            results_by_step[step["step_key"]] = result
            self.store.log_event(
                task_id,
                "step_completed",
                f"Step {step['position']} returned successfully.",
                step["step_id"],
                {"verification": verification},
            )

        self.store.set_task_status(task_id, TaskStatus.COMPLETED)
        self.store.log_event(
            task_id,
            "task_completed",
            "All task steps completed.",
        )
        return {
            "ok": True,
            "message": "All task steps completed.",
            "task": self.store.get(task_id),
        }
