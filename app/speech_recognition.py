from __future__ import annotations

import queue
import threading

import numpy as np
from PySide6.QtCore import QObject, Signal


class SpeechRecognizer(QObject):
    """Offline Whisper transcription on a dedicated worker thread."""

    transcription_ready = Signal(str)
    error_occurred = Signal(str)

    def __init__(self, model_size: str = "base", parent: QObject | None = None):
        super().__init__(parent)
        self.model_size = model_size
        self._queue: queue.Queue[np.ndarray | None] = queue.Queue()
        self._thread = threading.Thread(
            target=self._worker,
            name="MagicArrow-Whisper",
            daemon=True,
        )
        self._started = False
        self._stopping = False

    def start(self) -> None:
        if not self._started:
            self._thread.start()
            self._started = True

    def submit_audio(self, audio: np.ndarray) -> None:
        """Queue one completed speech utterance without blocking the audio callback."""
        if self._stopping or audio.size == 0:
            return
        self._queue.put(audio.astype(np.float32, copy=False))

    def stop(self) -> None:
        self._stopping = True
        if self._started:
            self._queue.put(None)
            self._thread.join(timeout=2.0)

    def _worker(self) -> None:
        model = None
        while True:
            audio = self._queue.get()
            if audio is None:
                return

            try:
                if model is None:
                    print(
                        f"[Magic Arrow] Loading Whisper '{self.model_size}' "
                        "model on CPU (first run may download it)...",
                        flush=True,
                    )
                    from faster_whisper import WhisperModel

                    model = WhisperModel(
                        self.model_size,
                        device="cpu",
                        compute_type="int8",
                    )
                    print("[Magic Arrow] Whisper is ready.", flush=True)

                segments, info = model.transcribe(
                    audio,
                    language=None,
                    beam_size=1,
                    vad_filter=True,
                    condition_on_previous_text=False,
                )
                text = " ".join(segment.text.strip() for segment in segments).strip()
                if text:
                    print(f"[Magic Arrow] You: {text}", flush=True)
                    self.transcription_ready.emit(text)
                else:
                    print("[Magic Arrow] No speech recognized in that recording.", flush=True)
            except Exception as exc:
                message = f"Whisper transcription failed: {exc}"
                print(f"[Magic Arrow] {message}", flush=True)
                self.error_occurred.emit(message)
