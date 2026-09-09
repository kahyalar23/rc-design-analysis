"""
Main Application Window for 2D RC Structural Analysis and Design.
Ties together the 2D Drafting Canvas, FEA Diagram View, RC Reinforcement Schedule Table,
Section Detailing Viewer, and the NVIDIA NIM AI Copilot Dock.
"""

from __future__ import annotations
import os
import json
from typing import Optional

from PyQt6.QtCore import Qt, QSize
from PyQt6.QtGui import QAction, QIcon, QKeySequence, QFont, QColor, QActionGroup
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QTabWidget,
    QTableWidget, QTableWidgetItem, QHeaderView, QDockWidget,
    QToolBar, QStatusBar, QMessageBox, QFileDialog, QLabel, QPushButton, QComboBox,
    QInputDialog
)


from config import APP_NAME, APP_VERSION, DEFAULT_NVIDIA_API_KEY
from core.frame_model import StructuralModel, Node, Element, CrossSection, get_standard_sections_catalog, LOAD_COMBINATIONS
from core.analyzer import StructuralAnalyzer, AnalysisResult, MemberDesignSummary
from core.cad_importer import DxfFrameImporter
from ai.copilot import NvidiaCopilot
from samples.sample_projects import (
    create_portal_frame, create_two_story_frame, generate_sample_dxf,
    create_multi_section_beam_frame, create_tapered_cantilever_frame,
    create_triangular_beam_frame, create_complex_loads_showcase_frame
)

from .canvas import StructuralCanvas
from .diagram_view import DiagramView
from .section_view import SectionDetailView
from .copilot_panel import CopilotPanel
from .dialogs import (
    AddNodeDialog, AddElementDialog, AddSupportDialog,
    AddLoadDialog, SettingsDialog, AssignSectionDialog,
    MultiSectionBeamDialog, TaperedMemberDialog,
    LapSpliceAndJointDialog, QuickTaperDraftingDialog,
    MergeBeamsDialog, ManageLoadsDialog
)
from .dialogs_wizards import (
    SoilSpringDialog, SlabLoadTransferDialog,
    FrameGeneratorWizardDialog, DynamicModalDialog
)
from core.report_generator import StaticCalculationReportGenerator
from core.dxf_sheet_exporter import DxfSheetExporter
from .undo_manager import UndoManager



class MainWindow(QMainWindow):
    """
    Master Workstation Window for 2D RC Structural Engineering.
    """

    def __init__(self):
        super().__init__()

        self.setWindowTitle(f"{APP_NAME} v{APP_VERSION}")
        self.resize(1400, 880)

        # Core Data Models
        self.model = create_portal_frame()  # Default preloaded model
        self.analysis_result: Optional[AnalysisResult] = None
        self.copilot = NvidiaCopilot(api_key=DEFAULT_NVIDIA_API_KEY)
        self.undo_manager = UndoManager(self)

        # Initialize UI Components
        self._init_ui()
        self._apply_global_style()

        # Connect Canvas selection & drafting events
        self.canvas.set_model(self.model)
        self.canvas.set_undo_manager(self.undo_manager)
        self.canvas.element_selected.connect(self._on_element_selected)
        self.canvas.node_selected.connect(self._on_node_selected)
        self.canvas.selection_cleared.connect(self._on_selection_cleared)
        self.canvas.mode_changed.connect(self._on_canvas_mode_changed)
        self.canvas.ortho_changed.connect(self._on_canvas_ortho_changed)
        self.canvas.grid_changed.connect(self._on_canvas_grid_changed)
        self.canvas.mouse_moved.connect(self._on_mouse_moved)
        self.canvas.model_modified.connect(self._on_model_modified)
        self.canvas.section_edit_requested.connect(self._on_canvas_section_edit_requested)
        self.canvas.multi_section_requested.connect(self._on_canvas_multi_section_requested)
        self.canvas.tapered_requested.connect(self._on_canvas_tapered_requested)
        self.canvas.load_requested.connect(self._on_canvas_load_requested)
        self.canvas.load_selected.connect(self._on_canvas_load_selected)
        self.canvas.manage_loads_requested.connect(self.open_manage_loads_dialog)
        self.canvas.active_section_changed.connect(self._on_canvas_active_section_changed)
        self.canvas.joint_lap_requested.connect(self._on_canvas_joint_lap_requested)
        self.canvas.merge_requested.connect(self.open_merge_beams_dialog)

        # Global CAD Keyboard Shortcuts (F8 Ortho, F7 Grid, Del Delete)
        from PyQt6.QtGui import QKeySequence, QShortcut
        QShortcut(QKeySequence("F8"), self, activated=lambda: self.canvas.set_ortho_mode(not self.canvas.ortho_mode))
        QShortcut(QKeySequence("F7"), self, activated=lambda: self.canvas.set_grid_visibility(not self.canvas.show_grid))
        QShortcut(QKeySequence(Qt.Key.Key_Delete), self, activated=self.canvas.delete_selected)
        QShortcut(QKeySequence(Qt.Key.Key_Backspace), self, activated=self.canvas.delete_selected)

        # Global Undo/Redo Shortcuts (Ctrl+Z, Ctrl+Y, Ctrl+Shift+Z)
        self.shortcut_undo = QShortcut(QKeySequence("Ctrl+Z"), self)
        self.shortcut_undo.setContext(Qt.ShortcutContext.ApplicationShortcut)
        self.shortcut_undo.activated.connect(self.undo_manager.undo)

        self.shortcut_redo_y = QShortcut(QKeySequence("Ctrl+Y"), self)
        self.shortcut_redo_y.setContext(Qt.ShortcutContext.ApplicationShortcut)
        self.shortcut_redo_y.activated.connect(self.undo_manager.redo)

        self.shortcut_redo_shift_z = QShortcut(QKeySequence("Ctrl+Shift+Z"), self)
        self.shortcut_redo_shift_z.setContext(Qt.ShortcutContext.ApplicationShortcut)
        self.shortcut_redo_shift_z.activated.connect(self.undo_manager.redo)

        # Run initial analysis so the app starts fully loaded and ready
        self.run_analysis()


    def _apply_global_style(self):
        """Applies a sleek, dark engineering workstation theme."""
        self.setStyleSheet("""
            QMainWindow {
                background-color: #111827;
            }
            QToolBar {
                background-color: #1F2937;
                border-bottom: 1px solid #374151;
                padding: 4px;
                spacing: 6px;
            }
            QToolButton {
                background-color: #374151;
                color: #F3F4F6;
                border-radius: 4px;
                padding: 5px 10px;
                font-weight: bold;
                font-size: 11px;
            }
            QToolButton:hover {
                background-color: #4B5563;
            }
            QTabWidget::pane {
                border: 1px solid #374151;
                background-color: #1E222A;
            }
            QTabBar::tab {
                background-color: #1F2937;
                color: #9CA3AF;
                padding: 8px 16px;
                font-weight: bold;
                border-top-left-radius: 4px;
                border-top-right-radius: 4px;
                margin-right: 2px;
            }
            QTabBar::tab:selected {
                background-color: #374151;
                color: #FFFFFF;
                border-bottom: 2px solid #3B82F6;
            }
            QTableWidget {
                background-color: #1A202C;
                color: #E2E8F0;
                gridline-color: #2D3748;
                border: none;
                font-size: 11px;
                selection-background-color: #2563EB;
                selection-color: #FFFFFF;
            }
            QHeaderView::section {
                background-color: #2D3748;
                color: #A0AEC0;
                padding: 6px;
                font-weight: bold;
                border: 1px solid #1A202C;
                font-size: 11px;
            }
            QDockWidget {
                color: #F3F4F6;
                font-weight: bold;
            }
            QDockWidget::title {
                background-color: #1F2937;
                padding: 6px;
                border-bottom: 1px solid #374151;
            }
            QStatusBar {
                background-color: #1F2937;
                color: #9CA3AF;
                border-top: 1px solid #374151;
                font-size: 11px;
            }
            QMenuBar {
                background-color: #1F2937;
                color: #E5E7EB;
                border-bottom: 1px solid #374151;
            }
            QMenuBar::item:selected {
                background-color: #374151;
            }
            QMenu {
                background-color: #1F2937;
                color: #E5E7EB;
                border: 1px solid #374151;
            }
            QMenu::item:selected {
                background-color: #2563EB;
            }
        """)

    def _init_ui(self):
        # 1. Central Tabs & Widgets first
        self.tabs = QTabWidget()

        # Tab 1: 2D Drafting Canvas
        self.canvas = StructuralCanvas(self)
        self.tabs.addTab(self.canvas, "📐 2D Frame Canvas")

        # Tab 2: FEA Diagrams
        self.diagram_view = DiagramView(self)
        self.tabs.addTab(self.diagram_view, "📊 FEA Diagrams (N, V, M)")

        # Tab 3: Reinforcement Schedule Table
        self.table_schedule = QTableWidget()
        self._init_schedule_table()
        self.tabs.addTab(self.table_schedule, "📋 Reinforcement Schedule (TS 500 / TBDY 2018)")

        # Tab 4: Section Detailing Viewer
        self.section_view = SectionDetailView(self)
        self.section_view.member_selected.connect(self._on_section_view_member_selected)
        self.tabs.addTab(self.section_view, "🧱 RC Cross-Section & Detailing")

        self.setCentralWidget(self.tabs)

        # 2. Right Dock: AI Copilot Panel
        self.dock_copilot = QDockWidget("AI Structural Copilot (NVIDIA NIM)", self)
        self.dock_copilot.setAllowedAreas(Qt.DockWidgetArea.LeftDockWidgetArea | Qt.DockWidgetArea.RightDockWidgetArea)
        self.copilot_panel = CopilotPanel(self.copilot, self)
        self.dock_copilot.setWidget(self.copilot_panel)
        self.dock_copilot.setMinimumWidth(380)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.dock_copilot)

        # 3. Menu Bar
        self._create_menus()

        # 4. Main Tool Bar
        self._create_toolbar()

        # 5. Status Bar
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)

        self.lbl_coord = QLabel("X: 0.00 m, Y: 0.00 m")
        self.lbl_coord.setStyleSheet("color: #60A5FA; font-weight: bold; margin-right: 15px;")
        self.status_bar.addPermanentWidget(self.lbl_coord)

        self.lbl_code = QLabel("TS 500 (2000) & TBDY 2018 | NVIDIA NIM")
        self.lbl_code.setStyleSheet("color: #10B981; font-weight: bold; margin-right: 10px;")
        self.status_bar.addPermanentWidget(self.lbl_code)

        self.status_bar.showMessage("Ready. Select or draw structural elements, then run analysis (F5).")

    def _create_menus(self):
        menubar = self.menuBar()

        # File Menu
        menu_file = menubar.addMenu("&File")
        act_new = QAction("&New Frame", self)
        act_new.setShortcut(QKeySequence.StandardKey.New)
        act_new.triggered.connect(self.new_frame)
        menu_file.addAction(act_new)

        act_open = QAction("&Open Project JSON...", self)
        act_open.setShortcut(QKeySequence.StandardKey.Open)
        act_open.triggered.connect(self.open_project_json)
        menu_file.addAction(act_open)

        act_save = QAction("&Save Project JSON...", self)
        act_save.setShortcut(QKeySequence.StandardKey.Save)
        act_save.triggered.connect(self.save_project_json)
        menu_file.addAction(act_save)

        act_export_csv = QAction("Export Schedule to &CSV (Excel)...", self)
        act_export_csv.triggered.connect(self.export_schedule_csv)
        menu_file.addAction(act_export_csv)

        act_export_pdf = QAction("📄 Resmi Statik Hesap Raporu (PDF)...", self)
        act_export_pdf.triggered.connect(self.export_pdf_report)
        menu_file.addAction(act_export_pdf)

        act_export_html = QAction("🌐 Statik Hesap Raporu (HTML)...", self)
        act_export_html.triggered.connect(self.export_html_report)
        menu_file.addAction(act_export_html)

        act_export_dxf_sheet = QAction("📐 Donatı Açılım Paftası (AutoCAD DXF)...", self)
        act_export_dxf_sheet.triggered.connect(self.export_dxf_pafta)
        menu_file.addAction(act_export_dxf_sheet)

        menu_file.addSeparator()

        act_import_dxf = QAction("Import AutoCAD &DXF...", self)
        act_import_dxf.triggered.connect(self.import_dxf_file)
        menu_file.addAction(act_import_dxf)

        menu_file.addSeparator()
        act_exit = QAction("E&xit", self)
        act_exit.setShortcut(QKeySequence.StandardKey.Quit)
        act_exit.triggered.connect(self.close)
        menu_file.addAction(act_exit)

        # Edit Menu (Undo, Redo, Delete)
        menu_edit = menubar.addMenu("&Edit")
        self.act_undo = QAction("&Geri Al (Undo)", self)
        self.act_undo.setShortcut(QKeySequence.StandardKey.Undo)
        self.act_undo.setShortcutContext(Qt.ShortcutContext.ApplicationShortcut)
        self.act_undo.setEnabled(False)
        self.act_undo.triggered.connect(self.undo_manager.undo)
        menu_edit.addAction(self.act_undo)

        self.act_redo = QAction("&Yinele (Redo)", self)
        self.act_redo.setShortcut(QKeySequence.StandardKey.Redo)
        self.act_redo.setShortcutContext(Qt.ShortcutContext.ApplicationShortcut)
        self.act_redo.setEnabled(False)
        self.act_redo.triggered.connect(self.undo_manager.redo)
        menu_edit.addAction(self.act_redo)

        menu_edit.addSeparator()

        act_del = QAction("🗑️ &Delete Selected", self)
        act_del.setShortcut(QKeySequence(Qt.Key.Key_Delete))
        act_del.triggered.connect(self.canvas.delete_selected)
        menu_edit.addAction(act_del)

        act_merge = QAction("🔗 Merge Adjacent &Beams...", self)
        act_merge.triggered.connect(lambda: self.open_merge_beams_dialog())
        menu_edit.addAction(act_merge)

        # Examples Menu
        menu_examples = menubar.addMenu("&Examples")
        act_ex1 = QAction("1-Bay Portal Frame (Single Story)", self)
        act_ex1.triggered.connect(lambda: self.load_preset_model(create_portal_frame()))
        menu_examples.addAction(act_ex1)

        act_ex2 = QAction("2-Story 2-Bay Multi-Story Frame", self)
        act_ex2.triggered.connect(lambda: self.load_preset_model(create_two_story_frame()))
        menu_examples.addAction(act_ex2)

        act_ex3 = QAction("Multi-Section Beam Portal Frame (T-Flange / Haunch)", self)
        act_ex3.triggered.connect(lambda: self.load_preset_model(create_multi_section_beam_frame()))
        menu_examples.addAction(act_ex3)

        act_ex4 = QAction("Tapered (-kx / +kx) Cantilever & Haunch Frame", self)
        act_ex4.triggered.connect(lambda: self.load_preset_model(create_tapered_cantilever_frame()))
        menu_examples.addAction(act_ex4)

        act_ex5 = QAction("Triangular Cross-Section Roof Rafter Frame", self)
        act_ex5.triggered.connect(lambda: self.load_preset_model(create_triangular_beam_frame()))
        menu_examples.addAction(act_ex5)

        act_ex6 = QAction("Advanced Loads & Combinations Showcase (Triangular, Span P, Mz, Trapezoidal)", self)
        act_ex6.triggered.connect(lambda: self.load_preset_model(create_complex_loads_showcase_frame()))
        menu_examples.addAction(act_ex6)

        # Modeling Menu
        menu_model = menubar.addMenu("&Model")
        act_add_node = QAction("Add &Node...", self)
        act_add_node.triggered.connect(self.add_node_dialog)
        menu_model.addAction(act_add_node)

        act_add_element = QAction("Add &Member (Beam/Column)...", self)
        act_add_element.triggered.connect(self.add_element_dialog)
        menu_model.addAction(act_add_element)

        act_multi_sec = QAction("Configure Multi-Section &Beam...", self)
        act_multi_sec.triggered.connect(lambda: self.open_multi_section_dialog())
        menu_model.addAction(act_multi_sec)

        act_taper = QAction("Configure Tapered / Slope (kx) &Member...", self)
        act_taper.triggered.connect(lambda: self.open_tapered_dialog())
        menu_model.addAction(act_taper)

        act_joint_lap = QAction("Configure &Joint Seating & Lap Splice (TBDY)...", self)
        act_joint_lap.triggered.connect(lambda: self.open_joint_lap_dialog())
        menu_model.addAction(act_joint_lap)

        act_merge_beams = QAction("Merge Adjacent &Beams (Kirişleri Birleştir)...", self)
        act_merge_beams.triggered.connect(lambda: self.open_merge_beams_dialog())
        menu_model.addAction(act_merge_beams)

        act_add_support = QAction("Assign &Support...", self)
        act_add_support.triggered.connect(self.add_support_dialog)
        menu_model.addAction(act_add_support)

        act_add_load = QAction("Assign &Loads...", self)
        act_add_load.triggered.connect(self.add_load_dialog)
        menu_model.addAction(act_add_load)

        act_manage_loads = QAction("📋 Manage & Delete Loads (Yükleri Yönet & Sil)...", self)
        act_manage_loads.triggered.connect(self.open_manage_loads_dialog)
        menu_model.addAction(act_manage_loads)

        act_soil_spring = QAction("Configure Soil &Springs (Winkler)...", self)
        act_soil_spring.triggered.connect(self.open_soil_spring_dialog)
        menu_model.addAction(act_soil_spring)

        # Wizards Menu
        menu_wizards = menubar.addMenu("&Wizards")
        act_wiz_frame = QAction("🏗️ Parametric Frame &Generator Wizard...", self)
        act_wiz_frame.triggered.connect(self.open_frame_generator_wizard)
        menu_wizards.addAction(act_wiz_frame)

        act_wiz_slab = QAction("📐 Slab Tributary &Load Transfer Wizard...", self)
        act_wiz_slab.triggered.connect(self.open_slab_load_wizard)
        menu_wizards.addAction(act_wiz_slab)

        # Analysis Menu
        menu_analysis = menubar.addMenu("&Analysis")
        act_run = QAction("&Run Structural Analysis", self)
        act_run.setShortcut("F5")
        act_run.triggered.connect(self.run_analysis)
        menu_analysis.addAction(act_run)

        act_modal = QAction("🌊 Run Dynamic &Modal Analysis (TBDY 2018)...", self)
        act_modal.triggered.connect(self.open_dynamic_modal_dialog)
        menu_analysis.addAction(act_modal)

        act_toggle_cracked = QAction("⚡ Toggle &Cracked Section Stiffness ((EI)e)...", self)
        act_toggle_cracked.triggered.connect(self.toggle_cracked_sections)
        menu_analysis.addAction(act_toggle_cracked)

        # AI Copilot Menu
        menu_ai = menubar.addMenu("&AI Copilot")
        act_ai_report = QAction("Generate Engineering &Audit Report", self)
        act_ai_report.triggered.connect(lambda: self.copilot_panel.generate_report())
        menu_ai.addAction(act_ai_report)

        act_ai_vision = QAction("Analyze Frame &Sketch (Vision)...", self)
        act_ai_vision.triggered.connect(lambda: self.copilot_panel.upload_and_analyze_sketch())
        menu_ai.addAction(act_ai_vision)

        menu_ai.addSeparator()
        act_settings = QAction("&NVIDIA NIM API Settings...", self)
        act_settings.triggered.connect(self.open_settings)
        menu_ai.addAction(act_settings)

    def _create_toolbar(self):
        # Row 1: File, Analysis, Combination & Wizards Toolbar
        tb_main = QToolBar("File & Analysis Toolbar", self)
        tb_main.setMovable(False)
        self.addToolBar(tb_main)

        btn_new = tb_main.addAction("📄 New")
        btn_new.triggered.connect(self.new_frame)

        btn_open = tb_main.addAction("📂 Open")
        btn_open.triggered.connect(self.open_project_json)

        btn_save = tb_main.addAction("💾 Save")
        btn_save.triggered.connect(self.save_project_json)

        tb_main.addSeparator()

        self.btn_undo = tb_main.addAction("↩️ Geri Al")
        self.btn_undo.setToolTip("Geri Al (Ctrl+Z)")
        self.btn_undo.setEnabled(False)
        self.btn_undo.triggered.connect(self.undo_manager.undo)

        self.btn_redo = tb_main.addAction("↪️ Yinele")
        self.btn_redo.setToolTip("Yinele (Ctrl+Y)")
        self.btn_redo.setEnabled(False)
        self.btn_redo.triggered.connect(self.undo_manager.redo)

        tb_main.addSeparator()

        btn_csv = tb_main.addAction("📊 Export CSV")
        btn_csv.triggered.connect(self.export_schedule_csv)

        btn_dxf = tb_main.addAction("📐 DXF Import")
        btn_dxf.triggered.connect(self.import_dxf_file)

        btn_pdf = tb_main.addAction("📄 PDF Rapor")
        btn_pdf.triggered.connect(self.export_pdf_report)

        btn_pafta = tb_main.addAction("📐 DXF Pafta")
        btn_pafta.triggered.connect(self.export_dxf_pafta)

        tb_main.addSeparator()

        lbl_comb = QLabel(" Combo: ")
        lbl_comb.setStyleSheet("color: #E5E7EB; font-weight: bold; margin-left: 4px;")
        tb_main.addWidget(lbl_comb)

        self.combo_combination = QComboBox()
        self.combo_combination.setStyleSheet("""
            QComboBox {
                background-color: #1F2937;
                color: #38BDF8;
                padding: 4px 8px;
                border-radius: 4px;
                font-weight: bold;
                min-width: 170px;
            }
        """)
        for comb_name in LOAD_COMBINATIONS.keys():
            self.combo_combination.addItem(comb_name)
        self.combo_combination.setCurrentText(self.model.active_combination)
        self.combo_combination.currentTextChanged.connect(self._on_combination_changed)
        tb_main.addWidget(self.combo_combination)

        tb_main.addSeparator()

        btn_run = tb_main.addAction("▶ Run Analysis (F5)")
        btn_run.triggered.connect(self.run_analysis)
        btn_run_widget = tb_main.widgetForAction(btn_run)
        if btn_run_widget:
            btn_run_widget.setStyleSheet("background-color: #10B981; color: white; font-weight: bold;")

        self.act_cracked_toggle = tb_main.addAction("🧱 Kesit: Brüt (EI)₀")
        self.act_cracked_toggle.setToolTip("Toggle Cracked Section Effective Stiffness (TBDY 2018 Tablo 4.2: 0.35EI Beams, 0.70EI Columns)")
        self.act_cracked_toggle.triggered.connect(self.toggle_cracked_sections)
        self.btn_cracked_widget = tb_main.widgetForAction(self.act_cracked_toggle)
        if self.btn_cracked_widget:
            self.btn_cracked_widget.setStyleSheet("background-color: #374151; color: #E5E7EB; font-weight: bold;")

        btn_modal = tb_main.addAction("🌊 Modal Analiz")
        btn_modal.setToolTip("TBDY 2018 Özdeğer Dinamik Analizi, Tepki Spektrumu & Mod Şekilleri")
        btn_modal.triggered.connect(self.open_dynamic_modal_dialog)
        btn_modal_widget = tb_main.widgetForAction(btn_modal)
        if btn_modal_widget:
            btn_modal_widget.setStyleSheet("background-color: #0284C7; color: white; font-weight: bold;")

        tb_main.addSeparator()

        btn_frame_wiz = tb_main.addAction("🏗️ Çerçeve Sihirbazı")
        btn_frame_wiz.setToolTip("Parametrik Çok Katlı & Çok Açıklıklı Çerçeve Sihirbazı")
        btn_frame_wiz.triggered.connect(self.open_frame_generator_wizard)

        btn_slab_wiz = tb_main.addAction("📐 Döşeme Yükleri")
        btn_slab_wiz.setToolTip("Döşeme Yüklerini Kirişlere 45° Kırılma Çizgisiyle Dağıt (Üçgen & Yamuk)")
        btn_slab_wiz.triggered.connect(self.open_slab_load_wizard)

        btn_spring = tb_main.addAction("🌱 Zemin Yayları")
        btn_spring.setToolTip("Winkler Elastik Zemin Yayları (Soil-Structure Interaction)")
        btn_spring.triggered.connect(self.open_soil_spring_dialog)

        tb_main.addSeparator()

        btn_fit = tb_main.addAction("🔍 Fit View")
        btn_fit.triggered.connect(self.canvas.zoom_to_fit)

        btn_ai_report = tb_main.addAction("🤖 AI Audit Report")
        btn_ai_report.triggered.connect(lambda: self.copilot_panel.generate_report())
        btn_ai_widget = tb_main.widgetForAction(btn_ai_report)
        if btn_ai_widget:
            btn_ai_widget.setStyleSheet("background-color: #6366F1; color: white; font-weight: bold;")

        # --- Row 2: AutoCAD-Style CAD Drafting & Modeling Toolbar ---
        self.addToolBarBreak()
        tb_cad = QToolBar("CAD & Modeling Toolbar", self)
        tb_cad.setMovable(False)
        self.addToolBar(tb_cad)

        tool_group = QActionGroup(self)
        tool_group.setExclusive(True)

        self.act_tool_select = tb_cad.addAction("👆 Seç")
        self.act_tool_select.setCheckable(True)
        self.act_tool_select.setChecked(True)
        self.act_tool_select.setToolTip("AutoCAD Seçim & Pan Modu (Önceki seçimleri temizlemek için boşluğa veya Esc'ye basın)")
        self.act_tool_select.triggered.connect(lambda: self.set_cad_mode("select"))
        tool_group.addAction(self.act_tool_select)

        self.act_tool_beam = tb_cad.addAction("➕ Kiriş Çiz")
        self.act_tool_beam.setCheckable(True)
        self.act_tool_beam.setToolTip("Kiriş Çizim Modu (Tab tuşu ile Uzunluk ve Açı girin, Enter ile onaylayın, Esc veya Sağ Tık ile bitirin)")
        self.act_tool_beam.triggered.connect(lambda: self.set_cad_mode("draw_beam"))
        tool_group.addAction(self.act_tool_beam)

        self.act_tool_column = tb_cad.addAction("➕ Kolon Çiz")
        self.act_tool_column.setCheckable(True)
        self.act_tool_column.setToolTip("Kolon Çizim Modu (Düşey elemanlar için Tab ile boy/açı girilebilir)")
        self.act_tool_column.triggered.connect(lambda: self.set_cad_mode("draw_column"))
        tool_group.addAction(self.act_tool_column)

        self.act_tool_tapered = tb_cad.addAction("📐 Kamalı Çiz")
        self.act_tool_tapered.setCheckable(True)
        self.act_tool_tapered.setToolTip("Kamalı / Yamuk Kiriş Çizim Modu (+kx/-kx eğimli, üstü düz veya altı düz)")
        self.act_tool_tapered.triggered.connect(lambda: self.set_cad_mode("draw_tapered"))
        tool_group.addAction(self.act_tool_tapered)

        self.combo_taper_preset = QComboBox()
        self.combo_taper_preset.setStyleSheet("""
            QComboBox {
                background-color: #374151;
                color: #FBBF24;
                padding: 3px 6px;
                border-radius: 4px;
                font-weight: bold;
                min-width: 140px;
            }
        """)
        self.combo_taper_preset.addItems([
            "Üst Düz, Altı Kamalı (+kx: 400→700)",
            "Üst Düz, Altı Kamalı (-kx: 700→400)",
            "Alt Düz, Üstü Kamalı (+kx: 300→700)",
            "Alt Düz, Üstü Kamalı (-kx: 700→300)",
            "Üst Düz, Çift Kamalı (700→450→700)",
            "Simetrik Çift Eğimli (400→800)",
            "⚙️ Özel Kamalı Ayarla..."
        ])
        self.combo_taper_preset.activated.connect(self._on_taper_preset_selected)
        tb_cad.addWidget(self.combo_taper_preset)

        self.btn_apply_taper_to_selected = tb_cad.addAction("⚡ Seçiliyi Kamalı Yap")
        self.btn_apply_taper_to_selected.setToolTip("Seçili kirişi açılır listedeki şablona göre (altı/üstü kamalı) derhal dönüştürür")
        self.btn_apply_taper_to_selected.triggered.connect(self.apply_taper_preset_to_selected)

        self.btn_clear_taper_selected = tb_cad.addAction("↺ Düz Yap")
        self.btn_clear_taper_selected.setToolTip("Seçili kirişin kamasını kaldırır ve standart prizmatik düz kirişe dönüştürür")
        self.btn_clear_taper_selected.triggered.connect(self.clear_taper_on_selected)

        self.act_tool_node = tb_cad.addAction("⚪ Düğüm Ekle")
        self.act_tool_node.setCheckable(True)
        self.act_tool_node.setToolTip("Serbest veya Grid/Ortho hizalı Düğüm Noktası ekle")
        self.act_tool_node.triggered.connect(lambda: self.set_cad_mode("draw_node"))
        tool_group.addAction(self.act_tool_node)

        # Silme Aracı
        self.act_tool_delete = tb_cad.addAction("🗑️ Sil [Del]")
        self.act_tool_delete.setToolTip("Seçili yükü, kirişi, kolonu veya düğüm noktasını sil (Del / Backspace)")
        self.act_tool_delete.triggered.connect(self.canvas.delete_selected)

        # Kirişleri Birleştir
        self.btn_merge_beams = tb_cad.addAction("🔗 Kirişleri Birleştir")
        self.btn_merge_beams.setToolTip("Seçili iki bitişik kirişi üstten, alttan veya merkezden hizalayarak tek bir kiriş olarak birleştirir")
        self.btn_merge_beams.triggered.connect(lambda: self.open_merge_beams_dialog())

        tb_cad.addSeparator()

        # CAD Snapping & Modes (Ortho, Polar, Grid, Snap)
        self.act_ortho = tb_cad.addAction("📐 Ortho [F8]")
        self.act_ortho.setCheckable(True)
        self.act_ortho.setChecked(False)
        self.act_ortho.setToolTip("Ortho Modu: Çizimi 0°, 90°, 180°, 270° eksenlerine kilitler (Kısayol: F8)")
        self.act_ortho.toggled.connect(self._on_ortho_toggled)

        lbl_polar = QLabel(" 🧭 Açı:")
        lbl_polar.setStyleSheet("color: #E5E7EB; font-weight: bold; margin-left: 2px;")
        tb_cad.addWidget(lbl_polar)

        self.combo_polar = QComboBox()
        self.combo_polar.setStyleSheet("""
            QComboBox {
                background-color: #374151;
                color: #34D399;
                padding: 3px 6px;
                border-radius: 4px;
                font-weight: bold;
                min-width: 100px;
            }
        """)
        self.combo_polar.addItems([
            "Polar: 45° (0, 45, 90, 135...)",
            "Polar: 30° (0, 30, 60, 90...)",
            "Polar: 15°",
            "Polar: Kapalı"
        ])
        self.combo_polar.currentTextChanged.connect(self._on_polar_combo_changed)
        tb_cad.addWidget(self.combo_polar)

        self.act_grid = tb_cad.addAction("📏 Grid [F7]")
        self.act_grid.setCheckable(True)
        self.act_grid.setChecked(True)
        self.act_grid.setToolTip("Grid Izgara Görünürlüğü (Kısayol: F7)")
        self.act_grid.toggled.connect(self._on_grid_toggled)

        lbl_snap = QLabel(" 🧲 Snap:")
        lbl_snap.setStyleSheet("color: #E5E7EB; font-weight: bold; margin-left: 2px;")
        tb_cad.addWidget(lbl_snap)

        self.combo_snap = QComboBox()
        self.combo_snap.setStyleSheet("""
            QComboBox {
                background-color: #374151;
                color: #60A5FA;
                padding: 3px 6px;
                border-radius: 4px;
                font-weight: bold;
                min-width: 90px;
            }
        """)
        self.combo_snap.addItems([
            "Snap: 0.50 m",
            "Snap: 0.25 m",
            "Snap: 0.10 m",
            "Snap: 1.00 m",
            "Snap: Kapalı"
        ])
        self.combo_snap.currentTextChanged.connect(self._on_snap_combo_changed)
        tb_cad.addWidget(self.combo_snap)

        tb_cad.addSeparator()

        btn_supp = tb_cad.addAction("⚓ Mesnet")
        btn_supp.setToolTip("Mesnet Tanımla (Sabit, Kayan, Ankastre, Serbest)")
        btn_supp.triggered.connect(self.add_support_dialog)

        btn_load = tb_cad.addAction("🔻 Yük")
        btn_load.setToolTip("Noktasal / Düzgün Yayılı Yük Ata")
        btn_load.triggered.connect(self.add_load_dialog)

        btn_manage_loads = tb_cad.addAction("📋 Yükleri Yönet / Sil")
        btn_manage_loads.setToolTip("Modeldeki tüm yayılı ve noktasal yükleri tablo halinde listeler ve tek tıkla silmenizi sağlar")
        btn_manage_loads.triggered.connect(self.open_manage_loads_dialog)

        tb_cad.addSeparator()

        lbl_sec = QLabel(" Section: ")
        lbl_sec.setStyleSheet("color: #E5E7EB; font-weight: bold; margin-left: 4px;")
        tb_cad.addWidget(lbl_sec)

        self.combo_active_sec = QComboBox()
        self.combo_active_sec.setStyleSheet("""
            QComboBox {
                background-color: #374151;
                color: #FFFFFF;
                padding: 4px 8px;
                border-radius: 4px;
                font-weight: bold;
                min-width: 140px;
            }
        """)
        catalog = get_standard_sections_catalog()
        for cat_name in catalog.keys():
            self.combo_active_sec.addItem(cat_name)
        self.combo_active_sec.setCurrentText("K30/60")
        self.combo_active_sec.currentTextChanged.connect(self._on_active_section_combo_changed)
        tb_cad.addWidget(self.combo_active_sec)

        btn_assign_sec = tb_cad.addAction("⚡ Assign")
        btn_assign_sec.triggered.connect(self.assign_active_section_to_selected)

        btn_manage_sec = tb_cad.addAction("🧱 Kesitler...")
        btn_manage_sec.triggered.connect(self.open_section_manager)

        btn_multi_sec = tb_cad.addAction("📐 Çoklu Kesit...")
        btn_multi_sec.setToolTip("Kiriş açıklığında değişken kesitler (Sol Mesnet, Açıklık, Sağ Mesnet)")
        btn_multi_sec.triggered.connect(lambda: self.open_multi_section_dialog())

        btn_taper = tb_cad.addAction("📐 Kamalı Yap...")
        btn_taper.setToolTip("Seçili kirişi altı kamalı, üstü kamalı veya çift guseli yapın / parametreleri düzenleyin")
        btn_taper.triggered.connect(lambda: self.open_tapered_dialog())

        btn_joint_lap = tb_cad.addAction("🔗 Birleşim & Ek...")
        btn_joint_lap.setToolTip("Kiriş-kolon oturma boyu, 90° kanca ve bindirme boyu (TBDY 2018)")
        btn_joint_lap.triggered.connect(lambda: self.open_joint_lap_dialog())


    def _init_schedule_table(self):
        """Initializes the TS 500 and TBDY 2018 reinforcement schedule table with explicit capacity columns."""
        headers = [
            "Member", "Type", "Section (mm)", "Length (m)",
            "Sagging (+M) kNm", "Bottom Rebar (As)",
            "Hogging (-M) kNm", "Top Rebar (As)",
            "Cap. Mr (kNm)",
            "Shear Vd (kN)", "Cap. Vr (kN)", "Web Vmax (kN)",
            "Stirrups (TS 500 / TBDY 2018)",
            "D/C Ratio",
            "Conf. Lc (mm)", "Axial Ratio (Nd/Ac*fck)", "Defl. (mm)", "Status"
        ]
        self.table_schedule.setColumnCount(len(headers))
        self.table_schedule.setHorizontalHeaderLabels(headers)
        self.table_schedule.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.table_schedule.horizontalHeader().setStretchLastSection(True)
        self.table_schedule.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table_schedule.itemSelectionChanged.connect(self._on_table_selection_changed)

    # --- Structural Actions ---
    def run_analysis(self):
        """Executes matrix stiffness solver and deterministic RC design."""
        analyzer = StructuralAnalyzer(self.model)
        self.analysis_result = analyzer.solve()

        if not self.analysis_result.success:
            if not os.environ.get("PYTEST_CURRENT_TEST"):
                QMessageBox.warning(self, "Analysis Failed", self.analysis_result.error_message)
            self.status_bar.showMessage(f"Analysis failed: {self.analysis_result.error_message}")
            return

        # Update Diagram View
        self.diagram_view.set_data(self.model, self.analysis_result)

        # Update Schedule Table
        self._populate_schedule_table()

        # Update AI Copilot context
        self.copilot_panel.set_context(self.model, self.analysis_result)

        # Update Section View with all designed members
        first_el_id = next(iter(self.analysis_result.design_summaries.keys()), None)
        if first_el_id is not None:
            self.section_view.set_all_summaries(self.analysis_result.design_summaries, first_el_id)

        self.canvas.update()
        num_mems = len(self.analysis_result.design_summaries)
        num_fails = sum(1 for d in self.analysis_result.design_summaries.values() if d.overall_status == "FAIL")
        if num_fails > 0:
            self.status_bar.showMessage(
                f"⚠️ Analiz tamamlandı. {num_mems} elemandan {num_fails} tanesinde YETERSİZLİK (FAIL) tespit edildi! Detaylar için Donatı Tablosu veya Kesit Detayını inceleyin."
            )
        else:
            self.status_bar.showMessage(
                f"Analysis successfully solved! {num_mems} members designed strictly according to TS 500 & TBDY 2018 (All PASS)."
            )

    def _populate_schedule_table(self):
        if not self.analysis_result or not self.analysis_result.success:
            return

        summaries = self.analysis_result.design_summaries
        self.table_schedule.setRowCount(len(summaries))

        for row, (el_id, des) in enumerate(summaries.items()):
            # Values
            if getattr(des, "is_tapered", False):
                sign_k = f"+{des.slope_k:.3f}" if des.slope_k >= 0 else f"{des.slope_k:.3f}"
                sec_str = f"{des.section.b:.0f}x({des.h_start:.0f}→{des.h_end:.0f}) k={sign_k}"
                top_bar_left = des.left_support_design.selected_rebar.notation if des.left_support_design.selected_rebar else "None"
                top_bar_right = des.right_support_design.selected_rebar.notation if des.right_support_design.selected_rebar else "None"
                top_bar = f"L:{top_bar_left} / R:{top_bar_right}"
                top_as = f"L:{des.left_support_design.As_design:.0f} R:{des.right_support_design.As_design:.0f} mm²"
            elif getattr(des, "is_multi_section", False):
                sec_str = f"Sol:{des.section_left.name} | Aç:{des.section_mid.name} | Sağ:{des.section_right.name}"
                top_bar_left = des.left_support_design.selected_rebar.notation if des.left_support_design.selected_rebar else "None"
                top_bar_right = des.right_support_design.selected_rebar.notation if des.right_support_design.selected_rebar else "None"
                top_bar = f"Sol:{top_bar_left} / Sağ:{top_bar_right}"
                top_as = f"L:{des.left_support_design.As_design:.0f} R:{des.right_support_design.As_design:.0f} mm²"
            else:
                sec_str = f"{des.section.b:.0f} x {des.section.h:.0f}"
                top_bar = des.left_support_design.selected_rebar.notation if des.left_support_design.selected_rebar else "None"
                top_as = f"{des.left_support_design.As_design:.0f} mm²"

            bot_bar = des.span_design.selected_rebar.notation if des.span_design.selected_rebar else "None"
            bot_as = f"{des.span_design.As_design:.0f} mm²"
            stirrup = des.shear_design.selected_stirrup.notation if des.shear_design.selected_stirrup else "None"

            axial_ratio_str = f"{des.axial_load_ratio:.3f}" if des.element_type == "column" else "-"
            defl_str = f"{des.max_deflection_mm:.2f}"

            m_type = des.element_type.capitalize()
            if getattr(des, "is_tapered", False):
                m_type += " (Tapered)"
            elif getattr(des, "is_multi_section", False):
                m_type += " (Multi)"

            # Capacities and Demand/Capacity Ratios
            mr_val = des.M_r_max
            vr_val = des.V_r
            vmax_val = des.V_max_crushing
            dcr_val = des.governing_dcr

            if des.overall_status == "FAIL":
                short_r = getattr(des, "fail_reason_short", "")
                status_display = f"FAIL: {short_r}" if short_r else "FAIL"
            else:
                status_display = "PASS"

            items = [
                f"E{el_id}",
                m_type,
                sec_str,
                f"{des.length_m:.2f}",
                f"{des.M_span:.1f}",
                f"{bot_bar} ({bot_as})",
                f"{max(abs(des.M_left), abs(des.M_right)):.1f}",
                f"{top_bar} ({top_as})",
                f"{mr_val:.1f}",
                f"{des.V_max:.1f}",
                f"{vr_val:.1f}",
                f"{vmax_val:.1f}",
                stirrup,
                f"{dcr_val:.1f}%",
                f"{des.shear_design.l_conf:.0f}",
                axial_ratio_str,
                defl_str,
                status_display,
            ]

            status_col = len(items) - 1
            for col, val in enumerate(items):
                table_item = QTableWidgetItem(val)
                table_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

                # Custom column styling
                if col == 8:  # Cap. Mr (kNm)
                    table_item.setForeground(QColor("#38BDF8"))
                    table_item.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
                elif col == 10:  # Cap. Vr (kN)
                    table_item.setForeground(QColor("#A78BFA"))
                    table_item.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
                elif col == 11:  # Web Vmax (kN)
                    table_item.setForeground(QColor("#94A3B8"))
                elif col == 13:  # D/C Ratio
                    if dcr_val <= 100.0:
                        table_item.setForeground(QColor("#10B981"))
                    else:
                        table_item.setForeground(QColor("#EF4444"))
                    table_item.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
                elif col == status_col:  # Status
                    if des.overall_status == "PASS":
                        table_item.setForeground(QColor("#10B981"))
                        table_item.setToolTip("TS 500 ve TBDY 2018 taşıma gücü ve detaylandırma koşulları sağlandı.")
                    else:
                        table_item.setForeground(QColor("#EF4444"))
                        tip_lines = ["⚠️ YETERSİZLİK / BAŞARISIZLIK SEBEPLERİ (FAIL):"]
                        reasons = getattr(des, "fail_reasons", [])
                        if reasons:
                            for r in reasons:
                                tip_lines.append(f"• {r}")
                        else:
                            tip_lines.append(f"• {status_display}")
                        table_item.setToolTip("\n".join(tip_lines))
                    table_item.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))

                self.table_schedule.setItem(row, col, table_item)

        # Automatically size status column to fit the failure reason nicely
        self.table_schedule.resizeColumnToContents(self.table_schedule.columnCount() - 1)


    def _on_table_selection_changed(self):
        selected_rows = self.table_schedule.selectedIndexes()
        if not selected_rows or not self.analysis_result:
            return
        row = selected_rows[0].row()
        el_ids = list(self.analysis_result.design_summaries.keys())
        if 0 <= row < len(el_ids):
            el_id = el_ids[row]
            des = self.analysis_result.design_summaries[el_id]
            self.section_view.set_all_summaries(self.analysis_result.design_summaries, el_id)
            self.canvas.selected_element_id = el_id
            self.canvas.update()
            self.copilot_panel.set_context(self.model, self.analysis_result, des)

    def _on_element_selected(self, el_id: int):
        if not self.analysis_result or el_id not in self.analysis_result.design_summaries:
            return
        des = self.analysis_result.design_summaries[el_id]
        self.section_view.set_all_summaries(self.analysis_result.design_summaries, el_id)
        self.copilot_panel.set_context(self.model, self.analysis_result, des)

        # Highlight corresponding row in schedule table
        el_ids = list(self.analysis_result.design_summaries.keys())
        if el_id in el_ids:
            row = el_ids.index(el_id)
            self.table_schedule.blockSignals(True)
            self.table_schedule.selectRow(row)
            self.table_schedule.blockSignals(False)

    def _on_section_view_member_selected(self, el_id: int):
        """Synchronizes element selection from Section Detail Viewer to canvas and schedule table."""
        if not self.analysis_result or el_id not in self.analysis_result.design_summaries:
            return
        des = self.analysis_result.design_summaries[el_id]
        self.canvas.selected_element_id = el_id
        self.canvas.update()
        self.copilot_panel.set_context(self.model, self.analysis_result, des)

        # Highlight corresponding row in schedule table
        el_ids = list(self.analysis_result.design_summaries.keys())
        if el_id in el_ids:
            row = el_ids.index(el_id)
            self.table_schedule.blockSignals(True)
            self.table_schedule.selectRow(row)
            self.table_schedule.blockSignals(False)

    def _on_mouse_moved(self, wx: float, wy: float):
        self.lbl_coord.setText(f"X: {wx:.2f} m, Y: {wy:.2f} m")

    # --- Project Management ---
    def new_frame(self):
        reply = QMessageBox.question(
            self, "New Frame", "Clear the current frame model and start a new project?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.undo_manager.snapshot("Yeni Çerçeve")
            self.model.clear()
            self.analysis_result = None
            if hasattr(self, "combo_combination"):
                self.combo_combination.blockSignals(True)
                self.combo_combination.setCurrentText(self.model.active_combination)
                self.combo_combination.blockSignals(False)
            self.canvas.set_model(self.model)
            self.diagram_view.set_data(self.model, None)
            self.table_schedule.setRowCount(0)
            self.section_view.set_member_summary(None)
            self.status_bar.showMessage("New blank model created. Add nodes and members.")

    def load_preset_model(self, model: StructuralModel):
        self.undo_manager.snapshot("Örnek Proje Yükle")
        self.model = model
        if hasattr(self, "combo_combination"):
            self.combo_combination.blockSignals(True)
            self.combo_combination.setCurrentText(self.model.active_combination)
            self.combo_combination.blockSignals(False)
        self.canvas.set_model(self.model)
        self.run_analysis()

    def open_project_json(self):
        file_path, _ = QFileDialog.getOpenFileName(self, "Open Structural Model", "", "JSON Files (*.json)")
        if not file_path:
            return
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            self.undo_manager.snapshot(f"Proje Aç ({os.path.basename(file_path)})")
            self.model = StructuralModel.from_dict(data)
            if hasattr(self, "combo_combination"):
                self.combo_combination.blockSignals(True)
                self.combo_combination.setCurrentText(self.model.active_combination)
                self.combo_combination.blockSignals(False)
            self.canvas.set_model(self.model)
            self.run_analysis()
            self.status_bar.showMessage(f"Loaded project from {os.path.basename(file_path)}")
        except Exception as ex:
            QMessageBox.critical(self, "Error Loading File", f"Could not load file:\n{str(ex)}")

    def save_project_json(self):
        file_path, _ = QFileDialog.getSaveFileName(self, "Save Structural Model", "frame_project.json", "JSON Files (*.json)")
        if not file_path:
            return
        try:
            with open(file_path, "w", encoding="utf-8") as f:
                json.dump(self.model.to_dict(), f, indent=2)
            self.status_bar.showMessage(f"Project saved to {os.path.basename(file_path)}")
        except Exception as ex:
            QMessageBox.critical(self, "Error Saving File", f"Could not save file:\n{str(ex)}")

    def export_schedule_csv(self):
        """Exports the reinforcement schedule table to an Excel-friendly CSV."""
        if not self.analysis_result or not self.analysis_result.success:
            QMessageBox.warning(self, "No Analysis Data", "Please run analysis before exporting the schedule.")
            return

        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Export Reinforcement Schedule (CSV)",
            "TS500_Reinforcement_Schedule.csv",
            "CSV Files (*.csv)"
        )
        if not file_path:
            return

        try:
            import csv
            with open(file_path, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.writer(f)
                # Write headers
                headers = [self.table_schedule.horizontalHeaderItem(c).text() for c in range(self.table_schedule.columnCount())]
                writer.writerow(headers)

                # Write rows
                for r in range(self.table_schedule.rowCount()):
                    row_vals = []
                    for c in range(self.table_schedule.columnCount()):
                        item = self.table_schedule.item(r, c)
                        row_vals.append(item.text() if item else "")
                    writer.writerow(row_vals)

            self.status_bar.showMessage(f"Schedule exported to {os.path.basename(file_path)}")
            QMessageBox.information(self, "Export Completed", f"Successfully exported reinforcement schedule to:\n{file_path}")
        except Exception as ex:
            QMessageBox.critical(self, "Export Error", f"Failed to export CSV file:\n{str(ex)}")

    def export_pdf_report(self):
        """Exports municipality-submissible calculation report in PDF format."""
        if not self.analysis_result or not self.analysis_result.success:
            self.run_analysis()
            if not self.analysis_result or not self.analysis_result.success:
                QMessageBox.warning(self, "Uyarı", "Lütfen rapor oluşturmadan önce analiz ve tasarımı başarıyla çalıştırın.")
                return

        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Resmi Statik Hesap Raporu Kaydet (PDF)",
            "TS500_TBDY2018_Statik_Hesap_Raporu.pdf",
            "PDF Dosyaları (*.pdf)"
        )
        if not file_path:
            return

        try:
            gen = StaticCalculationReportGenerator(
                model=self.model,
                analysis_result=self.analysis_result,
                project_title=f"{self.model.name or 'Betonarme Çerçeve'} Statik & Dinamik Hesap Raporu",
                engineer_name="İnşaat Mühendisi",
                license_number="İMO: 123456"
            )
            gen.export_pdf(file_path)
            self.status_bar.showMessage(f"Resmi PDF rapor kaydedildi: {os.path.basename(file_path)}")
            res = QMessageBox.information(
                self, "Rapor Başarıyla Oluşturuldu",
                f"Belediye ve yapı denetime sunulabilir resmi statik hesap raporu oluşturuldu:\n\n{file_path}\n\nDosyayı şimdi açmak ister misiniz?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            if res == QMessageBox.StandardButton.Yes:
                import subprocess
                subprocess.Popen(["cmd", "/c", "start", "", file_path], shell=True)
        except Exception as ex:
            QMessageBox.critical(self, "Rapor Hatası", f"PDF rapor oluşturulamadı:\n{str(ex)}")

    def export_html_report(self):
        """Exports calculation report in HTML format."""
        if not self.analysis_result or not self.analysis_result.success:
            self.run_analysis()
            if not self.analysis_result or not self.analysis_result.success:
                QMessageBox.warning(self, "Uyarı", "Lütfen rapor oluşturmadan önce analiz ve tasarımı çalıştırın.")
                return

        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Statik Hesap Raporu Kaydet (HTML)",
            "TS500_TBDY2018_Statik_Hesap_Raporu.html",
            "HTML Dosyaları (*.html)"
        )
        if not file_path:
            return

        try:
            gen = StaticCalculationReportGenerator(
                model=self.model,
                analysis_result=self.analysis_result,
                project_title=f"{self.model.name or 'Betonarme Çerçeve'} Statik & Dinamik Hesap Raporu"
            )
            gen.export_html(file_path)
            self.status_bar.showMessage(f"HTML rapor kaydedildi: {os.path.basename(file_path)}")
            res = QMessageBox.information(
                self, "Rapor Başarıyla Oluşturuldu",
                f"Statik hesap raporu HTML formatında kaydedildi:\n\n{file_path}\n\nTarayıcıda açmak ister misiniz?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            if res == QMessageBox.StandardButton.Yes:
                import subprocess
                subprocess.Popen(["cmd", "/c", "start", "", file_path], shell=True)
        except Exception as ex:
            QMessageBox.critical(self, "Rapor Hatası", f"HTML rapor oluşturulamadı:\n{str(ex)}")

    def export_dxf_pafta(self):
        """Exports rebar detailing drawing sheet in AutoCAD DXF format."""
        if not self.analysis_result or not self.analysis_result.success:
            self.run_analysis()

        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Donatı Açılım Paftası Kaydet (AutoCAD DXF)",
            "Donati_Acilim_Paftasi.dxf",
            "AutoCAD DXF Dosyaları (*.dxf)"
        )
        if not file_path:
            return

        try:
            exporter = DxfSheetExporter(
                model=self.model,
                analysis_result=self.analysis_result,
                project_title=f"{self.model.name or 'BETONARME ÇERÇEVE'} DONATI AÇILIMI VE METRAJ PAFTASI",
                engineer_name="İnşaat Mühendisi"
            )
            exporter.export_dxf(file_path)
            self.status_bar.showMessage(f"DXF pafta kaydedildi: {os.path.basename(file_path)}")
            res = QMessageBox.information(
                self, "DXF Pafta Başarıyla Oluşturuldu",
                f"AutoCAD ve CAD programlarıyla tam uyumlu donatı açılım paftası ve metraj cetveli oluşturuldu:\n\n{file_path}\n\nDosyayı şimdi açmak ister misiniz?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            if res == QMessageBox.StandardButton.Yes:
                import subprocess
                subprocess.Popen(["cmd", "/c", "start", "", file_path], shell=True)
        except Exception as ex:
            QMessageBox.critical(self, "DXF Pafta Hatası", f"DXF paftası oluşturulamadı:\n{str(ex)}")

    def import_dxf_file(self):
        file_path, _ = QFileDialog.getOpenFileName(self, "Import AutoCAD DXF", "", "AutoCAD DXF Files (*.dxf)")
        if not file_path:
            return
        try:
            model, n_count, el_count = DxfFrameImporter.import_dxf(file_path)
            self.undo_manager.snapshot(f"AutoCAD DXF İçe Aktar ({os.path.basename(file_path)})")
            self.model = model
            self.canvas.set_model(self.model)
            # Prompt user to add loads if not present
            QMessageBox.information(
                self, "DXF Import Successful",
                f"Imported {n_count} nodes and {el_count} frame members.\n\n"
                "Ground supports have been assigned automatically. "
                "Please assign loads to the structure and run analysis (F5)."
            )
            self.status_bar.showMessage(f"Imported DXF: {n_count} nodes, {el_count} members.")
        except Exception as ex:
            QMessageBox.critical(self, "DXF Import Error", f"Failed to import DXF file:\n{str(ex)}")

    # --- Dialog Openers ---
    def add_node_dialog(self):
        dlg = AddNodeDialog(self)
        if dlg.exec():
            x, y = dlg.get_coordinates()
            self.undo_manager.snapshot("Düğüm Ekle (Nokta)")
            node = self.model.add_node(x, y)
            self.canvas.update()
            self._on_model_modified()
            self.status_bar.showMessage(f"Added Node N{node.id} at ({x:.2f}, {y:.2f}) m")

    def add_element_dialog(self):
        if len(self.model.nodes) < 2:
            QMessageBox.warning(self, "Insufficient Nodes", "Create at least 2 nodes before adding members.")
            return
        dlg = AddElementDialog(self.model, self)
        if dlg.exec():
            n1, n2, sec, conc, steel, el_type = dlg.get_element_data()
            self.undo_manager.snapshot("Eleman Ekle (Kiriş/Kolon)")
            el = self.model.add_element(n1, n2, sec, conc, steel, el_type)
            self.canvas.update()
            self._on_model_modified()
            self.status_bar.showMessage(f"Added Member E{el.id} ({el.section.name}) connecting N{n1} -> N{n2}")

    def add_support_dialog(self):
        if not self.model.nodes:
            QMessageBox.warning(self, "No Nodes", "Create nodes first.")
            return
        dlg = AddSupportDialog(self.model, self, preselected_node_id=self.canvas.selected_node_id)
        if dlg.exec():
            node_id, supp_type = dlg.get_support_data()
            self.undo_manager.snapshot(f"Mesnet Ata ({supp_type})")
            self.model.set_support(node_id, supp_type)
            self.canvas.update()
            self._on_model_modified()
            self.status_bar.showMessage(f"Assigned {supp_type.capitalize()} support to Node N{node_id}")

    def add_load_dialog(self):
        if not self.model.elements:
            QMessageBox.warning(self, "No Members", "Create members and nodes first.")
            return
        dlg = AddLoadDialog(self.model, self)
        if dlg.exec():
            self.undo_manager.snapshot("Yük Ekle")
            mode = dlg.get_load_mode()
            if mode == "distributed":
                el_id, q1, q2, x_start_rel, x_end_rel, load_type, load_case = dlg.get_distributed_data()
                self.model.add_distributed_load(
                    element_id=el_id,
                    q=q1,
                    q1=q1,
                    q2=q2,
                    x_start_rel=x_start_rel,
                    x_end_rel=x_end_rel,
                    load_type=load_type,
                    load_case=load_case
                )
                self.status_bar.showMessage(f"Assigned {load_type} load ({load_case}) to Element E{el_id}")
            elif mode == "element_point":
                el_id, x_rel, P, Px, load_case = dlg.get_element_point_data()
                self.model.add_element_point_load(
                    element_id=el_id,
                    x_rel=x_rel,
                    P=P,
                    Px=Px,
                    load_case=load_case
                )
                self.status_bar.showMessage(f"Assigned span point load P={P:.1f} kN @ x={x_rel:.2f}L ({load_case}) to Element E{el_id}")
            else:
                node_id, fx, fy, mz, load_case = dlg.get_point_data()
                self.model.add_point_load(
                    node_id=node_id,
                    Fx=fx,
                    Fy=fy,
                    Mz=mz,
                    load_case=load_case
                )
                self.status_bar.showMessage(f"Assigned node load ({load_case}) to Node N{node_id}")
            self.canvas.update()
            self._on_model_modified()

    def _on_combination_changed(self, comb_name: str):
        self.model.active_combination = comb_name
        self.status_bar.showMessage(f"Active Load Combination: {comb_name}")
        if self.analysis_result and self.analysis_result.success:
            self.run_analysis()

    def open_settings(self):
        dlg = SettingsDialog(self.copilot.api_key, self)
        if dlg.exec():
            new_key = dlg.get_api_key()
            if new_key:
                self.copilot.set_api_key(new_key)
                self.status_bar.showMessage("NVIDIA NIM API key updated successfully.")

    # --- Interactive Drafting & Section Management Handlers ---
    def _on_model_modified(self):
        """Automatically re-runs analysis whenever geometry, support, or section is edited on canvas."""
        self.run_analysis()

    # --- AutoCAD-Style CAD Mode & Snapping Handlers ---
    def set_cad_mode(self, mode: str):
        """Sets active CAD tool mode and updates toolbar and status."""
        self.canvas.set_mode(mode)
        self._update_cad_tool_actions(mode)
        if mode == "select":
            self.status_bar.showMessage("CAD Modu: SEÇ & PAN | Eleman veya düğüme tıklayın. İptal / Temizleme için Esc veya boşluğa tıklayın.")
        elif mode == "draw_beam":
            self.status_bar.showMessage("CAD Modu: KİRİŞ ÇİZ | İlk düğüme veya ekrana tıklayın. TAB ile Boy/Açı girin. ESC/Sağ Tık: İptal.")
        elif mode == "draw_column":
            self.status_bar.showMessage("CAD Modu: KOLON ÇİZ | Kolon başlangıç ve bitiş noktasını seçin. TAB ile Boy/Açı girin.")
        elif mode == "draw_tapered":
            align_desc = "Üst Düz" if self.canvas.active_taper_config.get("taper_alignment") == "bottom_haunch" else ("Alt Düz" if self.canvas.active_taper_config.get("taper_alignment") == "top_haunch" else "Simetrik")
            h1 = self.canvas.active_taper_config.get("h_start", 400.0)
            h2 = self.canvas.active_taper_config.get("h_end", 700.0)
            sign = "+kx" if h2 >= h1 else "-kx"
            self.status_bar.showMessage(
                f"CAD Modu: KAMALI (YAMUK) KİRİŞ ÇİZ ({sign}) | {align_desc} (h: {h1:.0f}→{h2:.0f}mm). TAB ile Boy/Açı girin."
            )
        elif mode == "draw_node":
            self.status_bar.showMessage("CAD Modu: DÜĞÜM EKLE | Ekranda istenen koordinata tıklayın (Ortho/Grid snap devrede).")

    def _apply_taper_cfg_to_element(self, el_id: int, cfg: dict):
        if not self.model or el_id not in self.model.elements:
            return
        self.undo_manager.snapshot("Kamalı Kesit Ata")
        el = self.model.elements[el_id]
        h_start = float(cfg.get("h_start", 400.0))
        h_end = float(cfg.get("h_end", 700.0))
        h_mid = float(cfg.get("h_mid", (h_start + h_end) / 2.0))
        t_type = cfg.get("taper_type", "linear")
        align = cfg.get("taper_alignment", "bottom_haunch")
        el.set_tapered(
            h_start=h_start,
            h_end=h_end,
            h_mid=h_mid,
            taper_type="haunch_double" if t_type in ("haunch_double", "double_haunch") else "linear",
            taper_alignment=align
        )
        self.canvas.selected_element_id = el_id
        self.canvas.element_selected.emit(el_id)
        self.canvas.update()
        self.run_analysis()
        align_tr = "Üst Düz / Altı Kamalı" if align == "bottom_haunch" else ("Alt Düz / Üstü Kamalı" if align == "top_haunch" else "Simetrik")
        self.status_bar.showMessage(
            f"⚡ Kiriş E{el_id} başarıyla kamalı yapıldı: h={h_start:.0f}➔{h_end:.0f} mm ({align_tr})"
        )

    def apply_taper_preset_to_selected(self):
        el_id = self.canvas.selected_element_id
        if el_id is None or el_id not in self.model.elements:
            QMessageBox.information(
                self,
                "Kiriş Seçiniz",
                "Lütfen kamalı yapmak istediğiniz kirişi canvas üzerinden tıklayarak seçin, ardından bu butona basın.\n\n"
                "Ayrıca açılır menüden bir kamalı tipi seçtiğinizde, seçili kiriş doğrudan o tipe dönüştürülür."
            )
            return
        self._apply_taper_cfg_to_element(el_id, self.canvas.active_taper_config)

    def clear_taper_on_selected(self):
        el_id = self.canvas.selected_element_id
        if el_id is None or el_id not in self.model.elements:
            QMessageBox.information(
                self,
                "Kiriş Seçiniz",
                "Lütfen düz kirişe dönüştürmek istediğiniz kirişi canvas üzerinden tıklayarak seçin."
            )
            return
        self.undo_manager.snapshot("Kamayı Kaldır")
        el = self.model.elements[el_id]
        el.clear_tapered()
        self.canvas.update()
        self.run_analysis()
        self.status_bar.showMessage(f"↺ Kiriş E{el_id} kaması kaldırıldı ve standart düz kirişe dönüştürüldü.")

    def _on_taper_preset_selected(self, index: int):
        text = self.combo_taper_preset.itemText(index)
        if text == "⚙️ Özel Kamalı Ayarla...":
            dlg = QuickTaperDraftingDialog(self.canvas.active_taper_config, self)
            if dlg.exec():
                new_cfg = dlg.get_config()
                self.canvas.set_active_taper_config(new_cfg)
                align_str = "Üst Düz (Altı Kamalı)" if new_cfg.get("taper_alignment") == "bottom_haunch" else ("Alt Düz (Üstü Kamalı)" if new_cfg.get("taper_alignment") == "top_haunch" else "Simetrik")
                self.status_bar.showMessage(
                    f"Özel kamalı kesit ayarlandı: h={new_cfg.get('h_start'):.0f}→{new_cfg.get('h_end'):.0f}mm ({align_str}), b={new_cfg.get('b'):.0f}mm"
                )
                el_id = self.canvas.selected_element_id
                if el_id is not None and el_id in self.model.elements:
                    self._apply_taper_cfg_to_element(el_id, new_cfg)
                else:
                    self.set_cad_mode("draw_tapered")
            return

        cfg = dict(self.canvas.active_taper_config)
        if "Üst Düz, Altı Kamalı (+kx: 400→700)" in text:
            cfg.update({"taper_alignment": "bottom_haunch", "h_start": 400.0, "h_end": 700.0, "taper_type": "linear"})
        elif "Üst Düz, Altı Kamalı (-kx: 700→400)" in text:
            cfg.update({"taper_alignment": "bottom_haunch", "h_start": 700.0, "h_end": 400.0, "taper_type": "linear"})
        elif "Alt Düz, Üstü Kamalı (+kx: 300→700)" in text:
            cfg.update({"taper_alignment": "top_haunch", "h_start": 300.0, "h_end": 700.0, "taper_type": "linear"})
        elif "Alt Düz, Üstü Kamalı (-kx: 700→300)" in text:
            cfg.update({"taper_alignment": "top_haunch", "h_start": 700.0, "h_end": 300.0, "taper_type": "linear"})
        elif "Üst Düz, Çift Kamalı (700→450→700)" in text:
            cfg.update({"taper_alignment": "bottom_haunch", "h_start": 700.0, "h_end": 700.0, "h_mid": 450.0, "taper_type": "haunch_double"})
        elif "Simetrik Çift Eğimli (400→800)" in text:
            cfg.update({"taper_alignment": "symmetric", "h_start": 400.0, "h_end": 800.0, "taper_type": "linear"})

        self.canvas.set_active_taper_config(cfg)
        el_id = self.canvas.selected_element_id
        if el_id is not None and el_id in self.model.elements:
            self._apply_taper_cfg_to_element(el_id, cfg)
        else:
            self.set_cad_mode("draw_tapered")

    def _update_cad_tool_actions(self, mode: str):
        if not hasattr(self, "act_tool_select"):
            return
        actions = {
            "select": self.act_tool_select,
            "draw_beam": self.act_tool_beam,
            "draw_column": self.act_tool_column,
            "draw_tapered": self.act_tool_tapered,
            "draw_node": self.act_tool_node,
        }
        target_action = actions.get(mode, self.act_tool_select)
        if not target_action.isChecked():
            target_action.setChecked(True)

    def _on_canvas_mode_changed(self, mode: str):
        self._update_cad_tool_actions(mode)

    def _on_ortho_toggled(self, enabled: bool):
        self.canvas.set_ortho_mode(enabled)

    def _on_canvas_ortho_changed(self, enabled: bool):
        if hasattr(self, "act_ortho") and self.act_ortho.isChecked() != enabled:
            self.act_ortho.blockSignals(True)
            self.act_ortho.setChecked(enabled)
            self.act_ortho.blockSignals(False)
        state_str = "AÇIK (0°, 90°, 180°, 270°)" if enabled else "KAPALI"
        self.status_bar.showMessage(f"Ortho Modu: {state_str}")

    def _on_grid_toggled(self, visible: bool):
        self.canvas.set_grid_visibility(visible)

    def _on_canvas_grid_changed(self, visible: bool):
        if hasattr(self, "act_grid") and self.act_grid.isChecked() != visible:
            self.act_grid.blockSignals(True)
            self.act_grid.setChecked(visible)
            self.act_grid.blockSignals(False)

    def _on_polar_combo_changed(self, text: str):
        if "45°" in text:
            self.canvas.set_polar_angle_step(45.0)
        elif "30°" in text:
            self.canvas.set_polar_angle_step(30.0)
        elif "15°" in text:
            self.canvas.set_polar_angle_step(15.0)
        else:
            self.canvas.set_polar_angle_step(0.0)

    def _on_snap_combo_changed(self, text: str):
        if "0.50" in text:
            self.canvas.set_grid_snap(True, 0.50)
        elif "0.25" in text:
            self.canvas.set_grid_snap(True, 0.25)
        elif "0.10" in text:
            self.canvas.set_grid_snap(True, 0.10)
        elif "1.00" in text:
            self.canvas.set_grid_snap(True, 1.00)
        else:
            self.canvas.set_grid_snap(False, 0.0)

    def _on_selection_cleared(self):
        """Clears selection state across schedule table, section detail viewer, and status."""
        self.table_schedule.clearSelection()
        self.section_view.set_member_summary(None)
        self.status_bar.showMessage("Seçim temizlendi. Eleman seçin veya çizim araçlarını kullanın.")

    def _on_node_selected(self, node_id: int):
        if self.model and node_id in self.model.nodes:
            node = self.model.nodes[node_id]
            self.status_bar.showMessage(f"Düğüm {node_id} seçildi. Koordinatlar: X={node.x:.2f}m, Y={node.y:.2f}m | Silmek için [Del] tuşuna basın.")

    def _on_active_section_combo_changed(self, text: str):
        catalog = get_standard_sections_catalog()
        if text in catalog:
            sec = catalog[text]
            self.canvas.set_active_section(sec)
            self.status_bar.showMessage(f"Active drafting section set to: {sec.name}")

    def _on_canvas_active_section_changed(self, sec: CrossSection):
        idx = self.combo_active_sec.findText(sec.name)
        if idx >= 0:
            self.combo_active_sec.setCurrentIndex(idx)
        else:
            self.combo_active_sec.addItem(sec.name)
            self.combo_active_sec.setCurrentText(sec.name)

    def assign_active_section_to_selected(self):
        el_id = self.canvas.selected_element_id
        if el_id is None or el_id not in self.model.elements:
            QMessageBox.information(self, "No Element Selected", "Please select a member on the canvas or table first.")
            return
        sec = self.canvas.active_section
        self.undo_manager.snapshot(f"Kesit Ata ({sec.name})")
        self.model.elements[el_id].section = sec
        self.run_analysis()
        self.canvas.update()
        self.status_bar.showMessage(f"Assigned section {sec.name} to Element E{el_id} and solved.")

    def open_section_manager(self):
        current_sec = None
        el_id = self.canvas.selected_element_id
        if el_id is not None and el_id in self.model.elements:
            current_sec = self.model.elements[el_id].section
        else:
            current_sec = self.canvas.active_section

        dlg = AssignSectionDialog(current_sec, self)
        if dlg.exec():
            self.undo_manager.snapshot("Kesit Düzenle")
            if dlg.multi_section_config is not None and el_id is not None and el_id in self.model.elements:
                cfg = dlg.multi_section_config
                self.model.elements[el_id].set_multi_section(cfg["left"], cfg["mid"], cfg["right"], cfg["ratios"])
                self.run_analysis()
                self.canvas.update()
                self.status_bar.showMessage(f"Configured multi-section on Element E{el_id}.")
                return

            new_sec = dlg.get_section()
            self.canvas.set_active_section(new_sec)
            if self.combo_active_sec.findText(new_sec.name) < 0:
                self.combo_active_sec.addItem(new_sec.name)
            self.combo_active_sec.setCurrentText(new_sec.name)

            if el_id is not None and el_id in self.model.elements:
                self.model.elements[el_id].section = new_sec
                self.model.elements[el_id].clear_multi_section()
                self.run_analysis()
                self.canvas.update()
                self.status_bar.showMessage(f"Updated and applied section {new_sec.name} to Element E{el_id}.")
            else:
                self.status_bar.showMessage(f"Active section set to {new_sec.name}.")

    def _on_canvas_section_edit_requested(self, el_id: int):
        if el_id in self.model.elements:
            el = self.model.elements[el_id]
            dlg = AssignSectionDialog(el.section, self)
            if dlg.exec():
                self.undo_manager.snapshot("Kesit Düzenle")
                if dlg.multi_section_config is not None:
                    cfg = dlg.multi_section_config
                    el.set_multi_section(cfg["left"], cfg["mid"], cfg["right"], cfg["ratios"])
                    self.run_analysis()
                    self.canvas.update()
                    self.status_bar.showMessage(f"Configured multi-section on Element E{el_id}.")
                else:
                    new_sec = dlg.get_section()
                    el.section = new_sec
                    el.clear_multi_section()
                    self.canvas.set_active_section(new_sec)
                    self.run_analysis()
                    self.canvas.update()
                    self.status_bar.showMessage(f"Updated section {new_sec.name} on Element E{el_id}.")

    def _on_canvas_multi_section_requested(self, el_id: int):
        self.open_multi_section_dialog(el_id)

    def open_multi_section_dialog(self, target_el_id: Optional[int] = None):
        el_id = target_el_id if target_el_id is not None else self.canvas.selected_element_id
        if el_id is None or el_id not in self.model.elements:
            # Look for beam elements in the model
            beams = [e_id for e_id, el in self.model.elements.items() if el.element_type == "beam"]
            if beams:
                el_id = beams[0]
                self.canvas.selected_element_id = el_id
            else:
                QMessageBox.information(
                    self, "No Beam Selected",
                    "Please select a beam member on the canvas to configure multi-section properties."
                )
                return

        el = self.model.elements[el_id]
        dlg = MultiSectionBeamDialog(el, self)
        if dlg.exec():
            self.undo_manager.snapshot("Çoklu Kesit Yapılandır")
            sec_left, sec_mid, sec_right, ratios = dlg.get_configuration()
            el.set_multi_section(sec_left, sec_mid, sec_right, ratios)
            self.run_analysis()
            self.canvas.update()
            self.status_bar.showMessage(
                f"Configured multi-section on Beam E{el_id}: Sol={sec_left.name}, Açıklık={sec_mid.name}, Sağ={sec_right.name}"
            )

    def _on_canvas_load_requested(self, target_type: str, target_id: int):
        self.add_load_dialog()

    def _on_canvas_load_selected(self, load_info: Dict[str, Any]):
        desc = load_info.get("desc", "Yük")
        self.status_bar.showMessage(
            f"🎯 {desc} seçildi. [Del] tuşuna basarak veya '🗑️ Sil' butonuna tıklayarak bu yükü silebilirsiniz."
        )

    def open_manage_loads_dialog(self):
        dlg = ManageLoadsDialog(self.model, self)
        dlg.exec()

    def _on_canvas_tapered_requested(self, el_id: int):
        self.open_tapered_dialog(el_id)

    def open_tapered_dialog(self, target_el_id: Optional[int] = None):
        el_id = target_el_id if target_el_id is not None else self.canvas.selected_element_id
        if el_id is None or el_id not in self.model.elements:
            if self.model.elements:
                el_id = next(iter(self.model.elements.keys()))
                self.canvas.selected_element_id = el_id
            else:
                QMessageBox.information(
                    self, "No Member Selected",
                    "Please select a member on the canvas to configure tapered / slope properties."
                )
                return

        el = self.model.elements[el_id]
        L_el = self.model.get_element_length(el_id)
        dlg = TaperedMemberDialog(el, self, length_m=L_el)
        if dlg.exec():
            self.undo_manager.snapshot("Kamalı Kiriş Yapılandır")
            if dlg.revert_to_uniform:
                el.clear_tapered()
                self.run_analysis()
                self.canvas.update()
                self.status_bar.showMessage(f"Member E{el_id} reverted to uniform prismatic section.")
            else:
                cfg = dlg.get_configuration()
                el.set_tapered(
                    h_start=cfg["h_start"],
                    h_end=cfg["h_end"],
                    h_mid=cfg["h_mid"],
                    b_start=cfg["b_start"],
                    b_end=cfg["b_end"],
                    taper_type=cfg["taper_type"],
                    taper_alignment=cfg["taper_alignment"]
                )
                self.run_analysis()
                self.canvas.update()
                slope_k = el.get_slope_k()
                sign_str = f"+{slope_k:.4f} (kx artan)" if slope_k >= 0 else f"{slope_k:.4f} (-kx azalan)"
                self.status_bar.showMessage(
                    f"Configured Tapered Member E{el_id}: h={cfg['h_start']:.0f}→{cfg['h_end']:.0f} mm, slope k = {sign_str}"
                )

    def _on_canvas_joint_lap_requested(self, el_id: int):
        self.open_joint_lap_dialog(el_id)

    def open_joint_lap_dialog(self, target_el_id: Optional[int] = None):
        el_id = target_el_id if target_el_id is not None else self.canvas.selected_element_id
        if el_id is None or el_id not in self.model.elements:
            beams = [e_id for e_id, el in self.model.elements.items() if el.element_type == "beam"]
            if beams:
                el_id = beams[0]
                self.canvas.selected_element_id = el_id
            elif self.model.elements:
                el_id = next(iter(self.model.elements.keys()))
                self.canvas.selected_element_id = el_id
            else:
                QMessageBox.information(
                    self, "No Member Selected",
                    "Please select a member on the canvas to configure joint seating and lap splice detailing."
                )
                return

        el = self.model.elements[el_id]
        if self.analysis_result is None or not self.analysis_result.success:
            self.run_analysis()

        des_sum = self.analysis_result.design_summaries.get(el_id) if self.analysis_result else None
        col_left = self.model.get_connected_column_for_beam(el_id, at_start_node=True)
        col_right = self.model.get_connected_column_for_beam(el_id, at_start_node=False)

        dlg = LapSpliceAndJointDialog(el, self, col_left=col_left, col_right=col_right, design_summary=des_sum)
        if dlg.exec():
            self.undo_manager.snapshot("Birleşim/Bindirme Boyu")
            lap_cfg, joint_l_cfg, joint_r_cfg = dlg.get_configuration()
            el.lap_splice = lap_cfg
            el.joint_left = joint_l_cfg
            el.joint_right = joint_r_cfg
            self.run_analysis()
            self.canvas.update()
            if self.analysis_result and el_id in self.analysis_result.design_summaries:
                self.section_view.set_all_summaries(self.analysis_result.design_summaries, el_id)
                self.section_view.set_view_mode("joint_elevation")
                self.tabs.setCurrentWidget(self.section_view)
            self.status_bar.showMessage(
                f"Updated TBDY 2018 Joint Seating & Lap Splice Detailing for Member E{el_id}."
            )

    def open_merge_beams_dialog(self, target_el1: Optional[int] = None, target_el2: Optional[int] = None):
        """
        Opens the dialog to merge two adjacent/connected beam members into a single member
        with user-controlled alignment (top flush, bottom flush, center, uniform, or stepped).
        """
        el1_id = target_el1
        el2_id = target_el2

        # 1. Resolve candidates from selection if not explicitly provided
        if el1_id is None or el2_id is None:
            sel_ids = list(self.canvas.selected_element_ids)
            if len(sel_ids) == 2:
                el1_id, el2_id = sel_ids[0], sel_ids[1]
            elif self.canvas.selected_element_id is not None:
                el1_id = self.canvas.selected_element_id
                el = self.model.elements.get(el1_id)
                if el:
                    candidates = [
                        eid for eid in self.model.elements
                        if eid != el1_id and self.model.can_merge_elements(el1_id, eid)[0]
                    ]
                    if len(candidates) == 1:
                        el2_id = candidates[0]
                    elif len(candidates) > 1:
                        items = [
                            f"E{cid} ({self.model.elements[cid].section.name}, L={self.model.get_element_length(cid):.2f}m)"
                            for cid in candidates
                        ]
                        item, ok = QInputDialog.getItem(
                            self, "Bitişik Kiriş Seçin",
                            f"Kiriş E{el1_id} ile birleştirilecek bitişik kirişi seçin:",
                            items, 0, False
                        )
                        if ok and item:
                            idx = items.index(item)
                            el2_id = candidates[idx]
                        else:
                            return

        # 2. If selection is still incomplete, guide the user
        if el1_id is None or el2_id is None:
            QMessageBox.information(
                self,
                "Kiriş Seçimi Gerekli",
                "Lütfen birleştirmek istediğiniz 2 bitişik kirişi seçin:\n\n"
                "• Klavyeden Shift veya Ctrl tuşuna basılı tutarak canvas üzerindeki iki bitişik kirişi tıklayın, ardından bu butona basın.\n"
                "• Ya da tek bir kiriş seçip sağ tıklayarak '🔗 Kirişi Bitişik Kiriş ile Birleştir' menüsünü kullanın."
            )
            return

        # 3. Validate mergeability
        can_m, msg, _ = self.model.can_merge_elements(el1_id, el2_id)
        if not can_m:
            QMessageBox.warning(
                self,
                "Kirişler Birleştirilemez",
                f"Kiriş E{el1_id} ve E{el2_id} birleştirilemiyor:\n\n{msg}"
            )
            return

        # 4. Open MergeBeamsDialog
        dlg = MergeBeamsDialog(self.model, el1_id, el2_id, self)
        if dlg.exec():
            self.undo_manager.snapshot("Kirişleri Birleştir")
            opts = dlg.get_merge_options()
            merged_el = self.model.merge_elements(
                el1_id=el1_id,
                el2_id=el2_id,
                alignment=opts["alignment"],
                uniform_section=opts.get("uniform_section"),
                remove_intermediate_node=opts.get("remove_intermediate_node", True)
            )
            self.canvas.selected_element_id = merged_el.id
            self.canvas.selected_element_ids = {merged_el.id}
            self.run_analysis()
            self.canvas.update()

            align_names = {
                "top_flush": "Üstten Hizalı (Döşeme Kotu Düz)",
                "bottom_flush": "Alttan Hizalı (Tavan Kotu Düz)",
                "center_flush": "Merkezden Hizalı (Simetrik)",
                "uniform": "Tek Düz Kesit",
                "stepped_multi": "Kademeli Çoklu Kesit"
            }
            align_desc = align_names.get(opts["alignment"], opts["alignment"])
            self.status_bar.showMessage(
                f"🔗 Kiriş E{el1_id} ve E{el2_id} birleştirildi -> Yeni Kiriş E{merged_el.id} (L={merged_el.length:.2f} m, {align_desc})"
            )

    # --- Wizards, Soil Springs & Dynamic Modal Handlers ---
    def open_soil_spring_dialog(self, target_node_id: Optional[int] = None):
        nid = target_node_id if target_node_id is not None else self.canvas.selected_node_id
        dlg = SoilSpringDialog(self.model, self, preselected_node_id=nid)
        if dlg.exec():
            self.undo_manager.snapshot("Zemin Yayı Tanımla")
            self.run_analysis()
            self.canvas.update()
            self.status_bar.showMessage("Assigned Winkler elastic soil springs to foundation node(s) and solved.")

    def open_slab_load_wizard(self):
        dlg = SlabLoadTransferDialog(self.model, self)
        if dlg.exec():
            self.undo_manager.snapshot("Döşeme Yük Dağıtımı")
            self.run_analysis()
            self.canvas.update()
            self.status_bar.showMessage("Applied slab tributary distributed loads to boundary beams and solved.")

    def open_frame_generator_wizard(self):
        dlg = FrameGeneratorWizardDialog(self)
        if dlg.exec() and dlg.generated_model:
            self.load_preset_model(dlg.generated_model)
            self.status_bar.showMessage(
                f"Generated parametric frame: {dlg.spin_stories.value()} stories, {dlg.spin_bays.value()} bays."
            )

    def open_dynamic_modal_dialog(self):
        dlg = DynamicModalDialog(self.model, self)
        # Connect animation signal from dialog to canvas
        def _handle_animate(mode_idx: int, scale: float, active: bool):
            if active and dlg.modal_result and mode_idx < len(dlg.modal_result.modes):
                mode = dlg.modal_result.modes[mode_idx]
                self.canvas.start_mode_animation(mode, scale)
            else:
                self.canvas.stop_mode_animation()
        dlg.request_animate_mode.connect(_handle_animate)
        dlg.exec()
        # Ensure animation stops when dialog closes
        self.canvas.stop_mode_animation()

    def toggle_cracked_sections(self):
        self.undo_manager.snapshot("Çatlamış/Brüt Kesit Rijitliği")
        self.model.use_cracked_sections = not self.model.use_cracked_sections
        self._update_cracked_button_ui()
        self.run_analysis()
        state_str = "Cracked (Çatlamış Kesit (EI)e per TBDY Tablo 4.2)" if self.model.use_cracked_sections else "Gross (Brüt Kesit (EI)0)"
        self.status_bar.showMessage(f"Stiffness Formulation: {state_str}")

    def _update_cracked_button_ui(self):
        if not hasattr(self, "act_cracked_toggle"):
            return
        if self.model.use_cracked_sections:
            self.act_cracked_toggle.setText("⚡ Kesit: Çatlamış (EI)e")
            if hasattr(self, "btn_cracked_widget") and self.btn_cracked_widget:
                self.btn_cracked_widget.setStyleSheet("background-color: #D97706; color: white; font-weight: bold;")
        else:
            self.act_cracked_toggle.setText("🧱 Kesit: Brüt (EI)₀")
            if hasattr(self, "btn_cracked_widget") and self.btn_cracked_widget:
                self.btn_cracked_widget.setStyleSheet("background-color: #374151; color: #E5E7EB; font-weight: bold;")


