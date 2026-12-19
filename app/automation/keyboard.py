from __future__ import annotations

import pyautogui


class KeyboardController:
    """Keyboard primitives with a deliberately small shortcut allowlist."""

    ALLOWED_KEYS = {
        "enter", "tab", "esc", "escape", "space", "backspace", "delete",
        "up", "down", "left", "right", "home", "end", "pageup", "pagedown",
        "f1", "f2", "f3", "f4", "f5", "f6", "f7", "f8", "f9", "f10",
    }
    ALLOWED_HOTKEYS = {
        ("ctrl", "l"), ("ctrl", "t"), ("ctrl", "w"), ("ctrl", "f"),
        ("ctrl", "a"), ("ctrl", "c"), ("ctrl", "v"), ("ctrl", "x"),
        ("ctrl", "z"), ("ctrl", "y"), ("alt", "tab"),
        ("win", "e"), ("win", "r"),
    }

    def __init__(self) -> None:
        pyautogui.FAILSAFE = True
        pyautogui.PAUSE = 0.08

    def type_text(self, text: str) -> str:
        if not isinstance(text, str) or not text:
            raise ValueError("Text to type must be a non-empty string.")
        if len(text) > 2000:
            raise ValueError("A single typing action is limited to 2000 characters.")
        if not text.isascii():
            raise ValueError("Non-ASCII typing is not supported by the initial keyboard backend.")
        pyautogui.write(text, interval=0.015)
        return f"Typed {len(text)} character(s)."

    def press(self, key: str) -> str:
        key = str(key).strip().casefold()
        if key not in self.ALLOWED_KEYS:
            raise ValueError(f"Key '{key}' is not in the allowed key list.")
        pyautogui.press(key)
        return f"Pressed {key}."

    def hotkey(self, keys: list[str]) -> str:
        normalized = tuple(str(key).strip().casefold() for key in keys)
        if normalized not in self.ALLOWED_HOTKEYS:
            raise ValueError("That keyboard shortcut is not allowlisted.")
        pyautogui.hotkey(*normalized)
        return "Pressed " + "+".join(normalized) + "."
