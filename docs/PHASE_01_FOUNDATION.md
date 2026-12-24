# JARVIS-OS V2 — Phase 01: Intelligence Foundation

## Scope

This branch upgrades the early-alpha core without changing the default `main` branch.

### Implemented in this phase

- Environment-backed settings with validation for the selected AI provider.
- Local-first provider manager using Ollama as the default.
- Optional OpenAI Responses API provider.
- Explicit cloud fallback: disabled by default; it only activates when `ENABLE_CLOUD_FALLBACK=true` and an API key is present.
- Bounded iterative tool-calling loops for both provider adapters.
- SQLite conversation history, separated by conversation ID.
- Context assembly that combines recent conversation turns with saved key/value notes.
- Tool argument validation and workspace-confined file listing.
- Unit tests for conversation persistence, context assembly, provider fallback policy, and tool permissions.

### Current tool permissions

The first foundation milestone intentionally exposes only read-only tools:

- `list_files`: list the JARVIS workspace; paths outside the workspace are blocked.
- `system_info`: read basic OS and machine information.
- `current_time`: read local system time.

No shell execution, file modification, browser automation, messaging, or destructive operations are exposed in this milestone.

## Setup on Windows

1. Install Python 3.10 or newer.
2. Install Ollama and make sure the Ollama service is running.
3. Open PowerShell in the project directory:

```powershell
git checkout feature/v2-intelligence-foundation
git pull origin feature/v2-intelligence-foundation
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
ollama pull qwen3:8b
python main.py
```

If PowerShell blocks environment activation, use the Python executable inside `.venv\Scripts\python.exe` directly or adjust the local execution policy according to your organization's rules.

## Cloud provider configuration

Local inference is the default. To use OpenAI directly, set `AI_PROVIDER=openai` and add an API key to `.env`.

To keep Ollama as primary and explicitly permit cloud fallback after a local-provider error, set:

```dotenv
AI_PROVIDER=ollama
ENABLE_CLOUD_FALLBACK=true
OPENAI_API_KEY=your_key
```

When fallback is disabled, JARVIS does not send conversation content to OpenAI.

## Run tests

The unit tests use Python's standard library and do not require a running Ollama server or an API key:

```powershell
python -m unittest discover -s tests -v
```

## Known limitations

Phase 01 is a stronger conversational core, not the finished autonomous operating system. It does not yet include task planning/decomposition, agent workers, semantic memory, wake-word/streaming voice, desktop control, or proactive background jobs. Those capabilities are subsequent milestones and must be built with explicit permission checks and observable verification.
