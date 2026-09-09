"""
Configuration and Defaults for 2D RC Structural Analysis & Design Application.
Compliant with TS 500 (2000) and TBDY 2018 (Turkish Earthquake Code).
"""

import os

APP_NAME = "RC-FramePro | TS 500 & TBDY 2018 Structural Design & AI Copilot"
APP_VERSION = "2.0.0"

# --- Load local .env if present ---
_env_file = os.path.join(os.path.dirname(__file__), ".env")
if os.path.exists(_env_file):
    try:
        with open(_env_file, "r", encoding="utf-8") as _f:
            for _line in _f:
                _line = _line.strip()
                if _line and not _line.startswith("#") and "=" in _line:
                    _k, _v = _line.split("=", 1)
                    os.environ.setdefault(_k.strip(), _v.strip().strip('"').strip("'"))
    except Exception:
        pass

# --- NVIDIA NIM API Settings ---
DEFAULT_NVIDIA_API_KEY = os.environ.get("NVIDIA_API_KEY", "")
NVIDIA_BASE_URL = "https://integrate.api.nvidia.com/v1"
NVIDIA_CHAT_ENDPOINT = f"{NVIDIA_BASE_URL}/chat/completions"

# Available Models tested on the endpoint
AVAILABLE_MODELS = [
    "meta/llama-3.2-11b-vision-instruct",
    "moonshotai/kimi-k3",
    "nvidia/llama-3.1-nemotron-70b-instruct",
    "meta/llama-3.2-90b-vision-instruct",
    "deepseek-ai/deepseek-v4-pro-0813",
]
DEFAULT_MODEL = "meta/llama-3.2-11b-vision-instruct"

# --- Material Presets ---
CONCRETE_CLASSES = {
    "C20/25": {"f_ck": 20.0, "name": "C20/25"},
    "C25/30": {"f_ck": 25.0, "name": "C25/30"},
    "C30/37": {"f_ck": 30.0, "name": "C30/37"},
    "C35/45": {"f_ck": 35.0, "name": "C35/45"},
    "C40/50": {"f_ck": 40.0, "name": "C40/50"},
    "C50/60": {"f_ck": 50.0, "name": "C50/60"},
}
DEFAULT_CONCRETE = "C30/37"

STEEL_CLASSES = {
    "B420C": {"f_yk": 420.0, "name": "B420C", "E_s": 200000.0},
    "B500C": {"f_yk": 500.0, "name": "B500C", "E_s": 200000.0},
}
DEFAULT_STEEL = "B420C"

# Standard Rebar Diameters (mm)
STANDARD_REBAR_DIAMETERS = [12, 14, 16, 18, 20, 22, 25, 28, 32]
STANDARD_STIRRUP_DIAMETERS = [8, 10, 12]

# Code Constants
GAMMA_MC = 1.5   # Material safety factor for concrete (TS 500)
GAMMA_MS = 1.15  # Material safety factor for reinforcing steel (TS 500)
DEFAULT_CONCRETE_COVER = 40.0  # mm (Paspayı)
MAX_BEAM_REINFORCEMENT_RATIO = 0.02  # TS 500 rho_max for beams
MAX_COLUMN_REINFORCEMENT_RATIO = 0.04  # TBDY 2018 / TS 500 for columns
MIN_STIRRUP_DIAMETER_TBDY = 8.0  # mm
FIRST_STIRRUP_OFFSET = 50.0  # mm from support face
