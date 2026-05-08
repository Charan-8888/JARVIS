"""
JARVIS – Custom PyQt5 Widgets
Reusable UI components for the dashboard.
"""

from PyQt5.QtWidgets import (
    QWidget, QLabel, QHBoxLayout, QVBoxLayout,
    QTextEdit, QFrame, QSizePolicy, QPushButton,
)
from PyQt5.QtCore import Qt, QTimer, QPropertyAnimation, QEasingCurve, pyqtProperty
from PyQt5.QtGui import (
    QColor, QPainter, QPen, QBrush, QFont, QPainterPath,
    QLinearGradient, QRadialGradient,
)
import math
import time


# ── Colour palette ────────────────────────────────────────
C_BG        = "#0a0e1a"
C_PANEL     = "#0f1629"
C_BORDER    = "#1e2d4a"
C_ACCENT    = "#00d4ff"
C_ACCENT2   = "#7b2fff"
C_GREEN     = "#00ff88"
C_RED       = "#ff3366"
C_TEXT      = "#e0eaff"
C_MUTED     = "#4a5a7a"


# ── Animated orb (pulse indicator) ───────────────────────
class OrbWidget(QWidget):
    """Animated glowing orb — changes colour with JARVIS state."""

    STATES = {
        "idle":       ("#1e2d4a", "#00d4ff"),
        "listening":  ("#002244", "#00ff88"),
        "thinking":   ("#1a0033", "#7b2fff"),
        "speaking":   ("#001a33", "#00d4ff"),
        "error":      ("#330011", "#ff3366"),
    }

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(180, 180)
        self._state  = "idle"
        self._phase  = 0.0
        self._timer  = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(30)   # ~33 fps

    def set_state(self, state: str):
        self._state = state if state in self.STATES else "idle"
        self.update()

    def _tick(self):
        self._phase += 0.05
        self.update()

    def paintEvent(self, event):
        p   = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        cx  = self.width()  // 2
        cy  = self.height() // 2
        r   = 60

        core_hex, glow_hex = self.STATES[self._state]
        glow_col  = QColor(glow_hex)
        core_col  = QColor(core_hex)

        # Outer pulsing glow
        pulse = 0.7 + 0.3 * math.sin(self._phase)
        for i in range(5, 0, -1):
            alpha = int(40 * pulse * (i / 5))
            ring_col = QColor(glow_col)
            ring_col.setAlpha(alpha)
            p.setBrush(QBrush(ring_col))
            p.setPen(Qt.NoPen)
            offset = (6 - i) * 8
            p.drawEllipse(cx - r - offset, cy - r - offset,
                          2 * (r + offset), 2 * (r + offset))

        # Core radial gradient
        grad = QRadialGradient(cx, cy, r)
        bright = QColor(glow_col)
        bright.setAlpha(255)
        grad.setColorAt(0.0, bright)
        grad.setColorAt(0.5, QColor(glow_col.red(), glow_col.green(), glow_col.blue(), 180))
        grad.setColorAt(1.0, QColor(core_col))
        p.setBrush(QBrush(grad))
        p.setPen(Qt.NoPen)
        p.drawEllipse(cx - r, cy - r, 2 * r, 2 * r)

        # Inner highlight
        hl = QRadialGradient(cx - r // 3, cy - r // 3, r // 2)
        hl.setColorAt(0, QColor(255, 255, 255, 80))
        hl.setColorAt(1, QColor(255, 255, 255, 0))
        p.setBrush(QBrush(hl))
        p.drawEllipse(cx - r, cy - r, 2 * r, 2 * r)


# ── Audio waveform bar ────────────────────────────────────
class WaveformWidget(QWidget):
    """Animated audio waveform bars shown when listening."""

    def __init__(self, bars=20, parent=None):
        super().__init__(parent)
        self.bars    = bars
        self._heights = [0.1] * bars
        self._active  = False
        self._phase   = 0.0
        self._timer   = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(40)
        self.setFixedHeight(60)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def set_active(self, active: bool):
        self._active = active

    def _tick(self):
        self._phase += 0.15
        if self._active:
            import random
            for i in range(self.bars):
                wave = math.sin(self._phase + i * 0.4) * 0.4 + 0.5
                self._heights[i] = wave * (0.5 + random.random() * 0.5)
        else:
            for i in range(self.bars):
                self._heights[i] *= 0.85
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w  = self.width()
        h  = self.height()
        bw = w / self.bars
        color = QColor(C_ACCENT)

        for i, ht in enumerate(self._heights):
            bar_h = int(ht * h * 0.9)
            x     = int(i * bw + bw * 0.15)
            bw_px = max(2, int(bw * 0.7))
            y     = (h - bar_h) // 2

            alpha = int(80 + 175 * ht)
            bar_color = QColor(color)
            bar_color.setAlpha(alpha)

            p.setBrush(QBrush(bar_color))
            p.setPen(Qt.NoPen)
            radius = bw_px // 2
            p.drawRoundedRect(x, y, bw_px, bar_h, radius, radius)


# ── Status badge ──────────────────────────────────────────
class StatusBadge(QLabel):
    """Small coloured pill showing current JARVIS state."""

    COLOURS = {
        "idle":      (C_MUTED,  "IDLE"),
        "listening": (C_GREEN,  "LISTENING"),
        "thinking":  (C_ACCENT2,"THINKING"),
        "speaking":  (C_ACCENT, "SPEAKING"),
        "error":     (C_RED,    "ERROR"),
    }

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAlignment(Qt.AlignCenter)
        self.setFixedHeight(28)
        self.set_state("idle")

    def set_state(self, state: str):
        colour, label = self.COLOURS.get(state, (C_MUTED, state.upper()))
        self.setText(f"● {label}")
        self.setStyleSheet(f"""
            QLabel {{
                color: {colour};
                background: transparent;
                font-family: 'Consolas', monospace;
                font-size: 12px;
                font-weight: bold;
                letter-spacing: 2px;
                padding: 4px 12px;
                border: 1px solid {colour};
                border-radius: 14px;
            }}
        """)


# ── Conversation message bubble ───────────────────────────
class MessageBubble(QFrame):
    """A single chat message displayed in the conversation view."""

    def __init__(self, role: str, text: str, parent=None):
        super().__init__(parent)
        self.setFrameShape(QFrame.NoFrame)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 4, 8, 4)

        is_user = (role == "user")

        label = QLabel()
        label.setText(text)
        label.setWordWrap(True)
        label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        label.setMaximumWidth(520)
        label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)

        if is_user:
            label.setStyleSheet(f"""
                QLabel {{
                    background: #1a2a4a;
                    color: {C_TEXT};
                    border-radius: 12px;
                    padding: 10px 14px;
                    font-size: 13px;
                    border: 1px solid #2a3a5a;
                }}
            """)
            layout.addStretch()
            layout.addWidget(label)
        else:
            label.setStyleSheet(f"""
                QLabel {{
                    background: #0d1e3a;
                    color: {C_ACCENT};
                    border-radius: 12px;
                    padding: 10px 14px;
                    font-size: 13px;
                    border: 1px solid #1a3a5a;
                }}
            """)
            layout.addWidget(label)
            layout.addStretch()


# ── Stat card ─────────────────────────────────────────────
class StatCard(QFrame):
    """Small info card showing a metric (e.g., model name, memory count)."""

    def __init__(self, title: str, value: str = "—", parent=None):
        super().__init__(parent)
        self.setFrameShape(QFrame.NoFrame)
        self.setStyleSheet(f"""
            QFrame {{
                background: {C_PANEL};
                border: 1px solid {C_BORDER};
                border-radius: 10px;
                padding: 4px;
            }}
        """)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(2)

        self._title_lbl = QLabel(title.upper())
        self._title_lbl.setStyleSheet(f"color:{C_MUTED}; font-size:10px; letter-spacing:1px;")

        self._val_lbl = QLabel(value)
        self._val_lbl.setStyleSheet(f"color:{C_ACCENT}; font-size:15px; font-weight:bold;")

        layout.addWidget(self._title_lbl)
        layout.addWidget(self._val_lbl)

    def set_value(self, value: str):
        self._val_lbl.setText(value)
