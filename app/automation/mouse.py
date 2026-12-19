from __future__ import annotations

import pyautogui


class MouseController:
    """Bounded mouse operations. Coordinates are physical screen pixels."""

    def __init__(self) -> None:
        pyautogui.FAILSAFE = True
        pyautogui.PAUSE = 0.08

    @staticmethod
    def _coordinate(value: object, name: str, limit: int) -> int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{name} must be an integer screen coordinate.")
        if not 0 <= value < limit:
            raise ValueError(f"{name} is outside the visible screen bounds.")
        return value

    def move(self, x: int, y: int, duration: float = 0.2) -> str:
        width, height = pyautogui.size()
        x = self._coordinate(x, "x", width)
        y = self._coordinate(y, "y", height)
        if not isinstance(duration, (int, float)) or not 0 <= duration <= 2:
            raise ValueError("Mouse movement duration must be between 0 and 2 seconds.")
        pyautogui.moveTo(x, y, duration=float(duration))
        return f"Moved cursor to ({x}, {y})."

    def click(self, x: int, y: int, button: str = "left", clicks: int = 1) -> str:
        width, height = pyautogui.size()
        x = self._coordinate(x, "x", width)
        y = self._coordinate(y, "y", height)
        if button not in {"left", "right", "middle"}:
            raise ValueError("Mouse button must be left, right, or middle.")
        if isinstance(clicks, bool) or not isinstance(clicks, int) or not 1 <= clicks <= 2:
            raise ValueError("Click count must be 1 or 2.")
        pyautogui.click(x=x, y=y, clicks=clicks, interval=0.12, button=button)
        return f"Clicked ({x}, {y}) with the {button} button."

    def scroll(self, amount: int) -> str:
        if isinstance(amount, bool) or not isinstance(amount, int) or not -10 <= amount <= 10 or amount == 0:
            raise ValueError("Scroll amount must be a non-zero integer from -10 to 10.")
        pyautogui.scroll(amount)
        return f"Scrolled {abs(amount)} notch(es) {'up' if amount > 0 else 'down'}."
