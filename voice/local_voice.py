"""Optional local speech input and output adapters for the desktop app.

Speech recognition uses faster-whisper locally. No Google or cloud speech API is
called. The first model use may download the selected model; later runs can use
the cached model without network access.
"""
from __future__ import annotations

import os
from pathlib import Path


class VoiceDependencyError(RuntimeError):
    """Raised when optional local voice packages or a model are unavailable."""


class LocalVoiceManager:
    def __init__(self, model_name: str | None = None):
        self.model_name = (
            model_name
            or os.getenv("JARVIS_WHISPER_MODEL", "base")
        ).strip()

    def listen_once(self, duration: int = 6) -> str:
        try:
            import sounddevice as sd
            import numpy as np
            from faster_whisper import WhisperModel
        except ImportError as error:
            raise VoiceDependencyError(
                "Local voice input is not installed. Run: "
                "pip install -r requirements-voice.txt"
            ) from error

        if duration < 2 or duration > 20:
            raise ValueError("Recording duration must be between 2 and 20 seconds.")

        model_path = Path(self.model_name).expanduser()
        model_ref = str(model_path) if model_path.exists() else self.model_name

        try:
            recording = sd.rec(
                int(duration * 16000),
                samplerate=16000,
                channels=1,
                dtype="float32",
            )
            sd.wait()
        except Exception as error:
            raise RuntimeError(
                f"Microphone recording failed. Check Windows microphone access: {error}"
            ) from error

        audio = np.asarray(recording, dtype=np.float32).reshape(-1)
        if audio.size == 0 or float(np.max(np.abs(audio))) < 0.002:
            return ""

        try:
            model = WhisperModel(
                model_ref,
                device="cpu",
                compute_type="int8",
            )
            segments, _ = model.transcribe(
                audio,
                vad_filter=True,
                beam_size=3,
            )
            return " ".join(segment.text.strip() for segment in segments).strip()
        except Exception as error:
            raise RuntimeError(
                f"Local speech recognition failed: {error}"
            ) from error

    @staticmethod
    def speak(text: str) -> None:
        if not text or not text.strip():
            return
        try:
            import pyttsx3
        except ImportError as error:
            raise VoiceDependencyError(
                "Local voice output is not installed. Run: "
                "pip install -r requirements-voice.txt"
            ) from error

        engine = pyttsx3.init()
        engine.setProperty("rate", 178)
        engine.setProperty("volume", 0.95)
        engine.say(text)
        engine.runAndWait()
