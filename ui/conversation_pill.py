from __future__ import annotations

from PySide6.QtCore import Qt, QRectF, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget


class ConversationPill(QWidget):
    """Small, automatically appearing conversation pill anchored below the orb."""

    def __init__(self, orb: QWidget):
        super().__init__(None)
        self.orb = orb
        self.role = "MAGIC ARROW"
        self.message = ""
        self._user_message = False

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)

        self._dismiss = QTimer(self)
        self._dismiss.setSingleShot(True)
        self._dismiss.timeout.connect(self.hide)

    def show_status(self, message: str) -> None:
        self._set_content("MAGIC ARROW", message, False, timeout=0)

    def show_message(self, role: str, message: str) -> None:
        is_user = role.strip().lower() in {"you", "user"}
        title = "YOU" if is_user else "MAGIC ARROW"
        self._set_content(title, message, is_user, timeout=9000)

    def _set_content(self, role: str, message: str, user_message: bool, timeout: int):
        self._dismiss.stop()
        self.role = role
        self.message = str(message).strip()
        self._user_message = user_message

        title_font = QFont("Segoe UI", 8, QFont.Weight.DemiBold)
        body_font = QFont("Segoe UI", 9)
        title_metrics = QFontMetrics(title_font)
        body_metrics = QFontMetrics(body_font)

        max_text_width = 306
        text_rect = body_metrics.boundingRect(
            0, 0, max_text_width, 1000,
            Qt.TextFlag.TextWordWrap | Qt.TextFlag.TextExpandTabs,
            self.message,
        )
        natural_width = body_metrics.horizontalAdvance(self.message) + 34
        pill_width = max(180, min(340, natural_width))
        content_width = pill_width - 34
        text_rect = body_metrics.boundingRect(
            0, 0, content_width, 1000,
            Qt.TextFlag.TextWordWrap | Qt.TextFlag.TextExpandTabs,
            self.message,
        )
        text_height = max(body_metrics.height(), text_rect.height())
        pill_height = max(66, 43 + text_height)

        self.resize(pill_width, pill_height)
        orb_rect = self.orb.frameGeometry()
        x = orb_rect.center().x() - pill_width // 2
        y = orb_rect.top() + 130

        screen = self.orb.screen()
        if screen is not None:
            area = screen.availableGeometry()
            x = max(area.left() + 8, min(x, area.right() - pill_width - 8))
            y = min(y, area.bottom() - pill_height - 8)

        self.move(x, y)
        self.update()
        self.show()
        self.raise_()

        if timeout:
            self._dismiss.start(timeout)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        panel = QRectF(1, 1, self.width() - 2, self.height() - 2)
        path = QPainterPath()
        path.addRoundedRect(panel, 23, 23)

        fill = QColor(12, 16, 31, 226 if not self._user_message else 205)
        edge = QColor(173, 190, 232, 72 if not self._user_message else 42)
        p.setPen(QPen(edge, 1))
        p.setBrush(fill)
        p.drawPath(path)

        title_font = QFont("Segoe UI", 8, QFont.Weight.DemiBold)
        body_font = QFont("Segoe UI", 9)
        p.setFont(title_font)
        p.setPen(QColor(151, 205, 255, 230) if not self._user_message else QColor(181, 190, 213, 220))
        p.drawText(QRectF(18, 11, self.width() - 36, 15), Qt.AlignmentFlag.AlignLeft, self.role)

        p.setFont(body_font)
        p.setPen(QColor(239, 245, 255, 238) if not self._user_message else QColor(205, 214, 232, 230))
        p.drawText(
            QRectF(18, 31, self.width() - 36, self.height() - 40),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap,
            self.message,
        )
        p.end()
