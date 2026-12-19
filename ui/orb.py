from __future__ import annotations

import math
import time
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QPoint, QRectF, Signal, QPropertyAnimation, QEasingCurve
from PySide6.QtGui import (
    QColor,
    QConicalGradient,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QWidget


# Motion model ported from the Xevrion Voice Orb reference:
# independent Lissajous paths, mood blending, and asymmetric audio smoothing.
_BLOBS = (
    {"rate": 0.9, "a": 1.0, "b": 1.6, "phase": 0.0, "color": (91, 131, 216), "opacity": 0.88},
    {"rate": 0.7, "a": 1.4, "b": 1.0, "phase": 2.1, "color": (149, 102, 183), "opacity": 0.88},
    {"rate": 1.1, "a": 1.0, "b": 1.3, "phase": 4.2, "color": (117, 183, 204), "opacity": 0.88},
    {"rate": 0.55, "a": 1.7, "b": 1.1, "phase": 5.3, "color": (83, 104, 181), "opacity": 0.70},
)

_MOODS = {
    "idle": (0.42, 0.30),
    "listening": (0.22, 0.15),
    "thinking": (0.50, 0.18),
    "working": (0.32, 0.17),
}

_ATTACK = 7.0
_RELEASE = 2.8


class MagicArrowOrb(QWidget):
    """Floating glass orb with Xevrion-style fluid mist and a separate idle cursor."""

    wake_requested = Signal()

    def __init__(self, cursor_svg: Path):
        super().__init__()
        self.setWindowTitle("Magic Arrow")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setMouseTracking(True)

        self._renderer = QSvgRenderer(str(cursor_svg))
        self._expanded = False
        self._sleeping = False
        self._size_animation: QPropertyAnimation | None = None
        self._drag_offset: QPoint | None = None
        self._press_global: QPoint | None = None

        self._mode = "idle"
        self._mouse_control_active = False
        self._voice_target = 0.0
        self._level = 0.0
        self._time = 0.0
        self._speed = _MOODS["idle"][0]
        self._spread = _MOODS["idle"][1]
        self._angles = [blob["phase"] for blob in _BLOBS]
        self._syllable_time = 0.0
        self._speech_target = 0.05
        self._last_frame = time.perf_counter()

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(16)

        self.resize(144, 144)
        self._place_initially()

    def _place_initially(self):
        screen = self.screen()
        if screen is not None:
            area = screen.availableGeometry()
            self.move(area.right() - self.width() - 42, area.bottom() - self.height() - 92)

    def set_sleeping(self, sleeping: bool, animate: bool = True):
        """Shrink to the existing cursor artwork while asleep; restore the orb on wake."""
        sleeping = bool(sleeping)
        if sleeping == self._sleeping:
            return
        self._sleeping = sleeping
        target_size = 72 if sleeping else 144
        current = self.geometry()
        center = current.center()
        target = QRectF(
            center.x() - target_size / 2,
            center.y() - target_size / 2,
            target_size,
            target_size,
        ).toRect()
        if self._size_animation is not None:
            self._size_animation.stop()
        if animate:
            animation = QPropertyAnimation(self, b"geometry", self)
            animation.setDuration(280)
            animation.setStartValue(current)
            animation.setEndValue(target)
            animation.setEasingCurve(QEasingCurve.Type.OutCubic)
            self._size_animation = animation
            animation.start()
        else:
            self.setGeometry(target)
        self.update()

    def set_mode(self, mode: str):
        """Set idle, listening, thinking, working, or completed."""
        normalized = str(mode).lower()
        if normalized == "completed":
            normalized = "idle"
        if normalized == "speaking":
            normalized = "working"
        if normalized not in _MOODS:
            return
        self._mode = normalized
        if normalized != "listening":
            self._voice_target = 0.0
        self.update()

    def set_voice_level(self, level: float):
        """Feed normalized microphone RMS/energy (0.0 to 1.0)."""
        try:
            self._voice_target = max(0.0, min(1.0, float(level)))
        except (TypeError, ValueError):
            self._voice_target = 0.0

    def set_mouse_control_active(self, active: bool):
        """Hide the decorative idle arrow while the real Windows cursor is in control."""
        self._mouse_control_active = bool(active)
        self.update()

    def _read_activity(self, dt: float) -> float:
        if self._mode == "listening":
            return self._voice_target
        if self._mode == "thinking":
            return 0.14 + 0.08 * math.sin(self._time * 3.2)
        if self._mode == "working":
            self._syllable_time -= dt
            if self._syllable_time <= 0:
                pause = math.sin(self._time * 1.71) > 0.78
                self._syllable_time = 0.38 if pause else 0.22
                self._speech_target = 0.05 if pause else 0.35 + 0.5 * (
                    0.5 + 0.5 * math.sin(self._time * 4.7)
                )
            return self._speech_target
        return 0.06 + 0.04 * math.sin(self._time * 1.3)

    def _tick(self):
        now = time.perf_counter()
        dt = min(max(now - self._last_frame, 0.0), 1.0 / 30.0)
        self._last_frame = now
        if dt <= 0:
            return

        self._time += dt
        target_speed, target_spread = _MOODS[self._mode]
        mood_ease = 1.0 - math.exp(-1.6 * dt)
        self._speed += (target_speed - self._speed) * mood_ease
        self._spread += (target_spread - self._spread) * mood_ease

        wanted = max(0.0, min(1.0, self._read_activity(dt)))
        smoothing = _ATTACK if wanted > self._level else _RELEASE
        self._level += (wanted - self._level) * (1.0 - math.exp(-smoothing * dt))

        for i, blob in enumerate(_BLOBS):
            self._angles[i] += dt * self._speed * blob["rate"]

        self.update()

    def _toggle_expanded(self):
        self._expanded = not self._expanded
        self.resize(220 if self._expanded else 144, 220 if self._expanded else 144)
        self.update()

    @staticmethod
    def _mist_color(rgb: tuple[int, int, int], alpha: int) -> QColor:
        return QColor(rgb[0], rgb[1], rgb[2], max(0, min(255, alpha)))

    def _paint_mist(self, p: QPainter, cx: float, cy: float, radius: float):
        # Clip every light layer to the sphere. Radial falloff gives the same
        # soft, blurred-together mist without an expensive per-frame blur pass.
        clip = QPainterPath()
        clip.addEllipse(QRectF(cx - radius, cy - radius, radius * 2, radius * 2))
        p.save()
        p.setClipPath(clip)

        # Voice level changes the mist's travel distance and volume, while
        # leaving the calm idle composition exactly as it was.
        voice_motion = self._level if self._mode == "listening" else 0.0
        blob_size = radius * (1.24 + voice_motion * 0.10)
        for i, blob in enumerate(_BLOBS):
            angle = self._angles[i]
            orbit = (self._spread + voice_motion * 0.16) * radius * 2.0
            x = cx + math.cos(angle * blob["a"]) * orbit
            y = cy + math.sin(angle * blob["b"]) * orbit
            scale = 1.0 + voice_motion * (0.42 if i % 2 else 0.30)
            blob_radius = blob_size * scale * 0.5

            gradient = QRadialGradient(x, y, blob_radius)
            r, g, b = blob["color"]
            alpha_boost = 1.0 + voice_motion * 0.22
            gradient.setColorAt(0.0, self._mist_color((r, g, b), int(158 * blob["opacity"] * alpha_boost)))
            gradient.setColorAt(0.34, self._mist_color((r, g, b), int(104 * blob["opacity"] * alpha_boost)))
            gradient.setColorAt(0.68, self._mist_color((r, g, b), int(30 * blob["opacity"] * alpha_boost)))
            gradient.setColorAt(1.0, QColor(r, g, b, 0))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(gradient)
            p.drawEllipse(QRectF(x - blob_radius, y - blob_radius, blob_radius * 2, blob_radius * 2))

        # A restrained central haze keeps the layers visually unified.
        core = QRadialGradient(cx - radius * 0.08, cy - radius * 0.12, radius * 0.92)
        core.setColorAt(0.0, QColor(105, 158, 245, 42))
        core.setColorAt(0.62, QColor(91, 119, 220, 24))
        core.setColorAt(1.0, QColor(70, 85, 150, 0))
        p.setBrush(core)
        p.drawEllipse(QRectF(cx - radius, cy - radius, radius * 2, radius * 2))
        p.restore()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        if self._sleeping:
            # Sleep keeps the orb visible, reducing its actual glass diameter
            # to the cursor artwork's 39px height. The arrow stays full-size.
            cx = self.width() / 2
            cy = self.height() / 2
            radius = 19.5

            halo_radius = 31.0
            halo = QRadialGradient(cx, cy, halo_radius)
            halo.setColorAt(0.0, QColor(0, 195, 255, 0))
            halo.setColorAt(0.58, QColor(0, 195, 255, 28))
            halo.setColorAt(0.82, QColor(0, 195, 255, 10))
            halo.setColorAt(1.0, QColor(0, 195, 255, 0))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(halo)
            p.drawEllipse(QRectF(cx - halo_radius, cy - halo_radius, halo_radius * 2, halo_radius * 2))

            orb = QRectF(cx - radius, cy - radius, radius * 2, radius * 2)
            body = QRadialGradient(cx - radius * 0.28, cy - radius * 0.34, radius * 1.52)
            body.setColorAt(0.0, QColor(34, 45, 76, 240))
            body.setColorAt(0.62, QColor(19, 25, 48, 248))
            body.setColorAt(1.0, QColor(9, 12, 25, 252))
            p.setBrush(body)
            p.setPen(QPen(QColor(188, 205, 241, 55), 0.8))
            p.drawEllipse(orb)

            self._paint_mist(p, cx, cy, radius)

            shell = QLinearGradient(cx, cy - radius, cx, cy + radius)
            shell.setColorAt(0.0, QColor(255, 255, 255, 38))
            shell.setColorAt(0.35, QColor(220, 231, 255, 5))
            shell.setColorAt(0.72, QColor(9, 13, 28, 30))
            shell.setColorAt(1.0, QColor(4, 7, 18, 112))
            p.setBrush(shell)
            p.setPen(QPen(QColor(223, 232, 255, 55), 1.0))
            p.drawEllipse(orb.adjusted(0.5, 0.5, -0.5, -0.5))

            if self._renderer.isValid() and not self._mouse_control_active:
                arrow_size = 39
                self._renderer.render(
                    p,
                    QRectF(
                        cx - arrow_size / 2 + 1,
                        cy - arrow_size / 2 + 1,
                        arrow_size,
                        arrow_size,
                    ),
                )
            p.end()
            return

        cx = self.width() / 2
        cy = 82 if self._expanded else self.height() / 2
        level = self._level if self._mode == "listening" else 0.0
        # A restrained physical pulse, visible at speech peaks without
        # changing the orb's idle dimensions or silhouette.
        radius = 39.0 * (1.0 + level * 0.075)

        # Two slow, translucent rings carry energy outward from the orb.
        for i in range(2):
            ring_scale = 1.06 + i * 0.07 + level * (0.14 + i * 0.10)
            ring = QRectF(
                cx - radius * ring_scale,
                cy - radius * ring_scale,
                radius * 2 * ring_scale,
                radius * 2 * ring_scale,
            )
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(178, 191, 230, int(84 + level * 105 - i * 30)), 1.0 + level * 0.6))
            p.drawEllipse(ring)

        # Soft electric-cyan aura. The gradient and its drawing bounds use
        # the same radius so the fade reaches true transparency at every edge.
        # The orb body is painted over its inner half, leaving a smooth halo
        # that is strongest beside the glass and gently disappears outward.
        halo_radius = radius * 1.92
        halo = QRadialGradient(cx, cy, halo_radius)
        halo.setColorAt(0.0, QColor(0, 195, 255, 0))
        halo.setColorAt(0.48, QColor(0, 195, 255, 0))
        halo.setColorAt(0.52, QColor(0, 195, 255, 38))
        halo.setColorAt(0.62, QColor(0, 195, 255, 27))
        halo.setColorAt(0.76, QColor(0, 195, 255, 13))
        halo.setColorAt(0.90, QColor(0, 195, 255, 3))
        halo.setColorAt(1.0, QColor(0, 195, 255, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(halo)
        p.drawEllipse(QRectF(cx - halo_radius, cy - halo_radius, halo_radius * 2, halo_radius * 2))

        # Ambient bloom.
        bloom = QRadialGradient(cx, cy, radius * 1.58)
        bloom.setColorAt(0.0, QColor(91, 124, 204, 32))
        bloom.setColorAt(0.52, QColor(92, 83, 171, 19))
        bloom.setColorAt(1.0, QColor(72, 77, 145, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(bloom)
        p.drawEllipse(QRectF(cx - radius * 1.58, cy - radius * 1.58, radius * 3.16, radius * 3.16))

        orb = QRectF(cx - radius, cy - radius, radius * 2, radius * 2)
        body = QRadialGradient(cx - radius * 0.28, cy - radius * 0.34, radius * 1.52)
        body.setColorAt(0.0, QColor(34, 45, 76, 240))
        body.setColorAt(0.62, QColor(19, 25, 48, 248))
        body.setColorAt(1.0, QColor(9, 12, 25, 252))
        p.setBrush(body)
        p.setPen(QPen(QColor(188, 205, 241, 34), 0.8))
        p.drawEllipse(orb)

        self._paint_mist(p, cx, cy, radius)

        # Glass shell: upper specular edge and a shaded lower hemisphere.
        shell = QLinearGradient(cx, cy - radius, cx, cy + radius)
        shell.setColorAt(0.0, QColor(255, 255, 255, 38))
        shell.setColorAt(0.35, QColor(220, 231, 255, 5))
        shell.setColorAt(0.72, QColor(9, 13, 28, 30))
        shell.setColorAt(1.0, QColor(4, 7, 18, 112))
        p.setBrush(shell)
        p.setPen(QPen(QColor(223, 232, 255, 42), 1.0))
        p.drawEllipse(orb.adjusted(1, 1, -1, -1))

        highlight = QRadialGradient(cx - radius * 0.28, cy - radius * 0.77, radius * 0.58)
        highlight.setColorAt(0.0, QColor(255, 255, 255, 62))
        highlight.setColorAt(0.35, QColor(223, 236, 255, 22))
        highlight.setColorAt(1.0, QColor(220, 235, 255, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(highlight)
        p.drawEllipse(QRectF(cx - radius * 0.86, cy - radius * 1.03, radius * 1.25, radius * 0.7))

        # A faint moving highlight gives thinking a shared, slow swirl.
        if self._mode == "thinking":
            angle = self._time * 0.72
            dx = math.cos(angle) * radius * 0.78
            dy = math.sin(angle) * radius * 0.78
            glint = QRadialGradient(cx + dx, cy + dy, radius * 0.25)
            glint.setColorAt(0.0, QColor(205, 220, 255, 42))
            glint.setColorAt(1.0, QColor(150, 170, 255, 0))
            p.setBrush(glint)
            p.drawEllipse(QRectF(cx + dx - radius * 0.25, cy + dy - radius * 0.25, radius * 0.5, radius * 0.5))

        # Decorative cyan cursor belongs to idle only. Real cursor control is
        # an independent system layer and never gets replaced by this artwork.
        if self._mode == "idle" and not self._mouse_control_active and self._renderer.isValid():
            arrow_size = 39
            self._renderer.render(
                p,
                QRectF(cx - arrow_size / 2 + 1, cy - arrow_size / 2 + 1, arrow_size, arrow_size),
            )

        if self._expanded:
            self._paint_panel(p, 145)
        p.end()

    def _paint_panel(self, p: QPainter, top: float):
        panel = QRectF(8, top, self.width() - 16, 88)
        path = QPainterPath()
        path.addRoundedRect(panel, 19, 19)
        p.setPen(QPen(QColor(173, 190, 232, 66), 1))
        p.setBrush(QColor(12, 16, 31, 224))
        p.drawPath(path)

        p.setPen(QColor(239, 245, 255, 238))
        p.setFont(QFont("Segoe UI", 9, QFont.Weight.DemiBold))
        p.drawText(QRectF(22, top + 14, panel.width() - 40, 18), Qt.AlignmentFlag.AlignLeft, "MAGIC ARROW")

        p.setPen(QColor(174, 190, 221, 225))
        p.setFont(QFont("Segoe UI", 8))
        status = {
            "idle": "Ready when you are",
            "listening": "Listening…",
            "thinking": "Thinking…",
            "working": "Working…",
        }[self._mode]
        p.drawText(QRectF(22, top + 42, panel.width() - 40, 16), Qt.AlignmentFlag.AlignLeft, status)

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
            if moved < 8 and self._sleeping:
                self.wake_requested.emit()
            event.accept()
