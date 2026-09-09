"""
Comprehensive automated unit and integration tests for:
1. Soil-Structure Interaction & Foundation Winkler Springs (SoilSpringDialog)
2. Slab Tributary Load Distribution Wizard (SlabLoadTransferDialog)
3. Parametric Multi-Story Multi-Bay Frame Generator (FrameGeneratorWizardDialog)
4. TBDY 2018 Dynamic Modal Analysis & Response Spectrum (DynamicModalDialog)
"""

import os
import math
import pytest
import numpy as np

os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PyQt6.QtWidgets import QApplication

from core.frame_model import (
    StructuralModel, CrossSection, DynamicConfig,
    get_standard_sections_catalog
)
from core.analyzer import StructuralAnalyzer
from ui.dialogs_wizards import (
    SoilSpringDialog, SlabLoadTransferDialog,
    FrameGeneratorWizardDialog, DynamicModalDialog
)
from samples.sample_projects import create_portal_frame, create_two_story_frame


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


@pytest.fixture(autouse=True)
def mock_msgbox(monkeypatch):
    from PyQt6.QtWidgets import QMessageBox
    monkeypatch.setattr(QMessageBox, "information", lambda *args, **kwargs: QMessageBox.StandardButton.Ok)
    monkeypatch.setattr(QMessageBox, "warning", lambda *args, **kwargs: QMessageBox.StandardButton.Ok)


def test_frame_generator_wizard_creation(qapp):
    """Test generating a 3-story, 2-bay reinforced concrete frame with gravity and seismic loads."""
    wizard = FrameGeneratorWizardDialog()
    wizard.spin_stories.setValue(3)
    wizard.spin_bays.setValue(2)
    wizard.spin_story_height.setValue(3.2)
    wizard.spin_bay_width.setValue(5.5)
    wizard.chk_apply_gravity.setChecked(True)
    wizard.spin_dead_load.setValue(20.0)
    wizard.spin_live_load.setValue(8.0)
    wizard.chk_apply_lateral.setChecked(True)
    wizard.spin_top_lateral.setValue(50.0)

    # Generate frame
    wizard._generate_frame()
    model = wizard.generated_model

    assert model is not None
    # 3 stories, 2 bays => (3+1) * (2+1) = 12 nodes
    assert len(model.nodes) == 12
    # Columns: 3 columns per story * 3 stories = 9 columns
    # Beams: 2 beams per story * 3 stories = 6 beams
    # Total elements = 15
    assert len(model.elements) == 15

    # Supports at foundation (story 0): 3 supports
    assert len(model.supports) == 3
    for supp in model.supports.values():
        assert supp.support_type in ("fixed", "pinned", "spring")

    # Distributed loads on beams
    # 6 beams with G and Q loads = 12 distributed loads
    assert len(model.distributed_loads) == 12

    # Lateral loads: inverted triangular distribution on 3 stories
    assert len(model.point_loads) == 3

    # Solve frame with StructuralAnalyzer
    analyzer = StructuralAnalyzer(model)
    res = analyzer.solve(combination="1.4G + 1.6Q")
    assert res.success is True
    assert len(res.diagrams) == 15
    assert len(res.design_summaries) == 15


def test_frame_generator_with_soil_springs(qapp):
    """Test frame generation with Winkler soil springs support."""
    wizard = FrameGeneratorWizardDialog()
    wizard.spin_stories.setValue(2)
    wizard.spin_bays.setValue(1)
    wizard.combo_support_type.setCurrentIndex(2)  # Winkler elastic soil springs
    wizard.spin_soil_ks.setValue(25000.0)
    wizard._generate_frame()
    model = wizard.generated_model

    assert model is not None
    assert len(model.supports) == 2
    for supp in model.supports.values():
        assert supp.support_type == "spring"
        assert supp.spring_ky > 0.0
        assert supp.spring_kx > 0.0
        assert supp.spring_ktz > 0.0

    analyzer = StructuralAnalyzer(model)
    res = analyzer.solve(combination="Total (Unfactored)")
    assert res.success is True


def test_soil_spring_dialog_computation(qapp):
    """Test SoilSpringDialog calculations of Af, Izf, ky, kx, ktz."""
    model = create_portal_frame()
    dialog = SoilSpringDialog(model, preselected_node_id=1)

    dialog.spin_ks.setValue(30000.0)  # kN/m^3
    dialog.spin_B.setValue(2.0)       # m
    dialog.spin_L.setValue(2.0)       # m
    dialog._update_calculations()

    # Af = 2 * 2 = 4 m^2
    # Izf = 2 * 2^3 / 12 = 1.3333 m^4
    # ky = ks * Af = 30000 * 4 = 120000 kN/m
    # kx = 0.8 * ky = 96000 kN/m
    # ktz = ks * Izf = 30000 * 1.3333 = 40000 kNm/rad
    assert dialog.current_ky == pytest.approx(120000.0, rel=1e-3)
    assert dialog.current_kx == pytest.approx(96000.0, rel=1e-3)
    assert dialog.current_ktz == pytest.approx(40000.0, rel=1e-3)

    # Apply springs to node 1
    dialog._apply_springs()
    assert 1 in model.supports
    supp = model.supports[1]
    assert supp.support_type == "spring"
    assert supp.spring_ky == pytest.approx(120000.0, rel=1e-3)


def test_slab_load_transfer_wizard(qapp):
    """Test 45 degree yield line slab tributary load transfer to surrounding beams."""
    # Build a 4-beam enclosed boundary
    model = StructuralModel()
    n1 = model.add_node(0.0, 0.0, 1)
    n2 = model.add_node(4.0, 0.0, 2)
    n3 = model.add_node(4.0, 6.0, 3)
    n4 = model.add_node(0.0, 6.0, 4)

    sec = CrossSection("K30/60", b=300.0, h=600.0)
    b_short1 = model.add_element(1, 2, section=sec, element_type="beam", element_id=1)
    b_long1 = model.add_element(2, 3, section=sec, element_type="beam", element_id=2)
    b_short2 = model.add_element(3, 4, section=sec, element_type="beam", element_id=3)
    b_long2 = model.add_element(4, 1, section=sec, element_type="beam", element_id=4)

    dialog = SlabLoadTransferDialog(model)
    dialog.spin_lx.setValue(4.0)
    dialog.spin_ly.setValue(6.0)
    dialog.spin_g.setValue(5.0)  # kN/m^2
    dialog.spin_q.setValue(2.0)  # kN/m^2

    # Map beam combos: 1 is index 1 (0 is unassigned)
    dialog.combo_beam_short1.setCurrentIndex(1)
    dialog.combo_beam_short2.setCurrentIndex(3)
    dialog.combo_beam_long1.setCurrentIndex(2)
    dialog.combo_beam_long2.setCurrentIndex(4)

    dialog._apply_loads()

    # Verify distributed loads applied
    # Short beams (triangular loads):
    dls_short1 = [dl for dl in model.distributed_loads if dl.element_id == 1]
    assert len(dls_short1) == 2  # G and Q
    for dl in dls_short1:
        assert dl.load_type == "triangular"
        if dl.load_case == "G":
            # peak = g * Lx / 2 = 5 * 4 / 2 = 10 kN/m
            assert abs(dl.q2) == pytest.approx(10.0, rel=1e-2)
        elif dl.load_case == "Q":
            # peak = q * Lx / 2 = 2 * 4 / 2 = 4 kN/m
            assert abs(dl.q2) == pytest.approx(4.0, rel=1e-2)

    # Long beams (trapezoidal loads):
    dls_long1 = [dl for dl in model.distributed_loads if dl.element_id == 2]
    assert len(dls_long1) == 2
    for dl in dls_long1:
        assert dl.load_type == "trapezoidal"


def test_dynamic_modal_analysis_dialog(qapp):
    """Test TBDY 2018 dynamic modal analysis dashboard, periods, and base shear."""
    model = create_two_story_frame()
    dialog = DynamicModalDialog(model)

    # Verify modal computation occurred
    res = dialog.modal_result
    assert res is not None
    assert len(res.modes) >= 2

    m1 = res.modes[0]
    assert m1.period > 0.0
    assert m1.frequency > 0.0
    assert m1.effective_mass_ton > 0.0
    assert m1.mass_participation_pct > 0.0
    assert m1.cumulative_mass_pct > 0.0

    # Verify base shears calculated
    assert res.base_shear_CQC_kN > 0.0
    assert res.base_shear_SRSS_kN > 0.0
    assert res.total_mass_ton > 0.0

    # Test toggling cracked sections
    dialog.chk_cracked.setChecked(True)
    dialog.run_modal_computation()
    res_cracked = dialog.modal_result
    assert res_cracked is not None
    assert res_cracked.cracked_stiffness_used is True
    # Cracked section has lower stiffness => higher period
    assert res_cracked.modes[0].period >= m1.period * 0.99

    # Test animation signal emission
    emitted = []
    dialog.request_animate_mode.connect(lambda idx, scale, active: emitted.append((idx, scale, active)))
    dialog._toggle_animation()
    assert len(emitted) == 1
    assert emitted[0][2] is True  # Active

    dialog._toggle_animation()
    assert len(emitted) == 2
    assert emitted[1][2] is False  # Stopped
