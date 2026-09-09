"""
Advanced Dialogs and Wizards for:
1. Soil-Structure Interaction (Winkler Springs & Footing Stiffness)
2. Slab Tributary Load Transfer Wizard (45° Triangular / Trapezoidal / One-way Load Decomposition)
3. Parametric Multi-Story Multi-Bay Frame Generator Wizard
4. TBDY 2018 Dynamic Modal Analysis & Spectrum Results Dashboard
"""

from __future__ import annotations
import math
from typing import Optional, Dict, List, Tuple
from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QLabel,
    QLineEdit, QDoubleSpinBox, QSpinBox, QComboBox, QPushButton,
    QTabWidget, QWidget, QMessageBox, QGroupBox, QCheckBox,
    QTableWidget, QTableWidgetItem, QHeaderView, QSlider, QSplitter
)
import numpy as np

import matplotlib
matplotlib.use("QtAgg")
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure

from config import CONCRETE_CLASSES, STEEL_CLASSES
from core.frame_model import (
    StructuralModel, CrossSection, Element, Support, DistributedLoad, PointLoad,
    DynamicConfig, ModalResult, ModeShape, get_standard_sections_catalog, LOAD_COMBINATIONS
)
from core.materials import get_concrete, get_steel
from core.analyzer import StructuralAnalyzer, FrameAnalyzer


# ==============================================================================
# 1. WINKLER ELASTIC SOIL SPRING DIALOG
# ==============================================================================

class SoilSpringDialog(QDialog):
    """
    Dialog to calculate and assign Winkler elastic soil springs (Kx, Ky, Ktheta)
    to support nodes based on subgrade reaction ks (kN/m3) and footing dimensions.
    """

    def __init__(self, model: StructuralModel, parent: Optional[QWidget] = None, preselected_node_id: Optional[int] = None):
        super().__init__(parent)
        self.model = model
        self.setWindowTitle("Zemin-Yapı Etkileşimi & Winkler Elastik Yayları (Soil Springs)")
        self.setMinimumWidth(480)
        self.setStyleSheet("""
            QDialog { background-color: #1F2937; color: #F9FAFB; font-family: 'Segoe UI', sans-serif; }
            QLabel { color: #E5E7EB; font-size: 11px; }
            QGroupBox { border: 1px solid #374151; border-radius: 6px; margin-top: 10px; padding-top: 14px; font-weight: bold; color: #60A5FA; }
            QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; }
            QComboBox, QDoubleSpinBox, QLineEdit { background-color: #374151; color: #FFFFFF; border: 1px solid #4B5563; border-radius: 4px; padding: 4px 6px; }
            QCheckBox { color: #E5E7EB; font-size: 11px; }
        """)

        main_layout = QVBoxLayout(self)

        # 1. Target Node Selection
        grp_target = QGroupBox("1. Hedef Düğüm Noktası (Target Node)")
        lay_target = QFormLayout(grp_target)

        node_ids = sorted(list(self.model.nodes.keys()))
        node_strs = [f"N{nid} ({self.model.nodes[nid].x:.2f}, {self.model.nodes[nid].y:.2f} m)" for nid in node_ids]

        self.combo_node = QComboBox()
        self.combo_node.addItems(node_strs)
        if preselected_node_id in node_ids:
            self.combo_node.setCurrentIndex(node_ids.index(preselected_node_id))
        lay_target.addRow("Hedef Düğüm:", self.combo_node)

        self.chk_apply_all_supports = QCheckBox("Tüm temel seviyesindeki mesnet düğümlerine uygula")
        self.chk_apply_all_supports.setStyleSheet("color: #38BDF8; font-weight: bold;")
        lay_target.addRow(self.chk_apply_all_supports)
        main_layout.addWidget(grp_target)

        # 2. Soil & Footing Parameters
        grp_soil = QGroupBox("2. Zemin & Temel Pabucu Özellikleri")
        lay_soil = QFormLayout(grp_soil)

        self.combo_soil_type = QComboBox()
        self.combo_soil_type.addItems([
            "Yumuşak Kil / Gevşek Kum (ks = 10,000 kN/m³)",
            "Orta Sıkı Kum / Kil (ks = 30,000 kN/m³) - Tipik",
            "Sıkı Çakıllı Kum (ks = 60,000 kN/m³)",
            "Çok Sıkı Zemin / Yumuşak Kaya (ks = 100,000 kN/m³)",
            "Özel (Manuel Giriş)"
        ])
        self.combo_soil_type.setCurrentIndex(1)
        self.combo_soil_type.currentIndexChanged.connect(self._on_soil_preset_changed)
        lay_soil.addRow("Zemin Sınıfı Preset:", self.combo_soil_type)

        self.spin_ks = QDoubleSpinBox()
        self.spin_ks.setRange(500.0, 1000000.0)
        self.spin_ks.setValue(30000.0)
        self.spin_ks.setSingleStep(5000.0)
        self.spin_ks.setSuffix(" kN/m³")
        self.spin_ks.valueChanged.connect(self._recalc_springs)
        lay_soil.addRow("Yatak Katsayısı (ks):", self.spin_ks)

        # Footing Dimensions
        self.spin_B = QDoubleSpinBox()
        self.spin_B.setRange(0.5, 20.0)
        self.spin_B.setValue(1.8)
        self.spin_B.setSingleStep(0.1)
        self.spin_B.setSuffix(" m")
        self.spin_B.valueChanged.connect(self._recalc_springs)
        lay_soil.addRow("Pabuç Genişliği B (Düzlem İçi):", self.spin_B)

        self.spin_L = QDoubleSpinBox()
        self.spin_L.setRange(0.5, 20.0)
        self.spin_L.setValue(1.8)
        self.spin_L.setSingleStep(0.1)
        self.spin_L.setSuffix(" m")
        self.spin_L.valueChanged.connect(self._recalc_springs)
        lay_soil.addRow("Pabuç Uzunluğu L (Düzlem Dışı):", self.spin_L)

        self.spin_H = QDoubleSpinBox()
        self.spin_H.setRange(0.3, 5.0)
        self.spin_H.setValue(0.6)
        self.spin_H.setSingleStep(0.05)
        self.spin_H.setSuffix(" m")
        lay_soil.addRow("Pabuç Kalınlığı H:", self.spin_H)

        main_layout.addWidget(grp_soil)

        # 3. Calculated Spring Stiffness
        grp_calc = QGroupBox("3. Hesaplanmış Winkler Elastik Yay Değerleri")
        lay_calc = QFormLayout(grp_calc)

        self.chk_custom_override = QCheckBox("Değerleri Manuel Olarak Düzenle (Override)")
        self.chk_custom_override.toggled.connect(self._on_override_toggled)
        lay_calc.addRow(self.chk_custom_override)

        self.spin_ky = QDoubleSpinBox()
        self.spin_ky.setRange(0.0, 1e9)
        self.spin_ky.setDecimals(1)
        self.spin_ky.setSuffix(" kN/m")
        self.spin_ky.setReadOnly(True)
        lay_calc.addRow("Düşey Çökme Yayı (Ky = ks*B*L):", self.spin_ky)

        self.spin_kx = QDoubleSpinBox()
        self.spin_kx.setRange(0.0, 1e9)
        self.spin_kx.setDecimals(1)
        self.spin_kx.setSuffix(" kN/m")
        self.spin_kx.setReadOnly(True)
        lay_calc.addRow("Yatay Kayma Yayı (Kx ≈ 0.8*Ky):", self.spin_kx)

        self.spin_ktz = QDoubleSpinBox()
        self.spin_ktz.setRange(0.0, 1e10)
        self.spin_ktz.setDecimals(1)
        self.spin_ktz.setSuffix(" kNm/rad")
        self.spin_ktz.setReadOnly(True)
        lay_calc.addRow("Dönme/Sallantı Yayı (Kθz = ks*I):", self.spin_ktz)

        self.lbl_soil_info = QLabel()
        self.lbl_soil_info.setStyleSheet("background-color: #111827; padding: 8px; border-radius: 4px; color: #10B981; font-size: 11px;")
        lay_calc.addRow("Formül Bilgisi:", self.lbl_soil_info)

        main_layout.addWidget(grp_calc)

        # Action buttons
        btn_layout = QHBoxLayout()
        btn_ok = QPushButton("✅ Elastik Yayları Ata")
        btn_ok.setStyleSheet("background-color: #10B981; color: white; padding: 8px 16px; font-weight: bold; border-radius: 4px;")
        btn_ok.clicked.connect(self._apply_and_accept)

        btn_cancel = QPushButton("İptal")
        btn_cancel.setStyleSheet("background-color: #4B5563; color: white; padding: 8px 16px; border-radius: 4px;")
        btn_cancel.clicked.connect(self.reject)

        btn_layout.addStretch()
        btn_layout.addWidget(btn_cancel)
        btn_layout.addWidget(btn_ok)
        main_layout.addLayout(btn_layout)

        self._recalc_springs()

    def _on_soil_preset_changed(self, idx: int):
        presets = [10000.0, 30000.0, 60000.0, 100000.0]
        if idx < len(presets):
            self.spin_ks.setValue(presets[idx])

    def _recalc_springs(self):
        if self.chk_custom_override.isChecked():
            return
        ks = self.spin_ks.value()
        B = self.spin_B.value()
        L = self.spin_L.value()

        # Footing area and moment of inertia
        A_f = B * L  # m2
        # In-plane bending inertia: about out-of-plane z axis -> Iz = (L * B^3) / 12
        Iz_f = (L * (B**3)) / 12.0  # m4

        Ky = ks * A_f  # kN/m
        Kx = 0.8 * Ky  # kN/m (typical elastic subgrade shear)
        Ktz = ks * Iz_f  # kNm/rad (rocking stiffness)

        self.spin_ky.setValue(Ky)
        self.spin_kx.setValue(Kx)
        self.spin_ktz.setValue(Ktz)

        self.lbl_soil_info.setText(
            f"Alan: {A_f:.2f} m² | Atalet: {Iz_f:.4f} m⁴\n"
            f"Temel Oturması Yay Katsayısı Ky = {Ky:,.0f} kN/m\n"
            f"Temel Dönmesi (Rocking) Kθz = {Ktz:,.0f} kNm/rad"
        )

    def _update_calculations(self):
        self._recalc_springs()

    @property
    def current_ky(self) -> float:
        return self.spin_ky.value()

    @property
    def current_kx(self) -> float:
        return self.spin_kx.value()

    @property
    def current_ktz(self) -> float:
        return self.spin_ktz.value()

    def _apply_springs(self):
        self._apply_and_accept()

    def _on_override_toggled(self, checked: bool):
        self.spin_ky.setReadOnly(not checked)
        self.spin_kx.setReadOnly(not checked)
        self.spin_ktz.setReadOnly(not checked)
        if not checked:
            self._recalc_springs()

    def _apply_and_accept(self):
        node_ids = sorted(list(self.model.nodes.keys()))
        if not node_ids:
            QMessageBox.warning(self, "Hata", "Modelde hiç düğüm noktası bulunmamaktadır.")
            return

        kx = self.spin_kx.value()
        ky = self.spin_ky.value()
        ktz = self.spin_ktz.value()

        if self.chk_apply_all_supports.isChecked():
            min_y = min(n.y for n in self.model.nodes.values())
            target_ids = [nid for nid, n in self.model.nodes.items() if abs(n.y - min_y) < 1e-3]
            for nid in target_ids:
                self.model.set_spring_support(nid, kx=kx, ky=ky, ktz=ktz)
            QMessageBox.information(
                self, "Başarılı",
                f"Temel kotundaki ({min_y:.2f} m) {len(target_ids)} adet düğüm noktasına elastik zemin yayları atandı!"
            )
        else:
            nid = node_ids[self.combo_node.currentIndex()]
            self.model.set_spring_support(nid, kx=kx, ky=ky, ktz=ktz)

        self.accept()


# ==============================================================================
# 2. SLAB TRIBUTARY LOAD TRANSFER WIZARD
# ==============================================================================

class SlabLoadTransferDialog(QDialog):
    """
    Wizard to decompose 2D slab dead (g) and live (q) surface loads
    into beam tributary distributed loads (triangular, trapezoidal, or uniform)
    per TS 500 and structural mechanics envelopes (45-degree yield line / tributary lines).
    """

    def __init__(self, model: StructuralModel, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.model = model
        self.setWindowTitle("Döşeme Yük Dağıtım Sihirbazı (Slab Tributary Load Wizard)")
        self.setMinimumWidth(560)
        self.setStyleSheet("""
            QDialog { background-color: #1F2937; color: #F9FAFB; font-family: 'Segoe UI', sans-serif; }
            QLabel { color: #E5E7EB; font-size: 11px; }
            QGroupBox { border: 1px solid #374151; border-radius: 6px; margin-top: 10px; padding-top: 14px; font-weight: bold; color: #60A5FA; }
            QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; }
            QComboBox, QDoubleSpinBox, QLineEdit { background-color: #374151; color: #FFFFFF; border: 1px solid #4B5563; border-radius: 4px; padding: 4px 6px; }
        """)

        main_layout = QVBoxLayout(self)

        # 1. Slab Geometry & Loads
        grp_geom = QGroupBox("1. Döşeme Boyutları ve Alan Yükleri (TS 500)")
        lay_geom = QFormLayout(grp_geom)

        self.spin_lx = QDoubleSpinBox()
        self.spin_lx.setRange(1.0, 30.0)
        self.spin_lx.setValue(4.0)
        self.spin_lx.setSingleStep(0.5)
        self.spin_lx.setSuffix(" m")
        self.spin_lx.valueChanged.connect(self._update_calculations)
        lay_geom.addRow("Kısa Kenar Açıklığı (Lx):", self.spin_lx)

        self.spin_ly = QDoubleSpinBox()
        self.spin_ly.setRange(1.0, 50.0)
        self.spin_ly.setValue(6.0)
        self.spin_ly.setSingleStep(0.5)
        self.spin_ly.setSuffix(" m")
        self.spin_ly.valueChanged.connect(self._update_calculations)
        lay_geom.addRow("Uzun Kenar Açıklığı (Ly):", self.spin_ly)

        self.spin_g = QDoubleSpinBox()
        self.spin_g.setRange(0.0, 50.0)
        self.spin_g.setValue(5.0)
        self.spin_g.setSingleStep(0.5)
        self.spin_g.setSuffix(" kN/m²")
        self.spin_g.valueChanged.connect(self._update_calculations)
        lay_geom.addRow("Döşeme Sabit Yükü (g = zati + kaplama + sıva):", self.spin_g)

        self.spin_q = QDoubleSpinBox()
        self.spin_q.setRange(0.0, 50.0)
        self.spin_q.setValue(2.0)
        self.spin_q.setSingleStep(0.5)
        self.spin_q.setSuffix(" kN/m²")
        self.spin_q.valueChanged.connect(self._update_calculations)
        lay_geom.addRow("Döşeme Hareketli Yükü (q):", self.spin_q)

        main_layout.addWidget(grp_geom)

        # 2. Decomposition Results & Behavior
        grp_calc = QGroupBox("2. 45° Kırılma Çizgisi Dağılımı ve Zirve Yükler (Envelope)")
        lay_calc = QVBoxLayout(grp_calc)

        self.lbl_slab_type = QLabel()
        self.lbl_slab_type.setStyleSheet("font-weight: bold; font-size: 12px; color: #38BDF8; padding: 4px;")
        lay_calc.addWidget(self.lbl_slab_type)

        self.lbl_decomp_details = QLabel()
        self.lbl_decomp_details.setStyleSheet("background-color: #111827; padding: 10px; border-radius: 4px; color: #F3F4F6; font-size: 11px;")
        lay_calc.addWidget(self.lbl_decomp_details)

        main_layout.addWidget(grp_calc)

        # 3. Target Beams Selection
        grp_target = QGroupBox("3. Çevre Kirişlerini Seçin (Boundary Beams)")
        lay_target = QFormLayout(grp_target)

        beam_elements = [el for el in self.model.elements.values() if el.element_type == "beam"]
        beam_strs = ["(Seçilmedi / Yok)"] + [f"E{el.id}: {el.section.name} (L={self.model.get_element_length(el.id):.2f}m)" for el in beam_elements]
        self.beam_ids = [None] + [el.id for el in beam_elements]

        self.combo_beam_short1 = QComboBox()
        self.combo_beam_short1.addItems(beam_strs)
        lay_target.addRow("Kısa Kenar Kirişi 1 (Üçgen Yük):", self.combo_beam_short1)

        self.combo_beam_short2 = QComboBox()
        self.combo_beam_short2.addItems(beam_strs)
        lay_target.addRow("Kısa Kenar Kirişi 2 (Üçgen Yük):", self.combo_beam_short2)

        self.combo_beam_long1 = QComboBox()
        self.combo_beam_long1.addItems(beam_strs)
        lay_target.addRow("Uzun Kenar Kirişi 1 (Yamuk Yük):", self.combo_beam_long1)

        self.combo_beam_long2 = QComboBox()
        self.combo_beam_long2.addItems(beam_strs)
        lay_target.addRow("Uzun Kenar Kirişi 2 (Yamuk Yük):", self.combo_beam_long2)

        self.chk_gen_g = QCheckBox("Sabit Yük (G) durumunu oluştur")
        self.chk_gen_g.setChecked(True)
        self.chk_gen_q = QCheckBox("Hareketli Yük (Q) durumunu oluştur")
        self.chk_gen_q.setChecked(True)

        chk_lay = QHBoxLayout()
        chk_lay.addWidget(self.chk_gen_g)
        chk_lay.addWidget(self.chk_gen_q)
        lay_target.addRow("Oluşturulacak Yük Halleri:", chk_lay)

        main_layout.addWidget(grp_target)

        # Buttons
        btn_layout = QHBoxLayout()
        btn_ok = QPushButton("🚀 Kirişlere Yükleri Dağıt")
        btn_ok.setStyleSheet("background-color: #2563EB; color: white; padding: 8px 16px; font-weight: bold; border-radius: 4px;")
        btn_ok.clicked.connect(self._apply_loads)

        btn_cancel = QPushButton("Kapat")
        btn_cancel.setStyleSheet("background-color: #4B5563; color: white; padding: 8px 16px; border-radius: 4px;")
        btn_cancel.clicked.connect(self.reject)

        btn_layout.addStretch()
        btn_layout.addWidget(btn_cancel)
        btn_layout.addWidget(btn_ok)
        main_layout.addLayout(btn_layout)

        self._update_calculations()

    def _update_calculations(self):
        Lx = min(self.spin_lx.value(), self.spin_ly.value())
        Ly = max(self.spin_lx.value(), self.spin_ly.value())
        m = Ly / Lx
        g = self.spin_g.value()
        q = self.spin_q.value()
        total_p = g + q

        p_peak_g = g * Lx / 2.0  # kN/m
        p_peak_q = q * Lx / 2.0  # kN/m
        p_peak_tot = total_p * Lx / 2.0

        flat_crest_len = Ly - Lx
        w_slab = total_p * Lx * Ly

        if m <= 2.0:
            self.lbl_slab_type.setText(f"📐 ÇİFT DOĞRULTUDA ÇALIŞAN DÖŞEME (Two-Way Slab, m = {m:.2f} ≤ 2.0)")
            self.lbl_decomp_details.setText(
                f"• Kısa Kenar Kirişleri (Lx = {Lx:.2f} m): Üçgensel Dağılım (Zirve: {p_peak_tot:.2f} kN/m)\n"
                f"   - Sabit Yük (G) Zirve: {p_peak_g:.2f} kN/m  |  Hareketli Yük (Q) Zirve: {p_peak_q:.2f} kN/m\n"
                f"• Uzun Kenar Kirişleri (Ly = {Ly:.2f} m): Yamuk Dağılım (Tepe Düzlüğü: {flat_crest_len:.2f} m)\n"
                f"   - Sabit Yük (G) Zirve: {p_peak_g:.2f} kN/m  |  Hareketli Yük (Q) Zirve: {p_peak_q:.2f} kN/m\n"
                f"• Toplam Döşeme Yükü Dengesi: W_döşeme = {w_slab:.2f} kN (4 kirişe aktarılan toplam yük = {w_slab:.2f} kN)"
            )
        else:
            self.lbl_slab_type.setText(f"📏 TEK DOĞRULTUDA ÇALIŞAN DÖŞEME (One-Way Slab, m = {m:.2f} > 2.0)")
            q_oneway_g = g * Lx / 2.0
            q_oneway_q = q * Lx / 2.0
            self.lbl_decomp_details.setText(
                f"• Yük sadece uzun kenardaki iki kirişe aktarılır (Kısa kenarlar sıfır yük alır):\n"
                f"• Uzun Kenar Kirişleri: Düzgün Yayılı Yük (q = p · Lx / 2)\n"
                f"   - Sabit Yük (G): {q_oneway_g:.2f} kN/m  |  Hareketli Yük (Q): {q_oneway_q:.2f} kN/m\n"
                f"• Toplam Döşeme Yükü Dengesi: 2 · ({q_oneway_g+q_oneway_q:.2f}) · {Ly:.2f} = {w_slab:.2f} kN"
            )

    def _apply_loads(self):
        Lx = min(self.spin_lx.value(), self.spin_ly.value())
        Ly = max(self.spin_lx.value(), self.spin_ly.value())
        m = Ly / Lx
        g = self.spin_g.value()
        q = self.spin_q.value()

        gen_g = self.chk_gen_g.isChecked()
        gen_q = self.chk_gen_q.isChecked()
        if not gen_g and not gen_q:
            QMessageBox.warning(self, "Uyarı", "Lütfen en az bir yük halini (G veya Q) seçiniz.")
            return

        cases = []
        if gen_g and g > 0:
            cases.append(("G", g))
        if gen_q and q > 0:
            cases.append(("Q", q))

        s1_id = self.beam_ids[self.combo_beam_short1.currentIndex()]
        s2_id = self.beam_ids[self.combo_beam_short2.currentIndex()]
        l1_id = self.beam_ids[self.combo_beam_long1.currentIndex()]
        l2_id = self.beam_ids[self.combo_beam_long2.currentIndex()]

        if not any([s1_id, s2_id, l1_id, l2_id]):
            QMessageBox.warning(self, "Uyarı", "Lütfen yük atanacak en az bir kiriş seçiniz.")
            return

        applied_count = 0
        for case_name, p_val in cases:
            peak = p_val * Lx / 2.0

            # Short beams (triangular for two-way, zero for one-way)
            if m <= 2.0:
                for b_id in [s1_id, s2_id]:
                    if b_id:
                        self.model.add_distributed_load(
                            element_id=b_id,
                            q=-peak,
                            q1=0.0,
                            q2=-peak,
                            x_start_rel=0.0,
                            x_end_rel=1.0,
                            load_type="triangular",
                            load_case=case_name
                        )
                        applied_count += 1

            # Long beams (trapezoidal for two-way, uniform for one-way)
            for b_id in [l1_id, l2_id]:
                if b_id:
                    if m <= 2.0:
                        self.model.add_distributed_load(
                            element_id=b_id,
                            q=-peak,
                            q1=-peak,
                            q2=-peak,
                            x_start_rel=0.0,
                            x_end_rel=1.0,
                            load_type="trapezoidal",
                            load_case=case_name
                        )
                    else:
                        self.model.add_distributed_load(
                            element_id=b_id,
                            q=-peak,
                            q1=-peak,
                            q2=-peak,
                            x_start_rel=0.0,
                            x_end_rel=1.0,
                            load_type="uniform",
                            load_case=case_name
                        )
                    applied_count += 1

        QMessageBox.information(
            self, "Yükler Başarıyla Aktarıldı",
            f"Seçili çevre kirişlerine toplam {applied_count} adet döşeme yayılı yükü başarıyla aktarıldı!"
        )
        self.accept()


# ==============================================================================
# 3. PARAMETRIC MULTI-STORY MULTI-BAY FRAME GENERATOR WIZARD
# ==============================================================================

class FrameGeneratorWizardDialog(QDialog):
    """
    Parametric Frame Generator Wizard:
    Quickly scaffolds N-Story, M-Bay reinforced concrete portal or building frames,
    with section assignments, supports (fixed/pinned/springs), and gravity/lateral loads.
    """

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.generated_model: Optional[StructuralModel] = None
        self.setWindowTitle("Parametrik Çok Katlı & Çok Açıklıklı Çerçeve Sihirbazı (Frame Generator)")
        self.setMinimumWidth(580)
        self.setStyleSheet("""
            QDialog { background-color: #1F2937; color: #F9FAFB; font-family: 'Segoe UI', sans-serif; }
            QLabel { color: #E5E7EB; font-size: 11px; }
            QGroupBox { border: 1px solid #374151; border-radius: 6px; margin-top: 10px; padding-top: 14px; font-weight: bold; color: #60A5FA; }
            QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; }
            QComboBox, QDoubleSpinBox, QSpinBox, QLineEdit { background-color: #374151; color: #FFFFFF; border: 1px solid #4B5563; border-radius: 4px; padding: 4px 6px; }
            QCheckBox { color: #E5E7EB; font-size: 11px; }
        """)

        main_layout = QVBoxLayout(self)

        # 1. Grid Configuration
        grp_grid = QGroupBox("1. Çerçeve Geometrisi & Kat/Açıklık Sayıları")
        lay_grid = QFormLayout(grp_grid)

        self.spin_stories = QSpinBox()
        self.spin_stories.setRange(1, 30)
        self.spin_stories.setValue(3)
        lay_grid.addRow("Kat Sayısı (Stories):", self.spin_stories)

        self.spin_bays = QSpinBox()
        self.spin_bays.setRange(1, 15)
        self.spin_bays.setValue(2)
        lay_grid.addRow("Açıklık Sayısı (Bays):", self.spin_bays)

        self.spin_story_height = QDoubleSpinBox()
        self.spin_story_height.setRange(2.0, 10.0)
        self.spin_story_height.setValue(3.0)
        self.spin_story_height.setSuffix(" m")
        lay_grid.addRow("Tipik Kat Yüksekliği (H):", self.spin_story_height)

        self.spin_bay_width = QDoubleSpinBox()
        self.spin_bay_width.setRange(2.0, 20.0)
        self.spin_bay_width.setValue(5.0)
        self.spin_bay_width.setSuffix(" m")
        lay_grid.addRow("Tipik Açıklık Genişliği (L):", self.spin_bay_width)

        main_layout.addWidget(grp_grid)

        # 2. Sections & Materials
        grp_sec = QGroupBox("2. Kesitler ve Malzeme Sınıfları")
        lay_sec = QFormLayout(grp_sec)

        catalog = get_standard_sections_catalog()
        cat_names = list(catalog.keys())

        self.combo_col_sec = QComboBox()
        self.combo_col_sec.addItems(cat_names)
        col_default = "S40/40" if "S40/40" in cat_names else cat_names[0]
        self.combo_col_sec.setCurrentText(col_default)
        lay_sec.addRow("Kolon Kesiti (Column Section):", self.combo_col_sec)

        self.combo_beam_sec = QComboBox()
        self.combo_beam_sec.addItems(cat_names)
        beam_default = "K30/60" if "K30/60" in cat_names else cat_names[0]
        self.combo_beam_sec.setCurrentText(beam_default)
        lay_sec.addRow("Kiriş Kesiti (Beam Section):", self.combo_beam_sec)

        self.combo_concrete = QComboBox()
        self.combo_concrete.addItems(list(CONCRETE_CLASSES.keys()))
        self.combo_concrete.setCurrentText("C30/37")
        lay_sec.addRow("Beton Sınıfı:", self.combo_concrete)

        self.combo_steel = QComboBox()
        self.combo_steel.addItems(list(STEEL_CLASSES.keys()))
        self.combo_steel.setCurrentText("B420C")
        lay_sec.addRow("Çelik Sınıfı:", self.combo_steel)

        main_layout.addWidget(grp_sec)

        # 3. Foundation Support & Soil Springs
        grp_supp = QGroupBox("3. Temel Mesnet Şartları (Boundary Conditions)")
        lay_supp = QFormLayout(grp_supp)

        self.combo_support_type = QComboBox()
        self.combo_support_type.addItems([
            "Ankastre Mesnet (Fixed / Rijit Temel)",
            "Mafsallı Mesnet (Pinned)",
            "Winkler Elastik Zemin Yayları (Soil-Structure Interaction)"
        ])
        self.combo_support_type.currentIndexChanged.connect(self._on_support_type_changed)
        lay_supp.addRow("Temel Mesnet Tipi:", self.combo_support_type)

        self.spin_soil_ks = QDoubleSpinBox()
        self.spin_soil_ks.setRange(1000.0, 1e6)
        self.spin_soil_ks.setValue(30000.0)
        self.spin_soil_ks.setSuffix(" kN/m³")
        self.spin_soil_ks.setEnabled(False)
        lay_supp.addRow("Zemin Yatak Katsayısı (ks):", self.spin_soil_ks)

        main_layout.addWidget(grp_supp)

        # 4. Automatic Loads
        grp_loads = QGroupBox("4. Otomatik Yükler (Gravity & Seismic)")
        lay_loads = QFormLayout(grp_loads)

        self.chk_apply_gravity = QCheckBox("Kirişlere Düşey Yükleri Ata (G + Q)")
        self.chk_apply_gravity.setChecked(True)
        lay_loads.addRow(self.chk_apply_gravity)

        self.spin_dead_load = QDoubleSpinBox()
        self.spin_dead_load.setRange(0.0, 100.0)
        self.spin_dead_load.setValue(22.0)
        self.spin_dead_load.setSuffix(" kN/m")
        lay_loads.addRow("Kiriş Sabit Yükü (G):", self.spin_dead_load)

        self.spin_live_load = QDoubleSpinBox()
        self.spin_live_load.setRange(0.0, 100.0)
        self.spin_live_load.setValue(10.0)
        self.spin_live_load.setSuffix(" kN/m")
        lay_loads.addRow("Kiriş Hareketli Yükü (Q):", self.spin_live_load)

        self.chk_apply_lateral = QCheckBox("Kat Düğümlerine Deprem Yükü Dağıt (TBDY Ters Üçgen Ex)")
        self.chk_apply_lateral.setChecked(True)
        lay_loads.addRow(self.chk_apply_lateral)

        self.spin_top_lateral = QDoubleSpinBox()
        self.spin_top_lateral.setRange(0.0, 1000.0)
        self.spin_top_lateral.setValue(40.0)
        self.spin_top_lateral.setSuffix(" kN")
        lay_loads.addRow("En Üst Kat Eşdeğer Yanal Kuvveti:", self.spin_top_lateral)

        main_layout.addWidget(grp_loads)

        # Action buttons
        btn_layout = QHBoxLayout()
        btn_gen = QPushButton("🏗️ Çerçeveyi Oluştur")
        btn_gen.setStyleSheet("background-color: #10B981; color: white; padding: 10px 20px; font-weight: bold; font-size: 13px; border-radius: 4px;")
        btn_gen.clicked.connect(self._generate_frame)

        btn_cancel = QPushButton("İptal")
        btn_cancel.setStyleSheet("background-color: #4B5563; color: white; padding: 10px 20px; border-radius: 4px;")
        btn_cancel.clicked.connect(self.reject)

        btn_layout.addStretch()
        btn_layout.addWidget(btn_cancel)
        btn_layout.addWidget(btn_gen)
        main_layout.addLayout(btn_layout)

    def _on_support_type_changed(self, idx: int):
        self.spin_soil_ks.setEnabled(idx == 2)

    def _generate_frame(self):
        n_stories = self.spin_stories.value()
        n_bays = self.spin_bays.value()
        H = self.spin_story_height.value()
        L = self.spin_bay_width.value()

        catalog = get_standard_sections_catalog()
        col_sec = catalog.get(self.combo_col_sec.currentText(), catalog["S40/40"])
        beam_sec = catalog.get(self.combo_beam_sec.currentText(), catalog["K30/60"])

        conc = get_concrete(self.combo_concrete.currentText())
        steel = get_steel(self.combo_steel.currentText())

        supp_choice = self.combo_support_type.currentIndex()  # 0: Fixed, 1: Pinned, 2: Spring
        ks = self.spin_soil_ks.value()

        apply_grav = self.chk_apply_gravity.isChecked()
        g_val = self.spin_dead_load.value()
        q_val = self.spin_live_load.value()

        apply_lat = self.chk_apply_lateral.isChecked()
        f_top = self.spin_top_lateral.value()

        model = StructuralModel()
        model.name = f"{n_stories}K_{n_bays}A_Cerceve"

        # 1. Create Grid Nodes
        node_grid: Dict[Tuple[int, int], int] = {}
        for story in range(n_stories + 1):
            y = story * H
            for col in range(n_bays + 1):
                x = col * L
                node_obj = model.add_node(x, y)
                node_grid[(story, col)] = node_obj.id

        # 2. Add Base Supports
        for col in range(n_bays + 1):
            base_nid = node_grid[(0, col)]
            if supp_choice == 0:
                model.set_support(base_nid, "fixed")
            elif supp_choice == 1:
                model.set_support(base_nid, "pinned")
            elif supp_choice == 2:
                B_f = 1.8
                L_f = 1.8
                A_f = B_f * L_f
                Iz_f = (L_f * (B_f**3)) / 12.0
                ky = ks * A_f
                kx = 0.8 * ky
                ktz = ks * Iz_f
                model.set_spring_support(base_nid, kx=kx, ky=ky, ktz=ktz)

        # 3. Add Columns (Vertical)
        for col in range(n_bays + 1):
            for story in range(n_stories):
                n_bot = node_grid[(story, col)]
                n_top = node_grid[(story + 1, col)]
                model.add_element(
                    node_start_id=n_bot,
                    node_end_id=n_top,
                    section=col_sec,
                    concrete=conc,
                    steel=steel,
                    element_type="column"
                )

        # 4. Add Beams (Horizontal) and Gravity Loads
        for story in range(1, n_stories + 1):
            for bay in range(n_bays):
                n_left = node_grid[(story, bay)]
                n_right = node_grid[(story, bay + 1)]
                el_obj = model.add_element(
                    node_start_id=n_left,
                    node_end_id=n_right,
                    section=beam_sec,
                    concrete=conc,
                    steel=steel,
                    element_type="beam"
                )
                if apply_grav:
                    if g_val > 0:
                        model.add_distributed_load(el_obj.id, q=-g_val, load_type="uniform", load_case="G")
                    if q_val > 0:
                        model.add_distributed_load(el_obj.id, q=-q_val, load_type="uniform", load_case="Q")

        # 5. Add Lateral Story Forces (Inverted Triangle Distribution)
        if apply_lat and n_stories > 0:
            for story in range(1, n_stories + 1):
                fx = (story / n_stories) * f_top
                target_nid = node_grid[(story, 0)]
                model.add_point_load(target_nid, Fx=fx, Fy=0.0, Mz=0.0, load_case="E")

        self.generated_model = model
        self.accept()


# ==============================================================================
# 4. TBDY 2018 DYNAMIC MODAL ANALYSIS & SPECTRUM DASHBOARD
# ==============================================================================

class DynamicModalDialog(QDialog):
    """
    Complete Modal Analysis & Response Spectrum Dashboard (TBDY 2018):
    1. Natural vibration periods (T1, T2, T3) and frequencies.
    2. Modal mass participation ratios and cumulative check.
    3. TBDY 2018 Elastic & Design Response Spectra plot (Sae & SaR) with mode markers.
    4. Base shear calculation (SRSS & CQC).
    5. Real-time animated mode shape control linked to main canvas.
    """

    request_animate_mode = pyqtSignal(int, float, bool)

    def __init__(self, model: StructuralModel, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.model = model
        self.modal_result: Optional[ModalResult] = None
        self.is_animating = False

        self.setWindowTitle("TBDY 2018 Dinamik Modal Analiz & Deprem Spektrumu Paneli")
        self.setMinimumSize(960, 680)
        self.setStyleSheet("""
            QDialog { background-color: #111827; color: #F9FAFB; font-family: 'Segoe UI', sans-serif; }
            QLabel { color: #E5E7EB; font-size: 11px; }
            QGroupBox { border: 1px solid #374151; border-radius: 6px; margin-top: 10px; padding-top: 14px; font-weight: bold; color: #60A5FA; }
            QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; }
            QComboBox, QDoubleSpinBox, QSpinBox, QLineEdit { background-color: #1F2937; color: #FFFFFF; border: 1px solid #374151; border-radius: 4px; padding: 4px 6px; }
            QTableWidget { background-color: #1F2937; color: #FFFFFF; gridline-color: #374151; border: 1px solid #374151; border-radius: 4px; font-size: 11px; }
            QHeaderView::section { background-color: #374151; color: #38BDF8; font-weight: bold; padding: 6px; border: 1px solid #1F2937; }
        """)

        main_layout = QVBoxLayout(self)

        # 1. Top Configuration Bar
        grp_cfg = QGroupBox("TBDY 2018 Deprem ve Dinamik Analiz Parametreleri")
        cfg_layout = QHBoxLayout(grp_cfg)

        cfg_form1 = QFormLayout()
        self.combo_soil = QComboBox()
        self.combo_soil.addItems(["ZA", "ZB", "ZC", "ZD", "ZE"])
        dyn_cfg = getattr(self.model, "dynamic_config", None) or DynamicConfig()
        self.combo_soil.setCurrentText(dyn_cfg.soil_class)
        cfg_form1.addRow("Zemin Sınıfı:", self.combo_soil)

        self.spin_ss = QDoubleSpinBox()
        self.spin_ss.setRange(0.1, 3.0)
        self.spin_ss.setValue(dyn_cfg.S_S)
        self.spin_ss.setSingleStep(0.1)
        cfg_form1.addRow("Kısa Periyot Ss (g):", self.spin_ss)

        self.spin_s1 = QDoubleSpinBox()
        self.spin_s1.setRange(0.05, 1.5)
        self.spin_s1.setValue(dyn_cfg.S_1)
        self.spin_s1.setSingleStep(0.05)
        cfg_form1.addRow("1.0 sn Periyot S1 (g):", self.spin_s1)
        cfg_layout.addLayout(cfg_form1)

        cfg_form2 = QFormLayout()
        self.spin_R = QDoubleSpinBox()
        self.spin_R.setRange(1.0, 10.0)
        self.spin_R.setValue(dyn_cfg.R)
        self.spin_R.setSingleStep(0.5)
        cfg_form2.addRow("Taşıyıcı Sistem R:", self.spin_R)

        self.spin_D = QDoubleSpinBox()
        self.spin_D.setRange(0.5, 3.5)
        self.spin_D.setValue(dyn_cfg.D)
        self.spin_D.setSingleStep(0.5)
        cfg_form2.addRow("Dayanım Fazlalığı D:", self.spin_D)

        self.spin_n = QDoubleSpinBox()
        self.spin_n.setRange(0.0, 1.0)
        self.spin_n.setValue(dyn_cfg.live_load_reduction_n)
        self.spin_n.setSingleStep(0.1)
        cfg_form2.addRow("Hareketli Yük Katılım n:", self.spin_n)
        cfg_layout.addLayout(cfg_form2)

        cfg_form3 = QFormLayout()
        self.chk_cracked = QCheckBox("Çatlamış Kesit Rijitliği ((EI)e = 0.35 / 0.70)")
        self.chk_cracked.setChecked(self.model.use_cracked_sections)
        self.chk_cracked.setStyleSheet("color: #FBBF24; font-weight: bold;")
        cfg_form3.addRow(self.chk_cracked)

        self.spin_num_modes = QSpinBox()
        self.spin_num_modes.setRange(1, 12)
        self.spin_num_modes.setValue(4)
        cfg_form3.addRow("Hesaplanacak Mod Sayısı:", self.spin_num_modes)

        self.btn_recompute = QPushButton("⚡ Modal Analizi Çalıştır")
        self.btn_recompute.setStyleSheet("background-color: #2563EB; color: white; padding: 6px 12px; font-weight: bold; border-radius: 4px;")
        self.btn_recompute.clicked.connect(self.run_modal_computation)
        cfg_form3.addRow(self.btn_recompute)
        cfg_layout.addLayout(cfg_form3)

        main_layout.addWidget(grp_cfg)

        # 2. Middle Splitter (Left: Table & Summary Cards, Right: Matplotlib Spectrum Plot)
        mid_splitter = QSplitter(Qt.Orientation.Horizontal)

        # Left Container
        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(0, 0, 0, 0)

        # Summary KPIs
        self.kpi_layout = QHBoxLayout()
        self.lbl_card_t1 = self._create_kpi_card("Dominant Periyot T1", "-- s", "#38BDF8")
        self.lbl_card_f1 = self._create_kpi_card("Frekans f1", "-- Hz", "#A78BFA")
        self.lbl_card_mass = self._create_kpi_card("Kütle Katılımı ΣMe", "-- %", "#34D399")
        self.lbl_card_vt = self._create_kpi_card("Taban Kesme Vt (CQC)", "-- kN", "#F87171")
        self.kpi_layout.addWidget(self.lbl_card_t1)
        self.kpi_layout.addWidget(self.lbl_card_f1)
        self.kpi_layout.addWidget(self.lbl_card_mass)
        self.kpi_layout.addWidget(self.lbl_card_vt)
        left_layout.addLayout(self.kpi_layout)

        # Table of Modes
        self.table_modes = QTableWidget()
        self.table_modes.setColumnCount(8)
        self.table_modes.setHorizontalHeaderLabels([
            "Mod", "Periyot T (s)", "Frekans f (Hz)", "ω (rad/s)",
            "Etkin Kütle (ton)", "Katılım (%)", "Kümülatif (%)", "SaR(T) (g)"
        ])
        self.table_modes.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table_modes.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table_modes.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table_modes.itemSelectionChanged.connect(self._on_mode_row_selected)
        left_layout.addWidget(self.table_modes)

        # Mode Shape Animation Controls
        grp_anim = QGroupBox("Titreşim Modu Animasyon & Deplasman Kontrolleri")
        anim_lay = QHBoxLayout(grp_anim)

        self.btn_animate = QPushButton("▶ Titreşimi Canlandır")
        self.btn_animate.setStyleSheet("background-color: #10B981; color: white; padding: 6px 14px; font-weight: bold; border-radius: 4px;")
        self.btn_animate.clicked.connect(self._toggle_animation)
        anim_lay.addWidget(self.btn_animate)

        anim_lay.addWidget(QLabel("Genlik Ölçeği:"))
        self.slider_scale = QSlider(Qt.Orientation.Horizontal)
        self.slider_scale.setRange(5, 100)
        self.slider_scale.setValue(30)
        self.slider_scale.valueChanged.connect(self._on_scale_changed)
        anim_lay.addWidget(self.slider_scale)

        left_layout.addWidget(grp_anim)
        mid_splitter.addWidget(left_widget)

        # Right Container: Matplotlib Response Spectrum Plot
        right_widget = QWidget()
        right_layout = QVBoxLayout(right_widget)
        right_layout.setContentsMargins(0, 0, 0, 0)

        self.figure = Figure(figsize=(5, 4), facecolor="#111827")
        self.canvas = FigureCanvas(self.figure)
        right_layout.addWidget(self.canvas)
        mid_splitter.addWidget(right_widget)

        mid_splitter.setStretchFactor(0, 5)
        mid_splitter.setStretchFactor(1, 4)
        main_layout.addWidget(mid_splitter)

        # Bottom Close Button
        btn_close = QPushButton("Kapat")
        btn_close.setStyleSheet("background-color: #374151; color: white; padding: 8px 16px; border-radius: 4px;")
        btn_close.clicked.connect(self.close)
        bot_lay = QHBoxLayout()
        bot_lay.addStretch()
        bot_lay.addWidget(btn_close)
        main_layout.addLayout(bot_lay)

        self.run_modal_computation()

    def _create_kpi_card(self, title: str, val: str, color: str) -> QLabel:
        lbl = QLabel(f"<div style='text-align:center;'><span style='color:#9CA3AF; font-size:10px;'>{title}</span><br><b style='color:{color}; font-size:15px;'>{val}</b></div>")
        lbl.setStyleSheet("background-color: #1F2937; border: 1px solid #374151; border-radius: 6px; padding: 6px;")
        return lbl

    def run_modal_computation(self):
        """Re-runs the eigenvalue problem and updates table, cards, and response spectrum graph."""
        dyn_cfg = getattr(self.model, "dynamic_config", None) or DynamicConfig()
        dyn_cfg.soil_class = self.combo_soil.currentText()
        dyn_cfg.S_S = self.spin_ss.value()
        dyn_cfg.S_1 = self.spin_s1.value()
        dyn_cfg.R = self.spin_R.value()
        dyn_cfg.D = self.spin_D.value()
        dyn_cfg.live_load_reduction_n = self.spin_n.value()
        dyn_cfg.use_cracked_sections = self.chk_cracked.isChecked()
        self.model.dynamic_config = dyn_cfg
        self.model.use_cracked_sections = self.chk_cracked.isChecked()

        analyzer = FrameAnalyzer(self.model)
        n_modes = self.spin_num_modes.value()
        res = analyzer.solve_modal_analysis(num_modes=n_modes)
        self.modal_result = res

        if not res or not res.modes:
            QMessageBox.warning(self, "Uyarı", "Modal analiz çözülemedi. Modelde yeterli serbestlik derecesi (DOF) veya eleman yok.")
            return

        self.table_modes.setRowCount(len(res.modes))
        for i, m in enumerate(res.modes):
            self.table_modes.setItem(i, 0, QTableWidgetItem(f"Mod {m.mode_number}"))
            self.table_modes.setItem(i, 1, QTableWidgetItem(f"{m.period:.4f}"))
            self.table_modes.setItem(i, 2, QTableWidgetItem(f"{m.frequency:.2f}"))
            self.table_modes.setItem(i, 3, QTableWidgetItem(f"{m.angular_frequency:.2f}"))
            self.table_modes.setItem(i, 4, QTableWidgetItem(f"{m.effective_mass_ton:.2f}"))
            self.table_modes.setItem(i, 5, QTableWidgetItem(f"{m.mass_participation_pct:.1f} %"))
            self.table_modes.setItem(i, 6, QTableWidgetItem(f"{m.cumulative_mass_pct:.1f} %"))
            self.table_modes.setItem(i, 7, QTableWidgetItem(f"{m.spectral_acceleration_g:.3f} g"))

        m1 = res.modes[0]
        self.lbl_card_t1.setText(f"<div style='text-align:center;'><span style='color:#9CA3AF; font-size:10px;'>Dominant Periyot T1</span><br><b style='color:#38BDF8; font-size:15px;'>{m1.period:.3f} s</b></div>")
        self.lbl_card_f1.setText(f"<div style='text-align:center;'><span style='color:#9CA3AF; font-size:10px;'>Frekans f1</span><br><b style='color:#A78BFA; font-size:15px;'>{m1.frequency:.2f} Hz</b></div>")

        cum_mass = res.cumulative_mass_ratio_pct
        mass_color = "#34D399" if cum_mass >= 95.0 else "#FBBF24"
        self.lbl_card_mass.setText(f"<div style='text-align:center;'><span style='color:#9CA3AF; font-size:10px;'>Kütle Katılımı ΣMe</span><br><b style='color:{mass_color}; font-size:15px;'>{cum_mass:.1f} %</b></div>")

        vt_cqc = res.base_shear_CQC_kN
        self.lbl_card_vt.setText(f"<div style='text-align:center;'><span style='color:#9CA3AF; font-size:10px;'>Taban Kesme Vt (CQC)</span><br><b style='color:#F87171; font-size:15px;'>{vt_cqc:,.1f} kN</b></div>")

        self._plot_spectrum(dyn_cfg, res.modes)
        self.table_modes.selectRow(0)

    def _plot_spectrum(self, dyn_cfg: DynamicConfig, modes: List[ModeShape]):
        """Plots the TBDY 2018 acceleration spectrum curves with modal points highlighted."""
        self.figure.clear()
        ax = self.figure.add_subplot(111)
        ax.set_facecolor("#1F2937")

        T_vals = np.linspace(0.01, 3.5, 350)
        Sae_vals = [dyn_cfg.calc_Sae(T) for T in T_vals]
        SaR_vals = [dyn_cfg.calc_SaR(T) for T in T_vals]

        ax.plot(T_vals, Sae_vals, label="Sae(T) Elastik Spektrum", color="#60A5FA", linestyle="--", linewidth=1.5)
        ax.plot(T_vals, SaR_vals, label=f"SaR(T) Tasarım Spektrumu (R={dyn_cfg.R})", color="#F59E0B", linewidth=2.2)

        colors = ["#EF4444", "#10B981", "#8B5CF6", "#EC4899", "#06B6D4"]
        for i, m in enumerate(modes):
            c = colors[i % len(colors)]
            sar_val = dyn_cfg.calc_SaR(m.period)
            ax.plot(m.period, sar_val, marker="o", markersize=7, color=c, label=f"Mod {m.mode_number} (T={m.period:.3f}s)")
            ax.axvline(m.period, color=c, linestyle=":", alpha=0.5)

        ax.set_title("TBDY 2018 Yatay Tasarım Spektrumu & Modlar", color="#F3F4F6", fontsize=11, fontweight="bold")
        ax.set_xlabel("Periyot T (s)", color="#9CA3AF", fontsize=9)
        ax.set_ylabel("Spektral İvme Sa (g)", color="#9CA3AF", fontsize=9)
        ax.tick_params(colors="#9CA3AF", labelsize=8)
        for spine in ax.spines.values():
            spine.set_color("#374151")
        ax.grid(True, color="#374151", linestyle="--", alpha=0.7)
        ax.legend(facecolor="#111827", edgecolor="#374151", labelcolor="#F3F4F6", fontsize=8, loc="upper right")

        self.figure.tight_layout()
        self.canvas.draw()

    def _on_mode_row_selected(self):
        selected_rows = self.table_modes.selectionModel().selectedRows()
        if not selected_rows or not self.modal_result:
            return
        row = selected_rows[0].row()
        if self.is_animating:
            scale = float(self.slider_scale.value())
            self.request_animate_mode.emit(row, scale, True)

    def _toggle_animation(self):
        self.is_animating = not self.is_animating
        if self.is_animating:
            self.btn_animate.setText("⏹ Titreşimi Durdur")
            self.btn_animate.setStyleSheet("background-color: #EF4444; color: white; padding: 6px 14px; font-weight: bold; border-radius: 4px;")
            selected_rows = self.table_modes.selectionModel().selectedRows()
            row = selected_rows[0].row() if selected_rows else 0
            scale = float(self.slider_scale.value())
            self.request_animate_mode.emit(row, scale, True)
        else:
            self.btn_animate.setText("▶ Titreşimi Canlandır")
            self.btn_animate.setStyleSheet("background-color: #10B981; color: white; padding: 6px 14px; font-weight: bold; border-radius: 4px;")
            self.request_animate_mode.emit(0, 1.0, False)

    def _on_scale_changed(self, val: int):
        if self.is_animating:
            selected_rows = self.table_modes.selectionModel().selectedRows()
            row = selected_rows[0].row() if selected_rows else 0
            self.request_animate_mode.emit(row, float(val), True)

    def closeEvent(self, event):
        if self.is_animating:
            self.request_animate_mode.emit(0, 1.0, False)
        super().closeEvent(event)
