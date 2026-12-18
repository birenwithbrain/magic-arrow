# Magic Arrow | Xevrion-style Fluid Glass Orb

A standalone Windows floating-orb prototype built with Python and PySide6.

## Visual direction
- Glassy dark sphere with layered blue, violet and cyan mist.
- Four independently moving mist layers use smooth Lissajous paths.
- Two soft translucent energy rings and restrained glass highlights.
- Cyan Magic Arrow artwork is a separate decorative layer, visible only in idle.
- The orb remains visible in idle, listening, thinking and working.

## State behaviour
| State | Orb | Cyan arrow |
|---|---|---|
| Idle | Calm, slow fluid motion | Visible inside orb |
| Listening | Voice-reactive mist and rings | Hidden |
| Thinking | Slow swirling glow | Hidden |
| Working | Active organic animation | Hidden; real Windows cursor takes over |
| Completed | Smooth transition back to idle | Reappears inside orb |

## Animation and interaction
- Delta-time-based Qt repaint loop targeting 60 FPS.
- Independent mist layers with different Lissajous frequencies and phases.
- Exponential state blending to avoid abrupt speed changes.
- Microphone RMS input is smoothed with asymmetric attack/release.
- Click the orb to expand/collapse its status panel.
- Drag the orb to reposition it.
- Manual launch only.

## Public hooks
```python
orb.set_mode("listening")
orb.set_voice_level(0.35)          # normalized microphone RMS/energy
orb.set_mode("thinking")
orb.set_mode("working")
orb.set_mouse_control_active(True) # real mouse-control session active
orb.set_mouse_control_active(False)
orb.set_mode("completed")           # transitions back to idle
```

set_mouse_control_active is intentionally independent from the decorative arrow. The orb does not move or replace the real Windows cursor. Connect the real cursor controller separately.

## Not connected yet
Microphone capture, Whisper transcription, the AI planner, and real Windows mouse/keyboard control are not connected in this visual milestone. The hooks are ready for those later components.

## Setup
Use Python 3.11 or newer on Windows:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m app.main
```

## Project structure
- app/ application entry point
- ui/ orb rendering and interaction
- assets/ custom cursor artwork
- config/ future configuration
- tests/ future tests

The orb and cursor are separate visual/input layers so their appearance and behaviour can evolve independently.