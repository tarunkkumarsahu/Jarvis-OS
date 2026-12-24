"""SQLite persistence for JARVIS tasks, dependencies, verification, and events."""
import json
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
from typing import Any
from uuid import uuid4

from tasks.models import TaskPlan, TaskStatus, StepStatus


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class TaskStore:
    def __init__(self, database_path: str | Path):
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self):
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    @contextmanager
    def _connection(self):
        """Commit or roll back a transaction, then always close the SQLite handle."""
        with closing(self._connect()) as connection:
            with connection:
                yield connection

    def _initialize(self):
        with self._connection() as connection:
            connection.execute(
                """CREATE TABLE IF NOT EXISTS tasks (
                    task_id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    goal TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    error TEXT
                )"""
            )
            connection.execute(
                """CREATE TABLE IF NOT EXISTS task_steps (
                    step_id TEXT PRIMARY KEY,
                    task_id TEXT NOT NULL REFERENCES tasks(task_id) ON DELETE CASCADE,
                    position INTEGER NOT NULL,
                    title TEXT NOT NULL,
                    tool_name TEXT NOT NULL,
                    arguments_json TEXT NOT NULL,
                    rationale TEXT NOT NULL,
                    status TEXT NOT NULL,
                    approved INTEGER NOT NULL DEFAULT 0,
                    result_json TEXT,
                    error TEXT,
                    depends_on_json TEXT NOT NULL DEFAULT '[]',
                    verification_json TEXT,
                    UNIQUE(task_id, position)
                )"""
            )
            columns = {
                row["name"]
                for row in connection.execute("PRAGMA table_info(task_steps)").fetchall()
            }
            if "depends_on_json" not in columns:
                connection.execute(
                    "ALTER TABLE task_steps ADD COLUMN depends_on_json "
                    "TEXT NOT NULL DEFAULT '[]'"
                )
            if "verification_json" not in columns:
                connection.execute(
                    "ALTER TABLE task_steps ADD COLUMN verification_json TEXT"
                )

            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_task_steps_task "
                "ON task_steps(task_id, position)"
            )
            connection.execute(
                """CREATE TABLE IF NOT EXISTS task_events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    task_id TEXT NOT NULL REFERENCES tasks(task_id) ON DELETE CASCADE,
                    step_id TEXT,
                    event_type TEXT NOT NULL,
                    message TEXT NOT NULL,
                    metadata_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL
                )"""
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_task_events_task "
                "ON task_events(task_id, event_id)"
            )

    def create(self, plan: TaskPlan) -> str:
        task_id = uuid4().hex[:12]
        timestamp = _now()
        with self._connection() as connection:
            connection.execute(
                "INSERT INTO tasks(task_id,title,goal,status,created_at,updated_at) "
                "VALUES(?,?,?,?,?,?)",
                (task_id, plan.title, plan.goal, TaskStatus.PLANNED.value,
                 timestamp, timestamp),
            )
            for position, step in enumerate(plan.steps, start=1):
                connection.execute(
                    """INSERT INTO task_steps(
                        step_id,task_id,position,title,tool_name,arguments_json,
                        rationale,status,depends_on_json
                    ) VALUES(?,?,?,?,?,?,?,?,?)""",
                    (f"{task_id}-{step.step_id}", task_id, position, step.title,
                     step.tool_name, json.dumps(step.arguments), step.rationale,
                     StepStatus.PENDING.value, json.dumps(step.depends_on)),
                )
            connection.execute(
                """INSERT INTO task_events(
                    task_id,event_type,message,metadata_json,created_at
                ) VALUES(?,?,?,?,?)""",
                (
                    task_id,
                    "task_created",
                    "Task plan saved.",
                    json.dumps({"step_count": len(plan.steps)}),
                    timestamp,
                ),
            )
        return task_id

    def get(self, task_id: str) -> dict[str, Any] | None:
        with self._connection() as connection:
            task = connection.execute(
                "SELECT * FROM tasks WHERE task_id = ?", (task_id,)
            ).fetchone()
            if task is None:
                return None
            steps = connection.execute(
                "SELECT * FROM task_steps WHERE task_id = ? ORDER BY position",
                (task_id,),
            ).fetchall()
            events = connection.execute(
                "SELECT * FROM task_events WHERE task_id = ? ORDER BY event_id",
                (task_id,),
            ).fetchall()

        result = dict(task)
        result["steps"] = []
        for row in steps:
            step = dict(row)
            step["step_key"] = f"step-{step['position']}"
            step["arguments"] = json.loads(step.pop("arguments_json"))
            step["depends_on"] = json.loads(step.pop("depends_on_json") or "[]")
            encoded_result = step.pop("result_json")
            step["result"] = (
                json.loads(encoded_result) if encoded_result is not None else None
            )
            encoded_verification = step.pop("verification_json")
            step["verification"] = (
                json.loads(encoded_verification)
                if encoded_verification is not None else None
            )
            step["approved"] = bool(step["approved"])
            result["steps"].append(step)

        result["events"] = []
        for row in events:
            event = dict(row)
            event["metadata"] = json.loads(event.pop("metadata_json") or "{}")
            result["events"].append(event)
        return result

    def list_recent(self, limit: int = 10) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 50))
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT task_id,title,goal,status,created_at,updated_at,error "
                "FROM tasks ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(row) for row in rows]

    def set_task_status(
        self,
        task_id: str,
        status: TaskStatus,
        error: str | None = None,
    ) -> None:
        with self._connection() as connection:
            connection.execute(
                "UPDATE tasks SET status=?, updated_at=?, error=? WHERE task_id=?",
                (status.value, _now(), error, task_id),
            )

    def set_step_status(
        self,
        step_id: str,
        status: StepStatus,
        result: Any = None,
        error: str | None = None,
        verification: dict[str, Any] | None = None,
    ) -> None:
        encoded_result = None if result is None else json.dumps(result, default=str)
        encoded_verification = (
            None if verification is None
            else json.dumps(verification, ensure_ascii=False, default=str)
        )
        with self._connection() as connection:
            connection.execute(
                """UPDATE task_steps
                   SET status=?, result_json=?, error=?, verification_json=?
                   WHERE step_id=?""",
                (status.value, encoded_result, error, encoded_verification, step_id),
            )

    def approve_step(self, step_id: str) -> None:
        with self._connection() as connection:
            connection.execute(
                "UPDATE task_steps SET approved=1 WHERE step_id=?", (step_id,)
            )

    def log_event(
        self,
        task_id: str,
        event_type: str,
        message: str,
        step_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        with self._connection() as connection:
            connection.execute(
                """INSERT INTO task_events(
                    task_id,step_id,event_type,message,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?)""",
                (
                    task_id,
                    step_id,
                    event_type,
                    message[:1000],
                    json.dumps(metadata or {}, ensure_ascii=False, default=str),
                    _now(),
                ),
            )

    def cancel(self, task_id: str) -> bool:
        timestamp = _now()
        with self._connection() as connection:
            cursor = connection.execute(
                """UPDATE tasks SET status=?, updated_at=?
                   WHERE task_id=? AND status IN (?,?)""",
                (TaskStatus.CANCELLED.value, timestamp, task_id,
                 TaskStatus.PLANNED.value, TaskStatus.AWAITING_APPROVAL.value),
            )
            if cursor.rowcount:
                connection.execute(
                    """INSERT INTO task_events(
                        task_id,event_type,message,metadata_json,created_at
                    ) VALUES(?,?,?,?,?)""",
                    (task_id, "task_cancelled", "Task cancelled by user.", "{}", timestamp),
                )
        return cursor.rowcount > 0
