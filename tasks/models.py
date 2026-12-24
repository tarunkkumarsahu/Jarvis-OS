"""Validated models for bounded JARVIS plans with dependency references."""
from dataclasses import dataclass, field
from enum import Enum
import json
import re
from typing import Any


MAX_TASK_STEPS = 8
MAX_TEXT_LENGTH = 500
_REFERENCE_RE = re.compile(r"^(step-[1-8])\.result(?:\.([A-Za-z_][A-Za-z0-9_]*))*$")


class TaskValidationError(ValueError):
    """Raised when a proposed task plan is invalid or unsafe."""


class TaskStatus(str, Enum):
    PLANNED = "planned"
    RUNNING = "running"
    AWAITING_APPROVAL = "awaiting_approval"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class StepStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


def _collect_references(value: Any) -> set[str]:
    references: set[str] = set()
    if isinstance(value, dict):
        if set(value) == {"$ref"}:
            reference = value["$ref"]
            if not isinstance(reference, str) or not _REFERENCE_RE.fullmatch(reference):
                raise TaskValidationError(
                    f"Invalid result reference: {reference!r}. "
                    "Use step-N.result or step-N.result.field."
                )
            references.add(reference.split(".", 1)[0])
            return references
        for item in value.values():
            references.update(_collect_references(item))
    elif isinstance(value, list):
        for item in value:
            references.update(_collect_references(item))
    return references


@dataclass(frozen=True)
class TaskStep:
    step_id: str
    title: str
    tool_name: str
    arguments: dict[str, Any]
    rationale: str = ""
    depends_on: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(
        cls,
        payload: Any,
        index: int,
        allowed_tools: set[str],
        known_step_ids: set[str] | None = None,
    ) -> "TaskStep":
        known_step_ids = known_step_ids or set()
        if not isinstance(payload, dict):
            raise TaskValidationError(f"Step {index} must be a JSON object.")

        tool_name = payload.get("tool")
        if not isinstance(tool_name, str) or tool_name not in allowed_tools:
            raise TaskValidationError(
                f"Step {index} uses an unavailable tool: {tool_name!r}."
            )

        arguments = payload.get("arguments", {})
        if not isinstance(arguments, dict):
            raise TaskValidationError(f"Step {index} arguments must be a JSON object.")
        try:
            encoded_arguments = json.dumps(arguments)
        except (TypeError, ValueError) as error:
            raise TaskValidationError(
                f"Step {index} arguments are not valid JSON: {error}"
            ) from error
        if len(encoded_arguments) > 24000:
            raise TaskValidationError(f"Step {index} arguments are too large.")

        explicit_dependencies = payload.get("depends_on", [])
        if not isinstance(explicit_dependencies, list) or any(
            not isinstance(item, str) for item in explicit_dependencies
        ):
            raise TaskValidationError(
                f"Step {index} depends_on must be a list of step IDs."
            )

        references = _collect_references(arguments)
        dependencies = set(explicit_dependencies) | references
        unknown = dependencies - known_step_ids
        if unknown:
            raise TaskValidationError(
                f"Step {index} depends on a missing, future, or invalid step: "
                + ", ".join(sorted(unknown))
            )

        title = payload.get("title", f"Run {tool_name}")
        rationale = payload.get("rationale", "")
        if not isinstance(title, str) or not title.strip():
            raise TaskValidationError(f"Step {index} needs a title.")
        if not isinstance(rationale, str):
            raise TaskValidationError(f"Step {index} rationale must be text.")

        return cls(
            step_id=f"step-{index}",
            title=title.strip()[:MAX_TEXT_LENGTH],
            tool_name=tool_name,
            arguments=arguments,
            rationale=rationale.strip()[:MAX_TEXT_LENGTH],
            depends_on=sorted(dependencies),
        )


@dataclass(frozen=True)
class TaskPlan:
    goal: str
    steps: list[TaskStep]
    title: str = "Task plan"

    @classmethod
    def from_model_output(
        cls,
        raw_output: str,
        allowed_tools: set[str],
    ) -> "TaskPlan":
        if not isinstance(raw_output, str) or not raw_output.strip():
            raise TaskValidationError("The planner returned an empty response.")

        candidate = raw_output.strip()
        fence = chr(96) * 3
        if candidate.startswith(fence):
            lines = candidate.splitlines()
            if lines and lines[0].startswith(fence):
                lines = lines[1:]
            if lines and lines[-1].strip() == fence:
                lines = lines[:-1]
            candidate = "\n".join(lines).strip()
        try:
            payload = json.loads(candidate)
        except json.JSONDecodeError:
            start, end = candidate.find("{"), candidate.rfind("}")
            if start < 0 or end <= start:
                raise TaskValidationError(
                    "The planner did not return a valid JSON task plan."
                )
            try:
                payload = json.loads(candidate[start : end + 1])
            except json.JSONDecodeError as error:
                raise TaskValidationError(
                    f"The planner returned malformed JSON: {error.msg}."
                ) from error

        if not isinstance(payload, dict):
            raise TaskValidationError("The task plan must be a JSON object.")

        goal = payload.get("goal", "")
        title = payload.get("title", "Task plan")
        raw_steps = payload.get("steps")
        if not isinstance(goal, str) or not goal.strip():
            raise TaskValidationError("The task plan needs a goal.")
        if not isinstance(title, str) or not title.strip():
            raise TaskValidationError("The task plan needs a title.")
        if not isinstance(raw_steps, list) or not raw_steps:
            raise TaskValidationError(
                "The planner did not produce any actionable steps."
            )
        if len(raw_steps) > MAX_TASK_STEPS:
            raise TaskValidationError(
                f"A task may contain at most {MAX_TASK_STEPS} steps."
            )

        steps = []
        known_step_ids: set[str] = set()
        for index, item in enumerate(raw_steps, start=1):
            step = TaskStep.from_dict(
                item, index, allowed_tools, known_step_ids
            )
            steps.append(step)
            known_step_ids.add(step.step_id)

        return cls(
            goal=goal.strip()[:1000],
            title=title.strip()[:MAX_TEXT_LENGTH],
            steps=steps,
        )
