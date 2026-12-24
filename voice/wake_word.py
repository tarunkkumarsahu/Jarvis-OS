"""Opt-in local wake-word listener for the JARVIS desktop app."""
from __future__ import annotations

import queue
import threading

from PySide6.QtCore import QThread, Signal


class WakeWordWorker(QThread):
    """Listen locally for 'Hey Jarvis', then capture one spoken command.

    The microphone is active only while this worker is running. Audio frames
    are processed locally and are not written to disk or sent to a cloud API.
    """

    state_changed = Signal(str)
    transcript_ready = Signal(str)
    failed = Signal(str)

    def __init__(
        self,
        threshold: float = 0.60,
        command_seconds: int = 7,
        parent=None,
    ):
        super().__init__(parent)
        self.threshold = max(0.35, min(float(threshold), 0.95))
        self.command_seconds = max(3, min(int(command_seconds), 15))
        self._stop_event = threading.Event()

    def stop(self):
        self._stop_event.set()

    def run(self):
        try:
            import numpy as np
            import sounddevice as sd
            import openwakeword
            from openwakeword.model import Model
            from voice.local_voice import LocalVoiceManager
        except ImportError as error:
            self.failed.emit(
                "Wake-word dependencies are missing. Install with: "
                "pip install -r requirements-voice.txt "
                f"(detail: {error})"
            )
            return

        try:
            self.state_changed.emit(
                "Preparing the local 'Hey Jarvis' wake-word model…"
            )
            # First use downloads the model files once; subsequent use reads
            # the cached local files. No audio is uploaded.
            openwakeword.utils.download_models()
            model = Model(
                wakeword_models=["hey jarvis"],
                inference_framework="onnx",
                vad_threshold=0.0,
            )
            model_key = next(
                (
                    name for name in model.models
                    if "hey_jarvis" in name.lower().replace(" ", "_")
                ),
                None,
            )
            if model_key is None:
                raise RuntimeError("The Hey Jarvis model did not load correctly.")
        except Exception as error:
            self.failed.emit(f"Could not load the local wake-word model: {error}")
            return

        self.state_changed.emit("Microphone active • listening locally for Hey Jarvis")
        frame_size = 1280  # 80 ms at 16 kHz
        while not self._stop_event.is_set():
            audio_queue: queue.Queue = queue.Queue(maxsize=8)
            activated = False

            def audio_callback(indata, frames, time_info, status):
                if status:
                    self.state_changed.emit(f"Microphone status: {status}")
                if self._stop_event.is_set():
                    return
                try:
                    audio_queue.put_nowait(indata.copy())
                except queue.Full:
                    try:
                        audio_queue.get_nowait()
                    except queue.Empty:
                        pass
                    try:
                        audio_queue.put_nowait(indata.copy())
                    except queue.Full:
                        pass

            try:
                with sd.InputStream(
                    samplerate=16000,
                    channels=1,
                    dtype="int16",
                    blocksize=frame_size,
                    callback=audio_callback,
                ):
                    while not self._stop_event.is_set():
                        try:
                            frame = audio_queue.get(timeout=0.25)
                        except queue.Empty:
                            continue

                        scores = model.predict(
                            np.asarray(frame, dtype=np.int16).reshape(-1),
                            patience={model_key: 2},
                            threshold={model_key: self.threshold},
                            debounce_time=2.0,
                        )
                        score = float(scores.get(model_key, 0.0))
                        if score >= self.threshold:
                            activated = True
                            break
            except Exception as error:
                if not self._stop_event.is_set():
                    self.failed.emit(f"Microphone/wake-word stream failed: {error}")
                return

            if self._stop_event.is_set():
                break
            if not activated:
                continue

            self.state_changed.emit("Wake word detected • listening for your command")
            try:
                transcript = LocalVoiceManager().listen_once(
                    duration=self.command_seconds
                )
            except Exception as error:
                self.failed.emit(f"Local command transcription failed: {error}")
                return

            model.reset()
            if transcript:
                self.transcript_ready.emit(transcript)
            else:
                self.state_changed.emit(
                    "No clear command detected • listening for Hey Jarvis"
                )
            self._stop_event.wait(0.8)

        self.state_changed.emit("Wake-word listener stopped • microphone released")
