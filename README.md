<div align="center">

# 🏗️ RC-FramePro
### Modern 2D Reinforced Concrete Analysis & Design — Built for TS 500 & TBDY 2018

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue.svg?logo=python&logoColor=white)](https://www.python.org/)
[![PyQt6](https://img.shields.io/badge/GUI-PyQt6-green.svg?logo=qt&logoColor=white)](https://www.riverbankcomputing.com/)
[![TS 500 & TBDY 2018](https://img.shields.io/badge/Standards-TS%20500%20%7C%20TBDY%202018-orange.svg)](https://www.tse.org.tr/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![tests](https://github.com/kahyalar23/rc-design-analysis/actions/workflows/tests.yml/badge.svg)](https://github.com/kahyalar23/rc-design-analysis/actions/workflows/tests.yml)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](https://github.com/kahyalar23/rc-design-analysis)

<p align="center">
  A lightweight, fast, and transparent alternative to clunky legacy structural software.<br>
  <b>Interactive 2D drafting, exact FEA stiffness solver, deterministic rebar design, and an AI peer-reviewer.</b>
</p>

</div>

---

## 💡 Why this exists

If you've ever designed reinforced concrete structures in Turkey, you know the frustration:
- You either pay thousands of dollars for bulky legacy software with outdated 90s interfaces and licensing dongles,
- Or you end up using complex Excel sheets that are hard to visualize, easy to break, and difficult to audit.

**RC-FramePro** is a modern, open-source desktop workstation built to change that. You can sketch a multi-bay frame in seconds, run matrix stiffness FEA, check code compliance against **TS 500 (2000)** and **TBDY 2018**, and export municipal-ready calculation packages and AutoCAD DXF drawings with a single click.

> [!NOTE]
> **Deterministic by design:** Engineering math should never hallucinate. All finite element matrix calculations, moment/shear diagrams, and reinforcement ratios are **100% deterministic closed-form math**. The optional NVIDIA NIM AI Copilot is used strictly as an assistant for drafting report text, inspecting conceptual sketches, and explaining code provisions.

---

## ✨ Key Highlights

- **✏️ Fluid 2D CAD Canvas & DXF Import:** Click-to-draw with 0.25m grid snapping, rubber-band element previews, or import existing centerline drawings directly from AutoCAD (`.dxf`).
- **⚡ Exact FEA Solver (`anastruct`):** Real-time Bending Moment ($M$), Shear Force ($V$), Axial Force ($N$), and deflection curves with smart auto-pointing peak callouts (sagging vs hogging).
- **🧱 Strict TS 500 & TBDY 2018 Detailing:**
  - Rectangular beams & columns ($b \times h$); columns are checked against the **TS 500 N–M interaction diagram** (strain compatibility) and the 1 %–4 % longitudinal steel limits.
  - Flanged T-beams with slab compression checks ($b_f, h_f$).
  - Circular columns with spiral/tie confinement and circular bar arrays.
  - Confinement zones (*sarılma bölgeleri*), stirrup spacing ($s \le 100\text{ mm}$), and ductility checks.
- **📑 Calculation Reports & DXF:** Clean calculation reports (PDF & HTML) for review, plus 2D cross-section rebar detail sheets exportable to DXF. Results are a design aid; final designs must be checked and signed by a licensed engineer.
- **🤖 NVIDIA NIM AI Copilot (Optional):** An intelligent in-app companion to summarize structural integrity, audit beam-column capacity ratios, and ingest conceptual sketches.

---

## 🚀 Quick Start

### 1. Clone & Setup
```bash
git clone https://github.com/kahyalar23/rc-design-analysis.git
cd rc-design-analysis
```

### 2. Install Dependencies
```bash
pip install -r requirements.txt
```

### 3. Launch
```bash
python main.py
```
*(On Windows, you can also simply double-click `run.bat`)*

> **Optional AI Setup:** If you'd like to use the AI Copilot features, copy `.env.example` to `.env` and add a free API key from [build.nvidia.com](https://build.nvidia.com/). All CAD, FEA, and structural design tools work completely offline without an API key.

---

## 📸 Example Visuals (Analysis & Diagrams)

Here are samples of FEA internal force envelopes and peak demand callouts generated directly by RC-FramePro from the included `samples/` models:

### 1. Multi-Story RC Frame — Bending Moment Envelope ($M$)
<div align="center">
  <img src="assets/example_multistory_moment.png" alt="Multi-Story Frame Bending Moment Diagram" width="850" style="border-radius: 8px; box-shadow: 0 4px 12px rgba(0,0,0,0.15);" />
  <p><i>Multi-bay, multi-story frame analysis showing sagging (+M) and hogging (-M) peaks with automatic callout badges and joint moment distributions.</i></p>
</div>

### 2. Portal Frame — Shear Force Diagram ($V$) & Capacity Checks
<div align="center">
  <img src="assets/example_shear_diagram.png" alt="Portal Frame Shear Force Diagram" width="850" style="border-radius: 8px; box-shadow: 0 4px 12px rgba(0,0,0,0.15);" />
  <p><i>Design shear force envelope ($V_d$) with capacity limit check ($V_{r,prov}$) and web crushing failure threshold per TS 500.</i></p>
</div>

---

## 🧪 Tests

The project includes an automated test suite covering matrix analysis, code formulas, and CAD operations:

```bash
python -m pytest tests/ -v          # GUI tests run headless with QT_QPA_PLATFORM=offscreen
```

Tests run automatically on every push (GitHub Actions). Code-formula tests (`test_ts500_math.py`,
`test_column_interaction.py`) compare results with hand calculations.

---

## ⭐ Support & Contributing

If you find RC-FramePro useful for your engineering practice, research, or studies, please consider giving it a **Star on GitHub** ⭐!

Suggestions, bug reports, and contributions are warmly welcomed. Feel free to open an issue or submit a pull request.

---

<div align="center">
  <sub>Distributed under the <b>MIT License</b>. Built with passion for open and modern structural engineering.</sub>
</div>
