"""
Interactive 2D Cross-Section and Reinforcement Detailing View.
Visualizes concrete section geometry, stirrup cage, longitudinal rebar layout,
and structural detailing annotations for Rectangular, T-Beam, and Circular shapes.
Provides interactive element selector, critical zone / station selector,
and TS 500 / TBDY 2018 capacity checks.
"""

from __future__ import annotations
import math
from typing import Optional, List, Tuple, Dict
from PyQt6.QtCore import Qt, QRectF, QPointF, pyqtSignal
from PyQt6.QtGui import QPainter, QColor, QPen, QBrush, QFont, QPainterPath, QPolygonF, QMouseEvent
from PyQt6.QtWidgets import (
    QWidget, QHBoxLayout, QComboBox, QPushButton, QLabel, QFrame
)

from core.designer import MemberDesignSummary, RebarOption, StirrupOption
from core.frame_model import CrossSection


class SectionDetailView(QWidget):
    """
    Renders detailed RC cross section with rebar arrangement, stirrups, and dimensions.
    Supports:
      - Rectangular beams & columns (b x h)
      - Flanged T-Beams (bw, h, bf, hf) per TS 500
      - Circular Columns (D) per TBDY 2018
      - Multi-section stepped beams and tapered (-kx / +kx) beams
    """

    member_selected = pyqtSignal(int)

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.design_summary: Optional[MemberDesignSummary] = None
        self.summaries: Dict[int, MemberDesignSummary] = {}
        self.active_zone: str = "mid"  # "left", "mid", "right"
        self.view_mode: str = "cross_section"  # "cross_section" or "joint_elevation"
        self.zone_buttons: List[Tuple[QRectF, str]] = []
        self.mode_buttons: List[Tuple[QRectF, str]] = []

        self.color_bg = QColor("#1E222A")
        self.color_concrete = QColor("#374151")
        self.color_concrete_border = QColor("#9CA3AF")
        self.color_stirrup = QColor("#10B981")  # Emerald Green
        self.color_rebar = QColor("#EF4444")    # Red steel
        self.color_rebar_top = QColor("#3B82F6") # Blue top steel
        self.color_dim = QColor("#D1D5DB")

        self._build_top_control_bar()

    def _build_top_control_bar(self):
        """Builds native dark-themed top control bar for member and critical section selection."""
        self.control_bar = QFrame(self)
        self.control_bar.setObjectName("SectionControlBar")
        self.control_bar.setStyleSheet("""
            QFrame#SectionControlBar {
                background-color: #1F2937;
                border-bottom: 2px solid #374151;
            }
            QLabel {
                color: #D1D5DB;
                font-size: 11px;
                font-weight: bold;
            }
            QComboBox {
                background-color: #111827;
                color: #FFFFFF;
                border: 1px solid #4B5563;
                border-radius: 4px;
                padding: 4px 8px;
                font-size: 11px;
                font-weight: bold;
                min-width: 170px;
                max-width: 250px;
            }
            QComboBox::drop-down {
                border: none;
                width: 20px;
            }
            QComboBox QAbstractItemView {
                background-color: #1F2937;
                color: #FFFFFF;
                selection-background-color: #2563EB;
                border: 1px solid #4B5563;
            }
            QPushButton {
                background-color: #374151;
                color: #E5E7EB;
                border: 1px solid #4B5563;
                border-radius: 4px;
                padding: 5px 12px;
                font-size: 11px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #4B5563;
                color: #FFFFFF;
            }
            QPushButton:disabled {
                background-color: #1F2937;
                color: #6B7280;
                border: 1px solid #374151;
            }
        """)

        bar_layout = QHBoxLayout(self.control_bar)
        bar_layout.setContentsMargins(10, 4, 10, 4)
        bar_layout.setSpacing(6)

        # 1. Member Selector Dropdown & Previous/Next buttons
        lbl_mem = QLabel("Eleman:")
        bar_layout.addWidget(lbl_mem)

        self.combo_member = QComboBox()
        self.combo_member.setToolTip("Detayını ve donatılarını görmek istediğiniz kiriş veya kolonu seçin")
        self.combo_member.currentIndexChanged.connect(self._on_combo_member_changed)
        bar_layout.addWidget(self.combo_member)

        self.btn_prev = QPushButton("◀ Önceki")
        self.btn_prev.setToolTip("Önceki elemana geç")
        self.btn_prev.clicked.connect(self._on_prev_clicked)
        bar_layout.addWidget(self.btn_prev)

        self.btn_next = QPushButton("Sonraki ▶")
        self.btn_next.setToolTip("Sonraki elemana geç")
        self.btn_next.clicked.connect(self._on_next_clicked)
        bar_layout.addWidget(self.btn_next)

        # Vertical Separator
        sep1 = QFrame()
        sep1.setFrameShape(QFrame.Shape.VLine)
        sep1.setStyleSheet("color: #4B5563;")
        bar_layout.addWidget(sep1)

        # 2. Critical Zone / Station Selection Buttons
        lbl_zone = QLabel("Konum:")
        bar_layout.addWidget(lbl_zone)

        self.btn_zone_left = QPushButton("Sol")
        self.btn_zone_left.setToolTip("Sol mesnet kritik kesiti, negatif moment çekme donatısı ve sarılma etriyesi")
        self.btn_zone_left.clicked.connect(lambda: self.set_zone("left"))
        bar_layout.addWidget(self.btn_zone_left)

        self.btn_zone_mid = QPushButton("Açıklık")
        self.btn_zone_mid.setToolTip("Açıklık kritik kesiti, pozitif açıklık moment donatısı ve montaj donatısı")
        self.btn_zone_mid.clicked.connect(lambda: self.set_zone("mid"))
        bar_layout.addWidget(self.btn_zone_mid)

        self.btn_zone_right = QPushButton("Sağ")
        self.btn_zone_right.setToolTip("Sağ mesnet kritik kesiti, negatif moment çekme donatısı ve sarılma etriyesi")
        self.btn_zone_right.clicked.connect(lambda: self.set_zone("right"))
        bar_layout.addWidget(self.btn_zone_right)

        # Vertical Separator
        sep2 = QFrame()
        sep2.setFrameShape(QFrame.Shape.VLine)
        sep2.setStyleSheet("color: #4B5563;")
        bar_layout.addWidget(sep2)

        # 3. Mode Buttons
        lbl_mode = QLabel("Görünüm:")
        bar_layout.addWidget(lbl_mode)

        self.btn_mode_sec = QPushButton("Enine Kesit")
        self.btn_mode_sec.setToolTip("2D RC Enine Kesit ve Boyuna/Enine Donatı Detayı")
        self.btn_mode_sec.clicked.connect(lambda: self.set_view_mode("cross_section"))
        bar_layout.addWidget(self.btn_mode_sec)

        self.btn_mode_elev = QPushButton("Boyuna Detay")
        self.btn_mode_elev.setToolTip("Boyuna Açılım, Birleşim Bölgesi, Kancalar ve Kenetlenme Detayı")
        self.btn_mode_elev.clicked.connect(lambda: self.set_view_mode("joint_elevation"))
        bar_layout.addWidget(self.btn_mode_elev)

        bar_layout.addStretch(1)
        self._update_button_styles()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "control_bar"):
            self.control_bar.setGeometry(0, 0, self.width(), 46)

    def set_all_summaries(self, summaries: Dict[int, MemberDesignSummary], active_el_id: Optional[int] = None):
        """Sets all designed members and selects the active one for display."""
        self.summaries = dict(summaries) if summaries else {}

        self.combo_member.blockSignals(True)
        self.combo_member.clear()

        if not self.summaries:
            self.design_summary = None
            self.btn_prev.setEnabled(False)
            self.btn_next.setEnabled(False)
            self.combo_member.blockSignals(False)
            self._update_button_styles()
            self.update()
            return

        el_ids = list(self.summaries.keys())
        active_idx = 0

        for idx, el_id in enumerate(el_ids):
            des = self.summaries[el_id]
            el_type_tr = "Kiriş" if des.element_type == "beam" else "Kolon"

            if des.is_multi_section:
                sec_l = des.get_section_for_zone("left")
                sec_m = des.get_section_for_zone("mid")
                sec_r = des.get_section_for_zone("right")
                sec_name = f"Kademeli ({sec_l.b:.0f}x{sec_l.h:.0f} / {sec_m.b:.0f}x{sec_m.h:.0f} / {sec_r.b:.0f}x{sec_r.h:.0f})"
            elif des.is_tapered:
                sec_name = f"Kamalı ({des.section.b:.0f}x{des.h_start:.0f}➔{des.h_end:.0f})"
            else:
                sec_name = des.section.name or f"{des.section.b:.0f}x{des.section.h:.0f}"

            if des.overall_status == "PASS":
                status_tag = "✓ PASS"
            else:
                reason = des.fail_reason_short or "Yetersiz"
                status_tag = f"⚠ FAIL: {reason}"

            item_text = f"E{el_id}: {el_type_tr} {sec_name} — {status_tag}"
            self.combo_member.addItem(item_text, el_id)

            if active_el_id is not None and el_id == active_el_id:
                active_idx = idx

        self.combo_member.setCurrentIndex(active_idx)
        self.combo_member.blockSignals(False)

        chosen_el_id = self.combo_member.currentData()
        if chosen_el_id in self.summaries:
            self.design_summary = self.summaries[chosen_el_id]
        else:
            self.design_summary = self.summaries[el_ids[0]] if el_ids else None

        self._update_nav_buttons()
        self._refresh_zone_buttons_text()
        self._update_button_styles()
        self.update()

    def set_member_summary(self, summary: Optional[MemberDesignSummary]):
        """Backwards-compatible setter for a single member summary."""
        if summary is not None:
            self.summaries[summary.element_id] = summary
            self.set_all_summaries(self.summaries, summary.element_id)
        else:
            self.design_summary = None
            self.update()

    def _on_combo_member_changed(self, index: int):
        el_id = self.combo_member.currentData()
        if el_id is not None and el_id in self.summaries:
            self.design_summary = self.summaries[el_id]
            self._update_nav_buttons()
            self._refresh_zone_buttons_text()
            self._update_button_styles()
            self.update()
            self.member_selected.emit(el_id)

    def _on_prev_clicked(self):
        idx = self.combo_member.currentIndex()
        if idx > 0:
            self.combo_member.setCurrentIndex(idx - 1)

    def _on_next_clicked(self):
        idx = self.combo_member.currentIndex()
        if idx < self.combo_member.count() - 1:
            self.combo_member.setCurrentIndex(idx + 1)

    def _update_nav_buttons(self):
        idx = self.combo_member.currentIndex()
        tot = self.combo_member.count()
        self.btn_prev.setEnabled(idx > 0)
        self.btn_next.setEnabled(idx < tot - 1)

    def _refresh_zone_buttons_text(self):
        if not self.design_summary:
            return
        des = self.design_summary
        if des.element_type == "column":
            self.btn_zone_left.setText("Alt Sarılma")
            self.btn_zone_mid.setText("Orta Bölge")
            self.btn_zone_right.setText("Üst Sarılma")
        else:
            sec_l = des.get_section_for_zone("left")
            sec_m = des.get_section_for_zone("mid")
            sec_r = des.get_section_for_zone("right")
            self.btn_zone_left.setText(f"Sol ({sec_l.b:.0f}x{sec_l.h:.0f})")
            self.btn_zone_mid.setText(f"Açıklık ({sec_m.b:.0f}x{sec_m.h:.0f})")
            self.btn_zone_right.setText(f"Sağ ({sec_r.b:.0f}x{sec_r.h:.0f})")

    def _update_button_styles(self):
        active_style = "background-color: #2563EB; color: #FFFFFF; font-weight: bold; border: 1.5px solid #60A5FA; border-radius: 4px; padding: 4px 8px;"
        inactive_style = "background-color: #374151; color: #E5E7EB; font-weight: bold; border: 1px solid #4B5563; border-radius: 4px; padding: 4px 8px;"

        self.btn_zone_left.setStyleSheet(active_style if self.active_zone == "left" else inactive_style)
        self.btn_zone_mid.setStyleSheet(active_style if self.active_zone == "mid" else inactive_style)
        self.btn_zone_right.setStyleSheet(active_style if self.active_zone == "right" else inactive_style)

        self.btn_mode_sec.setStyleSheet(active_style if self.view_mode == "cross_section" else inactive_style)
        self.btn_mode_elev.setStyleSheet(active_style if self.view_mode == "joint_elevation" else inactive_style)

    def set_zone(self, zone: str):
        """Switches the active displayed critical zone ('left', 'mid', 'right')."""
        if zone in ("left", "mid", "right"):
            self.active_zone = zone
            self._update_button_styles()
            self.update()

    def set_view_mode(self, mode: str):
        """Switches the view mode between 'cross_section' and 'joint_elevation'."""
        if mode in ("cross_section", "joint_elevation"):
            self.view_mode = mode
            self._update_button_styles()
            self.update()

    def mousePressEvent(self, event: QMouseEvent):
        if event.button() == Qt.MouseButton.LeftButton:
            pt = event.position()
            for rect, mode_id in self.mode_buttons:
                if rect.contains(pt):
                    self.set_view_mode(mode_id)
                    return
            for rect, zone_id in self.zone_buttons:
                if rect.contains(pt):
                    self.set_zone(zone_id)
                    return
        super().mousePressEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), self.color_bg)
        self.zone_buttons.clear()
        self.mode_buttons.clear()

        if not self.design_summary:
            painter.setPen(QPen(QColor("#9CA3AF")))
            painter.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
            painter.drawText(
                QRectF(0, 50, self.width(), self.height() - 50),
                Qt.AlignmentFlag.AlignCenter,
                "Detayını incelemek istediğiniz kiriş veya kolonu yukarıdaki 'Eleman Seçimi' menüsünden seçin."
            )
            return

        des = self.design_summary

        # Space layout: reserve space on right for information card
        pad = 40.0
        card_w = 370.0
        avail_w = max(100.0, self.width() - 2 * pad - card_w)

        if self.view_mode == "joint_elevation":
            pad_top = 54.0
            avail_h = max(100.0, self.height() - pad_top - 20.0)
            self._draw_joint_elevation(painter, des, pad_top, avail_w, avail_h)
            sec = des.section
        else:
            # Cross-section mode: Draw longitudinal profile schematic header
            pad_top = 118.0
            if des.is_tapered:
                self._draw_tapered_header(painter, des, y_offset=46.0)
                t_rel = 0.0 if self.active_zone == "left" else (1.0 if self.active_zone == "right" else 0.5)
                sec = des.get_section_at_rel(t_rel)
            elif des.is_multi_section:
                self._draw_multi_section_header(painter, des, y_offset=46.0)
                sec = des.get_section_for_zone(self.active_zone)
            else:
                self._draw_standard_member_header(painter, des, y_offset=46.0)
                sec = des.get_section_for_zone(self.active_zone)

            avail_h = max(100.0, self.height() - pad_top - 40.0)
            center_x = pad + (avail_w / 2.0)
            center_y = pad_top + (avail_h / 2.0)

            if sec.shape == "triangular":
                self._draw_triangular(painter, des, sec, center_x, center_y, avail_w, avail_h)
            elif sec.shape == "trapezoidal":
                self._draw_trapezoidal(painter, des, sec, center_x, center_y, avail_w, avail_h)
            elif sec.shape == "t_beam":
                self._draw_t_beam(painter, des, sec, center_x, center_y, avail_w, avail_h)
            elif sec.shape == "circular":
                self._draw_circular(painter, des, sec, center_x, center_y, avail_w, avail_h)
            else:
                self._draw_rectangular(painter, des, sec, center_x, center_y, avail_w, avail_h)

        # Right Info Card
        self._draw_info_card(painter, int(self.width() - card_w - 20), 54, int(card_w), self.height() - 70, sec)

    def _draw_joint_elevation(self, painter: QPainter, des: MemberDesignSummary, pad_top: float, avail_w: float, avail_h: float):
        """
        Renders 2D longitudinal elevation detailing beam-column joints, bearing seating,
        longitudinal rebars with 90° hooks (12Φ tail), and lap splices per TS 500 & TBDY 2018.
        Spacious, CAD-grade visual hierarchy with zero text collisions and clear callouts.
        """
        painter.save()

        # Extract structural metrics
        L_m = max(1.0, des.length_m)
        sec = des.section
        h_mm = max(200.0, float(sec.h))
        b_mm = max(150.0, float(sec.b))

        # Joint configs
        jl = des.joint_left_design
        jr = des.joint_right_design
        lap = des.lap_splice_design

        w_col_l_mm = jl.support_width_mm if jl else 500.0
        l_bear_l_mm = jl.bearing_length_mm if jl else 350.0
        w_col_r_mm = jr.support_width_mm if jr else 500.0
        l_bear_r_mm = jr.bearing_length_mm if jr else 350.0

        # Geometry layout in screen pixels
        pad_x = 35.0
        draw_w = avail_w - 20.0
        draw_h = avail_h - 20.0

        # Scale calculation: total width = left col + beam span + right col
        total_span_m = (w_col_l_mm / 1000.0) + L_m + (w_col_r_mm / 1000.0)
        sx = min((draw_w - 70.0) / total_span_m, 150.0)

        # Pixel dimensions
        w_col_l_px = (w_col_l_mm / 1000.0) * sx
        w_col_r_px = (w_col_r_mm / 1000.0) * sx
        l_bear_l_px = (l_bear_l_mm / 1000.0) * sx
        l_bear_r_px = (l_bear_r_mm / 1000.0) * sx
        span_px = L_m * sx

        # Check if member is tapered (kx / haunch / yamuk)
        is_tapered = bool(getattr(des, "is_tapered", False))
        t_align = getattr(des, "taper_alignment", "bottom_haunch")
        t_type = getattr(des, "taper_type", "linear")
        h1 = float(getattr(des, "h_start", h_mm))
        h2 = float(getattr(des, "h_end", h_mm))
        h_m = float(getattr(des, "h_mid", (h1 + h2) / 2.0))

        # Generous beam height (90-130px) so rebars and hooks have breathing room
        beam_h_px = max(90.0, min(130.0, (h_mm / 500.0) * 105.0))

        if is_tapered:
            h1_px = max(55.0, min(150.0, (h1 / 500.0) * 105.0))
            h2_px = max(55.0, min(150.0, (h2 / 500.0) * 105.0))
            hm_px = max(55.0, min(150.0, (h_m / 500.0) * 105.0))
            if t_align == "bottom_haunch":
                beam_top_y = pad_top + 96.0
                beam_top_y_l = beam_top_y
                beam_top_y_r = beam_top_y
                beam_top_y_m = beam_top_y
                beam_bot_y_l = beam_top_y + h1_px
                beam_bot_y_r = beam_top_y + h2_px
                beam_bot_y_m = beam_top_y + hm_px
                col_top_y = beam_top_y - 25.0
                max_bot_y = max(beam_bot_y_l, beam_bot_y_r, beam_bot_y_m if t_type == "haunch_double" else 0.0)
                col_bot_y = max_bot_y + 70.0
                beam_bot_y = max_bot_y
            elif t_align == "top_haunch":
                max_h_px = max(h1_px, h2_px, hm_px if t_type == "haunch_double" else 0.0)
                beam_bot_y = pad_top + 96.0 + max_h_px
                beam_bot_y_l = beam_bot_y
                beam_bot_y_r = beam_bot_y
                beam_bot_y_m = beam_bot_y
                beam_top_y_l = beam_bot_y - h1_px
                beam_top_y_r = beam_bot_y - h2_px
                beam_top_y_m = beam_bot_y - hm_px
                col_top_y = min(beam_top_y_l, beam_top_y_r, beam_top_y_m if t_type == "haunch_double" else 9999.0) - 25.0
                max_bot_y = beam_bot_y
                col_bot_y = max_bot_y + 70.0
                beam_top_y = min(beam_top_y_l, beam_top_y_r)
            else:  # symmetric
                max_h_px = max(h1_px, h2_px, hm_px if t_type == "haunch_double" else 0.0)
                mid_y = pad_top + 96.0 + max_h_px / 2.0
                beam_top_y_l = mid_y - h1_px / 2.0
                beam_top_y_r = mid_y - h2_px / 2.0
                beam_top_y_m = mid_y - hm_px / 2.0
                beam_bot_y_l = mid_y + h1_px / 2.0
                beam_bot_y_r = mid_y + h2_px / 2.0
                beam_bot_y_m = mid_y + hm_px / 2.0
                col_top_y = min(beam_top_y_l, beam_top_y_r) - 25.0
                max_bot_y = max(beam_bot_y_l, beam_bot_y_r)
                col_bot_y = max_bot_y + 70.0
                beam_top_y = min(beam_top_y_l, beam_top_y_r)
                beam_bot_y = max_bot_y
        else:
            beam_top_y = pad_top + 96.0
            beam_bot_y = beam_top_y + beam_h_px
            beam_top_y_l = beam_top_y
            beam_top_y_r = beam_top_y
            beam_top_y_m = beam_top_y
            beam_bot_y_l = beam_bot_y
            beam_bot_y_r = beam_bot_y
            beam_bot_y_m = beam_bot_y
            col_top_y = beam_top_y - 25.0
            max_bot_y = beam_bot_y
            col_bot_y = beam_bot_y + 70.0

        col_l_x1 = pad_x + 10.0
        col_l_x2 = col_l_x1 + w_col_l_px
        col_face_l = col_l_x2

        beam_x1 = col_face_l - l_bear_l_px
        beam_x2 = col_face_l + span_px + l_bear_r_px

        col_r_x1 = col_face_l + span_px
        col_r_x2 = col_r_x1 + w_col_r_px
        col_face_r = col_r_x1

        # --- 1. TITLE & COMPLIANCE STATUS BADGE ---
        painter.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        painter.setPen(QPen(QColor("#60A5FA")))
        painter.drawText(int(pad_x + 10), int(pad_top + 16), f"🔗 BİRLEŞİM & EK ELEVASYONU (Eleman E{des.element_id})")

        painter.setFont(QFont("Segoe UI", 8))
        if is_tapered:
            align_tr = "Üst Düz, Altı Kamalı" if t_align == "bottom_haunch" else ("Alt Düz, Üstü Kamalı" if t_align == "top_haunch" else "Simetrik Çift Eğimli")
            slope_str = f"k={des.slope_k:+.3f}" if hasattr(des, "slope_k") and des.slope_k else ""
            painter.setPen(QPen(QColor("#FBBF24")))
            painter.drawText(
                int(pad_x + 10), int(pad_top + 32),
                f"📐 BOYUNA KAMALI KİRİŞ ({align_tr}): h₁={h1:.0f}➔{h2:.0f} mm ({slope_str})"
            )
        else:
            painter.setPen(QPen(QColor("#9CA3AF")))
            painter.drawText(
                int(pad_x + 10), int(pad_top + 32),
                "TS 500 & TBDY 2018 Birleşim, Oturma ve Donatı Kenetlenmesi"
            )

        # Top-Right Lap Splice Compliance Pill (never collides with title)
        if lap:
            pill_w = 230.0
            pill_h = 22.0
            pill_x = pad_x + draw_w - pill_w
            pill_y = pad_top + 8.0
            pill_rect = QRectF(pill_x, pill_y, pill_w, pill_h)

            if lap.is_permitted_by_tbdy:
                painter.setBrush(QBrush(QColor(16, 185, 129, 30)))
                painter.setPen(QPen(QColor("#10B981"), 1.2))
                painter.drawRoundedRect(pill_rect, 4, 4)
                painter.setPen(QPen(QColor("#34D399")))
                painter.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
                painter.drawText(pill_rect, Qt.AlignmentFlag.AlignCenter, "✓ TBDY 2018: EK BÖLGESİ UYGUN")
            else:
                painter.setBrush(QBrush(QColor(239, 68, 68, 40)))
                painter.setPen(QPen(QColor("#EF4444"), 1.2))
                painter.drawRoundedRect(pill_rect, 4, 4)
                painter.setPen(QPen(QColor("#F87171")))
                painter.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
                painter.drawText(pill_rect, Qt.AlignmentFlag.AlignCenter, "⚠ SARILMA BÖLGESİNDE EK YASAK")

        # --- 2. TBDY 2018 ZONES (Drawn ABOVE the beam, never covering rebars) ---
        conf_len_px = min(span_px * 0.38, (2.0 * h_mm / 1000.0) * sx)
        zone_y = min(beam_top_y_l, beam_top_y_r) - 28.0
        zone_h = 20.0

        # Left 2h Confinement Pill
        rect_zone_l = QRectF(col_face_l, zone_y, conf_len_px, zone_h)
        painter.setBrush(QBrush(QColor(239, 68, 68, 25)))
        painter.setPen(QPen(QColor("#EF4444"), 1.0, Qt.PenStyle.DashLine))
        painter.drawRoundedRect(rect_zone_l, 3, 3)
        painter.setPen(QPen(QColor("#FCA5A5")))
        painter.setFont(QFont("Segoe UI", 7, QFont.Weight.Bold))
        label_l = f"2h={2.0*h_mm:.0f}mm (Sarılma)" if conf_len_px >= 120 else "2h Sarılma"
        painter.drawText(rect_zone_l, Qt.AlignmentFlag.AlignCenter, label_l)

        # Right 2h Confinement Pill
        rect_zone_r = QRectF(col_face_r - conf_len_px, zone_y, conf_len_px, zone_h)
        painter.setBrush(QBrush(QColor(239, 68, 68, 25)))
        painter.setPen(QPen(QColor("#EF4444"), 1.0, Qt.PenStyle.DashLine))
        painter.drawRoundedRect(rect_zone_r, 3, 3)
        painter.setPen(QPen(QColor("#FCA5A5")))
        painter.setFont(QFont("Segoe UI", 7, QFont.Weight.Bold))
        label_r = f"2h={2.0*h_mm:.0f}mm (Sarılma)" if conf_len_px >= 120 else "2h Sarılma"
        painter.drawText(rect_zone_r, Qt.AlignmentFlag.AlignCenter, label_r)

        # Permitted Midspan Zone Pill (in between)
        mid_x1 = col_face_l + conf_len_px
        mid_x2 = col_face_r - conf_len_px
        if mid_x2 > mid_x1 + 20.0:
            rect_mid = QRectF(mid_x1 + 4.0, zone_y, mid_x2 - mid_x1 - 8.0, zone_h)
            painter.setBrush(QBrush(QColor(16, 185, 129, 20)))
            painter.setPen(QPen(QColor("#10B981"), 1.0))
            painter.drawRoundedRect(rect_mid, 3, 3)
            painter.setPen(QPen(QColor("#6EE7B7")))
            painter.setFont(QFont("Segoe UI", 7, QFont.Weight.Bold))
            label_mid = "✓ İzin Verilen Ek Bölgesi (Açıklık)" if (mid_x2 - mid_x1) >= 150 else "✓ İzinli Ek Bölgesi"
            painter.drawText(rect_mid, Qt.AlignmentFlag.AlignCenter, label_mid)

        # --- 3. CONCRETE OUTLINES ---
        # Columns
        col_brush = QBrush(QColor("#1E293B"))
        col_pen = QPen(QColor("#64748B"), 2.0)
        painter.setBrush(col_brush)
        painter.setPen(col_pen)

        rect_col_l = QRectF(col_l_x1, col_top_y, w_col_l_px, col_bot_y - col_top_y)
        painter.drawRect(rect_col_l)

        rect_col_r = QRectF(col_r_x1, col_top_y, w_col_r_px, col_bot_y - col_top_y)
        painter.drawRect(rect_col_r)

        # Beam concrete outline (Polygon for authentic tapered shape or rectangle)
        beam_brush = QBrush(QColor("#273549"))
        beam_pen = QPen(QColor("#94A3B8"), 2.0)
        painter.setBrush(beam_brush)
        painter.setPen(beam_pen)

        path_beam = QPainterPath()
        path_beam.moveTo(beam_x1, beam_top_y_l)
        path_beam.lineTo(col_face_l, beam_top_y_l)
        if is_tapered and t_type == "haunch_double":
            path_beam.lineTo((col_face_l + col_face_r) / 2.0, beam_top_y_m)
        path_beam.lineTo(col_face_r, beam_top_y_r)
        path_beam.lineTo(beam_x2, beam_top_y_r)
        path_beam.lineTo(beam_x2, beam_bot_y_r)
        path_beam.lineTo(col_face_r, beam_bot_y_r)
        if is_tapered and t_type == "haunch_double":
            path_beam.lineTo((col_face_l + col_face_r) / 2.0, beam_bot_y_m)
        path_beam.lineTo(col_face_l, beam_bot_y_l)
        path_beam.lineTo(beam_x1, beam_bot_y_l)
        path_beam.closeSubpath()
        painter.drawPath(path_beam)

        # Subtle vertical boundary lines inside beam for 2h confinement
        painter.setPen(QPen(QColor(239, 68, 68, 80), 1.0, Qt.PenStyle.DashLine))
        t_l = conf_len_px / span_px if span_px > 1e-3 else 0.0
        y_top_cl = beam_top_y_l * (1 - t_l) + beam_top_y_r * t_l
        y_bot_cl = beam_bot_y_l * (1 - t_l) + beam_bot_y_r * t_l
        painter.drawLine(int(col_face_l + conf_len_px), int(y_top_cl), int(col_face_l + conf_len_px), int(y_bot_cl))

        t_r = (span_px - conf_len_px) / span_px if span_px > 1e-3 else 1.0
        y_top_cr = beam_top_y_l * (1 - t_r) + beam_top_y_r * t_r
        y_bot_cr = beam_bot_y_l * (1 - t_r) + beam_bot_y_r * t_r
        painter.drawLine(int(col_face_r - conf_len_px), int(y_top_cr), int(col_face_r - conf_len_px), int(y_bot_cr))

        # --- 4. BEARING / SEATING SURFACES (OTURMA YÜZEYİ) ---
        seating_pen = QPen(QColor("#F59E0B"), 4.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        painter.setPen(seating_pen)
        painter.drawLine(int(col_face_l - l_bear_l_px), int(beam_bot_y_l), int(col_face_l), int(beam_bot_y_l))
        painter.drawLine(int(col_face_r), int(beam_bot_y_r), int(col_face_r + l_bear_r_px), int(beam_bot_y_r))

        # --- 5. LONGITUDINAL REBARS & HOOKS (SPACIOUS & CRISP) ---
        c_px = 16.0

        top_dia = 16.0
        if des.left_support_design and des.left_support_design.selected_rebar:
            top_dia = float(des.left_support_design.selected_rebar.diameter)
        bot_dia = 16.0
        if des.span_design and des.span_design.selected_rebar:
            bot_dia = float(des.span_design.selected_rebar.diameter)

        # Hook vertical extensions: 36px (never colliding vertically with opposite hook)
        hook_len_top_px = max(28.0, min(42.0, (12.0 * top_dia / 500.0) * 45.0))
        hook_len_bot_px = max(28.0, min(42.0, (12.0 * bot_dia / 500.0) * 45.0))

        # Top Bar: Electric Blue #3B82F6 (Width 3.0px)
        pen_top = QPen(QColor("#3B82F6"), 3.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        painter.setPen(pen_top)

        path_top = QPainterPath()
        path_top.moveTo(col_l_x1 + 10.0, beam_top_y_l + c_px + hook_len_top_px)
        path_top.lineTo(col_l_x1 + 10.0, beam_top_y_l + c_px)
        path_top.lineTo(col_face_l, beam_top_y_l + c_px)
        if is_tapered and t_type == "haunch_double":
            path_top.lineTo((col_face_l + col_face_r) / 2.0, beam_top_y_m + c_px)
        path_top.lineTo(col_face_r, beam_top_y_r + c_px)
        path_top.lineTo(col_r_x2 - 10.0, beam_top_y_r + c_px)
        path_top.lineTo(col_r_x2 - 10.0, beam_top_y_r + c_px + hook_len_top_px)
        painter.drawPath(path_top)

        # Bottom Bar: Vivid Crimson Red #EF4444 (Width 3.0px)
        pen_bot = QPen(QColor("#EF4444"), 3.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        painter.setPen(pen_bot)

        # 6. LAP SPLICE VISUALIZATION (Midspan bottom bar or support top bar)
        if lap:
            rel_p = lap.rel_pos
            lap_x_mid = col_face_l + rel_p * span_px
            l_0_px = max(40.0, (lap.l_0_prov / (L_m * 1000.0)) * span_px)
            lap_x1 = max(col_face_l + 10.0, lap_x_mid - l_0_px / 2.0)
            lap_x2 = min(col_face_r - 10.0, lap_x_mid + l_0_px / 2.0)

            t1 = (lap_x1 - col_face_l) / span_px if span_px > 1e-3 else 0.5
            t2 = (lap_x2 - col_face_l) / span_px if span_px > 1e-3 else 0.5
            y_bot_lap1 = beam_bot_y_l * (1 - t1) + beam_bot_y_r * t1
            y_bot_lap2 = beam_bot_y_l * (1 - t2) + beam_bot_y_r * t2

            is_top_splice = (lap.location_zone in ("left", "right"))

            if not is_top_splice:
                # Bottom rebar splice:
                # Left bar terminates at lap_x2
                path_bot_l = QPainterPath()
                path_bot_l.moveTo(col_l_x1 + 10.0, beam_bot_y_l - c_px - hook_len_bot_px)
                path_bot_l.lineTo(col_l_x1 + 10.0, beam_bot_y_l - c_px)
                path_bot_l.lineTo(col_face_l, beam_bot_y_l - c_px)
                path_bot_l.lineTo(lap_x2, y_bot_lap2 - c_px)
                painter.drawPath(path_bot_l)

                # Right bar: with 8px parallel vertical offset, terminates at lap_x1
                pen_lap_bar = QPen(QColor("#F59E0B"), 3.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
                painter.setPen(pen_lap_bar)
                path_bot_r = QPainterPath()
                path_bot_r.moveTo(lap_x1, y_bot_lap1 - c_px - 8.0)
                path_bot_r.lineTo(col_face_r, beam_bot_y_r - c_px - 8.0)
                path_bot_r.lineTo(col_r_x2 - 10.0, beam_bot_y_r - c_px - 8.0)
                path_bot_r.lineTo(col_r_x2 - 10.0, beam_bot_y_r - c_px - 8.0 - hook_len_bot_px)
                painter.drawPath(path_bot_r)
            else:
                # Top rebar splice
                path_bot = QPainterPath()
                path_bot.moveTo(col_l_x1 + 10.0, beam_bot_y_l - c_px - hook_len_bot_px)
                path_bot.lineTo(col_l_x1 + 10.0, beam_bot_y_l - c_px)
                path_bot.lineTo(col_face_l, beam_bot_y_l - c_px)
                if is_tapered and t_type == "haunch_double":
                    path_bot.lineTo((col_face_l + col_face_r) / 2.0, beam_bot_y_m - c_px)
                path_bot.lineTo(col_face_r, beam_bot_y_r - c_px)
                path_bot.lineTo(col_r_x2 - 10.0, beam_bot_y_r - c_px)
                path_bot.lineTo(col_r_x2 - 10.0, beam_bot_y_r - c_px - hook_len_bot_px)
                painter.drawPath(path_bot)

            # Transverse Stirrups in Splice Zone (s <= 100mm per TBDY 7.4.2)
            s_num = max(5, int(l_0_px / 12.0))
            pen_stir = QPen(QColor("#10B981"), 1.5)
            painter.setPen(pen_stir)
            for i in range(s_num + 1):
                sx_pos = lap_x1 + (i / s_num) * (lap_x2 - lap_x1)
                t_s = (sx_pos - col_face_l) / span_px if span_px > 1e-3 else 0.5
                y_top_s = beam_top_y_l * (1 - t_s) + beam_top_y_r * t_s
                y_bot_s = beam_bot_y_l * (1 - t_s) + beam_bot_y_r * t_s
                painter.drawLine(int(sx_pos), int(y_top_s + 8), int(sx_pos), int(y_bot_s - 8))

            # Tier 1 Dimension Line: Lap Length l_0 (clean badge with dark pill)
            dim_y = max_bot_y + 16.0
            painter.setPen(QPen(QColor("#F59E0B"), 1.2))
            painter.drawLine(int(lap_x1), int(dim_y), int(lap_x2), int(dim_y))
            painter.drawLine(int(lap_x1), int(dim_y - 4), int(lap_x1), int(dim_y + 4))
            painter.drawLine(int(lap_x2), int(dim_y - 4), int(lap_x2), int(dim_y + 4))

            badge_lap_w = 210.0
            badge_lap_h = 18.0
            rect_badge_lap = QRectF(lap_x_mid - badge_lap_w / 2.0, dim_y - badge_lap_h / 2.0, badge_lap_w, badge_lap_h)
            painter.setBrush(QBrush(QColor("#0F172A")))
            painter.setPen(QPen(QColor("#F59E0B"), 1.0))
            painter.drawRoundedRect(rect_badge_lap, 3, 3)

            painter.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
            painter.drawText(
                rect_badge_lap,
                Qt.AlignmentFlag.AlignCenter,
                f"l₀ = {lap.l_0_prov:.0f} mm (%{lap.splice_ratio*100:.0f} Ek, slap={lap.s_lap_prov:.0f}mm)"
            )
        else:
            # Simple continuous bottom bar
            path_bot = QPainterPath()
            path_bot.moveTo(col_l_x1 + 10.0, beam_bot_y_l - c_px - hook_len_bot_px)
            path_bot.lineTo(col_l_x1 + 10.0, beam_bot_y_l - c_px)
            path_bot.lineTo(col_face_l, beam_bot_y_l - c_px)
            if is_tapered and t_type == "haunch_double":
                path_bot.lineTo((col_face_l + col_face_r) / 2.0, beam_bot_y_m - c_px)
            path_bot.lineTo(col_face_r, beam_bot_y_r - c_px)
            path_bot.lineTo(col_r_x2 - 10.0, beam_bot_y_r - c_px)
            path_bot.lineTo(col_r_x2 - 10.0, beam_bot_y_r - c_px - hook_len_bot_px)
            painter.drawPath(path_bot)

        # --- 7. HOOK & SEATING CALLOUT PILLS (CLEAR & ISOLATED) ---
        # Top Hook Badges (Above columns)
        rect_hook_top_l = QRectF(max(pad_x + 2, col_l_x1 + (w_col_l_px - 140) / 2.0), col_top_y - 22.0, 140.0, 18.0)
        painter.setBrush(QBrush(QColor("#0F172A")))
        painter.setPen(QPen(QColor("#3B82F6"), 1.0))
        painter.drawRoundedRect(rect_hook_top_l, 3, 3)
        painter.setFont(QFont("Segoe UI", 7, QFont.Weight.Bold))
        painter.setPen(QPen(QColor("#60A5FA")))
        painter.drawText(rect_hook_top_l, Qt.AlignmentFlag.AlignCenter, f"90° Kanca (≥12Φ={12*top_dia:.0f}mm)")

        rect_hook_top_r = QRectF(min(pad_x + draw_w - 142, col_r_x1 + (w_col_r_px - 140) / 2.0), col_top_y - 22.0, 140.0, 18.0)
        painter.setBrush(QBrush(QColor("#0F172A")))
        painter.setPen(QPen(QColor("#3B82F6"), 1.0))
        painter.drawRoundedRect(rect_hook_top_r, 3, 3)
        painter.setFont(QFont("Segoe UI", 7, QFont.Weight.Bold))
        painter.setPen(QPen(QColor("#60A5FA")))
        painter.drawText(rect_hook_top_r, Qt.AlignmentFlag.AlignCenter, f"90° Kanca (≥12Φ={12*top_dia:.0f}mm)")

        # Left Seating Badge (Directly below left seating interface)
        rect_seat_l = QRectF(max(pad_x + 2, col_l_x1 + (w_col_l_px - 130) / 2.0), beam_bot_y_l + 8.0, 130.0, 18.0)
        painter.setBrush(QBrush(QColor("#1E293B")))
        painter.setPen(QPen(QColor("#F59E0B"), 1.2))
        painter.drawRoundedRect(rect_seat_l, 3, 3)
        painter.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        painter.setPen(QPen(QColor("#FBBF24")))
        painter.drawText(rect_seat_l, Qt.AlignmentFlag.AlignCenter, f"Oturma lb={l_bear_l_mm:.0f}mm")

        # Right Seating Badge (Directly below right seating interface)
        rect_seat_r = QRectF(min(pad_x + draw_w - 132, col_r_x1 + (w_col_r_px - 130) / 2.0), beam_bot_y_r + 8.0, 130.0, 18.0)
        painter.setBrush(QBrush(QColor("#1E293B")))
        painter.setPen(QPen(QColor("#F59E0B"), 1.2))
        painter.drawRoundedRect(rect_seat_r, 3, 3)
        painter.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        painter.setPen(QPen(QColor("#FBBF24")))
        painter.drawText(rect_seat_r, Qt.AlignmentFlag.AlignCenter, f"Oturma lb={l_bear_r_mm:.0f}mm")

        # Bottom Hook Badges (Under column seating badges)
        rect_hook_bot_l = QRectF(max(pad_x + 2, col_l_x1 + (w_col_l_px - 130) / 2.0), beam_bot_y_l + 30.0, 130.0, 18.0)
        painter.setBrush(QBrush(QColor("#0F172A")))
        painter.setPen(QPen(QColor("#EF4444"), 1.0))
        painter.drawRoundedRect(rect_hook_bot_l, 3, 3)
        painter.setFont(QFont("Segoe UI", 7, QFont.Weight.Bold))
        painter.setPen(QPen(QColor("#F87171")))
        painter.drawText(rect_hook_bot_l, Qt.AlignmentFlag.AlignCenter, f"90° Kanca (≥12Φ={12*bot_dia:.0f}mm)")

        rect_hook_bot_r = QRectF(min(pad_x + draw_w - 132, col_r_x1 + (w_col_r_px - 130) / 2.0), beam_bot_y_r + 30.0, 130.0, 18.0)
        painter.setBrush(QBrush(QColor("#0F172A")))
        painter.setPen(QPen(QColor("#EF4444"), 1.0))
        painter.drawRoundedRect(rect_hook_bot_r, 3, 3)
        painter.setFont(QFont("Segoe UI", 7, QFont.Weight.Bold))
        painter.setPen(QPen(QColor("#F87171")))
        painter.drawText(rect_hook_bot_r, Qt.AlignmentFlag.AlignCenter, f"90° Kanca (≥12Φ={12*bot_dia:.0f}mm)")

        # In case of tapered member: draw depth dimension lines at left and right faces
        if is_tapered:
            dim_pen = QPen(QColor("#38BDF8"), 1.2)
            painter.setPen(dim_pen)
            # Left h1 dimension line
            x_dim_l = col_face_l + 12.0
            painter.drawLine(int(x_dim_l), int(beam_top_y_l), int(x_dim_l), int(beam_bot_y_l))
            painter.drawLine(int(x_dim_l - 4), int(beam_top_y_l), int(x_dim_l + 4), int(beam_top_y_l))
            painter.drawLine(int(x_dim_l - 4), int(beam_bot_y_l), int(x_dim_l + 4), int(beam_bot_y_l))
            rect_h1 = QRectF(x_dim_l + 6.0, (beam_top_y_l + beam_bot_y_l) / 2.0 - 10.0, 75.0, 20.0)
            painter.setBrush(QBrush(QColor("#0F172A")))
            painter.setPen(QPen(QColor("#0284C7"), 1.0))
            painter.drawRoundedRect(rect_h1, 3, 3)
            painter.setFont(QFont("Segoe UI", 7, QFont.Weight.Bold))
            painter.setPen(QPen(QColor("#38BDF8")))
            painter.drawText(rect_h1, Qt.AlignmentFlag.AlignCenter, f"h₁={h1:.0f}mm")

            # Right h2 dimension line
            x_dim_r = col_face_r - 12.0
            painter.setPen(dim_pen)
            painter.drawLine(int(x_dim_r), int(beam_top_y_r), int(x_dim_r), int(beam_bot_y_r))
            painter.drawLine(int(x_dim_r - 4), int(beam_top_y_r), int(x_dim_r + 4), int(beam_top_y_r))
            painter.drawLine(int(x_dim_r - 4), int(beam_bot_y_r), int(x_dim_r + 4), int(beam_bot_y_r))
            rect_h2 = QRectF(x_dim_r - 81.0, (beam_top_y_r + beam_bot_y_r) / 2.0 - 10.0, 75.0, 20.0)
            painter.setBrush(QBrush(QColor("#0F172A")))
            painter.setPen(QPen(QColor("#0284C7"), 1.0))
            painter.drawRoundedRect(rect_h2, 3, 3)
            painter.setFont(QFont("Segoe UI", 7, QFont.Weight.Bold))
            painter.setPen(QPen(QColor("#38BDF8")))
            painter.drawText(rect_h2, Qt.AlignmentFlag.AlignCenter, f"h₂={h2:.0f}mm")

        # --- 8. TIER 2 DIMENSION: NET SPAN Ln ---
        span_dim_y = max_bot_y + 54.0
        painter.setPen(QPen(QColor("#94A3B8"), 1.0))
        painter.drawLine(int(col_face_l), int(span_dim_y), int(col_face_r), int(span_dim_y))
        # CAD 45° ticks
        painter.drawLine(int(col_face_l - 4), int(span_dim_y + 4), int(col_face_l + 4), int(span_dim_y - 4))
        painter.drawLine(int(col_face_r - 4), int(span_dim_y + 4), int(col_face_r + 4), int(span_dim_y - 4))

        badge_span_w = 170.0
        badge_span_h = 18.0
        rect_badge_span = QRectF(col_face_l + (span_px - badge_span_w) / 2.0, span_dim_y - badge_span_h / 2.0, badge_span_w, badge_span_h)
        painter.setBrush(QBrush(QColor("#0F172A")))
        painter.setPen(QPen(QColor("#64748B"), 1.0))
        painter.drawRoundedRect(rect_badge_span, 3, 3)

        painter.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        painter.setPen(QPen(QColor("#FFFFFF")))
        painter.drawText(rect_badge_span, Qt.AlignmentFlag.AlignCenter, f"Net Açıklık Ln = {L_m:.2f} m")

        # --- 9. DETAILING COMPLIANCE HUD CARDS AT BOTTOM ---
        hud_y = max_bot_y + 78.0
        hud_w = (draw_w - 20.0) / 2.0
        hud_h = 94.0

        # Sol Mesnet HUD Card
        hud_l_rect = QRectF(pad_x + 6, hud_y, hud_w, hud_h)
        painter.setBrush(QBrush(QColor("#1E293B")))
        painter.setPen(QPen(QColor("#3B82F6"), 1.2))
        painter.drawRoundedRect(hud_l_rect, 6, 6)

        painter.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
        painter.setPen(QPen(QColor("#38BDF8")))
        painter.drawText(int(hud_l_rect.x() + 10), int(hud_l_rect.y() + 18), "⬅ SOL MESNET DETAYI")

        if jl:
            is_safe_l = jl.bearing_status in ("PASS", "SAFE")
            stat_col = QColor("#10B981") if is_safe_l else QColor("#EF4444")
            stat_text = "✓ UYGUN" if is_safe_l else "⚠ YETERSİZ"
            badge_dcr_rect = QRectF(hud_l_rect.right() - 110, hud_l_rect.y() + 6, 102, 18)
            painter.setBrush(QBrush(QColor(16, 185, 129, 30) if is_safe_l else QColor(239, 68, 68, 30)))
            painter.setPen(QPen(stat_col, 1.0))
            painter.drawRoundedRect(badge_dcr_rect, 3, 3)
            painter.setFont(QFont("Segoe UI", 7, QFont.Weight.Bold))
            painter.setPen(QPen(stat_col))
            painter.drawText(badge_dcr_rect, Qt.AlignmentFlag.AlignCenter, f"{stat_text} (%{jl.bearing_dcr:.1f})")

            painter.setFont(QFont("Segoe UI", 8))
            painter.setPen(QPen(QColor("#9CA3AF")))
            painter.drawText(int(hud_l_rect.x() + 10), int(hud_l_rect.y() + 35), f"• Kiriş Oturma Boyu (lb): {jl.bearing_length_mm:.0f} mm  (Kolon: {jl.support_width_mm:.0f} mm)")
            painter.drawText(int(hud_l_rect.x() + 10), int(hud_l_rect.y() + 51), f"• Beton Ezilme: σb = {jl.bearing_stress_mpa:.2f} MPa ≤ {jl.bearing_capacity_mpa:.2f} MPa")
            painter.drawText(int(hud_l_rect.x() + 10), int(hud_l_rect.y() + 67), f"• Kanca Yatay Boy: {jl.l_horiz_prov:.0f} mm ≥ 0.4lb ({0.4*jl.l_b_req:.0f} mm)")
            painter.drawText(int(hud_l_rect.x() + 10), int(hud_l_rect.y() + 83), f"• Kanca Düşey Boy: {jl.l_vert_prov:.0f} mm ≥ 12Φ ({12.0*jl.bar_dia:.0f} mm)")

        # Sağ Mesnet HUD Card
        hud_r_rect = QRectF(pad_x + 14 + hud_w, hud_y, hud_w, hud_h)
        painter.setBrush(QBrush(QColor("#1E293B")))
        painter.setPen(QPen(QColor("#3B82F6"), 1.2))
        painter.drawRoundedRect(hud_r_rect, 6, 6)

        painter.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
        painter.setPen(QPen(QColor("#38BDF8")))
        painter.drawText(int(hud_r_rect.x() + 10), int(hud_r_rect.y() + 18), "➡ SAĞ MESNET DETAYI")

        if jr:
            is_safe_r = jr.bearing_status in ("PASS", "SAFE")
            stat_col_r = QColor("#10B981") if is_safe_r else QColor("#EF4444")
            stat_text_r = "✓ UYGUN" if is_safe_r else "⚠ YETERSİZ"
            badge_dcr_rect_r = QRectF(hud_r_rect.right() - 110, hud_r_rect.y() + 6, 102, 18)
            painter.setBrush(QBrush(QColor(16, 185, 129, 30) if is_safe_r else QColor(239, 68, 68, 30)))
            painter.setPen(QPen(stat_col_r, 1.0))
            painter.drawRoundedRect(badge_dcr_rect_r, 3, 3)
            painter.setFont(QFont("Segoe UI", 7, QFont.Weight.Bold))
            painter.setPen(QPen(stat_col_r))
            painter.drawText(badge_dcr_rect_r, Qt.AlignmentFlag.AlignCenter, f"{stat_text_r} (%{jr.bearing_dcr:.1f})")

            painter.setFont(QFont("Segoe UI", 8))
            painter.setPen(QPen(QColor("#9CA3AF")))
            painter.drawText(int(hud_r_rect.x() + 10), int(hud_r_rect.y() + 35), f"• Kiriş Oturma Boyu (lb): {jr.bearing_length_mm:.0f} mm  (Kolon: {jr.support_width_mm:.0f} mm)")
            painter.drawText(int(hud_r_rect.x() + 10), int(hud_r_rect.y() + 51), f"• Beton Ezilme: σb = {jr.bearing_stress_mpa:.2f} MPa ≤ {jr.bearing_capacity_mpa:.2f} MPa")
            painter.drawText(int(hud_r_rect.x() + 10), int(hud_r_rect.y() + 67), f"• Kanca Yatay Boy: {jr.l_horiz_prov:.0f} mm ≥ 0.4lb ({0.4*jr.l_b_req:.0f} mm)")
            painter.drawText(int(hud_r_rect.x() + 10), int(hud_r_rect.y() + 83), f"• Kanca Düşey Boy: {jr.l_vert_prov:.0f} mm ≥ 12Φ ({12.0*jr.bar_dia:.0f} mm)")

        painter.restore()

    def _draw_standard_member_header(self, painter: QPainter, des: MemberDesignSummary, y_offset: float = 0.0):
        """Draws interactive station schematic for standard prismatic members."""
        painter.save()
        is_col = (des.element_type == "column")
        diag_x = 40.0
        diag_y = 12.0 + y_offset
        diag_w = 560.0
        diag_h = 36.0

        painter.setBrush(QBrush(QColor("#111827")))
        painter.setPen(QPen(QColor("#374151"), 1.2))
        painter.drawRoundedRect(QRectF(diag_x, diag_y, diag_w, diag_h), 5.0, 5.0)

        w1 = diag_w * (0.25 if is_col else 0.22)
        w3 = diag_w * (0.25 if is_col else 0.22)
        w2 = diag_w - w1 - w3

        sec = des.section
        s_conf = des.shear_design.selected_stirrup.s_conf if des.shear_design.selected_stirrup else 100
        s_span = des.shear_design.selected_stirrup.s_span if des.shear_design.selected_stirrup else 200

        if is_col:
            zones = [
                ("left", diag_x, w1, f"Alt Sarılma (x=0)\n[s={s_conf}mm]"),
                ("mid", diag_x + w1, w2, f"Orta Bölge (x=H/2)\n[s={s_span}mm]"),
                ("right", diag_x + w1 + w2, w3, f"Üst Sarılma (x=H)\n[s={s_conf}mm]")
            ]
        else:
            zones = [
                ("left", diag_x, w1, f"Sol Mesnet (x=0)\n[s={s_conf}mm]"),
                ("mid", diag_x + w1, w2, f"Açıklık (x=L/2)\n[s={s_span}mm]"),
                ("right", diag_x + w1 + w2, w3, f"Sağ Mesnet (x=L)\n[s={s_conf}mm]")
            ]

        for z_key, zx, zw, z_title in zones:
            z_rect = QRectF(zx, diag_y, zw, diag_h)
            self.zone_buttons.append((z_rect, z_key))
            is_active = (self.active_zone == z_key)

            bg_col = QColor("#1E3A8A") if is_active else QColor(31, 41, 55, 160)
            pen_col = QColor("#38BDF8") if is_active else QColor("#374151")

            painter.setBrush(QBrush(bg_col))
            painter.setPen(QPen(pen_col, 2.0 if is_active else 1.0))
            painter.drawRect(z_rect)

            painter.setPen(QPen(QColor("#FFFFFF") if is_active else QColor("#9CA3AF")))
            painter.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold if is_active else QFont.Weight.Normal))
            painter.drawText(z_rect, Qt.AlignmentFlag.AlignCenter, z_title)

        # Active station indicator marker
        if self.active_zone == "left":
            st_x = diag_x + w1 / 2.0
        elif self.active_zone == "right":
            st_x = diag_x + w1 + w2 + w3 / 2.0
        else:
            st_x = diag_x + w1 + w2 / 2.0

        painter.setPen(QPen(QColor("#10B981"), 2.5))
        painter.drawLine(int(st_x), int(diag_y - 3), int(st_x), int(diag_y + diag_h + 3))

        painter.restore()

    def _draw_multi_section_header(self, painter: QPainter, des: MemberDesignSummary, y_offset: float = 0.0):
        """Draws interactive zone tabs and longitudinal beam profile diagram."""
        painter.save()
        sec_l = des.get_section_for_zone("left")
        sec_m = des.get_section_for_zone("mid")
        sec_r = des.get_section_for_zone("right")
        r1, r2, r3 = des.zone_ratios

        # Longitudinal Profile Schematic
        diag_x = 40.0
        diag_y = 12.0 + y_offset
        diag_w = 560.0
        diag_h = 36.0

        # Proportional zone widths
        w1 = diag_w * r1
        w2 = diag_w * r2
        w3 = diag_w * r3

        zones = [
            ("left", diag_x, w1, f"Sol %{int(r1*100)} ({sec_l.b:.0f}x{sec_l.h:.0f})", sec_l),
            ("mid", diag_x + w1, w2, f"Açıklık %{int(r2*100)} ({sec_m.b:.0f}x{sec_m.h:.0f})", sec_m),
            ("right", diag_x + w1 + w2, w3, f"Sağ %{int(r3*100)} ({sec_r.b:.0f}x{sec_r.h:.0f})", sec_r)
        ]

        for z_key, zx, zw, z_title, z_sec in zones:
            z_rect = QRectF(zx, diag_y, zw, diag_h)
            self.zone_buttons.append((z_rect, z_key))
            is_active = (self.active_zone == z_key)

            bg_col = QColor("#1E3A8A") if is_active else QColor(31, 41, 55, 160)
            pen_col = QColor("#38BDF8") if is_active else QColor("#4B5563")

            painter.setBrush(QBrush(bg_col))
            painter.setPen(QPen(pen_col, 2.0 if is_active else 1.0))
            painter.drawRect(z_rect)

            painter.setPen(QPen(QColor("#FFFFFF") if is_active else QColor("#9CA3AF")))
            painter.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold if is_active else QFont.Weight.Normal))
            painter.drawText(z_rect, Qt.AlignmentFlag.AlignCenter, z_title)

        # Active indicator marker
        if self.active_zone == "left":
            st_x = diag_x + w1 / 2.0
        elif self.active_zone == "right":
            st_x = diag_x + w1 + w2 + w3 / 2.0
        else:
            st_x = diag_x + w1 + w2 / 2.0

        painter.setPen(QPen(QColor("#10B981"), 2.5))
        painter.drawLine(int(st_x), int(diag_y - 3), int(st_x), int(diag_y + diag_h + 3))

        painter.restore()

    def _draw_tapered_header(self, painter: QPainter, des: MemberDesignSummary, y_offset: float = 0.0):
        """Draws interactive station tabs and longitudinal tapered profile schematic."""
        painter.save()
        h1 = int(des.h_start)
        h2 = int(des.h_end)
        h_m = int(des.h_mid)

        diag_x = 40.0
        diag_y = 12.0 + y_offset
        diag_w = 560.0
        diag_h = 36.0

        painter.setBrush(QBrush(QColor("#111827")))
        painter.setPen(QPen(QColor("#374151"), 1))
        painter.drawRoundedRect(QRectF(diag_x, diag_y, diag_w, diag_h), 4.0, 4.0)

        max_h = max(h1, h2, h_m, 100)
        h1_d = max(8.0, (h1 / max_h) * (diag_h - 10.0))
        h2_d = max(8.0, (h2 / max_h) * (diag_h - 10.0))
        hm_d = max(8.0, (h_m / max_h) * (diag_h - 10.0))

        y_top = diag_y + 4.0
        if des.taper_type == "haunch_double":
            poly_elev = QPolygonF([
                QPointF(diag_x + 5, y_top),
                QPointF(diag_x + diag_w / 2.0, y_top),
                QPointF(diag_x + diag_w - 5, y_top),
                QPointF(diag_x + diag_w - 5, y_top + h2_d),
                QPointF(diag_x + diag_w / 2.0, y_top + hm_d),
                QPointF(diag_x + 5, y_top + h1_d)
            ])
        else:
            poly_elev = QPolygonF([
                QPointF(diag_x + 5, y_top),
                QPointF(diag_x + diag_w - 5, y_top),
                QPointF(diag_x + diag_w - 5, y_top + h2_d),
                QPointF(diag_x + 5, y_top + h1_d)
            ])

        painter.setBrush(QBrush(QColor(59, 130, 246, 60)))
        painter.setPen(QPen(QColor("#3B82F6"), 1.5))
        painter.drawPolygon(poly_elev)

        # 3 clickable zone zones on schematic
        w1 = diag_w * 0.25
        w3 = diag_w * 0.25
        w2 = diag_w - w1 - w3
        self.zone_buttons.append((QRectF(diag_x, diag_y, w1, diag_h), "left"))
        self.zone_buttons.append((QRectF(diag_x + w1, diag_y, w2, diag_h), "mid"))
        self.zone_buttons.append((QRectF(diag_x + w1 + w2, diag_y, w3, diag_h), "right"))

        # Active station indicator line
        if self.active_zone == "left":
            st_x = diag_x + 5
        elif self.active_zone == "right":
            st_x = diag_x + diag_w - 5
        else:
            st_x = diag_x + diag_w / 2.0

        painter.setPen(QPen(QColor("#10B981"), 2.5))
        painter.drawLine(int(st_x), int(y_top - 2), int(st_x), int(y_top + diag_h - 4))

        # Slope text
        slope_k = des.slope_k
        slope_sgn = "+kx (artan)" if slope_k >= 0 else "-kx (azalan)"
        painter.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        painter.setPen(QPen(QColor("#F59E0B")))
        painter.drawText(int(diag_x + diag_w + 15), int(diag_y + 22), f"Slope: {slope_k:+.4f} ({slope_sgn})")

        painter.restore()

    # --- 1. Rectangular Section ---
    def _draw_rectangular(self, painter: QPainter, des: MemberDesignSummary, sec: CrossSection, cx: float, cy: float, aw: float, ah: float):
        b_mm = sec.b
        h_mm = sec.h
        cover_mm = sec.d_prime
        is_col = (des.element_type == "column")

        # Generous scaling reserving margin for annotations and callout badges
        scale = min((aw - 160.0) / max(100.0, b_mm), (ah - 110.0) / max(100.0, h_mm))
        scale = max(0.2, min(scale, 1.1))

        sec_w = b_mm * scale
        sec_h = h_mm * scale
        sec_x = cx - sec_w / 2.0 - 50.0  # Slightly shift left to give badges room
        sec_y = cy - sec_h / 2.0 + 35.0

        # Concrete
        sec_rect = QRectF(sec_x, sec_y, sec_w, sec_h)
        painter.setPen(QPen(self.color_concrete_border, 2))
        painter.setBrush(QBrush(self.color_concrete))
        painter.drawRect(sec_rect)

        # Stirrup
        stirrup_inset = cover_mm * scale
        stirrup_w = max(10.0, sec_w - 2 * stirrup_inset)
        stirrup_h = max(10.0, sec_h - 2 * stirrup_inset)
        stirrup_rect = QRectF(sec_x + stirrup_inset, sec_y + stirrup_inset, stirrup_w, stirrup_h)

        painter.setPen(QPen(self.color_stirrup, 2.5, Qt.PenStyle.SolidLine))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(stirrup_rect, 6, 6)

        s_conf = des.shear_design.selected_stirrup.s_conf if des.shear_design.selected_stirrup else 100
        s_span = des.shear_design.selected_stirrup.s_span if des.shear_design.selected_stirrup else 200
        dia_stir = des.shear_design.selected_stirrup.diameter if des.shear_design.selected_stirrup else 8

        if is_col:
            # Symmetrical Column Reinforcement Cage
            col_opt = des.span_design.selected_rebar or des.left_support_design.selected_rebar
            total_bars = max(4, col_opt.count if col_opt else 4)
            dia_col = col_opt.diameter if col_opt else 18
            r_col = max(3.5, (dia_col / 2.0) * scale * 1.5)
            s_current = s_conf if self.active_zone in ("left", "right") else s_span
            stirrup_tag = f"Φ{dia_stir}/{s_current} mm (Sarılma + Çiroz)" if self.active_zone in ("left", "right") else f"Φ{dia_stir}/{s_current} mm (Orta Bölge)"

            top_label = f"Simetrik Donatı: {total_bars}Φ{dia_col}"
            bot_label = f"As = {col_opt.area_provided if col_opt else total_bars * 254:.0f} mm² (min %1 Ac = {0.01*sec.area_m2*1e6:.0f} mm²)"
            stirrup_label = f"Etriye: {stirrup_tag}"

            # 4 corner bars
            corner_pts = [
                QPointF(sec_x + stirrup_inset + r_col, sec_y + stirrup_inset + r_col),
                QPointF(sec_x + sec_w - stirrup_inset - r_col, sec_y + stirrup_inset + r_col),
                QPointF(sec_x + stirrup_inset + r_col, sec_y + sec_h - stirrup_inset - r_col),
                QPointF(sec_x + sec_w - stirrup_inset - r_col, sec_y + sec_h - stirrup_inset - r_col)
            ]
            painter.setPen(QPen(QColor("#7F1D1D"), 1.5))
            painter.setBrush(QBrush(self.color_rebar))
            for pt in corner_pts:
                painter.drawEllipse(pt, r_col, r_col)

            # Intermediate side bars if >= 6
            if total_bars >= 6:
                side_bars_count = (total_bars - 4) // 2
                for i in range(1, side_bars_count + 1):
                    t = i / float(side_bars_count + 1)
                    py = (sec_y + stirrup_inset + r_col) + t * (stirrup_h - 2 * r_col)
                    p_left = QPointF(sec_x + stirrup_inset + r_col, py)
                    p_right = QPointF(sec_x + sec_w - stirrup_inset - r_col, py)
                    painter.drawEllipse(p_left, r_col, r_col)
                    painter.drawEllipse(p_right, r_col, r_col)

                    # Crosstie (Çiroz)
                    painter.setPen(QPen(QColor("#059669"), 1.8, Qt.PenStyle.DashLine))
                    painter.drawLine(p_left, p_right)
                    painter.setPen(QPen(QColor("#7F1D1D"), 1.5))

            zone_tr = "Alt Sarılma Bölgesi (x=0)" if self.active_zone == "left" else ("Üst Sarılma Bölgesi (x=H)" if self.active_zone == "right" else "Orta Bölge (x=H/2)")
            station_title = f"KOLON KESİTİ — {zone_tr} — {b_mm:.0f} x {h_mm:.0f} mm"
            moment_text = f"Nd = {des.N_d:.1f} kN  |  Md = {abs(des.span_design.M_d):.1f} kNm  |  Nd/(Ac*fck) = {des.axial_load_ratio:.3f}"

        else:
            # Beam Reinforcement for Active Zone
            if self.active_zone == "left":
                top_opt = des.left_support_design.selected_rebar
                n_top = max(2, top_opt.count if top_opt else 3)
                dia_top = top_opt.diameter if top_opt else 16
                n_bot = 2
                dia_bot = 12
                top_label = f"Üst: {top_opt.notation if top_opt else f'{n_top}Φ{dia_top}'} (Mesnet Çekme, As={top_opt.area_provided if top_opt else n_top*201:.0f}mm²)"
                bot_label = "Alt: 2Φ12 (Süreklilik / Montaj)"
                stirrup_label = f"Etriye: Φ{dia_stir}/{s_conf} (Sarılma Bölgesi)"
                station_title = f"SOL MESNET KESİTİ (x = 0.00 m) — {b_mm:.0f} x {h_mm:.0f} mm"
                m_d_val = abs(des.left_support_design.M_d)
                m_r_val = des.left_support_design.M_r
                dcr_val = des.left_support_design.utilization
                moment_text = f"Md = {m_d_val:.1f} kNm  |  Mr = {m_r_val:.1f} kNm (DCR: %{dcr_val:.1f})"

            elif self.active_zone == "right":
                top_opt = des.right_support_design.selected_rebar
                n_top = max(2, top_opt.count if top_opt else 3)
                dia_top = top_opt.diameter if top_opt else 16
                n_bot = 2
                dia_bot = 12
                top_label = f"Üst: {top_opt.notation if top_opt else f'{n_top}Φ{dia_top}'} (Mesnet Çekme, As={top_opt.area_provided if top_opt else n_top*201:.0f}mm²)"
                bot_label = "Alt: 2Φ12 (Süreklilik / Montaj)"
                stirrup_label = f"Etriye: Φ{dia_stir}/{s_conf} (Sarılma Bölgesi)"
                station_title = f"SAĞ MESNET KESİTİ (x = {des.length_m:.2f} m) — {b_mm:.0f} x {h_mm:.0f} mm"
                m_d_val = abs(des.right_support_design.M_d)
                m_r_val = des.right_support_design.M_r
                dcr_val = des.right_support_design.utilization
                moment_text = f"Md = {m_d_val:.1f} kNm  |  Mr = {m_r_val:.1f} kNm (DCR: %{dcr_val:.1f})"

            else:  # midspan
                bot_opt = des.span_design.selected_rebar
                n_bot = max(2, bot_opt.count if bot_opt else 3)
                dia_bot = bot_opt.diameter if bot_opt else 16
                n_top = 2
                dia_top = 12
                top_label = "Üst: 2Φ12 (Montaj / Askı Donatısı)"
                bot_label = f"Alt: {bot_opt.notation if bot_opt else f'{n_bot}Φ{dia_bot}'} (Açıklık Çekme, As={bot_opt.area_provided if bot_opt else n_bot*201:.0f}mm²)"
                stirrup_label = f"Etriye: Φ{dia_stir}/{s_span} (Açıklık / Orta Bölge)"
                station_title = f"AÇIKLIK KESİTİ (x = {des.length_m/2.0:.2f} m) — {b_mm:.0f} x {h_mm:.0f} mm"
                m_d_val = abs(des.span_design.M_d)
                m_r_val = des.span_design.M_r
                dcr_val = des.span_design.utilization
                moment_text = f"Md = {m_d_val:.1f} kNm  |  Mr = {m_r_val:.1f} kNm (DCR: %{dcr_val:.1f})"

            r_bot = max(3.5, (dia_bot / 2.0) * scale * 1.5)
            r_top = max(3.5, (dia_top / 2.0) * scale * 1.5)

            # Draw Bottom Bars
            painter.setPen(QPen(QColor("#7F1D1D"), 1.5))
            painter.setBrush(QBrush(self.color_rebar))
            bot_y = sec_y + sec_h - stirrup_inset - r_bot
            for i in range(n_bot):
                t = i / max(1.0, float(n_bot - 1))
                bar_x = (sec_x + stirrup_inset + r_bot) + t * (stirrup_w - 2 * r_bot)
                painter.drawEllipse(QPointF(bar_x, bot_y), r_bot, r_bot)

            # Draw Top Bars
            painter.setPen(QPen(QColor("#1E3A8A"), 1.5))
            painter.setBrush(QBrush(self.color_rebar_top))
            top_y = sec_y + stirrup_inset + r_top
            for i in range(n_top):
                t = i / max(1.0, float(n_top - 1))
                bar_x = (sec_x + stirrup_inset + r_top) + t * (stirrup_w - 2 * r_top)
                painter.drawEllipse(QPointF(bar_x, top_y), r_top, r_top)

        # Dimensions b, h, d', d
        self._draw_rect_dimensions(painter, sec_rect, b_mm, h_mm)

        # Station Title & Moment Banner Above Section
        painter.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        painter.setPen(QPen(QColor("#38BDF8")))
        painter.drawText(QRectF(cx - 260, sec_y - 68, 520, 20), Qt.AlignmentFlag.AlignCenter, station_title)

        painter.setFont(QFont("Segoe UI", 8))
        painter.setPen(QPen(QColor("#9CA3AF")))
        painter.drawText(QRectF(cx - 260, sec_y - 48, 520, 16), Qt.AlignmentFlag.AlignCenter, moment_text)

        # Detailing Callouts beside the section (leader badges)
        callout_x = sec_x + sec_w + 35.0
        badge_w = 260.0

        # Top Rebar Badge
        r_top_b = QRectF(callout_x, sec_y + 6, badge_w, 22)
        painter.setBrush(QBrush(QColor("#1E293B")))
        painter.setPen(QPen(QColor("#3B82F6"), 1.2))
        painter.drawRoundedRect(r_top_b, 4, 4)
        painter.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        painter.setPen(QPen(QColor("#60A5FA")))
        painter.drawText(r_top_b, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, "  " + top_label)

        # Stirrup Badge
        r_stir_b = QRectF(callout_x, sec_y + (sec_h / 2.0) - 11, badge_w, 22)
        painter.setBrush(QBrush(QColor("#1E293B")))
        painter.setPen(QPen(QColor("#10B981"), 1.2))
        painter.drawRoundedRect(r_stir_b, 4, 4)
        painter.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        painter.setPen(QPen(QColor("#34D399")))
        painter.drawText(r_stir_b, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, "  " + stirrup_label)

        # Bottom Rebar Badge
        r_bot_b = QRectF(callout_x, sec_y + sec_h - 28, badge_w, 22)
        painter.setBrush(QBrush(QColor("#1E293B")))
        painter.setPen(QPen(QColor("#EF4444"), 1.2))
        painter.drawRoundedRect(r_bot_b, 4, 4)
        painter.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        painter.setPen(QPen(QColor("#F87171")))
        painter.drawText(r_bot_b, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, "  " + bot_label)

        # Draw leader lines connecting badges to section
        painter.setPen(QPen(QColor("#64748B"), 1.0, Qt.PenStyle.DashLine))
        painter.drawLine(int(sec_x + sec_w), int(sec_y + stirrup_inset + 8), int(callout_x), int(sec_y + 17))
        painter.drawLine(int(sec_x + sec_w), int(sec_y + sec_h / 2.0), int(callout_x), int(sec_y + sec_h / 2.0))
        painter.drawLine(int(sec_x + sec_w), int(sec_y + sec_h - stirrup_inset - 8), int(callout_x), int(sec_y + sec_h - 17))

    # --- 2. T-Beam (Flanged) Section ---
    def _draw_t_beam(self, painter: QPainter, des: MemberDesignSummary, sec: CrossSection, cx: float, cy: float, aw: float, ah: float):
        bf_mm = sec.b_f
        hf_mm = sec.h_f
        bw_mm = sec.b
        h_mm = sec.h
        cover_mm = sec.d_prime

        scale = min(aw / bf_mm, ah / h_mm)
        scale = max(0.18, min(scale, 1.0))

        bf_px = bf_mm * scale
        hf_px = hf_mm * scale
        bw_px = bw_mm * scale
        h_px = h_mm * scale

        x_left = cx - bf_px / 2.0
        y_top = cy - h_px / 2.0

        x_web_l = cx - bw_px / 2.0
        x_web_r = cx + bw_px / 2.0
        y_flange_bot = y_top + hf_px
        y_bot = y_top + h_px

        # 1. Concrete Polygon
        poly = QPolygonF([
            QPointF(x_left, y_top),
            QPointF(x_left + bf_px, y_top),
            QPointF(x_left + bf_px, y_flange_bot),
            QPointF(x_web_r, y_flange_bot),
            QPointF(x_web_r, y_bot),
            QPointF(x_web_l, y_bot),
            QPointF(x_web_l, y_flange_bot),
            QPointF(x_left, y_flange_bot)
        ])
        painter.setPen(QPen(self.color_concrete_border, 2))
        painter.setBrush(QBrush(self.color_concrete))
        painter.drawPolygon(poly)

        # 2. Main Web Stirrup
        stirrup_inset = cover_mm * scale
        web_stir_w = max(10.0, bw_px - 2 * stirrup_inset)
        web_stir_h = max(10.0, h_px - 2 * stirrup_inset)
        web_stir_rect = QRectF(x_web_l + stirrup_inset, y_top + stirrup_inset, web_stir_w, web_stir_h)

        painter.setPen(QPen(self.color_stirrup, 2.5, Qt.PenStyle.SolidLine))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(web_stir_rect, 6, 6)

        # 3. Flange Reinforcement Ties (horizontal top & bottom in flange overhangs)
        flange_stir_y = y_top + stirrup_inset
        painter.setPen(QPen(QColor("#059669"), 1.5, Qt.PenStyle.DashLine))
        painter.drawLine(int(x_left + stirrup_inset), int(flange_stir_y), int(x_left + bf_px - stirrup_inset), int(flange_stir_y))

        # 4. Longitudinal Reinforcement depending on active zone
        if self.active_zone == "left":
            top_opt = des.left_support_design.selected_rebar
            n_top = max(4, top_opt.count if top_opt else 4)
            dia_top = top_opt.diameter if top_opt else 16
            n_bot = 2
            dia_bot = 12
        elif self.active_zone == "right":
            top_opt = des.right_support_design.selected_rebar
            n_top = max(4, top_opt.count if top_opt else 4)
            dia_top = top_opt.diameter if top_opt else 16
            n_bot = 2
            dia_bot = 12
        else:
            bot_opt = des.span_design.selected_rebar
            n_bot = max(2, bot_opt.count if bot_opt else 3)
            dia_bot = bot_opt.diameter if bot_opt else 16
            n_top = 4
            dia_top = 12

        r_bot = max(3.5, (dia_bot / 2.0) * scale * 1.5)
        r_top = max(3.5, (dia_top / 2.0) * scale * 1.5)

        # Bottom bars in web
        painter.setPen(QPen(QColor("#7F1D1D"), 1.5))
        painter.setBrush(QBrush(self.color_rebar))
        bot_y = y_bot - stirrup_inset - r_bot
        for i in range(n_bot):
            t = i / max(1.0, float(n_bot - 1))
            bar_x = (x_web_l + stirrup_inset + r_bot) + t * (web_stir_w - 2 * r_bot)
            painter.drawEllipse(QPointF(bar_x, bot_y), r_bot, r_bot)

        # Top bars across flange
        painter.setPen(QPen(QColor("#1E3A8A"), 1.5))
        painter.setBrush(QBrush(self.color_rebar_top))
        top_y = y_top + stirrup_inset + r_top
        flange_span_w = bf_px - 2 * (stirrup_inset + r_top)
        for i in range(n_top):
            t = i / max(1.0, float(n_top - 1))
            bar_x = (x_left + stirrup_inset + r_top) + t * flange_span_w
            painter.drawEllipse(QPointF(bar_x, top_y), r_top, r_top)

        # 5. Dimensions
        self._draw_tbeam_dimensions(painter, x_left, y_top, bf_px, hf_px, bw_px, h_px, x_web_l, bf_mm, hf_mm, bw_mm, h_mm)

    # --- 3. Circular Column Section ---
    def _draw_circular(self, painter: QPainter, des: MemberDesignSummary, sec: CrossSection, cx: float, cy: float, aw: float, ah: float):
        d_mm = sec.b  # Diameter
        cover_mm = sec.d_prime

        scale = min(aw / d_mm, ah / d_mm)
        scale = max(0.2, min(scale, 1.2))

        radius_px = (d_mm / 2.0) * scale
        cover_px = cover_mm * scale

        # 1. Concrete Outer Circle
        painter.setPen(QPen(self.color_concrete_border, 2))
        painter.setBrush(QBrush(self.color_concrete))
        painter.drawEllipse(QPointF(cx, cy), radius_px, radius_px)

        # 2. Circular Spiral / Hoop Stirrup
        stirrup_r = max(15.0, radius_px - cover_px)
        painter.setPen(QPen(self.color_stirrup, 2.8, Qt.PenStyle.SolidLine))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(QPointF(cx, cy), stirrup_r, stirrup_r)

        # 3. Longitudinal Reinforcement (Circular Perimeter Array, >= 6 bars per TBDY 2018)
        bot_opt = des.span_design.selected_rebar
        n_bars = max(6, bot_opt.count if bot_opt else 8)
        dia_bar = bot_opt.diameter if bot_opt else 18
        r_bar = max(4.0, (dia_bar / 2.0) * scale * 1.5)

        rebar_orbit_r = stirrup_r - r_bar
        painter.setPen(QPen(QColor("#7F1D1D"), 1.5))
        painter.setBrush(QBrush(self.color_rebar))

        for i in range(n_bars):
            angle = (2.0 * math.pi * i / n_bars) - (math.pi / 2.0)
            bx = cx + rebar_orbit_r * math.cos(angle)
            by = cy + rebar_orbit_r * math.sin(angle)
            painter.drawEllipse(QPointF(bx, by), r_bar, r_bar)

        # 4. Dimension lines: Diameter Ø
        painter.save()
        painter.setPen(QPen(self.color_dim, 1.2))
        painter.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))

        # Horizontal diameter line below circle
        dim_y = cy + radius_px + 25.0
        painter.drawLine(int(cx - radius_px), int(dim_y), int(cx + radius_px), int(dim_y))
        painter.drawLine(int(cx - radius_px), int(dim_y - 5), int(cx - radius_px), int(dim_y + 5))
        painter.drawLine(int(cx + radius_px), int(dim_y - 5), int(cx + radius_px), int(dim_y + 5))
        painter.drawText(
            QRectF(cx - radius_px, dim_y + 6, 2 * radius_px, 20),
            Qt.AlignmentFlag.AlignCenter,
            f"D = Ø{d_mm:.0f} mm"
        )
        painter.restore()

    # --- Dimension Helpers ---
    def _draw_rect_dimensions(self, painter: QPainter, rect: QRectF, b: float, h: float):
        painter.save()
        painter.setPen(QPen(self.color_dim, 1.2))
        painter.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))

        # Width b (Top)
        y_dim = rect.top() - 14
        painter.drawLine(int(rect.left()), int(y_dim), int(rect.right()), int(y_dim))
        painter.drawLine(int(rect.left()), int(y_dim - 4), int(rect.left()), int(y_dim + 4))
        painter.drawLine(int(rect.right()), int(y_dim - 4), int(rect.right()), int(y_dim + 4))
        painter.drawText(QRectF(rect.left(), y_dim - 16, rect.width(), 16), Qt.AlignmentFlag.AlignCenter, f"b = {b:.0f} mm")

        # Height h (Left)
        x_dim = rect.left() - 25
        painter.drawLine(int(x_dim), int(rect.top()), int(x_dim), int(rect.bottom()))
        painter.drawLine(int(x_dim - 5), int(rect.top()), int(x_dim + 5), int(rect.top()))
        painter.drawLine(int(x_dim - 5), int(rect.bottom()), int(x_dim + 5), int(rect.bottom()))
        painter.save()
        painter.translate(x_dim - 12, rect.top() + rect.height() / 2.0)
        painter.rotate(-90)
        painter.drawText(QRectF(-50, -10, 100, 20), Qt.AlignmentFlag.AlignCenter, f"h = {h:.0f} mm")
        painter.restore()

        painter.restore()

    def _draw_tbeam_dimensions(
        self, painter: QPainter,
        xl: float, yt: float, bf_px: float, hf_px: float,
        bw_px: float, h_px: float, xwl: float,
        bf: float, hf: float, bw: float, h: float
    ):
        painter.save()
        painter.setPen(QPen(self.color_dim, 1.2))
        painter.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))

        # Flange Width bf (Top)
        yd_top = yt - 20
        painter.drawLine(int(xl), int(yd_top), int(xl + bf_px), int(yd_top))
        painter.drawLine(int(xl), int(yd_top - 5), int(xl), int(yd_top + 5))
        painter.drawLine(int(xl + bf_px), int(yd_top - 5), int(xl + bf_px), int(yd_top + 5))
        painter.drawText(QRectF(xl, yd_top - 20, bf_px, 18), Qt.AlignmentFlag.AlignCenter, f"bf = {bf:.0f} mm")

        # Total Height h (Left)
        xd_left = xl - 25
        painter.drawLine(int(xd_left), int(yt), int(xd_left), int(yt + h_px))
        painter.drawLine(int(xd_left - 5), int(yt), int(xd_left + 5), int(yt))
        painter.drawLine(int(xd_left - 5), int(yt + h_px), int(xd_left + 5), int(yt + h_px))
        painter.save()
        painter.translate(xd_left - 12, yt + h_px / 2.0)
        painter.rotate(-90)
        painter.drawText(QRectF(-50, -10, 100, 20), Qt.AlignmentFlag.AlignCenter, f"h = {h:.0f} mm")
        painter.restore()

        # Flange Depth hf (Right side of flange)
        xd_right = xl + bf_px + 18
        painter.drawLine(int(xd_right), int(yt), int(xd_right), int(yt + hf_px))
        painter.drawLine(int(xd_right - 4), int(yt), int(xd_right + 4), int(yt))
        painter.drawLine(int(xd_right - 4), int(yt + hf_px), int(xd_right + 4), int(yt + hf_px))
        painter.drawText(QRectF(xd_right + 6, yt + hf_px / 2.0 - 9, 80, 18), Qt.AlignmentFlag.AlignLeft, f"hf={hf:.0f}")

        # Web Width bw (Bottom)
        yd_bot = yt + h_px + 20
        painter.drawLine(int(xwl), int(yd_bot), int(xwl + bw_px), int(yd_bot))
        painter.drawLine(int(xwl), int(yd_bot - 5), int(xwl), int(yd_bot + 5))
        painter.drawLine(int(xwl + bw_px), int(yd_bot - 5), int(xwl + bw_px), int(yd_bot + 5))
        painter.drawText(QRectF(xwl, yd_bot + 6, bw_px, 18), Qt.AlignmentFlag.AlignCenter, f"bw = {bw:.0f} mm")

        painter.restore()

    def _draw_dim_h(self, painter: QPainter, x1: float, x2: float, y: float, text: str):
        painter.save()
        painter.setPen(QPen(self.color_dim, 1.2))
        painter.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        painter.drawLine(int(x1), int(y), int(x2), int(y))
        painter.drawLine(int(x1), int(y - 4), int(x1), int(y + 4))
        painter.drawLine(int(x2), int(y - 4), int(x2), int(y + 4))
        w = max(40.0, abs(x2 - x1))
        rect = QRectF(min(x1, x2), y + 2, w, 16)
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)
        painter.restore()

    def _draw_dim_v(self, painter: QPainter, x: float, y1: float, y2: float, text: str):
        painter.save()
        painter.setPen(QPen(self.color_dim, 1.2))
        painter.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        painter.drawLine(int(x), int(y1), int(x), int(y2))
        painter.drawLine(int(x - 4), int(y1), int(x + 4), int(y1))
        painter.drawLine(int(x - 4), int(y2), int(x + 4), int(y2))
        painter.translate(x + 12, (y1 + y2) / 2.0)
        painter.rotate(90)
        painter.drawText(QRectF(-50, -8, 100, 16), Qt.AlignmentFlag.AlignCenter, text)
        painter.restore()

    # --- 4. Triangular Section ---
    def _draw_triangular(self, painter: QPainter, des: MemberDesignSummary, sec: CrossSection, cx: float, cy: float, aw: float, ah: float):
        """Draws an authentic Triangular reinforced concrete cross-section detailing."""
        painter.save()
        scale = min(aw / max(100.0, sec.b * 1.4), ah / max(100.0, sec.h * 1.4))
        scale = max(0.2, min(scale, 1.2))
        b_px = sec.b * scale
        h_px = sec.h * scale

        is_apex_up = (getattr(sec, "orientation", "up") == "up")
        if is_apex_up:
            p_apex = QPointF(cx, cy - h_px / 2.0)
            p_bl = QPointF(cx - b_px / 2.0, cy + h_px / 2.0)
            p_br = QPointF(cx + b_px / 2.0, cy + h_px / 2.0)
            concrete_poly = QPolygonF([p_apex, p_bl, p_br])
        else:
            p_apex = QPointF(cx, cy + h_px / 2.0)
            p_tl = QPointF(cx - b_px / 2.0, cy - h_px / 2.0)
            p_tr = QPointF(cx + b_px / 2.0, cy - h_px / 2.0)
            concrete_poly = QPolygonF([p_apex, p_tr, p_tl])

        # Concrete outline
        painter.setBrush(QBrush(self.color_concrete))
        painter.setPen(QPen(self.color_concrete_border, 2))
        painter.drawPolygon(concrete_poly)

        # Closed triangular stirrup offset inward by cover
        cover_px = sec.d_prime * scale
        if is_apex_up:
            s_apex = QPointF(cx, cy - h_px / 2.0 + cover_px * 1.5)
            s_bl = QPointF(cx - b_px / 2.0 + cover_px * 1.2, cy + h_px / 2.0 - cover_px)
            s_br = QPointF(cx + b_px / 2.0 - cover_px * 1.2, cy + h_px / 2.0 - cover_px)
            stirrup_poly = QPolygonF([s_apex, s_bl, s_br])
        else:
            s_apex = QPointF(cx, cy + h_px / 2.0 - cover_px * 1.5)
            s_tl = QPointF(cx - b_px / 2.0 + cover_px * 1.2, cy - h_px / 2.0 + cover_px)
            s_tr = QPointF(cx + b_px / 2.0 - cover_px * 1.2, cy - h_px / 2.0 + cover_px)
            stirrup_poly = QPolygonF([s_apex, s_tr, s_tl])

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(self.color_stirrup, 2.5))
        painter.drawPolygon(stirrup_poly)

        # 3 Corner Longitudinal Rebars
        bar_r = 6.0
        pts = [s_apex, s_bl, s_br] if is_apex_up else [s_apex, s_tl, s_tr]
        for idx, pt in enumerate(pts):
            is_top = (idx == 0 if is_apex_up else idx > 0)
            col = self.color_rebar_top if is_top else self.color_rebar
            painter.setBrush(QBrush(col))
            painter.setPen(QPen(QColor("#FFFFFF"), 1))
            painter.drawEllipse(pt, bar_r, bar_r)

        # Dimensions
        self._draw_dim_h(painter, cx - b_px / 2.0, cx + b_px / 2.0, cy + h_px / 2.0 + 25, f"b = {sec.b:.0f} mm")
        self._draw_dim_v(painter, cx + b_px / 2.0 + 25, cy - h_px / 2.0, cy + h_px / 2.0, f"h = {sec.h:.0f} mm")

        # Orientation Title
        painter.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        painter.setPen(QPen(QColor("#38BDF8")))
        apex_str = "Apex Up (Tepe Yukarı)" if is_apex_up else "Apex Down (Tepe Aşağı)"
        painter.drawText(QRectF(cx - 150, cy - h_px / 2.0 - 26, 300, 20), Qt.AlignmentFlag.AlignCenter, f"Üçgen Kesit ({apex_str})")

        painter.restore()

    # --- 5. Trapezoidal Section ---
    def _draw_trapezoidal(self, painter: QPainter, des: MemberDesignSummary, sec: CrossSection, cx: float, cy: float, aw: float, ah: float):
        """Draws a Trapezoidal reinforced concrete cross-section detailing."""
        painter.save()
        b_top_val = getattr(sec, "b_top", 0.0) or sec.b_f or sec.b
        max_w = max(sec.b, b_top_val)
        scale = min(aw / max(100.0, max_w * 1.4), ah / max(100.0, sec.h * 1.4))
        scale = max(0.2, min(scale, 1.2))
        b_bot_px = sec.b * scale
        b_top_px = b_top_val * scale
        h_px = sec.h * scale

        p_tl = QPointF(cx - b_top_px / 2.0, cy - h_px / 2.0)
        p_tr = QPointF(cx + b_top_px / 2.0, cy - h_px / 2.0)
        p_br = QPointF(cx + b_bot_px / 2.0, cy + h_px / 2.0)
        p_bl = QPointF(cx - b_bot_px / 2.0, cy + h_px / 2.0)
        concrete_poly = QPolygonF([p_tl, p_tr, p_br, p_bl])

        painter.setBrush(QBrush(self.color_concrete))
        painter.setPen(QPen(self.color_concrete_border, 2))
        painter.drawPolygon(concrete_poly)

        cover_px = sec.d_prime * scale
        s_tl = QPointF(cx - b_top_px / 2.0 + cover_px, cy - h_px / 2.0 + cover_px)
        s_tr = QPointF(cx + b_top_px / 2.0 - cover_px, cy - h_px / 2.0 + cover_px)
        s_br = QPointF(cx + b_bot_px / 2.0 - cover_px, cy + h_px / 2.0 - cover_px)
        s_bl = QPointF(cx - b_bot_px / 2.0 + cover_px, cy + h_px / 2.0 - cover_px)
        stirrup_poly = QPolygonF([s_tl, s_tr, s_br, s_bl])

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(self.color_stirrup, 2.5))
        painter.drawPolygon(stirrup_poly)

        bar_r = 6.0
        for pt, col in [(s_tl, self.color_rebar_top), (s_tr, self.color_rebar_top),
                        (s_bl, self.color_rebar), (s_br, self.color_rebar)]:
            painter.setBrush(QBrush(col))
            painter.setPen(QPen(QColor("#FFFFFF"), 1))
            painter.drawEllipse(pt, bar_r, bar_r)

        self._draw_dim_h(painter, cx - b_top_px / 2.0, cx + b_top_px / 2.0, cy - h_px / 2.0 - 15, f"b_top = {b_top_val:.0f} mm")
        self._draw_dim_h(painter, cx - b_bot_px / 2.0, cx + b_bot_px / 2.0, cy + h_px / 2.0 + 25, f"b_bot = {sec.b:.0f} mm")
        self._draw_dim_v(painter, cx + max(b_bot_px, b_top_px) / 2.0 + 25, cy - h_px / 2.0, cy + h_px / 2.0, f"h = {sec.h:.0f} mm")

        painter.restore()

    def _draw_capacity_bar(self, painter: QPainter, x: float, y: float, w: float, h: float, ratio_pct: float, label: str):
        """Draws a high-visibility demand-capacity ratio meter."""
        # Background track
        painter.setBrush(QBrush(QColor("#111827")))
        painter.setPen(QPen(QColor("#374151"), 1.0))
        painter.drawRoundedRect(QRectF(x, y, w, h), 3, 3)

        # Fill bar
        clamped_ratio = max(0.0, min(ratio_pct, 100.0))
        fill_w = (clamped_ratio / 100.0) * w
        if fill_w > 1.0:
            if ratio_pct <= 80.0:
                bar_color = QColor("#10B981")  # Emerald Green
            elif ratio_pct <= 100.0:
                bar_color = QColor("#F59E0B")  # Amber
            else:
                bar_color = QColor("#EF4444")  # Red
            painter.setBrush(QBrush(bar_color))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(QRectF(x, y, fill_w, h), 3, 3)

        # Text over bar
        painter.setPen(QPen(QColor("#FFFFFF")))
        painter.setFont(QFont("Segoe UI", 7, QFont.Weight.Bold))
        text = f"{label}: {ratio_pct:.1f}%"
        painter.drawText(QRectF(x, y, w, h), Qt.AlignmentFlag.AlignCenter, text)

    # --- Detailing Info Card ---
    def _draw_info_card(self, painter: QPainter, x: int, y: int, w: int, h: int, sec: CrossSection):
        painter.save()
        des = self.design_summary
        if not des:
            painter.restore()
            return

        card_rect = QRectF(x, y, w, max(float(h), 580.0))
        painter.setBrush(QBrush(QColor("#1E2430")))
        painter.setPen(QPen(QColor("#374151"), 1.5))
        painter.drawRoundedRect(card_rect, 8, 8)

        # Title & Status Badge
        painter.setPen(QPen(QColor("#F9FAFB")))
        painter.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
        painter.drawText(x + 14, y + 24, f"Member E{des.element_id} ({des.element_type.upper()})")

        # Top-right Status Badge
        status_bg = QColor("#065F46") if des.overall_status == "PASS" else QColor("#991B1B")
        status_fg = QColor("#34D399") if des.overall_status == "PASS" else QColor("#F87171")
        badge_rect = QRectF(x + w - 75, y + 10, 62, 22)
        painter.setBrush(QBrush(status_bg))
        painter.setPen(QPen(status_fg, 1))
        painter.drawRoundedRect(badge_rect, 4, 4)
        painter.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        painter.setPen(QPen(status_fg))
        painter.drawText(badge_rect, Qt.AlignmentFlag.AlignCenter, des.overall_status)

        painter.setFont(QFont("Segoe UI", 9))
        cy = y + 46
        spacing = 18

        # Section string based on shape
        if sec.shape == "triangular":
            orient_str = "Up" if getattr(sec, "orientation", "up") == "up" else "Down"
            sec_str = f"Tri: {sec.b:.0f} x {sec.h:.0f} mm ({orient_str})"
        elif sec.shape == "trapezoidal":
            b_top_val = getattr(sec, "b_top", 0.0) or sec.b_f or sec.b
            sec_str = f"Trapezoid: {sec.b:.0f}/{b_top_val:.0f} x {sec.h:.0f} mm"
        elif sec.shape == "t_beam":
            sec_str = f"T-Beam: {sec.b_f:.0f}x{sec.h_f:.0f} / {sec.b:.0f}x{sec.h:.0f}"
        elif sec.shape == "circular":
            sec_str = f"Circular: Ø{sec.b:.0f} mm"
        else:
            sec_str = f"Rect: {sec.b:.0f} x {sec.h:.0f} mm"

        # Determine active flexure and shear design for active station
        s_conf = des.shear_design.selected_stirrup.s_conf if des.shear_design.selected_stirrup else 100
        s_span = des.shear_design.selected_stirrup.s_span if des.shear_design.selected_stirrup else 200
        dia_stir = des.shear_design.selected_stirrup.diameter if des.shear_design.selected_stirrup else 8

        if des.element_type == "column":
            active_flex = des.span_design or des.left_support_design
            col_opt = active_flex.selected_rebar
            tot_b = max(4, col_opt.count if col_opt else 4)
            dia_b = col_opt.diameter if col_opt else 18
            top_rebar_str = f"{tot_b}Φ{dia_b} (Simetrik Çevre)"
            bot_rebar_str = f"As = {col_opt.area_provided if col_opt else tot_b*254:.0f} mm² (≥ %1 Ac)"
            s_cur = s_conf if self.active_zone in ("left", "right") else s_span
            stirrup_str = f"Φ{dia_stir}/{s_cur} mm ({'Sarılma + Çiroz' if self.active_zone in ('left', 'right') else 'Orta Bölge'})"
        elif self.active_zone == "left":
            active_flex = des.left_support_design
            top_rebar_str = f"{des.left_support_design.selected_rebar.notation} (Mesnet Çekme)" if des.left_support_design.selected_rebar else "None"
            bot_rebar_str = "2Φ12 (Süreklilik / Montaj)"
            stirrup_str = f"Φ{dia_stir}/{s_conf} mm (Sarılma Bölgesi)"
        elif self.active_zone == "right":
            active_flex = des.right_support_design
            top_rebar_str = f"{des.right_support_design.selected_rebar.notation} (Mesnet Çekme)" if des.right_support_design.selected_rebar else "None"
            bot_rebar_str = "2Φ12 (Süreklilik / Montaj)"
            stirrup_str = f"Φ{dia_stir}/{s_conf} mm (Sarılma Bölgesi)"
        else:
            active_flex = des.span_design
            top_rebar_str = "2Φ12 (Montaj Donatısı)"
            bot_rebar_str = f"{des.span_design.selected_rebar.notation} (Açıklık Çekme)" if des.span_design.selected_rebar else "None"
            stirrup_str = f"Φ{dia_stir}/{s_span} mm (Açıklık / Orta Bölge)"

        lines = []
        if des.is_tapered:
            z_label = "Başlangıç / Sol Mesnet (x=0)" if self.active_zone == "left" else ("Bitiş / Sağ Mesnet (x=L)" if self.active_zone == "right" else "Açıklık Ortası (x=L/2)")
            lines.append(("Active Station", z_label))
            slope_sgn = "+kx artan" if des.slope_k >= 0 else "-kx azalan"
            lines.append(("Taper Slope (k)", f"{des.slope_k:+.4f} ({slope_sgn})"))
        elif des.element_type == "column":
            z_label = "Alt Sarılma Bölgesi (x=0)" if self.active_zone == "left" else ("Üst Sarılma Bölgesi (x=H)" if self.active_zone == "right" else "Orta Bölge (x=H/2)")
            lines.append(("Active Zone", z_label))
        else:
            z_label = "Sol Mesnet (x=0.00m)" if self.active_zone == "left" else ("Sağ Mesnet (x=L)" if self.active_zone == "right" else f"Açıklık (x={des.length_m/2.0:.2f}m)")
            lines.append(("Active Zone", z_label))

        lines.extend([
            ("Section", sec_str),
            ("Materials", f"{des.concrete.name} / {des.steel.name}"),
            ("Area (Ac)", f"{sec.area_m2 * 1e4:.0f} cm²"),
            ("Top Rebar", top_rebar_str),
            ("Bottom Rebar", bot_rebar_str),
            ("Stirrups", stirrup_str),
        ])

        for label, val in lines:
            painter.setPen(QPen(QColor("#9CA3AF")))
            painter.drawText(x + 14, cy, label + ":")

            val_color = QColor("#60A5FA") if label in ("Active Zone", "Active Station") else QColor("#E5E7EB")
            painter.setPen(QPen(val_color))
            painter.drawText(x + 125, cy, val)
            cy += spacing

        # --- DEDICATED FAIL REASONS BOX (IF FAILED) ---
        if des.overall_status == "FAIL":
            reasons = getattr(des, "fail_reasons", [])
            reasons_to_show = reasons[:3] if reasons else ["Tahkik sınırları aşıldı."]
            fail_box_h = 24.0 + len(reasons_to_show) * 16.0
            fail_box_rect = QRectF(x + 12, cy, w - 24.0, fail_box_h)
            painter.setBrush(QBrush(QColor("#450A0A")))
            painter.setPen(QPen(QColor("#EF4444"), 1.5))
            painter.drawRoundedRect(fail_box_rect, 6, 6)

            painter.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
            painter.setPen(QPen(QColor("#FCA5A5")))
            painter.drawText(int(x + 20), int(cy + 16), "❌ YETERSİZLİK / FAIL SEBEPLERİ:")

            painter.setFont(QFont("Segoe UI", 8))
            painter.setPen(QPen(QColor("#FECACA")))
            for idx, r in enumerate(reasons_to_show):
                r_txt = r if len(r) <= 50 else r[:47] + "..."
                painter.drawText(int(x + 20), int(cy + 32 + idx * 16), f"• {r_txt}")

            cy += int(fail_box_h) + 8

        # --- DEDICATED DESIGN & SHEAR CAPACITIES BOX ---
        cy += 4
        cap_box_h = 215.0
        cap_box_w = w - 24.0
        cap_box_rect = QRectF(x + 12, cy, cap_box_w, cap_box_h)
        painter.setBrush(QBrush(QColor("#111827")))
        painter.setPen(QPen(QColor("#3B82F6"), 1.2))
        painter.drawRoundedRect(cap_box_rect, 6, 6)

        # Header for Capacities
        box_y = cy + 18
        painter.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
        painter.setPen(QPen(QColor("#38BDF8")))
        painter.drawText(x + 20, int(box_y), "⚡ TS 500 & TBDY 2018 CAPACITIES")
        box_y += 18

        # 1. Bending Moment Capacity Mr vs Md
        m_r_val = getattr(active_flex, "M_r", 0.0)
        m_d_val = abs(getattr(active_flex, "M_d", 0.0))
        m_dcr = getattr(active_flex, "utilization", 0.0)

        painter.setFont(QFont("Segoe UI", 8))
        painter.setPen(QPen(QColor("#9CA3AF")))
        painter.drawText(x + 20, int(box_y), "Moment Cap. (Mr):")
        painter.setPen(QPen(QColor("#38BDF8")))
        painter.drawText(x + 135, int(box_y), f"{m_r_val:.1f} kNm")
        painter.setPen(QPen(QColor("#9CA3AF")))
        painter.drawText(x + 205, int(box_y), f"(Md = {m_d_val:.1f})")
        box_y += 6

        # Flexure bar
        bar_w = cap_box_w - 16.0
        self._draw_capacity_bar(painter, x + 20, box_y, bar_w, 13, m_dcr, "Flexure DCR")
        box_y += 24

        # 2. Shear Capacity Vr vs Vd
        v_r_val = des.V_r
        v_d_val = des.V_max
        v_c_val = des.shear_design.V_c
        v_w_val = des.shear_design.V_w_prov
        v_dcr = des.shear_design.utilization

        painter.setFont(QFont("Segoe UI", 8))
        painter.setPen(QPen(QColor("#9CA3AF")))
        painter.drawText(x + 20, int(box_y), "Shear Cap. (Vr):")
        painter.setPen(QPen(QColor("#A78BFA")))
        painter.drawText(x + 135, int(box_y), f"{v_r_val:.1f} kN")
        painter.setPen(QPen(QColor("#9CA3AF")))
        painter.drawText(x + 205, int(box_y), f"(Vd = {v_d_val:.1f})")
        box_y += 14

        painter.setFont(QFont("Segoe UI", 7))
        painter.setPen(QPen(QColor("#A0AEC0")))
        painter.drawText(x + 20, int(box_y), f"  ↳ Vc: {v_c_val:.1f} kN  +  Vw: {v_w_val:.1f} kN")
        box_y += 5

        # Shear bar
        painter.setFont(QFont("Segoe UI", 8))
        self._draw_capacity_bar(painter, x + 20, box_y, bar_w, 13, v_dcr, "Shear DCR")
        box_y += 22

        # 3. Web Diagonal Crushing Limit (Vmax = 0.22*fcd*bw*d)
        v_max_val = des.V_max_crushing
        crush_ratio = des.shear_design.crushing_ratio
        crush_safe = "SAFE" if v_d_val <= v_max_val else "EXCEEDED"
        crush_col = QColor("#10B981") if v_d_val <= v_max_val else QColor("#EF4444")

        painter.setFont(QFont("Segoe UI", 8))
        painter.setPen(QPen(QColor("#9CA3AF")))
        painter.drawText(x + 20, int(box_y), "Web Crushing (Vmax):")
        painter.setPen(QPen(QColor("#F59E0B")))
        painter.drawText(x + 145, int(box_y), f"{v_max_val:.1f} kN")
        painter.setPen(QPen(crush_col))
        painter.drawText(x + 215, int(box_y), f"({crush_ratio:.1f}% {crush_safe})")
        box_y += 18

        # 4. Rebar Stress & Yielding Check (Donatı Gerilmesi ve Akma Tahkiki)
        sig_s = getattr(active_flex, "sigma_s", 0.0)
        f_yd_val = getattr(active_flex, "f_yd", 365.2)
        eps_s = getattr(active_flex, "epsilon_s", 0.0)
        eps_yd_val = getattr(active_flex, "epsilon_yd", 0.001826)
        eps_su_val = getattr(active_flex, "epsilon_su", 0.0)
        y_status = getattr(active_flex, "yield_status", "ELASTIC")
        y_ratio = getattr(active_flex, "yield_ratio", 0.0)

        if y_status == "ELASTIC":
            y_badge_text = f"ELASTİK / AKMADI (%{y_ratio:.1f})"
            y_badge_col = QColor("#10B981")
        elif y_status == "YIELD_LIMIT":
            y_badge_text = f"AKMA SINIRINDA (%{y_ratio:.1f})"
            y_badge_col = QColor("#F59E0B")
        else:
            y_badge_text = f"AKTI / KAPASİTE AŞILDI (%{y_ratio:.1f})"
            y_badge_col = QColor("#EF4444")

        painter.setFont(QFont("Segoe UI", 8))
        painter.setPen(QPen(QColor("#9CA3AF")))
        painter.drawText(x + 20, int(box_y), "Donatı Gerilmesi (σs):")
        painter.setPen(QPen(QColor("#38BDF8")))
        painter.drawText(x + 140, int(box_y), f"{sig_s:.1f} MPa")
        painter.setPen(QPen(QColor("#9CA3AF")))
        painter.drawText(x + 205, int(box_y), f"(fyd = {f_yd_val:.1f})")
        box_y += 14

        painter.setFont(QFont("Segoe UI", 7))
        painter.setPen(QPen(QColor("#A0AEC0")))
        painter.drawText(x + 20, int(box_y), f"  ↳ Uzama: εs={eps_s:.5f} (εyd={eps_yd_val:.5f}) | Kırılmada εsu={eps_su_val:.4f}")
        box_y += 14

        painter.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        painter.setPen(QPen(QColor("#9CA3AF")))
        painter.drawText(x + 20, int(box_y), "Akma Durumu:")
        painter.setPen(QPen(y_badge_col))
        painter.drawText(x + 105, int(box_y), f"● {y_badge_text}")

        cy += int(cap_box_h) + 12

        # Detailing rules section
        painter.setPen(QPen(QColor("#60A5FA")))
        painter.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
        painter.drawText(x + 14, cy, "TBDY 2018 Detailing Rules:")
        cy += 15
        painter.setFont(QFont("Segoe UI", 8))
        painter.setPen(QPen(QColor("#D1D5DB")))

        if des.is_tapered:
            slope_sgn = "+kx artan" if des.slope_k >= 0 else "-kx azalan"
            rules = [
                f"• Tapered Member: h(x) = {des.h_start:.0f} -> {des.h_end:.0f} mm",
                f"• Slope k = {des.slope_k:+.4f} ({slope_sgn})",
                f"• Alignment: {des.taper_alignment.replace('_', ' ').capitalize()}",
                f"• Confinement: s <= {des.shear_design.s_conf_max_code:.0f} mm (135° hooks)",
            ]
        elif des.is_multi_section:
            r1, r2, r3 = des.zone_ratios
            sec_l = des.get_section_for_zone("left")
            sec_m = des.get_section_for_zone("mid")
            sec_r = des.get_section_for_zone("right")
            rules = [
                f"• Sol Mesnet: {sec_l.name} (%{int(r1*100)})",
                f"• Açıklık: {sec_m.name} (%{int(r2*100)})",
                f"• Sağ Mesnet: {sec_r.name} (%{int(r3*100)})",
                f"• Confinement: s <= {des.shear_design.s_conf_max_code:.0f} mm (135° hooks)",
            ]
        elif sec.shape == "triangular":
            orient_str = "Apex Up (Tepe Yukarı)" if getattr(sec, "orientation", "up") == "up" else "Apex Down (Tepe Aşağı)"
            rules = [
                f"• Triangular section ({orient_str}): min 3 corner bars",
                f"• Ac = 0.5*b*h = {sec.area_m2 * 1e4:.0f} cm², Centroid = h/3",
                f"• Triangular closed stirrup: s <= {des.shear_design.s_conf_max_code:.0f} mm",
                "• Compression stress block adapted per TS 500 Section 7",
            ]
        elif sec.shape == "trapezoidal":
            rules = [
                "• Trapezoidal section: 4 corner bars minimum",
                f"• Ac = 0.5*(b1+b2)*h = {sec.area_m2 * 1e4:.0f} cm²",
                f"• Confinement spacing: s <= {des.shear_design.s_conf_max_code:.0f} mm",
                "• Closed stirrups with 135° seismic hooks",
            ]
        elif sec.shape == "circular":
            rules = [
                "• Circular column: min 6 bars symmetrically placed",
                f"• Minimum longitudinal steel ratio: 1% Ac = {0.01 * sec.area_m2 * 1e6:.0f} mm²",
                f"• Spiral/hoop spacing: s <= {des.shear_design.s_conf_max_code:.0f} mm",
                "• Circular ties: 135° seismic hook overlap",
            ]
        elif sec.shape == "t_beam":
            rules = [
                f"• Flange compression width: bf = {sec.b_f:.0f} mm (TS 500 7.2)",
                f"• Confinement spacing: s <= {des.shear_design.s_conf_max_code:.0f} mm",
                "• Flange transverse steel required for shear transfer",
                "• Web bottom tension steel anchorage into columns",
            ]
        else:
            rules = [
                f"• Confinement: s <= min(h/4, 8Φl, 150) = {des.shear_design.s_conf_max_code:.0f} mm",
                f"• Midspan: s <= min(h/2, 300) = {des.shear_design.s_span_max_code:.0f} mm",
                "• 1st stirrup distance: <= 50 mm from support face",
                "• 135° seismic hooks with >= 10Φ extension",
            ]

        for r in rules:
            painter.drawText(x + 14, cy, r)
            cy += 14

        # Dedicated Joint Seating & Lap Splice Detailing Section
        if des.joint_left_design or des.lap_splice_design:
            cy += 6
            painter.setPen(QPen(QColor("#F59E0B")))
            painter.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
            painter.drawText(x + 14, cy, "🔗 Mesnet Oturma & Ek (TBDY 2018):")
            cy += 15
            painter.setFont(QFont("Segoe UI", 8))

            if des.joint_left_design:
                jl = des.joint_left_design
                is_safe_l = jl.bearing_status in ("PASS", "SAFE")
                j_stat_col = QColor("#10B981") if is_safe_l else QColor("#EF4444")
                stat_str = "UYGUN" if is_safe_l else "YETERSİZ"
                painter.setPen(QPen(QColor("#9CA3AF")))
                painter.drawText(x + 14, cy, f"• Sol Oturma (lb={jl.bearing_length_mm:.0f}mm):")
                painter.setPen(QPen(j_stat_col))
                painter.drawText(x + 185, cy, f"σb={jl.bearing_stress_mpa:.1f} MPa ({stat_str})")
                cy += 14

            if des.joint_right_design:
                jr = des.joint_right_design
                is_safe_r = jr.bearing_status in ("PASS", "SAFE")
                j_stat_col = QColor("#10B981") if is_safe_r else QColor("#EF4444")
                stat_str = "UYGUN" if is_safe_r else "YETERSİZ"
                painter.setPen(QPen(QColor("#9CA3AF")))
                painter.drawText(x + 14, cy, f"• Sağ Oturma (lb={jr.bearing_length_mm:.0f}mm):")
                painter.setPen(QPen(j_stat_col))
                painter.drawText(x + 185, cy, f"σb={jr.bearing_stress_mpa:.1f} MPa ({stat_str})")
                cy += 14

            if des.lap_splice_design:
                lp = des.lap_splice_design
                is_pass = (lp.status == "PASS" or lp.is_permitted_by_tbdy)
                l_stat_col = QColor("#10B981") if is_pass else QColor("#EF4444")
                stat_str = "UYGUN" if is_pass else "YASAK"
                loc_lower = lp.location_zone.lower()
                zone_tr = "Açıklık" if any(k in loc_lower for k in ("mid", "orta", "açıklık")) else ("Sol Sarılma" if "left" in loc_lower or "sol" in loc_lower else "Sağ Sarılma")
                painter.setPen(QPen(QColor("#9CA3AF")))
                painter.drawText(x + 14, cy, f"• Ek (l₀={lp.l_0_prov:.0f}mm, s={lp.s_lap_prov:.0f}mm):")
                painter.setPen(QPen(l_stat_col))
                painter.drawText(x + 200, cy, f"{zone_tr} ({stat_str})")
                cy += 14

        painter.restore()
