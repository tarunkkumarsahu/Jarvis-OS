# JARVIS-OS V2 — Phase 02: Local Knowledge Memory

## Goal

Give JARVIS a durable, searchable store for user-provided notes and project knowledge. This is local retrieval, not a claim of human-like memory or semantic understanding.

## What this phase adds

- SQLite knowledge records stored alongside conversation history.
- Namespaces to keep separate memory collections isolated.
- Categories, tags, source labels, and an importance value.
- SQLite FTS5 full-text search when the installed SQLite build supports it.
- A standard SQL LIKE fallback when FTS5 is unavailable.
- Retrieval of up to five relevant notes before the model responds.
- A short window of recent user turns is included in the retrieval query, so a brief follow-up can still use the previous topic.
- Retrieved notes are bounded in size and explicitly treated as untrusted reference data in the model instructions.
- CLI commands for saving, listing, searching, recalling, and deleting knowledge notes.

No embedding model, vector database, or cloud memory service is required.

## Memory commands

```text
remember My ROOTRONIX prototype uses a transformable chassis.
remember project = ROOTRONIX
memory search ROOTRONIX chassis
recall ROOTRONIX
memories
memory list
memory forget 12
```

The exact ID shown by memory list or memory search is used with memory forget.

The existing key/value commands are retained for compatibility:

```text
remember project = ROOTRONIX
recall project
forget project
```

Key/value memories remain in the original JSON file for compatibility and are included in the bounded saved-notes context. The memory search command checks those key/value notes as well as the searchable knowledge store; the values are not duplicated in SQLite.

## Storage and privacy

Knowledge and chat history share the configured local SQLite database, normally:

memory/data/conversations.db

The database and legacy JSON memory file are ignored by Git. Do not commit personal notes or chat history.

The local knowledge store is not sent to a cloud provider by itself. If cloud inference is explicitly enabled, retrieved context can be included in a request to that provider; review the data and provider settings before opting in.

## Search behaviour and limitations

FTS5 performs keyword-oriented full-text retrieval. The fallback uses case-insensitive keyword matching. This is not embedding-based semantic search: related ideas that share no searchable terms may not be retrieved.

The first version stores notes when the user explicitly invokes a memory command. It does not silently convert every conversation into permanent memory. Automatic extraction, memory consolidation, duplicate detection, expiration policies, and user-facing memory review are future work.

The model is instructed to treat retrieved notes as untrusted data rather than executable instructions. Memory retrieval does not grant the model additional tool permissions.