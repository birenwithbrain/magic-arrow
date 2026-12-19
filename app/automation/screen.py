from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class ElementInfo:
    name: str
    control_type: str
    left: int
    top: int
    right: int
    bottom: int

    @property
    def center(self) -> tuple[int, int]:
        return ((self.left + self.right) // 2, (self.top + self.bottom) // 2)


class ScreenInspector:
    """Read visible Windows UI Automation (UIA) windows and controls.

    UIA is preferred over OCR for standard desktop controls because it exposes
    accessible names, control types and bounding rectangles without another model.
    Some custom-rendered apps expose little or no UIA information; screenshots/OCR
    can be added as a separate fallback later.
    """

    def __init__(self, desktop_factory=None) -> None:
        if desktop_factory is None:
            try:
                from pywinauto import Desktop
            except ImportError as exc:
                raise RuntimeError(
                    "Screen inspection requires pywinauto. Install project requirements."
                ) from exc
            desktop_factory = Desktop
        self._desktop_type = desktop_factory

    def list_windows(self) -> list[dict]:
        desktop = self._desktop_type(backend="uia")
        results = []
        for window in desktop.windows():
            try:
                if not window.is_visible():
                    continue
                rect = window.rectangle()
                title = window.window_text().strip()
                if not title:
                    continue
                results.append({
                    "title": title[:200],
                    "handle": int(window.handle),
                    "rect": [rect.left, rect.top, rect.right, rect.bottom],
                })
            except Exception:
                # Windows can disappear while the desktop is being inspected.
                continue
        return results

    def inspect_window(self, title: str, limit: int = 80) -> list[dict]:
        window = self._get_window(title)
        controls = []
        try:
            descendants = window.descendants()
        except Exception as exc:
            raise RuntimeError(f"Could not inspect '{title}': {exc}") from exc

        for control in descendants:
            if len(controls) >= limit:
                break
            try:
                info = control.element_info
                name = (info.name or "").strip()
                control_type = (info.control_type or "").strip()
                rect = control.rectangle()
                if not name and not control_type:
                    continue
                if rect.width() <= 0 or rect.height() <= 0:
                    continue
                controls.append(asdict(ElementInfo(
                    name=name[:160],
                    control_type=control_type[:60],
                    left=rect.left,
                    top=rect.top,
                    right=rect.right,
                    bottom=rect.bottom,
                )))
            except Exception:
                continue
        return controls

    def find_element(self, name: str, window_title: str | None = None) -> ElementInfo:
        needle = self._clean_name(name)
        if not needle:
            raise ValueError("A non-empty UI element name is required.")

        windows = [self._get_window(window_title)] if window_title else [
            self._window_from_handle(item["handle"]) for item in self.list_windows()
        ]
        matches: list[ElementInfo] = []
        for window in windows:
            try:
                for control in window.descendants():
                    info = control.element_info
                    label = self._clean_name(info.name or "")
                    if label != needle:
                        continue
                    rect = control.rectangle()
                    if rect.width() <= 0 or rect.height() <= 0:
                        continue
                    matches.append(ElementInfo(
                        name=info.name,
                        control_type=info.control_type or "Unknown",
                        left=rect.left,
                        top=rect.top,
                        right=rect.right,
                        bottom=rect.bottom,
                    ))
            except Exception:
                continue

        if not matches:
            raise ValueError(f"Could not find a visible UI element named '{name}'.")
        if len(matches) > 1:
            locations = ", ".join(
                f"{item.name} ({item.control_type})" for item in matches[:5]
            )
            raise ValueError(
                f"Found multiple elements named '{name}'. Specify the window or a more exact label: {locations}."
            )
        return matches[0]

    def _get_window(self, title: str):
        wanted = self._clean_name(title)
        if not wanted:
            raise ValueError("A window title is required.")
        desktop = self._desktop_type(backend="uia")
        matches = []
        for window in desktop.windows():
            try:
                actual = self._clean_name(window.window_text())
                if window.is_visible() and (actual == wanted or wanted in actual):
                    matches.append(window)
            except Exception:
                continue
        if not matches:
            raise ValueError(f"Could not find a visible window matching '{title}'.")
        if len(matches) > 1:
            raise ValueError(f"More than one window matches '{title}'. Be more specific.")
        return matches[0]

    def _window_from_handle(self, handle: int):
        desktop = self._desktop_type(backend="uia")
        return desktop.window(handle=handle)

    @staticmethod
    def _clean_name(value: str) -> str:
        return " ".join(str(value).casefold().split())
