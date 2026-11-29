"""Animated pastel orb. Click it to start or stop listening."""
import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import QWidget


class OrbWidget(QWidget):
    """States: idle, listening, thinking, speaking."""

    clicked = Signal()

    def __init__(self, size: int = 160, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Click to speak, click again to stop")
        self.state = "idle"
        self._start = time.time()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.update)
        self._timer.start(33)              # about 30 frames per second

    def set_state(self, state: str):
        self.state = state

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit()

    def paintEvent(self, event):
        t = time.time() - self._start
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        center = QPointF(self.width() / 2, self.height() / 2)
        base = min(self.width(), self.height()) * 0.30

        # How the orb moves in each state
        if self.state == "listening":
            pulse = 1 + 0.08 * math.sin(t * 6) + 0.04 * math.sin(t * 11)
            ring_speed = 1.4
        elif self.state == "speaking":
            pulse = 1 + 0.07 * abs(math.sin(t * 9)) + 0.05 * abs(math.sin(t * 5.3))
            ring_speed = 1.0
        elif self.state == "thinking":
            pulse = 1 + 0.03 * math.sin(t * 3)
            ring_speed = 0.0
        else:
            pulse = 1 + 0.035 * math.sin(t * 1.6)
            ring_speed = 0.4
        radius = base * pulse

        # Soft glow behind the orb
        glow = QRadialGradient(center, radius * 1.45)
        glow.setColorAt(0.0, QColor(205, 185, 247, 130))
        glow.setColorAt(1.0, QColor(205, 185, 247, 0))
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(glow))
        painter.drawEllipse(center, radius * 1.45, radius * 1.45)

        # Expanding rings
        if ring_speed > 0:
            for i in range(3):
                phase = (t * ring_speed + i / 3) % 1.0
                ring_radius = radius * (1.0 + 0.4 * phase)
                alpha = int(150 * (1 - phase))
                painter.setPen(QPen(QColor(247, 182, 210, alpha), 2))
                painter.setBrush(Qt.NoBrush)
                painter.drawEllipse(center, ring_radius, ring_radius)

        # The orb itself: white, pink, lavender and mint
        body = QRadialGradient(center + QPointF(-radius * 0.3, -radius * 0.35), radius * 1.4)
        body.setColorAt(0.0, QColor(255, 255, 255))
        body.setColorAt(0.30, QColor(249, 213, 236))
        body.setColorAt(0.65, QColor(205, 185, 247))
        body.setColorAt(1.0, QColor(168, 230, 207))
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(body))
        painter.drawEllipse(center, radius, radius)

        # Small shiny highlight
        painter.setBrush(QColor(255, 255, 255, 140))
        painter.drawEllipse(center + QPointF(-radius * 0.35, -radius * 0.4), radius * 0.22, radius * 0.13)

        # Two spinning arcs while thinking
        if self.state == "thinking":
            arc_radius = radius * 1.28
            rect = QRectF(center.x() - arc_radius, center.y() - arc_radius,
                          arc_radius * 2, arc_radius * 2)
            painter.setPen(QPen(QColor(205, 185, 247), 4, Qt.SolidLine, Qt.RoundCap))
            painter.setBrush(Qt.NoBrush)
            start = int(-t * 220 * 16)       # Qt measures angles in 1/16 of a degree
            painter.drawArc(rect, start, 100 * 16)
            painter.drawArc(rect, start + 180 * 16, 100 * 16)