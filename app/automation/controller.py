from __future__ import annotations

from app.automation.keyboard import KeyboardController
from app.automation.mouse import MouseController


class DesktopController:
    """Facade for validated mouse and keyboard operations."""

    def __init__(self) -> None:
        self.mouse = MouseController()
        self.keyboard = KeyboardController()

    def execute(self, action: dict) -> str:
        if not isinstance(action, dict):
            raise ValueError("Desktop action must be an object.")
        action_type = action.get("type")

        if action_type == "mouse_move":
            return self.mouse.move(action.get("x"), action.get("y"))
        if action_type == "mouse_click":
            return self.mouse.click(
                action.get("x"), action.get("y"),
                action.get("button", "left"), action.get("clicks", 1),
            )
        if action_type == "scroll":
            return self.mouse.scroll(action.get("amount"))
        if action_type == "type_text":
            return self.keyboard.type_text(action.get("text"))
        if action_type == "press_key":
            return self.keyboard.press(action.get("key"))
        if action_type == "hotkey":
            return self.keyboard.hotkey(action.get("keys"))

        raise ValueError(f"Unsupported desktop action: {action_type!r}.")
