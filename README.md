# Magic Arrow | Milestone 02: Violet Glass Orb

A standalone Windows floating-orb prototype built with Python and PySide6.

## Visual direction
- Dark translucent glass sphere with a violet/purple rim.
- Soft pink highlight around the crown and a brighter white-lavender lower edge.
- The centre remains nearly black and transparent.
- The custom cyan Magic Arrow cursor is a separate visual layer and stays hidden by default.
- The cursor artwork appears only while `set_mouse_control_active(True)` is active.

## Interaction and animation
- Click the orb to expand/collapse its status panel.
- Drag the orb to reposition it.
- Idle: slow breathing glow.
- Listening: amplitude-reactive outer ring through `set_voice_level(0.0..1.0)`.
- Thinking: a subtle moving light around the rim.
- Working: status state; the cursor remains hidden unless mouse control is explicitly active.
- Manual launch only.

## Important: not connected yet
Microphone capture, Whisper transcription, the AI planner, and real Windows mouse/keyboard control are not connected in this visual milestone. The public hooks are ready for those later components:

```python
orb.set_mode("listening")
orb.set_voice_level(0.35)
orb.set_mode("thinking")
orb.set_mode("working")
orb.set_mouse_control_active(True)   # show cyan cursor while controlling the mouse
orb.set_mouse_control_active(False)  # hide it when control ends
```

## Setup
Use Python 3.11 or newer on Windows:

```powershell
py -3.11 -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
python -m pip install -r requirements.txt
python -m app.main
```

## Project structure
- `app/` application entry point
- `ui/` orb rendering and interaction
- `assets/` custom cursor artwork
- `config/` future configuration
- `tests/` future tests

The orb and cursor are intentionally separate layers so their appearance and animation can evolve independently.
