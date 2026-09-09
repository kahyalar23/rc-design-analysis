"""
Diagram Canvas using Matplotlib embedded in PyQt6.
Renders Bending Moment (M), Shear Force (V), Axial Force (N), and Deformed Shape diagrams.
"""

from __future__ import annotations
import math
from typing import Optional, Dict
import numpy as np
import matplotlib
matplotlib.use("QtAgg")
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QComboBox,
    QLabel, QPushButton, QButtonGroup, QRadioButton
)

from core.analyzer import AnalysisResult
from core.frame_model import StructuralModel


class DiagramView(QWidget):
    """
    Renders FEA internal force diagrams (N, V, M) and deformed frames using Matplotlib.
    """

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)

        self.model: Optional[StructuralModel] = None
        self.result: Optional[AnalysisResult] = None
        self.current_mode: str = "Bending Moment (M)"

        # Matplotlib Figure & Canvas
        self.figure = Figure(figsize=(8, 6), dpi=100, facecolor="#1E222A")
        self.canvas = FigureCanvasQTAgg(self.figure)
        self.ax = self.figure.add_subplot(111)
        self._configure_ax_theme()

        # Toolbar
        self.nav_toolbar = NavigationToolbar2QT(self.canvas, self)
        self.nav_toolbar.setStyleSheet("background-color: #2A303C; color: #FFFFFF; border: none;")

        # Controls
        controls_layout = QHBoxLayout()
        controls_layout.setContentsMargins(5, 5, 5, 5)

        lbl = QLabel("Diagram Type:")
        lbl.setStyleSheet("color: #E5E7EB; font-weight: bold;")
        controls_layout.addWidget(lbl)

        self.combo_mode = QComboBox()
        self.combo_mode.addItems([
            "Bending Moment (M)",
            "Shear Force (V)",
            "Axial Force (N)",
            "Deformation (Deflection)"
        ])
        self.combo_mode.setStyleSheet("""
            QComboBox {
                background-color: #374151;
                color: #FFFFFF;
                padding: 5px 10px;
                border-radius: 4px;
                font-weight: bold;
            }
            QComboBox::drop-down { border: none; }
        """)
        self.combo_mode.currentTextChanged.connect(self._on_mode_changed)
        controls_layout.addWidget(self.combo_mode)

        self.chk_show_extrema = QRadioButton("Show Peak Extrema (Max/Min)")
        self.chk_show_extrema.setChecked(True)
        self.chk_show_extrema.setStyleSheet("color: #F3F4F6; font-weight: bold; margin-left: 15px;")
        self.chk_show_extrema.toggled.connect(self.plot)
        controls_layout.addWidget(self.chk_show_extrema)

        self.chk_show_all_nodes = QRadioButton("Show All Local Values")
        self.chk_show_all_nodes.setStyleSheet("color: #D1D5DB; margin-left: 10px;")
        self.chk_show_all_nodes.toggled.connect(self.plot)
        controls_layout.addWidget(self.chk_show_all_nodes)

        controls_layout.addStretch()

        btn_fit = QPushButton("Reset View")
        btn_fit.setStyleSheet("""
            QPushButton {
                background-color: #4F46E5;
                color: white;
                padding: 5px 12px;
                border-radius: 4px;
                font-weight: bold;
            }
            QPushButton:hover { background-color: #4338CA; }
        """)
        btn_fit.clicked.connect(self.plot)
        controls_layout.addWidget(btn_fit)

        # Main Layout
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addLayout(controls_layout)
        layout.addWidget(self.nav_toolbar)
        layout.addWidget(self.canvas)

    def _configure_ax_theme(self):
        self.ax.set_facecolor("#1E222A")
        self.ax.tick_params(colors="#9CA3AF")
        for spine in self.ax.spines.values():
            spine.set_color("#374151")
        self.ax.grid(True, linestyle="--", alpha=0.3, color="#4B5563")

    def set_data(self, model: StructuralModel, result: AnalysisResult):
        self.model = model
        self.result = result
        self.plot()

    def _on_mode_changed(self, mode_text: str):
        self.current_mode = mode_text
        self.plot()

    def plot(self):
        """Draws the selected structural diagram on the matplotlib axes."""
        self.ax.clear()
        self._configure_ax_theme()

        if not self.model or not self.result or not self.result.success:
            self.ax.text(
                0.5, 0.5, "No Analysis Results Available.\nRun Analysis (F5) to generate diagrams.",
                color="#9CA3AF", ha="center", va="center", transform=self.ax.transAxes,
                fontsize=12, fontweight="bold"
            )
            self.canvas.draw()
            return

        # Determine diagram scaling factor relative to frame dimensions
        xs = [n.x for n in self.model.nodes.values()]
        ys = [n.y for n in self.model.nodes.values()]
        span_x = max(1.0, max(xs) - min(xs))
        span_y = max(1.0, max(ys) - min(ys))
        diag_dim = max(span_x, span_y)

        # 1. Draw undeformed frame skeleton
        for el_id, el in self.model.elements.items():
            n1 = self.model.nodes[el.node_start_id]
            n2 = self.model.nodes[el.node_end_id]
            self.ax.plot([n1.x, n2.x], [n1.y, n2.y], color="#4B5563", lw=2.5, zorder=1)

        # Draw nodes
        for n_id, n in self.model.nodes.items():
            self.ax.scatter(n.x, n.y, color="#E5E7EB", s=30, zorder=4)
            self.ax.text(n.x + 0.08, n.y + 0.08, f"N{n_id}", color="#9CA3AF", fontsize=8)

        # 2. Draw Diagrams along each member
        if self.current_mode == "Bending Moment (M)":
            max_val = max(1e-3, self.result.max_moment)
            scale = 0.18 * diag_dim / max_val
            self._plot_bending_moment(scale)
            self.ax.set_title("Bending Moment Diagram (kNm) [TS 500: Sagging + (Bottom), Hogging - (Top)]", color="#F3F4F6", fontsize=11, fontweight="bold")

        elif self.current_mode == "Shear Force (V)":
            max_val = max(1e-3, self.result.max_shear)
            scale = 0.18 * diag_dim / max_val
            self._plot_shear_force(scale)
            self.ax.set_title("Shear Force Diagram (kN)", color="#F3F4F6", fontsize=11, fontweight="bold")

        elif self.current_mode == "Axial Force (N)":
            max_val = max(1e-3, self.result.max_axial)
            scale = 0.18 * diag_dim / max_val
            self._plot_axial_force(scale)
            self.ax.set_title("Axial Force Diagram (kN) [Compression -, Tension +]", color="#F3F4F6", fontsize=11, fontweight="bold")

        elif self.current_mode == "Deformation (Deflection)":
            self._plot_deflection(diag_dim)
            self.ax.set_title("Deformed Shape (Deflections in mm)", color="#F3F4F6", fontsize=11, fontweight="bold")

        # Equal aspect ratio for geometric fidelity
        self.ax.set_aspect("equal", adjustable="datalim")
        self.ax.margins(0.15)
        self.canvas.draw()

    def _add_hud_box(self, text: str):
        """Draws a clean, styled summary HUD in the upper right corner of the plot."""
        self.ax.text(
            0.98, 0.96, text,
            transform=self.ax.transAxes,
            ha="right", va="top",
            fontsize=9, fontweight="bold",
            color="#F9FAFB",
            bbox=dict(boxstyle="round,pad=0.5", fc="#1F2937", ec="#4B5563", lw=1.2, alpha=0.92),
            zorder=10
        )

    def _plot_bending_moment(self, scale: float):
        global_max_pos = -float("inf")
        global_max_pos_pt = None
        global_max_pos_el = None

        global_max_neg = float("inf")
        global_max_neg_pt = None
        global_max_neg_el = None

        for el_id, diag in self.result.diagrams.items():
            el = self.model.elements[el_id]
            n1 = self.model.nodes[el.node_start_id]
            n2 = self.model.nodes[el.node_end_id]

            dx = n2.x - n1.x
            dy = n2.y - n1.y
            L = math.hypot(dx, dy)
            if L < 1e-4:
                continue

            # Unit normal (perpendicular)
            nx = -dy / L
            ny = dx / L

            pts_x, pts_y = [], []
            base_x, base_y = [], []
            M_vals = diag.bending_moment
            n_pts = len(M_vals)
            x_coords = getattr(diag, "x_coords", None)

            for i in range(n_pts):
                if x_coords is not None and len(x_coords) == n_pts and L > 1e-4:
                    t = float(x_coords[i]) / L
                else:
                    t = i / float(max(1, n_pts - 1))
                bx = n1.x + t * dx
                by = n1.y + t * dy
                base_x.append(bx)
                base_y.append(by)
                offset = M_vals[i] * scale
                px = bx - nx * offset
                py = by - ny * offset
                pts_x.append(px)
                pts_y.append(py)

                # Track global extrema
                val = float(M_vals[i])
                if val > global_max_pos:
                    global_max_pos = val
                    global_max_pos_pt = (px, py)
                    global_max_pos_el = el_id
                if val < global_max_neg:
                    global_max_neg = val
                    global_max_neg_pt = (px, py)
                    global_max_neg_el = el_id

            poly_x = base_x + pts_x[::-1]
            poly_y = base_y + pts_y[::-1]
            self.ax.fill(poly_x, poly_y, color="#3B82F6", alpha=0.35, zorder=2)
            self.ax.plot(pts_x, pts_y, color="#60A5FA", lw=1.8, zorder=3)

            # Local member annotations
            m_left = float(M_vals[0])
            m_right = float(M_vals[-1])
            m_mid = float(np.max(M_vals)) if np.any(M_vals > 0) else float(M_vals[n_pts // 2])
            mid_idx = int(np.argmax(M_vals)) if np.any(M_vals > 0) else n_pts // 2

            if not self.chk_show_extrema.isChecked():
                self.ax.text(pts_x[0], pts_y[0], f"{m_left:.1f}", color="#93C5FD", fontsize=8)
                self.ax.text(pts_x[-1], pts_y[-1], f"{m_right:.1f}", color="#93C5FD", fontsize=8)
                self.ax.text(pts_x[mid_idx], pts_y[mid_idx], f"+{m_mid:.1f}", color="#FBBF24", fontsize=8, fontweight="bold")
            else:
                # Modest local labels
                if abs(m_left) > 0.5:
                    self.ax.text(pts_x[0], pts_y[0], f"{m_left:.1f}", color="#93C5FD", fontsize=7)
                if abs(m_right) > 0.5:
                    self.ax.text(pts_x[-1], pts_y[-1], f"{m_right:.1f}", color="#93C5FD", fontsize=7)

        # Draw Global Max and Min Extrema Callout Badges
        if self.chk_show_extrema.isChecked():
            if global_max_pos > 0.1 and global_max_pos_pt is not None:
                self.ax.annotate(
                    f"▲ MAX +M: +{global_max_pos:.1f} kNm (E{global_max_pos_el})",
                    xy=global_max_pos_pt,
                    xytext=(global_max_pos_pt[0], global_max_pos_pt[1] - 0.4),
                    ha="center", va="top",
                    fontsize=9, fontweight="bold", color="#FFFFFF",
                    bbox=dict(boxstyle="round,pad=0.35", fc="#D97706", ec="#FDE68A", lw=1.5, alpha=0.95),
                    arrowprops=dict(arrowstyle="->", connectionstyle="arc3,rad=0.1", color="#F59E0B", lw=1.6),
                    zorder=6
                )

            if global_max_neg < -0.1 and global_max_neg_pt is not None:
                self.ax.annotate(
                    f"▼ MIN -M: {global_max_neg:.1f} kNm (E{global_max_neg_el})",
                    xy=global_max_neg_pt,
                    xytext=(global_max_neg_pt[0], global_max_neg_pt[1] + 0.4),
                    ha="center", va="bottom",
                    fontsize=9, fontweight="bold", color="#FFFFFF",
                    bbox=dict(boxstyle="round,pad=0.35", fc="#1D4ED8", ec="#93C5FD", lw=1.5, alpha=0.95),
                    arrowprops=dict(arrowstyle="->", connectionstyle="arc3,rad=-0.1", color="#3B82F6", lw=1.6),
                    zorder=6
                )

        # HUD Box with Capacity & DCR summary
        max_mr = max([getattr(des, "M_r_max", 0.0) for des in self.result.design_summaries.values()], default=0.0)
        max_flex_dcr = max([getattr(des, "max_flexure_dcr", 0.0) for des in self.result.design_summaries.values()], default=0.0)
        hud_lines = [
            f"MAX (+M): {global_max_pos:+.1f} kNm" if global_max_pos != -float("inf") else "MAX (+M): -",
            f"MIN (-M): {global_max_neg:+.1f} kNm" if global_max_neg != float("inf") else "MIN (-M): -",
            f"PEAK DEMAND: {self.result.max_moment:.1f} kNm",
            f"CAPACITY (Mr,prov): {max_mr:.1f} kNm",
            f"MAX FLEXURE D/C: {max_flex_dcr:.1f}%"
        ]
        self._add_hud_box("\n".join(hud_lines))

    def _plot_shear_force(self, scale: float):
        global_max_pos = -float("inf")
        global_max_pos_pt = None
        global_max_pos_el = None

        global_max_neg = float("inf")
        global_max_neg_pt = None
        global_max_neg_el = None

        for el_id, diag in self.result.diagrams.items():
            el = self.model.elements[el_id]
            n1 = self.model.nodes[el.node_start_id]
            n2 = self.model.nodes[el.node_end_id]

            dx = n2.x - n1.x
            dy = n2.y - n1.y
            L = math.hypot(dx, dy)
            if L < 1e-4:
                continue

            nx = -dy / L
            ny = dx / L

            V_vals = diag.shear_force
            n_pts = len(V_vals)

            pts_x, pts_y = [], []
            base_x, base_y = [], []
            x_coords = getattr(diag, "x_coords", None)
            for i in range(n_pts):
                if x_coords is not None and len(x_coords) == n_pts and L > 1e-4:
                    t = float(x_coords[i]) / L
                else:
                    t = i / float(max(1, n_pts - 1))
                bx = n1.x + t * dx
                by = n1.y + t * dy
                base_x.append(bx)
                base_y.append(by)
                offset = V_vals[i] * scale
                px = bx + nx * offset
                py = by + ny * offset
                pts_x.append(px)
                pts_y.append(py)

                if V_vals[i] > global_max_pos:
                    global_max_pos = V_vals[i]
                    global_max_pos_pt = (px, py)
                    global_max_pos_el = el_id

                if V_vals[i] < global_max_neg:
                    global_max_neg = V_vals[i]
                    global_max_neg_pt = (px, py)
                    global_max_neg_el = el_id

            # Polygon fill
            poly_x = base_x + pts_x[::-1]
            poly_y = base_y + pts_y[::-1]
            self.ax.fill(poly_x, poly_y, color="#10B981", alpha=0.25, zorder=2)
            self.ax.plot(pts_x, pts_y, color="#34D399", lw=1.6, zorder=3)

            # Local end values
            if self.chk_show_all_nodes.isChecked():
                v_left = V_vals[0]
                v_right = V_vals[-1]
                self.ax.text(pts_x[0], pts_y[0], f"{v_left:.1f}", color="#6EE7B7", fontsize=7)
                self.ax.text(pts_x[-1], pts_y[-1], f"{v_right:.1f}", color="#6EE7B7", fontsize=7)

        # Draw Global Max/Min Extrema
        if self.chk_show_extrema.isChecked():
            if global_max_pos > 0.1 and global_max_pos_pt is not None:
                self.ax.annotate(
                    f"▲ MAX +V: {global_max_pos:+.1f} kN (E{global_max_pos_el})",
                    xy=global_max_pos_pt,
                    xytext=(global_max_pos_pt[0], global_max_pos_pt[1] + 0.35),
                    ha="center", va="bottom",
                    fontsize=9, fontweight="bold", color="#FFFFFF",
                    bbox=dict(boxstyle="round,pad=0.35", fc="#059669", ec="#A7F3D0", lw=1.5, alpha=0.95),
                    arrowprops=dict(arrowstyle="->", connectionstyle="arc3,rad=0.1", color="#10B981", lw=1.6),
                    zorder=6
                )

            if global_max_neg < -0.1 and global_max_neg_pt is not None:
                self.ax.annotate(
                    f"▼ MIN -V: {global_max_neg:+.1f} kN (E{global_max_neg_el})",
                    xy=global_max_neg_pt,
                    xytext=(global_max_neg_pt[0], global_max_neg_pt[1] - 0.35),
                    ha="center", va="top",
                    fontsize=9, fontweight="bold", color="#FFFFFF",
                    bbox=dict(boxstyle="round,pad=0.35", fc="#DC2626", ec="#FCA5A5", lw=1.5, alpha=0.95),
                    arrowprops=dict(arrowstyle="->", connectionstyle="arc3,rad=-0.1", color="#EF4444", lw=1.6),
                    zorder=6
                )

        # HUD Box with Shear Capacity, Web Crushing & DCR summary
        max_vr = max([getattr(des, "V_r", 0.0) for des in self.result.design_summaries.values()], default=0.0)
        max_vmax = max([getattr(des, "V_max_crushing", 0.0) for des in self.result.design_summaries.values()], default=0.0)
        max_shear_dcr = max([getattr(des, "shear_dcr", 0.0) for des in self.result.design_summaries.values()], default=0.0)
        hud_lines = [
            f"MAX (+V): {global_max_pos:+.1f} kN" if global_max_pos != -float("inf") else "MAX (+V): -",
            f"MIN (-V): {global_max_neg:+.1f} kN" if global_max_neg != float("inf") else "MIN (-V): -",
            f"PEAK DEMAND: {self.result.max_shear:.1f} kN",
            f"CAPACITY (Vr,prov): {max_vr:.1f} kN",
            f"WEB CRUSH LIMIT: {max_vmax:.1f} kN",
            f"MAX SHEAR D/C: {max_shear_dcr:.1f}%"
        ]
        self._add_hud_box("\n".join(hud_lines))

    def _plot_axial_force(self, scale: float):
        global_max_comp = float("inf")  # Most negative algebraic value
        global_max_comp_pt = None
        global_max_comp_el = None

        global_max_tens = -float("inf")  # Most positive algebraic value
        global_max_tens_pt = None
        global_max_tens_el = None

        for el_id, diag in self.result.diagrams.items():
            el = self.model.elements[el_id]
            n1 = self.model.nodes[el.node_start_id]
            n2 = self.model.nodes[el.node_end_id]

            dx = n2.x - n1.x
            dy = n2.y - n1.y
            L = math.hypot(dx, dy)
            if L < 1e-4:
                continue

            nx = -dy / L
            ny = dx / L

            N_vals = diag.axial_force
            n_pts = len(N_vals)

            pts_x, pts_y = [], []
            base_x, base_y = [], []
            x_coords = getattr(diag, "x_coords", None)
            for i in range(n_pts):
                if x_coords is not None and len(x_coords) == n_pts and L > 1e-4:
                    t = float(x_coords[i]) / L
                else:
                    t = i / float(max(1, n_pts - 1))
                bx = n1.x + t * dx
                by = n1.y + t * dy
                base_x.append(bx)
                base_y.append(by)
                offset = N_vals[i] * scale
                px = bx + nx * offset
                py = by + ny * offset
                pts_x.append(px)
                pts_y.append(py)

                val = float(N_vals[i])
                if val < global_max_comp:
                    global_max_comp = val
                    global_max_comp_pt = (px, py)
                    global_max_comp_el = el_id
                if val > global_max_tens:
                    global_max_tens = val
                    global_max_tens_pt = (px, py)
                    global_max_tens_el = el_id

            poly_x = base_x + pts_x[::-1]
            poly_y = base_y + pts_y[::-1]
            mean_n = float(np.mean(N_vals))
            color = "#EF4444" if mean_n < 0 else "#3B82F6"  # Red for compression, Blue for tension
            self.ax.fill(poly_x, poly_y, color=color, alpha=0.35, zorder=2)
            self.ax.plot(pts_x, pts_y, color="#F87171" if mean_n < 0 else "#60A5FA", lw=1.8, zorder=3)

            mid_idx = n_pts // 2
            self.ax.text(pts_x[mid_idx], pts_y[mid_idx], f"{mean_n:.1f} kN", color="#FCA5A5" if mean_n < 0 else "#93C5FD", fontsize=7)

        # Extrema badges
        if self.chk_show_extrema.isChecked():
            if global_max_comp < -0.1 and global_max_comp_pt is not None:
                self.ax.annotate(
                    f"▼ MAX COMPRESSION: {global_max_comp:.1f} kN (E{global_max_comp_el})",
                    xy=global_max_comp_pt,
                    xytext=(global_max_comp_pt[0] - 0.4, global_max_comp_pt[1]),
                    ha="right", va="center",
                    fontsize=9, fontweight="bold", color="#FFFFFF",
                    bbox=dict(boxstyle="round,pad=0.35", fc="#B91C1C", ec="#FCA5A5", lw=1.5, alpha=0.95),
                    arrowprops=dict(arrowstyle="->", connectionstyle="arc3,rad=-0.1", color="#EF4444", lw=1.6),
                    zorder=6
                )

            if global_max_tens > 0.1 and global_max_tens_pt is not None:
                self.ax.annotate(
                    f"▲ MAX TENSION: +{global_max_tens:.1f} kN (E{global_max_tens_el})",
                    xy=global_max_tens_pt,
                    xytext=(global_max_tens_pt[0] + 0.4, global_max_tens_pt[1]),
                    ha="left", va="center",
                    fontsize=9, fontweight="bold", color="#FFFFFF",
                    bbox=dict(boxstyle="round,pad=0.35", fc="#0284C7", ec="#BAE6FD", lw=1.5, alpha=0.95),
                    arrowprops=dict(arrowstyle="->", connectionstyle="arc3,rad=0.1", color="#38BDF8", lw=1.6),
                    zorder=6
                )

        hud_lines = [
            f"MAX COMP: {global_max_comp:.1f} kN" if global_max_comp != float("inf") else "MAX COMP: -",
            f"MAX TENS: {global_max_tens:+.1f} kN" if global_max_tens != -float("inf") else "MAX TENS: -",
            f"PEAK |Nd|: {self.result.max_axial:.1f} kN"
        ]
        self._add_hud_box("\n".join(hud_lines))

    def _plot_deflection(self, diag_dim: float):
        # Scale deflections to visible range
        max_defl = max(1e-4, max(float(np.max(np.abs(d.deflection))) for d in self.result.diagrams.values()))
        vis_scale = (0.12 * diag_dim) / (max_defl / 1000.0)

        for el_id, diag in self.result.diagrams.items():
            el = self.model.elements[el_id]
            n1 = self.model.nodes[el.node_start_id]
            n2 = self.model.nodes[el.node_end_id]

            dx = n2.x - n1.x
            dy = n2.y - n1.y
            L = math.hypot(dx, dy)
            if L < 1e-4:
                continue

            nx = -dy / L
            ny = dx / L

            defl_mm = diag.deflection
            n_pts = len(defl_mm)

            if getattr(diag, "bx_coords", None) is not None and getattr(diag, "ux_mm", None) is not None and getattr(diag, "uy_mm", None) is not None:
                def_x = diag.bx_coords + (diag.ux_mm / 1000.0) * vis_scale
                def_y = diag.by_coords + (diag.uy_mm / 1000.0) * vis_scale
            else:
                x_coords = getattr(diag, "x_coords", None)
                def_x, def_y = [], []
                for i in range(n_pts):
                    if x_coords is not None and len(x_coords) == n_pts and L > 1e-4:
                        t = float(x_coords[i]) / L
                    else:
                        t = i / float(max(1, n_pts - 1))
                    bx = n1.x + t * dx
                    by = n1.y + t * dy
                    offset = (defl_mm[i] / 1000.0) * vis_scale
                    def_x.append(bx + nx * offset)
                    def_y.append(by + ny * offset)

            self.ax.plot(def_x, def_y, color="#EC4899", lw=2.2, linestyle="-", zorder=3)
            # Label peak deflection
            max_idx = int(np.argmax(np.abs(defl_mm)))
            peak_val = abs(float(defl_mm[max_idx]))
            self.ax.text(def_x[max_idx], def_y[max_idx], f"{peak_val:.2f} mm", color="#F472B6", fontsize=8, fontweight="bold")

        hud_lines = [
            f"MAX DEFLECTION: {max_defl:.2f} mm",
            f"VISUAL SCALE: {vis_scale:.0f}x"
        ]
        self._add_hud_box("\n".join(hud_lines))
