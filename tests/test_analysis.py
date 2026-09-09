"""
Unit tests for StructuralAnalyzer (Anastruct integration & FEA).
"""

import pytest
from core.frame_model import StructuralModel, CrossSection
from core.materials import get_concrete, get_steel
from core.analyzer import StructuralAnalyzer
from samples.sample_projects import create_portal_frame


def test_portal_frame_analysis():
    model = create_portal_frame()
    analyzer = StructuralAnalyzer(model)

    res = analyzer.solve()

    assert res.success is True
    assert len(res.diagrams) == 3
    assert len(res.design_summaries) == 3

    # Check equilibrium:
    # Total applied downward load on beam (L = 6.0 m, q = -28.0 kN/m):
    # Total downward force = 28.0 * 6.0 = 168.0 kN.
    total_fy_reaction = sum(r.Fy for r in res.reactions.values())
    assert pytest.approx(abs(total_fy_reaction), abs=1.0) == 168.0

    # Total horizontal load applied: Fx = 20.0 kN at joint 2.
    total_fx_reaction = sum(r.Fx for r in res.reactions.values())
    assert pytest.approx(abs(total_fx_reaction), abs=1.0) == 20.0

    # Verify beam results (Element 2)
    beam_summary = res.design_summaries[2]
    assert beam_summary.element_type == "beam"
    assert beam_summary.M_span > 0  # Should have positive sagging span moment
    assert beam_summary.V_max > 0   # Should have shear
    assert beam_summary.span_design.selected_rebar is not None
    assert beam_summary.shear_design.selected_stirrup is not None


def test_bending_moment_ts500_sign_convention():
    """
    Verify TS 500 / Mechanics sign convention:
    - Sagging moment (açıklık çekme altta) is POSITIVE (+M).
    - Hogging moment (mesnet çekme üstte) is NEGATIVE (-M).
    """
    import numpy as np

    # 1. Simply supported beam L = 6m, q = -30 kN/m -> M_mid = +135 kNm
    m1 = StructuralModel()
    n1 = m1.add_node(0, 0)
    n2 = m1.add_node(6, 0)
    m1.set_support(n1.id, "pinned")
    m1.set_support(n2.id, "roller")
    sec = CrossSection("K30/60", b=300, h=600)
    e1 = m1.add_element(n1.id, n2.id, sec, element_type="beam")
    m1.add_distributed_load(e1.id, q=-30.0)

    res1 = StructuralAnalyzer(m1).solve()
    assert res1.success is True
    diag1 = res1.diagrams[e1.id]
    m_max_pos = float(np.max(diag1.bending_moment))
    assert m_max_pos == pytest.approx(135.0, abs=1.5)
    # Ends should be zero
    assert abs(diag1.bending_moment[0]) < 1.0
    assert abs(diag1.bending_moment[-1]) < 1.0

    # 2. Fixed-fixed beam L = 6m, q = -30 kN/m
    # M_support = -qL^2/12 = -30*36/12 = -90 kNm (Hogging, negative)
    # M_span = +qL^2/24 = +30*36/24 = +45 kNm (Sagging, positive)
    m2 = StructuralModel()
    n3 = m2.add_node(0, 0)
    n4 = m2.add_node(6, 0)
    m2.set_support(n3.id, "fixed")
    m2.set_support(n4.id, "fixed")
    e2 = m2.add_element(n3.id, n4.id, sec, element_type="beam")
    m2.add_distributed_load(e2.id, q=-30.0)

    res2 = StructuralAnalyzer(m2).solve()
    assert res2.success is True
    diag2 = res2.diagrams[e2.id]
    assert diag2.bending_moment[0] == pytest.approx(-90.0, abs=1.5)
    assert diag2.bending_moment[-1] == pytest.approx(-90.0, abs=1.5)
    mid_idx = len(diag2.bending_moment) // 2
    assert diag2.bending_moment[mid_idx] == pytest.approx(45.0, abs=1.5)


def test_continuous_deflections_merged_tapered_member():
    """
    Verify that merged and tapered members have continuous, smooth global deflections
    with no localized zero drops at sub-element boundaries.
    """
    import numpy as np

    model = StructuralModel()
    n1 = model.add_node(0.0, 0.0, node_id=1)
    n2 = model.add_node(0.0, 4.0, node_id=2)
    n3 = model.add_node(4.0, 4.0, node_id=3)
    n4 = model.add_node(8.0, 4.0, node_id=4)
    n7 = model.add_node(8.0, 0.0, node_id=7)

    model.set_support(n1.id, "fixed")
    model.set_support(n7.id, "fixed")

    sec_col = CrossSection("C40/40", b=400, h=400)
    model.add_element(n1.id, n2.id, sec_col, element_type="column", element_id=1)
    model.add_element(n7.id, n4.id, sec_col, element_type="column", element_id=3)

    sec_b1 = CrossSection("B30/60", b=300, h=600)
    eb1 = model.add_element(n2.id, n3.id, sec_b1, element_type="beam", element_id=10)
    sec_b2 = CrossSection("B30/60", b=300, h=600)
    eb2 = model.add_element(n3.id, n4.id, sec_b2, element_type="beam", element_id=9)
    eb2.set_tapered(h_start=1000, h_end=600, b_start=300, b_end=300, taper_alignment="bottom_haunch")

    model.add_distributed_load(eb1.id, q=-50.0)
    model.add_distributed_load(eb2.id, q=-50.0)

    merged = model.merge_elements(eb1.id, eb2.id, alignment="top_flush", remove_intermediate_node=True)

    analyzer = StructuralAnalyzer(model)
    res = analyzer.solve()
    assert res.success is True

    diag = res.diagrams[merged.id]
    # Check that coordinate arrays are populated
    assert diag.ux_mm is not None
    assert diag.uy_mm is not None
    assert diag.bx_coords is not None
    assert diag.by_coords is not None
    assert len(diag.x_coords) == len(diag.deflection) == len(diag.uy_mm)

    # Station coordinates must be monotonic and span full length
    assert diag.x_coords[0] == pytest.approx(0.0)
    assert diag.x_coords[-1] == pytest.approx(8.0)
    diffs = np.diff(diag.x_coords)
    assert np.all(diffs >= -1e-6)

    # Vertical displacement uy_mm should be negative (downward under gravity)
    # and midspan should deflect significantly without returning to 0 at the internal boundary
    mid_idx = len(diag.uy_mm) // 2
    assert diag.uy_mm[mid_idx] < -1.0  # Deflects downwards by more than 1 mm

    # Check continuity: no large jumps between adjacent points
    uy_diffs = np.abs(np.diff(diag.uy_mm))
    assert np.max(uy_diffs) < 2.0  # Smooth continuous curve throughout


def test_diagram_view_renders_all_modes(qtbot=None):
    """
    Verify DiagramView can switch across all 4 modes and plot cleanly without exceptions.
    """
    from PyQt6.QtWidgets import QApplication
    from ui.diagram_view import DiagramView

    app = QApplication.instance() or QApplication([])

    model = create_portal_frame()
    analyzer = StructuralAnalyzer(model)
    res = analyzer.solve()

    view = DiagramView()
    view.resize(800, 500)
    view.set_data(model, res)

    for mode in ["Bending Moment (M)", "Shear Force (V)", "Axial Force (N)", "Deformation (Deflection)"]:
        view._on_mode_changed(mode)
        assert view.current_mode == mode

