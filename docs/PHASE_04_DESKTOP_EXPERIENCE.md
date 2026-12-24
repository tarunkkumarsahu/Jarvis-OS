# JARVIS-OS V2 — Phase 04: Desktop Experience

## Goal

Make the desktop application the primary way to use JARVIS. The terminal loop is retained only as an explicit legacy/developer option.

## Launch

- Run `python main.py` to open the desktop application.
- On Windows, double-click `run_jarvis.bat` to launch through pythonw and hide the console window. The launcher prefers the repository's .venv.
- Run `python main.py --cli` only when deliberately using the legacy terminal interface.

The desktop application requires the existing PySide6 dependency from requirements.txt.

## Desktop sections

### Overview
Shows CPU, RAM, storage, optional NVIDIA GPU telemetry, provider configuration, and recent task state.

### Assistant
Connects to the existing Brain and provider manager. Recent conversation history is loaded from the local conversation database. Model calls run in a Qt worker thread so generation does not block the window. Ctrl+Enter sends the current message.

### Task Center
Creates model-generated plans, displays their steps and permission labels, and connects to the persistent task engine for run, approval, cancellation, and progress inspection.

### Memory
Searches and lists the local knowledge store and allows the user to add explicit memories.

### System
Shows provider/model configuration, database location, privacy behaviour, and optional local voice setup.

## Local voice

Voice is optional and isolated from the core desktop dependencies.

Install:

    pip install -r requirements-voice.txt

The microphone path uses sounddevice and faster-whisper for local speech recognition. It does not send recorded speech to Google or a cloud transcription endpoint. The first use of a named Whisper model may download and cache that model; after caching, transcription can run locally. The default model is `base` and can be changed with `JARVIS_WHISPER_MODEL`.

Speech output uses pyttsx3 locally. The UI allows voice replies to be toggled on or off.

## Logging

Desktop startup errors are written to:

    logs/jarvis-desktop.log

The logs directory is ignored by Git.

## Current boundaries

- The desktop chat is connected to the current Brain; this phase does not claim wake-word detection or always-on listening.
- Local voice capture is a push-to-talk recording with a bounded duration.
- Local Whisper inference defaults to CPU int8 for broad compatibility. GPU acceleration can be added after validating the supported CUDA runtime on the target Windows installation.
- The application is a desktop client for the existing brain and task engine; it does not grant new unrestricted system permissions.
- The previous dashboard module is retained as a legacy visual prototype and is not the primary entry point.

## Next work

Next improvements should focus on streaming responses, real-time task event updates, wake-word lifecycle and microphone device selection, configurable voice profiles, and a Qt integration test suite on Windows.
