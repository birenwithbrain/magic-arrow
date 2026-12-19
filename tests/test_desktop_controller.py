import unittest
from unittest.mock import patch

from app.automation.controller import DesktopController


class DesktopControllerTests(unittest.TestCase):
    @patch("app.automation.mouse.pyautogui.size", return_value=(1920, 1080))
    @patch("app.automation.mouse.pyautogui.moveTo")
    def test_mouse_move_validates_and_moves(self, move_to, _size):
        controller = DesktopController()
        result = controller.execute({"type": "mouse_move", "x": 400, "y": 300})
        move_to.assert_called_once_with(400, 300, duration=0.2)
        self.assertIn("Moved cursor", result)

    @patch("app.automation.mouse.pyautogui.size", return_value=(1920, 1080))
    @patch("app.automation.mouse.pyautogui.click")
    def test_mouse_click(self, click, _size):
        controller = DesktopController()
        controller.execute({"type": "mouse_click", "x": 100, "y": 200})
        click.assert_called_once_with(x=100, y=200, clicks=1, interval=0.12, button="left")

    @patch("app.automation.keyboard.pyautogui.write")
    def test_type_text(self, write):
        controller = DesktopController()
        controller.execute({"type": "type_text", "text": "hello"})
        write.assert_called_once_with("hello", interval=0.015)

    def test_rejects_out_of_bounds_mouse_coordinate(self):
        with patch("app.automation.mouse.pyautogui.size", return_value=(100, 100)):
            controller = DesktopController()
            with self.assertRaises(ValueError):
                controller.execute({"type": "mouse_move", "x": 100, "y": 20})

    def test_rejects_unapproved_hotkey(self):
        controller = DesktopController()
        with self.assertRaises(ValueError):
            controller.execute({"type": "hotkey", "keys": ["ctrl", "alt", "delete"]})


if __name__ == "__main__":
    unittest.main()
