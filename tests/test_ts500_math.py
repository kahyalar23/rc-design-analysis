"""
Unit tests for deterministic TS 500 (2000) Material and Flexure Formulations.
Strictly verifies equations against code standards and analytical benchmarks.
"""

import math
import pytest
from core.materials import get_concrete, get_steel, ConcreteMaterial, SteelMaterial
from core.frame_model import CrossSection
from core.designer import TS500_TBDY2018_Designer, FlexureDesignResult


def test_concrete_material_properties():
    # C25/30: f_ck = 25 MPa
    c25 = get_concrete("C25/30")
    assert pytest.approx(c25.f_cd, rel=1e-3) == 25.0 / 1.5  # 16.67 MPa
    assert pytest.approx(c25.f_ctk, rel=1e-3) == 0.35 * math.sqrt(25.0)  # 1.75 MPa
    assert pytest.approx(c25.f_ctd, rel=1e-3) == (0.35 * math.sqrt(25.0)) / 1.5  # 1.167 MPa
    assert pytest.approx(c25.E_c, rel=1e-3) == 3250.0 * math.sqrt(25.0) + 14000.0  # 30250 MPa
    assert c25.k1 == 0.85

    # C30/37: f_ck = 30 MPa -> k1 = 0.85 - 0.006 * 5 = 0.82
    c30 = get_concrete("C30/37")
    assert pytest.approx(c30.f_cd, rel=1e-3) == 30.0 / 1.5  # 20.0 MPa
    assert pytest.approx(c30.k1, rel=1e-3) == 0.82

    # C50/60: f_ck = 50 MPa -> k1 = 0.85 - 0.006 * 25 = 0.70 (limit)
    c50 = get_concrete("C50/60")
    assert pytest.approx(c50.k1, rel=1e-3) == 0.70


def test_steel_material_properties():
    # B420C: f_yk = 420 MPa
    s420 = get_steel("B420C")
    assert pytest.approx(s420.f_yd, rel=1e-3) == 420.0 / 1.15  # 365.217 MPa
    assert pytest.approx(s420.epsilon_yd, rel=1e-3) == (420.0 / 1.15) / 200000.0  # ~0.001826


def test_flexural_design_benchmark():
    """
    Standard textbook beam flexural design benchmark:
    Beam: b = 300 mm, h = 600 mm, d' = 40 mm -> d = 560 mm
    Concrete: C30/37 (f_cd = 20.0 MPa, f_ctd = 1.278 MPa, k1 = 0.82)
    Steel: B420C (f_yd = 365.22 MPa)
    Applied design moment Md = 180 kNm.
    """
    sec = CrossSection(name="K30/60", b=300.0, h=600.0, d_prime=40.0)
    conc = get_concrete("C30/37")
    steel = get_steel("B420C")

    res = TS500_TBDY2018_Designer.calculate_flexure(
        M_d_kNm=180.0,
        section=sec,
        concrete=conc,
        steel=steel,
        location="Span",
        is_column=False
    )

    assert res.status == "OK"
    assert res.is_ductile is True

    # Analytical calculation:
    # M_d = 180e6 Nmm
    # denom = 0.85 * 20.0 * 300 = 5100 N/mm
    # radicand = 560^2 - (2 * 180e6 / 5100) = 313600 - 70588.235 = 243011.76
    # a = 560 - sqrt(243011.76) = 560 - 492.96 = 67.04 mm
    # z = 560 - 67.04 / 2 = 526.48 mm
    # As_req = 180e6 / (365.217 * 526.48) = 936.1 mm²
    assert pytest.approx(res.a_depth, abs=1.0) == 67.0
    assert pytest.approx(res.As_req, abs=10.0) == 936.0

    # Minimum reinforcement check:
    # rho_min = 0.8 * (1.278 / 365.22) = 0.0028
    # As_min = 0.0028 * 300 * 560 = 470.4 mm²
    assert res.As_design >= res.As_min
    assert res.As_design <= res.As_max

    # Rebar selection:
    # Should recommend practical bars, e.g. 3Φ20 (942 mm²) or 5Φ16 (1005 mm²)
    assert res.selected_rebar is not None
    assert res.selected_rebar.area_provided >= res.As_design
    assert res.selected_rebar.clear_spacing >= 25.0


def test_flexure_over_reinforced_detection():
    """
    Apply extreme bending moment to a small cross-section to verify section-too-small detection.
    """
    sec = CrossSection(name="SmallSec", b=200.0, h=300.0, d_prime=40.0)
    conc = get_concrete("C25/30")
    steel = get_steel("B420C")

    # Extreme moment Md = 500 kNm on 200x300 section
    res = TS500_TBDY2018_Designer.calculate_flexure(
        M_d_kNm=500.0,
        section=sec,
        concrete=conc,
        steel=steel
    )
    assert res.status == "SECTION_TOO_SMALL"
