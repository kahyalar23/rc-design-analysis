"""
Unit tests for deterministic TBDY 2018 Seismic Confinement and TS 500 Shear Detailing.
"""

import pytest
from core.materials import get_concrete, get_steel
from core.frame_model import CrossSection
from core.designer import TS500_TBDY2018_Designer, ShearDesignResult


def test_beam_tbdy2018_confinement_rules():
    """
    Beam: b = 300 mm, h = 600 mm, L = 5.0 m
    Longitudinal rebar min diameter = 16 mm.
    Expected:
    - Confinement length lc = 2 * h = 1200 mm.
    - Confinement max spacing: min(h/4 = 150, 8 * 16 = 128, 150) = 128 mm.
    - Midspan max spacing: min(h/2 = 300, 300) = 300 mm.
    """
    sec = CrossSection(name="K30/60", b=300.0, h=600.0, d_prime=40.0)
    conc = get_concrete("C30/37")
    steel = get_steel("B420C")

    res = TS500_TBDY2018_Designer.calculate_shear_and_confinement(
        V_d_kN=80.0,
        section=sec,
        concrete=conc,
        steel=steel,
        member_length_m=5.0,
        min_longitudinal_bar_dia=16,
        is_column=False
    )

    assert res.status == "OK"
    assert res.l_conf == 1200.0
    assert pytest.approx(res.s_conf_max_code, abs=1.0) == 128.0
    assert pytest.approx(res.s_span_max_code, abs=1.0) == 300.0

    # Stirrup option should have chosen spacing <= 128 mm in confinement zone
    assert res.selected_stirrup is not None
    assert res.selected_stirrup.s_conf <= 128
    assert res.selected_stirrup.s_span <= 300


def test_column_tbdy2018_confinement_rules():
    """
    Column: b = 400 mm, h = 500 mm, L = 3.6 m (clear height)
    Longitudinal rebar min dia = 18 mm.
    Expected:
    - Confinement length: max(3600/6 = 600, max(400, 500) = 500, 500) = 600 mm.
    - Confinement max spacing: min(b_min/3 = 400/3 = 133.3, 8 * 18 = 144, 150) = 133.3 mm.
    - Midspan max spacing: min(b_min/2 = 200, 200) = 200 mm.
    """
    sec = CrossSection(name="S40/50", b=400.0, h=500.0, d_prime=40.0)
    conc = get_concrete("C30/37")
    steel = get_steel("B420C")

    res = TS500_TBDY2018_Designer.calculate_shear_and_confinement(
        V_d_kN=120.0,
        section=sec,
        concrete=conc,
        steel=steel,
        member_length_m=3.6,
        min_longitudinal_bar_dia=18,
        is_column=True
    )

    assert res.status == "OK"
    assert res.l_conf == 600.0
    assert pytest.approx(res.s_conf_max_code, abs=1.0) == 133.3
    assert pytest.approx(res.s_span_max_code, abs=1.0) == 200.0
    assert res.selected_stirrup is not None
    assert res.selected_stirrup.s_conf <= 133
    assert res.selected_stirrup.s_span <= 200


def test_shear_web_crushing_limit():
    """
    Verify failure when shear force exceeds V_max = 0.22 * f_cd * b * d.
    """
    sec = CrossSection(name="K25/40", b=250.0, h=400.0, d_prime=40.0)  # d = 360 mm
    conc = get_concrete("C25/30")  # f_cd = 16.67 MPa
    steel = get_steel("B420C")

    # V_max = 0.22 * 16.67 * 250 * 360 * 1e-3 = 330 kN
    # Apply Vd = 400 kN
    res = TS500_TBDY2018_Designer.calculate_shear_and_confinement(
        V_d_kN=400.0,
        section=sec,
        concrete=conc,
        steel=steel,
        member_length_m=4.0
    )
    assert res.status == "CRUSHING_FAIL"


def test_column_axial_load_limit():
    """
    TBDY 2018 Section 7.3.1.2:
    Column axial load ratio Nd / (Ac * fck) must not exceed 0.40.
    """
    from core.frame_model import StructuralModel
    from core.analyzer import StructuralAnalyzer

    model = StructuralModel()
    n1 = model.add_node(0, 0, 1)
    n2 = model.add_node(0, 3, 2)
    model.set_support(1, "fixed")
    sec = CrossSection("S30/30", b=300.0, h=300.0)  # Ac = 90000 mm²
    conc = get_concrete("C25/30")  # f_ck = 25 MPa -> Ac * fck = 2,250,000 N = 2250 kN
    # Max allowed Nd = 0.40 * 2250 = 900 kN.
    # Apply Fy = -1200 kN (Nd = 1200 kN -> ratio = 1200/2250 = 0.533 > 0.40)
    model.add_element(1, 2, sec, conc, get_steel(), "column", 1)
    model.add_point_load(2, Fy=-1200.0)

    analyzer = StructuralAnalyzer(model)
    res = analyzer.solve()

    assert res.success is True
    summary = res.design_summaries[1]
    assert summary.axial_load_ratio > 0.40
    assert summary.overall_status == "FAIL"
    assert any("7.3.1.2" in note for note in summary.governing_notes)
