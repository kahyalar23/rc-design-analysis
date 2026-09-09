"""
Tests for AutoCAD-style CAD Drafting, Snapping, Ortho/Polar Tracking,
Dynamic Input HUD, Delete tool, Selection clearing, and Single-Sided Tapered Sections.
"""

import math
import pytest
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import Qt, QPointF
from PyQt6.QtGui import QKeyEvent, QPixmap, QPainter

from core.frame_model import StructuralModel, CrossSection
from core.analyzer import StructuralAnalyzer
from ui.canvas import StructuralCanvas
from ui.main_window import MainWindow
from ui.dialogs import MergeBeamsDialog


@pytest.fixture(scope="module")
def app():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_ortho_mode_snapping(app):
    """Verifies Ortho mode locks drafting strictly to 0, 90, 180, and 270 degrees."""
    canvas = StructuralCanvas()
    model = StructuralModel()
    n1 = model.add_node(0.0, 0.0)
    canvas.set_model(model)
    canvas.set_mode("draw_beam")
    canvas.draw_start_node_id = n1.id

    # Enable Ortho mode with 0.5m grid snap
    canvas.set_ortho_mode(True)
    canvas.set_grid_snap(True, 0.5)

    # Mouse near positive X (dx=4.8, dy=0.4) -> Should snap to (5.0, 0.0), angle 0
    w2x, w2y, L, ang, guide = canvas.calculate_cad_target_pos(4.8, 0.4)
    assert pytest.approx(w2x, abs=1e-3) == 5.0
    assert pytest.approx(w2y, abs=1e-3) == 0.0
    assert pytest.approx(L, abs=1e-3) == 5.0
    assert pytest.approx(ang, abs=1e-3) == 0.0
    assert guide == 0.0

    # Mouse near positive Y (dx=0.2, dy=3.2) -> Should snap to (0.0, 3.0), angle 90
    w2x, w2y, L, ang, guide = canvas.calculate_cad_target_pos(0.2, 3.2)
    assert pytest.approx(w2x, abs=1e-3) == 0.0
    assert pytest.approx(w2y, abs=1e-3) == 3.0
    assert pytest.approx(L, abs=1e-3) == 3.0
    assert pytest.approx(ang, abs=1e-3) == 90.0
    assert guide == 90.0

    # Mouse near negative X (dx=-3.8, dy=-0.1) -> Should snap to (-4.0, 0.0), angle 180
    w2x, w2y, L, ang, guide = canvas.calculate_cad_target_pos(-3.8, -0.1)
    assert pytest.approx(w2x, abs=1e-3) == -4.0
    assert pytest.approx(w2y, abs=1e-3) == 0.0
    assert pytest.approx(L, abs=1e-3) == 4.0
    assert pytest.approx(ang, abs=1e-3) == 180.0
    assert guide == 180.0

    # Mouse near negative Y (dx=0.1, dy=-2.7) -> Should snap to (0.0, -2.5 or -3.0), angle 270
    w2x, w2y, L, ang, guide = canvas.calculate_cad_target_pos(0.1, -2.7)
    assert pytest.approx(w2x, abs=1e-3) == 0.0
    assert pytest.approx(w2y, abs=1e-3) == -2.5 or pytest.approx(w2y, abs=1e-3) == -3.0
    assert pytest.approx(ang, abs=1e-3) == 270.0
    assert guide == 270.0


def test_polar_angle_snapping(app):
    """Verifies Polar angle tracking snaps to 45 deg and 30 deg guideline rays."""
    canvas = StructuralCanvas()
    model = StructuralModel()
    n1 = model.add_node(0.0, 0.0)
    canvas.set_model(model)
    canvas.set_mode("draw_beam")
    canvas.draw_start_node_id = n1.id
    canvas.set_ortho_mode(False)

    # 1. 45-degree Polar tracking
    canvas.set_polar_angle_step(45.0)
    # Cursor at angle ~44.5 deg (e.g. x=3.0, y=2.9)
    w2x, w2y, L, ang, guide = canvas.calculate_cad_target_pos(3.0, 2.9)
    assert guide == 45.0
    assert pytest.approx(ang, abs=1e-3) == 45.0

    # Cursor at angle ~136 deg (x=-2.1, y=2.0) -> Snaps to 135 deg
    w2x, w2y, L, ang, guide = canvas.calculate_cad_target_pos(-2.1, 2.0)
    assert guide == 135.0
    assert pytest.approx(ang, abs=1e-3) == 135.0

    # 2. 30-degree Polar tracking
    canvas.set_polar_angle_step(30.0)
    # Cursor at angle ~61 deg (e.g. x=2.0, y=3.5) -> Snaps to 60 deg
    w2x, w2y, L, ang, guide = canvas.calculate_cad_target_pos(2.0, 3.5)
    assert guide == 60.0
    assert pytest.approx(ang, abs=1e-3) == 60.0


def test_dynamic_input_hud_polar_commit(app):
    """Verifies AutoCAD-style Tab Length/Angle input creates exact elements."""
    canvas = StructuralCanvas()
    model = StructuralModel()
    n1 = model.add_node(0.0, 0.0)
    canvas.set_model(model)
    canvas.set_mode("draw_beam")
    canvas.draw_start_node_id = n1.id

    # Commit polar input: 6.0 meters at 0 degrees
    canvas.commit_polar_input(6.0, 0.0)

    # A new node should be created at (6.0, 0.0) and element between n1 and n2
    assert len(model.nodes) == 2
    assert len(model.elements) == 1
    el1 = model.elements[1]
    assert el1.node_start_id == 1
    assert el1.node_end_id == 2
    n2 = model.nodes[2]
    assert pytest.approx(n2.x, abs=1e-3) == 6.0
    assert pytest.approx(n2.y, abs=1e-3) == 0.0
    assert el1.element_type == "beam"
    # Canvas should be ready for continuous drafting from node 2
    assert canvas.draw_start_node_id == 2

    # Now change mode to draw_column and commit 3.0 meters at 90 degrees
    canvas.set_mode("draw_column")
    canvas.draw_start_node_id = 2
    canvas.commit_polar_input(3.0, 90.0)

    assert len(model.nodes) == 3
    assert len(model.elements) == 2
    el2 = model.elements[2]
    assert el2.node_start_id == 2
    assert el2.node_end_id == 3
    n3 = model.nodes[3]
    assert pytest.approx(n3.x, abs=1e-3) == 6.0
    assert pytest.approx(n3.y, abs=1e-3) == 3.0
    assert el2.element_type == "column"


def test_delete_selected_element_and_node(app):
    """Verifies delete_selected removes elements and nodes and emits selection_cleared."""
    canvas = StructuralCanvas()
    model = StructuralModel()
    n1 = model.add_node(0.0, 0.0)
    n2 = model.add_node(5.0, 0.0)
    n3 = model.add_node(5.0, 3.0)
    el1 = model.add_element(n1.id, n2.id, CrossSection("K30/50", 300.0, 500.0), element_type="beam")
    el2 = model.add_element(n2.id, n3.id, CrossSection("S30/30", 300.0, 300.0), element_type="column")
    canvas.set_model(model)

    cleared_signals = []
    canvas.selection_cleared.connect(lambda: cleared_signals.append(True))

    # Select element 1 and delete
    canvas.selected_element_id = el1.id
    canvas.delete_selected()

    assert el1.id not in model.elements
    assert len(model.elements) == 1
    assert len(cleared_signals) >= 1
    assert canvas.selected_element_id is None

    # Select node 3 and delete
    canvas.selected_node_id = n3.id
    canvas.delete_selected()

    assert n3.id not in model.nodes
    # Connected element el2 should also be deleted
    assert el2.id not in model.elements
    assert len(model.elements) == 0
    assert canvas.selected_node_id is None


def test_empty_canvas_click_and_esc_clearing(app):
    """Verifies clicking empty canvas or pressing Esc resets selection completely."""
    canvas = StructuralCanvas()
    model = StructuralModel()
    n1 = model.add_node(0.0, 0.0)
    n2 = model.add_node(5.0, 0.0)
    el1 = model.add_element(n1.id, n2.id, CrossSection("K30/50", 300.0, 500.0), element_type="beam")
    canvas.set_model(model)

    cleared_count = [0]
    canvas.selection_cleared.connect(lambda: cleared_count.__setitem__(0, cleared_count[0] + 1))

    # 1. Select element, then press Esc
    canvas.selected_element_id = el1.id
    event_esc = QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier)
    canvas.keyPressEvent(event_esc)

    assert canvas.selected_element_id is None
    assert cleared_count[0] == 1

    # 2. When drafting, Esc cancels the active chain first
    canvas.draw_start_node_id = n1.id
    canvas.keyPressEvent(event_esc)
    assert canvas.draw_start_node_id is None


def test_single_sided_and_double_sided_tapered_yamuk(app):
    """Verifies single-sided (top_haunch, bottom_haunch) and symmetric trapezoidal tapered profiles."""
    model = StructuralModel()
    n1 = model.add_node(0.0, 0.0)
    n2 = model.add_node(6.0, 0.0)
    sec_init = CrossSection("K30/40", 300.0, 400.0)
    el = model.add_element(n1.id, n2.id, sec_init, element_type="beam")

    # 1. Bottom haunch (flat top, sloped bottom - standard building beam)
    el.set_tapered(h_start=400.0, h_end=800.0, b_start=300.0, b_end=300.0, taper_alignment="bottom_haunch")
    assert el.is_tapered is True
    assert el.taper_alignment == "bottom_haunch"
    assert pytest.approx(el.get_h_at_rel(0.0), abs=1e-3) == 400.0
    assert pytest.approx(el.get_h_at_rel(0.5), abs=1e-3) == 600.0
    assert pytest.approx(el.get_h_at_rel(1.0), abs=1e-3) == 800.0

    # 2. Top haunch (flat bottom, sloped top - roof rafter)
    el.set_tapered(h_start=400.0, h_end=800.0, b_start=300.0, b_end=300.0, taper_alignment="top_haunch")
    assert el.is_tapered is True
    assert el.taper_alignment == "top_haunch"

    # 3. Model solve with bottom haunch beam
    el.set_tapered(h_start=400.0, h_end=800.0, b_start=300.0, b_end=300.0, taper_alignment="bottom_haunch")
    model.set_support(n1.id, "fixed")
    model.set_support(n2.id, "fixed")
    model.add_distributed_load(el.id, q=-20.0, load_case="G")

    analyzer = StructuralAnalyzer(model)
    res = analyzer.solve()
    assert res.success is True
    des = res.design_summaries[el.id]
    assert des is not None
    assert des.span_design.M_r > 0.0


def test_main_window_cad_toolbar_integration(app):
    """Verifies MainWindow CAD toolbar modes, Ortho toggle, Grid toggle, and combo boxes."""
    win = MainWindow()

    # 1. Set mode via method
    win.set_cad_mode("draw_beam")
    assert win.canvas.mode == "draw_beam"
    assert win.act_tool_beam.isChecked() is True
    assert win.act_tool_select.isChecked() is False

    win.set_cad_mode("draw_column")
    assert win.canvas.mode == "draw_column"
    assert win.act_tool_column.isChecked() is True

    win.set_cad_mode("draw_node")
    assert win.canvas.mode == "draw_node"
    assert win.act_tool_node.isChecked() is True

    win.set_cad_mode("select")
    assert win.canvas.mode == "select"
    assert win.act_tool_select.isChecked() is True

    # 2. Ortho toggle
    win.act_ortho.setChecked(True)
    assert win.canvas.ortho_mode is True
    win.act_ortho.setChecked(False)
    assert win.canvas.ortho_mode is False

    # 3. Polar combo
    win.combo_polar.setCurrentIndex(1)  # 30 deg
    assert win.canvas.polar_angle_step == 30.0

    win.combo_polar.setCurrentIndex(3)  # Off
    assert win.canvas.polar_angle_step == 0.0

    # 4. Snap combo
    win.combo_snap.setCurrentIndex(1)  # 0.25 m
    assert win.canvas.grid_snap is True
    assert win.canvas.grid_size == 0.25

    win.combo_snap.setCurrentIndex(4)  # Off
    assert win.canvas.grid_snap is False

    # 5. Clear selection handler
    win._on_selection_cleared()
    assert win.section_view.design_summary is None

    # 6. Tapered tool and preset combo
    assert hasattr(win, "act_tool_tapered")
    assert hasattr(win, "combo_taper_preset")

    win.set_cad_mode("draw_tapered")
    assert win.canvas.mode == "draw_tapered"
    assert win.act_tool_tapered.isChecked() is True

    # Test preset 0: Üst Düz, Altı Kamalı (+kx: 400→700)
    win.combo_taper_preset.setCurrentIndex(0)
    win._on_taper_preset_selected(0)
    assert win.canvas.active_taper_config["taper_alignment"] == "bottom_haunch"
    assert win.canvas.active_taper_config["h_start"] == 400.0
    assert win.canvas.active_taper_config["h_end"] == 700.0
    assert win.canvas.active_taper_config["taper_type"] == "linear"

    # Test preset 1: Üst Düz, Altı Kamalı (-kx: 700→400)
    win.combo_taper_preset.setCurrentIndex(1)
    win._on_taper_preset_selected(1)
    assert win.canvas.active_taper_config["taper_alignment"] == "bottom_haunch"
    assert win.canvas.active_taper_config["h_start"] == 700.0
    assert win.canvas.active_taper_config["h_end"] == 400.0

    # Test preset 2: Alt Düz, Üstü Kamalı (+kx: 300→700)
    win.combo_taper_preset.setCurrentIndex(2)
    win._on_taper_preset_selected(2)
    assert win.canvas.active_taper_config["taper_alignment"] == "top_haunch"
    assert win.canvas.active_taper_config["h_start"] == 300.0
    assert win.canvas.active_taper_config["h_end"] == 700.0

    # Test preset 4: Üst Düz, Çift Kamalı (700→450→700)
    win.combo_taper_preset.setCurrentIndex(4)
    win._on_taper_preset_selected(4)
    assert win.canvas.active_taper_config["taper_alignment"] == "bottom_haunch"
    assert win.canvas.active_taper_config["taper_type"] == "haunch_double"
    assert win.canvas.active_taper_config["h_mid"] == 450.0

    win.close()


def test_interactive_draw_tapered_mode(app):
    """Verifies that canvas in draw_tapered mode commits authentic tapered beams."""
    canvas = StructuralCanvas()
    model = StructuralModel()
    n1 = model.add_node(0.0, 0.0)
    canvas.set_model(model)

    # Configure canvas for +kx bottom_haunch tapered beam
    canvas.set_mode("draw_tapered")
    canvas.set_active_taper_config({
        "taper_type": "linear",
        "h_start": 400.0,
        "h_end": 750.0,
        "b": 300.0,
        "taper_alignment": "bottom_haunch"
    })
    canvas.draw_start_node_id = n1.id

    # Commit via polar input (length 6m, angle 0 deg)
    canvas.commit_polar_input(6.0, 0.0)

    assert len(model.elements) == 1
    el = list(model.elements.values())[0]
    assert el.is_tapered is True
    assert el.taper_alignment == "bottom_haunch"
    assert el.taper_type == "linear"
    assert el.h_start == 400.0
    assert el.h_end == 750.0
    assert el.b_start == 300.0
    assert el.b_end == 300.0

    # Continuous drafting: canvas.draw_start_node_id is now at node 2
    n2_id = el.node_end_id
    assert canvas.draw_start_node_id == n2_id

    # Draw another -kx top_haunch beam
    canvas.set_active_taper_config({
        "taper_type": "linear",
        "h_start": 750.0,
        "h_end": 400.0,
        "b": 300.0,
        "taper_alignment": "top_haunch"
    })
    canvas.commit_polar_input(4.0, 0.0)

    assert len(model.elements) == 2
    el2 = list(model.elements.values())[1]
    assert el2.is_tapered is True
    assert el2.taper_alignment == "top_haunch"
    assert el2.h_start == 750.0
    assert el2.h_end == 400.0


def test_standard_sections_trapezoidal_catalog():
    """Verifies standard trapezoidal cross sections added to the Turkish catalog."""
    from core.frame_model import get_standard_sections_catalog
    catalog = get_standard_sections_catalog()

    assert "TZ-B25/T45/H50 (Yamuk: b1=25, b2=45, h=50)" in catalog
    sec1 = catalog["TZ-B25/T45/H50 (Yamuk: b1=25, b2=45, h=50)"]
    assert sec1.shape == "trapezoidal"
    assert sec1.b == 250.0
    assert sec1.b_top == 450.0
    assert sec1.h == 500.0
    # Area = (250 + 450)/2 * 500 * 1e-6 = 0.175 m2
    assert pytest.approx(sec1.area_m2, abs=1e-4) == 0.175

    assert "TZ-B30/T60/H70 (Yamuk: b1=30, b2=60, h=70)" in catalog
    sec2 = catalog["TZ-B30/T60/H70 (Yamuk: b1=30, b2=60, h=70)"]
    assert sec2.shape == "trapezoidal"
    assert sec2.b == 300.0
    assert sec2.b_top == 600.0
    assert sec2.h == 700.0
    # Area = (300 + 600)/2 * 700 * 1e-6 = 0.315 m2
    assert pytest.approx(sec2.area_m2, abs=1e-4) == 0.315


def test_beam_selected_taper_preset_and_elevation_rendering(app):
    """Verifies that selecting a beam on canvas and choosing a taper preset immediately converts the beam, and SectionDetailView renders authentic elevation."""
    from PyQt6.QtGui import QPixmap, QPainter
    win = MainWindow()

    # Find beam element in default portal frame
    beam_id = None
    for el in win.model.elements.values():
        if el.element_type == "beam":
            beam_id = el.id
            break
    assert beam_id is not None
    assert win.model.elements[beam_id].is_tapered is False

    # 1. Select the beam on canvas
    win.canvas.selected_element_id = beam_id

    # 2. Select preset 0: "Üst Düz, Altı Kamalı (+kx: 400→700)"
    win.combo_taper_preset.setCurrentIndex(0)
    win._on_taper_preset_selected(0)

    # Verify beam was immediately converted to bottom haunch
    el = win.model.elements[beam_id]
    assert el.is_tapered is True
    assert el.taper_alignment == "bottom_haunch"
    assert el.h_start == 400.0
    assert el.h_end == 700.0

    # 3. Clear taper using the "↺ Düz Yap" action
    win.btn_clear_taper_selected.trigger()
    assert el.is_tapered is False

    # 4. Set preset 2: "Alt Düz, Üstü Kamalı (+kx: 300→700)" and click "⚡ Seçiliyi Kamalı Yap"
    win.combo_taper_preset.setCurrentIndex(2)
    win._on_taper_preset_selected(2)
    assert el.is_tapered is True
    assert el.taper_alignment == "top_haunch"
    assert el.h_start == 300.0
    assert el.h_end == 700.0

    # 5. Canvas context menu quick taper helpers
    win.canvas._apply_quick_taper(beam_id, 350.0, 650.0, "bottom_haunch", "linear")
    assert el.is_tapered is True
    assert el.h_start == 350.0
    assert el.h_end == 650.0
    assert el.taper_alignment == "bottom_haunch"

    # 6. Verify SectionDetailView renders joint elevation for tapered beam without crashing
    win.run_analysis()
    des = win.analysis_result.design_summaries[beam_id]
    assert des.is_tapered is True
    assert des.h_start == 350.0
    assert des.h_end == 650.0

    win.section_view.design_summary = des
    win.section_view.view_mode = "joint_elevation"

    pix = QPixmap(1000, 700)
    painter = QPainter(pix)
    try:
        win.section_view._draw_joint_elevation(painter, des, 48.0, 600.0, 500.0)
    finally:
        painter.end()

    win.close()


def test_beam_multi_selection_and_merge_ui(app):
    """Verifies Shift-click multi-selection on canvas, MergeBeamsDialog, and UI merge workflow."""
    win = MainWindow()
    canvas = win.canvas
    model = win.model
    model.clear()

    n1 = model.add_node(0.0, 3.0)
    n2 = model.add_node(3.0, 3.0)
    n3 = model.add_node(7.0, 3.0)

    sec1 = CrossSection("K30/50", 300.0, 500.0)
    sec2 = CrossSection("K30/70", 300.0, 700.0)
    e1 = model.add_element(n1.id, n2.id, sec1, element_type="beam")
    e2 = model.add_element(n2.id, n3.id, sec2, element_type="beam")

    # 1. Test multi-selection on canvas
    canvas.selected_element_ids.add(e1.id)
    canvas.selected_element_ids.add(e2.id)
    canvas.selected_element_id = e2.id
    assert len(canvas.selected_element_ids) == 2

    # 2. Render canvas with multi-selection active
    pix = QPixmap(800, 600)
    painter = QPainter(pix)
    try:
        canvas._draw_elements(painter)
    finally:
        painter.end()

    # 3. Test MergeBeamsDialog creation and configuration
    dlg = MergeBeamsDialog(model, e1.id, e2.id, win)
    dlg.rad_top_flush.setChecked(True)
    opts = dlg.get_merge_options()
    assert opts["alignment"] == "top_flush"
    assert opts["remove_intermediate_node"] is True

    # 4. Perform merge with top_flush
    merged = model.merge_elements(
        e1.id, e2.id,
        alignment=opts["alignment"],
        remove_intermediate_node=opts["remove_intermediate_node"]
    )
    assert merged.length == pytest.approx(7.0, 1e-4)
    assert merged.is_multi_section is True
    assert merged.step_alignment == "top_flush"
    assert merged.get_section_at(0.2).h == pytest.approx(500.0)
    assert merged.get_section_at(0.8).h == pytest.approx(700.0)
    assert n2.id not in model.nodes

    # 5. Test canvas deletion with multi-selection
    e_new = merged
    canvas.selected_element_ids = {e_new.id}
    canvas.delete_selected()
    assert len(model.elements) == 0
    assert len(canvas.selected_element_ids) == 0

    win.close()


