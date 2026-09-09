"""
Verification of Support Reactions, Shear Force, and Bending Moments
against Classical Structural Mechanics Textbook Closed-Form Solutions:
1. Simple Beam with Uniform Distributed Load: R = qL/2, M_max = qL^2 / 8
2. Simple Beam with Triangular Distributed Load (0 -> q): R1 = qL/6, R2 = qL/3, M_max = qL^2 / (9*sqrt(3)) at x = L/sqrt(3)
3. Simple Beam with Concentrated Midspan Point Load: R = P/2, M_max = PL / 4
4. Simple Beam with Off-Center Concentrated Point Load: R1 = Pb/L, R2 = Pa/L, M_max = Pab / L
5. Simple Beam with Nodal Bending Moment: R1 = -Mz/L, R2 = +Mz/L
6. Cantilever Beam with Triangular Load (q -> 0): R = qL/2, M_fixed = qL^2 / 6
7. TS 500 (1.4G + 1.6Q) and TBDY 2018 (1.0G + 1.0Q + 1.0E) Load Combinations
"""

import math
import pytest
from core.frame_model import StructuralModel, CrossSection
from core.analyzer import StructuralAnalyzer


def test_textbook_simple_beam_uniform_load():
    """
    Textbook Problem 1:
    Simply supported beam L = 6.0 m with uniform load q = -20.0 kN/m
    Exact Closed-Form Solution:
      R_A = R_B = q * L / 2 = 20 * 6 / 2 = 60.0 kN
      M_max = q * L^2 / 8 = 20 * 36 / 8 = 90.0 kNm at x = 3.0 m
    """
    model = StructuralModel()
    n1 = model.add_node(0.0, 0.0, 1)
    n2 = model.add_node(6.0, 0.0, 2)
    model.set_support(1, "pinned")
    model.set_support(2, "roller")
    sec = CrossSection("K30/60", b=300.0, h=600.0)
    el = model.add_element(1, 2, section=sec, element_type="beam", element_id=1)
    model.add_distributed_load(1, q=-20.0, load_type="uniform", load_case="G")

    analyzer = StructuralAnalyzer(model)
    res = analyzer.solve(combination="Total (Unfactored)")

    assert res.success is True
    # Verify reactions
    r1 = res.reactions[1].Fy
    r2 = res.reactions[2].Fy
    assert abs(r1) == pytest.approx(60.0, abs=0.5)
    assert abs(r2) == pytest.approx(60.0, abs=0.5)

    # Verify maximum moment
    diag = res.diagrams[1]
    m_max = float(abs(diag.bending_moment).max())
    assert m_max == pytest.approx(90.0, abs=1.0)


def test_textbook_simple_beam_triangular_load():
    """
    Textbook Problem 2:
    Simply supported beam L = 6.0 m with triangular distributed load from 0 at node 1 to -30 kN/m at node 2.
    Exact Closed-Form Solution:
      Total Load W = 0.5 * 30 * 6 = 90 kN (centroid at x = 4.0 m)
      R_A = W * (2/6) = 30.0 kN
      R_B = W * (4/6) = 60.0 kN
      Zero shear position: x = L / sqrt(3) = 6.0 / 1.73205 = 3.4641 m
      M_max = q * L^2 / (9 * sqrt(3)) = 30 * 36 / (9 * 1.73205) = 69.282 kNm
    """
    model = StructuralModel()
    n1 = model.add_node(0.0, 0.0, 1)
    n2 = model.add_node(6.0, 0.0, 2)
    model.set_support(1, "pinned")
    model.set_support(2, "roller")
    sec = CrossSection("K30/60", b=300.0, h=600.0)
    el = model.add_element(1, 2, section=sec, element_type="beam", element_id=1)
    # Triangular load 0 to -30
    model.add_distributed_load(
        element_id=1,
        q1=0.0,
        q2=-30.0,
        load_type="triangular",
        load_case="G"
    )

    analyzer = StructuralAnalyzer(model)
    res = analyzer.solve(combination="Total (Unfactored)")

    assert res.success is True
    r1 = res.reactions[1].Fy
    r2 = res.reactions[2].Fy

    # Verify textbook reactions: R1 = 30 kN, R2 = 60 kN
    assert abs(r1) == pytest.approx(30.0, abs=0.5)
    assert abs(r2) == pytest.approx(60.0, abs=0.5)

    # Verify max moment: exactly 69.28 kNm
    diag = res.diagrams[1]
    m_max = float(abs(diag.bending_moment).max())
    assert m_max == pytest.approx(69.28, rel=0.02)


def test_textbook_simple_beam_midspan_point_load():
    """
    Textbook Problem 3:
    Simply supported beam L = 6.0 m with concentrated load P = -60 kN at midspan (x = 3.0 m).
    Exact Closed-Form Solution:
      R_A = R_B = P / 2 = 30.0 kN
      M_max = P * L / 4 = 60 * 6 / 4 = 90.0 kNm at midspan
    """
    model = StructuralModel()
    n1 = model.add_node(0.0, 0.0, 1)
    n2 = model.add_node(6.0, 0.0, 2)
    model.set_support(1, "pinned")
    model.set_support(2, "roller")
    sec = CrossSection("K30/60", b=300.0, h=600.0)
    el = model.add_element(1, 2, section=sec, element_type="beam", element_id=1)
    # Midspan point load at x_rel = 0.5
    model.add_element_point_load(element_id=1, x_rel=0.5, P=-60.0, load_case="G")

    analyzer = StructuralAnalyzer(model)
    res = analyzer.solve(combination="Total (Unfactored)")

    assert res.success is True
    r1 = res.reactions[1].Fy
    r2 = res.reactions[2].Fy
    assert abs(r1) == pytest.approx(30.0, abs=0.5)
    assert abs(r2) == pytest.approx(30.0, abs=0.5)

    diag = res.diagrams[1]
    m_max = float(abs(diag.bending_moment).max())
    assert m_max == pytest.approx(90.0, abs=1.0)


def test_textbook_simple_beam_offcenter_point_load():
    """
    Textbook Problem 4:
    Simply supported beam L = 6.0 m with concentrated load P = -60 kN at x = 2.0 m (a = 2.0, b = 4.0).
    Exact Closed-Form Solution:
      R_A = P * b / L = 60 * 4 / 6 = 40.0 kN
      R_B = P * a / L = 60 * 2 / 6 = 20.0 kN
      M_max = P * a * b / L = 60 * 2 * 4 / 6 = 80.0 kNm at x = 2.0 m
    """
    model = StructuralModel()
    n1 = model.add_node(0.0, 0.0, 1)
    n2 = model.add_node(6.0, 0.0, 2)
    model.set_support(1, "pinned")
    model.set_support(2, "roller")
    sec = CrossSection("K30/60", b=300.0, h=600.0)
    el = model.add_element(1, 2, section=sec, element_type="beam", element_id=1)
    # x = 2.0 m -> x_rel = 2.0 / 6.0 = 0.33333
    model.add_element_point_load(element_id=1, x_rel=2.0 / 6.0, P=-60.0, load_case="G")

    analyzer = StructuralAnalyzer(model)
    res = analyzer.solve(combination="Total (Unfactored)")

    assert res.success is True
    r1 = res.reactions[1].Fy
    r2 = res.reactions[2].Fy
    assert abs(r1) == pytest.approx(40.0, abs=0.5)
    assert abs(r2) == pytest.approx(20.0, abs=0.5)

    diag = res.diagrams[1]
    m_max = float(abs(diag.bending_moment).max())
    assert m_max == pytest.approx(80.0, abs=1.0)


def test_textbook_nodal_moment_load():
    """
    Textbook Problem 5:
    Simply supported beam L = 6.0 m with applied bending moment Mz = 30.0 kNm at Node 1.
    Exact Solution:
      R_A = -Mz / L = -30 / 6 = -5.0 kN (downward)
      R_B = +Mz / L = +30 / 6 = +5.0 kN (upward)
    """
    model = StructuralModel()
    n1 = model.add_node(0.0, 0.0, 1)
    n2 = model.add_node(6.0, 0.0, 2)
    model.set_support(1, "pinned")
    model.set_support(2, "roller")
    sec = CrossSection("K30/60", b=300.0, h=600.0)
    el = model.add_element(1, 2, section=sec, element_type="beam", element_id=1)
    # Apply Mz = 30.0 kNm at node 1
    model.add_point_load(node_id=1, Fx=0.0, Fy=0.0, Mz=30.0, load_case="G")

    analyzer = StructuralAnalyzer(model)
    res = analyzer.solve(combination="Total (Unfactored)")

    assert res.success is True
    r1 = res.reactions[1].Fy
    r2 = res.reactions[2].Fy
    assert r1 == pytest.approx(-5.0, abs=0.5)
    assert r2 == pytest.approx(5.0, abs=0.5)


def test_textbook_cantilever_triangular_load():
    """
    Textbook Problem 6:
    Cantilever beam L = 4.0 m with triangular load from -30 kN/m at fixed base (Node 1) to 0 at free tip (Node 2).
    Exact Solution:
      Total load W = 0.5 * 30 * 4 = 60.0 kN
      Fixed Base Reaction R = 60.0 kN
      Fixed Base Moment M_fixed = q * L^2 / 6 = 30 * 16 / 6 = 80.0 kNm
    """
    model = StructuralModel()
    n1 = model.add_node(0.0, 0.0, 1)
    n2 = model.add_node(4.0, 0.0, 2)
    model.set_support(1, "fixed")
    sec = CrossSection("K30/60", b=300.0, h=600.0)
    el = model.add_element(1, 2, section=sec, element_type="beam", element_id=1)
    # q1 = -30 at start (fixed support), q2 = 0 at tip
    model.add_distributed_load(element_id=1, q1=-30.0, q2=0.0, load_type="triangular", load_case="G")

    analyzer = StructuralAnalyzer(model)
    res = analyzer.solve(combination="Total (Unfactored)")

    assert res.success is True
    r1_fy = res.reactions[1].Fy
    r1_tz = res.reactions[1].Tz
    assert abs(r1_fy) == pytest.approx(60.0, abs=0.5)
    assert abs(r1_tz) == pytest.approx(80.0, abs=1.5)


def test_ts500_and_tbdy2018_load_combinations():
    """
    Test TS 500 (1.4G + 1.6Q) and TBDY 2018 (1.0G + 1.0Q + 1.0E) load combinations.
    Beam L = 6.0 m with:
      Dead load G = -20 kN/m
      Live load Q = -10 kN/m
      Seismic lateral point load E = +50 kN at Node 2
    """
    model = StructuralModel()
    n1 = model.add_node(0.0, 0.0, 1)
    n2 = model.add_node(6.0, 0.0, 2)
    model.set_support(1, "fixed")
    model.set_support(2, "fixed")
    sec = CrossSection("K30/60", b=300.0, h=600.0)
    el = model.add_element(1, 2, section=sec, element_type="beam", element_id=1)

    model.add_distributed_load(1, q=-20.0, load_case="G")
    model.add_distributed_load(1, q=-10.0, load_case="Q")
    model.add_point_load(2, Fx=50.0, Fy=0.0, load_case="E")

    analyzer = StructuralAnalyzer(model)

    # 1. TS 500 Gravity combination: 1.4G + 1.6Q
    # Factored q = 1.4 * 20 + 1.6 * 10 = 28 + 16 = 44.0 kN/m
    # Total vertical load = 44.0 * 6 = 264.0 kN
    res_grav = analyzer.solve(combination="1.4G + 1.6Q")
    assert res_grav.success is True
    total_fy_grav = sum(r.Fy for r in res_grav.reactions.values())
    assert pytest.approx(abs(total_fy_grav), abs=1.0) == 264.0
    # Seismic E factor is 0.0 in gravity combination
    total_fx_grav = sum(r.Fx for r in res_grav.reactions.values())
    assert pytest.approx(abs(total_fx_grav), abs=0.5) == 0.0

    # 2. TBDY 2018 Seismic combination: 1.0G + 1.0Q + 1.0E
    # Factored q = 1.0 * 20 + 1.0 * 10 = 30.0 kN/m -> Total vertical = 180.0 kN
    # Factored E = 1.0 * 50 = 50.0 kN -> Total horizontal = 50.0 kN
    res_seis = analyzer.solve(combination="1.0G + 1.0Q + 1.0E")
    assert res_seis.success is True
    total_fy_seis = sum(r.Fy for r in res_seis.reactions.values())
    assert pytest.approx(abs(total_fy_seis), abs=1.0) == 180.0
    total_fx_seis = sum(r.Fx for r in res_seis.reactions.values())
    assert pytest.approx(abs(total_fx_seis), abs=1.0) == 50.0


def test_add_load_dialog_modes():
    """Test AddLoadDialog tabs and data extraction across distributed, span point, and node loads."""
    import os
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PyQt6.QtWidgets import QApplication
    from ui.dialogs import AddLoadDialog

    app = QApplication.instance() or QApplication([])
    model = StructuralModel()
    model.add_node(0.0, 0.0, 1)
    model.add_node(6.0, 0.0, 2)
    sec = CrossSection("K30/60", b=300.0, h=600.0)
    model.add_element(1, 2, section=sec, element_id=1)

    dlg = AddLoadDialog(model)

    # 1. Distributed mode (Tab 0)
    dlg.tabs.setCurrentIndex(0)
    assert dlg.get_load_mode() == "distributed"
    dlg.combo_shape_dist.setCurrentIndex(1)  # Triangular artan
    dlg.spin_q2.setValue(-40.0)
    el_id, q1, q2, xs, xe, ltype, lcase = dlg.get_distributed_data()
    assert el_id == 1
    assert q1 == 0.0
    assert q2 == -40.0
    assert ltype == "triangular"
    assert lcase == "G"

    # 2. Span point load mode (Tab 1)
    dlg.tabs.setCurrentIndex(1)
    assert dlg.get_load_mode() == "element_point"
    dlg.spin_span_rel_x.setValue(0.75)
    dlg.spin_span_p.setValue(-60.0)
    el_id, xr, P, Px, lcase = dlg.get_element_point_data()
    assert el_id == 1
    assert xr == 0.75
    assert P == -60.0

    # 3. Node point load & moment mode (Tab 2)
    dlg.tabs.setCurrentIndex(2)
    assert dlg.get_load_mode() == "node_point"
    dlg.spin_mz.setValue(25.0)
    nid, fx, fy, mz, lcase = dlg.get_point_data()
    assert nid == 1
    assert mz == 25.0


def test_main_window_loads_and_combinations():
    """Test MainWindow combination switching and load modeling."""
    import os
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PyQt6.QtWidgets import QApplication
    from ui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    win = MainWindow()

    # Verify combo exists on toolbar
    assert hasattr(win, "combo_combination")
    assert win.combo_combination.currentText() == "Total (Unfactored)"

    # Switch combo to TS 500
    win.combo_combination.setCurrentText("1.4G + 1.6Q")
    assert win.model.active_combination == "1.4G + 1.6Q"

    # Switch to TBDY 2018
    win.combo_combination.setCurrentText("1.0G + 1.0Q + 1.0E")
    assert win.model.active_combination == "1.0G + 1.0Q + 1.0E"


def test_complex_loads_showcase_frame_all_combinations():
    """Verify that the complex loads showcase frame solves successfully across all code combinations."""
    from samples.sample_projects import create_complex_loads_showcase_frame
    from core.frame_model import LOAD_COMBINATIONS

    model = create_complex_loads_showcase_frame()
    analyzer = StructuralAnalyzer(model)

    for comb_name in LOAD_COMBINATIONS.keys():
        res = analyzer.solve(combination=comb_name)
        assert res.success is True, f"Failed for combination: {comb_name}"
        assert len(res.diagrams) == 6
        assert len(res.design_summaries) == 6
        for el_id, des in res.design_summaries.items():
            assert des.M_r_max > 0.0
            assert des.V_r > 0.0


