"""TS 500 N-M interaction check for rectangular columns (pure-Python, no FEA dependency)."""
import math

import pytest

from core.designer import TS500_TBDY2018_Designer, column_interaction_check, interaction_point
from core.frame_model import CrossSection
from core.materials import get_concrete, get_steel

C30, S420 = get_concrete("C30/37"), get_steel("B420C")
SEC = CrossSection(name="C40x40", b=400.0, h=400.0, d_prime=40.0)
AS = 3 * math.pi * 20 ** 2 / 4  # 3Φ20 per face


def test_balanced_point_matches_hand_calculation():
    d, dp = SEC.h - SEC.d_prime, SEC.d_prime
    fcd, fyd, Es = C30.f_cd, S420.f_yd, S420.E_s
    cb = 0.003 / (0.003 + fyd / Es) * d
    a = C30.k1 * cb
    eps_c = 0.003 * (cb - dp) / cb
    fsc = min(fyd, Es * eps_c) - 0.85 * fcd
    N = 0.85 * fcd * SEC.b * a + AS * fsc - AS * fyd
    M = 0.85 * fcd * SEC.b * a * (SEC.h / 2 - a / 2) + AS * fsc * (SEC.h / 2 - dp) + AS * fyd * (d - SEC.h / 2)
    Nf, Mf = interaction_point(cb, SEC.b, SEC.h, dp, AS, C30, S420)
    assert Nf == pytest.approx(N * 1e-3, rel=1e-9) and Mf == pytest.approx(M * 1e-6, rel=1e-9)
    chk = column_interaction_check(Nf, 0.99 * Mf, SEC, AS, C30, S420)
    assert chk.M_r == pytest.approx(Mf, rel=1e-6) and chk.status == "OK"


def test_pure_bending_bounds():
    Mr = column_interaction_check(0.0, 1.0, SEC, AS, C30, S420).M_r
    lever_min = SEC.h - 2 * SEC.d_prime
    assert AS * S420.f_yd * lever_min * 1e-6 * 0.95 < Mr < AS * S420.f_yd * (SEC.h - SEC.d_prime) * 1e-6


def test_diagram_shape_moment_peaks_near_balance():
    Ms = [column_interaction_check(N, 1.0, SEC, AS, C30, S420).M_r for N in (0, 400, 800, 1600, 2400)]
    assert Ms[0] < Ms[1] < Ms[2] and Ms[-1] < Ms[2]


def test_axial_limit_and_tension_limit():
    N_max = 0.9 * C30.f_cd * SEC.b * SEC.h * 1e-3
    assert column_interaction_check(N_max * 1.01, 0, SEC, AS, C30, S420).status == "FAIL"
    assert column_interaction_check(-2.1 * AS * S420.f_yd * 1e-3, 0, SEC, AS, C30, S420).status == "FAIL"


def test_overloaded_moment_fails():
    r = column_interaction_check(800, 500, SEC, AS, C30, S420)
    assert r.status == "FAIL" and r.utilization > 100


def test_column_flexure_respects_one_percent_minimum():
    res = TS500_TBDY2018_Designer.calculate_flexure(M_d_kNm=5.0, section=SEC, concrete=C30, steel=S420,
                                                     location="Left Support", is_column=True)
    assert res.As_min >= 0.005 * SEC.b * SEC.h - 1e-9
    assert res.As_max == pytest.approx(0.02 * SEC.b * SEC.h)


def test_material_lookup():
    assert get_concrete("C35").f_ck == 35 and get_concrete("c45/55").f_ck == 45
    with pytest.raises(ValueError):
        get_concrete("C99/105")
    with pytest.raises(ValueError):
        get_steel("S999")
