from __future__ import annotations

import queue
import threading
from pathlib import Path

import numpy as np
from PySide6.QtCore import QObject, Signal


class WakeWordDetector(QObject):
    """Low-cost offline keyword spotting, fed by the existing microphone stream."""

    wake_detected = Signal(str)
    ready = Signal()
    error_occurred = Signal(str)

    def __init__(self, model_dir: Path, parent: QObject | None = None):
        super().__init__(parent)
        self.model_dir = Path(model_dir)
        self._audio_queue: queue.Queue[np.ndarray] = queue.Queue(maxsize=20)
        self._enabled = threading.Event()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._spotter = None
        self._stream = None
        self._processed_audio_blocks = 0

    def start(self) -> bool:
        if self._thread and self._thread.is_alive():
            return True
        required = [
            self.model_dir / "tokens.txt",
            self.model_dir / "encoder-epoch-12-avg-2-chunk-16-left-64.int8.onnx",
            self.model_dir / "decoder-epoch-12-avg-2-chunk-16-left-64.int8.onnx",
            self.model_dir / "joiner-epoch-12-avg-2-chunk-16-left-64.int8.onnx",
            self.model_dir / "keywords.txt",
        ]
        missing = [str(path) for path in required if not path.is_file()]
        if missing:
            self.error_occurred.emit(
                "Wake-word model files are missing. Run "
                "'python scripts/download_wake_word_model.py' first."
            )
            return False
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run, name="MagicArrow-WakeWord", daemon=True
        )
        self._thread.start()
        return True

    def set_enabled(self, enabled: bool):
        if enabled:
            self._clear_queue()
            self._enabled.set()
        else:
            self._enabled.clear()
            self._clear_queue()

    def submit_audio(self, samples: np.ndarray):
        if not self._enabled.is_set() or self._stop_event.is_set():
            return
        try:
            self._audio_queue.put_nowait(samples.copy())
        except queue.Full:
            # Drop stale audio rather than allowing wake detection to lag behind.
            try:
                self._audio_queue.get_nowait()
            except queue.Empty:
                pass
            try:
                self._audio_queue.put_nowait(samples.copy())
            except queue.Full:
                pass

    def stop(self):
        self._stop_event.set()
        self._enabled.clear()
        self._clear_queue()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=3)

    def _clear_queue(self):
        while True:
            try:
                self._audio_queue.get_nowait()
            except queue.Empty:
                break

    def _run(self):
        try:
            import sherpa_onnx

            self._spotter = sherpa_onnx.KeywordSpotter(
                tokens=str(self.model_dir / "tokens.txt"),
                encoder=str(self.model_dir / "encoder-epoch-12-avg-2-chunk-16-left-64.int8.onnx"),
                decoder=str(self.model_dir / "decoder-epoch-12-avg-2-chunk-16-left-64.int8.onnx"),
                joiner=str(self.model_dir / "joiner-epoch-12-avg-2-chunk-16-left-64.int8.onnx"),
                keywords_file=str(self.model_dir / "keywords.txt"),
                num_threads=1,
                sample_rate=16_000,
                provider="cpu",
                keywords_score=1.0,
                keywords_threshold=0.25,
            )
            self._stream = self._spotter.create_stream()
        except Exception as exc:
            self.error_occurred.emit(f"Could not initialize wake-word detection: {exc}")
            return

        self.ready.emit()
        was_enabled = False
        while not self._stop_event.is_set():
            if not self._enabled.is_set():
                was_enabled = False
                self._clear_queue()
                self._stop_event.wait(0.05)
                continue
            if not was_enabled:
                self._spotter.reset_stream(self._stream)
                was_enabled = True
            try:
                samples = self._audio_queue.get(timeout=0.1)
            except queue.Empty:
                continue

            try:
                audio = samples.astype(np.float32, copy=False)
                self._processed_audio_blocks += 1
                if self._processed_audio_blocks % 50 == 1:
                    rms = float(np.sqrt(np.mean(np.square(audio))))
                    peak = float(np.max(np.abs(audio)))
                    print(
                        f"[Wake Word Debug] Audio received: blocks={self._processed_audio_blocks}, "
                        f"samples={audio.size}, RMS={rms:.4f}, peak={peak:.4f}",
                        flush=True,
                    )
                self._stream.accept_waveform(16_000, audio)
                while self._spotter.is_ready(self._stream):
                    self._spotter.decode_stream(self._stream)
                result = self._spotter.get_result(self._stream)
                if result:
                    print(f"[Wake Word Debug] Detected: {result!r}", flush=True)
                    self._spotter.reset_stream(self._stream)
                    matched_word = next(
                        (
                            word
                            for word in ("ARROW", "ALEXA", "HELLO", "WAKE UP")
                            if word.casefold() in result.casefold()
                        ),
                        None,
                    )
                    if matched_word:
                        self._enabled.clear()
                        self._clear_queue()
                        self.wake_detected.emit(matched_word)
            except Exception as exc:
                self.error_occurred.emit(f"Wake-word detection error: {exc}")
                self._enabled.clear()

