from __future__ import annotations

import math
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QPoint, QRectF
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QRadialGradient, QConicalGradient, QLinearGradient, QFont
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QWidget


class MagicArrowOrb(QWidget):
    """Floating violet glass orb. Cyan cursor artwork appears only during mouse control."""

    def __init__(self, cursor_svg: Path):
        super().__init__()
        self.setWindowTitle("Magic Arrow")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setMouseTracking(True)

        self._renderer = QSvgRenderer(str(cursor_svg))
        self._expanded = False
        self._drag_offset: QPoint | None = None
        self._press_global: QPoint | None = None
        self._phase = 0.0
        self._voice_level = 0.0
        self._voice_target = 0.0
        self._mode = "idle"
        self._mouse_control_active = False

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(16)
        self.resize(148, 148)
        self._place_initially()

    def _place_initially(self):
        screen = self.screen().availableGeometry()
        self.move(screen.right() - self.width() - 42, screen.bottom() - self.height() - 92)

    def _tick(self):
        self._phase += 0.025
        self._voice_level += (self._voice_target - self._voice_level) * 0.16
        self.update()

    def set_voice_level(self, level: float):
        """Feed normalized microphone RMS/energy (0.0 to 1.0)."""
        self._voice_target = max(0.0, min(1.0, float(level)))
        if self._mode not in {"thinking", "working"}:
            self._mode = "listening" if self._voice_target > 0.025 else "idle"

    def set_mode(self, mode: str):
        if mode in {"idle", "listening", "thinking", "working"}:
            self._mode = mode
            if mode != "listening":
                self._voice_target = 0.0
            self.update()

    def set_mouse_control_active(self, active: bool):
        """Show cyan cursor artwork only while the agent controls the mouse."""
        self._mouse_control_active = bool(active)
        self.update()

    def _toggle_expanded(self):
        self._expanded = not self._expanded
        self.resize(264 if self._expanded else 148, 236 if self._expanded else 148)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        cx = self.width() / 2
        cy = 72 if self._expanded else self.height() / 2
        voice = self._voice_level
        breathe = (math.sin(self._phase) + 1.0) * 0.5
        thinking = self._mode == "thinking"
        pulse = 1.0 + voice * 0.075 + breathe * 0.009
        radius = 57 * pulse

        bloom = QRadialGradient(cx, cy, radius * (1.55 + voice * 0.12))
        bloom.setColorAt(0.0, QColor(130, 57, 211, 32 + int(voice * 30)))
        bloom.setColorAt(0.48, QColor(116, 43, 195, 22 + int(voice * 24)))
        bloom.setColorAt(1.0, QColor(91, 34, 155, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(bloom)
        p.drawEllipse(QRectF(cx - radius * 1.55, cy - radius * 1.55, radius * 3.1, radius * 3.1))

        orb = QRectF(cx - radius, cy - radius, radius * 2, radius * 2)
        body = QRadialGradient(cx - radius * .24, cy - radius * .34, radius * 1.5)
        body.setColorAt(0.0, QColor(37, 24, 43, 42))
        body.setColorAt(.58, QColor(15, 11, 22, 75))
        body.setColorAt(1.0, QColor(8, 6, 13, 116))
        p.setBrush(body)
        p.setPen(QPen(QColor(190, 133, 215, 45), 0.9))
        p.drawEllipse(orb)

        rim = QConicalGradient(cx, cy, -90)
        rim.setColorAt(0.00, QColor(255, 191, 225, 155))
        rim.setColorAt(.18, QColor(183, 111, 218, 115))
        rim.setColorAt(.43, QColor(130, 77, 217, 175))
        rim.setColorAt(.68, QColor(204, 157, 255, 238))
        rim.setColorAt(.82, QColor(255, 239, 255, 250))
        rim.setColorAt(1.00, QColor(255, 191, 225, 155))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(rim, 2.0 + voice * 1.2))
        p.drawEllipse(orb.adjusted(1, 1, -1, -1))

        lower = QConicalGradient(cx, cy, 0)
        lower.setColorAt(0.0, QColor(255, 255, 255, 0))
        lower.setColorAt(.20, QColor(224, 190, 255, 70))
        lower.setColorAt(.48, QColor(255, 247, 255, 245))
        lower.setColorAt(.72, QColor(190, 139, 255, 185))
        lower.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.setPen(QPen(lower, 2.3 + voice * 1.4))
        p.drawArc(orb.adjusted(1.8, 1.8, -1.8, -1.8), 198 * 16, 145 * 16)

        sheen = QLinearGradient(cx - 30, cy - radius + 3, cx + 20, cy - radius + 31)
        sheen.setColorAt(0.0, QColor(255, 220, 247, 48))
        sheen.setColorAt(.55, QColor(208, 151, 239, 14))
        sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(sheen)
        p.drawEllipse(QRectF(cx - 36, cy - radius + 5, 72, 22))

        if thinking:
            angle = self._phase * 1.8
            dot_x = cx + math.cos(angle) * (radius + 7)
            dot_y = cy + math.sin(angle) * (radius + 7)
            dot = QRadialGradient(dot_x, dot_y, 11)
            dot.setColorAt(0, QColor(238, 207, 255, 220))
            dot.setColorAt(1, QColor(171, 103, 255, 0))
            p.setBrush(dot)
            p.drawEllipse(QRectF(dot_x - 11, dot_y - 11, 22, 22))

        if self._mouse_control_active and self._renderer.isValid():
            arrow_size = 62
            self._renderer.render(p, QRectF(cx - arrow_size / 2, cy - arrow_size / 2, arrow_size, arrow_size))

        if self._mode == "listening" or voice > 0.015:
            ring = QRectF(orb).adjusted(-5 - voice * 5, -5 - voice * 5, 5 + voice * 5, 5 + voice * 5)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(196, 137, 255, 65 + int(voice * 125)), 1.1 + voice * 1.8))
            p.drawEllipse(ring)

        if self._expanded:
            self._paint_panel(p, cx, 145)
        p.end()

    def _paint_panel(self, p, cx: float, top: float):
        panel = QRectF(8, top, self.width() - 16, 76)
        path = QPainterPath()
        path.addRoundedRect(panel, 19, 19)
        p.setPen(QPen(QColor(194, 151, 224, 82), 1))
        p.setBrush(QColor(15, 10, 22, 205))
        p.drawPath(path)
        p.setPen(QColor(247, 237, 255, 238))
        p.setFont(QFont("Segoe UI", 9, QFont.Weight.DemiBold))
        p.drawText(QRectF(22, top + 13, panel.width() - 40, 18), Qt.AlignmentFlag.AlignLeft, "MAGIC ARROW")
        p.setPen(QColor(198, 177, 211, 220))
        p.setFont(QFont("Segoe UI", 8))
        status = {"idle": "Ready when you are", "listening": "Listening…", "thinking": "Thinking…", "working": "Working…"}.get(self._mode, "Ready")
        p.drawText(QRectF(22, top + 39, panel.width() - 40, 16), Qt.AlignmentFlag.AlignLeft, status)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self._press_global = event.globalPosition().toPoint()
            event.accept()

    def mouseMoveEvent(self, event):
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._drag_offset is not None:
            release = event.globalPosition().toPoint()
            moved = (release - self._press_global).manhattanLength() if self._press_global else 0
            self._drag_offset = None
            self._press_global = None
            if moved < 6:
                self._toggle_expanded()
            event.accept()
