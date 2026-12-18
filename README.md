# Magic Arrow | Fluid Glass Orb

A standalone Windows floating-orb assistant built with Python and PySide6.

## Current milestone

- Visual orb and cursor artwork are complete and locked.
- Microphone capture runs in a PortAudio callback thread.
- RMS audio energy drives the listening animation.
- Voice activity detection segments speech into complete utterances.
- Faster-Whisper transcribes speech locally on the CPU.
- The recognized sentence is printed in the terminal.
- AI planning and Windows mouse/keyboard control are future milestones.

## State behaviour

| State | Orb | Cyan arrow |
|---|---|---|
| Idle | Calm, slow fluid motion | Visible inside orb |
| Listening | Voice-reactive mist and rings | Hidden |
| Thinking | Slow swirling glow | Hidden |
| Working | Active organic animation | Hidden; real Windows cursor takes over |
| Completed | Smooth transition back to idle | Reappears inside orb |

The microphone remains armed while the app is running. Listening stays active during speech and short pauses. Once silence is detected, the completed audio utterance is sent to Whisper.

## Speech pipeline

1. `sounddevice` captures mono audio at 16 kHz.
2. NumPy calculates RMS energy and the VAD detects speech.
3. A short pre-roll preserves the beginning of the first word.
4. About 900 ms of silence marks the end of an utterance.
5. A dedicated worker thread sends the audio to Faster-Whisper.
6. The recognized text is printed in the terminal along with audio duration and level diagnostics.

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

On first use, an internet connection is needed to download the Whisper model. After it is cached, transcription runs locally.

## Project structure

- `app/main.py` application entry point and component wiring
- `app/microphone.py` background capture, VAD, and utterance segmentation
- `app/speech_recognition.py` offline Faster-Whisper worker
- `ui/orb.py` orb rendering and interaction
- `assets/` custom cursor artwork
- `config/` application configuration
- `tests/` tests

The orb renderer remains independent from transcription. Speech recognition runs off the GUI and audio callback threads so it cannot freeze the animation.
