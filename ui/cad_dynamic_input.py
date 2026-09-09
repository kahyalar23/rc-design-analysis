"""
AutoCAD-Style Dynamic Input Floating HUD Widget.
Provides real-time interactive numeric entry for Length (meters) and Angle (degrees)
with Tab switching, Enter submission, and Escape cancellation.
"""

from __future__ import annotations
import math
from typing import Optional, Tuple
from PyQt6.QtCore import Qt, QPoint, pyqtSignal, QRect
from PyQt6.QtWidgets import (
    QWidget, QHBoxLayout, QLabel, QLineEdit, QGraphicsDropShadowEffect
)
from PyQt6.QtGui import QColor, QFont, QKeyEvent


class CadDynamicInputWidget(QWidget):
    """
    Floating HUD widget rendered near cursor while drawing frame members.
    Allows entering exact polar length (m) and angle (deg) using Tab and Enter.
    """
    submitted = pyqtSignal(float, float)  # (length_m, angle_deg)
    cancelled = pyqtSignal()

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.SubWindow)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)

        self._length_locked: bool = False
        self._angle_locked: bool = False
        self._current_length: float = 0.0
        self._current_angle: float = 0.0

        self._init_ui()

    def _init_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 4, 6, 4)
        layout.setSpacing(6)

        # Container styling
        self.setStyleSheet("""
            QWidget {
                background-color: rgba(17, 24, 39, 0.92);
                border: 1.5px solid #06B6D4;
                border-radius: 6px;
                color: #FFFFFF;
                font-family: 'Segoe UI', 'Consolas', monospace;
            }
            QLabel {
                border: none;
                background: transparent;
                font-size: 11px;
                font-weight: bold;
                color: #9CA3AF;
            }
            QLineEdit {
                background-color: #1F2937;
                border: 1px solid #374151;
                border-radius: 4px;
                padding: 2px 6px;
                font-size: 12px;
                font-weight: bold;
                color: #38BDF8;
                min-width: 60px;
                max-width: 75px;
            }
            QLineEdit:focus {
                border: 1.5px solid #F59E0B;
                background-color: #111827;
                color: #FBBF24;
            }
        """)

        # Drop shadow effect
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(12)
        shadow.setColor(QColor(0, 0, 0, 160))
        shadow.setOffset(2, 3)
        self.setGraphicsEffect(shadow)

        # Length Field
        self.lbl_len = QLabel("L:")
        layout.addWidget(self.lbl_len)

        self.edit_len = QLineEdit()
        self.edit_len.setPlaceholderText("0.00m")
        self.edit_len.setAlignment(Qt.AlignmentFlag.AlignRight)
        layout.addWidget(self.edit_len)

        # Angle Field
        self.lbl_ang = QLabel("∠:")
        layout.addWidget(self.lbl_ang)

        self.edit_ang = QLineEdit()
        self.edit_ang.setPlaceholderText("0.0°")
        self.edit_ang.setAlignment(Qt.AlignmentFlag.AlignRight)
        layout.addWidget(self.edit_ang)

        # Track user manual edits to avoid mouse overwrite
        self.edit_len.textEdited.connect(self._on_len_edited)
        self.edit_ang.textEdited.connect(self._on_ang_edited)

    def _on_len_edited(self, text: str):
        self._length_locked = True

    def _on_ang_edited(self, text: str):
        self._angle_locked = True

    def reset_locks(self):
        """Reset manual edit locks so mouse move updates values."""
        self._length_locked = False
        self._angle_locked = False

    def update_from_mouse(self, length_m: float, angle_deg: float):
        """Called on mouse move when drawing to reflect current polar offset."""
        self._current_length = length_m
        self._current_angle = angle_deg % 360.0

        if not self._length_locked and not self.edit_len.hasFocus():
            self.edit_len.setText(f"{length_m:.2f}")

        if not self._angle_locked and not self.edit_ang.hasFocus():
            self.edit_ang.setText(f"{self._current_angle:.1f}°")

    def show_near_cursor(self, cursor_pos: QPoint, parent_rect: QRect):
        """Position HUD near cursor while keeping it inside the parent viewport."""
        hud_w = self.sizeHint().width() + 10
        hud_h = self.sizeHint().height() + 10

        target_x = cursor_pos.x() + 22
        target_y = cursor_pos.y() + 22

        if target_x + hud_w > parent_rect.width():
            target_x = cursor_pos.x() - hud_w - 12
        if target_y + hud_h > parent_rect.height():
            target_y = cursor_pos.y() - hud_h - 12

        self.move(max(8, target_x), max(8, target_y))
        if not self.isVisible():
            self.show()
            self.raise_()

    def focus_length(self):
        """Sets focus to length box and selects all text."""
        self.edit_len.setFocus()
        self.edit_len.selectAll()

    def focus_angle(self):
        """Sets focus to angle box and selects all text."""
        self.edit_ang.setFocus()
        self.edit_ang.selectAll()

    def get_parsed_values(self) -> Optional[Tuple[float, float]]:
        """Parses length and angle from text inputs."""
        try:
            len_str = self.edit_len.text().replace("m", "").replace(",", ".").strip()
            ang_str = self.edit_ang.text().replace("°", "").replace(",", ".").strip()

            L = float(len_str) if len_str else self._current_length
            A = float(ang_str) if ang_str else self._current_angle

            if L <= 1e-4:
                return None
            return L, A % 360.0
        except ValueError:
            return None

    def keyPressEvent(self, event: QKeyEvent):
        if event.key() == Qt.Key.Key_Tab:
            # AutoCAD Tab behavior: Toggle between Length and Angle entry
            if self.edit_len.hasFocus():
                self.focus_angle()
            else:
                self.focus_length()
            event.accept()
            return
        elif event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            vals = self.get_parsed_values()
            if vals:
                self.submitted.emit(vals[0], vals[1])
            event.accept()
            return
        elif event.key() == Qt.Key.Key_Escape:
            self.cancelled.emit()
            event.accept()
            return
        super().keyPressEvent(event)
