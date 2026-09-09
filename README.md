<div align="center">

# 🏛️ RC-FramePro | Next-Gen 2D Reinforced Concrete Analysis & Design Suite
### *Deterministic TS 500 (2000) & TBDY 2018 Civil Engineering Rigor meets Modern PyQt6 CAD & NVIDIA NIM AI Copilot*

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue.svg?logo=python&logoColor=white)](https://www.python.org/)
[![PyQt6 GUI](https://img.shields.io/badge/GUI-PyQt6-green.svg?logo=qt&logoColor=white)](https://www.riverbankcomputing.com/software/pyqt/)
[![Standard TS 500](https://img.shields.io/badge/Code-TS%20500%3A2000-orange.svg)](https://www.tse.org.tr/)
[![Standard TBDY 2018](https://img.shields.io/badge/Code-TBDY%202018-red.svg)](https://www.afad.gov.tr/)
[![FEA Engine anastruct](https://img.shields.io/badge/FEA%20Engine-anastruct-blueviolet.svg)](https://github.com/ritchie46/anaStruct)
[![AI Copilot NVIDIA NIM](https://img.shields.io/badge/AI%20Copilot-NVIDIA%20NIM-76B900.svg?logo=nvidia&logoColor=white)](https://build.nvidia.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](CONTRIBUTING.md)

<p align="center">
  <b>Built for civil engineers, structural designers, researchers, and students who want modern, fast, and mathematically transparent concrete frame design.</b>
</p>

[Özellikler (Features)](#-key-features) • [Mühendislik Felsefesi](#-the-philosophy-deterministic-math--no-ai-hallucinations) • [Kurulum (Quick Start)](#-quick-start) • [Raporlama & DXF](#-municipal-grade-reports--dxf-export) • [Yapay Zeka Copilot](#-nvidia-nim-ai-copilot) • [Katkıda Bulunma](#-contributing--star)

</div>

---

## 💡 The Story: Why We Built RC-FramePro

Every civil and structural engineer knows this paradox:
1. **The Legacy Dilemma:** Industry-standard structural software packages often cost thousands of dollars per license, rely on clunky hardware dongles, and feature outdated user interfaces designed in the early 2000s.
2. **The Spreadsheet Trap:** In-house Excel and Mathcad sheets are flexible, but they are difficult to visually verify, prone to hidden cell formula errors, and cumbersome to document for municipal review (*Belediye İmar Onayı*).

**RC-FramePro** was crafted to bridge this divide. It combines the snappy fluidity of a modern 2D drafting canvas (PyQt6), an exact direct stiffness finite element engine (`anastruct`), strict adherence to Turkish reinforced concrete and earthquake codes (**TS 500:2000** and **TBDY 2018**), and an intelligent **NVIDIA NIM AI Copilot** acting as your personal peer reviewer.

---

## 🎯 The Philosophy: Deterministic Math — Zero AI Hallucinations

> [!IMPORTANT]
> **Engineering calculations must never hallucinate.**
> In **RC-FramePro**, artificial intelligence **never** calculates bending moments, shear forces, neutral axes, or rebar areas.
> - **All structural analysis and section design is 100% deterministic**, solved via exact matrix stiffness formulation and closed-form TS 500 equations.
> - **The AI Copilot (NVIDIA NIM)** acts purely as an assistant: reviewing structural topology, cross-referencing code clauses, evaluating sketch concepts, and generating executive narrative reports.

---

## 🌟 Key Features

### 1. ✏️ Fluid 2D CAD Drafting & AutoCAD DXF Ingestion
- **Click-to-Draw Tool:** Interactive click-to-start, click-to-end element creation with real-time rubber-band previews showing element length ($L$) and active section tags.
- **Auto Grid Snapping:** High-precision snapping (0.25m grid, node-to-node snapping) for seamless multi-bay, multi-story frame creation in seconds.
- **AutoCAD DXF Import (`ezdxf`):** Directly import structural centerlines from AutoCAD `LINE` and `LWPOLYLINE` layers. The importer automatically merges redundant nodes, detects vertical columns vs horizontal beams, and applies ground boundary supports.
- **Full Undo / Redo:** Rock-solid command-pattern history stack (`Ctrl+Z`, `Ctrl+Y`).

### 2. ⚡ Finite Element Matrix Stiffness Solver (`anastruct`)
- **Internal Force Diagrams:** Real-time Bending Moment ($M$), Shear Force ($V$), Axial Force ($N$), and Deformed Elastic Shape ($w$).
- **Civil Engineering Sign Convention:** Bending moment diagrams drawn on the tension face (sagging positive down).
- **Auto-Pointing Peak Callouts:** Visual badges pointing directly to **▲ Global Max (+M Sagging / Açıklık)**, **▼ Global Min (-M Hogging / Mesnet)**, and peak shear $|V_d|$.
- **Support & Boundary Conditions:** Fixed clamp (ankastre), Pinned hinge (sabit mafsal), and Roller (kayıcı mesnet) boundary conditions.
- **Load Variety:** Uniformly distributed beam loads ($q$ in kN/m) and nodal point loads ($F_x, F_y$ in kN).

### 3. 🧱 Deterministic Section Design (TS 500 & TBDY 2018)
- **Diverse Member Geometries:**
  - **Rectangular Sections ($b \times h$):** Standard beams and columns.
  - **Flanged T-Beams (Tablalı Kirişler):** Effective compression flange width $b_f$, web width $b_w$, slab depth $h_f$ strictly checked per TS 500 7.2.
  - **Circular Columns (Dairesel Kolonlar):** Diameter $D$, circular spiral / tie confinement, symmetrical bar rings ($\ge 6$ bars) per TBDY 2018 7.3.7.
- **Material Safety Factors & Constitutive Laws:**
  - Concrete: $f_{cd} = f_{ck} / \gamma_{mc}$ ($\gamma_{mc} = 1.50$), $f_{ctd} = 0.35\sqrt{f_{ck}} / 1.50$, $E_c = 3250\sqrt{f_{ck}} + 14000\text{ MPa}$.
  - Reinforcing Steel: $f_{yd} = f_{yk} / \gamma_{ms}$ ($\gamma_{ms} = 1.15$), $E_s = 200\,000\text{ MPa}$ (B420C / B500C).
- **Equivalent Rectangular Stress Block (TS 500 7.1):**
  - Compression depth factor $k_1$ dynamically calculated based on concrete grade.
  - Balanced section check ($c \le 0.85 c_{bal}$) preventing brittle compressive failure.
  - Ductility bounds: $\rho_{min} = 0.8 \frac{f_{ctd}}{f_{yd}}$, $\rho_{max} = 0.02$ (beams), $\rho_{max} = 0.04$ (columns).
- **TBDY 2018 Seismic Confinement Detailing:**
  - Mandatory special confinement zones (*sarılma bölgeleri*) with tight stirrup spacing ($s \le 100\text{ mm}$, $s \le \min(b, h)/4$).
  - Minimum shear reinforcement ratio and cross-tie (*çiroz*) requirements.

---

## 📑 Municipal-Grade Reports & DXF Export

RC-FramePro automatically generates formal, multi-page calculation packages ready for structural peer review and municipal approval:

<div align="center">
  <img src="assets/report_preview.png" alt="RC-FramePro Engineering Calculation Report" width="900" style="border-radius: 8px; box-shadow: 0 4px 12px rgba(0,0,0,0.15);" />
  <p><i>Generated Calculation Package: Material properties, FEA internal force envelope, rebar capacity ratios, and TBDY 2018 checks.</i></p>
</div>

- **Calculation Package (PDF / HTML):** Clean typographic styling, material summaries, section properties, load combination tables, reinforcement schedules, and pass/fail safety status.
- **DXF Rebar Detail Sheet (`ezdxf`):** One-click generation of 2D cross-section rebar drawings with stirrup ties, cover spacing, and rebar callout notes compatible with AutoCAD and LibreCAD.

---

## 🤖 NVIDIA NIM AI Copilot

Integrated with NVIDIA's enterprise NIM API (supporting models such as `meta/llama-3.2-11b-vision-instruct`, `moonshotai/kimi-k3`, `deepseek`, and `llama-3.1-nemotron`):

- **Structural Health Audit:** Instant AI assessment of framing regularity, soft-story risks, and beam-column capacity ratios.
- **Vision Sketch Ingestion:** Upload hand-drawn framing concepts or elevation sketches to extract node coordinates and bays.
- **Interactive Technical Assistant:** Ask complex questions about TS 500, TBDY 2018 provisions, rebar anchorage lengths, or crack width calculations in natural Turkish or English.
- **Streaming Response:** Fluid, word-by-word streaming generation directly inside the side copilot drawer.

---

## 🚀 Quick Start

### Prerequisites
- Windows 10/11, macOS, or Linux
- Python 3.10, 3.11, 3.12, 3.13 or 3.14

### 1. Clone the Repository
```bash
git clone https://github.com/kahyalar23/rc-design-analysis.git
cd rc-design-analysis
```

### 2. Create and Activate a Virtual Environment
```bash
# Windows (PowerShell)
python -m venv .venv
.venv\Scripts\Activate.ps1

# Linux / macOS
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install Dependencies
```bash
pip install -r requirements.txt
```

### 4. (Optional) Configure NVIDIA NIM Copilot
To enable the AI Copilot, copy the example environment file and add your free NVIDIA NIM API key:
```bash
cp .env.example .env
```
Edit `.env`:
```ini
NVIDIA_API_KEY=nvapi-your-key-here
```
*(You can get a free API key at [build.nvidia.com](https://build.nvidia.com/)). The application functions completely with all CAD, FEA, and design features even without an API key!*

### 5. Launch the Application
```bash
# Option A: Command Line
python main.py

# Option B: Windows Quick Launcher
Double-click run.bat
```

---

## 🧪 Running the Test Suite

RC-FramePro includes a comprehensive automated test suite covering matrix analysis, TS 500 stress blocks, TBDY 2018 confinement formulas, CAD snapping, undo/redo, and DXF generation:

```bash
python -m pytest tests/ -v
```

```text
============================= test session starts =============================
collected 67 items

tests/test_analysis.py .........................                         [ 35%]
tests/test_ts500_math.py .........                                       [ 48%]
tests/test_tbdy2018_details.py .....                                     [ 55%]
tests/test_cad_drawing_and_snapping.py ...........                       [ 72%]
tests/test_v2_features.py .................                              [ 97%]
tests/test_ai_copilot.py ..                                              [100%]

============================= 67 passed in 7.69s ==============================
```

---

## 🗂️ Project Architecture

```text
rc-frame-pro/
├── main.py                     # Application entry point & Qt event loop
├── config.py                   # Engineering constants, material presets, API configs
├── requirements.txt            # Python dependencies
├── run.bat / run.ps1           # Fast 1-click Windows launchers
├── .env.example                # Template for optional AI keys
│
├── core/                       # 100% Deterministic Engineering Engine
│   ├── frame_model.py          # Node, Element, Load, and Material data structures
│   ├── analyzer.py             # Matrix stiffness FEA solver wrapper (anastruct)
│   ├── designer.py             # TS 500 (2000) & TBDY 2018 rebar and capacity checks
│   ├── cad_importer.py         # AutoCAD DXF parser and node snapping
│   ├── dxf_sheet_exporter.py   # Rebar detailing DXF generator
│   └── report_generator.py     # HTML and PDF calculation report generator
│
├── ui/                         # Modern PyQt6 Graphical User Interface
│   ├── main_window.py          # Ribbon, menus, docking panels, status bar
│   ├── canvas.py               # Interactive CAD drawing canvas with snap & zoom
│   ├── section_view.py         # Cross-section visualizer & rebar layout drawer
│   ├── diagram_view.py         # FEA internal force diagram renderer (M, V, N)
│   ├── copilot_panel.py        # NVIDIA NIM chat panel with streaming output
│   ├── dialogs.py              # Material, load, section, and settings dialogs
│   └── undo_manager.py         # Command pattern undo/redo stack
│
├── ai/                         # Optional Copilot Services
│   └── copilot.py              # NVIDIA NIM client, streaming & vision processing
│
├── samples/                    # Pre-configured structural models & sample CAD DXFs
│   ├── sample_projects.py      # Portal frames, multi-story frames
│   └── sample_cad.dxf          # Test AutoCAD DXF drawing
│
└── tests/                      # 67 Unit & Integration Tests
```

---

## 🗺️ Roadmap & Future Vision

- [x] Multi-bay, multi-story 2D frame drafting
- [x] Flanged T-beam and circular column design
- [x] Prominent diagram callout badges for peak moments and shear
- [x] Municipal-grade PDF calculation packages and DXF detail sheet export
- [x] NVIDIA NIM AI peer review copilot
- [ ] P-Delta ($\text{P-}\Delta$) second-order geometric non-linearity
- [ ] Push-over non-linear static analysis (TBDY 2018 Bölüm 5)
- [ ] Foundation Winkler spring solver for flexible soil-structure interaction
- [ ] 3D space frame extension

---

## 🤝 Contributing & Star

Contributions from civil engineers, structural software enthusiasts, and developers are warmly welcomed!

1. Fork the Project
2. Create your Feature Branch (`git checkout -b feature/AmazingFeature`)
3. Commit your Changes (`git commit -m 'Add some AmazingFeature'`)
4. Push to the Branch (`git push origin feature/AmazingFeature`)
5. Open a Pull Request

⭐ **If you find this project useful for your studies, research, or engineering practice, please consider giving it a star on GitHub! It helps more structural engineers discover open-source tools.**

---

## 📄 License

Distributed under the MIT License. See `LICENSE` for more information.

## ✉️ Contact & Support

Developed with passion for open and modern structural engineering.  
Have an idea or spotted a code clause we should add? Open an [Issue](https://github.com/) or start a discussion!
