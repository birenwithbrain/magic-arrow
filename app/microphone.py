from __future__ import annotations

import threading

import numpy as np
import sounddevice as sd
from PySide6.QtCore import QObject, Signal


class MicrophoneInput(QObject):
    """Non-blocking microphone capture with smoothed RMS and voice activity detection.

    PortAudio invokes _on_audio from its own callback thread. Qt signals safely
    deliver updates to the GUI thread, so the orb's paint loop is never blocked.
    """

    level_changed = Signal(float)
    voice_activity_changed = Signal(bool)
    error_occurred = Signal(str)
    started = Signal(str)

    # 16 kHz / 512 samples ~= 32 ms per callback.
    # Keep Listening active through normal gaps between syllables and words.
    _MIN_THRESHOLD = 0.0045
    _NOISE_MULTIPLIER = 2.5
    _RELEASE_BLOCKS = 28  # ~896 ms hangover before returning to Idle

    def __init__(
        self,
        samplerate: int = 16_000,
        blocksize: int = 512,
        device: int | str | None = None,
        parent: QObject | None = None,
    ):
        super().__init__(parent)
        self.samplerate = samplerate
        self.blocksize = blocksize
        self.device = device
        self._stream: sd.InputStream | None = None
        self._lock = threading.Lock()
        self._noise_floor = 0.002
        self._smoothed_level = 0.0
        self._voice_active = False
        self._attack_blocks = 0
        self._release_blocks = 0
        self._closed = False

    def start(self) -> bool:
        """Start background microphone capture. Returns False on failure."""
        if self._stream is not None:
            return True
        self._closed = False
        try:
            stream = sd.InputStream(
                samplerate=self.samplerate,
                blocksize=self.blocksize,
                device=self.device,
                channels=1,
                dtype="float32",
                latency="low",
                callback=self._on_audio,
            )
            stream.start()
            self._stream = stream
            device_info = sd.query_devices(self.device, "input") if self.device is not None else sd.query_devices(kind="input")
            self.started.emit(str(device_info.get("name", "Default microphone")))
            return True
        except Exception as exc:
            self._stream = None
            self.error_occurred.emit(
                f"Could not start microphone: {exc}\n"
                "Check Windows microphone permission and the selected input device."
            )
            return False

    def stop(self):
        """Stop and release the audio stream safely."""
        self._closed = True
        stream, self._stream = self._stream, None
        if stream is not None:
            try:
                stream.stop()
            except Exception:
                pass
            try:
                stream.close()
            except Exception:
                pass
        with self._lock:
            self._voice_active = False
            self._smoothed_level = 0.0
            self._attack_blocks = 0
            self._release_blocks = 0
        self.level_changed.emit(0.0)
        self.voice_activity_changed.emit(False)

    def _on_audio(self, indata, frames, timing, status):
        if self._closed:
            return
        if status:
            # Input overflow/underflow is diagnostic; don't interrupt capture.
            pass

        samples = indata[:, 0]
        rms = float(np.sqrt(np.mean(np.square(samples), dtype=np.float64)))
        peak = float(np.max(np.abs(samples))) if samples.size else 0.0

        with self._lock:
            threshold = max(
                self._MIN_THRESHOLD,
                self._noise_floor * self._NOISE_MULTIPLIER,
            )

            # Learn the room noise only while idle, and very gradually.
            # This prevents speech itself from lifting the detection threshold.
            if not self._voice_active and rms < threshold * 1.8:
                self._noise_floor = (self._noise_floor * 0.992) + (rms * 0.008)

            threshold = max(
                self._MIN_THRESHOLD,
                self._noise_floor * self._NOISE_MULTIPLIER,
            )

            if rms >= threshold:
                self._attack_blocks += 1
                self._release_blocks = 0
                if not self._voice_active and self._attack_blocks >= 2:
                    self._voice_active = True
                    activity_changed = True
                else:
                    activity_changed = False
            else:
                self._attack_blocks = 0
                if self._voice_active:
                    self._release_blocks += 1
                    if self._release_blocks >= self._RELEASE_BLOCKS:
                        self._voice_active = False
                        self._release_blocks = 0
                        activity_changed = True
                    else:
                        activity_changed = False
                else:
                    self._release_blocks = 0
                    activity_changed = False

            # More useful dynamic range for ordinary laptop microphones.
            # Typical speech should produce a clearly visible 0.2..0.8 level.
            raw_level = min(1.0, max(0.0, (rms - threshold * 0.35) / 0.055))
            if peak > 0.98:
                raw_level = min(raw_level, 0.85)

            smoothing = 0.62 if raw_level > self._smoothed_level else 0.16
            self._smoothed_level += (raw_level - self._smoothed_level) * smoothing
            level = self._smoothed_level
            voice_active = self._voice_active

        self.level_changed.emit(float(level))
        if activity_changed:
            self.voice_activity_changed.emit(voice_active)
