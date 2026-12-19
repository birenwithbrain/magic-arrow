from __future__ import annotations

import json

from app.automation.keyboard import KeyboardController
from app.automation.mouse import MouseController
from app.automation.screen import ScreenInspector


class DesktopController:
    """Facade for validated input operations and semantic UI Automation."""

    def __init__(self) -> None:
        self.mouse = MouseController()
        self.keyboard = KeyboardController()
        self.screen = ScreenInspector()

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

        if action_type == "inspect_windows":
            windows = self.screen.list_windows()
            return "Visible windows:\\n" + json.dumps(windows, ensure_ascii=False)
        if action_type == "inspect_window":
            title = action.get("window", "")
            controls = self.screen.inspect_window(title)
            return f"Controls in {title}:\\n" + json.dumps(controls, ensure_ascii=False)
        if action_type == "click_element":
            element = self.screen.find_element(action.get("name", ""), action.get("window"))
            x, y = element.center
            return self.mouse.click(x, y)
        if action_type == "type_into_element":
            element = self.screen.find_element(action.get("name", ""), action.get("window"))
            x, y = element.center
            self.mouse.click(x, y)
            return self.keyboard.type_text(action.get("text", ""))

        raise ValueError(f"Unsupported desktop action: {action_type!r}.")
