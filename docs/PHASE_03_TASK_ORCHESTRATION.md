# JARVIS-OS V2 — Phase 03: Task Orchestration

## Goal

Introduce a persistent, observable task lifecycle between model reasoning and tool execution. JARVIS can turn a user goal into a structured plan, validate that plan against a trusted tool catalog, store it, and execute it step by step.

This phase is a bounded task runner, not an unrestricted autonomous agent or background worker system.

## What this phase adds

- Model-generated JSON plans, validated before they are stored.
- A maximum of eight steps per task.
- A SQLite task store that shares the configured local JARVIS database.
- Separate task and step states, including planned, running, awaiting approval, completed, failed, and cancelled.
- Sequential execution through the existing allow-listed tool registry.
- Completed steps are skipped when a paused task is resumed.
- Tool permissions are assigned by application code, never by model output.
- Unknown or blocked tools are rejected.
- Approval checkpoints for tools classified as approval_required.
- A restricted text-artifact tool that can create new .md, .txt, and .json files only inside generated/.
- Existing files cannot be overwritten by the generated-file tool.
- Task status, recent task listing, and cancellation commands. Cancellation is available while a task is planned or paused for approval.

## Task commands

    task plan Inspect the JARVIS workspace and list its files.
    task status <task-id>
    task run <task-id>
    tasks
    task cancel <task-id>

A file-generation plan can be requested, for example:

    task plan Create a file named project-notes.md containing a short project overview.

Review the returned plan before executing it. If the plan includes create_text_file, JARVIS pauses at that step:

    task run <task-id>
    task approve <task-id>
    task run <task-id>

Approval is recorded against the pending step. The tool refuses execution without that recorded approval.

## Permission model

The model proposes a plan but cannot assign itself permissions.

| Policy | Behaviour |
|---|---|
| read_only | Can run when the user starts the task |
| approval_required | Pauses until the user explicitly approves the pending step |
| blocked | Never executes |

The currently registered read-only tools are list_files, system_info, and current_time.

The currently registered approval-required tool is create_text_file. It can create a new .md, .txt, or .json file within the JARVIS workspace generated/ folder. It rejects absolute paths, parent-directory traversal, unsupported extensions, oversized content, and attempts to overwrite an existing file. The same tool is denied when called from ordinary model tool-calling without a task approval.

The generated/ directory is a workspace output area. Review files before using them elsewhere.

## Execution and recovery behaviour

Tasks run synchronously, one step at a time, with a maximum of eight planned steps. Task and step state is persisted in SQLite. If a task pauses for approval, completed steps remain completed and are skipped when the task is resumed.

A failed step marks the task failed and stops the run. Running a failed task again is an explicit retry; the failed step may execute again. This phase does not yet provide background workers, distributed queues, automatic retries, dependency graphs, rollback, or exactly-once execution. Avoid adding non-idempotent tools until those guarantees are designed.

## Security and privacy

Task plans and execution state are stored locally in the configured JARVIS SQLite database. The planner uses the active provider configuration, so cloud planning is possible only if the user has explicitly enabled cloud inference. The task runner itself does not grant shell access, unrestricted filesystem access, browser access, or arbitrary network access.

Tool descriptions and permissions are application-owned. Model output is treated as untrusted input and validated before persistence. The task planner does not execute a plan; execution requires a separate user command.

## Current limitations and next steps

- No background or parallel workers.
- No agent delegation or agent-to-agent messages.
- No arbitrary terminal or command execution.
- No general file editing or deletion.
- No dynamic data binding between one step's result and a later step's arguments.
- No automatic verification strategy beyond checking whether a registered tool returned an error.
- Approval is step-specific, not a blanket permission for all future task actions.

The next engineering layer should add typed step inputs/outputs, explicit dependencies, stronger postcondition verification, structured event logs, and a worker queue only after the synchronous lifecycle is stable.
