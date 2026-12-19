from __future__ import annotations

import queue
import threading

import numpy as np
from PySide6.QtCore import QObject, Signal

from app.app_registry import speech_vocabulary


class SpeechRecognizer(QObject):
    """Offline Whisper transcription on a dedicated worker thread."""

    transcription_ready = Signal(str)
    recognition_rejected = Signal(str)
    error_occurred = Signal(str)

    # Reject tiny/quiet captures before asking Whisper to decode them.
    _MIN_DURATION_SECONDS = 0.65
    _MIN_RMS = 0.008

    # Faster-Whisper segment confidence guards against common silence hallucinations.
    _MAX_NO_SPEECH_PROB = 0.60
    _MIN_AVG_LOGPROB = -1.0
    _MAX_COMPRESSION_RATIO = 2.4

    def __init__(self, model_size: str = "small", parent: QObject | None = None):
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
        self._queue.put(np.asarray(audio, dtype=np.float32))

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
                audio = np.ascontiguousarray(audio, dtype=np.float32)
                duration = audio.size / 16_000
                rms = float(np.sqrt(np.mean(np.square(audio), dtype=np.float64)))
                peak = float(np.max(np.abs(audio))) if audio.size else 0.0
                print(
                    f"[Magic Arrow] Audio: {duration:.2f}s | "
                    f"RMS: {rms:.4f} | peak: {peak:.4f}",
                    flush=True,
                )

                if duration < self._MIN_DURATION_SECONDS or rms < self._MIN_RMS:
                    reason = "No reliable speech detected. Try speaking a little closer to the microphone."
                    print(
                        "[Magic Arrow] Ignoring recording: too short or too quiet "
                        "to be reliable speech.",
                        flush=True,
                    )
                    self.recognition_rejected.emit(reason)
                    continue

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

                # The microphone VAD already segments utterances. Disable the
                # second VAD pass so it cannot trim quiet words a second time.
                segments, info = model.transcribe(
                    audio,
                    language="en",
                    beam_size=5,
                    best_of=5,
                    temperature=0.0,
                    vad_filter=False,
                    condition_on_previous_text=False,
                    initial_prompt=(
                        "Magic Arrow. Common desktop commands and names: "
                        + speech_vocabulary()
                        + ", Microsoft Edge, Edge, YouTube, Google, GitHub, "
                        "Gmail, ChatGPT, Windows."
                    ),
                )
                accepted_segments = []
                for segment in segments:
                    no_speech_prob = float(getattr(segment, "no_speech_prob", 0.0))
                    avg_logprob = float(getattr(segment, "avg_logprob", 0.0))
                    compression_ratio = float(getattr(segment, "compression_ratio", 0.0))
                    if (
                        no_speech_prob > self._MAX_NO_SPEECH_PROB
                        or avg_logprob < self._MIN_AVG_LOGPROB
                        or compression_ratio > self._MAX_COMPRESSION_RATIO
                    ):
                        print(
                            "[Magic Arrow] Ignoring low-confidence transcription "
                            f"(no_speech={no_speech_prob:.2f}, "
                            f"logprob={avg_logprob:.2f}, "
                            f"compression={compression_ratio:.2f}).",
                            flush=True,
                        )
                        continue
                    segment_text = segment.text.strip()
                    if segment_text:
                        accepted_segments.append(segment_text)

                text = " ".join(accepted_segments).strip()
                if text:
                    print(f"[Magic Arrow] You: {text}", flush=True)
                    self.transcription_ready.emit(text)
                else:
                    reason = "I couldn't catch that. Please try again."
                    print(
                        "[Magic Arrow] No reliable speech recognized in that recording.",
                        flush=True,
                    )
                    self.recognition_rejected.emit(reason)
            except Exception as exc:
                message = f"Whisper transcription failed: {exc}"
                print(f"[Magic Arrow] {message}", flush=True)
                self.error_occurred.emit(message)
                self.recognition_rejected.emit("Speech recognition failed. Please try again.")
