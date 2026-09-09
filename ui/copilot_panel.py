"""
AI Copilot Side Panel Widget for PyQt6.
Connects with NVIDIA NIM API to stream structural engineering reports,
answer technical queries, and process sketch images using Vision NIM.
"""

from __future__ import annotations
import os
from typing import Optional, Generator
from PyQt6.QtCore import Qt, QThread, pyqtSignal, QObject
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTextBrowser, QTextEdit, QComboBox, QFileDialog, QProgressBar,
    QGroupBox, QSplitter
)

from ai.copilot import NvidiaCopilot
from config import AVAILABLE_MODELS, DEFAULT_MODEL
from core.frame_model import StructuralModel
from core.analyzer import AnalysisResult, MemberDesignSummary


class StreamWorker(QThread):
    """Worker thread to run NVIDIA API streaming calls without freezing the UI."""
    chunk_received = pyqtSignal(str)
    finished_stream = pyqtSignal()
    error_occurred = pyqtSignal(str)

    def __init__(self, generator_func):
        super().__init__()
        self.generator_func = generator_func

    def run(self):
        try:
            for chunk in self.generator_func():
                self.chunk_received.emit(chunk)
            self.finished_stream.emit()
        except Exception as e:
            self.error_occurred.emit(str(e))


class CopilotPanel(QWidget):
    """
    AI Assistant side dock widget with streaming chat, report generator,
    and sketch vision analysis.
    """

    def __init__(self, copilot: NvidiaCopilot, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.copilot = copilot
        self.current_model: Optional[StructuralModel] = None
        self.current_result: Optional[AnalysisResult] = None
        self.selected_member_summary: Optional[MemberDesignSummary] = None

        self.worker: Optional[StreamWorker] = None
        self.current_response_text = ""

        self._init_ui()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        # 1. Header & Status
        header_layout = QHBoxLayout()
        lbl_title = QLabel("🤖 NVIDIA NIM AI Copilot")
        lbl_title.setStyleSheet("font-size: 13px; font-weight: bold; color: #60A5FA;")
        header_layout.addWidget(lbl_title)

        header_layout.addStretch()

        self.badge_status = QLabel("● Connected")
        self.badge_status.setStyleSheet("color: #10B981; font-weight: bold; font-size: 11px;")
        header_layout.addWidget(self.badge_status)

        layout.addLayout(header_layout)

        # 2. Model Selector
        model_layout = QHBoxLayout()
        lbl_model = QLabel("Model:")
        lbl_model.setStyleSheet("color: #9CA3AF; font-size: 11px;")
        model_layout.addWidget(lbl_model)

        self.combo_models = QComboBox()
        self.combo_models.addItems(AVAILABLE_MODELS)
        self.combo_models.setCurrentText(DEFAULT_MODEL)
        self.combo_models.setStyleSheet("""
            QComboBox {
                background-color: #2D3748;
                color: #F7FAFC;
                border: 1px solid #4A5568;
                border-radius: 4px;
                padding: 4px 8px;
                font-size: 11px;
            }
            QComboBox::drop-down { border: none; }
        """)
        self.combo_models.currentTextChanged.connect(self._on_model_changed)
        model_layout.addWidget(self.combo_models, 1)

        layout.addLayout(model_layout)

        # 3. Quick Action Buttons
        btn_group = QHBoxLayout()
        btn_group.setSpacing(6)

        self.btn_report = QPushButton("📄 Audit Report")
        self.btn_report.setStyleSheet("""
            QPushButton {
                background-color: #4F46E5;
                color: white;
                font-weight: bold;
                padding: 6px 10px;
                border-radius: 4px;
                font-size: 11px;
            }
            QPushButton:hover { background-color: #4338CA; }
        """)
        self.btn_report.clicked.connect(self.generate_report)
        btn_group.addWidget(self.btn_report)

        self.btn_critique = QPushButton("🔍 Critique Member")
        self.btn_critique.setStyleSheet("""
            QPushButton {
                background-color: #0D9488;
                color: white;
                font-weight: bold;
                padding: 6px 10px;
                border-radius: 4px;
                font-size: 11px;
            }
            QPushButton:hover { background-color: #0F766E; }
        """)
        self.btn_critique.clicked.connect(self.critique_selected_member)
        btn_group.addWidget(self.btn_critique)

        self.btn_vision = QPushButton("📷 Vision Sketch")
        self.btn_vision.setStyleSheet("""
            QPushButton {
                background-color: #7C3AED;
                color: white;
                font-weight: bold;
                padding: 6px 10px;
                border-radius: 4px;
                font-size: 11px;
            }
            QPushButton:hover { background-color: #6D28D9; }
        """)
        self.btn_vision.clicked.connect(self.upload_and_analyze_sketch)
        btn_group.addWidget(self.btn_vision)

        layout.addLayout(btn_group)

        # Secondary Utility Buttons (Copy, Save, Clear)
        util_group = QHBoxLayout()
        util_group.setSpacing(6)

        btn_copy = QPushButton("📋 Copy Text")
        btn_copy.setStyleSheet("""
            QPushButton {
                background-color: #374151;
                color: #D1D5DB;
                padding: 4px 8px;
                border-radius: 4px;
                font-size: 10px;
            }
            QPushButton:hover { background-color: #4B5563; }
        """)
        btn_copy.clicked.connect(self.copy_chat_to_clipboard)
        util_group.addWidget(btn_copy)

        btn_save_md = QPushButton("💾 Save Report (.md)")
        btn_save_md.setStyleSheet("""
            QPushButton {
                background-color: #374151;
                color: #D1D5DB;
                padding: 4px 8px;
                border-radius: 4px;
                font-size: 10px;
            }
            QPushButton:hover { background-color: #4B5563; }
        """)
        btn_save_md.clicked.connect(self.save_report_file)
        util_group.addWidget(btn_save_md)

        btn_clear = QPushButton("🧹 Clear")
        btn_clear.setStyleSheet("""
            QPushButton {
                background-color: #374151;
                color: #D1D5DB;
                padding: 4px 8px;
                border-radius: 4px;
                font-size: 10px;
            }
            QPushButton:hover { background-color: #4B5563; }
        """)
        btn_clear.clicked.connect(self.clear_chat)
        util_group.addWidget(btn_clear)

        layout.addLayout(util_group)

        # Progress bar (visible during streaming)
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 0)  # Indeterminate
        self.progress_bar.setFixedHeight(3)
        self.progress_bar.setStyleSheet("QProgressBar { background: #2D3748; border: none; } QProgressBar::chunk { background: #60A5FA; }")
        self.progress_bar.hide()
        layout.addWidget(self.progress_bar)

        # 4. Chat & Output Display (Markdown)
        self.chat_display = QTextBrowser()
        self.chat_display.setOpenExternalLinks(True)
        self.chat_display.setStyleSheet("""
            QTextBrowser {
                background-color: #1A202C;
                color: #E2E8F0;
                border: 1px solid #2D3748;
                border-radius: 6px;
                padding: 10px;
                font-family: 'Segoe UI', sans-serif;
                font-size: 12px;
                line-height: 1.5;
            }
        """)
        layout.addWidget(self.chat_display, 1)

        # Welcome message
        self._append_message(
            "Assistant",
            "**Welcome to RC-FramePro Structural Copilot!**\n\n"
            "- Perform analysis (`F5`) to enable automated TS 500 & TBDY 2018 audit reports.\n"
            "- Click **Audit Report** for an executive structural evaluation.\n"
            "- Click **Vision Sketch** to extract 2D geometry from an architectural/sketch image.\n"
            "- Ask any structural engineering questions below!"
        )

        # 5. Input Area
        input_layout = QHBoxLayout()
        self.txt_input = QTextEdit()
        self.txt_input.setPlaceholderText("Ask the Structural Copilot (e.g. Can we change concrete to C35/45?)...")
        self.txt_input.setFixedHeight(50)
        self.txt_input.setStyleSheet("""
            QTextEdit {
                background-color: #2D3748;
                color: #FFFFFF;
                border: 1px solid #4A5568;
                border-radius: 4px;
                padding: 6px;
                font-size: 12px;
            }
        """)
        input_layout.addWidget(self.txt_input, 1)

        self.btn_send = QPushButton("Send")
        self.btn_send.setStyleSheet("""
            QPushButton {
                background-color: #2563EB;
                color: white;
                font-weight: bold;
                padding: 8px 16px;
                border-radius: 4px;
                height: 32px;
            }
            QPushButton:hover { background-color: #1D4ED8; }
        """)
        self.btn_send.clicked.connect(self.send_chat_message)
        input_layout.addWidget(self.btn_send)

        layout.addLayout(input_layout)

    def set_context(
        self,
        model: StructuralModel,
        result: Optional[AnalysisResult],
        selected_summary: Optional[MemberDesignSummary] = None
    ):
        self.current_model = model
        self.current_result = result
        self.selected_member_summary = selected_summary

    def _on_model_changed(self, model_name: str):
        self.copilot.set_model(model_name)
        self._append_system_note(f"Switched model to `{model_name}`.")

    def _append_system_note(self, note: str):
        self.chat_display.append(f"<p style='color:#9CA3AF; font-size:11px;'><i>{note}</i></p>")

    def _append_message(self, sender: str, markdown_content: str):
        sender_color = "#60A5FA" if sender == "Assistant" else "#34D399"
        self.chat_display.append(f"<h4 style='color:{sender_color}; margin-bottom:2px;'>{sender}</h4>")
        self.chat_display.append(markdown_content)
        self.chat_display.append("<hr style='border: 0; border-top: 1px solid #2D3748;'>")
        # Scroll to bottom
        sb = self.chat_display.verticalScrollBar()
        sb.setValue(sb.maximum())

    def _start_streaming(self, generator_func, label: str = "Assistant"):
        if self.worker and self.worker.isRunning():
            return

        self.btn_send.setEnabled(False)
        self.btn_report.setEnabled(False)
        self.btn_critique.setEnabled(False)
        self.progress_bar.show()

        self.current_response_text = ""
        self.chat_display.append(f"<h4 style='color:#60A5FA; margin-bottom:2px;'>{label}</h4>")

        self.worker = StreamWorker(generator_func)
        self.worker.chunk_received.connect(self._on_chunk_received)
        self.worker.finished_stream.connect(self._on_stream_finished)
        self.worker.error_occurred.connect(self._on_stream_error)
        self.worker.start()

    def _on_chunk_received(self, chunk: str):
        self.current_response_text += chunk
        # Re-render the ongoing markdown block
        self.chat_display.insertPlainText(chunk)
        sb = self.chat_display.verticalScrollBar()
        sb.setValue(sb.maximum())

    def _on_stream_finished(self):
        self.chat_display.append("<br><hr style='border: 0; border-top: 1px solid #2D3748;'>")
        self.progress_bar.hide()
        self.btn_send.setEnabled(True)
        self.btn_report.setEnabled(True)
        self.btn_critique.setEnabled(True)
        self.worker = None

    def _on_stream_error(self, err: str):
        self.chat_display.append(f"<p style='color:#EF4444;'><b>Error:</b> {err}</p>")
        self._on_stream_finished()

    # --- Actions ---
    def send_chat_message(self):
        query = self.txt_input.toPlainText().strip()
        if not query:
            return
        self.txt_input.clear()

        # Display user query
        self._append_message("You", query)

        # Stream AI response
        generator = lambda: self.copilot.stream_chat(user_message=query)
        self._start_streaming(generator)

    def generate_report(self):
        if not self.current_model or not self.current_result or not self.current_result.success:
            self._append_message("Assistant", "⚠️ Please run structural analysis (`F5`) before generating an audit report.")
            return

        self._append_message("You", "Generate TS 500 & TBDY 2018 Structural Audit Report.")
        generator = lambda: self.copilot.generate_structural_report(
            model=self.current_model,
            analysis_result=self.current_result,
            language="Turkish"
        )
        self._start_streaming(generator)

    def critique_selected_member(self):
        if not self.selected_member_summary:
            self._append_message("Assistant", "⚠️ Please select a member from the schedule or canvas to critique.")
            return

        des = self.selected_member_summary
        prompt = (
            f"Review Element E{des.element_id} ({des.element_type.upper()}) designed per TS 500 and TBDY 2018:\n"
            f"- Length: {des.length_m} m\n"
            f"- Section: {des.section.b}x{des.section.h} mm\n"
            f"- Materials: Concrete {des.concrete.name}, Steel {des.steel.name}\n"
            f"- Internal Forces: Nd={des.N_d} kN, M_span={des.M_span} kNm, V_max={des.V_max} kN\n"
            f"- Longitudinal Steel: Top={des.left_support_design.selected_rebar.notation if des.left_support_design.selected_rebar else 'None'}, "
            f"Bottom={des.span_design.selected_rebar.notation if des.span_design.selected_rebar else 'None'}\n"
            f"- Transverse Steel: {des.shear_design.selected_stirrup.notation if des.shear_design.selected_stirrup else 'None'} "
            f"with confinement length lc={des.shear_design.l_conf} mm\n"
            f"- Shear crushing limit V_max: {des.shear_design.V_max} kN\n"
            f"Evaluate this member's ductility, shear margin, constructability, and recommend any sizing adjustments."
        )
        self._append_message("You", f"Critique Member E{des.element_id} ({des.element_type}).")
        generator = lambda: self.copilot.stream_chat(user_message=prompt)
        self._start_streaming(generator)

    def upload_and_analyze_sketch(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Frame Sketch Image",
            "",
            "Image Files (*.png *.jpg *.jpeg *.bmp)"
        )
        if not file_path:
            return

        fname = os.path.basename(file_path)
        self._append_message("You", f"Analyze frame sketch image: `{fname}`")
        generator = lambda: self.copilot.analyze_sketch_image(
            image_path=file_path,
            user_prompt="Analyze this structural sketch. Identify bays, columns, beams, supports, and suggest 2D coordinates for modeling."
        )
        self._start_streaming(generator, label="Vision Assistant")

    def copy_chat_to_clipboard(self):
        from PyQt6.QtWidgets import QApplication
        text = self.chat_display.toPlainText()
        QApplication.clipboard().setText(text)
        self._append_system_note("Copied chat log to clipboard.")

    def save_report_file(self):
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Save Structural Audit Report",
            "TS500_TBDY2018_Structural_Report.md",
            "Markdown Files (*.md);;Text Files (*.txt)"
        )
        if not file_path:
            return
        try:
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(self.chat_display.toPlainText())
            self._append_system_note(f"Report successfully saved to `{os.path.basename(file_path)}`.")
        except Exception as ex:
            self._append_system_note(f"Failed to save report: {str(ex)}")

    def clear_chat(self):
        self.chat_display.clear()
        self.copilot.clear_history()
        self._append_system_note("Chat history cleared.")
