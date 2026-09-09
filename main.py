"""
Application Entry Point for 2D RC Structural Analysis & Design Application.
TS 500 & TBDY 2018 Compliant with NVIDIA NIM AI Copilot.
"""

import sys
import os

# Add project root to sys.path
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import Qt
from ui.main_window import MainWindow
from samples.sample_projects import generate_sample_dxf


def main():
    # Generate sample CAD DXF for user testing if not present
    dxf_sample_path = os.path.join(BASE_DIR, "samples", "sample_cad.dxf")
    if not os.path.exists(dxf_sample_path):
        try:
            generate_sample_dxf(dxf_sample_path)
        except Exception:
            pass

    # High DPI Display Attributes
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    app = QApplication(sys.argv)
    app.setStyle("Fusion")

    window = MainWindow()
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
