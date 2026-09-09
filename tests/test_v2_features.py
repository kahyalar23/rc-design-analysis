"""
Unit tests for v2.0 Features:
- Diversified Cross Sections (Rectangular, T-Beam, Circular Columns)
- Section Catalog & Geometric Properties (Ac, Iz, d)
- TS 500 & TBDY 2018 Design for Diversified Shapes
- Serialization of Diversified Cross-Sections
- Diagram Extrema (Max/Min) Detection
"""

import math
import pytest
from core.frame_model import CrossSection, StructuralModel, get_standard_sections_catalog
from core.materials import get_concrete, get_steel
from core.designer import TS500_TBDY2018_Designer
from core.analyzer import StructuralAnalyzer
from samples.sample_projects import create_portal_frame


def test_standard_sections_catalog():
    catalog = get_standard_sections_catalog()
    assert "K25/50" in catalog
    assert "K30/60" in catalog
    assert "T-K30/60 (bf=1000)" in catalog
    assert "D400 (Circular)" in catalog
    assert "S40/40" in catalog

    # Verify T-Beam properties
    tb = catalog["T-K30/60 (bf=1000)"]
    assert tb.shape == "t_beam"
    assert tb.b == 300.0
    assert tb.h == 600.0
    assert tb.b_f == 1000.0
    assert tb.h_f == 150.0

    # Verify Circular properties
    circ = catalog["D400 (Circular)"]
    assert circ.shape == "circular"
    assert circ.b == 400.0
    assert circ.h == 400.0


def test_cross_section_properties_rectangular():
    sec = CrossSection("Rec30x60", b=300.0, h=600.0, shape="rectangular")
    assert sec.area_m2 == pytest.approx(0.18, rel=1e-4)
    # Iz = b * h^3 / 12 = 0.3 * 0.6^3 / 12 = 0.0054 m4
    assert sec.Iz_m4 == pytest.approx(0.0054, rel=1e-4)
    assert sec.d == 560.0  # 600 - 40



def test_cross_section_properties_circular():
    D = 400.0
    sec = CrossSection("D400", b=D, h=D, shape="circular")
    expected_area = (math.pi * (0.4 ** 2)) / 4.0
    expected_iz = (math.pi * (0.4 ** 4)) / 64.0
    assert sec.area_m2 == pytest.approx(expected_area, rel=1e-4)
    assert sec.Iz_m4 == pytest.approx(expected_iz, rel=1e-4)
    assert sec.d == 360.0


def test_cross_section_properties_t_beam():
    sec = CrossSection("T30x60", b=300.0, h=600.0, shape="t_beam", b_f=1000.0, h_f=150.0)
    web_area = 300.0 * (600.0 - 150.0)
    flange_area = 1000.0 * 150.0
    expected_area = (web_area + flange_area) * 1e-6
    assert sec.area_m2 == pytest.approx(expected_area, rel=1e-4)
    assert sec.Iz_m4 > (300.0 * (600.0 ** 3) / 12.0) * 1e-12  # Flange adds stiffness


def test_t_beam_flexure_design():
    conc = get_concrete("C30/37")
    steel = get_steel("B420C")
    sec_rect = CrossSection("Rect", b=300.0, h=600.0, shape="rectangular")
    sec_t = CrossSection("TBeam", b=300.0, h=600.0, shape="t_beam", b_f=1000.0, h_f=150.0)

    # Positive span moment of 250 kNm
    res_rect = TS500_TBDY2018_Designer.calculate_flexure(250.0, sec_rect, conc, steel, location="Span")
    res_t = TS500_TBDY2018_Designer.calculate_flexure(250.0, sec_t, conc, steel, location="Span")

    assert res_rect.status == "OK"
    assert res_t.status == "OK"
    # Because T-beam has wider compression flange, neutral axis depth 'a' is much shallower:
    assert res_t.a_depth < res_rect.a_depth
    # And lever arm z = d - a/2 is slightly larger, hence As_req is slightly less or equal
    assert res_t.As_req <= res_rect.As_req + 1.0


def test_circular_column_detailing():
    conc = get_concrete("C30/37")
    steel = get_steel("B420C")
    sec_circ = CrossSection("CircCol", b=400.0, h=400.0, shape="circular")

    res_flex = TS500_TBDY2018_Designer.calculate_flexure(120.0, sec_circ, conc, steel, location="Span", is_column=True)
    assert res_flex.status == "OK"
    rebar = res_flex.selected_rebar
    assert rebar is not None
    # Per TBDY 2018 7.3.7, circular column must have at least 6 bars:
    assert rebar.count >= 6
    assert "Circular" in rebar.notation or rebar.count >= 6


def test_frame_with_diversified_sections_solve():
    model = create_portal_frame()
    catalog = get_standard_sections_catalog()

    # Assign T-beam to beam E3
    model.elements[3].section = catalog["T-K30/60 (bf=1000)"]
    # Assign Circular column to column E1
    model.elements[1].section = catalog["D400 (Circular)"]

    analyzer = StructuralAnalyzer(model)
    res = analyzer.solve()

    assert res.success is True
    assert len(res.design_summaries) == 3
    # Check design summary shapes
    assert res.design_summaries[3].section.shape == "t_beam"
    assert res.design_summaries[1].section.shape == "circular"
    assert res.design_summaries[3].overall_status in ["PASS", "FAIL"]
    assert res.design_summaries[1].overall_status in ["PASS", "FAIL"]


def test_multi_section_beam_model_and_serialization():
    model = StructuralModel()
    n1 = model.add_node(0.0, 3.5, 1)
    n2 = model.add_node(6.0, 3.5, 2)

    sec_left = CrossSection("K30/70", b=300.0, h=700.0)
    sec_mid = CrossSection("T-K30/50", b=300.0, h=500.0, shape="t_beam", b_f=1000.0, h_f=120.0)
    sec_right = CrossSection("K30/70", b=300.0, h=700.0)

    el = model.add_element(n1.id, n2.id, section=sec_mid, element_type="beam", element_id=1)
    el.set_multi_section(sec_left, sec_mid, sec_right, zone_ratios=(0.2, 0.6, 0.2))

    assert el.is_multi_section is True
    assert el.get_left_section().name == "K30/70"
    assert el.get_mid_section().name == "T-K30/50"
    assert el.get_right_section().name == "K30/70"

    # Test get_section_at
    assert el.get_section_at(0.10).name == "K30/70"   # in left zone (0-20%)
    assert el.get_section_at(0.50).name == "T-K30/50" # in mid zone (20-80%)
    assert el.get_section_at(0.90).name == "K30/70"   # in right zone (80-100%)

    # Test serialization to_dict / from_dict
    data = model.to_dict()
    restored = StructuralModel.from_dict(data)
    r_el = restored.elements[1]
    assert r_el.is_multi_section is True
    assert r_el.get_left_section().h == 700.0
    assert r_el.get_mid_section().shape == "t_beam"
    assert r_el.get_mid_section().b_f == 1000.0
    assert r_el.get_right_section().h == 700.0
    assert r_el.zone_ratios == (0.2, 0.6, 0.2)


def test_multi_section_beam_solve_and_design():
    model = create_portal_frame()
    beam = model.elements[2]

    # Typical RC floor beam: rectangular at supports (hogging), T-beam at midspan (sagging)
    sec_left = CrossSection("K30/60_Left", b=300.0, h=600.0, shape="rectangular")
    sec_mid = CrossSection("T-K30/60_Mid", b=300.0, h=600.0, shape="t_beam", b_f=1000.0, h_f=120.0)
    sec_right = CrossSection("K30/60_Right", b=300.0, h=600.0, shape="rectangular")

    beam.set_multi_section(sec_left, sec_mid, sec_right, (0.2, 0.6, 0.2))

    analyzer = StructuralAnalyzer(model)
    res = analyzer.solve()

    assert res.success is True
    summary = res.design_summaries[2]
    assert summary.is_multi_section is True
    assert summary.section_left.shape == "rectangular"
    assert summary.section_mid.shape == "t_beam"
    assert summary.section_right.shape == "rectangular"

    # Verify that left support was designed with rectangular and midspan with T-beam
    assert summary.left_support_design.location == "Left Support"
    assert summary.span_design.location == "Midspan"
    assert summary.span_design.a_depth > 0

    # Diagrams should be continuous along 6.0m span
    diag = res.diagrams[2]
    assert diag.length_m == pytest.approx(6.0, rel=1e-3)
    assert len(diag.x_coords) > 50
    assert diag.x_coords[0] == 0.0
    assert diag.x_coords[-1] == pytest.approx(6.0, rel=1e-3)


def test_triangular_and_trapezoidal_cross_section_properties():
    # Triangular: b=300, h=600 -> Ac = 0.5 * 300 * 600 = 90,000 mm² = 0.09 m²
    # Iz = b * h^3 / 36 = 300 * (600^3) / 36 = 1.8e9 mm⁴ = 0.0018 m⁴
    tri = CrossSection("Tri-Test", b=300.0, h=600.0, shape="triangular", orientation="up")
    assert tri.area_m2 == pytest.approx(0.09, rel=1e-3)
    assert tri.Iz_m4 == pytest.approx(0.0018, rel=1e-3)

    # Trapezoidal: b=300, b_top=500, h=600 -> Ac = 0.5 * (300+500) * 600 = 240,000 mm² = 0.24 m²
    tz = CrossSection("Tz-Test", b=300.0, h=600.0, shape="trapezoidal", b_top=500.0)
    assert tz.area_m2 == pytest.approx(0.24, rel=1e-3)
    assert tz.Iz_m4 > 0.0018  # Greater than triangular


def test_tapered_member_model_slope_and_serialization():
    model = StructuralModel()
    n1 = model.add_node(0.0, 3.0, 1)
    n2 = model.add_node(5.0, 3.0, 2)
    sec = CrossSection("K30/60", b=300.0, h=600.0)
    el = model.add_element(1, 2, sec, element_type="beam", element_id=1)

    # Configure cantilever / corbel taper: h starts at 700mm, tapers down to 300mm (-kx azalan)
    el.set_tapered(h_start=700.0, h_end=300.0, b_start=300.0, b_end=300.0, taper_type="linear")
    assert el.is_tapered is True

    # Length is 5.0m = 5000mm -> k = (300 - 700) / 5000 = -0.080 (-kx slope)
    k = el.get_slope_k(5.0)
    assert k == pytest.approx(-0.080, rel=1e-3)

    # Depths along the member
    assert el.get_h_at_rel(0.0) == 700.0
    assert el.get_h_at_rel(0.5) == 500.0
    assert el.get_h_at_rel(1.0) == 300.0

    # Serialization round-trip
    d = model.to_dict()
    restored = StructuralModel.from_dict(d)
    r_el = restored.elements[1]
    assert r_el.is_tapered is True
    assert r_el.h_start == 700.0
    assert r_el.h_end == 300.0
    assert r_el.get_slope_k(5.0) == pytest.approx(-0.080, rel=1e-3)


def test_tapered_beam_fem_solve_and_design():
    model = create_portal_frame()
    beam = model.elements[2]
    # Set linearly increasing depth (+kx artan): 400mm -> 700mm over 6m
    beam.set_tapered(h_start=400.0, h_end=700.0, b_start=300.0, b_end=300.0)

    analyzer = StructuralAnalyzer(model)
    res = analyzer.solve()

    assert res.success is True
    sum_b = res.design_summaries[2]
    assert sum_b.is_tapered is True
    assert sum_b.h_start == 400.0
    assert sum_b.h_end == 700.0
    assert sum_b.slope_k > 0  # +kx artan

    # Check that diagrams exist and are continuous
    diag = res.diagrams[2]
    assert len(diag.x_coords) >= 50
    assert diag.length_m == pytest.approx(6.0, rel=1e-3)


def test_triangular_beam_solve_and_design():
    model = create_portal_frame()
    beam = model.elements[2]
    # Assign triangular cross-section
    beam.section = CrossSection("TR30/60-Up", b=300.0, h=600.0, shape="triangular", orientation="up")

    analyzer = StructuralAnalyzer(model)
    res = analyzer.solve()

    assert res.success is True
    sum_b = res.design_summaries[2]
    assert sum_b.section.shape == "triangular"
    assert sum_b.span_design.As_design > 0
    assert sum_b.span_design.selected_rebar is not None


def test_sample_projects_tapered_and_triangular():
    from samples.sample_projects import create_tapered_cantilever_frame, create_triangular_beam_frame

    # Test Tapered Cantilever Frame
    t_model = create_tapered_cantilever_frame()
    assert len(t_model.nodes) == 5
    assert len(t_model.elements) == 4
    # Check cantilever beam (element 4)
    cant = t_model.elements[4]
    assert cant.is_tapered is True
    assert cant.h_start == 700.0
    assert cant.h_end == 300.0
    assert cant.get_slope_k() < 0  # -kx azalan
    # Check main span beam (element 2)
    main_b = t_model.elements[2]
    assert main_b.is_tapered is True
    assert main_b.taper_type == "double_haunch"

    # Solve tapered cantilever frame
    analyzer_t = StructuralAnalyzer(t_model)
    res_t = analyzer_t.solve()
    assert res_t.success is True
    assert len(res_t.design_summaries) == 4
    assert res_t.design_summaries[4].is_tapered is True
    assert res_t.design_summaries[4].slope_k < 0
    assert res_t.design_summaries[2].is_tapered is True

    # Test Triangular Roof Rafter Frame
    tri_model = create_triangular_beam_frame()
    assert len(tri_model.nodes) == 5
    assert len(tri_model.elements) == 4
    assert tri_model.elements[2].section.shape == "triangular"
    assert tri_model.elements[3].section.shape == "triangular"

    analyzer_tri = StructuralAnalyzer(tri_model)
    res_tri = analyzer_tri.solve()
    assert res_tri.success is True
    assert len(res_tri.design_summaries) == 4
    assert res_tri.design_summaries[2].section.shape == "triangular"
    assert res_tri.design_summaries[3].section.shape == "triangular"


def test_tapered_and_assign_dialogs():
    import os
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PyQt6.QtWidgets import QApplication
    from ui.dialogs import AssignSectionDialog, TaperedMemberDialog

    app = QApplication.instance() or QApplication([])

    model = create_portal_frame()
    beam = model.elements[2]

    # Test AssignSectionDialog with triangular section
    tri_sec = CrossSection("TR30/50", b=300.0, h=500.0, shape="triangular", orientation="up")
    dlg_assign = AssignSectionDialog(tri_sec)
    assert dlg_assign.combo_shape.currentIndex() == 3
    ret_sec = dlg_assign.get_section()
    assert ret_sec.shape == "triangular"
    assert ret_sec.b == 300.0
    assert ret_sec.h == 500.0
    dlg_assign.close()

    # Test TaperedMemberDialog with cantilever preset
    dlg_taper = TaperedMemberDialog(beam)
    dlg_taper.combo_preset.setCurrentIndex(1)  # Cantilever / Corbel
    assert dlg_taper.spin_h_start.value() == 700.0
    assert dlg_taper.spin_h_end.value() == 300.0
    cfg = dlg_taper.get_configuration()
    assert cfg["is_tapered"] is True
    assert cfg["h_start"] == 700.0
    assert cfg["h_end"] == 300.0
    assert "Linear Taper Profile" in dlg_taper.lbl_formula.text()
    dlg_taper.close()


def test_beam_design_and_shear_capacities():
    """Verify that flexural design capacity (Mr) and shear capacity (Vr, Vmax) are strictly calculated."""
    conc = get_concrete("C30/37")
    steel = get_steel("B420C")
    sec = CrossSection("K30/60", b=300.0, h=600.0, shape="rectangular")

    # 1. Flexural Capacity Test
    M_d = 160.0  # kNm
    flex_res = TS500_TBDY2018_Designer.calculate_flexure(M_d, sec, conc, steel, location="Span")
    assert flex_res.status == "OK"
    assert flex_res.M_r > 0.0
    # Capacity must be at least the factored demand because discrete rebars are provided >= required
    assert flex_res.M_r >= M_d
    # Utilization ratio check
    assert flex_res.utilization == pytest.approx((M_d / flex_res.M_r) * 100.0, rel=1e-3)
    assert 0.0 < flex_res.utilization <= 100.0

    # 2. Shear Capacity Test
    V_d = 95.0  # kN
    shear_res = TS500_TBDY2018_Designer.calculate_shear_and_confinement(V_d, sec, conc, steel, member_length_m=5.0, is_column=False)
    assert shear_res.status == "OK"
    assert shear_res.V_c > 0.0
    assert shear_res.V_w_prov > 0.0
    assert shear_res.V_r > 0.0
    # Capacity Vr is min(Vc + Vw, Vmax)
    expected_vr = min(shear_res.V_c + shear_res.V_w_prov, shear_res.V_max)
    assert shear_res.V_r == pytest.approx(expected_vr, rel=1e-3)
    # Utilization (DCR) check
    assert shear_res.utilization == pytest.approx((V_d / shear_res.V_r) * 100.0, rel=1e-3)
    # Web diagonal crushing limit Vmax check: 0.22 * fcd * bw * d * 1e-3 kN
    expected_vmax = 0.22 * conc.f_cd * 300.0 * 560.0 * 1e-3
    assert shear_res.V_max == pytest.approx(expected_vmax, rel=1e-3)
    assert shear_res.crushing_ratio == pytest.approx((V_d / expected_vmax) * 100.0, abs=0.2)

    # 3. Solved Frame Member Summary Properties
    model = create_portal_frame()
    analyzer = StructuralAnalyzer(model)
    res = analyzer.solve()
    assert res.success is True

    beam_summary = res.design_summaries[2]  # Roof beam
    assert beam_summary.M_r_max > 0.0
    assert beam_summary.V_r > 0.0
    assert beam_summary.V_max_crushing > 0.0
    assert beam_summary.max_flexure_dcr > 0.0
    assert beam_summary.shear_dcr > 0.0
    assert beam_summary.governing_dcr == max(beam_summary.max_flexure_dcr, beam_summary.shear_dcr)


def test_capacities_in_main_window():
    """Verify schedule table and section view display design and shear capacities in the UI."""
    import os
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PyQt6.QtWidgets import QApplication
    from ui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    win = MainWindow()

    # Verify schedule table columns
    table = win.table_schedule
    headers = [table.horizontalHeaderItem(c).text() for c in range(table.columnCount())]
    assert "Cap. Mr (kNm)" in headers
    assert "Cap. Vr (kN)" in headers
    assert "Web Vmax (kN)" in headers
    assert "D/C Ratio" in headers

    # Verify table has populated data for beam
    col_mr = headers.index("Cap. Mr (kNm)")
    col_vr = headers.index("Cap. Vr (kN)")
    col_vmax = headers.index("Web Vmax (kN)")
    col_dcr = headers.index("D/C Ratio")

    val_mr = float(table.item(1, col_mr).text())
    val_vr = float(table.item(1, col_vr).text())
    val_vmax = float(table.item(1, col_vmax).text())
    dcr_text = table.item(1, col_dcr).text()

    assert val_mr > 0.0
    assert val_vr > 0.0
    assert val_vmax > 0.0
    assert "%" in dcr_text

    # Verify Section Detail View paint event executes cleanly with capacities
    win.section_view.update()
    win.section_view.repaint()

    # Switch zones
    win.section_view.set_zone("left")
    win.section_view.repaint()
    win.section_view.set_zone("right")
    win.section_view.repaint()

    win.close()


def test_development_length_ts500():
    """Verify basic development length lb per TS 500 Eq. 9.1."""
    conc = get_concrete("C30/37")
    steel = get_steel("B420C")
    dia = 16.0  # mm

    lb = TS500_TBDY2018_Designer.calculate_development_length(dia, conc, steel)
    # fyd = 420 / 1.15 = 365.22 MPa, fctd = 1.9 / 1.5 = 1.2667 MPa
    # lb1 = 0.12 * (365.22 / 1.2667) * 16 = 553.5 mm
    # lb2 = 20 * 16 = 320 mm
    # lb3 = 300 mm
    expected = 0.12 * (steel.f_yd / conc.f_ctd) * dia
    assert lb == pytest.approx(expected, rel=1e-3)
    assert lb > 500.0


def test_lap_splice_tbdy2018_confinement_ban():
    """Verify TBDY 2018 7.4.2 strictly prohibits lap splices in 2h confinement zones."""
    from core.frame_model import LapSpliceConfig, CrossSection

    model = create_portal_frame()
    beam = model.elements[2]
    sec = CrossSection("K30/60", b=300.0, h=600.0, shape="rectangular")
    beam.section = sec
    conc = get_concrete("C30/37")
    steel = get_steel("B420C")
    span_len_m = 6.0

    # 1. Midspan placement (safe zone outside 2h = 1200 mm from face)
    cfg_mid = LapSpliceConfig(mode="auto", location_zone="mid", rel_pos=0.50, splice_ratio=1.0)
    res_mid = TS500_TBDY2018_Designer.evaluate_lap_splice(
        element=beam, length_m=span_len_m, section=sec, concrete=conc, steel=steel,
        lap_config=cfg_mid, governing_bar_dia=16
    )
    assert res_mid.status == "PASS"
    assert res_mid.is_permitted_by_tbdy is True
    assert res_mid.l_0_prov >= 1.5 * res_mid.l_b_basic  # TBDY 7.4.2 1.5*lb
    assert res_mid.s_lap_prov <= 100.0  # Max 100 mm per code

    # 2. Confinement zone placement (within 2h = 1200 mm from support face)
    # At rel_pos = 0.10 (x = 600 mm < 2h = 1200 mm)
    cfg_conf = LapSpliceConfig(mode="custom", location_zone="left", rel_pos=0.10, lap_length_mm=800.0, splice_ratio=1.0)
    res_conf = TS500_TBDY2018_Designer.evaluate_lap_splice(
        element=beam, length_m=span_len_m, section=sec, concrete=conc, steel=steel,
        lap_config=cfg_conf, governing_bar_dia=16
    )
    assert res_conf.status == "FAIL"
    assert res_conf.is_permitted_by_tbdy is False
    assert "TBDY 2018 7.4.2" in res_conf.message
    assert "2h" in res_conf.message

def test_joint_and_bearing_stress_ts500_tbdy2018():
    """Verify beam-column seating compressive stress (TS 500 11.2) and hook anchorage (TBDY 2018 7.5)."""
    from core.frame_model import JointConfig, CrossSection

    model = create_portal_frame()
    beam = model.elements[2]
    sec = CrossSection("K30/50", b=300.0, h=500.0, shape="rectangular")
    beam.section = sec
    conc = get_concrete("C25/30")  # fcd = 16.67 MPa, 0.85*fcd = 14.17 MPa
    steel = get_steel("B420C")
    v_support_kn = 150.0  # 150 kN support shear reaction

    flex_res = TS500_TBDY2018_Designer.calculate_flexure(100.0, sec, conc, steel, location="Left Support")
    shear_res = TS500_TBDY2018_Designer.calculate_shear_and_confinement(v_support_kn, sec, conc, steel, 6.0)

    # 1. Normal Bearing Length (lb = 350 mm on 500 mm column)
    cfg_safe = JointConfig(support_width_mm=500.0, bearing_length_mm=350.0, hook_type="90_standard")
    res_safe = TS500_TBDY2018_Designer.evaluate_joint_and_bearing(
        element=beam, end_name="left", V_d_kN=v_support_kn, M_d_kNm=100.0,
        flex_res=flex_res, shear_res=shear_res, section=sec,
        concrete=conc, steel=steel, joint_config=cfg_safe
    )
    assert res_safe.bearing_status == "PASS"
    assert res_safe.bearing_stress_mpa < res_safe.bearing_capacity_mpa
    assert res_safe.bearing_dcr < 100.0
    assert res_safe.overall_status == "PASS"
    # Hook checks: l_horiz = 350 - 50 = 300 mm >= 0.4*lb
    assert res_safe.l_horiz_prov >= 0.4 * res_safe.l_b_req
    assert res_safe.l_vert_prov >= 12.0 * res_safe.bar_dia

    # 2. Inadequate Tiny Seating Length (lb = 30 mm) -> Bearing Compressive Failure
    cfg_tiny = JointConfig(support_width_mm=500.0, bearing_length_mm=30.0, hook_type="90_standard")
    res_tiny = TS500_TBDY2018_Designer.evaluate_joint_and_bearing(
        element=beam, end_name="left", V_d_kN=v_support_kn, M_d_kNm=100.0,
        flex_res=flex_res, shear_res=shear_res, section=sec,
        concrete=conc, steel=steel, joint_config=cfg_tiny
    )
    # Contact area A_b = 300 * 30 = 9000 mm2
    # Stress sigma_b = 150e3 / 9000 = 16.67 MPa > 0.85 * fcd (14.17 MPa)
    assert res_tiny.bearing_status == "FAIL"
    assert res_tiny.bearing_dcr > 100.0
    assert res_tiny.overall_status == "FAIL"


def test_joint_and_lap_serialization():
    """Verify serialization and deserialization of lap_splice and joint configurations."""
    from core.frame_model import LapSpliceConfig, JointConfig

    model = create_portal_frame()
    beam = model.elements[2]

    beam.lap_splice = LapSpliceConfig(mode="auto", location_zone="mid", rel_pos=0.55, lap_length_mm=950.0, splice_ratio=1.0)
    beam.joint_left = JointConfig(joint_type="exterior", support_width_mm=600.0, bearing_length_mm=400.0, hook_type="90_standard")
    beam.joint_right = JointConfig(joint_type="exterior", support_width_mm=600.0, bearing_length_mm=420.0, hook_type="90_standard")

    # Serialize
    d = model.to_dict()
    # Deserialize
    model_restored = StructuralModel.from_dict(d)
    restored_beam = model_restored.elements[2]

    assert restored_beam.lap_splice is not None
    assert restored_beam.lap_splice.rel_pos == 0.55
    assert restored_beam.lap_splice.lap_length_mm == 950.0

    assert restored_beam.joint_left is not None
    assert restored_beam.joint_left.support_width_mm == 600.0
    assert restored_beam.joint_left.bearing_length_mm == 400.0

    assert restored_beam.joint_right is not None
    assert restored_beam.joint_right.bearing_length_mm == 420.0


def test_joint_elevation_view_rendering():
    """Verify SectionDetailView renders joint elevation mode without any errors."""
    import os
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PyQt6.QtWidgets import QApplication
    from ui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    win = MainWindow()

    # Run analysis
    win.run_analysis()
    assert win.analysis_result is not None
    beam_sum = win.analysis_result.design_summaries[2]

    # Set member summary in section view
    sec_view = win.section_view
    sec_view.set_member_summary(beam_sum)

    # Switch to joint elevation mode
    sec_view.view_mode = "joint_elevation"
    sec_view.resize(1200, 750)
    sec_view.update()
    sec_view.repaint()

    # Switch back to cross section mode
    sec_view.view_mode = "cross_section"
    sec_view.update()
    sec_view.repaint()

    win.close()


def test_circular_beam_design_and_analysis():
    """Verify circular sections can be assigned to beam elements and designed properly."""
    model = StructuralModel()
    n1 = model.add_node(0.0, 0.0, 1)
    n2 = model.add_node(5.0, 0.0, 2)
    model.set_support(1, "fixed")
    model.set_support(2, "fixed")

    circ_sec = CrossSection("D400_Beam", b=400.0, h=400.0, shape="circular")
    beam_el = model.add_element(1, 2, section=circ_sec, element_type="beam", element_id=1)
    model.add_point_load(1, 2.5, -60.0)

    analyzer = StructuralAnalyzer(model)
    res = analyzer.solve()

    assert res.success is True
    summary = res.design_summaries[1]
    assert summary.section.shape == "circular"
    assert summary.span_design.selected_rebar.count >= 6
    assert summary.span_design.M_r > 0.0
    assert summary.V_r > 0.0
    assert summary.V_max_crushing > 0.0


