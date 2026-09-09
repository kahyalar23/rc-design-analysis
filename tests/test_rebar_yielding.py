import pytest
from core.materials import get_concrete, get_steel
from core.frame_model import CrossSection, StructuralModel
from core.designer import TS500_TBDY2018_Designer
from core.analyzer import StructuralAnalyzer


def test_rebar_stress_and_yielding_elastic():
    """Verify that under moderate moment where min steel governs or provided rebar has reserve, tension rebar is elastic."""
    conc = get_concrete("C30/37")
    steel = get_steel("B420C")
    sec = CrossSection("K30/60", b=300.0, h=600.0)

    # Moderate design moment: 40 kNm (As_min governs and gives Mr ~120 kNm)
    res = TS500_TBDY2018_Designer.calculate_flexure(
        M_d_kNm=40.0,
        section=sec,
        concrete=conc,
        steel=steel,
        location="Span"
    )

    assert res.status == "OK"
    assert res.is_ductile is True
    assert res.M_r > 40.0
    # Steel stress must be positive, elastic and significantly less than f_yd
    assert 0.0 < res.sigma_s < res.f_yd * 0.70
    assert 0.0 < res.epsilon_s < res.epsilon_yd * 0.70
    assert res.yield_status == "ELASTIC"
    assert res.yield_ratio < 95.0
    # Capacity strain eps_su must be significantly larger than eps_yd (ductility)
    assert res.epsilon_su > res.epsilon_yd


def test_rebar_stress_near_yield_limit():
    """Verify that when moment is close to required capacity, yield status is YIELD_LIMIT or ELASTIC."""
    conc = get_concrete("C30/37")
    steel = get_steel("B420C")
    sec = CrossSection("K30/60", b=300.0, h=600.0)

    res = TS500_TBDY2018_Designer.calculate_flexure(
        M_d_kNm=120.0,
        section=sec,
        concrete=conc,
        steel=steel,
        location="Span"
    )

    assert res.status == "OK"
    assert res.yield_status in ["YIELD_LIMIT", "ELASTIC"]
    assert res.sigma_s <= res.f_yd
    assert res.epsilon_su > res.epsilon_yd


def test_rebar_stress_and_yielding_overloaded():
    """Verify that when moment exceeds capacity, rebar is marked as YIELDED."""
    conc = get_concrete("C30/37")
    steel = get_steel("B420C")
    sec = CrossSection("K30/50", b=300.0, h=500.0)

    # Very large moment: 550 kNm (beyond K30/50 single rebar capacity)
    res = TS500_TBDY2018_Designer.calculate_flexure(
        M_d_kNm=550.0,
        section=sec,
        concrete=conc,
        steel=steel,
        location="Span"
    )

    # Either OVER_REINFORCED or SECTION_TOO_SMALL or utilization > 100
    assert res.yield_status == "YIELDED"
    assert res.sigma_s == pytest.approx(res.f_yd, rel=1e-2)
    assert res.epsilon_s >= res.epsilon_yd
    assert res.yield_ratio >= 100.0


def test_rebar_stress_zero_moment():
    """Verify that with zero moment, nominal rebar has 0 stress and is ELASTIC."""
    conc = get_concrete("C30/37")
    steel = get_steel("B420C")
    sec = CrossSection("K30/60", b=300.0, h=600.0)

    res = TS500_TBDY2018_Designer.calculate_flexure(
        M_d_kNm=0.0,
        section=sec,
        concrete=conc,
        steel=steel,
        location="Span"
    )

    assert res.sigma_s == 0.0
    assert res.epsilon_s == 0.0
    assert res.yield_status == "ELASTIC"
    assert res.yield_ratio == 0.0
    assert res.epsilon_su > res.epsilon_yd


def test_structural_analyzer_populates_yielding_checks():
    """End-to-end test verifying StructuralAnalyzer populates rebar yield info for all members."""
    model = StructuralModel()
    n1 = model.add_node(0.0, 0.0)
    n2 = model.add_node(6.0, 0.0)
    model.set_support(n1.id, "fixed")
    model.set_support(n2.id, "roller")

    sec = CrossSection("K30/60", b=300.0, h=600.0)
    e1 = model.add_element(n1.id, n2.id, sec, element_type="beam")
    model.add_distributed_load(e1.id, q=-35.0)

    analyzer = StructuralAnalyzer(model)
    res = analyzer.solve()

    assert res.success is True
    summary = res.design_summaries[e1.id]
    assert summary.span_design is not None
    assert summary.span_design.yield_status == "ELASTIC"
    assert summary.span_design.sigma_s > 0.0
    assert summary.span_design.epsilon_s > 0.0
    assert summary.left_support_design.yield_status == "ELASTIC"
