"""
Modal Dialogs for Modeling Operations and Settings.
Add Node, Add Member, Add Support, Add Load, and Application Settings.
"""

from __future__ import annotations
from typing import Optional, List, Tuple
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QLabel,
    QLineEdit, QDoubleSpinBox, QSpinBox, QComboBox, QPushButton,
    QTabWidget, QWidget, QMessageBox, QGroupBox, QCheckBox,
    QRadioButton, QButtonGroup, QDialogButtonBox,
    QTableWidget, QTableWidgetItem, QHeaderView
)

from config import CONCRETE_CLASSES, STEEL_CLASSES
from core.frame_model import StructuralModel, CrossSection, Element, LapSpliceConfig, JointConfig, get_standard_sections_catalog
from core.materials import get_concrete, get_steel
from core.designer import TS500_TBDY2018_Designer


class AddNodeDialog(QDialog):
    """Dialog to create a new geometric node."""

    def __init__(self, parent: Optional[QWidget] = None, default_x: float = 0.0, default_y: float = 0.0):
        super().__init__(parent)
        self.setWindowTitle("Add Node")
        self.setFixedWidth(280)
        self.setStyleSheet("background-color: #2D3748; color: #FFFFFF;")

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.spin_x = QDoubleSpinBox()
        self.spin_x.setRange(-500.0, 500.0)
        self.spin_x.setDecimals(3)
        self.spin_x.setValue(default_x)
        self.spin_x.setSuffix(" m")
        form.addRow("X Coordinate:", self.spin_x)

        self.spin_y = QDoubleSpinBox()
        self.spin_y.setRange(-500.0, 500.0)
        self.spin_y.setDecimals(3)
        self.spin_y.setValue(default_y)
        self.spin_y.setSuffix(" m")
        form.addRow("Y Coordinate:", self.spin_y)

        layout.addLayout(form)

        btn_layout = QHBoxLayout()
        btn_ok = QPushButton("Add")
        btn_ok.setStyleSheet("background-color: #2563EB; color: white; padding: 6px; font-weight: bold;")
        btn_ok.clicked.connect(self.accept)
        btn_cancel = QPushButton("Cancel")
        btn_cancel.clicked.connect(self.reject)

        btn_layout.addWidget(btn_ok)
        btn_layout.addWidget(btn_cancel)
        layout.addLayout(btn_layout)

    def get_coordinates(self) -> tuple[float, float]:
        return self.spin_x.value(), self.spin_y.value()


class AssignSectionDialog(QDialog):
    """
    Dialog to select from standard Turkish construction catalog or define custom
    cross-sections (Rectangular, T-Beam, Circular) with live property previews.
    """

    def __init__(self, current_section: Optional[CrossSection] = None, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setWindowTitle("Assign / Modify Cross-Section")
        self.setFixedWidth(380)
        self.setStyleSheet("background-color: #2D3748; color: #FFFFFF;")

        self.catalog = get_standard_sections_catalog()
        self._user_edited_name = False  # Track if user manually typed a name

        layout = QVBoxLayout(self)
        form = QFormLayout()

        # Catalog Preset Picker
        self.combo_preset = QComboBox()
        self.combo_preset.addItem("Custom Section...")
        for name in self.catalog.keys():
            self.combo_preset.addItem(name)
        form.addRow("Catalog Preset:", self.combo_preset)

        # Section Name
        self.txt_sec_name = QLineEdit("K30/60")
        form.addRow("Section Name:", self.txt_sec_name)

        # Shape Selector
        self.combo_shape = QComboBox()
        self.combo_shape.addItems([
            "Rectangular (Dikdörtgen - Kolon/Kiriş)",
            "T-Beam (Tablalı Kiriş)",
            "Circular (Dairesel - Kolon & Kiriş)",
            "Triangular (Üçgen Kesit)",
            "Trapezoidal (Yamuk Kesit)"
        ])
        form.addRow("Section Shape:", self.combo_shape)

        # Dimensions
        self.lbl_b = QLabel("Width b / bw (mm):")
        self.spin_b = QDoubleSpinBox()
        self.spin_b.setRange(150.0, 2500.0)
        self.spin_b.setValue(300.0)
        self.spin_b.setSuffix(" mm")
        form.addRow(self.lbl_b, self.spin_b)

        self.lbl_h = QLabel("Depth h (mm):")
        self.spin_h = QDoubleSpinBox()
        self.spin_h.setRange(150.0, 3500.0)
        self.spin_h.setValue(600.0)
        self.spin_h.setSuffix(" mm")
        form.addRow(self.lbl_h, self.spin_h)

        # T-Beam specific fields
        self.lbl_bf = QLabel("Flange Width bf (mm):")
        self.spin_bf = QDoubleSpinBox()
        self.spin_bf.setRange(200.0, 3000.0)
        self.spin_bf.setValue(800.0)
        self.spin_bf.setSuffix(" mm")
        form.addRow(self.lbl_bf, self.spin_bf)

        self.lbl_hf = QLabel("Flange Depth hf (mm):")
        self.spin_hf = QDoubleSpinBox()
        self.spin_hf.setRange(80.0, 500.0)
        self.spin_hf.setValue(120.0)
        self.spin_hf.setSuffix(" mm")
        form.addRow(self.lbl_hf, self.spin_hf)

        # Triangular specific orientation
        self.lbl_orient = QLabel("Orientation (Yön):")
        self.combo_orient = QComboBox()
        self.combo_orient.addItems(["Apex Up (Tepe Üstte ▲)", "Apex Down (Tepe Altta ▼)"])
        form.addRow(self.lbl_orient, self.combo_orient)

        # Trapezoidal specific top width
        self.lbl_btop = QLabel("Top Width b_top (mm):")
        self.spin_btop = QDoubleSpinBox()
        self.spin_btop.setRange(50.0, 3000.0)
        self.spin_btop.setValue(500.0)
        self.spin_btop.setSuffix(" mm")
        form.addRow(self.lbl_btop, self.spin_btop)

        self.spin_dprime = QDoubleSpinBox()
        self.spin_dprime.setRange(25.0, 100.0)
        self.spin_dprime.setValue(40.0)
        self.spin_dprime.setSuffix(" mm")
        form.addRow("Cover to Rebar (d'):", self.spin_dprime)

        # Properties Preview Label
        self.lbl_props = QLabel()
        self.lbl_props.setStyleSheet("background-color: #1F2937; padding: 8px; border-radius: 4px; color: #60A5FA; font-weight: bold; font-size: 11px;")
        form.addRow("Properties:", self.lbl_props)

        layout.addLayout(form)

        # Multi-section button
        self.multi_section_config = None
        btn_multi = QPushButton("📐 Multi-Section Beam Setup (Farklı Mesnet / Açıklık)...")
        btn_multi.setStyleSheet("background-color: #4F46E5; color: white; padding: 6px; font-weight: bold; border-radius: 4px;")
        btn_multi.clicked.connect(self._open_multi_section_dialog)
        layout.addWidget(btn_multi)

        btn_layout = QHBoxLayout()
        btn_ok = QPushButton("Apply Section")
        btn_ok.setStyleSheet("background-color: #10B981; color: white; padding: 6px; font-weight: bold;")
        btn_ok.clicked.connect(self.accept)
        btn_cancel = QPushButton("Cancel")
        btn_cancel.clicked.connect(self.reject)

        btn_layout.addWidget(btn_ok)
        btn_layout.addWidget(btn_cancel)
        layout.addLayout(btn_layout)

        # Wire events
        self.combo_preset.currentTextChanged.connect(self._on_preset_changed)
        self.combo_shape.currentIndexChanged.connect(self._on_shape_changed)
        self.combo_orient.currentIndexChanged.connect(self._update_properties_label)
        self.spin_btop.valueChanged.connect(self._update_properties_label)
        self.spin_b.valueChanged.connect(self._update_properties_label)
        self.spin_h.valueChanged.connect(self._update_properties_label)
        self.spin_bf.valueChanged.connect(self._update_properties_label)
        self.spin_hf.valueChanged.connect(self._update_properties_label)
        self.spin_dprime.valueChanged.connect(self._update_properties_label)

        # Auto-update section name when dimensions change (unless user typed manually)
        self.spin_b.valueChanged.connect(self._auto_update_section_name)
        self.spin_h.valueChanged.connect(self._auto_update_section_name)
        self.combo_shape.currentIndexChanged.connect(self._auto_update_section_name)
        self.txt_sec_name.textEdited.connect(self._on_user_edited_name)

        # Pre-populate if existing
        if current_section:
            self._load_section(current_section)
        else:
            self._on_shape_changed()

    def _on_user_edited_name(self):
        """Called only when the user physically types in the name field."""
        self._user_edited_name = True

    def _auto_update_section_name(self):
        """Auto-generate section name from dimensions unless user typed manually."""
        if self._user_edited_name:
            return
        b = int(self.spin_b.value())
        h = int(self.spin_h.value())
        idx = self.combo_shape.currentIndex()
        if idx == 2:  # Circular
            auto_name = f"D{b}"
        else:
            auto_name = f"K{b}/{h}"
        self.txt_sec_name.setText(auto_name)

    def _on_preset_changed(self, preset_name: str):
        if preset_name in self.catalog:
            sec = self.catalog[preset_name]
            self._user_edited_name = False  # Reset when selecting catalog preset
            self._load_section(sec)

    def _load_section(self, sec: CrossSection):
        self._user_edited_name = False  # Reset when loading a section
        self.txt_sec_name.setText(sec.name)
        if sec.shape == "t_beam":
            self.combo_shape.setCurrentIndex(1)
            self.spin_bf.setValue(sec.b_f)
            self.spin_hf.setValue(sec.h_f)
        elif sec.shape == "circular":
            self.combo_shape.setCurrentIndex(2)
        elif sec.shape == "triangular":
            self.combo_shape.setCurrentIndex(3)
            self.combo_orient.setCurrentIndex(1 if sec.orientation == "down" else 0)
        elif sec.shape == "trapezoidal":
            self.combo_shape.setCurrentIndex(4)
            if sec.b_top:
                self.spin_btop.setValue(sec.b_top)
        else:
            self.combo_shape.setCurrentIndex(0)

        self.spin_b.setValue(sec.b)
        self.spin_h.setValue(sec.h)
        self.spin_dprime.setValue(sec.d_prime)
        self._on_shape_changed()
        self._update_properties_label()

    def _on_shape_changed(self):
        idx = self.combo_shape.currentIndex()
        is_t = (idx == 1)
        is_circ = (idx == 2)
        is_tri = (idx == 3)
        is_trap = (idx == 4)

        self.lbl_bf.setVisible(is_t)
        self.spin_bf.setVisible(is_t)
        self.lbl_hf.setVisible(is_t)
        self.spin_hf.setVisible(is_t)

        self.lbl_orient.setVisible(is_tri)
        self.combo_orient.setVisible(is_tri)

        self.lbl_btop.setVisible(is_trap)
        self.spin_btop.setVisible(is_trap)

        if is_circ:
            self.lbl_b.setText("Diameter D (mm):")
            self.lbl_h.setVisible(False)
            self.spin_h.setVisible(False)
        else:
            self.lbl_h.setVisible(True)
            self.spin_h.setVisible(True)
            if is_t:
                self.lbl_b.setText("Web Width bw (mm):")
                self.lbl_h.setText("Total Depth h (mm):")
            elif is_tri:
                self.lbl_b.setText("Base Width b (mm):")
                self.lbl_h.setText("Height h (mm):")
            elif is_trap:
                self.lbl_b.setText("Bottom Width b (mm):")
                self.lbl_h.setText("Height h (mm):")
            else:
                self.lbl_b.setText("Width b (mm):")
                self.lbl_h.setText("Depth h (mm):")

        self._update_properties_label()

    def _update_properties_label(self):
        sec = self.get_section()
        ac_cm2 = sec.area_m2 * 1e4
        iz_cm4 = sec.Iz_m4 * 1e8
        self.lbl_props.setText(f"Ac: {ac_cm2:.1f} cm² | Iz: {iz_cm4:.0f} cm⁴\nd: {sec.d:.0f} mm")

    def get_section(self) -> CrossSection:
        idx = self.combo_shape.currentIndex()
        shape_map = {0: "rectangular", 1: "t_beam", 2: "circular", 3: "triangular", 4: "trapezoidal"}
        shape = shape_map.get(idx, "rectangular")
        name = self.txt_sec_name.text().strip() or f"SEC_{int(self.spin_b.value())}x{int(self.spin_h.value())}"
        h_val = self.spin_b.value() if shape == "circular" else self.spin_h.value()
        orient = "down" if (shape == "triangular" and self.combo_orient.currentIndex() == 1) else "up"

        return CrossSection(
            name=name,
            b=self.spin_b.value(),
            h=h_val,
            shape=shape,
            b_f=self.spin_bf.value() if shape == "t_beam" else 0.0,
            h_f=self.spin_hf.value() if shape == "t_beam" else 0.0,
            b_top=self.spin_btop.value() if shape == "trapezoidal" else 0.0,
            orientation=orient,
            d_prime=self.spin_dprime.value()
        )

    def _open_multi_section_dialog(self):
        dlg = MultiSectionBeamDialog(parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted and not dlg.revert_to_single:
            self.multi_section_config = dlg.get_configuration()
            self.accept()


class AddElementDialog(QDialog):
    """Dialog to add a structural beam or column element with easy preset & shape selection."""

    def __init__(self, model: StructuralModel, parent: Optional[QWidget] = None, preselected_section: Optional[CrossSection] = None):
        super().__init__(parent)
        self.model = model
        self.catalog = get_standard_sections_catalog()
        self._user_edited_name = False  # Track if user manually typed a name
        self.setWindowTitle("Add Frame Element (Member)")
        self.setFixedWidth(360)
        self.setStyleSheet("background-color: #2D3748; color: #FFFFFF;")

        layout = QVBoxLayout(self)
        form = QFormLayout()

        node_ids = sorted(list(self.model.nodes.keys()))
        node_strs = [f"Node {nid} ({self.model.nodes[nid].x:.2f}, {self.model.nodes[nid].y:.2f})" for nid in node_ids]

        self.combo_n1 = QComboBox()
        self.combo_n1.addItems(node_strs)
        form.addRow("Start Node:", self.combo_n1)

        self.combo_n2 = QComboBox()
        self.combo_n2.addItems(node_strs)
        if len(node_strs) > 1:
            self.combo_n2.setCurrentIndex(1)
        form.addRow("End Node:", self.combo_n2)

        self.combo_type = QComboBox()
        self.combo_type.addItems(["Auto-Detect", "Beam", "Column"])
        form.addRow("Member Type:", self.combo_type)

        # Catalog Presets
        self.combo_preset = QComboBox()
        self.combo_preset.addItem("Custom...")
        for k in self.catalog.keys():
            self.combo_preset.addItem(k)
        form.addRow("Section Catalog:", self.combo_preset)

        self.txt_sec_name = QLineEdit("K30/60")
        form.addRow("Section Name:", self.txt_sec_name)

        self.combo_shape = QComboBox()
        self.combo_shape.addItems([
            "Rectangular (Dikdörtgen)",
            "T-Beam (Tablalı Kiriş)",
            "Circular (Dairesel - Kolon & Kiriş)",
            "Triangular (Üçgen Kesit)",
            "Trapezoidal (Yamuk Kesit)"
        ])
        form.addRow("Shape:", self.combo_shape)

        self.lbl_b = QLabel("Width b / bw (mm):")
        self.spin_b = QDoubleSpinBox()
        self.spin_b.setRange(150.0, 2000.0)
        self.spin_b.setValue(300.0)
        self.spin_b.setSuffix(" mm")
        form.addRow(self.lbl_b, self.spin_b)

        self.lbl_h = QLabel("Depth h (mm):")
        self.spin_h = QDoubleSpinBox()
        self.spin_h.setRange(200.0, 3000.0)
        self.spin_h.setValue(600.0)
        self.spin_h.setSuffix(" mm")
        form.addRow(self.lbl_h, self.spin_h)

        self.lbl_bf = QLabel("Flange bf (mm):")
        self.spin_bf = QDoubleSpinBox()
        self.spin_bf.setRange(200.0, 3000.0)
        self.spin_bf.setValue(800.0)
        self.spin_bf.setSuffix(" mm")
        form.addRow(self.lbl_bf, self.spin_bf)

        self.lbl_hf = QLabel("Flange hf (mm):")
        self.spin_hf = QDoubleSpinBox()
        self.spin_hf.setRange(80.0, 400.0)
        self.spin_hf.setValue(120.0)
        self.spin_hf.setSuffix(" mm")
        form.addRow(self.lbl_hf, self.spin_hf)

        self.combo_concrete = QComboBox()
        self.combo_concrete.addItems(list(CONCRETE_CLASSES.keys()))
        self.combo_concrete.setCurrentText("C30/37")
        form.addRow("Concrete Class:", self.combo_concrete)

        self.combo_steel = QComboBox()
        self.combo_steel.addItems(list(STEEL_CLASSES.keys()))
        self.combo_steel.setCurrentText("B420C")
        form.addRow("Steel Class:", self.combo_steel)

        layout.addLayout(form)

        btn_layout = QHBoxLayout()
        btn_ok = QPushButton("Create Element")
        btn_ok.setStyleSheet("background-color: #10B981; color: white; padding: 6px; font-weight: bold;")
        btn_ok.clicked.connect(self._validate_and_accept)
        btn_cancel = QPushButton("Cancel")
        btn_cancel.clicked.connect(self.reject)

        btn_layout.addWidget(btn_ok)
        btn_layout.addWidget(btn_cancel)
        layout.addLayout(btn_layout)

        # Wire events
        self.combo_preset.currentTextChanged.connect(self._on_preset_selected)
        self.combo_shape.currentIndexChanged.connect(self._on_shape_changed)

        # Auto-update section name when dimensions change (unless user typed manually)
        self.spin_b.valueChanged.connect(self._auto_update_section_name)
        self.spin_h.valueChanged.connect(self._auto_update_section_name)
        self.combo_shape.currentIndexChanged.connect(self._auto_update_section_name)
        self.txt_sec_name.textEdited.connect(self._on_user_edited_name)

        if preselected_section:
            self._apply_section(preselected_section)
        else:
            self._on_shape_changed()

    def _on_user_edited_name(self):
        """Called only when the user physically types in the name field."""
        self._user_edited_name = True

    def _auto_update_section_name(self):
        """Auto-generate section name from dimensions unless user typed manually."""
        if self._user_edited_name:
            return
        b = int(self.spin_b.value())
        h = int(self.spin_h.value())
        idx = self.combo_shape.currentIndex()
        if idx == 2:  # Circular
            auto_name = f"D{b}"
        else:
            auto_name = f"K{b}/{h}"
        self.txt_sec_name.setText(auto_name)

    def _on_preset_selected(self, text: str):
        if text in self.catalog:
            self._user_edited_name = False  # Reset when selecting catalog preset
            self._apply_section(self.catalog[text])

    def _apply_section(self, sec: CrossSection):
        self._user_edited_name = False  # Reset when loading a section
        self.txt_sec_name.setText(sec.name)
        if sec.shape == "t_beam":
            self.combo_shape.setCurrentIndex(1)
            self.spin_bf.setValue(sec.b_f)
            self.spin_hf.setValue(sec.h_f)
        elif sec.shape == "circular":
            self.combo_shape.setCurrentIndex(2)
        elif sec.shape == "triangular":
            self.combo_shape.setCurrentIndex(3)
        elif sec.shape == "trapezoidal":
            self.combo_shape.setCurrentIndex(4)
        else:
            self.combo_shape.setCurrentIndex(0)
        self.spin_b.setValue(sec.b)
        self.spin_h.setValue(sec.h)
        self._on_shape_changed()

    def _on_shape_changed(self):
        idx = self.combo_shape.currentIndex()
        if idx == 1:  # T-Beam
            self.lbl_b.setText("Web bw (mm):")
            self.lbl_h.setVisible(True)
            self.spin_h.setVisible(True)
            self.lbl_bf.setVisible(True)
            self.spin_bf.setVisible(True)
            self.lbl_hf.setVisible(True)
            self.spin_hf.setVisible(True)
        elif idx == 2:  # Circular
            self.lbl_b.setText("Diameter D (mm):")
            self.lbl_h.setVisible(False)
            self.spin_h.setVisible(False)
            self.lbl_bf.setVisible(False)
            self.spin_bf.setVisible(False)
            self.lbl_hf.setVisible(False)
            self.spin_hf.setVisible(False)
        else:
            self.lbl_b.setText("Width b (mm):")
            self.lbl_h.setVisible(True)
            self.spin_h.setVisible(True)
            self.lbl_bf.setVisible(False)
            self.spin_bf.setVisible(False)
            self.lbl_hf.setVisible(False)
            self.spin_hf.setVisible(False)

    def _validate_and_accept(self):
        idx1 = self.combo_n1.currentIndex()
        idx2 = self.combo_n2.currentIndex()
        if idx1 == idx2:
            QMessageBox.warning(self, "Invalid Selection", "Start and End nodes must be different.")
            return
        self.accept()

    def get_element_data(self):
        node_ids = sorted(list(self.model.nodes.keys()))
        n1_id = node_ids[self.combo_n1.currentIndex()]
        n2_id = node_ids[self.combo_n2.currentIndex()]

        t = self.combo_type.currentText().lower()
        el_type = None if t == "auto-detect" else t

        idx = self.combo_shape.currentIndex()
        shape_map = {0: "rectangular", 1: "t_beam", 2: "circular", 3: "triangular", 4: "trapezoidal"}
        shape = shape_map.get(idx, "rectangular")
        h_val = self.spin_b.value() if shape == "circular" else self.spin_h.value()

        sec = CrossSection(
            name=self.txt_sec_name.text().strip() or f"{int(self.spin_b.value())}x{int(self.spin_h.value())}",
            b=self.spin_b.value(),
            h=h_val,
            shape=shape,
            b_f=self.spin_bf.value() if shape == "t_beam" else 0.0,
            h_f=self.spin_hf.value() if shape == "t_beam" else 0.0,
            d_prime=40.0
        )
        conc = get_concrete(self.combo_concrete.currentText())
        steel = get_steel(self.combo_steel.currentText())

        return n1_id, n2_id, sec, conc, steel, el_type



class AddSupportDialog(QDialog):
    """Dialog to assign boundary condition to a node."""

    def __init__(self, model: StructuralModel, parent: Optional[QWidget] = None, preselected_node_id: Optional[int] = None):
        super().__init__(parent)
        self.model = model
        self.setWindowTitle("Assign Support (Boundary Condition)")
        self.setFixedWidth(300)
        self.setStyleSheet("background-color: #2D3748; color: #FFFFFF;")

        layout = QVBoxLayout(self)
        form = QFormLayout()

        node_ids = sorted(list(self.model.nodes.keys()))
        node_strs = [f"Node {nid} ({self.model.nodes[nid].x:.2f}, {self.model.nodes[nid].y:.2f})" for nid in node_ids]

        self.combo_node = QComboBox()
        self.combo_node.addItems(node_strs)
        if preselected_node_id in node_ids:
            self.combo_node.setCurrentIndex(node_ids.index(preselected_node_id))
        form.addRow("Target Node:", self.combo_node)

        self.combo_support = QComboBox()
        self.combo_support.addItems(["Fixed (Ankastre)", "Pinned (Mafsallı)", "Roller (Kayıcı)"])
        form.addRow("Support Type:", self.combo_support)

        layout.addLayout(form)

        btn_layout = QHBoxLayout()
        btn_ok = QPushButton("Assign Support")
        btn_ok.setStyleSheet("background-color: #2563EB; color: white; padding: 6px; font-weight: bold;")
        btn_ok.clicked.connect(self.accept)
        btn_cancel = QPushButton("Cancel")
        btn_cancel.clicked.connect(self.reject)

        btn_layout.addWidget(btn_ok)
        btn_layout.addWidget(btn_cancel)
        layout.addLayout(btn_layout)

    def get_support_data(self) -> tuple[int, str]:
        node_ids = sorted(list(self.model.nodes.keys()))
        node_id = node_ids[self.combo_node.currentIndex()]
        txt = self.combo_support.currentText()
        if "Fixed" in txt:
            st = "fixed"
        elif "Pinned" in txt:
            st = "pinned"
        else:
            st = "roller"
        return node_id, st


class AddLoadDialog(QDialog):
    """
    Comprehensive Dialog to assign:
    1. Distributed Loads (Uniform, Triangular Artan/Azalan, Trapezoidal, Partial)
    2. Span Point Loads (Concentrated force along element span at arbitrary position x)
    3. Nodal Point Loads & Bending Moments (Fx, Fy, Mz)
    Supports load cases (G, Q, E, W, Total) per TS 500, TBDY 2018, and TS 498.
    """

    def __init__(self, model: StructuralModel, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.model = model
        self.setWindowTitle("Yük Tanımlama & Atama (Assign Loads)")
        self.setFixedWidth(460)
        self.setStyleSheet("background-color: #1F2937; color: #FFFFFF;")

        layout = QVBoxLayout(self)
        self.tabs = QTabWidget()
        self.tabs.setStyleSheet("""
            QTabWidget::pane { border: 1px solid #374151; background: #111827; }
            QTabBar::tab { background: #374151; color: #9CA3AF; padding: 6px 12px; font-weight: bold; }
            QTabBar::tab:selected { background: #111827; color: #38BDF8; border-bottom: 2px solid #38BDF8; }
        """)

        # -------------------------------------------------------------
        # Tab 1: Yayılı Yük (Distributed Load: Uniform, Triangular, Trapezoidal)
        # -------------------------------------------------------------
        tab_dist = QWidget()
        form_dist = QFormLayout(tab_dist)

        el_ids = sorted(list(self.model.elements.keys()))
        el_strs = [f"E{eid}: {self.model.elements[eid].section.name} (L={self.model.get_element_length(eid):.2f}m)" for eid in el_ids]
        self.combo_el_dist = QComboBox()
        self.combo_el_dist.addItems(el_strs)
        form_dist.addRow("Hedef Eleman (Member):", self.combo_el_dist)

        self.combo_case_dist = QComboBox()
        self.combo_case_dist.addItems([
            "G - Sabit / Ölü Yük (Dead Load)",
            "Q - Hareketli Yük (Live Load)",
            "E - Deprem Yükü (Earthquake / Lateral)",
            "W - Rüzgar Yükü (Wind)",
            "Total - Doğrudan Toplam (Unfactored)"
        ])
        form_dist.addRow("Yük Durumu (Load Case):", self.combo_case_dist)

        self.combo_shape_dist = QComboBox()
        self.combo_shape_dist.addItems([
            "Düzgün Yayılı (Uniform, q1 = q2)",
            "Üçgen Yayılı - Artan (0 → q)",
            "Üçgen Yayılı - Azalan (q → 0)",
            "Yamuk Yayılı (Trapezoidal, q1 → q2)",
            "Kısmi Yayılı (Partial Span)"
        ])
        form_dist.addRow("Yük Geometrisi (Shape):", self.combo_shape_dist)

        self.spin_q1 = QDoubleSpinBox()
        self.spin_q1.setRange(-1000.0, 1000.0)
        self.spin_q1.setValue(-25.0)
        self.spin_q1.setSuffix(" kN/m")
        form_dist.addRow("Yük Şiddeti q1 (Start):", self.spin_q1)

        self.spin_q2 = QDoubleSpinBox()
        self.spin_q2.setRange(-1000.0, 1000.0)
        self.spin_q2.setValue(-25.0)
        self.spin_q2.setSuffix(" kN/m")
        self.lbl_q2 = QLabel("Yük Şiddeti q2 (End):")
        form_dist.addRow(self.lbl_q2, self.spin_q2)

        self.lbl_x_start = QLabel("Başlangıç Konumu (x1/L):")
        self.spin_x_start = QDoubleSpinBox()
        self.spin_x_start.setRange(0.0, 1.0)
        self.spin_x_start.setSingleStep(0.05)
        self.spin_x_start.setValue(0.0)
        form_dist.addRow(self.lbl_x_start, self.spin_x_start)

        self.lbl_x_end = QLabel("Bitiş Konumu (x2/L):")
        self.spin_x_end = QDoubleSpinBox()
        self.spin_x_end.setRange(0.0, 1.0)
        self.spin_x_end.setSingleStep(0.05)
        self.spin_x_end.setValue(1.0)
        form_dist.addRow(self.lbl_x_end, self.spin_x_end)

        self.lbl_dist_info = QLabel("Negatif (-) değerler aşağı yönlü yerçekimi yüküdür.")
        self.lbl_dist_info.setStyleSheet("color: #38BDF8; font-size: 11px; background: #111827; padding: 6px; border-radius: 4px;")
        form_dist.addRow("", self.lbl_dist_info)

        self.tabs.addTab(tab_dist, "Yayılı Yük (q)")

        # -------------------------------------------------------------
        # Tab 2: Açıklık Tekil Yükü (Span Concentrated Load)
        # -------------------------------------------------------------
        tab_span = QWidget()
        form_span = QFormLayout(tab_span)

        self.combo_el_span = QComboBox()
        self.combo_el_span.addItems(el_strs)
        form_span.addRow("Hedef Eleman (Member):", self.combo_el_span)

        self.combo_case_span = QComboBox()
        self.combo_case_span.addItems([
            "G - Sabit / Ölü Yük (Dead Load)",
            "Q - Hareketli Yük (Live Load)",
            "E - Deprem Yükü (Earthquake / Lateral)",
            "W - Rüzgar Yükü (Wind)",
            "Total - Doğrudan Toplam (Unfactored)"
        ])
        form_span.addRow("Yük Durumu (Load Case):", self.combo_case_span)

        self.lbl_span_len = QLabel()
        self.lbl_span_len.setStyleSheet("color: #A78BFA; font-weight: bold;")
        form_span.addRow("Eleman Boyu (L):", self.lbl_span_len)

        self.spin_span_rel_x = QDoubleSpinBox()
        self.spin_span_rel_x.setRange(0.0, 1.0)
        self.spin_span_rel_x.setDecimals(3)
        self.spin_span_rel_x.setSingleStep(0.05)
        self.spin_span_rel_x.setValue(0.50)
        form_span.addRow("Bağıl Konum (x/L):", self.spin_span_rel_x)

        self.spin_span_m_x = QDoubleSpinBox()
        self.spin_span_m_x.setRange(0.0, 50.0)
        self.spin_span_m_x.setDecimals(2)
        self.spin_span_m_x.setSingleStep(0.25)
        self.spin_span_m_x.setSuffix(" m")
        form_span.addRow("Metrik Konum (x):", self.spin_span_m_x)

        self.spin_span_p = QDoubleSpinBox()
        self.spin_span_p.setRange(-2000.0, 2000.0)
        self.spin_span_p.setValue(-50.0)
        self.spin_span_p.setSuffix(" kN")
        form_span.addRow("Düşey Kuvvet (P):", self.spin_span_p)

        self.spin_span_px = QDoubleSpinBox()
        self.spin_span_px.setRange(-2000.0, 2000.0)
        self.spin_span_px.setValue(0.0)
        self.spin_span_px.setSuffix(" kN")
        form_span.addRow("Eksenel Kuvvet (Px):", self.spin_span_px)

        lbl_span_hint = QLabel("P < 0 aşağı yönlü yerçekimi kuvveti, Px eksenel kuvvettir.")
        lbl_span_hint.setStyleSheet("color: #9CA3AF; font-size: 10px;")
        form_span.addRow("", lbl_span_hint)

        self.tabs.addTab(tab_span, "Açıklık Tekil Yükü (P)")

        # -------------------------------------------------------------
        # Tab 3: Düğüm Yükü & Momenti (Nodal Point Load & Moment)
        # -------------------------------------------------------------
        tab_node = QWidget()
        form_node = QFormLayout(tab_node)

        node_ids = sorted(list(self.model.nodes.keys()))
        node_strs = [f"N{nid} ({self.model.nodes[nid].x:.2f}, {self.model.nodes[nid].y:.2f} m)" for nid in node_ids]
        self.combo_node = QComboBox()
        self.combo_node.addItems(node_strs)
        form_node.addRow("Hedef Düğüm (Node):", self.combo_node)

        self.combo_case_node = QComboBox()
        self.combo_case_node.addItems([
            "G - Sabit / Ölü Yük (Dead Load)",
            "Q - Hareketli Yük (Live Load)",
            "E - Deprem Yükü (Earthquake / Lateral)",
            "W - Rüzgar Yükü (Wind)",
            "Total - Doğrudan Toplam (Unfactored)"
        ])
        form_node.addRow("Yük Durumu (Load Case):", self.combo_case_node)

        self.spin_fx = QDoubleSpinBox()
        self.spin_fx.setRange(-2000.0, 2000.0)
        self.spin_fx.setValue(0.0)
        self.spin_fx.setSuffix(" kN")
        form_node.addRow("Yatay Kuvvet (Fx):", self.spin_fx)

        self.spin_fy = QDoubleSpinBox()
        self.spin_fy.setRange(-2000.0, 2000.0)
        self.spin_fy.setValue(-50.0)
        self.spin_fy.setSuffix(" kN")
        form_node.addRow("Düşey Kuvvet (Fy):", self.spin_fy)

        self.spin_mz = QDoubleSpinBox()
        self.spin_mz.setRange(-5000.0, 5000.0)
        self.spin_mz.setValue(0.0)
        self.spin_mz.setSuffix(" kNm")
        form_node.addRow("Düğüm Momenti (Mz):", self.spin_mz)

        lbl_node_hint = QLabel("Mz (+) saat yönünün tersi ↺, (-) saat yönü ↻.")
        lbl_node_hint.setStyleSheet("color: #9CA3AF; font-size: 10px;")
        form_node.addRow("", lbl_node_hint)

        self.tabs.addTab(tab_node, "Düğüm Yükü & Momenti")

        layout.addWidget(self.tabs)

        # Buttons
        btn_layout = QHBoxLayout()
        btn_ok = QPushButton("Yükü Uygula (Apply Load)")
        btn_ok.setStyleSheet("background-color: #EF4444; color: white; padding: 7px; font-weight: bold; border-radius: 4px;")
        btn_ok.clicked.connect(self.accept)
        btn_cancel = QPushButton("İptal")
        btn_cancel.setStyleSheet("background-color: #4B5563; color: white; padding: 7px; border-radius: 4px;")
        btn_cancel.clicked.connect(self.reject)

        btn_layout.addWidget(btn_ok)
        btn_layout.addWidget(btn_cancel)
        layout.addLayout(btn_layout)

        # Wire Events
        self.combo_shape_dist.currentIndexChanged.connect(self._on_dist_shape_changed)
        self.combo_el_dist.currentIndexChanged.connect(self._update_dist_info)
        self.spin_q1.valueChanged.connect(self._update_dist_info)
        self.spin_q2.valueChanged.connect(self._update_dist_info)
        self.spin_x_start.valueChanged.connect(self._update_dist_info)
        self.spin_x_end.valueChanged.connect(self._update_dist_info)

        self.combo_el_span.currentIndexChanged.connect(self._on_span_el_changed)
        self.spin_span_rel_x.valueChanged.connect(self._on_span_rel_changed)
        self.spin_span_m_x.valueChanged.connect(self._on_span_metric_changed)

        self._is_updating_span = False
        self._on_dist_shape_changed()
        self._on_span_el_changed()

    def _get_current_dist_el_id(self) -> int:
        el_ids = sorted(list(self.model.elements.keys()))
        if self.combo_el_dist.currentIndex() < len(el_ids):
            return el_ids[self.combo_el_dist.currentIndex()]
        return el_ids[0] if el_ids else 1

    def _get_current_span_el_id(self) -> int:
        el_ids = sorted(list(self.model.elements.keys()))
        if self.combo_el_span.currentIndex() < len(el_ids):
            return el_ids[self.combo_el_span.currentIndex()]
        return el_ids[0] if el_ids else 1

    def _on_dist_shape_changed(self):
        idx = self.combo_shape_dist.currentIndex()
        # 0: Uniform, 1: Tri-Inc, 2: Tri-Dec, 3: Trap, 4: Partial
        is_uniform = (idx == 0)
        is_tri_inc = (idx == 1)
        is_tri_dec = (idx == 2)
        is_trap = (idx == 3)
        is_partial = (idx == 4)

        self.lbl_q2.setVisible(is_tri_inc or is_tri_dec or is_trap)
        self.spin_q2.setVisible(is_tri_inc or is_tri_dec or is_trap)
        self.lbl_x_start.setVisible(is_partial)
        self.spin_x_start.setVisible(is_partial)
        self.lbl_x_end.setVisible(is_partial)
        self.spin_x_end.setVisible(is_partial)

        if is_tri_inc:
            self.spin_q1.setValue(0.0)
            self.lbl_q2.setText("Tepe Şiddeti q2 (End):")
        elif is_tri_dec:
            self.lbl_q2.setText("Bitiş Şiddeti q2 (End):")
            self.spin_q2.setValue(0.0)
        elif is_trap:
            self.lbl_q2.setText("Bitiş Şiddeti q2 (End):")

        if not is_partial:
            self.spin_x_start.setValue(0.0)
            self.spin_x_end.setValue(1.0)

        self._update_dist_info()

    def _update_dist_info(self):
        el_id = self._get_current_dist_el_id()
        length = self.model.get_element_length(el_id)
        q1 = self.spin_q1.value()
        q2 = self.spin_q2.value()
        idx = self.combo_shape_dist.currentIndex()

        if idx == 0:
            self.lbl_dist_info.setText(f"Düzgün Yayılı: L = {length:.2f} m boyunca q = {q1:.1f} kN/m")
        elif idx == 1:
            self.lbl_dist_info.setText(f"Üçgen Artan: x=0 (0 kN/m) → x={length:.2f}m ({q2:.1f} kN/m)")
        elif idx == 2:
            self.lbl_dist_info.setText(f"Üçgen Azalan: x=0 ({q1:.1f} kN/m) → x={length:.2f}m (0 kN/m)")
        elif idx == 3:
            self.lbl_dist_info.setText(f"Yamuk: x=0 ({q1:.1f} kN/m) → x={length:.2f}m ({q2:.1f} kN/m)")
        else:
            x1_m = self.spin_x_start.value() * length
            x2_m = self.spin_x_end.value() * length
            self.lbl_dist_info.setText(f"Kısmi Yayılı: x={x1_m:.2f}m ile x={x2_m:.2f}m arasında q={q1:.1f} kN/m")

    def _on_span_el_changed(self):
        el_id = self._get_current_span_el_id()
        length = self.model.get_element_length(el_id)
        self.lbl_span_len.setText(f"{length:.2f} m")
        self.spin_span_m_x.setMaximum(length)
        if not self._is_updating_span:
            self._is_updating_span = True
            self.spin_span_m_x.setValue(self.spin_span_rel_x.value() * length)
            self._is_updating_span = False

    def _on_span_rel_changed(self, val: float):
        if self._is_updating_span:
            return
        self._is_updating_span = True
        el_id = self._get_current_span_el_id()
        length = self.model.get_element_length(el_id)
        self.spin_span_m_x.setValue(val * length)
        self._is_updating_span = False

    def _on_span_metric_changed(self, val: float):
        if self._is_updating_span:
            return
        self._is_updating_span = True
        el_id = self._get_current_span_el_id()
        length = max(1e-4, self.model.get_element_length(el_id))
        self.spin_span_rel_x.setValue(min(1.0, val / length))
        self._is_updating_span = False

    def get_load_mode(self) -> str:
        idx = self.tabs.currentIndex()
        if idx == 0:
            return "distributed"
        elif idx == 1:
            return "element_point"
        return "node_point"

    def is_distributed(self) -> bool:
        return self.tabs.currentIndex() == 0

    def get_distributed_data(self) -> tuple[int, float, float, float, float, str, str]:
        el_id = self._get_current_dist_el_id()
        idx = self.combo_shape_dist.currentIndex()
        case_txt = self.combo_case_dist.currentText().split(" ")[0]

        if idx == 0:
            return el_id, self.spin_q1.value(), self.spin_q1.value(), 0.0, 1.0, "uniform", case_txt
        elif idx == 1:
            return el_id, 0.0, self.spin_q2.value(), 0.0, 1.0, "triangular", case_txt
        elif idx == 2:
            return el_id, self.spin_q1.value(), 0.0, 0.0, 1.0, "triangular", case_txt
        elif idx == 3:
            return el_id, self.spin_q1.value(), self.spin_q2.value(), 0.0, 1.0, "trapezoidal", case_txt
        else:
            return el_id, self.spin_q1.value(), self.spin_q1.value(), self.spin_x_start.value(), self.spin_x_end.value(), "partial", case_txt

    def get_element_point_data(self) -> tuple[int, float, float, float, str]:
        el_id = self._get_current_span_el_id()
        case_txt = self.combo_case_span.currentText().split(" ")[0]
        return (
            el_id,
            self.spin_span_rel_x.value(),
            self.spin_span_p.value(),
            self.spin_span_px.value(),
            case_txt
        )

    def get_point_data(self) -> tuple[int, float, float, float, str]:
        node_ids = sorted(list(self.model.nodes.keys()))
        node_id = node_ids[self.combo_node.currentIndex()] if self.combo_node.currentIndex() < len(node_ids) else 1
        case_txt = self.combo_case_node.currentText().split(" ")[0]
        return (
            node_id,
            self.spin_fx.value(),
            self.spin_fy.value(),
            self.spin_mz.value(),
            case_txt
        )


class SettingsDialog(QDialog):
    """Application Settings Dialog (NVIDIA API Key & Defaults)."""

    def __init__(self, current_api_key: str, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setWindowTitle("Settings & NVIDIA API Key")
        self.setFixedWidth(440)
        self.setStyleSheet("background-color: #2D3748; color: #FFFFFF;")

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.txt_key = QLineEdit(current_api_key)
        self.txt_key.setEchoMode(QLineEdit.EchoMode.PasswordEchoOnEdit)
        form.addRow("NVIDIA API Key:", self.txt_key)

        lbl_info = QLabel("The API key is stored locally for this session.")
        lbl_info.setStyleSheet("color: #9CA3AF; font-size: 10px;")
        form.addRow("", lbl_info)

        layout.addLayout(form)

        btn_layout = QHBoxLayout()
        btn_save = QPushButton("Save")
        btn_save.setStyleSheet("background-color: #10B981; color: white; padding: 6px; font-weight: bold;")
        btn_save.clicked.connect(self.accept)
        btn_cancel = QPushButton("Cancel")
        btn_cancel.clicked.connect(self.reject)

        btn_layout.addWidget(btn_save)
        btn_layout.addWidget(btn_cancel)
        layout.addLayout(btn_layout)

    def get_api_key(self) -> str:
        return self.txt_key.text().strip()


class MultiSectionBeamDialog(QDialog):
    """
    Dialog to configure multiple cross-sections along a beam span:
    - Left Support Section (Sol Mesnet)
    - Midspan Section (Açıklık)
    - Right Support Section (Sağ Mesnet)
    - Zone length proportions (Sol, Açıklık, Sağ)
    """

    def __init__(self, current_element=None, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setWindowTitle("Configure Multi-Section Beam (Çoklu Kesit Kiriş)")
        self.setFixedWidth(520)
        self.setStyleSheet("""
            background-color: #1F2937;
            color: #FFFFFF;
        """)

        self.catalog = get_standard_sections_catalog()
        self.revert_to_single = False
        self.element = current_element

        main_layout = QVBoxLayout(self)

        # 1. Preset Selector
        grp_preset = QGroupBox("📋 Ready-to-Use Engineering Presets")
        grp_preset.setStyleSheet("QGroupBox { font-weight: bold; color: #60A5FA; border: 1px solid #374151; margin-top: 6px; padding-top: 10px; }")
        preset_layout = QVBoxLayout(grp_preset)
        self.combo_preset = QComboBox()
        self.combo_preset.setStyleSheet("background-color: #374151; color: white; padding: 4px;")
        self.combo_preset.addItems([
            "-- Select a Preset --",
            "Tablalı Kiriş (Sol: K30/60, Açıklık: T-K30/60 [bf=1000], Sağ: K30/60)",
            "Guseli Kiriş (Sol: K30/70, Açıklık: K30/50, Sağ: K30/70)",
            "Değişken / Kademeli (Sol: K30/70, Açıklık: K30/60, Sağ: K30/50)",
        ])
        self.combo_preset.currentIndexChanged.connect(self._on_preset_changed)
        preset_layout.addWidget(self.combo_preset)
        main_layout.addWidget(grp_preset)

        # 2. Left Support Section
        grp_left = QGroupBox("⬅️ Sol Mesnet Kesiti (Left Support)")
        grp_left.setStyleSheet("QGroupBox { font-weight: bold; color: #10B981; border: 1px solid #374151; margin-top: 6px; padding-top: 10px; }")
        form_left = QFormLayout(grp_left)

        self.combo_left_catalog = QComboBox()
        self.combo_left_catalog.setStyleSheet("background-color: #374151; color: white; padding: 3px;")
        self.combo_left_catalog.addItem("Custom...")
        for k in self.catalog.keys():
            self.combo_left_catalog.addItem(k)
        form_left.addRow("Preset:", self.combo_left_catalog)

        row_left_dim = QHBoxLayout()
        self.spin_b_left = QDoubleSpinBox()
        self.spin_b_left.setRange(150.0, 2000.0)
        self.spin_b_left.setValue(300.0)
        self.spin_b_left.setSuffix(" mm")
        self.spin_b_left.setStyleSheet("background-color: #374151; color: white;")
        row_left_dim.addWidget(QLabel("b:"))
        row_left_dim.addWidget(self.spin_b_left)

        self.spin_h_left = QDoubleSpinBox()
        self.spin_h_left.setRange(150.0, 3000.0)
        self.spin_h_left.setValue(600.0)
        self.spin_h_left.setSuffix(" mm")
        self.spin_h_left.setStyleSheet("background-color: #374151; color: white;")
        row_left_dim.addWidget(QLabel("h:"))
        row_left_dim.addWidget(self.spin_h_left)
        form_left.addRow("Boyutlar:", row_left_dim)

        main_layout.addWidget(grp_left)

        # 3. Midspan Section
        grp_mid = QGroupBox("↔️ Açıklık Kesiti (Midspan)")
        grp_mid.setStyleSheet("QGroupBox { font-weight: bold; color: #F59E0B; border: 1px solid #374151; margin-top: 6px; padding-top: 10px; }")
        form_mid = QFormLayout(grp_mid)

        self.combo_mid_catalog = QComboBox()
        self.combo_mid_catalog.setStyleSheet("background-color: #374151; color: white; padding: 3px;")
        self.combo_mid_catalog.addItem("Custom...")
        for k in self.catalog.keys():
            self.combo_mid_catalog.addItem(k)
        form_mid.addRow("Preset:", self.combo_mid_catalog)

        self.combo_mid_shape = QComboBox()
        self.combo_mid_shape.setStyleSheet("background-color: #374151; color: white; padding: 3px;")
        self.combo_mid_shape.addItems(["Rectangular", "T-Beam (Tablalı)"])
        form_mid.addRow("Kesit Tipi:", self.combo_mid_shape)

        row_mid_dim = QHBoxLayout()
        self.spin_b_mid = QDoubleSpinBox()
        self.spin_b_mid.setRange(150.0, 2000.0)
        self.spin_b_mid.setValue(300.0)
        self.spin_b_mid.setSuffix(" mm")
        self.spin_b_mid.setStyleSheet("background-color: #374151; color: white;")
        row_mid_dim.addWidget(QLabel("bw:"))
        row_mid_dim.addWidget(self.spin_b_mid)

        self.spin_h_mid = QDoubleSpinBox()
        self.spin_h_mid.setRange(150.0, 3000.0)
        self.spin_h_mid.setValue(600.0)
        self.spin_h_mid.setSuffix(" mm")
        self.spin_h_mid.setStyleSheet("background-color: #374151; color: white;")
        row_mid_dim.addWidget(QLabel("h:"))
        row_mid_dim.addWidget(self.spin_h_mid)
        form_mid.addRow("Gövde:", row_mid_dim)

        self.row_flange = QHBoxLayout()
        self.spin_bf_mid = QDoubleSpinBox()
        self.spin_bf_mid.setRange(200.0, 3000.0)
        self.spin_bf_mid.setValue(1000.0)
        self.spin_bf_mid.setSuffix(" mm")
        self.spin_bf_mid.setStyleSheet("background-color: #374151; color: white;")
        self.row_flange.addWidget(QLabel("bf:"))
        self.row_flange.addWidget(self.spin_bf_mid)

        self.spin_hf_mid = QDoubleSpinBox()
        self.spin_hf_mid.setRange(80.0, 400.0)
        self.spin_hf_mid.setValue(150.0)
        self.spin_hf_mid.setSuffix(" mm")
        self.spin_hf_mid.setStyleSheet("background-color: #374151; color: white;")
        self.row_flange.addWidget(QLabel("hf:"))
        self.row_flange.addWidget(self.spin_hf_mid)
        self.lbl_flange_title = QLabel("Tabla:")
        form_mid.addRow(self.lbl_flange_title, self.row_flange)

        main_layout.addWidget(grp_mid)

        # 4. Right Support Section
        grp_right = QGroupBox("➡️ Sağ Mesnet Kesiti (Right Support)")
        grp_right.setStyleSheet("QGroupBox { font-weight: bold; color: #10B981; border: 1px solid #374151; margin-top: 6px; padding-top: 10px; }")
        form_right = QFormLayout(grp_right)

        self.combo_right_catalog = QComboBox()
        self.combo_right_catalog.setStyleSheet("background-color: #374151; color: white; padding: 3px;")
        self.combo_right_catalog.addItem("Custom...")
        for k in self.catalog.keys():
            self.combo_right_catalog.addItem(k)
        form_right.addRow("Preset:", self.combo_right_catalog)

        row_right_dim = QHBoxLayout()
        self.spin_b_right = QDoubleSpinBox()
        self.spin_b_right.setRange(150.0, 2000.0)
        self.spin_b_right.setValue(300.0)
        self.spin_b_right.setSuffix(" mm")
        self.spin_b_right.setStyleSheet("background-color: #374151; color: white;")
        row_right_dim.addWidget(QLabel("b:"))
        row_right_dim.addWidget(self.spin_b_right)

        self.spin_h_right = QDoubleSpinBox()
        self.spin_h_right.setRange(150.0, 3000.0)
        self.spin_h_right.setValue(600.0)
        self.spin_h_right.setSuffix(" mm")
        self.spin_h_right.setStyleSheet("background-color: #374151; color: white;")
        row_right_dim.addWidget(QLabel("h:"))
        row_right_dim.addWidget(self.spin_h_right)
        form_right.addRow("Boyutlar:", row_right_dim)

        main_layout.addWidget(grp_right)

        # 5. Zone Ratios
        grp_zones = QGroupBox("📏 Bölge Boyu Oranları (L1 + L2 + L3 = %100)")
        grp_zones.setStyleSheet("QGroupBox { font-weight: bold; color: #A78BFA; border: 1px solid #374151; margin-top: 6px; padding-top: 10px; }")
        row_zones = QHBoxLayout(grp_zones)

        row_zones.addWidget(QLabel("Sol Mesnet:"))
        self.spin_r1 = QSpinBox()
        self.spin_r1.setRange(5, 50)
        self.spin_r1.setValue(20)
        self.spin_r1.setSuffix(" %")
        self.spin_r1.setStyleSheet("background-color: #374151; color: white;")
        row_zones.addWidget(self.spin_r1)

        row_zones.addWidget(QLabel("Açıklık:"))
        self.spin_r2 = QSpinBox()
        self.spin_r2.setRange(20, 90)
        self.spin_r2.setValue(60)
        self.spin_r2.setSuffix(" %")
        self.spin_r2.setStyleSheet("background-color: #374151; color: white;")
        row_zones.addWidget(self.spin_r2)

        row_zones.addWidget(QLabel("Sağ Mesnet:"))
        self.spin_r3 = QSpinBox()
        self.spin_r3.setRange(5, 50)
        self.spin_r3.setValue(20)
        self.spin_r3.setSuffix(" %")
        self.spin_r3.setStyleSheet("background-color: #374151; color: white;")
        row_zones.addWidget(self.spin_r3)

        main_layout.addWidget(grp_zones)

        # Summary badge
        self.lbl_preview = QLabel()
        self.lbl_preview.setStyleSheet("""
            background-color: #111827;
            padding: 8px;
            border-radius: 4px;
            color: #38BDF8;
            font-size: 11px;
            font-weight: bold;
        """)
        main_layout.addWidget(self.lbl_preview)

        # Buttons
        btn_layout = QHBoxLayout()

        btn_revert = QPushButton("Revert to Uniform Section")
        btn_revert.setStyleSheet("background-color: #D97706; color: white; padding: 6px; font-weight: bold;")
        btn_revert.clicked.connect(self._on_revert_clicked)
        btn_layout.addWidget(btn_revert)

        btn_layout.addStretch()

        btn_ok = QPushButton("Apply Multi-Section")
        btn_ok.setStyleSheet("background-color: #10B981; color: white; padding: 6px 14px; font-weight: bold;")
        btn_ok.clicked.connect(self.accept)
        btn_layout.addWidget(btn_ok)

        btn_cancel = QPushButton("Cancel")
        btn_cancel.clicked.connect(self.reject)
        btn_layout.addWidget(btn_cancel)

        main_layout.addLayout(btn_layout)

        # Wiring
        self.combo_left_catalog.currentTextChanged.connect(self._on_left_catalog_changed)
        self.combo_mid_catalog.currentTextChanged.connect(self._on_mid_catalog_changed)
        self.combo_right_catalog.currentTextChanged.connect(self._on_right_catalog_changed)
        self.combo_mid_shape.currentIndexChanged.connect(self._on_mid_shape_changed)

        for s in [self.spin_b_left, self.spin_h_left, self.spin_b_mid, self.spin_h_mid,
                  self.spin_bf_mid, self.spin_hf_mid, self.spin_b_right, self.spin_h_right,
                  self.spin_r1, self.spin_r2, self.spin_r3]:
            s.valueChanged.connect(self._update_preview)

        # Load initial values from element if present
        if self.element and getattr(self.element, "is_multi_section", False):
            self._load_from_element(self.element)
        else:
            self.combo_preset.setCurrentIndex(1)  # Tablalı Kiriş preset
            self._on_preset_changed(1)

        self._update_preview()

    def _on_preset_changed(self, idx: int):
        if idx == 1:  # Tablalı Kiriş (Sol: K30/60, Açıklık: T-K30/60, Sağ: K30/60)
            self.spin_b_left.setValue(300.0)
            self.spin_h_left.setValue(600.0)
            self.combo_mid_shape.setCurrentIndex(1)
            self.spin_b_mid.setValue(300.0)
            self.spin_h_mid.setValue(600.0)
            self.spin_bf_mid.setValue(1000.0)
            self.spin_hf_mid.setValue(150.0)
            self.spin_b_right.setValue(300.0)
            self.spin_h_right.setValue(600.0)
            self.spin_r1.setValue(20)
            self.spin_r2.setValue(60)
            self.spin_r3.setValue(20)
        elif idx == 2:  # Guseli Kiriş (Sol: K30/70, Açıklık: K30/50, Sağ: K30/70)
            self.spin_b_left.setValue(300.0)
            self.spin_h_left.setValue(700.0)
            self.combo_mid_shape.setCurrentIndex(0)
            self.spin_b_mid.setValue(300.0)
            self.spin_h_mid.setValue(500.0)
            self.spin_b_right.setValue(300.0)
            self.spin_h_right.setValue(700.0)
            self.spin_r1.setValue(20)
            self.spin_r2.setValue(60)
            self.spin_r3.setValue(20)
        elif idx == 3:  # Değişken / Kademeli (Sol: K30/70, Açıklık: K30/60, Sağ: K30/50)
            self.spin_b_left.setValue(300.0)
            self.spin_h_left.setValue(700.0)
            self.combo_mid_shape.setCurrentIndex(0)
            self.spin_b_mid.setValue(300.0)
            self.spin_h_mid.setValue(600.0)
            self.spin_b_right.setValue(300.0)
            self.spin_h_right.setValue(500.0)
            self.spin_r1.setValue(25)
            self.spin_r2.setValue(50)
            self.spin_r3.setValue(25)
        self._on_mid_shape_changed()
        self._update_preview()

    def _on_left_catalog_changed(self, text: str):
        if text in self.catalog:
            sec = self.catalog[text]
            self.spin_b_left.setValue(sec.b)
            self.spin_h_left.setValue(sec.h)
            self._update_preview()

    def _on_mid_catalog_changed(self, text: str):
        if text in self.catalog:
            sec = self.catalog[text]
            self.spin_b_mid.setValue(sec.b)
            self.spin_h_mid.setValue(sec.h)
            if sec.shape == "t_beam":
                self.combo_mid_shape.setCurrentIndex(1)
                self.spin_bf_mid.setValue(sec.b_f)
                self.spin_hf_mid.setValue(sec.h_f)
            else:
                self.combo_mid_shape.setCurrentIndex(0)
            self._on_mid_shape_changed()
            self._update_preview()

    def _on_right_catalog_changed(self, text: str):
        if text in self.catalog:
            sec = self.catalog[text]
            self.spin_b_right.setValue(sec.b)
            self.spin_h_right.setValue(sec.h)
            self._update_preview()

    def _on_mid_shape_changed(self):
        is_t = (self.combo_mid_shape.currentIndex() == 1)
        self.lbl_flange_title.setVisible(is_t)
        for i in range(self.row_flange.count()):
            w = self.row_flange.itemAt(i).widget()
            if w:
                w.setVisible(is_t)

    def _update_preview(self):
        r1 = self.spin_r1.value()
        r2 = self.spin_r2.value()
        r3 = self.spin_r3.value()

        b1, h1 = int(self.spin_b_left.value()), int(self.spin_h_left.value())
        b2, h2 = int(self.spin_b_mid.value()), int(self.spin_h_mid.value())
        b3, h3 = int(self.spin_b_right.value()), int(self.spin_h_right.value())

        mid_str = f"T-{b2}/{h2} (bf={int(self.spin_bf_mid.value())})" if self.combo_mid_shape.currentIndex() == 1 else f"K{b2}/{h2}"
        txt = (
            f"Beam Configuration Preview:\n"
            f"[ Sol: K{b1}/{h1} (%{r1}) ] ──── [ Açıklık: {mid_str} (%{r2}) ] ──── [ Sağ: K{b3}/{h3} (%{r3}) ]"
        )
        self.lbl_preview.setText(txt)

    def _on_revert_clicked(self):
        self.revert_to_single = True
        self.accept()

    def _load_from_element(self, el):
        sl = el.get_left_section()
        sm = el.get_mid_section()
        sr = el.get_right_section()
        r1, r2, r3 = el.zone_ratios

        self.spin_b_left.setValue(sl.b)
        self.spin_h_left.setValue(sl.h)

        self.spin_b_mid.setValue(sm.b)
        self.spin_h_mid.setValue(sm.h)
        if sm.shape == "t_beam":
            self.combo_mid_shape.setCurrentIndex(1)
            self.spin_bf_mid.setValue(sm.b_f)
            self.spin_hf_mid.setValue(sm.h_f)
        else:
            self.combo_mid_shape.setCurrentIndex(0)

        self.spin_b_right.setValue(sr.b)
        self.spin_h_right.setValue(sr.h)

        self.spin_r1.setValue(int(r1 * 100))
        self.spin_r2.setValue(int(r2 * 100))
        self.spin_r3.setValue(int(r3 * 100))
        self._on_mid_shape_changed()

    def get_configuration(self) -> Tuple[CrossSection, CrossSection, CrossSection, Tuple[float, float, float]]:
        """Returns (sec_left, sec_mid, sec_right, (r1, r2, r3))."""
        bl, hl = self.spin_b_left.value(), self.spin_h_left.value()
        bm, hm = self.spin_b_mid.value(), self.spin_h_mid.value()
        br, hr = self.spin_b_right.value(), self.spin_h_right.value()

        sec_left = CrossSection(
            name=f"K{int(bl)}/{int(hl)}",
            b=bl,
            h=hl,
            shape="rectangular"
        )

        is_t = (self.combo_mid_shape.currentIndex() == 1)
        if is_t:
            bfm, hfm = self.spin_bf_mid.value(), self.spin_hf_mid.value()
            sec_mid = CrossSection(
                name=f"T-K{int(bm)}/{int(hm)}",
                b=bm,
                h=hm,
                shape="t_beam",
                b_f=bfm,
                h_f=hfm
            )
        else:
            sec_mid = CrossSection(
                name=f"K{int(bm)}/{int(hm)}",
                b=bm,
                h=hm,
                shape="rectangular"
            )

        sec_right = CrossSection(
            name=f"K{int(br)}/{int(hr)}",
            b=br,
            h=hr,
            shape="rectangular"
        )

        tot = self.spin_r1.value() + self.spin_r2.value() + self.spin_r3.value()
        if tot > 0:
            r1 = self.spin_r1.value() / tot
            r2 = self.spin_r2.value() / tot
            r3 = self.spin_r3.value() / tot
        else:
            r1, r2, r3 = 0.2, 0.6, 0.2

        return sec_left, sec_mid, sec_right, (r1, r2, r3)


class TaperedMemberDialog(QDialog):
    """
    Dialog to configure linearly tapered (haunched) members with slope +kx or -kx,
    or double-haunched members.
    Supports cantilevers, roof rafters, bridge girders, and corbels.
    """

    def __init__(self, element: Element, parent: Optional[QWidget] = None, length_m: Optional[float] = None):
        super().__init__(parent)
        self.element = element
        self.revert_to_uniform = False
        self.setWindowTitle(f"Configure Tapered / Slope (kx) Member - E{element.id}")
        self.setFixedWidth(460)
        self.setStyleSheet("background-color: #2D3748; color: #FFFFFF;")

        layout = QVBoxLayout(self)

        # Header info
        L = length_m if length_m is not None else (getattr(element, "length", None) or 5.0)
        self.member_length = L
        lbl_info = QLabel(
            f"<b>Member E{element.id}</b> | Length L = {L:.3f} m ({L*1000:.0f} mm)\n"
            f"Base Section: <b>{element.section.name}</b> ({element.section.b:.0f}x{element.section.h:.0f} mm)"
        )
        lbl_info.setStyleSheet("background-color: #1F2937; padding: 10px; border-radius: 6px; color: #93C5FD;")
        layout.addWidget(lbl_info)

        # Presets Group
        grp_preset = QGroupBox("Taper Presets (Hazır Şablonlar)")
        grp_preset.setStyleSheet("QGroupBox { font-weight: bold; color: #E5E7EB; margin-top: 6px; }")
        preset_layout = QVBoxLayout(grp_preset)
        self.combo_preset = QComboBox()
        self.combo_preset.addItems([
            "Custom Taper (Özel Değişken Eğim)",
            "Konsol / Braket (Yamuk: -kx azalan, 700 → 300 mm, Sadece Altı Kamalı)",
            "Çatı Kirişi (Ters Yamuk: +kx artan, 300 → 700 mm, Sadece Üstü Kamalı)",
            "Genişleyen Kiriş (Yamuk: +kx artan, 300 → 700 mm, Sadece Altı Kamalı)",
            "Çift Eğimli Guse (Double Haunch: 700 → 450 → 700 mm)",
            "Simetrik Çatı Makası (Roof Haunch: 400 → 800 → 400 mm)",
        ])
        preset_layout.addWidget(self.combo_preset)
        layout.addWidget(grp_preset)

        # Dimensions Form
        grp_dim = QGroupBox("Taper Profile Parameters (Geometri & Eğim)")
        grp_dim.setStyleSheet("QGroupBox { font-weight: bold; color: #E5E7EB; margin-top: 6px; }")
        form = QFormLayout(grp_dim)

        self.combo_taper_type = QComboBox()
        self.combo_taper_type.addItems([
            "Linear (Tek Yönlü Doğrusal / Yamuk: h1 → h2)",
            "Double Haunch (Çift Yönlü Guse: h1 → hmid → h2)"
        ])
        form.addRow("Taper Type:", self.combo_taper_type)

        self.spin_b = QDoubleSpinBox()
        self.spin_b.setRange(150.0, 2500.0)
        self.spin_b.setValue(element.section.b)
        self.spin_b.setSuffix(" mm")
        form.addRow("Width b (Genişlik):", self.spin_b)

        self.spin_h_start = QDoubleSpinBox()
        self.spin_h_start.setRange(150.0, 3500.0)
        self.spin_h_start.setValue(element.h_start if element.is_tapered else element.section.h)
        self.spin_h_start.setSuffix(" mm")
        form.addRow("Start Depth h1 (Başlangıç):", self.spin_h_start)

        self.lbl_h_mid = QLabel("Mid Depth h_mid (Orta):")
        self.spin_h_mid = QDoubleSpinBox()
        self.spin_h_mid.setRange(150.0, 3500.0)
        self.spin_h_mid.setValue(element.h_mid if (element.is_tapered and element.h_mid) else element.section.h * 0.75)
        self.spin_h_mid.setSuffix(" mm")
        form.addRow(self.lbl_h_mid, self.spin_h_mid)

        self.spin_h_end = QDoubleSpinBox()
        self.spin_h_end.setRange(150.0, 3500.0)
        self.spin_h_end.setValue(element.h_end if element.is_tapered else element.section.h)
        self.spin_h_end.setSuffix(" mm")
        form.addRow("End Depth h2 (Bitiş):", self.spin_h_end)

        self.combo_alignment = QComboBox()
        self.combo_alignment.addItems([
            "Bottom Haunch (Üst Düz / Döşeme Hizalı - Sadece Altı Kamalı Yamuk Kiriş)",
            "Symmetric (Simetrik / Eksenel Eğim - Çift Yönlü Yamuk)",
            "Top Haunch (Alt Düz - Sadece Üstü Kamalı Ters Yamuk Kiriş / Çatı)"
        ])
        form.addRow("Haunch Alignment:", self.combo_alignment)

        layout.addWidget(grp_dim)

        # Real-time Mathematical Slope & Preview Box
        self.lbl_formula = QLabel()
        self.lbl_formula.setStyleSheet(
            "background-color: #111827; border: 1px solid #374151; padding: 10px; "
            "border-radius: 6px; color: #34D399; font-family: monospace; font-size: 11px;"
        )
        layout.addWidget(self.lbl_formula)

        # Buttons
        btn_layout = QHBoxLayout()

        btn_uniform = QPushButton("↺ Revert to Uniform")
        btn_uniform.setStyleSheet("background-color: #4B5563; color: white; padding: 6px; font-weight: bold;")
        btn_uniform.clicked.connect(self._on_revert_clicked)
        btn_layout.addWidget(btn_uniform)

        btn_layout.addStretch()

        btn_ok = QPushButton("Apply Taper (kx)")
        btn_ok.setStyleSheet("background-color: #10B981; color: white; padding: 6px 16px; font-weight: bold;")
        btn_ok.clicked.connect(self.accept)
        btn_cancel = QPushButton("Cancel")
        btn_cancel.clicked.connect(self.reject)

        btn_layout.addWidget(btn_ok)
        btn_layout.addWidget(btn_cancel)
        layout.addLayout(btn_layout)

        # Wire events
        self.combo_preset.currentIndexChanged.connect(self._on_preset_selected)
        self.combo_taper_type.currentIndexChanged.connect(self._on_type_changed)
        self.spin_b.valueChanged.connect(self._update_formula)
        self.spin_h_start.valueChanged.connect(self._update_formula)
        self.spin_h_mid.valueChanged.connect(self._update_formula)
        self.spin_h_end.valueChanged.connect(self._update_formula)
        self.combo_alignment.currentIndexChanged.connect(self._update_formula)

        # Initial populate
        if element.is_tapered:
            self._load_from_element()
        else:
            self.combo_taper_type.setCurrentIndex(0)
            self._on_type_changed()
            self._update_formula()

    def _load_from_element(self):
        el = self.element
        self.spin_b.setValue(el.b_start if el.b_start else el.section.b)
        self.spin_h_start.setValue(el.h_start)
        self.spin_h_end.setValue(el.h_end)
        if el.taper_type == "double_haunch":
            self.combo_taper_type.setCurrentIndex(1)
            if el.h_mid:
                self.spin_h_mid.setValue(el.h_mid)
        else:
            self.combo_taper_type.setCurrentIndex(0)

        align_idx = 0
        if el.taper_alignment == "symmetric":
            align_idx = 1
        elif el.taper_alignment == "top_haunch":
            align_idx = 2
        self.combo_alignment.setCurrentIndex(align_idx)

        self._on_type_changed()
        self._update_formula()

    def _on_type_changed(self):
        is_double = (self.combo_taper_type.currentIndex() == 1)
        self.lbl_h_mid.setVisible(is_double)
        self.spin_h_mid.setVisible(is_double)
        self._update_formula()

    def _on_preset_selected(self, idx: int):
        if idx == 1:  # Konsol / Braket (Yamuk: -kx azalan, 700 -> 300, Sadece Altı Kamalı)
            self.combo_taper_type.setCurrentIndex(0)
            self.spin_h_start.setValue(700.0)
            self.spin_h_end.setValue(300.0)
            self.combo_alignment.setCurrentIndex(0)  # bottom_haunch
        elif idx == 2:  # Çatı Kirişi (Ters Yamuk: +kx artan, 300 -> 700, Sadece Üstü Kamalı)
            self.combo_taper_type.setCurrentIndex(0)
            self.spin_h_start.setValue(300.0)
            self.spin_h_end.setValue(700.0)
            self.combo_alignment.setCurrentIndex(2)  # top_haunch
        elif idx == 3:  # Genişleyen Kiriş (Yamuk: +kx artan, 300 -> 700, Sadece Altı Kamalı)
            self.combo_taper_type.setCurrentIndex(0)
            self.spin_h_start.setValue(300.0)
            self.spin_h_end.setValue(700.0)
            self.combo_alignment.setCurrentIndex(0)  # bottom_haunch
        elif idx == 4:  # Çift Eğimli Guse (700 -> 450 -> 700)
            self.combo_taper_type.setCurrentIndex(1)
            self.spin_h_start.setValue(700.0)
            self.spin_h_mid.setValue(450.0)
            self.spin_h_end.setValue(700.0)
            self.combo_alignment.setCurrentIndex(0)
        elif idx == 5:  # Simetrik Çatı Makası (400 -> 800 -> 400)
            self.combo_taper_type.setCurrentIndex(1)
            self.spin_h_start.setValue(400.0)
            self.spin_h_mid.setValue(800.0)
            self.spin_h_end.setValue(400.0)
            self.combo_alignment.setCurrentIndex(1)
        self._on_type_changed()
        self._update_formula()

    def _update_formula(self):
        L_mm = self.member_length * 1000.0
        h1 = self.spin_h_start.value()
        h2 = self.spin_h_end.value()
        b = self.spin_b.value()
        is_double = (self.combo_taper_type.currentIndex() == 1)

        if is_double:
            h_mid = self.spin_h_mid.value()
            k1 = (h_mid - h1) / (L_mm * 0.5) if L_mm > 0 else 0.0
            k2 = (h2 - h_mid) / (L_mm * 0.5) if L_mm > 0 else 0.0
            txt = (
                f"📐 Çift Eğimli Guse Profili (Double Haunch):\n"
                f"• Sol Bölge (0 → L/2):  h(x) = {h1:.0f} {k1:+.4f}·x ({k1*1000:+.1f} mm/m)\n"
                f"• Sağ Bölge (L/2 → L): h(x) = {h_mid:.0f} {k2:+.4f}·x ({k2*1000:+.1f} mm/m)\n"
                f"• Kesitler: Sol: {b:.0f}x{h1:.0f} | Orta: {b:.0f}x{h_mid:.0f} | Sağ: {b:.0f}x{h2:.0f} mm"
            )
        else:
            k = (h2 - h1) / L_mm if L_mm > 0 else 0.0
            sign_tag = "(+kx artan kesit)" if k > 0 else ("(-kx azalan kesit)" if k < 0 else "(sabit kesit)")
            txt = (
                f"📐 Doğrusal Eğim Fonksiyonu (Linear Taper Profile):\n"
                f"• Derinlik Denklemi: h(x) = {h1:.0f} {k:+.4f}·x  (x mm cinsinden)\n"
                f"• Eğim Katsayısı k:  k = {k:+.4f} mm/mm  {sign_tag}\n"
                f"• Metre Başına Fark: {k*1000:+.1f} mm/m\n"
                f"• Profil: {b:.0f}x{h1:.0f} mm ──────( k = {k:+.4f} )──────▶ {b:.0f}x{h2:.0f} mm"
            )
        self.lbl_formula.setText(txt)

    def _on_revert_clicked(self):
        self.revert_to_uniform = True
        self.accept()

    def get_configuration(self) -> dict:
        is_double = (self.combo_taper_type.currentIndex() == 1)
        align_map = {0: "bottom_haunch", 1: "symmetric", 2: "top_haunch"}
        return {
            "is_tapered": True,
            "taper_type": "double_haunch" if is_double else "linear",
            "h_start": self.spin_h_start.value(),
            "h_end": self.spin_h_end.value(),
            "h_mid": self.spin_h_mid.value() if is_double else None,
            "b_start": self.spin_b.value(),
            "b_end": self.spin_b.value(),
            "taper_alignment": align_map.get(self.combo_alignment.currentIndex(), "bottom_haunch")
        }


class LapSpliceAndJointDialog(QDialog):
    """
    Interactive Dialog for configuring Beam-Column Joint Seating/Bearing and Rebar Lap Splices
    strictly according to TS 500 (9.1, 9.2, 11.2) and TBDY 2018 (7.4.2, 7.4.3, 7.5).
    """

    def __init__(
        self,
        element: Element,
        parent: Optional[QWidget] = None,
        length_m: float = 5.0,
        connected_col_start: Optional[Element] = None,
        connected_col_end: Optional[Element] = None,
        col_left: Optional[Element] = None,
        col_right: Optional[Element] = None,
        design_summary: Optional[Any] = None
    ):
        super().__init__(parent)
        self.element = element
        self.length_m = length_m
        self.col_start = col_left if col_left is not None else connected_col_start
        self.col_end = col_right if col_right is not None else connected_col_end
        self.design_summary = design_summary

        self.setWindowTitle(f"🔗 Lap Splice & Joint Detailing (TBDY 2018 / TS 500) — Element E{element.id}")
        self.resize(680, 600)
        self.setStyleSheet("""
            QDialog { background-color: #1F2937; color: #F3F4F6; }
            QLabel { color: #E5E7EB; font-size: 11px; }
            QGroupBox {
                border: 1px solid #374151;
                border-radius: 6px;
                margin-top: 8px;
                padding-top: 10px;
                font-weight: bold;
                color: #60A5FA;
            }
            QDoubleSpinBox, QSpinBox, QComboBox, QLineEdit {
                background-color: #374151;
                color: #FFFFFF;
                border: 1px solid #4B5563;
                border-radius: 4px;
                padding: 4px 8px;
                font-weight: bold;
            }
            QTabWidget::pane { border: 1px solid #374151; background-color: #111827; }
            QTabBar::tab {
                background-color: #1F2937;
                color: #9CA3AF;
                padding: 8px 16px;
                font-weight: bold;
            }
            QTabBar::tab:selected {
                background-color: #374151;
                color: #FFFFFF;
                border-bottom: 2px solid #3B82F6;
            }
        """)

        layout = QVBoxLayout(self)

        # Header Info Banner
        sec = element.section
        lbl_header = QLabel(
            f"<b>Eleman E{element.id} ({element.element_type.capitalize() if element.element_type else 'Beam'})</b> | "
            f"Kesit: <b>{sec.b:.0f}x{sec.h:.0f} mm</b> | Açıklık L = <b>{self.length_m:.2f} m</b> | "
            f"Malzeme: <b>{element.concrete.name} / {element.steel.name}</b>"
        )
        lbl_header.setStyleSheet("background-color: #1E2430; border: 1px solid #3B82F6; border-radius: 5px; padding: 8px; color: #93C5FD;")
        layout.addWidget(lbl_header)

        # Tabs
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs)

        # Tab 1: Joint & Seating Detailing
        tab_joint = QWidget()
        self._init_joint_tab(tab_joint)
        self.tabs.addTab(tab_joint, "🏢 Kiriş-Kolon Birleşim ve Oturma (Joint & Seating)")

        # Tab 2: Lap Splice Detailing
        tab_lap = QWidget()
        self._init_lap_tab(tab_lap)
        self.tabs.addTab(tab_lap, "🔗 Boyuna Donatı Bindirmeli Eki (Lap Splice)")

        # Bottom Action Buttons
        btn_layout = QHBoxLayout()
        btn_reset = QPushButton("↺ Varsayılan TBDY Değerlerine Sıfırla")
        btn_reset.setStyleSheet("background-color: #4B5563; color: white; padding: 6px 12px; font-weight: bold;")
        btn_reset.clicked.connect(self._reset_to_code_defaults)
        btn_layout.addWidget(btn_reset)

        btn_layout.addStretch()

        btn_cancel = QPushButton("İptal")
        btn_cancel.setStyleSheet("background-color: #374151; color: white; padding: 6px 14px;")
        btn_cancel.clicked.connect(self.reject)
        btn_layout.addWidget(btn_cancel)

        btn_ok = QPushButton("Uygula ve Kaydet")
        btn_ok.setStyleSheet("background-color: #10B981; color: white; padding: 6px 18px; font-weight: bold;")
        btn_ok.clicked.connect(self.accept)
        btn_layout.addWidget(btn_ok)

        layout.addLayout(btn_layout)

        # Trigger initial calculations
        self._recalc_joint_live()
        self._recalc_lap_live()

    def _init_joint_tab(self, parent: QWidget):
        layout = QVBoxLayout(parent)
        form = QFormLayout()

        # Support end selector
        self.combo_joint_end = QComboBox()
        self.combo_joint_end.addItems(["Sol Mesnet (Başlangıç / Left Support)", "Sağ Mesnet (Bitiş / Right Support)"])
        self.combo_joint_end.currentIndexChanged.connect(self._on_joint_end_switched)
        form.addRow("Düzenlenen Mesnet:", self.combo_joint_end)

        # Joint Type
        self.combo_joint_type = QComboBox()
        self.combo_joint_type.addItems([
            "Monolitik Kiriş-Kolon Düğüm Noktası (Monolithic Cast-in-place)",
            "Mesnede Oturma / Duvar Mesnedi (Bearing Seat on Pier/Wall)",
            "Kolon Konsolu / Guse Üzerine Oturma (Corbel / Bracket)"
        ])
        self.combo_joint_type.currentIndexChanged.connect(self._recalc_joint_live)
        form.addRow("Birleşim Tipi:", self.combo_joint_type)

        # Support / Column Width (h_col)
        self.spin_col_width = QDoubleSpinBox()
        self.spin_col_width.setRange(150.0, 3000.0)
        self.spin_col_width.setDecimals(0)
        self.spin_col_width.setSuffix(" mm")
        default_col_w = 400.0
        if self.col_start is not None:
            default_col_w = self.col_start.section.h if self.col_start.section.h > 0 else self.col_start.section.b
        self.spin_col_width.setValue(default_col_w)
        self.spin_col_width.valueChanged.connect(self._recalc_joint_live)
        form.addRow("Kolon Boyutu / Mesnet Genişliği (h_col):", self.spin_col_width)

        # Bearing Length (l_bearing) - How much beam sits on support
        self.spin_bearing_len = QDoubleSpinBox()
        self.spin_bearing_len.setRange(50.0, 3000.0)
        self.spin_bearing_len.setDecimals(0)
        self.spin_bearing_len.setSuffix(" mm")
        self.spin_bearing_len.setValue(default_col_w)
        self.spin_bearing_len.valueChanged.connect(self._recalc_joint_live)
        form.addRow("Kiriş Oturma Uzunluğu (l_bearing):", self.spin_bearing_len)

        # Anchorage Hook Type
        self.combo_hook_type = QComboBox()
        self.combo_hook_type.addItems([
            "90° Standart Deprem Kancası (12Φ uzantılı - TBDY 2018 Şekil 7.9)",
            "Düz Kenetlenme (Kolon İçinde Düz Çubuk)",
            "Sürekli Donatı (İç Birleşimde Kolon Boyunca Geçen Donatı)"
        ])
        self.combo_hook_type.currentIndexChanged.connect(self._recalc_joint_live)
        form.addRow("Uç Donatısı Kenetlenme Tipi:", self.combo_hook_type)

        self.chk_apply_both_ends = QCheckBox("Bu ayarları her iki mesnede de uygula (Apply to Both Ends)")
        self.chk_apply_both_ends.setChecked(True)
        self.chk_apply_both_ends.setStyleSheet("color: #60A5FA; font-weight: bold; margin-top: 4px;")
        form.addRow("", self.chk_apply_both_ends)

        layout.addLayout(form)

        # Live Detailing & Calculation Box
        grp_calc = QGroupBox("⚡ TBDY 2018 & TS 500 Oturma ve Kenetlenme Tahkik Özeti")
        box_layout = QVBoxLayout(grp_calc)
        self.lbl_joint_calc = QLabel()
        self.lbl_joint_calc.setStyleSheet("background-color: #111827; padding: 10px; border-radius: 4px; font-family: Consolas, monospace; font-size: 11px;")
        box_layout.addWidget(self.lbl_joint_calc)
        layout.addWidget(grp_calc)

    def _init_lap_tab(self, parent: QWidget):
        layout = QVBoxLayout(parent)
        form = QFormLayout()

        # Splice Mode
        self.combo_splice_mode = QComboBox()
        self.combo_splice_mode.addItems([
            "TBDY 2018 Otomatik (1.5 * lb veya 1.8 * lb)",
            "Manuel (Kullanıcı Tanımlı l0 Girişi)"
        ])
        self.combo_splice_mode.currentIndexChanged.connect(self._recalc_lap_live)
        form.addRow("Hesaplama Modu:", self.combo_splice_mode)

        # Splice Zone Location
        self.combo_splice_zone = QComboBox()
        self.combo_splice_zone.addItems([
            "Açıklık Ortası (Midspan - TBDY 2018 İzin Verilen)",
            "Sol Mesnet Sarılma Bölgesi (Confinement - YASAK / UYARI)",
            "Sağ Mesnet Sarılma Bölgesi (Confinement - YASAK / UYARI)",
            "Özel Konum (Custom Span %)"
        ])
        self.combo_splice_zone.currentIndexChanged.connect(self._on_splice_zone_changed)
        form.addRow("Ek Konumu / Bölgesi:", self.combo_splice_zone)

        # Relative position
        self.spin_splice_pos = QDoubleSpinBox()
        self.spin_splice_pos.setRange(0.0, 100.0)
        self.spin_splice_pos.setDecimals(1)
        self.spin_splice_pos.setSuffix(" %")
        self.spin_splice_pos.setValue(50.0)
        self.spin_splice_pos.setEnabled(False)
        self.spin_splice_pos.valueChanged.connect(self._recalc_lap_live)
        form.addRow("Açıklık Konumu (x/L):", self.spin_splice_pos)

        # Lap length
        self.spin_lap_len = QDoubleSpinBox()
        self.spin_lap_len.setRange(100.0, 5000.0)
        self.spin_lap_len.setDecimals(0)
        self.spin_lap_len.setSuffix(" mm")
        self.spin_lap_len.setValue(800.0)
        self.spin_lap_len.setEnabled(False)
        self.spin_lap_len.valueChanged.connect(self._recalc_lap_live)
        form.addRow("Bindirme Boyu (l0):", self.spin_lap_len)

        # Spliced bar ratio
        self.combo_splice_ratio = QComboBox()
        self.combo_splice_ratio.addItems([
            "%50 (En fazla yarı donatı ekli, l0 >= 1.5 lb)",
            "%100 (Tüm donatılar aynı kesitte ekli, l0 >= 1.8 lb)"
        ])
        self.combo_splice_ratio.currentIndexChanged.connect(self._recalc_lap_live)
        form.addRow("Eklenen Donatı Oranı:", self.combo_splice_ratio)

        # Stirrup spacing in lap zone
        h_val = self.element.section.h
        s_code_rec = min(h_val / 4.0, 100.0)
        self.spin_s_lap = QSpinBox()
        self.spin_s_lap.setRange(25, 300)
        self.spin_s_lap.setSingleStep(10)
        self.spin_s_lap.setSuffix(" mm")
        self.spin_s_lap.setValue(int(s_code_rec))
        self.spin_s_lap.valueChanged.connect(self._recalc_lap_live)
        form.addRow("Bindirme Bölgesi Etriye Aralığı (s_lap):", self.spin_s_lap)

        layout.addLayout(form)

        # Live Detailing & Calculation Box
        grp_calc = QGroupBox("⚡ TBDY 2018 Madde 7.4.2 Uygunluk ve Ek Detayları")
        box_layout = QVBoxLayout(grp_calc)
        self.lbl_lap_calc = QLabel()
        self.lbl_lap_calc.setStyleSheet("background-color: #111827; padding: 10px; border-radius: 4px; font-family: Consolas, monospace; font-size: 11px;")
        box_layout.addWidget(self.lbl_lap_calc)
        layout.addWidget(grp_calc)

    def _on_joint_end_switched(self, idx: int):
        cfg = self.element.joint_left if idx == 0 else self.element.joint_right
        col = self.col_start if idx == 0 else self.col_end
        def_w = col.section.h if (col and col.section.h > 0) else 400.0
        if cfg:
            self.spin_col_width.setValue(cfg.support_width_mm or def_w)
            self.spin_bearing_len.setValue(cfg.bearing_length_mm or def_w)
            hook_idx = 0 if cfg.hook_type == "90_standard_hook" else (1 if cfg.hook_type == "straight_anchorage" else 2)
            self.combo_hook_type.setCurrentIndex(hook_idx)
        else:
            self.spin_col_width.setValue(def_w)
            self.spin_bearing_len.setValue(def_w)
            self.combo_hook_type.setCurrentIndex(0)
        self._recalc_joint_live()

    def _on_splice_zone_changed(self, idx: int):
        self.spin_splice_pos.setEnabled(idx == 3)
        if idx == 0:
            self.spin_splice_pos.setValue(50.0)
        elif idx == 1:
            self.spin_splice_pos.setValue(10.0)
        elif idx == 2:
            self.spin_splice_pos.setValue(90.0)
        self._recalc_lap_live()

    def _recalc_joint_live(self):
        h_col = self.spin_col_width.value()
        l_bearing = min(self.spin_bearing_len.value(), h_col)
        sec = self.element.section
        conc = self.element.concrete
        steel = self.element.steel

        bar_dia = 18
        l_b = TS500_TBDY2018_Designer.calculate_development_length(bar_dia, conc, steel)

        # Bearing capacity & stress
        f_cd_bearing = 0.85 * conc.f_cd  # MPa
        A_b = sec.b * l_bearing
        V_b_cap = f_cd_bearing * A_b * 1e-3  # kN

        # 90-degree hook checks
        l_horiz = max(40.0, l_bearing - 50.0)
        l_vert = max(150.0, 12.0 * bar_dia)
        col_req = 20.0 * bar_dia
        col_ok = (h_col >= col_req)

        hook_check_str = "✓ UYGUN (>= 0.4*lb)" if l_horiz >= 0.4 * l_b else "⚠️ YETERSİZ (< 0.4*lb)"
        col_check_str = f"✓ SAĞLANIYOR (h_col >= 20Φ={col_req:.0f}mm)" if col_ok else f"⚠️ YETERSİZ (h_col < 20Φ={col_req:.0f}mm)"

        txt = (
            f"<b>📐 Mesnet Oturma ve Kenetlenme Analizi (TBDY 2018 7.4.3 & TS 500 11.2):</b><br>"
            f"• Kolon Derinliği (h_col): <b>{h_col:.0f} mm</b> | Kiriş Oturma Boyu (l_bearing): <b>{l_bearing:.0f} mm</b><br>"
            f"• Oturma Alanı (Ab): <b>{A_b * 1e-2:.0f} cm²</b> ({sec.b:.0f}x{l_bearing:.0f} mm)<br>"
            f"• İzin Verilen Oturma Basınç Dayanımı: <b>0.85·fcd = {f_cd_bearing:.2f} MPa</b><br>"
            f"• Emniyetli Maksimum Kesme/Oturma Kapasitesi: <span style='color:#38BDF8; font-weight:bold;'>V_bearing,cap = {V_b_cap:.1f} kN</span><br>"
            f"• Temel Kenetlenme Boyu (lb): <b>{l_b:.0f} mm</b> (Φ{bar_dia} donatı için)<br>"
            f"• Kolon İçi Yatay Kenetlenme Boyu: <b>{l_horiz:.0f} mm</b> — {hook_check_str}<br>"
            f"• 90° Kanca Dikey Büküm Uzantısı (12Φ): <b>{l_vert:.0f} mm</b><br>"
            f"• Kolon Minimum Boyut Tahkiki (TBDY 7.5.1): <span style='color:{'#10B981' if col_ok else '#EF4444'}; font-weight:bold;'>{col_check_str}</span>"
        )
        self.lbl_joint_calc.setText(txt)

    def _recalc_lap_live(self):
        is_manual = (self.combo_splice_mode.currentIndex() == 1)
        self.spin_lap_len.setEnabled(is_manual)

        sec = self.element.section
        conc = self.element.concrete
        steel = self.element.steel
        bar_dia = 18

        l_b = TS500_TBDY2018_Designer.calculate_development_length(bar_dia, conc, steel)
        ratio_idx = self.combo_splice_ratio.currentIndex()
        alpha = 1.5 if ratio_idx == 0 else 1.8
        l_0_req = alpha * l_b

        if not is_manual:
            self.spin_lap_len.setValue(l_0_req)
        l_0_val = self.spin_lap_len.value()

        # Confinement check
        h_m = sec.h / 1000.0
        conf_dist_m = 2.0 * h_m
        pos_pct = self.spin_splice_pos.value() / 100.0
        pos_m = pos_pct * self.length_m
        is_conf = (pos_m < conf_dist_m or (self.length_m - pos_m) < conf_dist_m)

        s_max_code = min(sec.h / 4.0, 100.0)
        s_prov = self.spin_s_lap.value()

        if is_conf:
            status_banner = (
                "<div style='background-color: #7F1D1D; color: #FCA5A5; padding: 6px; border-radius: 4px; font-weight: bold; margin-bottom: 6px;'>"
                "⚠️ TBDY 2018 7.4.2 YASAĞI: Kiriş sarılma bölgesinde (mesnetten 2h mesafede) boyuna donatı bindirmeli eki KESİNLİKLE YAPILAMAZ! "
                "Ek açıklık ortasına taşınmalıdır.</div>"
            )
        else:
            status_banner = (
                "<div style='background-color: #064E3B; color: #6EE7B7; padding: 6px; border-radius: 4px; font-weight: bold; margin-bottom: 6px;'>"
                "✓ TBDY 2018 7.4.2 UYGUN: Donatı eki izin verilen orta açıklık bölgesindedir.</div>"
            )

        txt = (
            f"{status_banner}"
            f"<b>📐 Bindirme Eki Hesap Parametreleri (TS 500 9.2 & TBDY 2018 7.4.2):</b><br>"
            f"• Temel Çekme Kenetlenme Boyu: <b>lb = {l_b:.0f} mm</b> (Φ{bar_dia} donatı için)<br>"
            f"• TBDY 2018 Katsayısı: <b>{alpha:.1f}x</b> | Gereken Minimum Bindirme Boyu: <b>l0,req = {l_0_req:.0f} mm</b><br>"
            f"• Sağlanan Bindirme Boyu: <span style='color:#38BDF8; font-weight:bold;'>l0 = {l_0_val:.0f} mm</span> "
            f"({'✓ Sağlıyor' if l_0_val >= l_0_req else '⚠️ Yetersiz'})<br>"
            f"• Sarılma Bölgesi Mesafesi (2h): <b>{conf_dist_m*1000:.0f} mm</b> (Mesnet yüzünden itibaren)<br>"
            f"• Ek Bölgesi Maksimum Etriye Aralığı (TBDY 2018): <b>s <= min(h/4, 100mm) = {s_max_code:.0f} mm</b><br>"
            f"• Seçilen Etriye Aralığı: <b>s = {s_prov} mm</b> ({'✓ Uygun' if s_prov <= s_max_code else '⚠️ Çok Geniş'})"
        )
        self.lbl_lap_calc.setText(txt)

    def _reset_to_code_defaults(self):
        self.combo_splice_mode.setCurrentIndex(0)
        self.combo_splice_zone.setCurrentIndex(0)
        self.combo_splice_ratio.setCurrentIndex(0)
        h_val = self.element.section.h
        self.spin_s_lap.setValue(int(min(h_val / 4.0, 100.0)))
        def_col_w = self.col_start.section.h if (self.col_start and self.col_start.section.h > 0) else 400.0
        self.spin_col_width.setValue(def_col_w)
        self.spin_bearing_len.setValue(def_col_w)
        self.combo_hook_type.setCurrentIndex(0)
        self._recalc_joint_live()
        self._recalc_lap_live()

    def get_configuration(self) -> dict:
        mode_str = "auto_tbdy" if self.combo_splice_mode.currentIndex() == 0 else "manual"
        zone_map = {0: "midspan", 1: "left_support", 2: "right_support", 3: "custom"}
        loc_zone = zone_map.get(self.combo_splice_zone.currentIndex(), "midspan")
        rel_pos = self.spin_splice_pos.value() / 100.0
        lap_len = self.spin_lap_len.value()
        splice_ratio = 0.5 if self.combo_splice_ratio.currentIndex() == 0 else 1.0
        s_lap = self.spin_s_lap.value()

        lap_cfg = LapSpliceConfig(
            mode=mode_str,
            location_zone=loc_zone,
            rel_pos=rel_pos,
            lap_length_mm=lap_len,
            splice_ratio=splice_ratio,
            s_lap_stirrup_mm=s_lap
        )

        hook_map = {0: "90_standard_hook", 1: "straight_anchorage", 2: "continuous"}
        hook_type = hook_map.get(self.combo_hook_type.currentIndex(), "90_standard_hook")

        joint_cfg = JointConfig(
            joint_type="monolithic" if self.combo_joint_type.currentIndex() == 0 else "bearing_seat",
            support_width_mm=self.spin_col_width.value(),
            bearing_length_mm=self.spin_bearing_len.value(),
            hook_type=hook_type,
            user_override=True
        )

        apply_both = self.chk_apply_both_ends.isChecked()
        joint_left = joint_cfg
        joint_right = joint_cfg if apply_both else (self.element.joint_right or joint_cfg)

        return lap_cfg, joint_left, joint_right

    def get_configuration_dict(self) -> dict:
        lap_cfg, joint_left, joint_right = self.get_configuration()
        return {
            "lap_splice": lap_cfg,
            "joint_left": joint_left,
            "joint_right": joint_right,
            "apply_both_ends": self.chk_apply_both_ends.isChecked()
        }


class QuickTaperDraftingDialog(QDialog):
    """
    Quick dialog to configure active Tapered / Haunched beam drafting parameters:
    h_start, h_end, h_mid, width b, and haunch alignment (bottom_haunch, top_haunch, symmetric).
    """
    def __init__(self, current_cfg: Dict[str, Any], parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setWindowTitle("📐 Kamalı (Yamuk) Kiriş Çizim Ayarları")
        self.setFixedWidth(450)
        self.setStyleSheet("background-color: #2D3748; color: #FFFFFF;")

        layout = QVBoxLayout(self)

        lbl_info = QLabel(
            "<b>📐 Kamalı (Yamuk) Kiriş Çizim Parametreleri</b><br>"
            "Çizim yaparken oluşturulacak kirişin başlangıç-bitiş yüksekliklerini ve "
            "kamalanma yönünü (üstü düz/altı kamalı veya altı düz/üstü kamalı) belirleyin."
        )
        lbl_info.setStyleSheet("background-color: #1F2937; padding: 10px; border-radius: 6px; color: #93C5FD;")
        layout.addWidget(lbl_info)

        grp = QGroupBox("Geometri & Kesit Değerleri")
        grp.setStyleSheet("QGroupBox { font-weight: bold; color: #E5E7EB; margin-top: 6px; }")
        form = QFormLayout(grp)

        self.spin_b = QDoubleSpinBox()
        self.spin_b.setRange(150.0, 2500.0)
        self.spin_b.setValue(current_cfg.get("b", 300.0))
        self.spin_b.setSuffix(" mm")
        form.addRow("Kiriş Genişliği b:", self.spin_b)

        self.spin_h_start = QDoubleSpinBox()
        self.spin_h_start.setRange(150.0, 3500.0)
        self.spin_h_start.setValue(current_cfg.get("h_start", 400.0))
        self.spin_h_start.setSuffix(" mm")
        form.addRow("Başlangıç Yüksekliği h1:", self.spin_h_start)

        self.spin_h_end = QDoubleSpinBox()
        self.spin_h_end.setRange(150.0, 3500.0)
        self.spin_h_end.setValue(current_cfg.get("h_end", 700.0))
        self.spin_h_end.setSuffix(" mm")
        form.addRow("Bitiş Yüksekliği h2:", self.spin_h_end)

        self.combo_alignment = QComboBox()
        self.combo_alignment.addItems([
            "Üst Düz / Altı Kamalı (Standart Yamuk Kiriş)",
            "Alt Düz / Üstü Kamalı (Ters Yamuk / Çatı Eğimli)",
            "Simetrik Eğimli (Çift Yönlü Yamuk)"
        ])
        align_str = current_cfg.get("taper_alignment", "bottom_haunch")
        if align_str == "top_haunch":
            self.combo_alignment.setCurrentIndex(1)
        elif align_str == "symmetric":
            self.combo_alignment.setCurrentIndex(2)
        else:
            self.combo_alignment.setCurrentIndex(0)
        form.addRow("Kamalanma Yönü:", self.combo_alignment)

        self.combo_type = QComboBox()
        self.combo_type.addItems([
            "Doğrusal Eğim (+kx / -kx)",
            "Çift Yönlü Guse (Double Haunch: h1 → h_mid → h2)"
        ])
        if current_cfg.get("taper_type") in ("haunch_double", "double_haunch"):
            self.combo_type.setCurrentIndex(1)
        else:
            self.combo_type.setCurrentIndex(0)
        form.addRow("Eğim Tipi:", self.combo_type)

        self.lbl_h_mid = QLabel("Orta Yükseklik h_mid:")
        self.spin_h_mid = QDoubleSpinBox()
        self.spin_h_mid.setRange(150.0, 3500.0)
        self.spin_h_mid.setValue(current_cfg.get("h_mid", 450.0))
        self.spin_h_mid.setSuffix(" mm")
        form.addRow(self.lbl_h_mid, self.spin_h_mid)

        def _on_type_changed(idx):
            self.lbl_h_mid.setVisible(idx == 1)
            self.spin_h_mid.setVisible(idx == 1)
        self.combo_type.currentIndexChanged.connect(_on_type_changed)
        _on_type_changed(self.combo_type.currentIndex())

        layout.addWidget(grp)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def get_config(self) -> Dict[str, Any]:
        align_map = {0: "bottom_haunch", 1: "top_haunch", 2: "symmetric"}
        is_double = (self.combo_type.currentIndex() == 1)
        return {
            "b": self.spin_b.value(),
            "h_start": self.spin_h_start.value(),
            "h_end": self.spin_h_end.value(),
            "h_mid": self.spin_h_mid.value(),
            "taper_alignment": align_map.get(self.combo_alignment.currentIndex(), "bottom_haunch"),
            "taper_type": "haunch_double" if is_double else "linear"
        }


class MergeBeamsDialog(QDialog):
    """
    Dialog to merge two adjacent/connected beam members into a single member.
    Allows user to choose alignment:
    - Top Flush (Üstten Hizalı: Üst Düz, Altı Kamalı)
    - Bottom Flush (Alttan Hizalı: Alt Düz, Üstü Kamalı)
    - Center Flush (Merkezden Hizalı: Simetrik Çift Eğimli)
    - Uniform Section (Tek Kesitli Düz Kiriş)
    - Stepped Multi-Section (Kademeli Çoklu Kesit)
    Also manages intermediate node removal and automatic load migration.
    """
    def __init__(self, model: StructuralModel, el1_id: int, el2_id: int, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.model = model
        self.el1_id = el1_id
        self.el2_id = el2_id
        self.info = self.model.get_merge_info(el1_id, el2_id)

        self.setWindowTitle("🔗 Kirişleri Birleştir & Geometri Hizalama")
        self.setFixedWidth(520)
        self.setStyleSheet("""
            QDialog {
                background-color: #1F2937;
                color: #FFFFFF;
            }
            QLabel {
                color: #E5E7EB;
            }
            QGroupBox {
                border: 1px solid #4B5563;
                border-radius: 6px;
                margin-top: 12px;
                padding-top: 12px;
                font-weight: bold;
                color: #93C5FD;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                subcontrol-position: top left;
                padding: 0 5px;
            }
            QRadioButton {
                color: #F3F4F6;
                padding: 4px;
                font-size: 11px;
            }
            QRadioButton::indicator:checked {
                background-color: #10B981;
                border: 2px solid #FFFFFF;
            }
            QCheckBox {
                color: #F3F4F6;
                padding: 4px;
            }
            QComboBox {
                background-color: #374151;
                color: #FFFFFF;
                border: 1px solid #6B7280;
                padding: 4px;
                border-radius: 4px;
            }
        """)

        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        # Header Title and Subtitle
        lbl_title = QLabel("🔗 Kiriş Birleştirme (Merge Beams)")
        lbl_title.setStyleSheet("font-size: 14px; font-weight: bold; color: #60A5FA;")
        layout.addWidget(lbl_title)

        lbl_desc = QLabel(
            "Bitişik iki kirişi tek parça kiriş olarak birleştirir. "
            "Üst veya alt yüzey sürekliliğini seçerek kesit farkından kaynaklanabilecek bozulmaları önleyin."
        )
        lbl_desc.setWordWrap(True)
        lbl_desc.setStyleSheet("color: #9CA3AF; font-size: 11px; margin-bottom: 4px;")
        layout.addWidget(lbl_desc)

        # 1. Info Card
        grp_info = QGroupBox("📐 Kiriş Açıklık & Kesit Bilgileri")
        layout_info = QVBoxLayout(grp_info)

        seg1 = self.model.elements[self.info["seg1_el_id"]]
        seg2 = self.model.elements[self.info["seg2_el_id"]]
        angle = self.info["angle_deg"]
        angle_str = "✅ Doğrusal (180.0°)" if angle < 1.0 else f"⚠️ Açılı ({angle:.1f}° sapma)"

        lbl_s1 = QLabel(f"• <b>1. Segment:</b> E{seg1.id} (L={self.info['L1']:.2f} m, h={self.info['h_start']:.0f}→{self.info['h_mid_left']:.0f} mm, {seg1.section.name})")
        lbl_s2 = QLabel(f"• <b>2. Segment:</b> E{seg2.id} (L={self.info['L2']:.2f} m, h={self.info['h_mid_right']:.0f}→{self.info['h_end']:.0f} mm, {seg2.section.name})")
        lbl_tot = QLabel(f"• <b>Ortak Düğüm:</b> N{self.info['common_node_id']} | <b>Toplam Boy:</b> L = {self.info['L_total']:.2f} m | <b>Doğrultu:</b> {angle_str}")
        layout_info.addWidget(lbl_s1)
        layout_info.addWidget(lbl_s2)
        layout_info.addWidget(lbl_tot)
        layout.addWidget(grp_info)

        # 2. Alignment Options
        grp_align = QGroupBox("🎯 Yüzey Hizalama & Kesit Geometrisi")
        layout_align = QVBoxLayout(grp_align)
        layout_align.setSpacing(6)

        self.btn_group = QButtonGroup(self)

        self.rad_top_flush = QRadioButton("🟢 Orijinal Kesitleri & Kamaları Koru - Üstten Hizalı (Döşeme Kotu Düz) [ÖNERİLEN]")
        self.rad_top_flush.setToolTip("Kiriş 1 ve Kiriş 2 kendi konumlarında orijinal prizmatik ve eğimli (kamalı) kesitlerini korur. Üst kenar düz kalır, kama ve kademe altta toplanır.")
        self.btn_group.addButton(self.rad_top_flush, 0)
        layout_align.addWidget(self.rad_top_flush)

        self.rad_bottom_flush = QRadioButton("🟢 Orijinal Kesitleri & Kamaları Koru - Alttan Hizalı (Tavan Kotu Düz)")
        self.rad_bottom_flush.setToolTip("Kiriş 1 ve Kiriş 2 kendi konumlarında orijinal prizmatik ve eğimli kesitlerini korur. Alt tavan düz kalır, kama ve kademe üstte toplanır.")
        self.btn_group.addButton(self.rad_bottom_flush, 1)
        layout_align.addWidget(self.rad_bottom_flush)

        self.rad_center_flush = QRadioButton("🟢 Orijinal Kesitleri & Kamaları Koru - Eksen / Merkez Hizalı (Simetrik)")
        self.rad_center_flush.setToolTip("Kiriş 1 ve Kiriş 2 kendi konumlarında orijinal prizmatik ve eğimli kesitlerini korur. Kiriş aksı merkez alınarak simetrik kademe ve kama yapılır.")
        self.btn_group.addButton(self.rad_center_flush, 2)
        layout_align.addWidget(self.rad_center_flush)

        self.rad_uniform = QRadioButton("⚪ Tek Tip Düz Kiriş (Tüm Kirişte Tek Prizmatik Kesit)")
        self.rad_uniform.setToolTip("Kirişlerin orijinal kesitleri yerine tüm açıklık boyunca tek bir kesit uygulanır.")
        self.btn_group.addButton(self.rad_uniform, 3)
        layout_align.addWidget(self.rad_uniform)

        # Uniform section combo
        h_uniform = QHBoxLayout()
        h_uniform.setContentsMargins(24, 0, 0, 0)
        lbl_sec_pick = QLabel("Tek Kesit Seçimi:")
        lbl_sec_pick.setStyleSheet("color: #9CA3AF;")
        self.combo_uniform = QComboBox()
        self.catalog = get_standard_sections_catalog()
        self.combo_uniform.addItem(f"1. Kiriş Kesiti ({seg1.section.name})", seg1.section)
        self.combo_uniform.addItem(f"2. Kiriş Kesiti ({seg2.section.name})", seg2.section)
        max_sec = seg1.section if seg1.section.h >= seg2.section.h else seg2.section
        self.combo_uniform.addItem(f"Büyük Olan Kesit ({max_sec.name})", max_sec)
        for cat_name, cat_sec in self.catalog.items():
            if cat_name not in (seg1.section.name, seg2.section.name):
                self.combo_uniform.addItem(cat_name, cat_sec)
        h_uniform.addWidget(lbl_sec_pick)
        h_uniform.addWidget(self.combo_uniform)
        layout_align.addLayout(h_uniform)

        self.rad_stepped = QRadioButton("⚪ Sürekli Eğimli / Kamalı Kiriş (Lineer Değişken Tapered)")
        self.rad_stepped.setToolTip("Kesit başlangıçtan bitişe lineer eğimle değişir (kamalı guseli profil).")
        self.btn_group.addButton(self.rad_stepped, 4)
        layout_align.addWidget(self.rad_stepped)

        # Default selection: ALWAYS preserve original sections in their locations with top_flush (recommended)!
        self.rad_top_flush.setChecked(True)

        layout.addWidget(grp_align)

        # 3. Intermediate Node Management
        grp_node = QGroupBox("📍 Düğüm Noktası Yönetimi")
        layout_node = QVBoxLayout(grp_node)

        self.chk_remove_mid_node = QCheckBox(f"Ara bağlantı düğümünü (N{self.info['common_node_id']}) kaldır ve modeli sadeleştir")
        if self.info["can_remove_mid_node"]:
            self.chk_remove_mid_node.setChecked(True)
            self.chk_remove_mid_node.setToolTip("Bu düğümde başka kolon veya mesnet olmadığı için kaldırılması modeli sadeleştirir.")
        else:
            self.chk_remove_mid_node.setChecked(False)
            self.chk_remove_mid_node.setEnabled(False)
            lbl_warn = QLabel(f"⚠️ N{self.info['common_node_id']} düğümüne kolon veya mesnet bağlı olduğundan düğüm korunacaktır.")
            lbl_warn.setStyleSheet("color: #FBBF24; font-size: 11px;")
            layout_node.addWidget(lbl_warn)

        layout_node.addWidget(self.chk_remove_mid_node)
        layout.addWidget(grp_node)

        # 4. Load Migration Info Note
        lbl_load_note = QLabel("ℹ️ Kiriş 1 ve Kiriş 2 üzerindeki tüm yayılı ve noktasal yükler yeni kirişe tam konumlarında otomatik aktarılacaktır.")
        lbl_load_note.setStyleSheet("color: #34D399; font-size: 11px; padding: 4px;")
        lbl_load_note.setWordWrap(True)
        layout.addWidget(lbl_load_note)

        # 5. Buttons
        btn_layout = QHBoxLayout()
        btn_cancel = QPushButton("İptal")
        btn_cancel.setStyleSheet("background-color: #4B5563; color: white; padding: 6px 14px; border-radius: 4px;")
        btn_cancel.clicked.connect(self.reject)

        btn_ok = QPushButton("🔗 Kirişleri Birleştir")
        btn_ok.setStyleSheet("background-color: #2563EB; color: white; font-weight: bold; padding: 6px 18px; border-radius: 4px;")
        btn_ok.clicked.connect(self.accept)

        btn_layout.addStretch()
        btn_layout.addWidget(btn_cancel)
        btn_layout.addWidget(btn_ok)
        layout.addLayout(btn_layout)

    def get_merge_options(self) -> Dict[str, Any]:
        """Returns selected alignment and configuration dictionary."""
        checked_id = self.btn_group.checkedId()
        if checked_id == 0:
            alignment = "top_flush"
        elif checked_id == 1:
            alignment = "bottom_flush"
        elif checked_id == 2:
            alignment = "center_flush"
        elif checked_id == 3:
            alignment = "uniform"
        elif checked_id == 4:
            alignment = "tapered"
        else:
            alignment = "top_flush"

        uniform_sec = self.combo_uniform.currentData()
        remove_mid = self.chk_remove_mid_node.isChecked()

        return {
            "alignment": alignment,
            "uniform_section": uniform_sec,
            "remove_intermediate_node": remove_mid
        }


class ManageLoadsDialog(QDialog):
    """
    Dialog to view, inspect, and delete all loads in the active structural model:
    - Distributed loads on elements
    - Span concentrated point loads on elements
    - Nodal point loads and moments on joints
    Allows instant 1-click deletion per load or clearing all loads.
    """

    def __init__(self, model: StructuralModel, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.model = model
        self.setWindowTitle("Yük Yönetimi & Silme (Manage & Delete Loads)")
        self.resize(760, 480)
        self.setStyleSheet("""
            QDialog {
                background-color: #111827;
                color: #FFFFFF;
            }
            QLabel {
                color: #F3F4F6;
            }
            QTableWidget {
                background-color: #1F2937;
                color: #F9FAFB;
                gridline-color: #374151;
                border: 1px solid #374151;
                border-radius: 6px;
                selection-background-color: #3B82F6;
            }
            QHeaderView::section {
                background-color: #374151;
                color: #9CA3AF;
                font-weight: bold;
                padding: 6px;
                border: 1px solid #1F2937;
            }
        """)

        layout = QVBoxLayout(self)

        # Header
        lbl_title = QLabel("📋 Model Yükleri Yönetim & Silme Tablosu")
        lbl_title.setStyleSheet("font-size: 15px; font-weight: bold; color: #38BDF8; margin-bottom: 2px;")
        layout.addWidget(lbl_title)

        lbl_subtitle = QLabel("Aşağıdaki tablodan dilediğiniz yayılı veya noktasal yükü '🗑️ Sil' butonuna basarak anında kaldırabilirsiniz.")
        lbl_subtitle.setStyleSheet("color: #9CA3AF; font-size: 11px; margin-bottom: 6px;")
        layout.addWidget(lbl_subtitle)

        # Table
        self.table = QTableWidget()
        self.table.setColumnCount(6)
        self.table.setHorizontalHeaderLabels([
            "Kategori", "Hedef Eleman / Düğüm", "Durum", "Büyüklük", "Konum / Aralık", "İşlem"
        ])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        self.table.verticalHeader().setVisible(False)
        layout.addWidget(self.table)

        # Bottom row
        bot_layout = QHBoxLayout()
        self.lbl_stats = QLabel()
        self.lbl_stats.setStyleSheet("color: #10B981; font-weight: bold;")
        bot_layout.addWidget(self.lbl_stats)
        bot_layout.addStretch()

        self.btn_clear_all = QPushButton("🗑️ Tüm Yükleri Temizle")
        self.btn_clear_all.setStyleSheet("""
            QPushButton {
                background-color: #DC2626;
                color: white;
                font-weight: bold;
                padding: 6px 14px;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #B91C1C;
            }
        """)
        self.btn_clear_all.clicked.connect(self._on_clear_all_clicked)
        bot_layout.addWidget(self.btn_clear_all)

        btn_close = QPushButton("Kapat")
        btn_close.setStyleSheet("""
            QPushButton {
                background-color: #4B5563;
                color: white;
                padding: 6px 16px;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #374151;
            }
        """)
        btn_close.clicked.connect(self.accept)
        bot_layout.addWidget(btn_close)

        layout.addLayout(bot_layout)

        self._populate_table()

    def _populate_table(self):
        loads = self.model.get_all_loads()
        self.table.setRowCount(len(loads))
        self.table.setSortingEnabled(False)

        cat_names = {
            "distributed": "🌊 Yayılı Yük",
            "element_point": "📍 Açıklık Tekil",
            "node_point": "⚓ Düğüm Noktasal"
        }

        for row, item in enumerate(loads):
            # Category
            c_text = cat_names.get(item["category"], item["category"])
            it_cat = QTableWidgetItem(c_text)
            it_cat.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            it_cat.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            self.table.setItem(row, 0, it_cat)

            # Target
            it_target = QTableWidgetItem(item["target_label"])
            it_target.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            self.table.setItem(row, 1, it_target)

            # Case
            it_case = QTableWidgetItem(item["load_case"])
            it_case.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            it_case.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            self.table.setItem(row, 2, it_case)

            # Magnitude
            it_mag = QTableWidgetItem(item["magnitude_str"])
            it_mag.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            self.table.setItem(row, 3, it_mag)

            # Position
            it_pos = QTableWidgetItem(item["position_str"])
            it_pos.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            self.table.setItem(row, 4, it_pos)

            # Action: Delete Button
            btn_del = QPushButton("🗑️ Sil")
            btn_del.setStyleSheet("""
                QPushButton {
                    background-color: #7F1D1D;
                    color: #FECACA;
                    border: 1px solid #991B1B;
                    padding: 3px 8px;
                    border-radius: 4px;
                    font-weight: bold;
                }
                QPushButton:hover {
                    background-color: #DC2626;
                    color: #FFFFFF;
                }
            """)
            btn_del.clicked.connect(lambda checked, info=item: self._on_delete_single_load(info))
            self.table.setCellWidget(row, 5, btn_del)

        n_dist = len(self.model.distributed_loads)
        n_pt = len(getattr(self.model, "element_point_loads", []))
        n_node = len(self.model.point_loads)
        self.lbl_stats.setText(f"Toplam: {len(loads)} yük (Yayılı: {n_dist}, Açıklık Tekil: {n_pt}, Düğüm: {n_node})")
        self.btn_clear_all.setEnabled(len(loads) > 0)

    def _on_delete_single_load(self, item: Dict[str, Any]):
        if self.parent() and hasattr(self.parent(), "undo_manager") and self.parent().undo_manager:
            self.parent().undo_manager.snapshot("Yük Sil (Tablo)")
        cat = item["category"]
        obj = item["obj"]
        if cat == "distributed":
            self.model.remove_distributed_load(item["target_id"], load_obj=obj)
        elif cat == "element_point":
            self.model.remove_element_point_load(item["target_id"], load_obj=obj)
        elif cat == "node_point":
            self.model.remove_point_load(item["target_id"], load_obj=obj)

        self._populate_table()
        if self.parent():
            if hasattr(self.parent(), "canvas"):
                if self.parent().canvas.selected_load and self.parent().canvas.selected_load.get("obj") is obj:
                    self.parent().canvas.selected_load = None
                self.parent().canvas.update()
            if hasattr(self.parent(), "run_analysis"):
                self.parent().run_analysis()

    def _on_clear_all_clicked(self):
        n_loads = len(self.model.get_all_loads())
        if n_loads == 0:
            return
        reply = QMessageBox.question(
            self,
            "Tüm Yükleri Sil",
            f"Modeldeki {n_loads} adet yükün tamamını silmek istediğinize emin misiniz?\n(Taşıyıcı kirişler, kolonlar ve düğümler silinmeyecektir.)",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        if reply == QMessageBox.StandardButton.Yes:
            if self.parent() and hasattr(self.parent(), "undo_manager") and self.parent().undo_manager:
                self.parent().undo_manager.snapshot("Tüm Yükleri Sil")
            self.model.clear_all_loads()
            self._populate_table()
            if self.parent():
                if hasattr(self.parent(), "canvas"):
                    self.parent().canvas.selected_load = None
                    self.parent().canvas.update()
                if hasattr(self.parent(), "run_analysis"):
                    self.parent().run_analysis()





