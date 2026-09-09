"""
Interactive 2D Structural Drafting Canvas.
Renders nodes, frame members, boundary conditions (supports), and applied loads.
Provides smooth pan, zoom, selection, and coordinate tracking.
"""

import math
from typing import Optional, Tuple, Dict, Any
from PyQt6.QtCore import Qt, QPointF, QRectF, pyqtSignal, QTimer
from PyQt6.QtGui import (
    QPainter, QColor, QPen, QBrush, QFont, QPainterPath,
    QPolygonF, QWheelEvent, QMouseEvent, QKeyEvent, QKeySequence
)
from PyQt6.QtWidgets import QWidget, QToolTip, QMenu

from core.frame_model import (
    StructuralModel, Node, Element, Support, DistributedLoad, PointLoad,
    CrossSection, ModeShape, get_standard_sections_catalog
)
from .cad_dynamic_input import CadDynamicInputWidget


class StructuralCanvas(QWidget):
    """
    2D interactive CAD-like drafting canvas for structural frame models.
    Supports click-to-draw, grid snapping, Ortho mode, Polar tracking,
    and Dynamic Input HUD (Tab length/angle).
    """
    element_selected = pyqtSignal(int)  # Emits element_id
    node_selected = pyqtSignal(int)     # Emits node_id
    selection_cleared = pyqtSignal()    # Emits when selection is cleared (empty click or Esc)
    mouse_moved = pyqtSignal(float, float)  # Emits (world_x, world_y)
    model_modified = pyqtSignal()       # Emits when model elements/supports/loads change
    mode_changed = pyqtSignal(str)      # Emits active CAD mode ("select", "draw_beam", "draw_column", "draw_node")
    ortho_changed = pyqtSignal(bool)    # Emits Ortho state
    polar_changed = pyqtSignal(float)   # Emits Polar angle step (deg)
    grid_changed = pyqtSignal(bool)     # Emits Grid visibility state
    section_edit_requested = pyqtSignal(int)  # Emits element_id
    multi_section_requested = pyqtSignal(int)  # Emits element_id for multi-section dialog
    tapered_requested = pyqtSignal(int)        # Emits element_id for tapered member dialog
    joint_lap_requested = pyqtSignal(int)      # Emits element_id for joint & lap splice dialog
    merge_requested = pyqtSignal(int, int)     # Emits (el1_id, el2_id) for merging adjacent beams
    load_requested = pyqtSignal(str, int)     # ("element"|"node", target_id)
    load_selected = pyqtSignal(dict)           # Emits load info dict
    manage_loads_requested = pyqtSignal()      # Emits to open Manage Loads dialog
    active_section_changed = pyqtSignal(object)  # Emits active CrossSection

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self.model: Optional[StructuralModel] = None
        self.selected_load: Optional[Dict[str, Any]] = None

        # Viewport Transformation
        self.scale = 75.0  # Pixels per meter
        self.origin_x = 100.0  # Screen pixel X corresponding to world (0, 0)
        self.origin_y = 500.0  # Screen pixel Y corresponding to world (0, 0)

        # CAD Drafting, Modes & Snapping State
        self.mode: str = "select"  # "select", "draw_beam", "draw_column", "draw_node", or "draw"
        self.ortho_mode: bool = False
        self.polar_angle_step: float = 45.0  # 45.0, 30.0, 15.0, 0.0 (Off)
        self.active_polar_guide_angle: Optional[float] = None
        self.show_grid: bool = True
        self.grid_snap: bool = True
        self.grid_size: float = 0.5  # meters

        # Dynamic Input Floating HUD
        self.hud = CadDynamicInputWidget(self)
        self.hud.hide()
        self.hud.submitted.connect(self._on_hud_submitted)
        self.hud.cancelled.connect(self._on_hud_cancelled)

        # Active Tapered / Yamuk Beam Drafting Config
        self.active_taper_config: Dict[str, Any] = {
            "taper_type": "linear",
            "h_start": 400.0,
            "h_end": 700.0,
            "h_mid": 450.0,
            "b": 300.0,
            "taper_alignment": "bottom_haunch",
        }

        self.catalog = get_standard_sections_catalog()
        self.active_section: CrossSection = self.catalog.get("K30/60", list(self.catalog.values())[0])
        self.draw_start_node_id: Optional[int] = None
        self.current_world_pos: Tuple[float, float] = (0.0, 0.0)

        self.is_panning = False
        self.last_mouse_pos = QPointF(0, 0)
        self.right_click_pos = QPointF(0, 0)
        self.has_dragged_right = False

        self.selected_element_id: Optional[int] = None
        self.selected_element_ids: set[int] = set()
        self.selected_node_id: Optional[int] = None
        self.hovered_element_id: Optional[int] = None
        self.hovered_node_id: Optional[int] = None

        # Visual Theme
        self.color_bg = QColor("#1E222A")
        self.color_grid = QColor("#2A303C")
        self.color_axis = QColor("#4B5563")
        self.color_beam = QColor("#10B981")     # Emerald green
        self.color_column = QColor("#3B82F6")   # Royal blue
        self.color_selected = QColor("#F59E0B") # Amber
        self.color_node = QColor("#E5E7EB")
        self.color_support = QColor("#9CA3AF")
        self.color_load = QColor("#EF4444")     # Crimson red

        # Modal Vibration Animation State
        self.active_mode_shape: Optional[ModeShape] = None
        self.is_animating_mode: bool = False
        self.anim_phase: float = 0.0
        self.anim_scale: float = 30.0
        self.anim_timer = QTimer(self)
        self.anim_timer.setInterval(30)  # ~33 FPS
        self.anim_timer.timeout.connect(self._on_anim_timer_tick)

        # Undo / Redo Manager reference
        self.undo_manager = None

    def set_undo_manager(self, undo_mgr):
        self.undo_manager = undo_mgr

    def snapshot_undo(self, desc: str = "Canvas İşlemi"):
        if self.undo_manager:
            self.undo_manager.snapshot(desc)

    def set_model(self, model: StructuralModel):
        self.model = model
        self.selected_element_id = None
        self.selected_element_ids.clear()
        self.selected_node_id = None
        self.zoom_to_fit()
        self.update()

    # --- Coordinate Transformations ---
    def world_to_screen(self, wx: float, wy: float) -> Tuple[float, float]:
        """Convert world meters to screen pixels."""
        sx = self.origin_x + wx * self.scale
        sy = self.origin_y - wy * self.scale  # Invert Y for standard Cartesian
        return sx, sy

    def screen_to_world(self, sx: float, sy: float) -> Tuple[float, float]:
        """Convert screen pixels to world meters."""
        wx = (sx - self.origin_x) / self.scale
        wy = (self.origin_y - sy) / self.scale
        return wx, wy

    def zoom_to_fit(self):
        """Auto-fits the structure into the canvas with padding."""
        if not self.model or not self.model.nodes:
            self.origin_x = self.width() / 4.0
            self.origin_y = self.height() * 0.75
            self.scale = 75.0
            self.update()
            return

        xs = [n.x for n in self.model.nodes.values()]
        ys = [n.y for n in self.model.nodes.values()]
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)

        span_x = max(1.0, max_x - min_x)
        span_y = max(1.0, max_y - min_y)

        pad = 80.0
        avail_w = max(100.0, self.width() - 2 * pad)
        avail_h = max(100.0, self.height() - 2 * pad)

        scale_x = avail_w / span_x
        scale_y = avail_h / span_y
        self.scale = max(20.0, min(scale_x, scale_y, 180.0))

        # Center in canvas
        mid_wx = (min_x + max_x) / 2.0
        mid_wy = (min_y + max_y) / 2.0
        self.origin_x = (self.width() / 2.0) - (mid_wx * self.scale)
        self.origin_y = (self.height() / 2.0) + (mid_wy * self.scale)
        self.update()

    # --- Paint Events ---
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # 1. Background
        painter.fillRect(self.rect(), self.color_bg)

        # 2. Grid & Axis
        self._draw_grid(painter)

        if not self.model:
            return

        # 3. Supports
        self._draw_supports(painter)

        # 4. Elements (Members)
        self._draw_elements(painter)

        # 4.5. Dynamic Modal Vibration Animation (Deformed Wireframe)
        self._draw_modal_animation(painter)

        # 5. Loads (Distributed & Point)
        self._draw_loads(painter)

        # 6. Nodes
        self._draw_nodes(painter)

        # 7. Drafting preview
        self._draw_drafting_preview(painter)

        # 8. Draw mode banner
        self._draw_mode_banner(painter)

    def _draw_grid(self, painter: QPainter):
        """Draws metric background grid and axis lines."""
        painter.save()

        # If grid is toggled off, draw only coordinate axes
        if not self.show_grid:
            ax_pen = QPen(self.color_axis, 2, Qt.PenStyle.SolidLine)
            painter.setPen(ax_pen)
            ox, oy = self.world_to_screen(0, 0)
            painter.drawLine(int(ox), 0, int(ox), self.height())
            painter.drawLine(0, int(oy), self.width(), int(oy))
            painter.restore()
            return

        pen_grid = QPen(self.color_grid, 1, Qt.PenStyle.DotLine)
        painter.setPen(pen_grid)

        w_left, w_top = self.screen_to_world(0, 0)
        w_right, w_bottom = self.screen_to_world(self.width(), self.height())

        # Determine grid step (0.5m, 1m, 2m, etc.) based on zoom
        if self.scale > 100:
            step = 0.5
        elif self.scale > 40:
            step = 1.0
        else:
            step = 2.0

        start_x = math.floor(w_left / step) * step
        end_x = math.ceil(w_right / step) * step
        start_y = math.floor(w_bottom / step) * step
        end_y = math.ceil(w_top / step) * step

        # Vertical grid lines
        x = start_x
        while x <= end_x:
            sx, _ = self.world_to_screen(x, 0)
            painter.drawLine(int(sx), 0, int(sx), self.height())
            x += step

        # Horizontal grid lines
        y = start_y
        while y <= end_y:
            _, sy = self.world_to_screen(0, y)
            painter.drawLine(0, int(sy), self.width(), int(sy))
            y += step

        # Draw World (0, 0) axes
        ax_pen = QPen(self.color_axis, 2, Qt.PenStyle.SolidLine)
        painter.setPen(ax_pen)
        ox, oy = self.world_to_screen(0, 0)
        painter.drawLine(int(ox), 0, int(ox), self.height())
        painter.drawLine(0, int(oy), self.width(), int(oy))

        painter.restore()

    def _draw_elements(self, painter: QPainter):
        """Draws frame members with distinct colors for beams and columns."""
        painter.save()
        font = QFont("Segoe UI", 8, QFont.Weight.Bold)
        painter.setFont(font)

        for el_id, el in self.model.elements.items():
            n1 = self.model.nodes[el.node_start_id]
            n2 = self.model.nodes[el.node_end_id]
            s1x, s1y = self.world_to_screen(n1.x, n1.y)
            s2x, s2y = self.world_to_screen(n2.x, n2.y)

            # Determine color & width
            is_selected = (el_id == self.selected_element_id or el_id in self.selected_element_ids)
            is_hovered = (el_id == self.hovered_element_id)

            if is_selected:
                color = self.color_selected
                width = 6
            elif is_hovered:
                color = QColor("#FBBF24")
                width = 5
            elif el.element_type == "column":
                color = self.color_column
                width = 4
            else:
                color = self.color_beam
                width = 4

            # Member Label & Multi-Section indicators
            mid_x = (s1x + s2x) / 2.0
            mid_y = (s1y + s2y) / 2.0

            if getattr(el, "sub_segments", None):
                # Composite multi-segment element preserving individual tapers and stepped sections (Image 3)
                dx = s2x - s1x
                dy = s2y - s1y
                length_px = math.hypot(dx, dy)
                if length_px > 1e-3:
                    ux = dx / length_px
                    uy = dy / length_px
                    nx = -uy
                    ny = ux
                    step_align = getattr(el, "step_alignment", "top_flush")
                    L_tot_m = el.length if (el.length and el.length > 0) else n1.distance_to(n2)

                    # Build and draw each sub-segment polygon
                    sub_polys = []
                    sub_points = []
                    for s_idx, sub in enumerate(el.sub_segments):
                        ts = sub["t_start"]
                        te = sub["t_end"]
                        hs = sub.get("h_start", sub["section"].h)
                        he = sub.get("h_end", sub["section"].h)
                        is_taper = sub.get("is_tapered", False)
                        hs_px = max(6.0, (hs / 1000.0) * self.scale)
                        he_px = max(6.0, (he / 1000.0) * self.scale)

                        if step_align == "top_flush":
                            # Flat top line between nodes, depth projects downward along nx, ny
                            pt_s = QPointF(s1x + ts * dx, s1y + ts * dy)
                            pt_e = QPointF(s1x + te * dx, s1y + te * dy)
                            pb_e = QPointF(s1x + te * dx + nx * he_px, s1y + te * dy + ny * he_px)
                            pb_s = QPointF(s1x + ts * dx + nx * hs_px, s1y + ts * dy + ny * hs_px)
                            poly_sub = QPolygonF([pt_s, pt_e, pb_e, pb_s])
                        elif step_align == "bottom_flush":
                            # Flat bottom line between nodes, depth projects upward along -nx, -ny
                            pb_s = QPointF(s1x + ts * dx, s1y + ts * dy)
                            pb_e = QPointF(s1x + te * dx, s1y + te * dy)
                            pt_e = QPointF(s1x + te * dx - nx * he_px, s1y + te * dy - ny * he_px)
                            pt_s = QPointF(s1x + ts * dx - nx * hs_px, s1y + ts * dy - ny * hs_px)
                            poly_sub = QPolygonF([pb_s, pb_e, pt_e, pt_s])
                        else:  # symmetric / center
                            pt_s = QPointF(s1x + ts * dx - nx * (hs_px / 2.0), s1y + ts * dy - ny * (hs_px / 2.0))
                            pt_e = QPointF(s1x + te * dx - nx * (he_px / 2.0), s1y + te * dy - ny * (he_px / 2.0))
                            pb_e = QPointF(s1x + te * dx + nx * (he_px / 2.0), s1y + te * dy + ny * (he_px / 2.0))
                            pb_s = QPointF(s1x + ts * dx + nx * (hs_px / 2.0), s1y + ts * dy + ny * (hs_px / 2.0))
                            poly_sub = QPolygonF([pt_s, pt_e, pb_e, pb_s])

                        # Color scheme matching user's reference (Image 3: cyan/blue for prismatic, purple/violet for tapered)
                        if is_selected:
                            fill_col = QColor(245, 158, 11, 70) if is_taper else QColor(245, 158, 11, 45)
                            border_col = self.color_selected
                        elif is_hovered:
                            fill_col = QColor(139, 92, 246, 75) if is_taper else QColor(96, 165, 250, 65)
                            border_col = QColor("#FBBF24")
                        else:
                            # Prismatic vs Tapered distinction
                            if is_taper:
                                fill_col = QColor(139, 92, 246, 60)  # Soft Purple / Violet
                                border_col = QColor("#A78BFA")
                            else:
                                fill_col = QColor(37, 99, 235, 50)   # Soft Blue / Cyan
                                border_col = QColor("#38BDF8")

                        painter.setBrush(QBrush(fill_col))
                        painter.setPen(QPen(border_col, 2, Qt.PenStyle.SolidLine))
                        painter.drawPolygon(poly_sub)

                        sub_polys.append(poly_sub)
                        sub_points.append((pt_s, pt_e, pb_e, pb_s, hs_px, he_px))

                    # Draw dashed centerline axis
                    axis_pen = QPen(self.color_selected if is_selected else QColor("#60A5FA"), 1, Qt.PenStyle.DashLine)
                    painter.setPen(axis_pen)
                    painter.drawLine(int(s1x), int(s1y), int(s2x), int(s2y))

                    # Draw vertical transition divider lines at sub-segment junctions
                    for k in range(len(el.sub_segments) - 1):
                        pt_s_k, pt_e_k, pb_e_k, pb_s_k, hs_k_px, he_k_px = sub_points[k]
                        pt_s_next, pt_e_next, pb_e_next, pb_s_next, hs_next_px, he_next_px = sub_points[k + 1]
                        painter.setPen(QPen(QColor("#60A5FA"), 2, Qt.PenStyle.SolidLine))
                        max_h = max(he_k_px, hs_next_px)
                        if step_align == "top_flush":
                            top_junc = pt_e_k
                            bot_junc = QPointF(pt_e_k.x() + nx * max_h, pt_e_k.y() + ny * max_h)
                            painter.drawLine(top_junc.toPoint(), bot_junc.toPoint())
                        elif step_align == "bottom_flush":
                            bot_junc = pb_e_k
                            top_junc = QPointF(pb_e_k.x() - nx * max_h, pb_e_k.y() - ny * max_h)
                            painter.drawLine(bot_junc.toPoint(), top_junc.toPoint())
                        else:
                            painter.drawLine(pt_e_k.toPoint(), pb_e_k.toPoint())

                    # Element Header Label
                    seg_labels = []
                    for s in el.sub_segments:
                        s_len = (s["t_end"] - s["t_start"]) * L_tot_m
                        seg_labels.append(f"{s.get('name', 'K')} ({s_len:.2f}m)")
                    header_label = f"E{el_id} [Birleşik]: " + " + ".join(seg_labels)
                    painter.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
                    painter.setPen(QPen(QColor("#F59E0B") if is_selected else QColor("#38BDF8")))
                    painter.drawText(int(mid_x + 8), int(mid_y - 12), header_label)

                    # Sub-labels inside each segment
                    painter.setFont(QFont("Segoe UI", 7, QFont.Weight.Bold))
                    for s in el.sub_segments:
                        ts = s["t_start"]
                        te = s["t_end"]
                        t_cen = (ts + te) / 2.0
                        smx = s1x + t_cen * dx
                        smy = s1y + t_cen * dy
                        s_name = s.get("name", s["section"].name)
                        is_t = s.get("is_tapered", False)
                        painter.setPen(QPen(QColor("#C4B5FD") if is_t else QColor("#93C5FD")))
                        painter.drawText(int(smx - 28), int(smy + 16), s_name)

                    painter.setFont(font)
                    continue

            if el.is_tapered:
                # Authentic 2D Tapered / Haunched Member Polygon
                dx = s2x - s1x
                dy = s2y - s1y
                length_px = math.hypot(dx, dy)
                if length_px > 1e-3:
                    ux = dx / length_px
                    uy = dy / length_px
                    # Normal perpendicular vector (in Qt screen coords, Y goes down)
                    nx = -uy
                    ny = ux

                    # Convert depths in mm to screen pixels using self.scale (pixels per meter)
                    h1_px = max(6.0, (el.h_start / 1000.0) * self.scale)
                    h2_px = max(6.0, (el.h_end / 1000.0) * self.scale)

                    if el.taper_alignment == "bottom_haunch":
                        # Flat top along line between nodes, haunch extends downward
                        p1_top = QPointF(s1x, s1y)
                        p2_top = QPointF(s2x, s2y)
                        p2_bot = QPointF(s2x + nx * h2_px, s2y + ny * h2_px)
                        p1_bot = QPointF(s1x + nx * h1_px, s1y + ny * h1_px)
                        if el.taper_type == "haunch_double":
                            hmid_px = max(6.0, (el.h_mid / 1000.0) * self.scale)
                            pm_top = QPointF((s1x + s2x) / 2.0, (s1y + s2y) / 2.0)
                            pm_bot = QPointF((s1x + s2x) / 2.0 + nx * hmid_px, (s1y + s2y) / 2.0 + ny * hmid_px)
                            poly = QPolygonF([p1_top, pm_top, p2_top, p2_bot, pm_bot, p1_bot])
                        else:
                            poly = QPolygonF([p1_top, p2_top, p2_bot, p1_bot])
                    elif el.taper_alignment == "top_haunch":
                        # Flat bottom, haunch extends upward (singly tapered top / ters yamuk)
                        p1_bot = QPointF(s1x, s1y)
                        p2_bot = QPointF(s2x, s2y)
                        if el.taper_type == "haunch_double":
                            hmid_px = max(6.0, (el.h_mid / 1000.0) * self.scale)
                            pm_bot = QPointF((s1x + s2x) / 2.0, (s1y + s2y) / 2.0)
                            pm_top = QPointF((s1x + s2x) / 2.0 - nx * hmid_px, (s1y + s2y) / 2.0 - ny * hmid_px)
                            p2_top = QPointF(s2x - nx * h2_px, s2y - ny * h2_px)
                            p1_top = QPointF(s1x - nx * h1_px, s1y - ny * h1_px)
                            poly = QPolygonF([p1_bot, pm_bot, p2_bot, p2_top, pm_top, p1_top])
                        else:
                            p2_top = QPointF(s2x - nx * h2_px, s2y - ny * h2_px)
                            p1_top = QPointF(s1x - nx * h1_px, s1y - ny * h1_px)
                            poly = QPolygonF([p1_bot, p2_bot, p2_top, p1_top])
                    else:
                        # Symmetric taper about centerline
                        if el.taper_type == "haunch_double":
                            hmid_px = max(6.0, (el.h_mid / 1000.0) * self.scale)
                            p1_top = QPointF(s1x - nx * (h1_px / 2.0), s1y - ny * (h1_px / 2.0))
                            pm_top = QPointF((s1x + s2x) / 2.0 - nx * (hmid_px / 2.0), (s1y + s2y) / 2.0 - ny * (hmid_px / 2.0))
                            p2_top = QPointF(s2x - nx * (h2_px / 2.0), s2y - ny * (h2_px / 2.0))
                            p2_bot = QPointF(s2x + nx * (h2_px / 2.0), s2y + ny * (h2_px / 2.0))
                            pm_bot = QPointF((s1x + s2x) / 2.0 + nx * (hmid_px / 2.0), (s1y + s2y) / 2.0 + ny * (hmid_px / 2.0))
                            p1_bot = QPointF(s1x + nx * (h1_px / 2.0), s1y + ny * (h1_px / 2.0))
                            poly = QPolygonF([p1_top, pm_top, p2_top, p2_bot, pm_bot, p1_bot])
                        else:
                            p1_top = QPointF(s1x - nx * (h1_px / 2.0), s1y - ny * (h1_px / 2.0))
                            p2_top = QPointF(s2x - nx * (h2_px / 2.0), s2y - ny * (h2_px / 2.0))
                            p2_bot = QPointF(s2x + nx * (h2_px / 2.0), s2y + ny * (h2_px / 2.0))
                            p1_bot = QPointF(s1x + nx * (h1_px / 2.0), s1y + ny * (h1_px / 2.0))
                            poly = QPolygonF([p1_top, p2_top, p2_bot, p1_bot])

                    fill_col = QColor(245, 158, 11, 45) if is_selected else (QColor(96, 165, 250, 45) if is_hovered else QColor(55, 65, 81, 150))
                    border_col = self.color_selected if is_selected else (QColor("#FBBF24") if is_hovered else QColor("#60A5FA"))
                    painter.setBrush(QBrush(fill_col))
                    painter.setPen(QPen(border_col, 2, Qt.PenStyle.SolidLine))
                    painter.drawPolygon(poly)

                    # Draw dashed centerline axis
                    painter.setPen(QPen(border_col, 1, Qt.PenStyle.DashLine))
                    painter.drawLine(int(s1x), int(s1y), int(s2x), int(s2y))

                    # Slope k label
                    L_m = n1.distance_to(n2)
                    slope_k = el.get_slope_k(L_m)
                    slope_sgn = "+kx artan" if slope_k >= 0 else "-kx azalan"
                    label = f"E{el_id} [Tapered]: {int(el.h_start)}->{int(el.h_end)}mm ({slope_sgn})"
                    painter.setPen(QPen(QColor("#F59E0B") if is_selected else QColor("#93C5FD")))
                    painter.drawText(int(mid_x + 8), int(mid_y - 8), label)
                    continue

            pen = QPen(color, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.drawLine(int(s1x), int(s1y), int(s2x), int(s2y))

            if el.is_multi_section:
                r1, r2, r3 = el.zone_ratios
                tot = r1 + r2 + r3
                r1_n = r1 / tot if tot > 0 else 0.5
                r3_n = r3 / tot if tot > 0 else 0.5

                sec_l = el.get_left_section()
                sec_m = el.get_mid_section()
                sec_r = el.get_right_section()

                dx = s2x - s1x
                dy = s2y - s1y
                length_px = math.hypot(dx, dy)
                L_tot_m = el.length if (el.length and el.length > 0) else n1.distance_to(n2)

                if r2 <= 1e-4 and length_px > 1e-3:
                    # 2-Segment Stepped Continuous Beam (e.g. merged beams preserving original sections)
                    nx = -dy / length_px
                    ny = dx / length_px

                    h1_px = max(6.0, (sec_l.h / 1000.0) * self.scale)
                    h2_px = max(6.0, (sec_r.h / 1000.0) * self.scale)

                    smx = s1x + r1_n * dx
                    smy = s1y + r1_n * dy

                    step_align = getattr(el, "step_alignment", "top_flush")
                    if step_align == "top_flush":
                        # Flat top along line between nodes, step forms at the bottom
                        p1_top = QPointF(s1x, s1y)
                        p2_top = QPointF(s2x, s2y)
                        p2_bot = QPointF(s2x + nx * h2_px, s2y + ny * h2_px)
                        pm_bot_r = QPointF(smx + nx * h2_px, smy + ny * h2_px)
                        pm_bot_l = QPointF(smx + nx * h1_px, smy + ny * h1_px)
                        p1_bot = QPointF(s1x + nx * h1_px, s1y + ny * h1_px)
                        poly = QPolygonF([p1_top, p2_top, p2_bot, pm_bot_r, pm_bot_l, p1_bot])
                    elif step_align == "bottom_flush":
                        # Flat bottom along line between nodes, step forms at the top
                        p1_bot = QPointF(s1x, s1y)
                        p2_bot = QPointF(s2x, s2y)
                        p2_top = QPointF(s2x - nx * h2_px, s2y - ny * h2_px)
                        pm_top_r = QPointF(smx - nx * h2_px, smy - ny * h2_px)
                        pm_top_l = QPointF(smx - nx * h1_px, smy - ny * h1_px)
                        p1_top = QPointF(s1x - nx * h1_px, s1y - ny * h1_px)
                        poly = QPolygonF([p1_bot, p2_bot, p2_top, pm_top_r, pm_top_l, p1_top])
                    else:  # symmetric / center
                        p1_top = QPointF(s1x - nx * (h1_px / 2.0), s1y - ny * (h1_px / 2.0))
                        pm_top_l = QPointF(smx - nx * (h1_px / 2.0), smy - ny * (h1_px / 2.0))
                        pm_top_r = QPointF(smx - nx * (h2_px / 2.0), smy - ny * (h2_px / 2.0))
                        p2_top = QPointF(s2x - nx * (h2_px / 2.0), s2y - ny * (h2_px / 2.0))
                        p2_bot = QPointF(s2x + nx * (h2_px / 2.0), s2y + ny * (h2_px / 2.0))
                        pm_bot_r = QPointF(smx + nx * (h2_px / 2.0), smy + ny * (h2_px / 2.0))
                        pm_bot_l = QPointF(smx + nx * (h1_px / 2.0), smy + ny * (h1_px / 2.0))
                        p1_bot = QPointF(s1x + nx * (h1_px / 2.0), s1y + ny * (h1_px / 2.0))
                        poly = QPolygonF([p1_top, pm_top_l, pm_top_r, p2_top, p2_bot, pm_bot_r, pm_bot_l, p1_bot])

                    fill_col = QColor(245, 158, 11, 45) if is_selected else (QColor(96, 165, 250, 45) if is_hovered else QColor(55, 65, 81, 150))
                    border_col = self.color_selected if is_selected else (QColor("#FBBF24") if is_hovered else QColor("#38BDF8"))
                    painter.setBrush(QBrush(fill_col))
                    painter.setPen(QPen(border_col, 2, Qt.PenStyle.SolidLine))
                    painter.drawPolygon(poly)

                    # Draw dashed centerline axis
                    painter.setPen(QPen(border_col, 1, Qt.PenStyle.DashLine))
                    painter.drawLine(int(s1x), int(s1y), int(s2x), int(s2y))

                    # Step line at junction
                    painter.setPen(QPen(QColor("#38BDF8"), 2, Qt.PenStyle.SolidLine))
                    if step_align == "top_flush":
                        painter.drawLine(pm_bot_l.toPoint(), pm_bot_r.toPoint())
                    elif step_align == "bottom_flush":
                        painter.drawLine(pm_top_l.toPoint(), pm_top_r.toPoint())

                    L1_m = L_tot_m * r1_n
                    L2_m = L_tot_m * (1.0 - r1_n)
                    label = f"E{el_id} [Kademeli]: {sec_l.name} ({L1_m:.2f}m) + {sec_r.name} ({L2_m:.2f}m)"
                    painter.setPen(QPen(QColor("#F59E0B") if is_selected else QColor("#38BDF8")))
                    painter.drawText(int(mid_x + 8), int(mid_y - 12), label)

                    # Sub-labels directly inside/above each segment
                    s1_mid_x = (s1x + smx) / 2.0
                    s1_mid_y = (s1y + smy) / 2.0
                    s2_mid_x = (smx + s2x) / 2.0
                    s2_mid_y = (smy + s2y) / 2.0
                    painter.setFont(QFont("Segoe UI", 7, QFont.Weight.Bold))
                    painter.setPen(QPen(QColor("#93C5FD")))
                    painter.drawText(int(s1_mid_x - 18), int(s1_mid_y + 15), f"{sec_l.name}")
                    painter.drawText(int(s2_mid_x - 18), int(s2_mid_y + 15), f"{sec_r.name}")
                    painter.setFont(font)
                    continue

                else:
                    # Standard 3-Zone Multi-Section
                    if length_px > 1e-3:
                        nx = -dy / length_px
                        ny = dx / length_px
                        tick_len = 8.0

                        # Tick 1 at r1
                        t1_x = s1x + r1_n * dx
                        t1_y = s1y + r1_n * dy
                        painter.setPen(QPen(QColor("#38BDF8"), 2, Qt.PenStyle.DashLine))
                        painter.drawLine(
                            int(t1_x - nx * tick_len), int(t1_y - ny * tick_len),
                            int(t1_x + nx * tick_len), int(t1_y + ny * tick_len)
                        )

                        # Tick 2 at (1 - r3)
                        t2_x = s1x + (1.0 - r3_n) * dx
                        t2_y = s1y + (1.0 - r3_n) * dy
                        painter.drawLine(
                            int(t2_x - nx * tick_len), int(t2_y - ny * tick_len),
                            int(t2_x + nx * tick_len), int(t2_y + ny * tick_len)
                        )

                    label = f"E{el_id} [Multi]: {sec_l.name} | {sec_m.name} | {sec_r.name}"
                    painter.setPen(QPen(QColor("#38BDF8")))
            else:
                label = f"E{el_id}: {el.section.name}"
                painter.setPen(QPen(QColor("#D1D5DB")))

            painter.drawText(int(mid_x + 8), int(mid_y - 8), label)

        painter.restore()

    def _draw_nodes(self, painter: QPainter):
        """Draws nodes with ID labels."""
        painter.save()
        font = QFont("Segoe UI", 8)
        painter.setFont(font)

        for n_id, node in self.model.nodes.items():
            sx, sy = self.world_to_screen(node.x, node.y)
            is_sel = (n_id == self.selected_node_id)
            is_hov = (n_id == self.hovered_node_id)

            r = 7 if (is_sel or is_hov) else 5
            fill = self.color_selected if is_sel else (QColor("#60A5FA") if is_hov else self.color_node)

            painter.setPen(QPen(QColor("#111827"), 1.5))
            painter.setBrush(QBrush(fill))
            painter.drawEllipse(QPointF(sx, sy), r, r)

            # Draw Node text (e.g. N1)
            painter.setPen(QPen(QColor("#E5E7EB")))
            painter.drawText(int(sx - 15), int(sy - 10), f"N{n_id}")

        painter.restore()

    def _draw_supports(self, painter: QPainter):
        """Renders standard engineering symbols for Fixed, Pinned, and Roller supports."""
        painter.save()
        for node_id, supp in self.model.supports.items():
            node = self.model.nodes.get(node_id)
            if not node:
                continue
            sx, sy = self.world_to_screen(node.x, node.y)

            painter.setPen(QPen(self.color_support, 2))
            painter.setBrush(Qt.BrushStyle.NoBrush)

            if supp.support_type == "fixed":
                # Clamped block with hatching
                bw, bh = 24.0, 8.0
                rect = QRectF(sx - bw / 2.0, sy, bw, bh)
                painter.setBrush(QBrush(QColor("#374151")))
                painter.drawRect(rect)
                # Hatch lines
                for i in range(-2, 3):
                    hx = sx + i * 5
                    painter.drawLine(int(hx), int(sy + bh), int(hx - 4), int(sy + bh + 5))

            elif supp.support_type == "pinned":
                # Triangle
                poly = QPolygonF([
                    QPointF(sx, sy),
                    QPointF(sx - 10, sy + 16),
                    QPointF(sx + 10, sy + 16)
                ])
                painter.setBrush(QBrush(QColor("#374151")))
                painter.drawPolygon(poly)
                painter.drawLine(int(sx - 14), int(sy + 16), int(sx + 14), int(sy + 16))

            elif supp.support_type == "roller":
                # Triangle + Rollers
                poly = QPolygonF([
                    QPointF(sx, sy),
                    QPointF(sx - 9, sy + 13),
                    QPointF(sx + 9, sy + 13)
                ])
                painter.drawPolygon(poly)
                # Small roller circles
                painter.drawEllipse(QPointF(sx - 5, sy + 16), 2, 2)
                painter.drawEllipse(QPointF(sx + 5, sy + 16), 2, 2)
                painter.drawLine(int(sx - 12), int(sy + 19), int(sx + 12), int(sy + 19))

            elif supp.support_type == "spring":
                # Soil Elastic Winkler Spring: vertical zigzag coil and ground plate
                painter.setPen(QPen(QColor("#10B981"), 2))
                pts = [
                    QPointF(sx, sy),
                    QPointF(sx, sy + 4),
                    QPointF(sx - 6, sy + 8),
                    QPointF(sx + 6, sy + 12),
                    QPointF(sx - 6, sy + 16),
                    QPointF(sx + 6, sy + 20),
                    QPointF(sx, sy + 24),
                    QPointF(sx, sy + 28),
                ]
                for i in range(len(pts) - 1):
                    painter.drawLine(pts[i], pts[i+1])

                # Base plate
                painter.setPen(QPen(QColor("#9CA3AF"), 2))
                painter.drawLine(int(sx - 12), int(sy + 28), int(sx + 12), int(sy + 28))
                # Hatching underneath
                for i in range(-2, 3):
                    hx = sx + i * 4
                    painter.drawLine(int(hx), int(sy + 28), int(hx - 3), int(sy + 33))

                # Spring label
                font_spring = QFont("Segoe UI", 7, QFont.Weight.Bold)
                painter.setFont(font_spring)
                painter.setPen(QPen(QColor("#34D399")))
                k_val = supp.spring_ky if supp.spring_ky > 0 else supp.spring_kx
                k_str = f"K:{k_val/1000:.0f}k" if k_val >= 1000 else f"K:{k_val:.0f}"
                painter.drawText(int(sx + 10), int(sy + 20), k_str)

        painter.restore()

    def _draw_loads(self, painter: QPainter):
        """Draws shaped distributed loads (uniform, triangular, trapezoidal, partial), span point loads, and nodal loads/moments."""
        painter.save()
        load_font = QFont("Segoe UI", 8, QFont.Weight.Bold)
        painter.setFont(load_font)

        def _get_case_color(case: str) -> QColor:
            if case == "G":
                return QColor("#EF4444")  # Red (Dead)
            elif case == "Q":
                return QColor("#F59E0B")  # Amber (Live)
            elif case == "E":
                return QColor("#06B6D4")  # Cyan (Seismic)
            elif case == "W":
                return QColor("#A855F7")  # Purple (Wind)
            return QColor("#EF4444")

        # 1. Distributed Loads (with true visual shapes: Uniform, Triangular, Trapezoidal, Partial)
        for dl in self.model.distributed_loads:
            el = self.model.elements.get(dl.element_id)
            if not el:
                continue
            n1 = self.model.nodes[el.node_start_id]
            n2 = self.model.nodes[el.node_end_id]
            s1x, s1y = self.world_to_screen(n1.x, n1.y)
            s2x, s2y = self.world_to_screen(n2.x, n2.y)

            dx = s2x - s1x
            dy = s2y - s1y
            el_px_len = math.hypot(dx, dy)
            if el_px_len < 1e-4:
                continue

            # Direction vector
            ux = dx / el_px_len
            uy = dy / el_px_len

            # Normal vector to element (pointing upward on screen for standard downward gravity load)
            nx = -uy
            ny = ux
            if ny > 0:
                nx, ny = -nx, -ny

            # Segment range
            xs_rel = max(0.0, min(1.0, dl.x_start_rel))
            xe_rel = max(0.0, min(1.0, dl.x_end_rel))
            if xe_rel <= xs_rel:
                xe_rel = 1.0

            psx = s1x + xs_rel * dx
            psy = s1y + xs_rel * dy
            pex = s1x + xe_rel * dx
            pey = s1y + xe_rel * dy
            seg_px_len = math.hypot(pex - psx, pey - psy)

            # Magnitudes
            q1_val = dl.q1 if dl.q1 is not None else dl.q
            q2_val = dl.q2 if dl.q2 is not None else q1_val

            # Arrow heights
            max_ref = max(abs(q1_val), abs(q2_val), 10.0)
            h1 = min(48.0, max(0.0, (abs(q1_val) / max_ref) * 28.0)) if abs(q1_val) > 1e-3 else 0.0
            h2 = min(48.0, max(0.0, (abs(q2_val) / max_ref) * 28.0)) if abs(q2_val) > 1e-3 else 0.0

            is_selected = (
                self.selected_load is not None
                and self.selected_load.get("category") == "distributed"
                and self.selected_load.get("obj") is dl
            )
            case_col = _get_case_color(dl.load_case)
            if is_selected:
                fill_col = QColor(245, 158, 11, 140)  # Radiant amber
                pen_load = QPen(QColor("#FDE68A"), 2.2)
            else:
                fill_col = QColor(case_col.red(), case_col.green(), case_col.blue(), 38)
                pen_load = QPen(case_col, 1.5)
            painter.setPen(pen_load)

            # Semi-transparent fill polygon showing load shape
            top_start_x = psx + nx * h1
            top_start_y = psy + ny * h1
            top_end_x = pex + nx * h2
            top_end_y = pey + ny * h2

            poly = QPolygonF([
                QPointF(psx, psy),
                QPointF(top_start_x, top_start_y),
                QPointF(top_end_x, top_end_y),
                QPointF(pex, pey)
            ])
            painter.setBrush(QBrush(fill_col))
            painter.drawPolygon(poly)

            # Connect arrow tops (envelope line)
            if is_selected:
                painter.setPen(QPen(QColor("#F59E0B"), 3.0, Qt.PenStyle.DashLine))
            else:
                painter.setPen(QPen(case_col, 2.0, Qt.PenStyle.SolidLine))
            painter.drawLine(int(top_start_x), int(top_start_y), int(top_end_x), int(top_end_y))

            # Draw load arrows along the active range
            num_arrows = max(3, int(seg_px_len / 26.0))
            painter.setPen(pen_load)
            for i in range(num_arrows + 1):
                t = i / float(num_arrows)
                px = psx + t * (pex - psx)
                py = psy + t * (pey - psy)
                hi = (1.0 - t) * h1 + t * h2
                if hi > 3.0:
                    tx = px + nx * hi
                    ty = py + ny * hi
                    # Stem
                    painter.drawLine(int(tx), int(ty), int(px), int(py))
                    # Arrowhead pointing towards member
                    painter.drawLine(int(px), int(py), int(px + nx * 6 - ny * 3), int(py + ny * 6 + nx * 3))
                    painter.drawLine(int(px), int(py), int(px + nx * 6 + ny * 3), int(py + ny * 6 - nx * 3))

            # Partial extent dashed boundary lines
            if xs_rel > 1e-3 or xe_rel < 0.999:
                dash_pen = QPen(QColor("#9CA3AF"), 1.0, Qt.PenStyle.DashLine)
                painter.setPen(dash_pen)
                painter.drawLine(int(psx), int(psy), int(top_start_x), int(top_start_y))
                painter.drawLine(int(pex), int(pey), int(top_end_x), int(top_end_y))

            # Text labels
            case_tag = f"[{dl.load_case}]" if dl.load_case != "Total" else ""
            if is_selected:
                painter.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
                painter.setPen(QPen(QColor("#FDE68A")))
                tag_sel = "🎯 [SEÇİLİ YÜK] "
            else:
                painter.setFont(QFont("Segoe UI", 8))
                painter.setPen(QPen(QColor("#FFFFFF")))
                tag_sel = ""

            if dl.load_type == "triangular":
                mid_tx = (top_start_x + top_end_x) / 2.0
                mid_ty = (top_start_y + top_end_y) / 2.0
                q_peak = q2_val if abs(q2_val) > abs(q1_val) else q1_val
                painter.drawText(int(mid_tx - 35), int(mid_ty - 6), f"{tag_sel}Tri: {q_peak:.1f} kN/m {case_tag}")
            elif dl.load_type == "trapezoidal":
                painter.drawText(int(top_start_x - 15), int(top_start_y - 6), f"{tag_sel}q1={q1_val:.0f}")
                painter.drawText(int(top_end_x - 15), int(top_end_y - 6), f"q2={q2_val:.0f} {case_tag}")
            elif dl.load_type == "partial":
                mid_tx = (top_start_x + top_end_x) / 2.0
                mid_ty = (top_start_y + top_end_y) / 2.0
                painter.drawText(int(mid_tx - 40), int(mid_ty - 6), f"{tag_sel}q={q1_val:.1f} kN/m {case_tag}")
            else:
                mid_tx = (top_start_x + top_end_x) / 2.0
                mid_ty = (top_start_y + top_end_y) / 2.0
                painter.drawText(int(mid_tx - 30), int(mid_ty - 6), f"{tag_sel}q = {q1_val:.1f} kN/m {case_tag}")

        # 2. Concentrated Span Point Loads (ElementPointLoad)
        for epl in getattr(self.model, "element_point_loads", []):
            el = self.model.elements.get(epl.element_id)
            if not el:
                continue
            n1 = self.model.nodes[el.node_start_id]
            n2 = self.model.nodes[el.node_end_id]
            s1x, s1y = self.world_to_screen(n1.x, n1.y)
            s2x, s2y = self.world_to_screen(n2.x, n2.y)

            px = s1x + epl.x_rel * (s2x - s1x)
            py = s1y + epl.x_rel * (s2y - s1y)

            is_selected = (
                self.selected_load is not None
                and self.selected_load.get("category") == "element_point"
                and self.selected_load.get("obj") is epl
            )
            case_col = _get_case_color(epl.load_case)
            arrow_h = 36.0
            src_x = px
            src_y = py - arrow_h if epl.P < 0 else py + arrow_h
            dir_sign = 1.0 if epl.P < 0 else -1.0

            if is_selected:
                # Glowing selection halo behind arrow
                painter.setPen(QPen(QColor(245, 158, 11, 160), 6.0))
                painter.drawLine(int(src_x), int(src_y), int(px), int(py))
                pen_pt = QPen(QColor("#FDE68A"), 3.5)
            else:
                pen_pt = QPen(case_col, 2.5)
            painter.setPen(pen_pt)

            painter.drawLine(int(src_x), int(src_y), int(px), int(py))
            painter.drawLine(int(px), int(py), int(px - 5), int(py - dir_sign * 8))
            painter.drawLine(int(px), int(py), int(px + 5), int(py - dir_sign * 8))

            el_len = el.length or n1.distance_to(n2)
            loc_m = epl.x_rel * el_len
            if is_selected:
                painter.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
                painter.setPen(QPen(QColor("#FDE68A")))
                painter.drawText(int(px + 8), int(src_y + 14), f"🎯 [SEÇİLİ] P={epl.P:.1f}kN (x={loc_m:.2f}m) [{epl.load_case}]")
            else:
                painter.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
                painter.setPen(QPen(QColor("#FFFFFF")))
                painter.drawText(int(px + 8), int(src_y + 14), f"P={epl.P:.1f}kN (x={loc_m:.2f}m) [{epl.load_case}]")

        # 3. Nodal Point Loads and Bending Moments
        for pl in self.model.point_loads:
            node = self.model.nodes.get(pl.node_id)
            if not node:
                continue
            sx, sy = self.world_to_screen(node.x, node.y)
            arrow_len = 35.0
            is_selected = (
                self.selected_load is not None
                and self.selected_load.get("category") == "node_point"
                and self.selected_load.get("obj") is pl
            )
            case_col = _get_case_color(pl.load_case)

            if is_selected:
                pen = QPen(QColor("#FDE68A"), 3.5)
            else:
                pen = QPen(case_col, 2.5)
            painter.setPen(pen)

            # Vertical load (Fy)
            if abs(pl.Fy) > 1e-3:
                dir_y = 1.0 if pl.Fy < 0 else -1.0
                src_y = sy - dir_y * arrow_len
                painter.drawLine(int(sx), int(src_y), int(sx), int(sy))
                painter.drawLine(int(sx), int(sy), int(sx - 4), int(sy - dir_y * 8))
                painter.drawLine(int(sx), int(sy), int(sx + 4), int(sy - dir_y * 8))
                if is_selected:
                    painter.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
                    painter.setPen(QPen(QColor("#FDE68A")))
                    painter.drawText(int(sx + 8), int(src_y + 12), f"🎯 [SEÇİLİ] Fy={pl.Fy:.1f}kN [{pl.load_case}]")
                else:
                    painter.setFont(QFont("Segoe UI", 8))
                    painter.setPen(QPen(QColor("#FFFFFF")))
                    painter.drawText(int(sx + 8), int(src_y + 12), f"Fy={pl.Fy:.1f}kN [{pl.load_case}]")
                painter.setPen(pen)

            # Horizontal load (Fx)
            if abs(pl.Fx) > 1e-3:
                dir_x = 1.0 if pl.Fx > 0 else -1.0
                src_x = sx - dir_x * arrow_len
                painter.drawLine(int(src_x), int(sy), int(sx), int(sy))
                painter.drawLine(int(sx), int(sy), int(sx - dir_x * 8), int(sy - 4))
                painter.drawLine(int(sx), int(sy), int(sx - dir_x * 8), int(sy + 4))
                if is_selected:
                    painter.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
                    painter.setPen(QPen(QColor("#FDE68A")))
                    painter.drawText(int(src_x), int(sy - 8), f"🎯 [SEÇİLİ] Fx={pl.Fx:.1f}kN [{pl.load_case}]")
                else:
                    painter.setFont(QFont("Segoe UI", 8))
                    painter.setPen(QPen(QColor("#FFFFFF")))
                    painter.drawText(int(src_x), int(sy - 8), f"Fx={pl.Fx:.1f}kN [{pl.load_case}]")
                painter.setPen(pen)

            # Nodal Bending Moment (Mz)
            if abs(pl.Mz) > 1e-3:
                r_arc = 18.0
                rect_arc = QRectF(sx - r_arc, sy - r_arc, 2 * r_arc, 2 * r_arc)
                pen_m = QPen(case_col, 2.0, Qt.PenStyle.SolidLine)
                painter.setPen(pen_m)
                painter.setBrush(Qt.BrushStyle.NoBrush)

                # CCW (positive) vs CW (negative)
                if pl.Mz > 0:
                    painter.drawArc(rect_arc, int(30 * 16), int(260 * 16))
                    # CCW Arrowhead at top
                    tip_x = sx - r_arc * 0.5
                    tip_y = sy - r_arc * 0.86
                    painter.drawLine(int(tip_x), int(tip_y), int(tip_x - 5), int(tip_y + 4))
                    painter.drawLine(int(tip_x), int(tip_y), int(tip_x + 1), int(tip_y + 6))
                else:
                    painter.drawArc(rect_arc, int(-30 * 16), int(-260 * 16))
                    tip_x = sx + r_arc * 0.5
                    tip_y = sy - r_arc * 0.86
                    painter.drawLine(int(tip_x), int(tip_y), int(tip_x + 5), int(tip_y + 4))
                    painter.drawLine(int(tip_x), int(tip_y), int(tip_x - 1), int(tip_y + 6))

                painter.setPen(QPen(QColor("#FFFFFF")))
                painter.drawText(int(sx + r_arc + 4), int(sy - 4), f"Mz={pl.Mz:.1f}kNm [{pl.load_case}]")

        painter.restore()

    # --- CAD Drafting Modes & Snapping Settings ---
    def set_mode(self, mode: str):
        """Set CAD interaction mode: 'select', 'draw_beam', 'draw_column', 'draw_tapered', 'draw_node', or 'draw'."""
        self.mode = mode
        if self.mode not in ("draw", "draw_beam", "draw_column", "draw_tapered"):
            self.draw_start_node_id = None
            if hasattr(self, "hud"):
                self.hud.hide()
        self.mode_changed.emit(self.mode)
        self.update()

    def set_ortho_mode(self, enabled: bool):
        """Toggles Ortho Mode (constrains drawing to 0, 90, 180, 270 deg)."""
        self.ortho_mode = bool(enabled)
        self.ortho_changed.emit(self.ortho_mode)
        self.update()

    def set_polar_angle_step(self, step_deg: float):
        """Sets Polar Tracking increment in degrees (45, 30, 15, or 0 to disable)."""
        self.polar_angle_step = float(step_deg)
        self.polar_changed.emit(self.polar_angle_step)
        self.update()

    def set_grid_visibility(self, visible: bool):
        """Toggles metric grid visibility."""
        self.show_grid = bool(visible)
        self.grid_changed.emit(self.show_grid)
        self.update()

    def set_grid_snap(self, enabled: bool, size: float = 0.5):
        """Configures metric grid snapping."""
        self.grid_snap = bool(enabled)
        self.grid_size = float(size) if size > 0 else 0.5
        self.update()

    def set_active_section(self, sec: CrossSection):
        """Sets the active cross-section for new members and quick-assign."""
        self.active_section = sec
        self.active_section_changed.emit(sec)
        self.update()

    def set_active_taper_config(self, cfg: Dict[str, Any]):
        """Sets the active tapered / haunched drafting configuration for draw_tapered mode."""
        self.active_taper_config.update(cfg)
        self.update()

    def calculate_cad_target_pos(
        self, raw_wx: float, raw_wy: float
    ) -> Tuple[float, float, float, float, Optional[float]]:
        """
        Calculates snapped target world coordinates (w2x, w2y), polar length L (m),
        polar angle θ (deg, 0..360), and active snap guideline angle (deg).
        """
        if (
            self.draw_start_node_id is not None
            and self.model
            and self.draw_start_node_id in self.model.nodes
        ):
            n1 = self.model.nodes[self.draw_start_node_id]
            dx = raw_wx - n1.x
            dy = raw_wy - n1.y
            raw_L = math.hypot(dx, dy)
            raw_ang = (math.degrees(math.atan2(dy, dx))) % 360.0

            if self.ortho_mode:
                # Constrain strictly to 0, 90, 180, or 270 degrees
                if abs(dx) >= abs(dy):
                    target_ang = 0.0 if dx >= 0 else 180.0
                    target_L = abs(dx)
                    target_wx = raw_wx
                    target_wy = n1.y
                else:
                    target_ang = 90.0 if dy >= 0 else 270.0
                    target_L = abs(dy)
                    target_wx = n1.x
                    target_wy = raw_wy

                if self.grid_snap and self.grid_size > 0.0:
                    if abs(dx) >= abs(dy):
                        target_wx = n1.x + round(dx / self.grid_size) * self.grid_size
                        target_L = abs(target_wx - n1.x)
                    else:
                        target_wy = n1.y + round(dy / self.grid_size) * self.grid_size
                        target_L = abs(target_wy - n1.y)
                return target_wx, target_wy, target_L, target_ang, target_ang

            if self.polar_angle_step > 0.0:
                step = self.polar_angle_step
                nearest = round(raw_ang / step) * step
                diff = abs((raw_ang - nearest + 180.0) % 360.0 - 180.0)
                if diff <= 4.5:
                    snap_ang = nearest % 360.0
                    rad = math.radians(snap_ang)
                    target_L = raw_L
                    if self.grid_snap and self.grid_size > 0.0:
                        target_L = max(self.grid_size, round(raw_L / self.grid_size) * self.grid_size)
                    target_wx = n1.x + target_L * math.cos(rad)
                    target_wy = n1.y + target_L * math.sin(rad)
                    return target_wx, target_wy, target_L, snap_ang, snap_ang

            if self.grid_snap and self.grid_size > 0.0:
                target_wx = round(raw_wx / self.grid_size) * self.grid_size
                target_wy = round(raw_wy / self.grid_size) * self.grid_size
                new_dx = target_wx - n1.x
                new_dy = target_wy - n1.y
                target_L = math.hypot(new_dx, new_dy)
                target_ang = (math.degrees(math.atan2(new_dy, new_dx))) % 360.0
                return target_wx, target_wy, target_L, target_ang, None

            return raw_wx, raw_wy, raw_L, raw_ang, None

        # When no start node is active (e.g. initial placement or draw_node)
        if self.grid_snap and self.grid_size > 0.0:
            snap_wx = round(raw_wx / self.grid_size) * self.grid_size
            snap_wy = round(raw_wy / self.grid_size) * self.grid_size
            return snap_wx, snap_wy, 0.0, 0.0, None

        return raw_wx, raw_wy, 0.0, 0.0, None

    def commit_polar_input(self, length: float, angle_deg: float):
        """Creates a structural member from draw_start_node_id along given length and angle."""
        if not self.model or self.draw_start_node_id is None:
            return
        if self.draw_start_node_id not in self.model.nodes:
            return
        n1 = self.model.nodes[self.draw_start_node_id]
        rad = math.radians(angle_deg % 360.0)
        target_x = round(n1.x + length * math.cos(rad), 4)
        target_y = round(n1.y + length * math.sin(rad), 4)

        self.snapshot_undo("Kiriş/Kolon Çizimi (CAD)")
        target_node = self.model.add_node(target_x, target_y)
        if target_node.id != n1.id:
            el_type = "column" if self.mode == "draw_column" else "beam"
            el = self.model.add_element(
                n1.id, target_node.id,
                section=self.active_section,
                element_type=el_type
            )
            if self.mode == "draw_tapered":
                cfg = self.active_taper_config
                el.set_tapered(
                    taper_type=cfg.get("taper_type", "linear"),
                    h_start=cfg.get("h_start", 400.0),
                    h_end=cfg.get("h_end", 700.0),
                    h_mid=cfg.get("h_mid", 450.0),
                    b=cfg.get("b", 300.0),
                    taper_alignment=cfg.get("taper_alignment", "bottom_haunch")
                )
            self.selected_element_id = el.id
            self.element_selected.emit(el.id)
            self.draw_start_node_id = target_node.id  # continuous drafting
            self.model_modified.emit()
            if hasattr(self, "hud"):
                self.hud.reset_locks()
        self.update()

    def _on_hud_submitted(self, length: float, angle: float):
        self.commit_polar_input(length, angle)

    def _on_hud_cancelled(self):
        self.draw_start_node_id = None
        if hasattr(self, "hud"):
            self.hud.hide()
        self.update()

    def delete_selected(self):
        """Public CAD action: deletes selected load, member(s), or node and cleans up dependencies."""
        if not self.model:
            return
        if self.selected_load is None and not self.selected_element_ids and self.selected_element_id is None and self.selected_node_id is None:
            return
        self.snapshot_undo("Sil")
        if self.selected_load is not None:
            self._delete_selected_load(snapshot=False)
            return
        if self.selected_element_ids:
            for eid in list(self.selected_element_ids):
                self._delete_element(eid, snapshot=False)
            self.selected_element_ids.clear()
            self.selected_element_id = None
        elif self.selected_element_id is not None:
            self._delete_element(self.selected_element_id, snapshot=False)
        elif self.selected_node_id is not None:
            self._delete_node(self.selected_node_id, snapshot=False)

    def _delete_selected_load(self, snapshot: bool = True):
        """Deletes currently selected load from the model without affecting the structural element or node."""
        if not self.selected_load or not self.model:
            return
        if snapshot:
            self.snapshot_undo("Yük Sil")
        cat = self.selected_load.get("category")
        obj = self.selected_load.get("obj")
        if cat == "distributed":
            self.model.remove_distributed_load(self.selected_load["element_id"], load_obj=obj)
        elif cat == "element_point":
            self.model.remove_element_point_load(self.selected_load["element_id"], load_obj=obj)
        elif cat == "node_point":
            self.model.remove_point_load(self.selected_load["node_id"], load_obj=obj)
        self.selected_load = None
        self.selection_cleared.emit()
        self.model_modified.emit()
        self.update()

    def _delete_specific_load(self, category: str, target_id: int, load_obj: Any):
        """Removes a specific load object from model and refreshes."""
        if not self.model:
            return
        self.snapshot_undo("Yük Sil")
        if category == "distributed":
            self.model.remove_distributed_load(target_id, load_obj=load_obj)
        elif category == "element_point":
            self.model.remove_element_point_load(target_id, load_obj=load_obj)
        elif category == "node_point":
            self.model.remove_point_load(target_id, load_obj=load_obj)
        if self.selected_load and self.selected_load.get("obj") is load_obj:
            self.selected_load = None
            self.selection_cleared.emit()
        self.model_modified.emit()
        self.update()

    def _clear_element_loads(self, element_id: int):
        """Removes all loads from an element without deleting the element."""
        if not self.model:
            return
        self.snapshot_undo("Eleman Yüklerini Temizle")
        self.model.clear_element_loads(element_id)
        if self.selected_load and self.selected_load.get("element_id") == element_id:
            self.selected_load = None
            self.selection_cleared.emit()
        self.model_modified.emit()
        self.update()

    def _clear_node_loads(self, node_id: int):
        """Removes all loads from a node without deleting the node."""
        if not self.model:
            return
        self.snapshot_undo("Düğüm Yüklerini Temizle")
        self.model.clear_node_loads(node_id)
        if self.selected_load and self.selected_load.get("node_id") == node_id:
            self.selected_load = None
            self.selection_cleared.emit()
        self.model_modified.emit()
        self.update()

    def _draw_drafting_preview(self, painter: QPainter):
        """Draws AutoCAD-style rubber-band preview, polar tracking rays, and snap rings."""
        if (
            self.mode not in ("draw", "draw_beam", "draw_column", "draw_tapered")
            or self.draw_start_node_id is None
            or not self.model
        ):
            if hasattr(self, "hud") and self.hud.isVisible():
                self.hud.hide()
            return

        n1 = self.model.nodes.get(self.draw_start_node_id)
        if not n1:
            return

        s1x, s1y = self.world_to_screen(n1.x, n1.y)

        if self.hovered_node_id is not None and self.hovered_node_id in self.model.nodes:
            target_node = self.model.nodes[self.hovered_node_id]
            w2x, w2y = target_node.x, target_node.y
            s2x, s2y = self.world_to_screen(w2x, w2y)
            dx = w2x - n1.x
            dy = w2y - n1.y
            length = math.hypot(dx, dy)
            angle = (math.degrees(math.atan2(dy, dx))) % 360.0
            snap_angle = None
        else:
            w2x, w2y, length, angle, snap_angle = self.calculate_cad_target_pos(
                self.current_world_pos[0], self.current_world_pos[1]
            )
            s2x, s2y = self.world_to_screen(w2x, w2y)

        self.active_polar_guide_angle = snap_angle

        painter.save()

        # 1. Infinite Polar / Ortho Alignment Guide Ray (Green or Yellow Dashed)
        if snap_angle is not None:
            guide_color = QColor("#EAB308") if self.ortho_mode else QColor("#10B981")
            guide_pen = QPen(guide_color, 1.2, Qt.PenStyle.DashLine)
            painter.setPen(guide_pen)
            rad = math.radians(snap_angle)
            ray_dx = math.cos(rad) * 4000.0
            ray_dy = -math.sin(rad) * 4000.0
            painter.drawLine(int(s1x - ray_dx), int(s1y - ray_dy), int(s1x + ray_dx), int(s1y + ray_dy))

            badge_text = f"Ortho: {snap_angle:.0f}°" if self.ortho_mode else f"Polar: {snap_angle:.0f}°"
            painter.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
            painter.setPen(QPen(guide_color))
            painter.drawText(int(s2x + 16), int(s2y - 20), badge_text)

        # 2. Member Elastic Rubber-Band Preview (Polygon for tapered, Line for standard)
        if self.mode == "draw_tapered":
            dx = s2x - s1x
            dy = s2y - s1y
            length_px = math.hypot(dx, dy)
            cfg = self.active_taper_config
            h1 = cfg.get("h_start", 400.0)
            h2 = cfg.get("h_end", 700.0)
            hmid = cfg.get("h_mid", 450.0)
            alignment = cfg.get("taper_alignment", "bottom_haunch")
            t_type = cfg.get("taper_type", "linear")

            if length_px > 1e-3:
                ux = dx / length_px
                uy = dy / length_px
                nx = -uy
                ny = ux

                h1_px = max(6.0, (h1 / 1000.0) * self.scale)
                h2_px = max(6.0, (h2 / 1000.0) * self.scale)

                if alignment == "bottom_haunch":
                    p1_top = QPointF(s1x, s1y)
                    p2_top = QPointF(s2x, s2y)
                    p2_bot = QPointF(s2x + nx * h2_px, s2y + ny * h2_px)
                    p1_bot = QPointF(s1x + nx * h1_px, s1y + ny * h1_px)
                    if t_type == "haunch_double":
                        hmid_px = max(6.0, (hmid / 1000.0) * self.scale)
                        pm_top = QPointF((s1x + s2x) / 2.0, (s1y + s2y) / 2.0)
                        pm_bot = QPointF((s1x + s2x) / 2.0 + nx * hmid_px, (s1y + s2y) / 2.0 + ny * hmid_px)
                        poly = QPolygonF([p1_top, pm_top, p2_top, p2_bot, pm_bot, p1_bot])
                    else:
                        poly = QPolygonF([p1_top, p2_top, p2_bot, p1_bot])
                elif alignment == "top_haunch":
                    p1_bot = QPointF(s1x, s1y)
                    p2_bot = QPointF(s2x, s2y)
                    if t_type == "haunch_double":
                        hmid_px = max(6.0, (hmid / 1000.0) * self.scale)
                        pm_bot = QPointF((s1x + s2x) / 2.0, (s1y + s2y) / 2.0)
                        pm_top = QPointF((s1x + s2x) / 2.0 - nx * hmid_px, (s1y + s2y) / 2.0 - ny * hmid_px)
                        p2_top = QPointF(s2x - nx * h2_px, s2y - ny * h2_px)
                        p1_top = QPointF(s1x - nx * h1_px, s1y - ny * h1_px)
                        poly = QPolygonF([p1_bot, pm_bot, p2_bot, p2_top, pm_top, p1_top])
                    else:
                        p2_top = QPointF(s2x - nx * h2_px, s2y - ny * h2_px)
                        p1_top = QPointF(s1x - nx * h1_px, s1y - ny * h1_px)
                        poly = QPolygonF([p1_bot, p2_bot, p2_top, p1_top])
                else:
                    if t_type == "haunch_double":
                        hmid_px = max(6.0, (hmid / 1000.0) * self.scale)
                        p1_top = QPointF(s1x - nx * (h1_px / 2.0), s1y - ny * (h1_px / 2.0))
                        pm_top = QPointF((s1x + s2x) / 2.0 - nx * (hmid_px / 2.0), (s1y + s2y) / 2.0 - ny * (hmid_px / 2.0))
                        p2_top = QPointF(s2x - nx * (h2_px / 2.0), s2y - ny * (h2_px / 2.0))
                        p2_bot = QPointF(s2x + nx * (h2_px / 2.0), s2y + ny * (h2_px / 2.0))
                        pm_bot = QPointF((s1x + s2x) / 2.0 + nx * (hmid_px / 2.0), (s1y + s2y) / 2.0 + ny * (hmid_px / 2.0))
                        p1_bot = QPointF(s1x + nx * (h1_px / 2.0), s1y + ny * (h1_px / 2.0))
                        poly = QPolygonF([p1_top, pm_top, p2_top, p2_bot, pm_bot, p1_bot])
                    else:
                        p1_top = QPointF(s1x - nx * (h1_px / 2.0), s1y - ny * (h1_px / 2.0))
                        p2_top = QPointF(s2x - nx * (h2_px / 2.0), s2y - ny * (h2_px / 2.0))
                        p2_bot = QPointF(s2x + nx * (h2_px / 2.0), s2y + ny * (h2_px / 2.0))
                        p1_bot = QPointF(s1x + nx * (h1_px / 2.0), s1y + ny * (h1_px / 2.0))
                        poly = QPolygonF([p1_top, p2_top, p2_bot, p1_bot])

                painter.setBrush(QBrush(QColor(245, 158, 11, 60)))
                painter.setPen(QPen(QColor("#F59E0B"), 2, Qt.PenStyle.DashLine))
                painter.drawPolygon(poly)

                # Axis centerline
                painter.setPen(QPen(QColor("#FDE68A"), 1.2, Qt.PenStyle.DotLine))
                painter.drawLine(int(s1x), int(s1y), int(s2x), int(s2y))
            else:
                pen = QPen(QColor("#F59E0B"), 2.5, Qt.PenStyle.DashLine, Qt.PenCapStyle.RoundCap)
                painter.setPen(pen)
                painter.drawLine(int(s1x), int(s1y), int(s2x), int(s2y))
        else:
            beam_col = QColor("#38BDF8") if self.mode == "draw_column" else QColor("#F59E0B")
            pen = QPen(beam_col, 2.5, Qt.PenStyle.DashLine, Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.drawLine(int(s1x), int(s1y), int(s2x), int(s2y))

        # 3. Floating Dimension / Section Tag
        mid_x = (s1x + s2x) / 2.0
        mid_y = (s1y + s2y) / 2.0
        painter.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
        painter.setPen(QPen(QColor("#FDE68A")))
        if self.mode == "draw_tapered":
            cfg = self.active_taper_config
            h1 = cfg.get("h_start", 400.0)
            h2 = cfg.get("h_end", 700.0)
            sign = "+kx" if h2 >= h1 else "-kx"
            align_desc = "Üst Düz" if cfg.get("taper_alignment") == "bottom_haunch" else ("Alt Düz" if cfg.get("taper_alignment") == "top_haunch" else "Simetrik")
            tag_text = f"Kamalı ({sign}): L={length:.2f}m [h: {h1:.0f}→{h2:.0f}mm, {align_desc}]"
        elif self.mode == "draw_column":
            tag_text = f"Kolon: L={length:.2f}m [{self.active_section.name}]"
        else:
            tag_text = f"Kiriş: L={length:.2f}m [{self.active_section.name}]"
        painter.drawText(int(mid_x + 10), int(mid_y - 10), tag_text)

        # 4. Target Snap Ring
        ring_col = QColor("#F59E0B") if self.mode == "draw_tapered" else (QColor("#38BDF8") if self.mode == "draw_column" else QColor("#F59E0B"))
        painter.setPen(QPen(ring_col, 2))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(QPointF(s2x, s2y), 8, 8)
        painter.restore()

        # 5. Position and update Dynamic Input HUD
        if hasattr(self, "hud"):
            cur_cursor = self.mapFromGlobal(self.cursor().pos())
            self.hud.update_from_mouse(length, angle)
            self.hud.show_near_cursor(cur_cursor, self.rect())

    def _draw_mode_banner(self, painter: QPainter):
        """Displays informative CAD status banner at the top of the canvas."""
        if self.mode == "select" and not self.ortho_mode and self.polar_angle_step == 0.0:
            return

        painter.save()
        banner_w = 520
        banner_h = 32
        banner_rect = QRectF(16, 16, banner_w, banner_h)

        painter.setBrush(QBrush(QColor(17, 24, 39, 230)))
        border_col = QColor("#38BDF8") if self.mode == "draw_column" else QColor("#F59E0B")
        painter.setPen(QPen(border_col, 1.5))
        painter.drawRoundedRect(banner_rect, 6, 6)

        painter.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
        mode_titles = {
            "select": "👆 SEÇİM / İNCELE",
            "draw_beam": "➕ KİRİŞ ÇİZİMİ",
            "draw_column": "➕ KOLON ÇİZİMİ",
            "draw_tapered": "📐 KAMALI (YAMUK) KİRİŞ ÇİZİMİ",
            "draw_node": "⚪ DÜĞÜM (JOINT) EKLE",
            "draw": "✏️ ELEMAN ÇİZİMİ"
        }
        title = mode_titles.get(self.mode, "CAD ÇİZİM")
        ortho_str = "ON" if self.ortho_mode else "OFF"
        polar_str = f"{self.polar_angle_step:.0f}°" if self.polar_angle_step > 0 else "OFF"
        grid_str = f"{self.grid_size:.2f}m" if self.grid_snap else "OFF"

        text = f"{title} | Ortho [F8]: {ortho_str} | Polar: {polar_str} | Snap [F7]: {grid_str}"
        painter.setPen(QPen(QColor("#F9FAFB")))
        painter.drawText(banner_rect, Qt.AlignmentFlag.AlignCenter, text)
        painter.restore()

    # --- Mouse & Viewport Events ---
    def wheelEvent(self, event: QWheelEvent):
        """Zoom centered at cursor."""
        angle = event.angleDelta().y()
        factor = 1.15 if angle > 0 else 1.0 / 1.15

        cursor_x = event.position().x()
        cursor_y = event.position().y()

        wx, wy = self.screen_to_world(cursor_x, cursor_y)
        self.scale = max(5.0, min(self.scale * factor, 600.0))

        self.origin_x = cursor_x - wx * self.scale
        self.origin_y = cursor_y + wy * self.scale
        self.update()

    def keyPressEvent(self, event: QKeyEvent):
        # Handle Undo (Ctrl+Z) and Redo (Ctrl+Y / Ctrl+Shift+Z)
        if event.matches(QKeySequence.StandardKey.Undo) or (event.modifiers() == Qt.KeyboardModifier.ControlModifier and event.key() == Qt.Key.Key_Z):
            if self.undo_manager:
                self.undo_manager.undo()
                event.accept()
                return
        elif event.matches(QKeySequence.StandardKey.Redo) or \
             (event.modifiers() == Qt.KeyboardModifier.ControlModifier and event.key() == Qt.Key.Key_Y) or \
             (event.modifiers() == (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier) and event.key() == Qt.Key.Key_Z):
            if self.undo_manager:
                self.undo_manager.redo()
                event.accept()
                return
        elif event.key() == Qt.Key.Key_Escape:
            if self.draw_start_node_id is not None:
                self.draw_start_node_id = None
                if hasattr(self, "hud"):
                    self.hud.hide()
            else:
                self.selected_element_id = None
                self.selected_element_ids.clear()
                self.selected_node_id = None
                self.selected_load = None
                self.selection_cleared.emit()
                self.set_mode("select")
            self.update()
        elif event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self.delete_selected()
        elif event.key() == Qt.Key.Key_F8:
            self.set_ortho_mode(not self.ortho_mode)
        elif event.key() == Qt.Key.Key_F7:
            self.set_grid_visibility(not self.show_grid)
        else:
            super().keyPressEvent(event)

    def mousePressEvent(self, event: QMouseEvent):
        if event.button() == Qt.MouseButton.MiddleButton:
            self.is_panning = True
            self.last_mouse_pos = event.position()
        elif event.button() == Qt.MouseButton.RightButton:
            self.right_click_pos = event.position()
            self.has_dragged_right = False
            self.last_mouse_pos = event.position()
        elif event.button() == Qt.MouseButton.LeftButton:
            if self.mode == "draw_node":
                wx, wy = self.screen_to_world(event.position().x(), event.position().y())
                snap_wx, snap_wy, _, _, _ = self.calculate_cad_target_pos(wx, wy)
                self.snapshot_undo("Düğüm Ekle")
                node = self.model.add_node(round(snap_wx, 4), round(snap_wy, 4))
                self.selected_node_id = node.id
                self.selected_element_id = None
                self.node_selected.emit(node.id)
                self.model_modified.emit()
                self.update()
                return

            if self.mode in ("draw", "draw_beam", "draw_column", "draw_tapered"):
                wx, wy = self.screen_to_world(event.position().x(), event.position().y())
                if self.draw_start_node_id is None:
                    if self.hovered_node_id is not None:
                        self.draw_start_node_id = self.hovered_node_id
                    else:
                        snap_wx, snap_wy, _, _, _ = self.calculate_cad_target_pos(wx, wy)
                        self.snapshot_undo("Düğüm Ekle")
                        node = self.model.add_node(round(snap_wx, 4), round(snap_wy, 4))
                        self.draw_start_node_id = node.id
                    if hasattr(self, "hud"):
                        self.hud.reset_locks()
                else:
                    if self.hovered_node_id is not None:
                        target_id = self.hovered_node_id
                    else:
                        snap_wx, snap_wy, _, _, _ = self.calculate_cad_target_pos(wx, wy)
                        target_node = self.model.add_node(round(snap_wx, 4), round(snap_wy, 4))
                        target_id = target_node.id

                    if target_id != self.draw_start_node_id:
                        self.snapshot_undo("Eleman Çizimi")
                        el_type = "column" if self.mode == "draw_column" else "beam"
                        el = self.model.add_element(
                            self.draw_start_node_id, target_id,
                            section=self.active_section,
                            element_type=el_type
                        )
                        if self.mode == "draw_tapered":
                            cfg = self.active_taper_config
                            el.set_tapered(
                                taper_type=cfg.get("taper_type", "linear"),
                                h_start=cfg.get("h_start", 400.0),
                                h_end=cfg.get("h_end", 700.0),
                                h_mid=cfg.get("h_mid", 450.0),
                                b=cfg.get("b", 300.0),
                                taper_alignment=cfg.get("taper_alignment", "bottom_haunch")
                            )
                        self.selected_element_id = el.id
                        self.element_selected.emit(el.id)
                        self.draw_start_node_id = target_id  # continuous drafting
                        self.model_modified.emit()
                        if hasattr(self, "hud"):
                            self.hud.reset_locks()
                self.update()
            else:
                # 1. First priority: Check if a load was clicked directly
                clicked_load = self._find_load_at(event.position().x(), event.position().y())
                if clicked_load is not None:
                    self.selected_load = clicked_load
                    self.selected_element_id = None
                    self.selected_element_ids.clear()
                    self.selected_node_id = None
                    self.load_selected.emit(clicked_load)
                    self.update()
                    return

                # Normal click selection (supports Shift/Ctrl multi-selection)
                self.selected_load = None
                clicked_el = self._find_element_at(event.position().x(), event.position().y())
                clicked_node = self._find_node_at(event.position().x(), event.position().y())
                is_multi = bool(event.modifiers() & (Qt.KeyboardModifier.ShiftModifier | Qt.KeyboardModifier.ControlModifier))

                if clicked_el is not None:
                    if is_multi:
                        if clicked_el in self.selected_element_ids:
                            self.selected_element_ids.remove(clicked_el)
                            self.selected_element_id = next(iter(self.selected_element_ids), None)
                        else:
                            self.selected_element_ids.add(clicked_el)
                            self.selected_element_id = clicked_el
                    else:
                        self.selected_element_ids = {clicked_el}
                        self.selected_element_id = clicked_el
                    self.selected_node_id = None
                    if self.selected_element_id is not None:
                        self.element_selected.emit(self.selected_element_id)
                elif clicked_node is not None:
                    if not is_multi:
                        self.selected_element_ids.clear()
                        self.selected_element_id = None
                    self.selected_node_id = clicked_node
                    self.node_selected.emit(clicked_node)
                else:
                    self.selected_element_ids.clear()
                    self.selected_element_id = None
                    self.selected_node_id = None
                    self.selection_cleared.emit()
                self.update()

    def mouseMoveEvent(self, event: QMouseEvent):
        curr_pos = event.position()
        wx, wy = self.screen_to_world(curr_pos.x(), curr_pos.y())
        self.current_world_pos = (wx, wy)
        self.mouse_moved.emit(wx, wy)

        if event.buttons() & Qt.MouseButton.RightButton:
            delta_drag = (curr_pos - self.right_click_pos).manhattanLength()
            if delta_drag > 5.0:
                self.is_panning = True
                self.has_dragged_right = True

        if self.is_panning:
            delta = curr_pos - self.last_mouse_pos
            self.origin_x += delta.x()
            self.origin_y += delta.y()
            self.last_mouse_pos = curr_pos
            self.update()
        else:
            prev_hov_el = self.hovered_element_id
            prev_hov_node = self.hovered_node_id
            self.hovered_element_id = self._find_element_at(curr_pos.x(), curr_pos.y())
            self.hovered_node_id = self._find_node_at(curr_pos.x(), curr_pos.y())

            if (
                self.hovered_element_id != prev_hov_el
                or self.hovered_node_id != prev_hov_node
                or self.mode in ("draw", "draw_beam", "draw_column", "draw_tapered")
            ):
                self.update()

    def mouseReleaseEvent(self, event: QMouseEvent):
        if event.button() == Qt.MouseButton.MiddleButton:
            self.is_panning = False
        elif event.button() == Qt.MouseButton.RightButton:
            if not self.has_dragged_right:
                if self.mode in ("draw", "draw_beam", "draw_column", "draw_tapered") and self.draw_start_node_id is not None:
                    self.draw_start_node_id = None
                    if hasattr(self, "hud"):
                        self.hud.hide()
                    self.update()
                else:
                    self._show_context_menu(event.globalPosition().toPoint(), event.position().x(), event.position().y())
            self.is_panning = False
            self.has_dragged_right = False

    # --- Right-Click Context Menu ---
    def _show_context_menu(self, global_pos, sx: float, sy: float):
        if not self.model:
            return
        wx, wy = self.screen_to_world(sx, sy)

        # 1. Check if right-clicked directly on a load
        clicked_load = self._find_load_at(sx, sy)
        if clicked_load is not None:
            self.selected_load = clicked_load
            self.selected_element_id = None
            self.selected_element_ids.clear()
            self.selected_node_id = None
            self.load_selected.emit(clicked_load)
            self.update()

            menu = QMenu(self)
            menu.setStyleSheet("""
                QMenu {
                    background-color: #1F2937;
                    color: #FFFFFF;
                    border: 1px solid #4B5563;
                    padding: 4px;
                }
                QMenu::item {
                    padding: 6px 20px;
                    border-radius: 3px;
                }
                QMenu::item:selected {
                    background-color: #2563EB;
                }
            """)
            lbl = clicked_load.get("desc", "Yük")
            act_del_this = menu.addAction(f"🗑️ Bu Yükü Sil ({lbl})")
            act_del_this.triggered.connect(self.delete_selected)

            if clicked_load.get("category") in ("distributed", "element_point"):
                eid = clicked_load["element_id"]
                act_clear_el = menu.addAction(f"🗑️ Eleman E{eid} Üzerindeki Tüm Yükleri Sil")
                act_clear_el.triggered.connect(lambda: self._clear_element_loads(eid))
            elif clicked_load.get("category") == "node_point":
                nid = clicked_load["node_id"]
                act_clear_node = menu.addAction(f"🗑️ Düğüm N{nid} Üzerindeki Tüm Yükleri Sil")
                act_clear_node.triggered.connect(lambda: self._clear_node_loads(nid))

            menu.addSeparator()
            act_manage = menu.addAction("📋 Model Yüklerini Yönet / Sil...")
            act_manage.triggered.connect(self.manage_loads_requested.emit)

            menu.exec(global_pos)
            return

        clicked_el = self._find_element_at(sx, sy)
        clicked_node = self._find_node_at(sx, sy)

        menu = QMenu(self)
        menu.setStyleSheet("""
            QMenu {
                background-color: #1F2937;
                color: #FFFFFF;
                border: 1px solid #4B5563;
                padding: 4px;
            }
            QMenu::item {
                padding: 6px 20px;
                border-radius: 3px;
            }
            QMenu::item:selected {
                background-color: #2563EB;
            }
        """)

        if len(self.selected_element_ids) == 2:
            e1, e2 = list(self.selected_element_ids)
            can_m, reason, mid_n = self.model.can_merge_elements(e1, e2)
            if can_m:
                act_merge_sel = menu.addAction(f"🔗 Seçili 2 Kirişi Birleştir (E{e1} + E{e2})...")
                act_merge_sel.triggered.connect(lambda checked, a=e1, b=e2: self.merge_requested.emit(a, b))
                menu.addSeparator()

        if clicked_el is not None:
            self.selected_element_id = clicked_el
            if clicked_el not in self.selected_element_ids:
                self.selected_element_ids = {clicked_el}
            self.element_selected.emit(clicked_el)
            el = self.model.elements[clicked_el]

            # Quick assign active section
            act_assign_active = menu.addAction(f"⚡ Assign Active Section: {self.active_section.name}")
            act_assign_active.triggered.connect(lambda: self._assign_section_to_element(clicked_el, self.active_section))

            # Standard Catalog submenu
            menu_catalog = menu.addMenu("📐 Standard Sections Catalog")
            for cat_name, cat_sec in self.catalog.items():
                act_cat = menu_catalog.addAction(cat_name)
                act_cat.triggered.connect(lambda checked, s=cat_sec: self._assign_section_to_element(clicked_el, s))

            # Custom section properties
            act_custom = menu.addAction("✏️ Custom Section Properties (Single)...")
            act_custom.triggered.connect(lambda: self.section_edit_requested.emit(clicked_el))

            # Multi-section beam configuration
            act_multi = menu.addAction("📐 Configure Multi-Section Beam (Çoklu Kesit)...")
            act_multi.triggered.connect(lambda: self.multi_section_requested.emit(clicked_el))

            # Quick Taper Submenu (Boyuna Kamalı / Yamuk Kiriş)
            menu_taper = menu.addMenu("📐 Kirişi Kamalı / Guseli Yap")
            act_t_bh_plus = menu_taper.addAction("📐 Üst Düz, Altı Kamalı (+kx: 400 → 700 mm)")
            act_t_bh_plus.triggered.connect(lambda: self._apply_quick_taper(clicked_el, 400.0, 700.0, "bottom_haunch", "linear"))

            act_t_bh_minus = menu_taper.addAction("📐 Üst Düz, Altı Kamalı (-kx: 700 → 400 mm - Konsol)")
            act_t_bh_minus.triggered.connect(lambda: self._apply_quick_taper(clicked_el, 700.0, 400.0, "bottom_haunch", "linear"))

            act_t_th_plus = menu_taper.addAction("📐 Alt Düz, Üstü Kamalı (+kx: 300 → 700 mm - Çatı Kirişi)")
            act_t_th_plus.triggered.connect(lambda: self._apply_quick_taper(clicked_el, 300.0, 700.0, "top_haunch", "linear"))

            act_t_th_minus = menu_taper.addAction("📐 Alt Düz, Üstü Kamalı (-kx: 700 → 300 mm)")
            act_t_th_minus.triggered.connect(lambda: self._apply_quick_taper(clicked_el, 700.0, 300.0, "top_haunch", "linear"))

            act_t_double = menu_taper.addAction("📐 Üst Düz, Çift Yönlü Guse (700 → 450 → 700 mm)")
            act_t_double.triggered.connect(lambda: self._apply_quick_taper(clicked_el, 700.0, 700.0, "bottom_haunch", "haunch_double", 450.0))

            act_t_sym = menu_taper.addAction("📐 Simetrik Çift Eğimli (400 → 800 mm)")
            act_t_sym.triggered.connect(lambda: self._apply_quick_taper(clicked_el, 400.0, 800.0, "symmetric", "linear"))

            act_t_custom = menu_taper.addAction("⚙️ Özel Kamalı Parametreleri (Diyalog)...")
            act_t_custom.triggered.connect(lambda: self.tapered_requested.emit(clicked_el))

            if el.is_tapered:
                act_t_clear = menu_taper.addAction("↺ Kamayı Kaldır (Düz Kirişe Dön)")
                act_t_clear.triggered.connect(lambda: self._clear_element_taper(clicked_el))

            # Tapered / Slope member configuration
            act_taper = menu.addAction("📐 Configure Tapered / Slope (kx) Member...")
            act_taper.triggered.connect(lambda: self.tapered_requested.emit(clicked_el))

            # Lap Splice & Joint Detailing (TBDY 2018)
            act_joint_lap = menu.addAction("🔗 Configure Lap Splice & Joint Detailing (TBDY 2018)...")
            act_joint_lap.triggered.connect(lambda: self.joint_lap_requested.emit(clicked_el))

            # Adjacent Beam Merge
            connected_beams = [
                eid for eid, other in self.model.elements.items()
                if eid != clicked_el and other.element_type == "beam" and (
                    other.node_start_id in (el.node_start_id, el.node_end_id) or
                    other.node_end_id in (el.node_start_id, el.node_end_id)
                )
            ]
            valid_merge_candidates = [
                eid for eid in connected_beams
                if self.model.can_merge_elements(clicked_el, eid)[0]
            ]
            if valid_merge_candidates:
                menu_merge = menu.addMenu("🔗 Kirişi Bitişik Kiriş ile Birleştir")
                for adj_id in valid_merge_candidates:
                    _, _, mid_n = self.model.can_merge_elements(clicked_el, adj_id)
                    act_m = menu_merge.addAction(f"E{clicked_el} + E{adj_id} (Ortak N{mid_n})")
                    act_m.triggered.connect(lambda checked, a=clicked_el, b=adj_id: self.merge_requested.emit(a, b))

            menu.addSeparator()

            # Element Loads Management (View / Delete Loads on Element)
            el_dls = [dl for dl in self.model.distributed_loads if dl.element_id == clicked_el]
            el_pts = [epl for epl in getattr(self.model, "element_point_loads", []) if epl.element_id == clicked_el]
            if el_dls or el_pts:
                menu_loads = menu.addMenu(f"🔻 Eleman Yükleri ({len(el_dls) + len(el_pts)} Adet)")
                for dl in el_dls:
                    q_str = f"q1={dl.q1:.1f}, q2={dl.q2:.1f}" if dl.load_type in ("triangular", "trapezoidal") else f"q={dl.q:.1f}"
                    act_dl = menu_loads.addAction(f"🗑️ Yayılı Yükü Sil: {q_str} kN/m [{dl.load_case}]")
                    act_dl.triggered.connect(lambda checked, o=dl: self._delete_specific_load("distributed", clicked_el, o))
                for epl in el_pts:
                    act_epl = menu_loads.addAction(f"🗑️ Tekil Yükü Sil: P={epl.P:.1f} kN [{epl.load_case}]")
                    act_epl.triggered.connect(lambda checked, o=epl: self._delete_specific_load("element_point", clicked_el, o))
                menu_loads.addSeparator()
                act_clear_all_el = menu_loads.addAction("🗑️ Bu Elemanın Tüm Yüklerini Sil")
                act_clear_all_el.triggered.connect(lambda: self._clear_element_loads(clicked_el))

            # Assign load
            act_load = menu.addAction("🔻 Assign Distributed Load...")
            act_load.triggered.connect(lambda: self.load_requested.emit("element", clicked_el))

            # Delete
            act_del = menu.addAction("🗑️ Delete Member")
            act_del.triggered.connect(lambda: self._delete_element(clicked_el))

        elif clicked_node is not None:
            self.selected_node_id = clicked_node
            self.node_selected.emit(clicked_node)

            # Support submenu
            menu_supp = menu.addMenu("⚓ Boundary Support")
            act_fixed = menu_supp.addAction("Fixed (Ankastre)")
            act_fixed.triggered.connect(lambda: self._set_support(clicked_node, "fixed"))
            act_pinned = menu_supp.addAction("Pinned (Mafsallı)")
            act_pinned.triggered.connect(lambda: self._set_support(clicked_node, "pinned"))
            act_roller = menu_supp.addAction("Roller (Kayıcı)")
            act_roller.triggered.connect(lambda: self._set_support(clicked_node, "roller"))
            act_free = menu_supp.addAction("Remove Support (Free)")
            act_free.triggered.connect(lambda: self._remove_support(clicked_node))

            # Node loads management
            n_pls = [pl for pl in self.model.point_loads if pl.node_id == clicked_node]
            if n_pls:
                menu_node_loads = menu.addMenu(f"🔻 Düğüm Yükleri ({len(n_pls)} Adet)")
                for pl in n_pls:
                    mags = []
                    if abs(pl.Fy) > 1e-3: mags.append(f"Fy={pl.Fy:.1f}kN")
                    if abs(pl.Fx) > 1e-3: mags.append(f"Fx={pl.Fx:.1f}kN")
                    if abs(pl.Mz) > 1e-3: mags.append(f"Mz={pl.Mz:.1f}kNm")
                    act_pl = menu_node_loads.addAction(f"🗑️ Noktasal Yükü Sil: {', '.join(mags)} [{pl.load_case}]")
                    act_pl.triggered.connect(lambda checked, o=pl: self._delete_specific_load("node_point", clicked_node, o))
                menu_node_loads.addSeparator()
                act_clear_all_n = menu_node_loads.addAction("🗑️ Bu Düğümün Tüm Yüklerini Sil")
                act_clear_all_n.triggered.connect(lambda: self._clear_node_loads(clicked_node))

            # Point load
            act_load = menu.addAction("🔻 Assign Point Load...")
            act_load.triggered.connect(lambda: self.load_requested.emit("node", clicked_node))

            menu.addSeparator()
            act_del_node = menu.addAction("🗑️ Delete Node")
            act_del_node.triggered.connect(lambda: self._delete_node(clicked_node))

        else:
            # Empty canvas context
            snap_x = round(wx * 4.0) / 4.0
            snap_y = round(wy * 4.0) / 4.0

            act_add_node = menu.addAction(f"➕ Add Node at ({snap_x:.2f}, {snap_y:.2f}) m")
            act_add_node.triggered.connect(lambda: self._add_node_at(snap_x, snap_y))

            act_draw_from = menu.addAction("✏️ Draw Member from Here")
            act_draw_from.triggered.connect(lambda: self._start_drawing_from(snap_x, snap_y))

            menu.addSeparator()
            act_fit = menu.addAction("🔍 Fit View")
            act_fit.triggered.connect(self.zoom_to_fit)

        menu.exec(global_pos)

    # --- Canvas Actions ---
    def _assign_section_to_element(self, el_id: int, sec: CrossSection):
        if el_id in self.model.elements:
            self.snapshot_undo(f"Kesit Ata ({sec.name})")
            self.model.elements[el_id].section = sec
            self.active_section = sec
            self.model_modified.emit()
            self.update()

    def _apply_quick_taper(
        self, el_id: int, h_start: float, h_end: float,
        alignment: str, taper_type: str = "linear", h_mid: Optional[float] = None
    ):
        if not self.model or el_id not in self.model.elements:
            return
        self.snapshot_undo("Kamalı Kiriş Ayarla")
        el = self.model.elements[el_id]
        el.set_tapered(
            h_start=h_start,
            h_end=h_end,
            h_mid=h_mid if h_mid else (h_start + h_end) / 2.0,
            taper_type="haunch_double" if taper_type in ("haunch_double", "double_haunch") else "linear",
            taper_alignment=alignment
        )
        self.selected_element_id = el_id
        self.element_selected.emit(el_id)
        self.model_modified.emit()
        self.update()

    def _clear_element_taper(self, el_id: int):
        if not self.model or el_id not in self.model.elements:
            return
        self.snapshot_undo("Kamayı Kaldır")
        el = self.model.elements[el_id]
        el.clear_tapered()
        self.selected_element_id = el_id
        self.element_selected.emit(el_id)
        self.model_modified.emit()
        self.update()

    def _delete_element(self, el_id: int, snapshot: bool = True):
        if snapshot:
            self.snapshot_undo("Eleman Sil")
        self.model.elements.pop(el_id, None)
        self.model.distributed_loads = [dl for dl in self.model.distributed_loads if dl.element_id != el_id]
        self.model.element_point_loads = [epl for epl in self.model.element_point_loads if epl.element_id != el_id]
        self.selected_element_id = None
        self.selection_cleared.emit()
        self.model_modified.emit()
        self.update()

    def _delete_node(self, node_id: int, snapshot: bool = True):
        if snapshot:
            self.snapshot_undo("Düğüm Sil")
        self.model.nodes.pop(node_id, None)
        self.model.supports.pop(node_id, None)
        self.model.point_loads = [pl for pl in self.model.point_loads if pl.node_id != node_id]
        to_del = [eid for eid, el in self.model.elements.items() if el.node_start_id == node_id or el.node_end_id == node_id]
        for eid in to_del:
            self.model.elements.pop(eid, None)
            self.model.distributed_loads = [dl for dl in self.model.distributed_loads if dl.element_id != eid]
            self.model.element_point_loads = [epl for epl in self.model.element_point_loads if epl.element_id != eid]
        self.selected_node_id = None
        self.selection_cleared.emit()
        self.model_modified.emit()
        self.update()

    def _set_support(self, node_id: int, support_type: str):
        self.snapshot_undo(f"Mesnet Tanımla ({support_type})")
        self.model.set_support(node_id, support_type)
        self.model_modified.emit()
        self.update()

    def _remove_support(self, node_id: int):
        self.snapshot_undo("Mesnet Kaldır")
        self.model.remove_support(node_id)
        self.model_modified.emit()
        self.update()

    def _add_node_at(self, x: float, y: float):
        self.snapshot_undo("Düğüm Ekle")
        n = self.model.add_node(x, y)
        self.selected_node_id = n.id
        self.model_modified.emit()
        self.update()

    def _start_drawing_from(self, x: float, y: float):
        n = self.model.add_node(x, y)
        self.set_mode("draw")
        self.draw_start_node_id = n.id
        self.update()

    def _find_node_at(self, sx: float, sy: float, tolerance_px: float = 12.0) -> Optional[int]:
        if not self.model:
            return None
        for n_id, node in self.model.nodes.items():
            nx, ny = self.world_to_screen(node.x, node.y)
            if math.hypot(nx - sx, ny - sy) <= tolerance_px:
                return n_id
        return None

    def _find_element_at(self, sx: float, sy: float, tolerance_px: float = 10.0) -> Optional[int]:
        if not self.model:
            return None
        for el_id, el in self.model.elements.items():
            n1 = self.model.nodes[el.node_start_id]
            n2 = self.model.nodes[el.node_end_id]
            s1x, s1y = self.world_to_screen(n1.x, n1.y)
            s2x, s2y = self.world_to_screen(n2.x, n2.y)

            dist = self._dist_point_to_segment(sx, sy, s1x, s1y, s2x, s2y)
            if dist <= tolerance_px:
                return el_id
        return None

    @staticmethod
    def _dist_point_to_segment(px, py, x1, y1, x2, y2) -> float:
        dx = x2 - x1
        dy = y2 - y1
        l2 = dx * dx + dy * dy
        if l2 < 1e-6:
            return math.hypot(px - x1, py - y1)
        t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / l2))
        proj_x = x1 + t * dx
        proj_y = y1 + t * dy
        return math.hypot(px - proj_x, py - proj_y)

    def _find_load_at(self, sx: float, sy: float) -> Optional[Dict[str, Any]]:
        """Hit-test for loads on screen (distributed loads, span point loads, nodal point loads)."""
        if not self.model:
            return None

        # 1. Distributed Loads
        for dl in self.model.distributed_loads:
            el = self.model.elements.get(dl.element_id)
            if not el or el.node_start_id not in self.model.nodes or el.node_end_id not in self.model.nodes:
                continue
            n1 = self.model.nodes[el.node_start_id]
            n2 = self.model.nodes[el.node_end_id]
            s1x, s1y = self.world_to_screen(n1.x, n1.y)
            s2x, s2y = self.world_to_screen(n2.x, n2.y)

            dx = s2x - s1x
            dy = s2y - s1y
            el_px_len = math.hypot(dx, dy)
            if el_px_len < 1e-4:
                continue

            ux = dx / el_px_len
            uy = dy / el_px_len
            nx = -uy
            ny = ux
            if ny > 0:
                nx, ny = -nx, -ny

            xs_rel = max(0.0, min(1.0, dl.x_start_rel))
            xe_rel = max(0.0, min(1.0, dl.x_end_rel))
            if xe_rel <= xs_rel:
                xe_rel = 1.0

            psx = s1x + xs_rel * dx
            psy = s1y + xs_rel * dy
            pex = s1x + xe_rel * dx
            pey = s1y + xe_rel * dy

            q1_val = dl.q1 if dl.q1 is not None else dl.q
            q2_val = dl.q2 if dl.q2 is not None else q1_val
            max_ref = max(abs(q1_val), abs(q2_val), 10.0)
            h1 = min(48.0, max(0.0, (abs(q1_val) / max_ref) * 28.0)) if abs(q1_val) > 1e-3 else 0.0
            h2 = min(48.0, max(0.0, (abs(q2_val) / max_ref) * 28.0)) if abs(q2_val) > 1e-3 else 0.0

            top_start_x = psx + nx * h1
            top_start_y = psy + ny * h1
            top_end_x = pex + nx * h2
            top_end_y = pey + ny * h2

            poly = QPolygonF([
                QPointF(psx, psy),
                QPointF(top_start_x, top_start_y),
                QPointF(top_end_x, top_end_y),
                QPointF(pex, pey)
            ])

            mag_str = f"q1={q1_val:.1f}, q2={q2_val:.1f}" if dl.load_type in ("triangular", "trapezoidal") else f"q={q1_val:.1f}"
            desc = f"Yayılı Yük ({mag_str} kN/m [{dl.load_case}]) - Eleman E{dl.element_id}"

            # Check inside polygon
            if poly.containsPoint(QPointF(sx, sy), Qt.FillRule.OddEvenFill):
                return {
                    "category": "distributed",
                    "element_id": dl.element_id,
                    "load_case": dl.load_case,
                    "desc": desc,
                    "obj": dl
                }

            # Check near top envelope line (tolerance 12px)
            if self._dist_point_to_segment(sx, sy, top_start_x, top_start_y, top_end_x, top_end_y) <= 12.0:
                return {
                    "category": "distributed",
                    "element_id": dl.element_id,
                    "load_case": dl.load_case,
                    "desc": desc,
                    "obj": dl
                }

            # Check near text label
            mid_tx = (top_start_x + top_end_x) / 2.0
            mid_ty = (top_start_y + top_end_y) / 2.0
            if math.hypot(sx - mid_tx, sy - mid_ty) <= 30.0:
                return {
                    "category": "distributed",
                    "element_id": dl.element_id,
                    "load_case": dl.load_case,
                    "desc": desc,
                    "obj": dl
                }

        # 2. Concentrated Span Point Loads (ElementPointLoad)
        for epl in getattr(self.model, "element_point_loads", []):
            el = self.model.elements.get(epl.element_id)
            if not el or el.node_start_id not in self.model.nodes or el.node_end_id not in self.model.nodes:
                continue
            n1 = self.model.nodes[el.node_start_id]
            n2 = self.model.nodes[el.node_end_id]
            s1x, s1y = self.world_to_screen(n1.x, n1.y)
            s2x, s2y = self.world_to_screen(n2.x, n2.y)

            px = s1x + epl.x_rel * (s2x - s1x)
            py = s1y + epl.x_rel * (s2y - s1y)
            arrow_h = 36.0
            src_x = px
            src_y = py - arrow_h if epl.P < 0 else py + arrow_h

            if self._dist_point_to_segment(sx, sy, px, py, src_x, src_y) <= 14.0 or math.hypot(sx - (px + 8), sy - (src_y + 14)) <= 30.0:
                return {
                    "category": "element_point",
                    "element_id": epl.element_id,
                    "load_case": epl.load_case,
                    "desc": f"Açıklık Tekil Yük (P={epl.P:.1f} kN [{epl.load_case}]) - Eleman E{epl.element_id}",
                    "obj": epl
                }

        # 3. Nodal Point Loads (PointLoad)
        for pl in self.model.point_loads:
            node = self.model.nodes.get(pl.node_id)
            if not node:
                continue
            snx, sny = self.world_to_screen(node.x, node.y)
            arrow_len = 35.0

            if abs(pl.Fy) > 1e-3:
                dir_y = 1.0 if pl.Fy < 0 else -1.0
                src_y = sny - dir_y * arrow_len
                if self._dist_point_to_segment(sx, sy, snx, src_y, snx, sny) <= 14.0 or math.hypot(sx - (snx + 8), sy - (src_y + 12)) <= 30.0:
                    return {
                        "category": "node_point",
                        "node_id": pl.node_id,
                        "load_case": pl.load_case,
                        "desc": f"Düğüm Yükü (Fy={pl.Fy:.1f} kN [{pl.load_case}]) - Düğüm N{pl.node_id}",
                        "obj": pl
                    }

            if abs(pl.Fx) > 1e-3:
                dir_x = 1.0 if pl.Fx > 0 else -1.0
                src_x = snx - dir_x * arrow_len
                if self._dist_point_to_segment(sx, sy, src_x, sny, snx, sny) <= 14.0 or math.hypot(sx - src_x, sy - (sny - 8)) <= 30.0:
                    return {
                        "category": "node_point",
                        "node_id": pl.node_id,
                        "load_case": pl.load_case,
                        "desc": f"Düğüm Yükü (Fx={pl.Fx:.1f} kN [{pl.load_case}]) - Düğüm N{pl.node_id}",
                        "obj": pl
                    }

            if abs(pl.Mz) > 1e-3:
                if 8.0 <= math.hypot(sx - snx, sy - sny) <= 28.0:
                    return {
                        "category": "node_point",
                        "node_id": pl.node_id,
                        "load_case": pl.load_case,
                        "desc": f"Düğüm Momenti (Mz={pl.Mz:.1f} kNm [{pl.load_case}]) - Düğüm N{pl.node_id}",
                        "obj": pl
                    }

        return None

    # --- Modal Vibration Animation (TBDY 2018) ---
    def start_mode_animation(self, mode: ModeShape, scale: float = 30.0):
        """Starts real-time sinusoidal animation of the vibration mode shape."""
        self.active_mode_shape = mode
        self.anim_scale = scale
        self.is_animating_mode = True
        self.anim_phase = 0.0
        if not self.anim_timer.isActive():
            self.anim_timer.start()
        self.update()

    def stop_mode_animation(self):
        """Stops the modal vibration animation."""
        self.is_animating_mode = False
        self.active_mode_shape = None
        if self.anim_timer.isActive():
            self.anim_timer.stop()
        self.update()

    def _on_anim_timer_tick(self):
        if self.is_animating_mode and self.active_mode_shape:
            self.anim_phase += 0.14
            if self.anim_phase > 2.0 * math.pi:
                self.anim_phase -= 2.0 * math.pi
            self.update()
        else:
            self.anim_timer.stop()

    def _draw_modal_animation(self, painter: QPainter):
        """Draws dynamic animated deformed shape of the active vibration mode with HUD banner."""
        if not self.is_animating_mode or not self.active_mode_shape or not self.model:
            return

        painter.save()
        mode = self.active_mode_shape
        sin_val = math.sin(self.anim_phase)
        scale_px = self.anim_scale * 1.5

        # Compute displaced positions for each node
        displaced_coords: Dict[int, Tuple[float, float]] = {}
        for nid, node in self.model.nodes.items():
            disp = mode.displacements.get(nid, (0.0, 0.0, 0.0))
            # Screen displacement: dx goes right (+X), dy goes up (+Y in world -> -Y in Qt screen)
            dx_px = disp[0] * sin_val * scale_px
            dy_px = -disp[1] * sin_val * scale_px
            base_sx, base_sy = self.world_to_screen(node.x, node.y)
            displaced_coords[nid] = (base_sx + dx_px, base_sy + dy_px)

        # Draw deformed members with glowing cyan dashed line
        pen_mode = QPen(QColor("#00F5FF"), 3, Qt.PenStyle.DashLine)
        painter.setPen(pen_mode)
        painter.setBrush(Qt.BrushStyle.NoBrush)

        for el in self.model.elements.values():
            if el.node_start_id in displaced_coords and el.node_end_id in displaced_coords:
                p1 = displaced_coords[el.node_start_id]
                p2 = displaced_coords[el.node_end_id]
                painter.drawLine(int(p1[0]), int(p1[1]), int(p2[0]), int(p2[1]))

        # Draw displaced nodes
        painter.setPen(QPen(QColor("#000000"), 1))
        painter.setBrush(QBrush(QColor("#00F5FF")))
        for p in displaced_coords.values():
            painter.drawEllipse(QPointF(p[0], p[1]), 5, 5)

        # Draw Modal HUD Banner at top-left
        hud_rect = QRectF(15, 45, 500, 50)
        painter.setBrush(QBrush(QColor(17, 24, 39, 235)))
        painter.setPen(QPen(QColor("#00F5FF"), 1.5))
        painter.drawRoundedRect(hud_rect, 6, 6)

        font_hud = QFont("Segoe UI", 9, QFont.Weight.Bold)
        painter.setFont(font_hud)
        painter.setPen(QPen(QColor("#00F5FF")))
        painter.drawText(
            int(hud_rect.x() + 12), int(hud_rect.y() + 20),
            f"🌊 TBDY 2018 DİNAMİK TİTREŞİM MODU {mode.mode_number} (T = {mode.period:.4f} s)"
        )
        font_sub = QFont("Segoe UI", 8)
        painter.setFont(font_sub)
        painter.setPen(QPen(QColor("#E5E7EB")))
        painter.drawText(
            int(hud_rect.x() + 12), int(hud_rect.y() + 40),
            f"Frekans f = {mode.frequency:.2f} Hz (ω = {mode.angular_frequency:.1f} rad/s) | Kütle Katılımı = {mode.mass_participation_pct:.1f}% | Kümülatif = {mode.cumulative_mass_pct:.1f}%"
        )

        painter.restore()

