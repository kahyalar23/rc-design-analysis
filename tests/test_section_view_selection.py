import pytest
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from PyQt6.QtWidgets import QApplication, QMessageBox
from PyQt6.QtGui import QImage, QPainter
from core.frame_model import StructuralModel, CrossSection
from core.materials import ConcreteMaterial, SteelMaterial
from core.analyzer import StructuralAnalyzer
from core.designer import (
    MemberDesignSummary, RebarOption, StirrupOption,
    FlexureDesignResult, ShearDesignResult
)
from ui.section_view import SectionDetailView
from ui.main_window import MainWindow

@pytest.fixture(scope='module')
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app

def make_flexure(loc: str, md: float, count: int, dia: int, is_bot: bool) -> FlexureDesignResult:
    opt = RebarOption(
        count=count,
        diameter=dia,
        area_provided=count * (3.14159 * (dia**2) / 4.0),
        clear_spacing=45.0,
        notation=f'{count}Φ{dia}'
    )
    return FlexureDesignResult(
        location=loc,
        M_d=md,
        is_tension_bottom=is_bot,
        k1=0.82,
        a_depth=45.0,
        c_depth=55.0,
        c_bal=180.0,
        is_ductile=True,
        rho_min=0.003,
        rho_max=0.02,
        rho_calc=0.008,
        As_req=600.0,
        As_min=450.0,
        As_max=3000.0,
        As_design=600.0,
        selected_rebar=opt,
        all_options=[opt],
        M_r=150.0,
        utilization=abs(md) / 150.0 * 100.0,
        status='OK'
    )

def make_shear(vd: float = 120.0) -> ShearDesignResult:
    stirrup = StirrupOption(
        legs=2,
        diameter=8,
        s_conf=100,
        s_span=200,
        l_conf=1000.0,
        Asw_provided_conf=1005.0,
        Asw_provided_span=502.5,
        notation='Φ8/100/200'
    )
    return ShearDesignResult(
        V_d=vd,
        V_cr=50.0,
        V_c=65.0,
        V_max=280.0,
        V_w=55.0,
        Asw_s_req=0.45,
        Asw_s_min=0.25,
        l_conf=1000.0,
        s_conf_max_code=100.0,
        s_span_max_code=200.0,
        selected_stirrup=stirrup,
        V_w_prov=95.0,
        V_r=160.0,
        utilization=vd / 160.0 * 100.0,
        crushing_ratio=vd / 280.0 * 100.0,
        status='OK'
    )

def create_mock_beam_summary(el_id: int, b: float = 300, h: float = 600) -> MemberDesignSummary:
    sec = CrossSection(name=f'K{b:.0f}/{h:.0f}', b=b, h=h, d_prime=40, shape='rectangular')
    conc = ConcreteMaterial(name='C25/30', f_ck=25.0)
    steel = SteelMaterial(name='B420C', f_yk=420.0)

    left_flex = make_flexure('Left Support', -120.0, 5, 18, False)
    span_flex = make_flexure('Span', 95.0, 4, 16, True)
    right_flex = make_flexure('Right Support', -110.0, 4, 18, False)
    shear_res = make_shear(120.0)

    return MemberDesignSummary(
        element_id=el_id,
        element_type='beam',
        length_m=5.0,
        section=sec,
        concrete=conc,
        steel=steel,
        N_d=0.0,
        M_span=95.0,
        M_left=-120.0,
        M_right=-110.0,
        V_max=120.0,
        span_design=span_flex,
        left_support_design=left_flex,
        right_support_design=right_flex,
        shear_design=shear_res,
                overall_status='PASS'
    )

def create_mock_stepped_beam_summary(el_id: int) -> MemberDesignSummary:
    summary = create_mock_beam_summary(el_id, b=300, h=600)
    summary.is_multi_section = True
    summary.section_left = CrossSection(name='K30/50', b=300, h=500, d_prime=40)
    summary.section_mid = CrossSection(name='K40/70', b=400, h=700, d_prime=40)
    summary.section_right = CrossSection(name='K30/50', b=300, h=500, d_prime=40)
    summary.zone_ratios = (0.25, 0.50, 0.25)
    return summary

def create_mock_column_summary(el_id: int) -> MemberDesignSummary:
    sec = CrossSection(name='S40/40', b=400, h=400, d_prime=40, shape='rectangular')
    conc = ConcreteMaterial(name='C25/30', f_ck=25.0)
    steel = SteelMaterial(name='B420C', f_yk=420.0)

    col_flex = make_flexure('Span', 60.0, 8, 18, False)
    shear_res = make_shear(45.0)

    return MemberDesignSummary(
        element_id=el_id,
        element_type='column',
        length_m=3.0,
        section=sec,
        concrete=conc,
        steel=steel,
        N_d=-450.0,
        M_span=60.0,
        M_left=-60.0,
        M_right=60.0,
        V_max=45.0,
        span_design=col_flex,
        left_support_design=col_flex,
        right_support_design=col_flex,
        shear_design=shear_res,
                axial_load_ratio=0.28,
        overall_status='PASS'
    )

def test_section_detail_view_member_selector(qapp):
    view = SectionDetailView()
    view.resize(900, 600)

    b1 = create_mock_beam_summary(1, 300, 600)
    b2 = create_mock_stepped_beam_summary(2)
    c3 = create_mock_column_summary(3)

    summaries = {1: b1, 2: b2, 3: c3}
    view.set_all_summaries(summaries, active_el_id=1)

    assert view.combo_member.count() == 3
    assert view.combo_member.currentData() == 1
    assert view.design_summary.element_id == 1
    assert not view.btn_prev.isEnabled()
    assert view.btn_next.isEnabled()

    view.btn_next.click()
    assert view.combo_member.currentData() == 2
    assert view.design_summary.element_id == 2
    assert view.btn_prev.isEnabled()
    assert view.btn_next.isEnabled()

    view.btn_next.click()
    assert view.combo_member.currentData() == 3
    assert view.design_summary.element_id == 3
    assert view.btn_prev.isEnabled()
    assert not view.btn_next.isEnabled()

    view.btn_prev.click()
    assert view.combo_member.currentData() == 2

def test_section_detail_view_critical_zones(qapp):
    view = SectionDetailView()
    view.resize(900, 600)

    stepped = create_mock_stepped_beam_summary(1)
    view.set_all_summaries({1: stepped}, active_el_id=1)

    view.set_zone('left')
    assert view.active_zone == 'left'
    sec_l = stepped.get_section_for_zone('left')
    assert sec_l.b == 300 and sec_l.h == 500

    view.set_zone('mid')
    assert view.active_zone == 'mid'
    sec_m = stepped.get_section_for_zone('mid')
    assert sec_m.b == 400 and sec_m.h == 700

    view.set_zone('right')
    assert view.active_zone == 'right'
    sec_r = stepped.get_section_for_zone('right')
    assert sec_r.b == 300 and sec_r.h == 500

def test_section_detail_view_column_labels(qapp):
    view = SectionDetailView()
    col = create_mock_column_summary(3)
    view.set_all_summaries({3: col}, active_el_id=3)

    assert 'Alt Sarılma' in view.btn_zone_left.text()
    assert 'Orta Bölge' in view.btn_zone_mid.text()
    assert 'Üst Sarılma' in view.btn_zone_right.text()

def test_section_detail_view_render_offscreen(qapp):
    view = SectionDetailView()
    view.resize(1000, 700)

    b1 = create_mock_beam_summary(1)
    b2 = create_mock_stepped_beam_summary(2)
    c3 = create_mock_column_summary(3)
    summaries = {1: b1, 2: b2, 3: c3}

    img = QImage(1000, 700, QImage.Format.Format_ARGB32)

    for el_id in [1, 2, 3]:
        view.set_all_summaries(summaries, active_el_id=el_id)
        for mode in ['cross_section', 'joint_elevation']:
            view.set_view_mode(mode)
            for zone in ['left', 'mid', 'right']:
                view.set_zone(zone)
                p = QPainter(img)
                view.paintEvent(None)
                p.end()

def test_bidirectional_sync_with_mainwindow(qapp, monkeypatch):
    monkeypatch.setattr(QMessageBox, 'information', lambda *args, **kwargs: QMessageBox.StandardButton.Ok)
    monkeypatch.setattr(QMessageBox, 'warning', lambda *args, **kwargs: QMessageBox.StandardButton.Ok)

    win = MainWindow()
    win.model.clear()

    # Create 2-span beam
    n1 = win.model.add_node(0.0, 0.0)
    n2 = win.model.add_node(4.0, 0.0)
    n3 = win.model.add_node(8.0, 0.0)
    win.model.set_support(n1.id, 'pinned')
    win.model.set_support(n2.id, 'roller')
    win.model.set_support(n3.id, 'roller')

    s1 = CrossSection(name='K25/50', b=250.0, h=500.0)
    s2 = CrossSection(name='K30/60', b=300.0, h=600.0)
    e1 = win.model.add_element(n1.id, n2.id, section=s1, element_type='beam')
    e2 = win.model.add_element(n2.id, n3.id, section=s2, element_type='beam')

    win.model.add_distributed_load(e1.id, -25.0, load_case='G')
    win.model.add_distributed_load(e2.id, -30.0, load_case='G')

    win.run_analysis()
    assert win.analysis_result.success
    el_ids = list(win.analysis_result.design_summaries.keys())
    assert len(el_ids) == 2

    # Section view should have items
    assert win.section_view.combo_member.count() == 2

    # 1. Select element 2 via SectionDetailView combo
    win.section_view.combo_member.setCurrentIndex(1)
    assert win.canvas.selected_element_id == e2.id
    assert win.table_schedule.currentRow() == 1

    # 2. Select element 1 via Table row
    win.table_schedule.selectRow(0)
    assert win.canvas.selected_element_id == e1.id
    assert win.section_view.combo_member.currentData() == e1.id

    win.close()
