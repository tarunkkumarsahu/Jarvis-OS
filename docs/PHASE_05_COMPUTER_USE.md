# JARVIS-OS V2 — Phase 05: Computer Use and Verified Task Flow

## Goal

Move beyond a chat UI and isolated tool calls. This phase gives the task engine a controlled Windows desktop interface and lets later task steps consume structured results produced by earlier steps.

## Voice activation

The Assistant page includes an opt-in **Enable Hey JARVIS** toggle. When enabled, the microphone remains open for local wake-word detection. When the wake phrase is detected, JARVIS records one bounded command, transcribes it with the local faster-whisper adapter, and sends the transcript to the existing brain. Disabling the toggle stops the listener and releases the microphone. Audio frames are not written to disk or sent to a cloud transcription service.

Install voice dependencies with:

    pip install -r requirements-voice.txt

The first wake-word setup downloads the pre-trained Hey Jarvis model; the first Whisper model use may also download its model. Both are cached for subsequent offline use. The bundled wake-word detector currently supports the English phrase “Hey Jarvis”; speech commands are transcribed locally. The pre-trained openWakeWord models are distributed under CC BY-NC-SA 4.0, so replace or separately license the wake-word model before commercial distribution.

## Desktop tools

From the Assistant page, use the **Plan action** control to turn a natural-language request into a saved task. JARVIS shows the proposed steps and takes you to Task Center for review. Planning does not execute any step; sensitive steps wait for individual approval.

### Read-only inspection
- List supported applications detected from a fixed application catalog.
- List running process names and PIDs without exposing command lines or executable paths.
- List visible desktop windows and process IDs.
- Inspect the foreground window and its visible semantic UI controls.

### Approval-required actions
- Launch a detected application from the fixed application allow-list.
- Focus a visible window by exact title.
- Click one enabled semantic control by exact accessible name.
- Set text in one visible, enabled, non-password Edit control.

Computer-use actions do not accept arbitrary executable paths, shell commands, keyboard scripts, screen coordinates, or arbitrary file-system paths. UI mutations are tied to the exact foreground window title inspected by JARVIS. If focus changes before execution, the operation is rejected.

The semantic UI actions use Windows UI Automation through the optional pywinauto dependency.

Install it on Windows with:

    pip install -r requirements-computer.txt

App discovery and allow-listed application launch do not require pywinauto. Window inspection and semantic control interaction do.

The initial application allow-list includes common built-in Windows apps plus Edge, Chrome, and VS Code when detected on the machine. It is intentionally not a general-purpose executable launcher.

## Dependency-aware task plans

A task plan may declare that a later step depends on an earlier step:

    "depends_on": ["step-1"]

A later step may use a value returned by an earlier tool:

    {"$ref": "step-1.result.pid"}

Nested objects and arrays are supported. References may only target earlier steps and must follow the step-N.result form. The task parser automatically includes referenced steps in the dependency set and rejects missing, future, or malformed references.

TaskStore persists the dependency list, tool result, verification result, and an event history for every task. The Task Center displays step dependencies, verification level, and recent events.

## Verification and recovery

The task engine asks the tool registry to verify each successful tool result before marking its step complete.

Verification levels are deliberately explicit:
- state_readback: the active window title or edit-control value was read back.
- launch_acknowledgement: Windows accepted the process launch request; the resulting app window still needs inspection.
- input_dispatch: a click was dispatched, but the resulting application state was not independently confirmed.
- tool_acknowledgement: a read-only tool returned without an error.

A dispatched click is not described as proof that the intended business action succeeded. The Task Center displays verification level and event history.

If the process exits or crashes while a step is in running, a later attempt marks that step as interrupted and stops rather than replaying a potentially non-idempotent action automatically. The user must inspect the desktop before deciding how to recover.

## Permission model

Tool policy remains application-owned:
- read_only: available to normal model tool-calling and task plans.
- approval_required: available only after the user approves that exact task step.
- blocked: never executes.

The model cannot elevate permissions. Normal chat tool-calling can inspect apps/windows but cannot launch, focus, click, or type. Mutating actions are only available through the explicit task approval path.

## Current limitations

- This is Windows desktop automation, not a universal cross-platform controller.
- The UI automation dependency is optional and must be installed separately.
- Control matching uses exact accessible names; ambiguous matches are rejected.
- Click dispatch is not equivalent to verifying an application-level result.
- No arbitrary keyboard shortcuts, coordinate clicks, browser DOM automation, shell command tool, or file deletion.
- Wake-word listening is opt-in and uses the bundled English 'Hey Jarvis' model; microphone capture remains active only while the toggle is enabled.
- Tasks remain sequential and bounded to eight steps.
- No multi-agent delegation or background task queue yet.

The next engineering layer should add focused application adapters, richer UI Automation selectors, postcondition definitions per action, safe browser automation, and a local wake-word lifecycle.
