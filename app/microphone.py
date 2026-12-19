from __future__ import annotations

import threading
from collections import deque

import numpy as np
import sounddevice as sd
from PySide6.QtCore import QObject, Signal


class MicrophoneInput(QObject):
    """One microphone stream shared by wake-word detection and command capture."""

    level_changed = Signal(float)
    voice_activity_changed = Signal(bool)
    speech_ready = Signal(object)
    audio_frame = Signal(object)
    error_occurred = Signal(str)
    started = Signal(str)

    _MIN_THRESHOLD = 0.0045
    _NOISE_MULTIPLIER = 2.5
    _RELEASE_BLOCKS = 28
    _PRE_ROLL_BLOCKS = 8

    def __init__(self, samplerate=16_000, blocksize=512, device=None, parent=None):
        super().__init__(parent)
        self.samplerate = samplerate
        self.blocksize = blocksize
        self.device = device
        self._stream = None
        self._lock = threading.Lock()
        self._noise_floor = 0.002
        self._smoothed_level = 0.0
        self._voice_active = False
        self._attack_blocks = 0
        self._release_blocks = 0
        self._pre_roll = deque(maxlen=self._PRE_ROLL_BLOCKS)
        self._utterance_blocks = []
        self._closed = False
        self._command_listening = False
        self._ignore_until_silence = False
        self._ignore_silence_blocks = 0

    def start(self):
        if self._stream is not None:
            return True
        self._closed = False
        try:
            stream = sd.InputStream(
                samplerate=self.samplerate, blocksize=self.blocksize,
                device=self.device, channels=1, dtype="float32",
                latency="low", callback=self._on_audio,
            )
            stream.start()
            self._stream = stream
            info = sd.query_devices(self.device, "input") if self.device is not None else sd.query_devices(kind="input")
            self.started.emit(str(info.get("name", "Default microphone")))
            return True
        except Exception as exc:
            self._stream = None
            self.error_occurred.emit(
                f"Could not start microphone: {exc}\n"
                "Check Windows microphone permission and the selected input device."
            )
            return False

    def set_command_listening(self, enabled):
        """Gate VAD and command audio until the user wakes Magic Arrow."""
        with self._lock:
            was_active = self._voice_active
            self._command_listening = bool(enabled)
            self._voice_active = False
            self._attack_blocks = 0
            self._release_blocks = 0
            self._pre_roll.clear()
            self._utterance_blocks.clear()
            self._ignore_until_silence = False
            self._ignore_silence_blocks = 0
            if not enabled:
                self._smoothed_level = 0.0
        if was_active or not enabled:
            self.voice_activity_changed.emit(False)
        if not enabled:
            self.level_changed.emit(0.0)

    def suppress_until_silence(self):
        """Discard the wake-word utterance before accepting the first command."""
        with self._lock:
            self._ignore_until_silence = True
            self._ignore_silence_blocks = 0
            self._voice_active = False
            self._attack_blocks = 0
            self._release_blocks = 0
            self._pre_roll.clear()
            self._utterance_blocks.clear()

    def stop(self):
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
        self.set_command_listening(False)

    def _on_audio(self, indata, frames, timing, status):
        if self._closed:
            return
        samples = indata[:, 0].copy()
        # Only the wake-word detector consumes frames while command listening is disabled.
        self.audio_frame.emit(samples)

        completed_audio = None
        activity_changed = False
        voice_active = False

        with self._lock:
            if not self._command_listening:
                self._smoothed_level = 0.0
                level = 0.0
            else:
                rms = float(np.sqrt(np.mean(np.square(samples), dtype=np.float64)))
                peak = float(np.max(np.abs(samples))) if samples.size else 0.0
                threshold = max(self._MIN_THRESHOLD, self._noise_floor * self._NOISE_MULTIPLIER)

                if self._ignore_until_silence:
                    if rms < threshold:
                        self._ignore_silence_blocks += 1
                    else:
                        self._ignore_silence_blocks = 0
                    if self._ignore_silence_blocks >= self._RELEASE_BLOCKS:
                        self._ignore_until_silence = False
                        self._ignore_silence_blocks = 0
                        self._pre_roll.clear()
                    self._smoothed_level *= 0.7
                    level = self._smoothed_level
                else:
                    if not self._voice_active and rms < threshold * 1.8:
                        self._noise_floor = self._noise_floor * 0.992 + rms * 0.008
                    threshold = max(self._MIN_THRESHOLD, self._noise_floor * self._NOISE_MULTIPLIER)
                    was_active = self._voice_active

                    if rms >= threshold:
                        self._attack_blocks += 1
                        self._release_blocks = 0
                        if not self._voice_active and self._attack_blocks >= 2:
                            self._voice_active = True
                    else:
                        self._attack_blocks = 0
                        if self._voice_active:
                            self._release_blocks += 1
                            if self._release_blocks >= self._RELEASE_BLOCKS:
                                self._voice_active = False
                                self._release_blocks = 0
                        else:
                            self._release_blocks = 0

                    activity_changed = was_active != self._voice_active
                    if not was_active and self._voice_active:
                        self._utterance_blocks = list(self._pre_roll)
                        self._utterance_blocks.append(samples)
                    elif was_active:
                        self._utterance_blocks.append(samples)

                    if self._voice_active:
                        self._pre_roll.clear()
                    else:
                        self._pre_roll.append(samples)

                    if was_active and not self._voice_active and self._utterance_blocks:
                        completed_audio = np.concatenate(self._utterance_blocks).astype(np.float32, copy=False)
                        self._utterance_blocks.clear()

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
        if completed_audio is not None:
            self.speech_ready.emit(completed_audio)
