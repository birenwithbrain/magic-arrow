# Magic Arrow | Fluid Glass Orb

A standalone Windows floating-orb assistant built with Python and PySide6.

## Current milestone

- Windows Control Engine v1 is being developed on `milestone-05-windows-control-engine`.
- Guarded mouse movement/click/scroll and keyboard typing/press/hotkey primitives are implemented with PyAutoGUI.
- Windows UI Automation inspection lists visible windows and accessible controls using pywinauto.
- Semantic element actions can locate a named accessible control in a selected window, then click or type into it without guessing coordinates.
- Custom-rendered controls that expose no UI Automation metadata still need a screenshot/OCR or visual grounding fallback.
- Desktop actions are routed through the existing action executor and the Qwen plan schema supports these operation types.
- Mouse coordinates are bounds-checked, text and scroll operations are capped, keyboard shortcuts are allowlisted, and PyAutoGUI failsafe is enabled.

- Visual orb and cursor artwork are complete and locked.
- Microphone capture runs in a PortAudio callback thread.
- RMS audio energy drives the listening animation.
- Voice activity detection segments speech into complete utterances.
- Faster-Whisper transcribes speech locally on the CPU.
- The recognized sentence is printed in the terminal.
- Offline wake-word detection for “Arrow” uses Sherpa-ONNX (CPU, INT8).
- Local AI planning uses Ollama with Qwen 3 1.7B.

## State behaviour

| State | Orb | Cyan arrow |
|---|---|---|
| Idle | Calm, slow fluid motion | Visible inside orb |
| Listening | Voice-reactive mist and rings | Hidden |
| Thinking | Slow swirling glow | Hidden |
| Working | Active organic animation | Hidden; real Windows cursor takes over |
| Completed | Smooth transition back to idle | Reappears inside orb |

The microphone remains armed while the app is running. After 60 seconds of idle time, the orb enters its compact sleep state. Sherpa-ONNX listens for the custom wake word “Magic” while asleep. Saying “Magic” wakes the orb; the wake-word utterance is discarded, and the next utterance is sent to Whisper. Clicking the sleeping orb also wakes it.

## Speech pipeline

1. `sounddevice` captures mono audio at 16 kHz.
2. NumPy calculates RMS energy and the VAD detects speech.
3. A short pre-roll preserves the beginning of the first word.
4. About 900 ms of silence marks the end of an utterance.
5. While asleep, a separate one-thread Sherpa-ONNX keyword spotter checks audio frames for “Magic”.
6. A dedicated worker thread sends command audio to Faster-Whisper.
7. Recognized text is passed to the local Qwen planner.

Whisper uses the multilingual `small` model with CPU INT8 inference, English language selection, and a wider beam search. The first transcription downloads the model once; subsequent runs use the local model cache. No audio is sent to a cloud transcription API.

The microphone VAD already segments each utterance, so Whisper's second VAD pass is disabled to avoid trimming quiet words twice.

## Setup

Use Python 3.11 or newer on Windows:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python -m app.main
```

Download the small offline wake-word model once:

```powershell
python scripts/download_wake_word_model.py
```

This downloads and extracts the English INT8 Sherpa-ONNX model (about 19 MB) and creates the custom `ARROW` keyword file. Whisper also downloads its model on first use. After both are cached, wake-word detection, transcription, and AI planning run locally.

## Project structure

- `app/main.py` application entry point and component wiring
- `app/microphone.py` background capture, VAD, and utterance segmentation
- `app/speech_recognition.py` offline Faster-Whisper worker
- `app/wake_word.py` offline Sherpa-ONNX wake-word worker
- `scripts/download_wake_word_model.py` wake-word model setup
- `ui/orb.py` orb rendering and interaction
- `assets/` custom cursor artwork
- `config/` application configuration
- `tests/` tests

The orb renderer remains independent from transcription. Speech recognition runs off the GUI and audio callback threads so it cannot freeze the animation.
