import pytest
from core.frame_model import StructuralModel, Node, Element, CrossSection, ConcreteMaterial, SteelMaterial, JointConfig, LapSpliceConfig
from core.analyzer import StructuralAnalyzer
from core.designer import TS500_TBDY2018_Designer, MemberDesignSummary, FlexureDesignResult, ShearDesignResult

def test_column_axial_load_ratio_fail_reason():
    sec = CrossSection(name='C25x50', b=250.0, h=500.0)
    c25 = ConcreteMaterial(name='C25', f_ck=25.0)
    s420 = SteelMaterial(name='B420C', f_yk=420.0)

    summary = MemberDesignSummary(
        element_id=1,
        element_type='column',
        length_m=3.0,
        section=sec,
        concrete=c25,
        steel=s420,
        N_d=-1500.0,
        M_span=20.0,
        M_left=-40.0,
        M_right=40.0,
        V_max=30.0,
        span_design=None,
        left_support_design=None,
        right_support_design=None,
        shear_design=None,
        axial_load_ratio=0.48,
        overall_status='FAIL'
    )

    reasons = summary.fail_reasons
    assert len(reasons) >= 1
    assert '0.480 > 0.40' in reasons[0]
    assert '7.3.1.2' in reasons[0]
    assert 'Eksenel Yük' in summary.fail_reason_short

def test_shear_crushing_and_capacity_fail_reason():
    sec = CrossSection(name='K25x50', b=250.0, h=500.0)
    c25 = ConcreteMaterial(name='C25', f_ck=25.0)
    s420 = SteelMaterial(name='B420C', f_yk=420.0)

    crush_res = TS500_TBDY2018_Designer.calculate_shear_and_confinement(
        V_d_kN=800.0,
        section=sec,
        concrete=c25,
        steel=s420,
        member_length_m=5.0
    )
    assert crush_res.status == 'CRUSHING_FAIL'

    summary_crush = MemberDesignSummary(
        element_id=2,
        element_type='beam',
        length_m=5.0,
        section=sec,
        concrete=c25,
        steel=s420,
        N_d=0.0,
        M_span=50.0,
        M_left=-60.0,
        M_right=-60.0,
        V_max=800.0,
        span_design=None,
        left_support_design=None,
        right_support_design=None,
        shear_design=crush_res,
        overall_status='FAIL'
    )
    assert any('ezilme' in r.lower() or 'vmax' in r.lower() for r in summary_crush.fail_reasons)
    assert 'Kesme Ezilmesi' in summary_crush.fail_reason_short

def test_flexure_over_reinforced_fail_reason():
    sec = CrossSection(name='K20x30', b=200.0, h=300.0)
    c20 = ConcreteMaterial(name='C20', f_ck=20.0)
    s420 = SteelMaterial(name='B420C', f_yk=420.0)

    flex_fail = TS500_TBDY2018_Designer.calculate_flexure(
        M_d_kNm=250.0,
        section=sec,
        concrete=c20,
        steel=s420,
        location='Span'
    )
    assert flex_fail.status in ('SECTION_TOO_SMALL', 'OVER_REINFORCED')

    summary_flex = MemberDesignSummary(
        element_id=3,
        element_type='beam',
        length_m=4.0,
        section=sec,
        concrete=c20,
        steel=s420,
        N_d=0.0,
        M_span=250.0,
        M_left=0.0,
        M_right=0.0,
        V_max=20.0,
        span_design=flex_fail,
        left_support_design=None,
        right_support_design=None,
        shear_design=None,
        overall_status='FAIL'
    )
    assert len(summary_flex.fail_reasons) >= 1
    assert any('eğilme' in r.lower() or 'kesit' in r.lower() or 'donatı' in r.lower() for r in summary_flex.fail_reasons)

def test_lap_splice_prohibited_zone_fail_reason():
    sec = CrossSection(name='K30x60', b=300.0, h=600.0)
    c30 = ConcreteMaterial(name='C30', f_ck=30.0)
    s420 = SteelMaterial(name='B420C', f_yk=420.0)

    el = Element(id=1, node_start_id=1, node_end_id=2, section=sec, element_type='beam')
    el.lap_splice = LapSpliceConfig(location_zone='left_support')

    lap_res = TS500_TBDY2018_Designer.evaluate_lap_splice(
        element=el,
        length_m=5.0,
        section=sec,
        concrete=c30,
        steel=s420,
        lap_config=el.lap_splice
    )
    assert lap_res.status == 'FAIL'
    assert not lap_res.is_permitted_by_tbdy

    summary = MemberDesignSummary(
        element_id=1,
        element_type='beam',
        length_m=5.0,
        section=sec,
        concrete=c30,
        steel=s420,
        N_d=0.0,
        M_span=30.0,
        M_left=-40.0,
        M_right=-40.0,
        V_max=40.0,
        span_design=None,
        left_support_design=None,
        right_support_design=None,
        shear_design=None,
        lap_splice_design=lap_res,
        overall_status='FAIL'
    )
    assert any('7.4.2' in r or 'sarılma' in r.lower() for r in summary.fail_reasons)
    assert 'Yasak Bölgede Ek' in summary.fail_reason_short


def test_end_to_end_analysis_fail_reporting():
    model = StructuralModel()
    n1 = model.add_node(0.0, 0.0)
    n2 = model.add_node(6.0, 0.0)
    model.set_support(n1.id, 'fixed')
    model.set_support(n2.id, 'fixed')

    sec = CrossSection(name='K20/25', b=200.0, h=250.0)
    el = model.add_element(n1.id, n2.id, section=sec, element_type='beam')
    model.add_distributed_load(element_id=el.id, q=-150.0, load_case='G')

    analyzer = StructuralAnalyzer(model)
    res = analyzer.solve()
    assert res.success

    ds = res.design_summaries[el.id]
    assert ds.overall_status == 'FAIL'
    assert len(ds.fail_reasons) > 0
    assert ds.fail_reason_short != ''


import os
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
from PyQt6.QtWidgets import QApplication
from ui.main_window import MainWindow

@pytest.fixture(scope='module')
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app

def test_main_window_table_and_section_fail_display(qapp, monkeypatch):
    from PyQt6.QtWidgets import QMessageBox
    monkeypatch.setattr(QMessageBox, 'information', lambda *args, **kwargs: QMessageBox.StandardButton.Ok)
    monkeypatch.setattr(QMessageBox, 'warning', lambda *args, **kwargs: QMessageBox.StandardButton.Ok)

    win = MainWindow()
    win.model.clear()

    n1 = win.model.add_node(0.0, 0.0)
    n2 = win.model.add_node(6.0, 0.0)
    win.model.set_support(n1.id, 'fixed')
    win.model.set_support(n2.id, 'fixed')

    sec = CrossSection(name='K20/25', b=200.0, h=250.0)
    el = win.model.add_element(n1.id, n2.id, section=sec, element_type='beam')
    win.model.add_distributed_load(element_id=el.id, q=-180.0, load_case='G')

    win.run_analysis()
    assert win.analysis_result.success

    table = win.table_schedule
    assert table.rowCount() == 1
    status_col = table.columnCount() - 1
    item = table.item(0, status_col)
    assert item is not None
    assert 'FAIL' in item.text()
    assert len(item.text()) > 4  # Includes reason e.g. FAIL: ...
    assert 'YETERSİZLİK' in item.toolTip() or 'FAIL' in item.toolTip()
