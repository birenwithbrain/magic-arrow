# Magic Arrow | Fluid Glass Orb

A standalone Windows floating-orb assistant built with Python and PySide6.

## Current milestone

- Visual orb and cursor artwork are complete and locked.
- Microphone capture runs in a PortAudio callback thread.
- RMS audio energy is smoothed and sent to the orb through Qt signals.
- Voice activity detection switches the orb between idle and listening.
- Whisper transcription, the AI planner, and real Windows mouse/keyboard control are future milestones.

## State behaviour

| State | Orb | Cyan arrow |
|---|---|---|
| Idle | Calm, slow fluid motion | Visible inside orb |
| Listening | Voice-reactive mist and rings | Hidden |
| Thinking | Slow swirling glow | Hidden |
| Working | Active organic animation | Hidden; real Windows cursor takes over |
| Completed | Smooth transition back to idle | Reappears inside orb |

The microphone remains armed while the app is running. The visible Listening state is entered when voice activity is detected, then returns to Idle after a short quiet interval.

## Audio pipeline

1. `sounddevice` captures mono audio at 16 kHz in 512-frame blocks.
2. NumPy calculates RMS energy without blocking the Qt UI thread.
3. A slowly adapting noise floor and attack/release debounce detect speech.
4. Qt signals deliver normalized audio level and voice activity to the orb.

The orb's existing public hooks remain available:

```python
orb.set_mode("listening")
orb.set_voice_level(0.35)          # normalized microphone RMS/energy
orb.set_mode("thinking")
orb.set_mode("working")
orb.set_mouse_control_active(True)
orb.set_mouse_control_active(False)
orb.set_mode("completed")
```

## Setup

Use Python 3.11 or newer on Windows:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python -m app.main
```

On first launch, allow microphone access in Windows privacy settings. If startup fails, Magic Arrow displays the PortAudio error and a permission/device hint.

## Project structure

- `app/main.py` application entry point and component wiring
- `app/microphone.py` background microphone capture and voice activity detection
- `ui/orb.py` orb rendering and interaction
- `assets/` custom cursor artwork
- `config/` application configuration
- `tests/` tests

The orb and cursor are separate visual/input layers. Microphone capture is independent of rendering; future speech recognition and Windows control components will connect through the same signal/state boundary.
