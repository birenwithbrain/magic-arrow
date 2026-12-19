import unittest
from unittest.mock import MagicMock, patch

from app.automation.screen import ScreenInspector


class ScreenInspectorTests(unittest.TestCase):
    @patch("app.automation.screen.ScreenInspector._desktop_type")
    def test_list_windows_ignores_invisible_and_empty_titles(self, desktop_type):
        visible = MagicMock()
        visible.is_visible.return_value = True
        visible.window_text.return_value = "WhatsApp"
        visible.handle = 42
        visible.rectangle.return_value = MagicMock(left=10, top=20, right=800, bottom=600)
        invisible = MagicMock()
        invisible.is_visible.return_value = False
        desktop_type.return_value.windows.return_value = [visible, invisible]

        inspector = ScreenInspector()
        self.assertEqual(inspector.list_windows()[0]["title"], "WhatsApp")

    @patch("app.automation.screen.ScreenInspector._desktop_type")
    def test_find_element_rejects_ambiguous_matches(self, desktop_type):
        window = MagicMock()
        window.is_visible.return_value = True
        window.window_text.return_value = "WhatsApp"
        first = MagicMock()
        first.element_info.name = "Search"
        first.element_info.control_type = "Edit"
        first.rectangle.return_value = MagicMock(left=10, top=10, right=100, bottom=40, width=lambda: 90, height=lambda: 30)
        second = MagicMock()
        second.element_info.name = "Search"
        second.element_info.control_type = "Button"
        second.rectangle.return_value = MagicMock(left=120, top=10, right=200, bottom=40, width=lambda: 80, height=lambda: 30)
        window.descendants.return_value = [first, second]
        desktop_type.return_value.windows.return_value = [window]

        inspector = ScreenInspector()
        with self.assertRaisesRegex(ValueError, "multiple elements"):
            inspector.find_element("Search", "WhatsApp")


if __name__ == "__main__":
    unittest.main()
