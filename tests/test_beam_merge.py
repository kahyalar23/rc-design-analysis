"""
Unit tests for Beam Merging (Kiriş Birleştirme) and Alignment Functionality.
Validates top_flush (üstten hizalı), bottom_flush (alttan hizalı), center_flush,
uniform, stepped_multi, load transfer, and intermediate node management.
"""

import pytest
from core.frame_model import StructuralModel, CrossSection


def test_merge_two_identical_collinear_beams():
    """Two identical 3m beams merged into one 6m beam with intermediate node absorbed."""
    model = StructuralModel()
    n1 = model.add_node(0.0, 3.0)
    n2 = model.add_node(3.0, 3.0)
    n3 = model.add_node(6.0, 3.0)

    sec = CrossSection("K30/60", b=300.0, h=600.0)
    e1 = model.add_element(n1.id, n2.id, sec, element_type="beam")
    e2 = model.add_element(n2.id, n3.id, sec, element_type="beam")

    # Add distributed load on e1 (-20 kN/m) and e2 (-30 kN/m)
    model.add_distributed_load(e1.id, q=-20.0, load_case="G")
    model.add_distributed_load(e2.id, q=-30.0, load_case="G")

    can_merge, msg, mid = model.can_merge_elements(e1.id, e2.id)
    assert can_merge is True
    assert mid == n2.id

    merged = model.merge_elements(e1.id, e2.id, alignment="uniform", remove_intermediate_node=True)

    assert merged.length == pytest.approx(6.0, 1e-4)
    assert merged.node_start_id == n1.id
    assert merged.node_end_id == n3.id
    assert n2.id not in model.nodes  # Intermediate node was cleanly removed!
    assert len(model.elements) == 1

    # Check migrated loads
    dls = [dl for dl in model.distributed_loads if dl.element_id == merged.id]
    assert len(dls) == 2
    # First load on first half [0.0 to 0.5]
    assert dls[0].x_start_rel == pytest.approx(0.0, 1e-3)
    assert dls[0].x_end_rel == pytest.approx(0.5, 1e-3)
    assert dls[0].q == -20.0
    # Second load on second half [0.5 to 1.0]
    assert dls[1].x_start_rel == pytest.approx(0.5, 1e-3)
    assert dls[1].x_end_rel == pytest.approx(1.0, 1e-3)
    assert dls[1].q == -30.0


def test_merge_top_flush_different_heights():
    """
    Beam 1 (h=400mm) and Beam 2 (h=700mm) merged with top_flush (üstten hizalı).
    Preserves both original sections in their respective spans with flat top surface.
    """
    model = StructuralModel()
    n1 = model.add_node(0.0, 3.0)
    n2 = model.add_node(4.0, 3.0)
    n3 = model.add_node(8.0, 3.0)

    sec1 = CrossSection("K30/40", b=300.0, h=400.0)
    sec2 = CrossSection("K30/70", b=300.0, h=700.0)
    e1 = model.add_element(n1.id, n2.id, sec1, element_type="beam")
    e2 = model.add_element(n2.id, n3.id, sec2, element_type="beam")

    merged = model.merge_elements(e1.id, e2.id, alignment="top_flush", remove_intermediate_node=True)

    assert merged.is_multi_section is True
    assert merged.is_tapered is False
    assert merged.step_alignment == "top_flush"  # Flat top!
    # First span keeps K30/40
    assert merged.get_section_at(0.2).h == pytest.approx(400.0)
    assert merged.get_section_at(0.2).name == "K30/40"
    # Second span keeps K30/70
    assert merged.get_section_at(0.8).h == pytest.approx(700.0)
    assert merged.get_section_at(0.8).name == "K30/70"
    assert merged.length == pytest.approx(8.0, 1e-4)


def test_merge_bottom_flush_different_heights():
    """
    Beam 1 (h=400mm) and Beam 2 (h=700mm) merged with bottom_flush (alttan hizalı).
    Preserves both original sections with flat bottom ceiling surface.
    """
    model = StructuralModel()
    n1 = model.add_node(0.0, 3.0)
    n2 = model.add_node(4.0, 3.0)
    n3 = model.add_node(8.0, 3.0)

    sec1 = CrossSection("K30/40", b=300.0, h=400.0)
    sec2 = CrossSection("K30/70", b=300.0, h=700.0)
    e1 = model.add_element(n1.id, n2.id, sec1, element_type="beam")
    e2 = model.add_element(n2.id, n3.id, sec2, element_type="beam")

    merged = model.merge_elements(e1.id, e2.id, alignment="bottom_flush", remove_intermediate_node=True)

    assert merged.is_multi_section is True
    assert merged.is_tapered is False
    assert merged.step_alignment == "bottom_flush"  # Flat bottom!
    assert merged.get_section_at(0.2).h == pytest.approx(400.0)
    assert merged.get_section_at(0.8).h == pytest.approx(700.0)


def test_merge_explicit_tapered_option():
    """If user explicitly asks for continuous linear taper, is_tapered is True."""
    model = StructuralModel()
    n1 = model.add_node(0.0, 3.0)
    n2 = model.add_node(4.0, 3.0)
    n3 = model.add_node(8.0, 3.0)

    sec1 = CrossSection("K30/40", b=300.0, h=400.0)
    sec2 = CrossSection("K30/70", b=300.0, h=700.0)
    e1 = model.add_element(n1.id, n2.id, sec1, element_type="beam")
    e2 = model.add_element(n2.id, n3.id, sec2, element_type="beam")

    merged = model.merge_elements(e1.id, e2.id, alignment="tapered", remove_intermediate_node=True)
    assert merged.is_tapered is True


def test_merge_preserves_intermediate_node_if_column_connected():
    """If a column connects to the intermediate node, the node must NOT be deleted."""
    model = StructuralModel()
    n1 = model.add_node(0.0, 3.0)
    n2 = model.add_node(4.0, 3.0)  # Column connects here
    n3 = model.add_node(8.0, 3.0)
    n_base = model.add_node(4.0, 0.0)

    sec_beam = CrossSection("K30/60", b=300.0, h=600.0)
    sec_col = CrossSection("S40/40", b=400.0, h=400.0)

    e1 = model.add_element(n1.id, n2.id, sec_beam, element_type="beam")
    e2 = model.add_element(n2.id, n3.id, sec_beam, element_type="beam")
    col = model.add_element(n_base.id, n2.id, sec_col, element_type="column")

    info = model.get_merge_info(e1.id, e2.id)
    assert info["can_remove_mid_node"] is False
    assert info["has_other_elements"] is True

    merged = model.merge_elements(e1.id, e2.id, alignment="top_flush", remove_intermediate_node=True)
    assert n2.id in model.nodes  # Intermediate node is kept for the column!
    assert col.id in model.elements


def test_merge_converts_nodal_point_load_to_element_load():
    """A vertical point load at N_mid converts to an ElementPointLoad at x_rel = L1/L_tot."""
    model = StructuralModel()
    n1 = model.add_node(0.0, 3.0)
    n2 = model.add_node(2.0, 3.0)
    n3 = model.add_node(6.0, 3.0)

    sec = CrossSection("K30/60", b=300.0, h=600.0)
    e1 = model.add_element(n1.id, n2.id, sec, element_type="beam")
    e2 = model.add_element(n2.id, n3.id, sec, element_type="beam")

    # Add point load at intermediate node N2
    model.add_point_load(n2.id, Fy=-40.0, load_case="Q")

    merged = model.merge_elements(e1.id, e2.id, alignment="top_flush", remove_intermediate_node=True)
    assert n2.id not in model.nodes

    # Check that element point load was created at x_rel = 2.0 / 6.0 = 0.333
    assert len(model.element_point_loads) == 1
    epl = model.element_point_loads[0]
    assert epl.element_id == merged.id
    assert epl.x_rel == pytest.approx(2.0 / 6.0, 1e-3)
    assert epl.P == -40.0
    assert epl.load_case == "Q"


def test_merge_rejects_non_connected_or_perpendicular_members():
    """Cannot merge disjoint elements or elements meeting at 90 degrees."""
    model = StructuralModel()
    n1 = model.add_node(0.0, 0.0)
    n2 = model.add_node(0.0, 3.0)
    n3 = model.add_node(4.0, 3.0)

    sec = CrossSection("K30/60", b=300.0, h=600.0)
    col = model.add_element(n1.id, n2.id, sec, element_type="column")
    beam = model.add_element(n2.id, n3.id, sec, element_type="beam")

    # 90 degrees meeting angle -> should be rejected!
    can_merge, msg, _ = model.can_merge_elements(col.id, beam.id)
    assert can_merge is False
    assert "açı çok büyük" in msg


def test_merge_prismatic_with_tapered_preserves_haunch():
    """
    Merging a prismatic beam (K30/60) with a tapered haunched beam (1350->600mm)
    must preserve both the prismatic segment and the tapered kama without flattening it into stairs.
    """
    model = StructuralModel()
    n1 = model.add_node(0.0, 3.0)
    n2 = model.add_node(5.0, 3.0)
    n3 = model.add_node(10.0, 3.0)

    sec1 = CrossSection("K30/60", b=300.0, h=600.0)
    e1 = model.add_element(n1.id, n2.id, sec1, element_type="beam")

    # E2 is tapered from 1350 down to 600 mm
    sec2 = CrossSection("K120/135", b=1200.0, h=1350.0)
    e2 = model.add_element(n2.id, n3.id, sec2, element_type="beam")
    e2.set_tapered(
        h_start=1350.0,
        h_end=600.0,
        b_start=1200.0,
        b_end=1200.0,
        taper_alignment="bottom_haunch",
        taper_type="linear"
    )

    merged = model.merge_elements(e1.id, e2.id, alignment="top_flush", remove_intermediate_node=True)

    assert merged.sub_segments is not None
    assert len(merged.sub_segments) == 2
    assert merged.has_taper is True

    # Segment 1 (Prismatic)
    s1 = merged.sub_segments[0]
    assert s1["is_tapered"] is False
    assert s1["h_start"] == 600.0
    assert s1["h_end"] == 600.0
    assert s1["t_start"] == pytest.approx(0.0)
    assert s1["t_end"] == pytest.approx(0.5)

    # Segment 2 (Tapered haunch / kama)
    s2 = merged.sub_segments[1]
    assert s2["is_tapered"] is True
    assert s2["h_start"] == 1350.0
    assert s2["h_end"] == 600.0
    assert s2["t_start"] == pytest.approx(0.5)
    assert s2["t_end"] == pytest.approx(1.0)

    # Check continuous depth evaluation along merged beam
    assert merged.get_h_at_rel(0.0) == pytest.approx(600.0)
    assert merged.get_h_at_rel(0.25) == pytest.approx(600.0)
    # Immediately after junction (in segment 2):
    assert merged.get_h_at_rel(0.5001) == pytest.approx(1350.0, abs=1.0)
    # Mid-kama:
    assert merged.get_h_at_rel(0.75) == pytest.approx((1350.0 + 600.0) / 2.0, abs=1.0)
    # End of kama:
    assert merged.get_h_at_rel(1.0) == pytest.approx(600.0)


def test_merge_tapered_with_prismatic_preserves_haunch():
    """
    Merging a tapered haunched beam (600->1000mm) with a prismatic beam (K30/50).
    """
    model = StructuralModel()
    n1 = model.add_node(0.0, 3.0)
    n2 = model.add_node(4.0, 3.0)
    n3 = model.add_node(10.0, 3.0)

    sec1 = CrossSection("K30/60", b=300.0, h=600.0)
    e1 = model.add_element(n1.id, n2.id, sec1, element_type="beam")
    e1.set_tapered(
        h_start=600.0,
        h_end=1000.0,
        b_start=300.0,
        b_end=300.0,
        taper_alignment="bottom_haunch"
    )

    sec2 = CrossSection("K30/50", b=300.0, h=500.0)
    e2 = model.add_element(n2.id, n3.id, sec2, element_type="beam")

    merged = model.merge_elements(e1.id, e2.id, alignment="top_flush", remove_intermediate_node=True)

    assert merged.sub_segments is not None
    assert len(merged.sub_segments) == 2
    assert merged.sub_segments[0]["is_tapered"] is True
    assert merged.sub_segments[0]["h_start"] == 600.0
    assert merged.sub_segments[0]["h_end"] == 1000.0

    assert merged.sub_segments[1]["is_tapered"] is False
    assert merged.sub_segments[1]["h_start"] == 500.0
    assert merged.sub_segments[1]["h_end"] == 500.0


def test_merge_sub_segments_model_serialization():
    """Verifies that sub_segments serialize and deserialize correctly via to_dict and from_dict."""
    model = StructuralModel()
    n1 = model.add_node(0.0, 3.0)
    n2 = model.add_node(5.0, 3.0)
    n3 = model.add_node(10.0, 3.0)

    e1 = model.add_element(n1.id, n2.id, CrossSection("K30/60", 300.0, 600.0), element_type="beam")
    e2 = model.add_element(n2.id, n3.id, CrossSection("K30/80", 300.0, 800.0), element_type="beam")
    e2.set_tapered(h_start=1200.0, h_end=600.0)

    merged = model.merge_elements(e1.id, e2.id, alignment="top_flush")

    data = model.to_dict()
    restored = StructuralModel.from_dict(data)

    m_restored = restored.elements[merged.id]
    assert m_restored.sub_segments is not None
    assert len(m_restored.sub_segments) == 2
    assert m_restored.sub_segments[1]["is_tapered"] is True
    assert m_restored.sub_segments[1]["h_start"] == 1200.0
    assert m_restored.sub_segments[1]["h_end"] == 600.0
    assert m_restored.get_h_at_rel(0.75) == pytest.approx(900.0, abs=1.0)


def test_solve_merged_prismatic_and_tapered_beam():
    """
    Solves finite element analysis on a structure containing a merged beam with prismatic + tapered segments.
    Verifies that stiffness assembly and member design calculate successfully without errors.
    """
    from core.analyzer import StructuralAnalyzer
    model = StructuralModel()
    n1 = model.add_node(0.0, 3.0)
    n2 = model.add_node(5.0, 3.0)
    n3 = model.add_node(10.0, 3.0)

    model.set_support(n1.id, "pinned")
    model.set_support(n3.id, "roller")

    e1 = model.add_element(n1.id, n2.id, CrossSection("K30/60", 300.0, 600.0), element_type="beam")
    e2 = model.add_element(n2.id, n3.id, CrossSection("K30/60", 300.0, 600.0), element_type="beam")
    e2.set_tapered(h_start=1350.0, h_end=600.0, taper_alignment="bottom_haunch")

    # Add load like in user's model: -87 kN/m
    model.add_distributed_load(e1.id, q=-87.0)
    model.add_distributed_load(e2.id, q=-87.0)

    merged = model.merge_elements(e1.id, e2.id, alignment="top_flush", remove_intermediate_node=True)

    analyzer = StructuralAnalyzer(model)
    res = analyzer.solve()

    assert res.success is True
    assert merged.id in res.diagrams
    diag = res.diagrams[merged.id]
    assert len(diag.x_coords) > 20
    assert max(abs(diag.bending_moment)) > 50.0
    assert max(abs(diag.shear_force)) > 50.0

    des = res.design_summaries[merged.id]
    assert des is not None
    assert des.sub_segments is not None
    assert des.get_section_for_zone("left").h == pytest.approx(600.0)
    assert des.get_section_for_zone("right").h == pytest.approx(600.0)

