"""
Automated unit & integration tests for:
1. Official Municipal Static Calculation Report Generator (PDF and HTML)
2. AutoCAD DXF Detailing Sheet & Bar Bending Schedule (Pafta) Exporter
"""

import os
import tempfile
import pytest
import ezdxf

os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PyQt6.QtWidgets import QApplication, QMessageBox

from core.frame_model import StructuralModel
from core.analyzer import StructuralAnalyzer
from core.report_generator import StaticCalculationReportGenerator
from core.dxf_sheet_exporter import DxfSheetExporter
from samples.sample_projects import create_portal_frame, create_two_story_frame
from ui.main_window import MainWindow


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


@pytest.fixture(autouse=True)
def mock_msgbox(monkeypatch):
    monkeypatch.setattr(QMessageBox, "information", lambda *args, **kwargs: QMessageBox.StandardButton.Ok)
    monkeypatch.setattr(QMessageBox, "warning", lambda *args, **kwargs: QMessageBox.StandardButton.Ok)
    monkeypatch.setattr(QMessageBox, "critical", lambda *args, **kwargs: QMessageBox.StandardButton.Ok)


def test_html_and_pdf_report_generation(qapp):
    """Test generating full municipal static calculation report in both HTML and PDF."""
    model = create_two_story_frame()
    analyzer = StructuralAnalyzer(model)
    res = analyzer.solve(combination="1.4G + 1.6Q")
    assert res.success is True

    # Run modal analysis as well
    analyzer.solve_modal_analysis(num_modes=3)

    gen = StaticCalculationReportGenerator(
        model=model,
        analysis_result=res,
        project_title="2-Katli 2-Aciklikli Cerceve Resmi Statik Hesap Raporu",
        engineer_name="Ali Kaya",
        license_number="IMO-98765"
    )

    html = gen.generate_html()
    assert "2-Katli 2-Aciklikli Cerceve Resmi Statik Hesap Raporu" in html
    assert "TS 500" in html
    assert "TBDY 2018" in html
    assert "MALZEME MEKANİK ÖZELLİKLERİ" in html
    assert "TAŞIYICI SİSTEM GEOMETRİSİ" in html
    assert "BETONARME DONATI HESAPLARI" in html
    assert "MÜHENDİSLİK VE YASAL UYGUNLUK TAAHHÜTNAMESİ" in html
    assert "Ali Kaya" in html

    # Test file exports in temporary directory
    with tempfile.TemporaryDirectory() as tmp_dir:
        pdf_path = os.path.join(tmp_dir, "test_report.pdf")
        html_path = os.path.join(tmp_dir, "test_report.html")

        assert gen.export_pdf(pdf_path) is True
        assert os.path.exists(pdf_path)
        assert os.path.getsize(pdf_path) > 1000

        # Verify PDF header
        with open(pdf_path, "rb") as f:
            header = f.read(5)
            assert header.startswith(b"%PDF")

        assert gen.export_html(html_path) is True
        assert os.path.exists(html_path)
        assert os.path.getsize(html_path) > 1000


def test_dxf_sheet_exporter(qapp):
    """Test exporting AutoCAD DXF detailing sheet and verify valid layers & entities."""
    model = create_portal_frame()
    analyzer = StructuralAnalyzer(model)
    res = analyzer.solve(combination="1.4G + 1.6Q")
    assert res.success is True

    exporter = DxfSheetExporter(
        model=model,
        analysis_result=res,
        project_title="TEST PAFTA DONATI ACILIMI",
        engineer_name="Mehmet Demir"
    )

    with tempfile.TemporaryDirectory() as tmp_dir:
        dxf_path = os.path.join(tmp_dir, "test_pafta.dxf")
        assert exporter.export_dxf(dxf_path) is True
        assert os.path.exists(dxf_path)
        assert os.path.getsize(dxf_path) > 2000

        # Read back DXF with ezdxf to verify integrity
        doc = ezdxf.readfile(dxf_path)
        layer_names = [layer.dxf.name for layer in doc.layers]
        assert "0_ANTET" in layer_names
        assert "1_AKSLAR" in layer_names
        assert "2_BETON_KONTUR" in layer_names
        assert "3_BOYUNA_DONATI" in layer_names
        assert "4_ENINE_ETRIYE" in layer_names
        assert "5_YAZI_VE_OLCU" in layer_names
        assert "6_METRAJ_TABLOSU" in layer_names

        msp = doc.modelspace()
        # Verify entities exist
        assert len(msp.query("LINE")) > 0
        assert len(msp.query("TEXT")) > 0
        assert len(msp.query("LWPOLYLINE")) > 0


def test_main_window_export_integration(qapp, monkeypatch):
    """Test MainWindow PDF, HTML, and DXF actions triggers without crashing."""
    from PyQt6.QtWidgets import QFileDialog

    win = MainWindow()
    win.run_analysis()

    with tempfile.TemporaryDirectory() as tmp_dir:
        test_pdf = os.path.join(tmp_dir, "gui_report.pdf")
        test_html = os.path.join(tmp_dir, "gui_report.html")
        test_dxf = os.path.join(tmp_dir, "gui_pafta.dxf")

        # Mock QFileDialog.getSaveFileName
        monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args, **kwargs: (test_pdf, "PDF Files (*.pdf)"))
        win.export_pdf_report()
        assert os.path.exists(test_pdf)

        monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args, **kwargs: (test_html, "HTML Files (*.html)"))
        win.export_html_report()
        assert os.path.exists(test_html)

        monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args, **kwargs: (test_dxf, "DXF Files (*.dxf)"))
        win.export_dxf_pafta()
        assert os.path.exists(test_dxf)

    win.close()
