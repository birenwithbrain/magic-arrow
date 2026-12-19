
from __future__ import annotations

from PySide6.QtCore import (
    Qt,
    QRect,
    QRectF,
    QTimer,
    QPropertyAnimation,
    QParallelAnimationGroup,
    QEasingCurve,
)
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget, QGraphicsOpacityEffect


class ConversationPill(QWidget):
    """Animated conversation pill anchored below the orb."""

    def __init__(self, orb: QWidget):
        super().__init__(None)
        self.orb = orb
        self.role = "MAGIC ARROW"
        self.message = ""
        self._user_message = False
        self._animation = None
        self._is_closing = False

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)

        self._opacity = QGraphicsOpacityEffect(self)
        self._opacity.setOpacity(1.0)
        self.setGraphicsEffect(self._opacity)

        self._dismiss = QTimer(self)
        self._dismiss.setSingleShot(True)
        self._dismiss.timeout.connect(self._animate_out)

    def show_status(self, message: str) -> None:
        self._set_content("MAGIC ARROW", message, False, timeout=0)

    def show_message(self, role: str, message: str) -> None:
        is_user = role.strip().lower() in {"you", "user"}
        title = "YOU" if is_user else "MAGIC ARROW"
        self._set_content(title, message, is_user, timeout=9000)

    def _target_geometry(self) -> QRect:
        title_font = QFont("Segoe UI", 8, QFont.Weight.DemiBold)
        body_font = QFont("Segoe UI", 9)
        body_metrics = QFontMetrics(body_font)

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

        orb_rect = self.orb.frameGeometry()
        x = orb_rect.center().x() - pill_width // 2
        y = orb_rect.top() + 130

        screen = self.orb.screen()
        if screen is not None:
            area = screen.availableGeometry()
            x = max(area.left() + 8, min(x, area.right() - pill_width - 8))
            y = min(y, area.bottom() - pill_height - 8)

        return QRect(x, y, pill_width, pill_height)

    def _collapsed_geometry(self) -> QRect:
        orb_rect = self.orb.frameGeometry()
        width, height = 40, 12

        x = orb_rect.center().x() - width // 2
        y = orb_rect.top() + 110

        screen = self.orb.screen()
        if screen is not None:
            area = screen.availableGeometry()
            y = min(y, area.bottom() - height - 8)

        return QRect(x, y, width, height)

    def _animate(self, target: QRect, opacity: float, duration: int,
                 easing=QEasingCurve.Type.OutCubic, hide_after=False):
        if self._animation is not None:
            self._animation.stop()
            self._animation.deleteLater()

        group = QParallelAnimationGroup(self)

        geometry_animation = QPropertyAnimation(self, b"geometry")
        geometry_animation.setDuration(duration)
        geometry_animation.setStartValue(self.geometry())
        geometry_animation.setEndValue(target)
        geometry_animation.setEasingCurve(easing)

        opacity_animation = QPropertyAnimation(self._opacity, b"opacity")
        opacity_animation.setDuration(duration)
        opacity_animation.setStartValue(self._opacity.opacity())
        opacity_animation.setEndValue(opacity)
        opacity_animation.setEasingCurve(easing)

        group.addAnimation(geometry_animation)
        group.addAnimation(opacity_animation)

        self._animation = group
        self._is_closing = hide_after

        if hide_after:
            group.finished.connect(self._finish_close)

        group.start()

    def _finish_close(self):
        self.hide()
        self._opacity.setOpacity(1.0)
        self._is_closing = False

    def _set_content(self, role: str, message: str,
                     user_message: bool, timeout: int):
        self._dismiss.stop()

        self.role = role
        self.message = str(message).strip()
        self._user_message = user_message

        target = self._target_geometry()

        if not self.isVisible():
            self.setGeometry(self._collapsed_geometry())
            self._opacity.setOpacity(0.0)
            self.show()
            self.raise_()

            self._animate(
                target,
                1.0,
                320,
                QEasingCurve.Type.OutCubic,
            )
        else:
            self.raise_()
            self._animate(
                target,
                1.0,
                240,
                QEasingCurve.Type.OutCubic,
            )

        self.update()

        if timeout:
            self._dismiss.start(timeout)

    def dismiss(self) -> None:
        """Close the pill when the current interaction ends without a result."""
        self._dismiss.stop()
        self._animate_out()

    def _animate_out(self):
        if not self.isVisible():
            return

        self._animate(
            self._collapsed_geometry(),
            0.0,
            260,
            QEasingCurve.Type.InCubic,
            hide_after=True,
        )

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
        p.setPen(
            QColor(151, 205, 255, 230)
            if not self._user_message
            else QColor(181, 190, 213, 220)
        )
        p.drawText(
            QRectF(18, 11, self.width() - 36, 15),
            Qt.AlignmentFlag.AlignLeft,
            self.role,
        )

        p.setFont(body_font)
        p.setPen(
            QColor(239, 245, 255, 238)
            if not self._user_message
            else QColor(205, 214, 232, 230)
        )
        p.drawText(
            QRectF(18, 31, self.width() - 36, self.height() - 40),
            Qt.AlignmentFlag.AlignLeft
            | Qt.AlignmentFlag.AlignTop
            | Qt.TextFlag.TextWordWrap,
            self.message,
        )

        p.end()
