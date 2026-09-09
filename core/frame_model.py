"""
Data structures for 2D Structural Frame Model.
Nodes, Elements, Supports, Loads, Cross-Sections, and Serialization.
"""

from __future__ import annotations
import math
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional, Tuple, Literal
from .materials import ConcreteMaterial, SteelMaterial, get_concrete, get_steel


@dataclass
class Node:
    """A 2D structural node in meters."""
    id: int
    x: float  # X coordinate in meters
    y: float  # Y coordinate in meters

    def distance_to(self, other: Node) -> float:
        return math.hypot(self.x - other.x, self.y - other.y)


@dataclass
class CrossSection:
    """
    Reinforced concrete cross section in millimeters.
    Supports Rectangular, T-Beam (Flanged), Circular, Triangular, and Trapezoidal shapes.
    """
    name: str
    b: float  # Width (mm) / Web width (bw) for T-beam / Diameter (D) for circular / Base width for triangular/trapezoidal
    h: float  # Height (mm) / Total depth for T-beam / Diameter (D) for circular / Height for triangular/trapezoidal
    shape: Literal["rectangular", "t_beam", "circular", "triangular", "trapezoidal"] = "rectangular"
    b_f: float = 0.0  # Flange width for T-beam (mm)
    h_f: float = 0.0  # Flange thickness for T-beam (mm)
    d_prime: float = 40.0  # Cover to centroid of reinforcement (mm)
    orientation: Literal["up", "down"] = "up"  # For triangular sections: 'up' (apex on top) or 'down' (apex at bottom)
    b_top: float = 0.0  # Top width for trapezoidal sections (mm)

    def __post_init__(self):
        if self.shape == "t_beam":
            if self.b_f <= 0:
                self.b_f = self.b * 2.5
            if self.h_f <= 0:
                self.h_f = 120.0
        elif self.shape == "circular":
            # For circular columns, depth equals diameter
            self.h = self.b
        elif self.shape == "trapezoidal":
            if self.b_top <= 0:
                self.b_top = self.b_f if self.b_f > 0 else self.b * 1.5

    @property
    def d(self) -> float:
        """Effective depth: d = h - d_prime (mm)."""
        return max(10.0, self.h - self.d_prime)

    @property
    def area_m2(self) -> float:
        """Cross-sectional area in m²."""
        if self.shape == "circular":
            # Ac = pi * D^2 / 4
            return (math.pi * (self.b ** 2) / 4.0) * 1e-6
        elif self.shape == "t_beam":
            # Ac = bw * (h - hf) + bf * hf
            web_area = self.b * max(0.0, self.h - self.h_f)
            flange_area = self.b_f * self.h_f
            return (web_area + flange_area) * 1e-6
        elif self.shape == "triangular":
            # Ac = 0.5 * b * h
            return (0.5 * self.b * self.h) * 1e-6
        elif self.shape == "trapezoidal":
            # Ac = (b_bot + b_top) / 2 * h
            b_top_eff = self.b_top if self.b_top > 0 else self.b
            return (0.5 * (self.b + b_top_eff) * self.h) * 1e-6
        else:
            # Rectangular
            return (self.b * self.h) * 1e-6

    @property
    def Iz_m4(self) -> float:
        """Second moment of area in m⁴ about the centroidal horizontal axis."""
        if self.shape == "circular":
            # Iz = pi * D^4 / 64
            return (math.pi * (self.b ** 4) / 64.0) * 1e-12
        elif self.shape == "t_beam":
            # Parallel axis theorem for T-section
            h_w = max(10.0, self.h - self.h_f)
            a1 = self.b * h_w
            y1 = h_w / 2.0  # Centroid from bottom

            a2 = self.b_f * self.h_f
            y2 = self.h - self.h_f / 2.0

            y_bar = (a1 * y1 + a2 * y2) / max(1.0, (a1 + a2))

            iz1 = (self.b * (h_w ** 3)) / 12.0
            iz2 = (self.b_f * (self.h_f ** 3)) / 12.0

            iz_total = (iz1 + a1 * ((y_bar - y1) ** 2)) + (iz2 + a2 * ((y2 - y_bar) ** 2))
            return iz_total * 1e-12
        elif self.shape == "triangular":
            # Iz = b * h^3 / 36 (about centroid at h/3 from base)
            return (self.b * (self.h ** 3) / 36.0) * 1e-12
        elif self.shape == "trapezoidal":
            # Iz = h^3 * (b^2 + 4*b*b_top + b_top^2) / (36 * (b + b_top))
            b_top_eff = self.b_top if self.b_top > 0 else self.b
            num = (self.h ** 3) * (self.b ** 2 + 4.0 * self.b * b_top_eff + b_top_eff ** 2)
            den = 36.0 * max(1.0, (self.b + b_top_eff))
            return (num / den) * 1e-12
        else:
            # Rectangular: b * h^3 / 12
            return (self.b * (self.h ** 3) / 12.0) * 1e-12


def get_standard_sections_catalog() -> Dict[str, CrossSection]:
    """Provides a ready-to-use catalog of standard Turkish construction sections."""
    return {
        # Standard Beams
        "K25/50": CrossSection("K25/50", b=250.0, h=500.0, shape="rectangular"),
        "K30/50": CrossSection("K30/50", b=300.0, h=500.0, shape="rectangular"),
        "K30/60": CrossSection("K30/60", b=300.0, h=600.0, shape="rectangular"),
        "K30/70": CrossSection("K30/70", b=300.0, h=700.0, shape="rectangular"),
        "T-K30/60 (bf=1000)": CrossSection("T-K30/60 (bf=1000)", b=300.0, h=600.0, shape="t_beam", b_f=1000.0, h_f=150.0),
        "T-K25/50 (bf=800)": CrossSection("T-K25/50 (bf=800)", b=250.0, h=500.0, shape="t_beam", b_f=800.0, h_f=120.0),
        # Standard Columns
        "S30/30": CrossSection("S30/30", b=300.0, h=300.0, shape="rectangular"),
        "S35/50": CrossSection("S35/50", b=350.0, h=500.0, shape="rectangular"),
        "S40/40": CrossSection("S40/40", b=400.0, h=400.0, shape="rectangular"),
        "S40/50": CrossSection("S40/50", b=400.0, h=500.0, shape="rectangular"),
        "S50/50": CrossSection("S50/50", b=500.0, h=500.0, shape="rectangular"),
        "D300 (Circular)": CrossSection("D300 (Circular)", b=300.0, h=300.0, shape="circular"),
        "D350 (Circular)": CrossSection("D350 (Circular)", b=350.0, h=350.0, shape="circular"),
        "D400 (Circular)": CrossSection("D400 (Circular)", b=400.0, h=400.0, shape="circular"),
        "D500 (Circular)": CrossSection("D500 (Circular)", b=500.0, h=500.0, shape="circular"),
        "D600 (Circular)": CrossSection("D600 (Circular)", b=600.0, h=600.0, shape="circular"),
        # Triangular & Trapezoidal Sections
        "TR30/50-Up (Triangular)": CrossSection("TR30/50-Up (Triangular)", b=300.0, h=500.0, shape="triangular", orientation="up"),
        "TR30/50-Down (Triangular)": CrossSection("TR30/50-Down (Triangular)", b=300.0, h=500.0, shape="triangular", orientation="down"),
        "TZ-B30/T50/H60 (Trapezoid)": CrossSection("TZ-B30/T50/H60 (Trapezoid)", b=300.0, h=600.0, shape="trapezoidal", b_top=500.0),
        "TZ-B25/T45/H50 (Yamuk: b1=25, b2=45, h=50)": CrossSection("TZ-B25/T45/H50 (Yamuk: b1=25, b2=45, h=50)", b=250.0, h=500.0, shape="trapezoidal", b_top=450.0),
        "TZ-B30/T60/H70 (Yamuk: b1=30, b2=60, h=70)": CrossSection("TZ-B30/T60/H70 (Yamuk: b1=30, b2=60, h=70)", b=300.0, h=700.0, shape="trapezoidal", b_top=600.0),
    }


@dataclass
class Support:
    """Boundary conditions at a node, supporting rigid constraints and Winkler elastic soil springs."""
    node_id: int
    support_type: Literal["fixed", "pinned", "roller", "spring"] = "pinned"
    spring_kx: float = 0.0   # Horizontal translational spring stiffness (kN/m)
    spring_ky: float = 0.0   # Vertical settlement spring stiffness (kN/m)
    spring_ktz: float = 0.0  # Rotational rocking spring stiffness (kNm/rad)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "node_id": self.node_id,
            "support_type": self.support_type,
            "spring_kx": self.spring_kx,
            "spring_ky": self.spring_ky,
            "spring_ktz": self.spring_ktz,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> Support:
        return cls(
            node_id=data["node_id"],
            support_type=data.get("support_type", "pinned"),
            spring_kx=data.get("spring_kx", 0.0),
            spring_ky=data.get("spring_ky", 0.0),
            spring_ktz=data.get("spring_ktz", 0.0),
        )


@dataclass
class DynamicConfig:
    """
    TBDY 2018 Dynamic and Seismic Modal Analysis Parameters:
    Ss, S1: Map spectral acceleration coefficients
    soil_class: ZA, ZB, ZC, ZD, ZE
    R: Response modification factor (Taşıyıcı Sistem Davranış Katsayısı, e.g. 8.0)
    I: Building importance factor (Bina Önem Katsayısı, e.g. 1.0)
    D: Overstrength factor (Dayanım Fazlalığı Katsayısı, e.g. 3.0)
    live_load_reduction_n: Live load mass participation factor (e.g. 0.30 for residential/office)
    use_cracked_sections: Apply TBDY 2018 Table 4.2 stiffness reductions (0.35 for beams, 0.70 for columns)
    """
    Ss: float = 1.50
    S1: float = 0.40
    soil_class: str = "ZC"
    R: float = 8.0
    I: float = 1.0
    D: float = 3.0
    live_load_reduction_n: float = 0.30
    use_cracked_sections: bool = False

    def get_site_coefficients(self) -> tuple[float, float]:
        """Returns (Fs, F1) site coefficients per TBDY 2018 Table 2.1 & 2.2."""
        sc = self.soil_class.upper()
        if sc == "ZA":
            return 0.8, 0.8
        elif sc == "ZB":
            return 0.9, 0.8
        elif sc == "ZC":
            fs = 1.2 if self.Ss <= 0.75 else (1.0 if self.Ss >= 1.25 else 1.1)
            f1 = 1.5 if self.S1 <= 0.3 else (1.3 if self.S1 >= 0.5 else 1.4)
            return fs, f1
        elif sc == "ZD":
            fs = 1.3 if self.Ss <= 0.75 else (1.1 if self.Ss >= 1.25 else 1.2)
            f1 = 2.0 if self.S1 <= 0.2 else (1.6 if self.S1 >= 0.4 else 1.8)
            return fs, f1
        else:  # ZE
            fs = 1.7 if self.Ss <= 0.5 else (1.2 if self.Ss >= 1.0 else 1.4)
            f1 = 2.8 if self.S1 <= 0.2 else (2.0 if self.S1 >= 0.4 else 2.4)
            return fs, f1

    def get_spectrum_parameters(self) -> Dict[str, float]:
        """Calculates SDS, SD1, TA, TB, TL per TBDY 2018 Section 2.3.4."""
        Fs, F1 = self.get_site_coefficients()
        S_DS = self.Ss * Fs
        S_D1 = self.S1 * F1
        TA = 0.2 * (S_D1 / max(1e-4, S_DS))
        TB = S_D1 / max(1e-4, S_DS)
        TL = 6.0
        return {
            "Fs": Fs, "F1": F1,
            "S_DS": S_DS, "S_D1": S_D1,
            "TA": TA, "TB": TB, "TL": TL
        }

    def Sae(self, T: float) -> float:
        """TBDY 2018 Elastic Horizontal Design Acceleration Spectrum (g)."""
        p = self.get_spectrum_parameters()
        s_ds, s_d1, ta, tb, tl = p["S_DS"], p["S_D1"], p["TA"], p["TB"], p["TL"]
        if T < 0.0:
            return s_ds
        if T < ta:
            return (0.4 + 0.6 * (T / max(1e-4, ta))) * s_ds
        elif T <= tb:
            return s_ds
        elif T <= tl:
            return s_d1 / max(1e-4, T)
        else:
            return (s_d1 * tl) / (max(1e-4, T) ** 2)

    def SaR(self, T: float) -> float:
        """Reduced Design Spectral Acceleration SaR(T) per TBDY 2018 Eq. 4.1."""
        sae = self.Sae(T)
        p = self.get_spectrum_parameters()
        tb = p["TB"]
        r = self.R
        i = self.I
        if T >= tb:
            Ra = r / i
        else:
            Ra = 1.0 + (r / i - 1.0) * (T / max(1e-4, tb))
        return sae / max(1.0, Ra)

    def calc_Sae(self, T: float) -> float:
        return self.Sae(T)

    def calc_SaR(self, T: float) -> float:
        return self.SaR(T)

    @property
    def S_S(self) -> float:
        return self.Ss

    @S_S.setter
    def S_S(self, val: float):
        self.Ss = val

    @property
    def S_1(self) -> float:
        return self.S1

    @S_1.setter
    def S_1(self, val: float):
        self.S1 = val

    def to_dict(self) -> Dict[str, Any]:
        return {
            "Ss": self.Ss,
            "S1": self.S1,
            "soil_class": self.soil_class,
            "R": self.R,
            "I": self.I,
            "D": self.D,
            "live_load_reduction_n": self.live_load_reduction_n,
            "use_cracked_sections": self.use_cracked_sections,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> DynamicConfig:
        return cls(
            Ss=data.get("Ss", 1.50),
            S1=data.get("S1", 0.40),
            soil_class=data.get("soil_class", "ZC"),
            R=data.get("R", 8.0),
            I=data.get("I", 1.0),
            D=data.get("D", 3.0),
            live_load_reduction_n=data.get("live_load_reduction_n", 0.30),
            use_cracked_sections=data.get("use_cracked_sections", False),
        )


@dataclass
class ModeShape:
    """Dynamic natural mode of vibration."""
    mode_index: int                       # 1, 2, 3...
    period_s: float                       # T (s)
    frequency_hz: float                   # f (Hz)
    omega_rad_s: float                    # omega (rad/s)
    effective_mass_x_ton: float           # Modal effective mass in X direction (ton)
    mass_participation_x_pct: float       # Effective mass / Total building mass (%)
    displacements: Dict[int, tuple[float, float, float]] # node_id -> (phi_x, phi_y, phi_theta) normalized to 1.0
    spectral_accel_g: float               # SaR(T) in g
    modal_base_shear_kN: float            # Vt_i = Meff * SaR * g
    cumulative_mass_pct: float = 0.0

    @property
    def mode_number(self) -> int:
        return self.mode_index

    @property
    def period(self) -> float:
        return self.period_s

    @property
    def frequency(self) -> float:
        return self.frequency_hz

    @property
    def angular_frequency(self) -> float:
        return self.omega_rad_s

    @property
    def effective_mass_ton(self) -> float:
        return self.effective_mass_x_ton

    @property
    def mass_participation_pct(self) -> float:
        return self.mass_participation_x_pct

    @property
    def spectral_acceleration_g(self) -> float:
        return self.spectral_accel_g


@dataclass
class ModalResult:
    """Complete results of TBDY 2018 Eigenvalue Modal & Response Spectrum Analysis."""
    modes: List[ModeShape]
    total_mass_ton: float
    base_shear_CQC_kN: float
    base_shear_SRSS_kN: float
    cracked_stiffness_used: bool

    @property
    def cumulative_mass_ratio_pct(self) -> float:
        return sum(m.mass_participation_x_pct for m in self.modes)



# Standard TS 500 / TS 498 / TBDY 2018 Load Combinations
LOAD_COMBINATIONS: Dict[str, Dict[str, Any]] = {
    "1.4G + 1.6Q": {"G": 1.4, "Q": 1.6, "E": 0.0, "W": 0.0, "name": "TS 500 Temel Düşey (Yerçekimi)"},
    "1.0G + 1.0Q + 1.0E": {"G": 1.0, "Q": 1.0, "E": 1.0, "W": 0.0, "name": "TBDY 2018 Deprem (+X)"},
    "1.0G + 1.0Q - 1.0E": {"G": 1.0, "Q": 1.0, "E": -1.0, "W": 0.0, "name": "TBDY 2018 Deprem (-X)"},
    "0.9G + 1.0E": {"G": 0.9, "Q": 0.0, "E": 1.0, "W": 0.0, "name": "TBDY 2018 Hafif Zati Deprem (+X)"},
    "0.9G - 1.0E": {"G": 0.9, "Q": 0.0, "E": -1.0, "W": 0.0, "name": "TBDY 2018 Hafif Zati Deprem (-X)"},
    "1.0G + 1.3Q + 1.3W": {"G": 1.0, "Q": 1.3, "E": 0.0, "W": 1.3, "name": "TS 498 / TS 500 Rüzgar"},
    "1.0G + 1.0Q (Service)": {"G": 1.0, "Q": 1.0, "E": 0.0, "W": 0.0, "name": "Kullanılabilirlik / Sehim"},
    "Total (Unfactored)": {"G": 1.0, "Q": 1.0, "E": 1.0, "W": 1.0, "name": "Tüm Yükler (Katsayısız)"},
}


@dataclass
class DistributedLoad:
    """
    Distributed load on an element in kN/m.
    Supports Uniform, Triangular (increasing/decreasing), Trapezoidal, and Partial distributions.
    """
    element_id: int
    q: float = -25.0  # Backward-compatible uniform magnitude or base intensity
    q1: Optional[float] = None  # Start load intensity in kN/m (negative for downward)
    q2: Optional[float] = None  # End load intensity in kN/m (negative for downward)
    x_start_rel: float = 0.0    # Normalized start location along member (0.0 to 1.0)
    x_end_rel: float = 1.0      # Normalized end location along member (0.0 to 1.0)
    load_type: str = "uniform"  # "uniform", "triangular", "trapezoidal", "partial"
    load_case: str = "G"        # "G" (Dead), "Q" (Live), "E" (Earthquake), "W" (Wind), "Total"

    def __post_init__(self):
        if self.q1 is None:
            self.q1 = self.q
        if self.q2 is None:
            if self.load_type == "triangular":
                self.q2 = 0.0
            else:
                self.q2 = self.q1
        if self.q is None:
            self.q = self.q1

    def get_q_at(self, rel_x: float) -> float:
        """Returns the load intensity at relative coordinate rel_x (0.0 to 1.0)."""
        if rel_x < (self.x_start_rel - 1e-4) or rel_x > (self.x_end_rel + 1e-4):
            return 0.0
        span = max(1e-4, self.x_end_rel - self.x_start_rel)
        t = max(0.0, min(1.0, (rel_x - self.x_start_rel) / span))
        val_q1 = self.q1 if self.q1 is not None else self.q
        val_q2 = self.q2 if self.q2 is not None else val_q1
        return (1.0 - t) * val_q1 + t * val_q2

    def to_dict(self) -> Dict[str, Any]:
        return {
            "element_id": self.element_id,
            "q": self.q,
            "q1": self.q1,
            "q2": self.q2,
            "x_start_rel": self.x_start_rel,
            "x_end_rel": self.x_end_rel,
            "load_type": self.load_type,
            "load_case": self.load_case,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> DistributedLoad:
        return cls(
            element_id=data["element_id"],
            q=data.get("q", -25.0),
            q1=data.get("q1"),
            q2=data.get("q2"),
            x_start_rel=data.get("x_start_rel", 0.0),
            x_end_rel=data.get("x_end_rel", 1.0),
            load_type=data.get("load_type", "uniform"),
            load_case=data.get("load_case", "G"),
        )


@dataclass
class ElementPointLoad:
    """Concentrated point load applied at an arbitrary position along an element's span."""
    element_id: int
    x_rel: float = 0.5   # Normalized location along member span (0.0 to 1.0)
    P: float = -50.0     # Transverse / vertical concentrated force (kN, negative downward)
    Px: float = 0.0      # Axial force along element (kN)
    load_case: str = "G" # "G" (Dead), "Q" (Live), "E" (Earthquake), "W" (Wind), "Total"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "element_id": self.element_id,
            "x_rel": self.x_rel,
            "P": self.P,
            "Px": self.Px,
            "load_case": self.load_case,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> ElementPointLoad:
        return cls(
            element_id=data["element_id"],
            x_rel=data.get("x_rel", 0.5),
            P=data.get("P", -50.0),
            Px=data.get("Px", 0.0),
            load_case=data.get("load_case", "G"),
        )


@dataclass
class PointLoad:
    """Point load applied at a node in kN, plus optional bending moment Mz (kNm)."""
    node_id: int
    Fx: float = 0.0      # Horizontal force (kN)
    Fy: float = 0.0      # Vertical force (kN, negative for downward)
    Mz: float = 0.0      # Nodal bending moment (kNm, positive counter-clockwise)
    load_case: str = "G" # "G" (Dead), "Q" (Live), "E" (Earthquake), "W" (Wind), "Total"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "node_id": self.node_id,
            "Fx": self.Fx,
            "Fy": self.Fy,
            "Mz": self.Mz,
            "load_case": self.load_case,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> PointLoad:
        return cls(
            node_id=data["node_id"],
            Fx=data.get("Fx", 0.0),
            Fy=data.get("Fy", 0.0),
            Mz=data.get("Mz", 0.0),
            load_case=data.get("load_case", "G"),
        )


@dataclass
class LapSpliceConfig:
    """
    Configuration for rebar lap splice detailing according to TS 500 (9.2) & TBDY 2018 (7.4.2 / 7.3.5).
    """
    mode: str = "auto_tbdy"  # "auto_tbdy" or "manual"
    location_zone: str = "midspan"  # "midspan" (permitted), "left_support" (forbidden in confinement), "right_support", "custom"
    rel_pos: float = 0.5  # Normalized position along member (0.0 to 1.0)
    lap_length_mm: Optional[float] = None  # None -> auto-calculated as 1.5 * l_b
    splice_ratio: float = 0.5  # 0.5 (50% spliced) or 1.0 (100% spliced)
    s_lap_stirrup_mm: Optional[float] = None  # Transverse spacing along lap zone (None -> min(h/4, 100))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "mode": self.mode,
            "location_zone": self.location_zone,
            "rel_pos": self.rel_pos,
            "lap_length_mm": self.lap_length_mm,
            "splice_ratio": self.splice_ratio,
            "s_lap_stirrup_mm": self.s_lap_stirrup_mm,
        }

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> Optional[LapSpliceConfig]:
        if not data:
            return None
        return cls(**data)


@dataclass
class JointConfig:
    """
    Configuration for beam-column joint / support seating detailing per TBDY 2018 (7.5, 7.4.3) & TS 500 (11.2).
    """
    joint_type: str = "monolithic"  # "monolithic", "bearing_seat", "bracket_corbel"
    support_width_mm: Optional[float] = None  # Column / support dimension in member direction (None -> auto-detect)
    bearing_length_mm: Optional[float] = None  # How much of beam is seated on support (None -> full support width)
    hook_type: str = "90_standard_hook"  # "90_standard_hook", "straight_anchorage", "continuous"
    user_override: bool = False  # If True, user explicitly configured parameters

    def to_dict(self) -> Dict[str, Any]:
        return {
            "joint_type": self.joint_type,
            "support_width_mm": self.support_width_mm,
            "bearing_length_mm": self.bearing_length_mm,
            "hook_type": self.hook_type,
            "user_override": self.user_override,
        }

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> Optional[JointConfig]:
        if not data:
            return None
        return cls(**data)


@dataclass
class Element:
    """A 2D frame element connecting two nodes."""
    id: int
    node_start_id: int
    node_end_id: int
    section: CrossSection
    concrete: ConcreteMaterial = field(default_factory=get_concrete)
    steel: SteelMaterial = field(default_factory=get_steel)
    element_type: Optional[Literal["beam", "column"]] = None
    # Multi-Section support (variable cross-sections along span)
    is_multi_section: bool = False
    sub_segments: Optional[List[Dict[str, Any]]] = None  # Composite sub-segments preserving individual tapers/kamas
    section_left: Optional[CrossSection] = None   # Sol Mesnet Kesiti
    section_mid: Optional[CrossSection] = None    # Açıklık Kesiti
    section_right: Optional[CrossSection] = None  # Sağ Mesnet Kesiti
    zone_ratios: Tuple[float, float, float] = (0.2, 0.6, 0.2)  # Proportions of span L: Left, Mid, Right
    step_alignment: Literal["top_flush", "bottom_flush", "symmetric"] = "top_flush"  # Step junction alignment

    # Tapered / Haunched Member attributes (Lineer Değişken / kx Eğimli Profil)
    is_tapered: bool = False
    taper_type: Literal["linear", "haunch_double", "stepped"] = "linear"
    h_start: float = 600.0  # Depth at start node in mm
    h_end: float = 300.0    # Depth at end node in mm
    h_mid: float = 400.0    # Depth at midspan for double haunch in mm
    b_start: float = 300.0  # Width at start node in mm
    b_end: float = 300.0    # Width at end node in mm
    taper_alignment: Literal["bottom_haunch", "symmetric", "top_haunch"] = "bottom_haunch"
    length: Optional[float] = None

    # Lap Splice (Bindirmeli Ek) configuration per TS 500 / TBDY 2018
    lap_splice: Optional[LapSpliceConfig] = None
    # Joint & Support Seating Detailing per TBDY 2018 7.5 & TS 500 11.2
    joint_left: Optional[JointConfig] = None
    joint_right: Optional[JointConfig] = None

    def get_lap_splice_config(self) -> LapSpliceConfig:
        if self.lap_splice is None:
            self.lap_splice = LapSpliceConfig()
        return self.lap_splice

    def get_joint_left_config(self) -> JointConfig:
        if self.joint_left is None:
            self.joint_left = JointConfig()
        return self.joint_left

    def get_joint_right_config(self) -> JointConfig:
        if self.joint_right is None:
            self.joint_right = JointConfig()
        return self.joint_right

    def set_lap_splice(
        self,
        mode: str = "auto_tbdy",
        location_zone: str = "midspan",
        rel_pos: float = 0.5,
        lap_length_mm: Optional[float] = None,
        splice_ratio: float = 0.5,
        s_lap_stirrup_mm: Optional[float] = None
    ):
        self.lap_splice = LapSpliceConfig(
            mode=mode,
            location_zone=location_zone,
            rel_pos=rel_pos,
            lap_length_mm=lap_length_mm,
            splice_ratio=splice_ratio,
            s_lap_stirrup_mm=s_lap_stirrup_mm
        )

    def set_joint_detailing(
        self,
        end: str = "left",
        joint_type: str = "monolithic",
        support_width_mm: Optional[float] = None,
        bearing_length_mm: Optional[float] = None,
        hook_type: str = "90_standard_hook"
    ):
        cfg = JointConfig(
            joint_type=joint_type,
            support_width_mm=support_width_mm,
            bearing_length_mm=bearing_length_mm,
            hook_type=hook_type,
            user_override=True
        )
        if end.lower() in ("left", "start", "sol"):
            self.joint_left = cfg
        else:
            self.joint_right = cfg

    def get_slope_k(self, length_m: Optional[float] = None) -> float:
        """
        Returns linear slope k = (h_end - h_start) / L_mm.
        Positive k: depth increases linearly along member (+kx artan).
        Negative k: depth decreases linearly along member (-kx azalan).
        """
        L = length_m if length_m is not None else (self.length if self.length is not None else 5.0)
        L_mm = max(100.0, L * 1000.0)
        return (self.h_end - self.h_start) / L_mm

    @property
    def has_taper(self) -> bool:
        """Returns True if this element or any of its sub-segments is tapered/haunched."""
        if self.sub_segments:
            return any(s.get("is_tapered", False) for s in self.sub_segments)
        return self.is_tapered

    def get_h_at_rel(self, t: float) -> float:
        """Returns depth in mm at normalized coordinate t in [0.0, 1.0]."""
        if self.sub_segments:
            t_clamped = max(0.0, min(1.0, float(t)))
            for sub in self.sub_segments:
                ts = sub["t_start"]
                te = sub["t_end"]
                if (ts - 1e-5) <= t_clamped <= (te + 1e-5) or (t_clamped >= te and sub is self.sub_segments[-1]):
                    span = max(1e-5, te - ts)
                    tau = max(0.0, min(1.0, (t_clamped - ts) / span))
                    if sub.get("is_tapered"):
                        hs = sub.get("h_start", 600.0)
                        he = sub.get("h_end", 600.0)
                        return max(50.0, hs + tau * (he - hs))
                    else:
                        sec = sub.get("section")
                        h_val = sub.get("h_start", sec.h if sec else 600.0)
                        return max(50.0, float(h_val))
            return self.section.h

        if not self.is_tapered:
            if self.is_multi_section:
                return self.get_section_at(t).h
            return self.section.h
        if self.taper_type == "linear":
            return max(50.0, self.h_start + t * (self.h_end - self.h_start))
        elif self.taper_type == "haunch_double":
            if t <= 0.5:
                frac = t / 0.5
                return max(50.0, self.h_start + frac * (self.h_mid - self.h_start))
            else:
                frac = (t - 0.5) / 0.5
                return max(50.0, self.h_mid + frac * (self.h_end - self.h_mid))
        else:
            return max(50.0, self.h_start + t * (self.h_end - self.h_start))

    def get_b_at_rel(self, t: float) -> float:
        """Returns width in mm at normalized coordinate t in [0.0, 1.0]."""
        if self.sub_segments:
            t_clamped = max(0.0, min(1.0, float(t)))
            for sub in self.sub_segments:
                ts = sub["t_start"]
                te = sub["t_end"]
                if (ts - 1e-5) <= t_clamped <= (te + 1e-5) or (t_clamped >= te and sub is self.sub_segments[-1]):
                    span = max(1e-5, te - ts)
                    tau = max(0.0, min(1.0, (t_clamped - ts) / span))
                    if sub.get("is_tapered"):
                        bs = sub.get("b_start", 300.0)
                        be = sub.get("b_end", 300.0)
                        return max(50.0, bs + tau * (be - bs))
                    else:
                        sec = sub.get("section")
                        b_val = sub.get("b_start", sec.b if sec else 300.0)
                        return max(50.0, float(b_val))
            return self.section.b

        if not self.is_tapered:
            if self.is_multi_section:
                return self.get_section_at(t).b
            return self.section.b
        return max(50.0, self.b_start + t * (self.b_end - self.b_start))

    def get_section_at_rel(self, t: float) -> CrossSection:
        """Returns an instantaneous CrossSection at normalized position t."""
        if self.sub_segments:
            t_clamped = max(0.0, min(1.0, float(t)))
            for sub in self.sub_segments:
                ts = sub["t_start"]
                te = sub["t_end"]
                if (ts - 1e-5) <= t_clamped <= (te + 1e-5) or (t_clamped >= te and sub is self.sub_segments[-1]):
                    base_sec = sub.get("section") or self.section
                    if sub.get("is_tapered"):
                        span = max(1e-5, te - ts)
                        tau = max(0.0, min(1.0, (t_clamped - ts) / span))
                        hs = sub.get("h_start", 600.0)
                        he = sub.get("h_end", 600.0)
                        bs = sub.get("b_start", 300.0)
                        be = sub.get("b_end", 300.0)
                        h_t = max(50.0, hs + tau * (he - hs))
                        b_t = max(50.0, bs + tau * (be - bs))
                        return CrossSection(
                            name=f"Tapered_{int(b_t)}x{int(h_t)}",
                            b=b_t,
                            h=h_t,
                            shape=base_sec.shape,
                            b_f=base_sec.b_f,
                            h_f=base_sec.h_f,
                            d_prime=base_sec.d_prime,
                            orientation=getattr(base_sec, "orientation", "up"),
                            b_top=getattr(base_sec, "b_top", 0.0)
                        )
                    else:
                        return base_sec
            return self.section

        if not self.is_tapered:
            return self.get_section_at(t)
        h_t = self.get_h_at_rel(t)
        b_t = self.get_b_at_rel(t)
        return CrossSection(
            name=f"{self.section.name}_{int(b_t)}x{int(h_t)}",
            b=b_t,
            h=h_t,
            shape=self.section.shape,
            b_f=self.section.b_f,
            h_f=self.section.h_f,
            d_prime=self.section.d_prime,
            orientation=getattr(self.section, "orientation", "up"),
            b_top=getattr(self.section, "b_top", 0.0)
        )

    def set_tapered(
        self,
        h_start: float,
        h_end: float,
        b_start: Optional[float] = None,
        b_end: Optional[float] = None,
        taper_type: Literal["linear", "haunch_double", "stepped"] = "linear",
        h_mid: Optional[float] = None,
        taper_alignment: Literal["bottom_haunch", "symmetric", "top_haunch"] = "bottom_haunch",
        b: Optional[float] = None
    ):
        """Configure element as a tapered / haunched member with linear kx slope."""
        self.is_tapered = True
        self.taper_type = taper_type
        self.h_start = float(h_start)
        self.h_end = float(h_end)
        self.h_mid = float(h_mid if h_mid is not None else (h_start + h_end) / 2.0)
        default_b = b if b is not None else self.section.b
        self.b_start = float(b_start if b_start is not None else default_b)
        self.b_end = float(b_end if b_end is not None else default_b)
        self.taper_alignment = taper_alignment
        avg_h = (self.h_start + self.h_end) / 2.0
        avg_b = (self.b_start + self.b_end) / 2.0
        self.section = CrossSection(
            name=f"Tapered_{int(avg_b)}x{int(avg_h)}",
            b=avg_b,
            h=avg_h,
            shape=self.section.shape,
            b_f=self.section.b_f,
            h_f=self.section.h_f,
            d_prime=self.section.d_prime,
            orientation=getattr(self.section, "orientation", "up"),
            b_top=getattr(self.section, "b_top", 0.0)
        )

    def clear_tapered(self):
        """Revert from tapered mode."""
        self.is_tapered = False

    def get_left_section(self) -> CrossSection:
        """Returns the Left Support cross section (Sol Mesnet)."""
        if self.sub_segments:
            return self.get_section_at_rel(0.0)
        if self.is_multi_section and self.section_left is not None:
            return self.section_left
        return self.section

    def get_mid_section(self) -> CrossSection:
        """Returns the Midspan cross section (Açıklık)."""
        if self.sub_segments:
            return self.get_section_at_rel(0.5)
        if self.is_multi_section and self.section_mid is not None:
            return self.section_mid
        return self.section

    def get_right_section(self) -> CrossSection:
        """Returns the Right Support cross section (Sağ Mesnet)."""
        if self.sub_segments:
            return self.get_section_at_rel(1.0)
        if self.is_multi_section and self.section_right is not None:
            return self.section_right
        return self.section

    def get_section_at(self, t: float) -> CrossSection:
        """Return cross-section at normalized parameter t in [0.0, 1.0]."""
        if self.sub_segments:
            return self.get_section_at_rel(t)
        if not self.is_multi_section:
            return self.section
        r1, r2, r3 = self.zone_ratios
        total = r1 + r2 + r3
        if total > 0:
            r1_n, r3_n = r1 / total, r3 / total
        else:
            r1_n, r3_n = 0.5, 0.5
        if t < r1_n:
            return self.get_left_section()
        elif t > (1.0 - r3_n):
            return self.get_right_section()
        else:
            if r2 <= 1e-4:
                return self.get_right_section() if t >= r1_n else self.get_left_section()
            return self.get_mid_section()

    def set_multi_section(
        self,
        sec_left: CrossSection,
        sec_mid: CrossSection,
        sec_right: CrossSection,
        zone_ratios: Tuple[float, float, float] = (0.2, 0.6, 0.2)
    ):
        """Configure element with distinct Left Support, Midspan, and Right Support sections."""
        self.is_multi_section = True
        self.section_left = sec_left
        self.section_mid = sec_mid
        self.section_right = sec_right
        self.zone_ratios = zone_ratios
        self.section = sec_mid  # Representative section

    def clear_multi_section(self):
        """Revert to a single uniform cross-section."""
        self.is_multi_section = False
        self.section_left = None
        self.section_mid = None
        self.section_right = None

    def determine_type(self, node_start: Node, node_end: Node) -> Literal["beam", "column"]:
        """Auto-detect beam vs column based on inclination angle."""
        dx = abs(node_end.x - node_start.x)
        dy = abs(node_end.y - node_start.y)
        angle_rad = math.atan2(dy, dx)
        angle_deg = math.degrees(angle_rad)
        if angle_deg > 45.0:
            return "column"
        return "beam"


class StructuralModel:
    """
    Complete in-memory model of the 2D frame structure.
    Provides methods for adding/editing elements, querying geometry,
    and serializing to/from JSON.
    """
    def __init__(self, name: str = "Betonarme Çerçeve"):
        self.name: str = name
        self.nodes: Dict[int, Node] = {}
        self.elements: Dict[int, Element] = {}
        self.supports: Dict[int, Support] = {}
        self.distributed_loads: List[DistributedLoad] = []
        self.point_loads: List[PointLoad] = []
        self.element_point_loads: List[ElementPointLoad] = []
        self.active_combination: str = "Total (Unfactored)"
        self.dynamic_config: DynamicConfig = DynamicConfig()
        self.use_cracked_sections: bool = False
        self._next_node_id = 1
        self._next_element_id = 1

    def clear(self):
        """Reset the model."""
        self.name = "Betonarme Çerçeve"
        self.nodes.clear()
        self.elements.clear()
        self.supports.clear()
        self.distributed_loads.clear()
        self.point_loads.clear()
        self.element_point_loads.clear()
        self.active_combination = "Total (Unfactored)"
        self.dynamic_config = DynamicConfig()
        self.use_cracked_sections = False
        self._next_node_id = 1
        self._next_element_id = 1

    def add_node(self, x: float, y: float, node_id: Optional[int] = None, snap_tolerance: float = 0.05) -> Node:
        """
        Add a node or reuse an existing one if within snap_tolerance (m).
        """
        for existing in self.nodes.values():
            if math.hypot(existing.x - x, existing.y - y) <= snap_tolerance:
                return existing

        if node_id is None:
            while self._next_node_id in self.nodes:
                self._next_node_id += 1
            node_id = self._next_node_id

        node = Node(id=node_id, x=round(x, 4), y=round(y, 4))
        self.nodes[node_id] = node
        return node

    def add_element(
        self,
        node_start_id: int,
        node_end_id: int,
        section: CrossSection,
        concrete: Optional[ConcreteMaterial] = None,
        steel: Optional[SteelMaterial] = None,
        element_type: Optional[Literal["beam", "column"]] = None,
        element_id: Optional[int] = None
    ) -> Element:
        """Add a frame element connecting two nodes."""
        if node_start_id not in self.nodes or node_end_id not in self.nodes:
            raise ValueError(f"Nodes {node_start_id} and {node_end_id} must exist in the model.")
        if node_start_id == node_end_id:
            raise ValueError("Start and end nodes must be distinct.")

        if element_id is None:
            while self._next_element_id in self.elements:
                self._next_element_id += 1
            element_id = self._next_element_id

        conc = concrete or get_concrete()
        st = steel or get_steel()
        n1 = self.nodes[node_start_id]
        n2 = self.nodes[node_end_id]
        el_len = math.hypot(n2.x - n1.x, n2.y - n1.y)
        el = Element(
            id=element_id,
            node_start_id=node_start_id,
            node_end_id=node_end_id,
            section=section,
            concrete=conc,
            steel=st,
            element_type=element_type,
            length=el_len
        )
        if el.element_type is None:
            el.element_type = el.determine_type(n1, n2)

        self.elements[element_id] = el
        return el

    def get_element_length(self, element_id: int) -> float:
        """Returns length in meters of the specified element."""
        if element_id not in self.elements:
            return 1.0
        el = self.elements[element_id]
        if el.length is not None:
            return el.length
        n1 = self.nodes.get(el.node_start_id)
        n2 = self.nodes.get(el.node_end_id)
        if n1 and n2:
            el.length = math.hypot(n2.x - n1.x, n2.y - n1.y)
            return el.length
        return 5.0

    def set_support(self, node_id: int, support_type: Literal["fixed", "pinned", "roller"]):
        """Assign support condition to a node."""
        if node_id not in self.nodes:
            raise ValueError(f"Node {node_id} does not exist.")
        self.supports[node_id] = Support(node_id=node_id, support_type=support_type)

    def set_spring_support(
        self,
        node_id: int,
        spring_kx: float = 0.0,
        spring_ky: float = 0.0,
        spring_ktz: float = 0.0,
        kx: Optional[float] = None,
        ky: Optional[float] = None,
        ktz: Optional[float] = None,
        **kwargs
    ):
        """Assign Winkler elastic soil spring support to a node."""
        if node_id not in self.nodes:
            raise ValueError(f"Node {node_id} does not exist.")
        val_kx = kx if kx is not None else spring_kx
        val_ky = ky if ky is not None else spring_ky
        val_ktz = ktz if ktz is not None else spring_ktz
        self.supports[node_id] = Support(
            node_id=node_id,
            support_type="spring",
            spring_kx=val_kx,
            spring_ky=val_ky,
            spring_ktz=val_ktz
        )

    def remove_support(self, node_id: int):
        self.supports.pop(node_id, None)

    def add_distributed_load(
        self,
        element_id: int,
        q: float = -25.0,
        q1: Optional[float] = None,
        q2: Optional[float] = None,
        x_start_rel: float = 0.0,
        x_end_rel: float = 1.0,
        load_type: str = "uniform",
        load_case: str = "G",
        clear_existing: bool = True,
        **kwargs
    ):
        """Add a distributed load (kN/m) on element with support for linear, triangular, and trapezoidal variations."""
        if element_id not in self.elements:
            raise ValueError(f"Element {element_id} does not exist.")

        # Support alias kwargs
        if "q_start" in kwargs and q1 is None:
            q1 = kwargs["q_start"]
        if "q_end" in kwargs and q2 is None:
            q2 = kwargs["q_end"]
        if "shape" in kwargs:
            load_type = kwargs["shape"]
        if "load_type" in kwargs:
            load_type = kwargs["load_type"]
        if "start_x" in kwargs and "end_x" in kwargs:
            L_el = self.get_element_length(element_id)
            if L_el > 1e-4:
                x_start_rel = max(0.0, min(1.0, kwargs["start_x"] / L_el))
                x_end_rel = max(0.0, min(1.0, kwargs["end_x"] / L_el))

        # Filter out existing load on this element and load_case if clear_existing is True
        if clear_existing:
            self.distributed_loads = [
                dl for dl in self.distributed_loads
                if not (dl.element_id == element_id and dl.load_case == load_case)
            ]

        val_q1 = q1 if q1 is not None else q
        val_q2 = q2 if q2 is not None else (0.0 if load_type == "triangular" else val_q1)
        if abs(val_q1) > 1e-4 or abs(val_q2) > 1e-4:
            self.distributed_loads.append(DistributedLoad(
                element_id=element_id,
                q=val_q1,
                q1=val_q1,
                q2=val_q2,
                x_start_rel=x_start_rel,
                x_end_rel=x_end_rel,
                load_type=load_type,
                load_case=load_case
            ))

    def add_point_load(
        self,
        node_id: int,
        Fx: float = 0.0,
        Fy: float = 0.0,
        Mz: float = 0.0,
        load_case: str = "G"
    ):
        """Add a concentrated point load (kN) and optional bending moment Mz (kNm) at a node."""
        if node_id not in self.nodes:
            raise ValueError(f"Node {node_id} does not exist.")
        self.point_loads = [
            pl for pl in self.point_loads
            if not (pl.node_id == node_id and pl.load_case == load_case)
        ]
        if abs(Fx) > 1e-4 or abs(Fy) > 1e-4 or abs(Mz) > 1e-4:
            self.point_loads.append(PointLoad(
                node_id=node_id,
                Fx=Fx,
                Fy=Fy,
                Mz=Mz,
                load_case=load_case
            ))

    def add_element_point_load(
        self,
        element_id: int,
        x_rel: float = 0.5,
        P: float = -50.0,
        Px: float = 0.0,
        load_case: str = "G"
    ):
        """Add a concentrated point load along element span."""
        if element_id not in self.elements:
            raise ValueError(f"Element {element_id} does not exist.")
        self.element_point_loads = [
            epl for epl in self.element_point_loads
            if not (epl.element_id == element_id and epl.load_case == load_case and abs(epl.x_rel - x_rel) < 1e-3)
        ]
        if abs(P) > 1e-4 or abs(Px) > 1e-4:
            self.element_point_loads.append(ElementPointLoad(
                element_id=element_id,
                x_rel=x_rel,
                P=P,
                Px=Px,
                load_case=load_case
            ))

    def remove_distributed_load(
        self,
        element_id: int,
        load_case: Optional[str] = None,
        load_obj: Optional[DistributedLoad] = None
    ) -> bool:
        """Remove a specific distributed load from an element."""
        orig_len = len(self.distributed_loads)
        if load_obj is not None:
            self.distributed_loads = [dl for dl in self.distributed_loads if dl is not load_obj]
        elif load_case is not None:
            self.distributed_loads = [
                dl for dl in self.distributed_loads
                if not (dl.element_id == element_id and dl.load_case == load_case)
            ]
        else:
            self.distributed_loads = [
                dl for dl in self.distributed_loads
                if dl.element_id != element_id
            ]
        return len(self.distributed_loads) < orig_len

    def remove_element_point_load(
        self,
        element_id: int,
        load_case: Optional[str] = None,
        x_rel: Optional[float] = None,
        load_obj: Optional[ElementPointLoad] = None
    ) -> bool:
        """Remove a concentrated point load from an element."""
        orig_len = len(self.element_point_loads)
        if load_obj is not None:
            self.element_point_loads = [epl for epl in self.element_point_loads if epl is not load_obj]
        elif load_case is not None and x_rel is not None:
            self.element_point_loads = [
                epl for epl in self.element_point_loads
                if not (epl.element_id == element_id and epl.load_case == load_case and abs(epl.x_rel - x_rel) < 1e-3)
            ]
        elif load_case is not None:
            self.element_point_loads = [
                epl for epl in self.element_point_loads
                if not (epl.element_id == element_id and epl.load_case == load_case)
            ]
        else:
            self.element_point_loads = [
                epl for epl in self.element_point_loads
                if epl.element_id != element_id
            ]
        return len(self.element_point_loads) < orig_len

    def remove_point_load(
        self,
        node_id: int,
        load_case: Optional[str] = None,
        load_obj: Optional[PointLoad] = None
    ) -> bool:
        """Remove a concentrated point load or moment from a node."""
        orig_len = len(self.point_loads)
        if load_obj is not None:
            self.point_loads = [pl for pl in self.point_loads if pl is not load_obj]
        elif load_case is not None:
            self.point_loads = [
                pl for pl in self.point_loads
                if not (pl.node_id == node_id and pl.load_case == load_case)
            ]
        else:
            self.point_loads = [
                pl for pl in self.point_loads
                if pl.node_id != node_id
            ]
        return len(self.point_loads) < orig_len

    def clear_element_loads(self, element_id: int) -> int:
        """Clear all distributed and span point loads on a specific element without deleting the element."""
        orig_dist = len(self.distributed_loads)
        orig_pt = len(self.element_point_loads)
        self.distributed_loads = [dl for dl in self.distributed_loads if dl.element_id != element_id]
        self.element_point_loads = [epl for epl in self.element_point_loads if epl.element_id != element_id]
        return (orig_dist - len(self.distributed_loads)) + (orig_pt - len(self.element_point_loads))

    def clear_node_loads(self, node_id: int) -> int:
        """Clear all point loads on a specific node without deleting the node."""
        orig_len = len(self.point_loads)
        self.point_loads = [pl for pl in self.point_loads if pl.node_id != node_id]
        return orig_len - len(self.point_loads)

    def clear_all_loads(self) -> int:
        """Remove all distributed, element point, and nodal loads from the model."""
        count = len(self.distributed_loads) + len(self.element_point_loads) + len(self.point_loads)
        self.distributed_loads.clear()
        self.element_point_loads.clear()
        self.point_loads.clear()
        return count

    def get_all_loads(self) -> List[Dict[str, Any]]:
        """Return a structured summary list of all loads in the model for UI tables and inspection."""
        loads = []
        for idx, dl in enumerate(self.distributed_loads):
            el = self.elements.get(dl.element_id)
            sec_name = el.section.name if el else "?"
            q1_val = dl.q1 if dl.q1 is not None else dl.q
            q2_val = dl.q2 if dl.q2 is not None else q1_val
            if dl.load_type in ("triangular", "trapezoidal"):
                mag_str = f"q₁={q1_val:.1f}, q₂={q2_val:.1f} kN/m"
            else:
                mag_str = f"q = {q1_val:.1f} kN/m"

            loads.append({
                "category": "distributed",
                "target_type": "element",
                "target_id": dl.element_id,
                "target_label": f"Eleman E{dl.element_id} ({sec_name})",
                "load_case": dl.load_case,
                "load_type": dl.load_type,
                "magnitude_str": mag_str,
                "position_str": f"x={dl.x_start_rel:.2f}L → {dl.x_end_rel:.2f}L",
                "obj": dl
            })

        for idx, epl in enumerate(self.element_point_loads):
            el = self.elements.get(epl.element_id)
            sec_name = el.section.name if el else "?"
            el_len = self.get_element_length(epl.element_id) if el else 1.0
            loc_m = epl.x_rel * el_len
            mag_str = f"P = {epl.P:.1f} kN"
            if abs(epl.Px) > 1e-3:
                mag_str += f", Px = {epl.Px:.1f} kN"

            loads.append({
                "category": "element_point",
                "target_type": "element",
                "target_id": epl.element_id,
                "target_label": f"Eleman E{epl.element_id} ({sec_name})",
                "load_case": epl.load_case,
                "load_type": "Noktasal (Açıklık)",
                "magnitude_str": mag_str,
                "position_str": f"x={epl.x_rel:.2f}L ({loc_m:.2f}m)",
                "obj": epl
            })

        for idx, pl in enumerate(self.point_loads):
            node = self.nodes.get(pl.node_id)
            coords = f"({node.x:.2f}, {node.y:.2f})m" if node else ""
            mags = []
            if abs(pl.Fy) > 1e-3:
                mags.append(f"Fy={pl.Fy:.1f} kN")
            if abs(pl.Fx) > 1e-3:
                mags.append(f"Fx={pl.Fx:.1f} kN")
            if abs(pl.Mz) > 1e-3:
                mags.append(f"Mz={pl.Mz:.1f} kNm")
            mag_str = ", ".join(mags) if mags else "0 kN"

            loads.append({
                "category": "node_point",
                "target_type": "node",
                "target_id": pl.node_id,
                "target_label": f"Düğüm N{pl.node_id} {coords}",
                "load_case": pl.load_case,
                "load_type": "Düğüm Noktasal",
                "magnitude_str": mag_str,
                "position_str": f"Düğüm N{pl.node_id}",
                "obj": pl
            })

        return loads

    def get_element_length(self, element_id: int) -> float:
        """Return element length in meters."""
        el = self.elements[element_id]
        n1 = self.nodes[el.node_start_id]
        n2 = self.nodes[el.node_end_id]
        return n1.distance_to(n2)

    def get_connected_column_for_beam(self, beam_id: int, at_start_node: bool = True) -> Optional[Element]:
        """Finds any column element intersecting the specified end of a beam."""
        if beam_id not in self.elements:
            return None
        beam = self.elements[beam_id]
        target_node = beam.node_start_id if at_start_node else beam.node_end_id
        for el_id, el in self.elements.items():
            if el_id != beam_id and el.element_type == "column":
                if el.node_start_id == target_node or el.node_end_id == target_node:
                    return el
        return None

    def can_merge_elements(self, el1_id: int, el2_id: int) -> Tuple[bool, str, Optional[int]]:
        """
        Validates if two elements are suitable for merging into a single continuous member.
        Returns: (can_merge: bool, message: str, common_node_id: Optional[int])
        """
        if el1_id == el2_id:
            return False, "Aynı eleman kendisiyle birleştirilemez.", None
        if el1_id not in self.elements or el2_id not in self.elements:
            return False, "Eleman(lar) modelde bulunamadı.", None

        el1 = self.elements[el1_id]
        el2 = self.elements[el2_id]

        nodes1 = {el1.node_start_id, el1.node_end_id}
        nodes2 = {el2.node_start_id, el2.node_end_id}
        common = nodes1.intersection(nodes2)
        if len(common) != 1:
            return False, "İki kiriş birbiriyle ortak bir birleşim düğümü paylaşmıyor.", None

        common_node_id = list(common)[0]
        n_outer1_id = list(nodes1 - common)[0]
        n_outer2_id = list(nodes2 - common)[0]

        if n_outer1_id == n_outer2_id:
            return False, "Elemanlar kapalı döngü oluşturuyor.", None

        n1 = self.nodes[n_outer1_id]
        nm = self.nodes[common_node_id]
        n2 = self.nodes[n_outer2_id]

        v1x, v1y = nm.x - n1.x, nm.y - n1.y
        v2x, v2y = n2.x - nm.x, n2.y - nm.y
        L1 = math.hypot(v1x, v1y)
        L2 = math.hypot(v2x, v2y)
        if L1 < 1e-4 or L2 < 1e-4:
            return False, "Kirişlerden birinin boyu sıfır.", None

        dot = (v1x * v2x + v1y * v2y) / (L1 * L2)
        dot = max(-1.0, min(1.0, dot))
        angle_deg = math.degrees(math.acos(dot))

        if angle_deg > 45.0:
            return False, f"Elemanlar arasındaki açı çok büyük ({angle_deg:.1f}°). Kiriş birleştirme yalnızca doğrusal veya az eğimli elemanlar içindir.", common_node_id

        return True, f"Birleştirilebilir (Doğrultu sapması: {angle_deg:.1f}°)", common_node_id

    def get_merge_info(self, el1_id: int, el2_id: int) -> Dict[str, Any]:
        """
        Extracts detailed geometric and cross-sectional information for merging two elements.
        Orders elements from left-to-right (or bottom-to-top).
        """
        can_merge, msg, common_id = self.can_merge_elements(el1_id, el2_id)
        if not can_merge or common_id is None:
            raise ValueError(msg)

        el1 = self.elements[el1_id]
        el2 = self.elements[el2_id]

        nodes1 = {el1.node_start_id, el1.node_end_id}
        nodes2 = {el2.node_start_id, el2.node_end_id}
        n_outer1_id = list(nodes1 - {common_id})[0]
        n_outer2_id = list(nodes2 - {common_id})[0]

        n_outer1 = self.nodes[n_outer1_id]
        n_mid = self.nodes[common_id]
        n_outer2 = self.nodes[n_outer2_id]

        # Standard orientation: leftmost (or lowest) first
        if (n_outer1.x < n_outer2.x) or (abs(n_outer1.x - n_outer2.x) < 1e-4 and n_outer1.y < n_outer2.y):
            start_node_id = n_outer1_id
            end_node_id = n_outer2_id
            seg1_el = el1
            seg2_el = el2
        else:
            start_node_id = n_outer2_id
            end_node_id = n_outer1_id
            seg1_el = el2
            seg2_el = el1

        n_start = self.nodes[start_node_id]
        n_end = self.nodes[end_node_id]

        L1 = n_start.distance_to(n_mid)
        L2 = n_mid.distance_to(n_end)
        L_total = L1 + L2

        other_elements = [
            eid for eid, el in self.elements.items()
            if eid not in (el1_id, el2_id) and (el.node_start_id == common_id or el.node_end_id == common_id)
        ]
        has_support = (common_id in self.supports)
        has_point_load = any(pl.node_id == common_id for pl in self.point_loads)

        # Depth and width calculations
        if seg1_el.is_tapered:
            h_start = seg1_el.h_start if seg1_el.node_start_id == start_node_id else seg1_el.h_end
            h_mid_left = seg1_el.h_end if seg1_el.node_start_id == start_node_id else seg1_el.h_start
            b_start = seg1_el.b_start if seg1_el.node_start_id == start_node_id else seg1_el.b_end
        else:
            h_start = seg1_el.section.h
            h_mid_left = seg1_el.section.h
            b_start = seg1_el.section.b

        if seg2_el.is_tapered:
            h_mid_right = seg2_el.h_start if seg2_el.node_start_id == common_id else seg2_el.h_end
            h_end = seg2_el.h_end if seg2_el.node_start_id == common_id else seg2_el.h_start
            b_end = seg2_el.b_end if seg2_el.node_start_id == common_id else seg2_el.b_start
        else:
            h_mid_right = seg2_el.section.h
            h_end = seg2_el.section.h
            b_end = seg2_el.section.b

        v1x, v1y = n_mid.x - n_start.x, n_mid.y - n_start.y
        v2x, v2y = n_end.x - n_mid.x, n_end.y - n_mid.y
        dot = (v1x * v2x + v1y * v2y) / (L1 * L2)
        dot = max(-1.0, min(1.0, dot))
        angle_deg = math.degrees(math.acos(dot))

        return {
            "start_node_id": start_node_id,
            "common_node_id": common_id,
            "end_node_id": end_node_id,
            "seg1_el_id": seg1_el.id,
            "seg2_el_id": seg2_el.id,
            "L1": L1,
            "L2": L2,
            "L_total": L_total,
            "h_start": h_start,
            "h_mid_left": h_mid_left,
            "h_mid_right": h_mid_right,
            "h_end": h_end,
            "b_start": b_start,
            "b_end": b_end,
            "angle_deg": angle_deg,
            "has_other_elements": len(other_elements) > 0,
            "other_element_ids": other_elements,
            "has_support": has_support,
            "has_point_load": has_point_load,
            "can_remove_mid_node": (len(other_elements) == 0 and not has_support)
        }

    def merge_elements(
        self,
        el1_id: int,
        el2_id: int,
        alignment: str = "top_flush",
        uniform_section: Optional[CrossSection] = None,
        remove_intermediate_node: bool = True
    ) -> Element:
        """
        Merges two connected collinear/adjacent beam elements into a single element.
        Supported alignments:
        - "top_flush" (or "bottom_haunch"): Top surface remains flat and horizontal.
        - "bottom_flush" (or "top_haunch"): Bottom surface remains flat and horizontal.
        - "center_flush" (or "symmetric"): Symmetrical about beam centerline.
        - "uniform": Single prismatic rectangular cross-section.
        - "stepped_multi": Multi-section stepped beam preserving both cross-sections.
        """
        info = self.get_merge_info(el1_id, el2_id)
        start_node_id = info["start_node_id"]
        common_id = info["common_node_id"]
        end_node_id = info["end_node_id"]
        seg1 = self.elements[info["seg1_el_id"]]
        seg2 = self.elements[info["seg2_el_id"]]

        L1 = info["L1"]
        L2 = info["L2"]
        L_tot = info["L_total"]
        f1 = L1 / max(1e-4, L_tot)
        f2 = L2 / max(1e-4, L_tot)

        # Collect existing loads on seg1 and seg2
        loads_to_migrate = []
        for dl in self.distributed_loads:
            if dl.element_id == seg1.id:
                if seg1.node_start_id == start_node_id:
                    xs, xe = dl.x_start_rel, dl.x_end_rel
                    q1, q2 = dl.q1, dl.q2
                else:
                    xs, xe = 1.0 - dl.x_end_rel, 1.0 - dl.x_start_rel
                    q1, q2 = dl.q2, dl.q1
                new_xs = max(0.0, min(1.0, xs * f1))
                new_xe = max(0.0, min(1.0, xe * f1))
                loads_to_migrate.append({
                    "q1": q1, "q2": q2,
                    "x_start_rel": new_xs, "x_end_rel": new_xe,
                    "load_type": dl.load_type, "load_case": dl.load_case
                })
            elif dl.element_id == seg2.id:
                if seg2.node_start_id == common_id:
                    xs, xe = dl.x_start_rel, dl.x_end_rel
                    q1, q2 = dl.q1, dl.q2
                else:
                    xs, xe = 1.0 - dl.x_end_rel, 1.0 - dl.x_start_rel
                    q1, q2 = dl.q2, dl.q1
                new_xs = max(0.0, min(1.0, f1 + xs * f2))
                new_xe = max(0.0, min(1.0, f1 + xe * f2))
                loads_to_migrate.append({
                    "q1": q1, "q2": q2,
                    "x_start_rel": new_xs, "x_end_rel": new_xe,
                    "load_type": dl.load_type, "load_case": dl.load_case
                })

        epl_to_migrate = []
        for epl in self.element_point_loads:
            if epl.element_id == seg1.id:
                x_rel = epl.x_rel if seg1.node_start_id == start_node_id else (1.0 - epl.x_rel)
                new_x = max(0.0, min(1.0, x_rel * f1))
                epl_to_migrate.append({"x_rel": new_x, "P": epl.P, "Px": epl.Px, "load_case": epl.load_case})
            elif epl.element_id == seg2.id:
                x_rel = epl.x_rel if seg2.node_start_id == common_id else (1.0 - epl.x_rel)
                new_x = max(0.0, min(1.0, f1 + x_rel * f2))
                epl_to_migrate.append({"x_rel": new_x, "P": epl.P, "Px": epl.Px, "load_case": epl.load_case})

        # Remove old elements and their loads
        self.distributed_loads = [dl for dl in self.distributed_loads if dl.element_id not in (el1_id, el2_id)]
        self.element_point_loads = [epl for epl in self.element_point_loads if epl.element_id not in (el1_id, el2_id)]

        new_el_id = min(el1_id, el2_id)
        conc = seg1.concrete
        steel = seg1.steel

        h_start = info["h_start"]
        h_end = info["h_end"]
        b_start = info["b_start"]
        b_end = info["b_end"]
        avg_b = (b_start + b_end) / 2.0

        # Alignment options:
        # Default & Recommended: preserve original sections in their locations (kademeli / stepped beam)
        # Options: "top_flush", "bottom_flush", "center_flush", "stepped_multi", "keep_sections"
        if alignment in (
            "top_flush", "bottom_haunch",
            "bottom_flush", "top_haunch",
            "center_flush", "symmetric",
            "stepped_multi", "stepped",
            "stepped_top_flush", "stepped_bottom_flush", "stepped_center",
            "keep_sections"
        ):
            # Collect sub-segments for seg1
            sub_segs_1 = []
            is_seg1_rev = (seg1.node_start_id != start_node_id)
            if getattr(seg1, "sub_segments", None):
                for s in seg1.sub_segments:
                    if is_seg1_rev:
                        n_ts = (1.0 - s["t_end"]) * f1
                        n_te = (1.0 - s["t_start"]) * f1
                        hs = s.get("h_end", s["h_start"])
                        he = s.get("h_start", s["h_end"])
                        bs = s.get("b_end", s["b_start"])
                        be = s.get("b_start", s["b_end"])
                    else:
                        n_ts = s["t_start"] * f1
                        n_te = s["t_end"] * f1
                        hs = s.get("h_start", 600.0)
                        he = s.get("h_end", 600.0)
                        bs = s.get("b_start", 300.0)
                        be = s.get("b_end", 300.0)
                    sub_segs_1.append({
                        "t_start": n_ts,
                        "t_end": n_te,
                        "is_tapered": s.get("is_tapered", False),
                        "h_start": float(hs),
                        "h_end": float(he),
                        "b_start": float(bs),
                        "b_end": float(be),
                        "taper_alignment": s.get("taper_alignment", "bottom_haunch"),
                        "section": s.get("section", seg1.section),
                        "name": s.get("name", seg1.section.name),
                        "length": s.get("length", L1 * (s["t_end"] - s["t_start"]))
                    })
                if is_seg1_rev:
                    sub_segs_1.reverse()
            elif getattr(seg1, "is_tapered", False):
                hs = seg1.h_end if is_seg1_rev else seg1.h_start
                he = seg1.h_start if is_seg1_rev else seg1.h_end
                bs = seg1.b_end if is_seg1_rev else seg1.b_start
                be = seg1.b_start if is_seg1_rev else seg1.b_end
                sub_segs_1.append({
                    "t_start": 0.0,
                    "t_end": f1,
                    "is_tapered": True,
                    "h_start": float(hs),
                    "h_end": float(he),
                    "b_start": float(bs),
                    "b_end": float(be),
                    "taper_alignment": seg1.taper_alignment,
                    "section": seg1.section,
                    "name": f"Kamalı {int(hs)}➔{int(he)}mm",
                    "length": L1
                })
            else:
                sub_segs_1.append({
                    "t_start": 0.0,
                    "t_end": f1,
                    "is_tapered": False,
                    "h_start": float(seg1.section.h),
                    "h_end": float(seg1.section.h),
                    "b_start": float(seg1.section.b),
                    "b_end": float(seg1.section.b),
                    "taper_alignment": getattr(seg1, "taper_alignment", "bottom_haunch"),
                    "section": seg1.section,
                    "name": seg1.section.name,
                    "length": L1
                })

            # Collect sub-segments for seg2
            sub_segs_2 = []
            is_seg2_rev = (seg2.node_start_id != common_id)
            if getattr(seg2, "sub_segments", None):
                for s in seg2.sub_segments:
                    if is_seg2_rev:
                        n_ts = f1 + (1.0 - s["t_end"]) * f2
                        n_te = f1 + (1.0 - s["t_start"]) * f2
                        hs = s.get("h_end", s["h_start"])
                        he = s.get("h_start", s["h_end"])
                        bs = s.get("b_end", s["b_start"])
                        be = s.get("b_start", s["b_end"])
                    else:
                        n_ts = f1 + s["t_start"] * f2
                        n_te = f1 + s["t_end"] * f2
                        hs = s.get("h_start", 600.0)
                        he = s.get("h_end", 600.0)
                        bs = s.get("b_start", 300.0)
                        be = s.get("b_end", 300.0)
                    sub_segs_2.append({
                        "t_start": n_ts,
                        "t_end": n_te,
                        "is_tapered": s.get("is_tapered", False),
                        "h_start": float(hs),
                        "h_end": float(he),
                        "b_start": float(bs),
                        "b_end": float(be),
                        "taper_alignment": s.get("taper_alignment", "bottom_haunch"),
                        "section": s.get("section", seg2.section),
                        "name": s.get("name", seg2.section.name),
                        "length": s.get("length", L2 * (s["t_end"] - s["t_start"]))
                    })
                if is_seg2_rev:
                    sub_segs_2.reverse()
            elif getattr(seg2, "is_tapered", False):
                hs = seg2.h_end if is_seg2_rev else seg2.h_start
                he = seg2.h_start if is_seg2_rev else seg2.h_end
                bs = seg2.b_end if is_seg2_rev else seg2.b_start
                be = seg2.b_start if is_seg2_rev else seg2.b_end
                sub_segs_2.append({
                    "t_start": f1,
                    "t_end": 1.0,
                    "is_tapered": True,
                    "h_start": float(hs),
                    "h_end": float(he),
                    "b_start": float(bs),
                    "b_end": float(be),
                    "taper_alignment": seg2.taper_alignment,
                    "section": seg2.section,
                    "name": f"Kamalı {int(hs)}➔{int(he)}mm",
                    "length": L2
                })
            else:
                sub_segs_2.append({
                    "t_start": f1,
                    "t_end": 1.0,
                    "is_tapered": False,
                    "h_start": float(seg2.section.h),
                    "h_end": float(seg2.section.h),
                    "b_start": float(seg2.section.b),
                    "b_end": float(seg2.section.b),
                    "taper_alignment": getattr(seg2, "taper_alignment", "bottom_haunch"),
                    "section": seg2.section,
                    "name": seg2.section.name,
                    "length": L2
                })

            all_sub_segs = sub_segs_1 + sub_segs_2
            has_any_taper = any(s.get("is_tapered") for s in all_sub_segs)
            all_same_sec = (
                not has_any_taper
                and len(all_sub_segs) == 2
                and all_sub_segs[0]["section"].name == all_sub_segs[1]["section"].name
                and abs(all_sub_segs[0]["h_start"] - all_sub_segs[1]["h_start"]) < 1.0
                and abs(all_sub_segs[0]["b_start"] - all_sub_segs[1]["b_start"]) < 1.0
            )

            if all_same_sec:
                new_el = Element(
                    id=new_el_id,
                    node_start_id=start_node_id,
                    node_end_id=end_node_id,
                    section=all_sub_segs[0]["section"],
                    concrete=conc,
                    steel=steel,
                    element_type="beam",
                    length=L_tot
                )
                new_el.is_multi_section = False
                new_el.is_tapered = False
                new_el.sub_segments = None
            else:
                step_align = "top_flush" if ("top" in alignment or "bottom_haunch" in alignment) else ("bottom_flush" if ("bottom" in alignment or "top_haunch" in alignment) else "symmetric")
                taper_align = "bottom_haunch" if step_align == "top_flush" else ("top_haunch" if step_align == "bottom_flush" else "symmetric")
                new_el = Element(
                    id=new_el_id,
                    node_start_id=start_node_id,
                    node_end_id=end_node_id,
                    section=all_sub_segs[0]["section"],
                    concrete=conc,
                    steel=steel,
                    element_type="beam",
                    length=L_tot
                )
                new_el.sub_segments = all_sub_segs
                new_el.is_multi_section = True
                new_el.is_tapered = False  # Keep False so existing checks see multi-section; has_taper property handles taper detection
                new_el.step_alignment = step_align
                new_el.taper_alignment = taper_align
                new_el.h_start = float(all_sub_segs[0]["h_start"])
                new_el.h_end = float(all_sub_segs[-1]["h_end"])
                new_el.b_start = float(all_sub_segs[0]["b_start"])
                new_el.b_end = float(all_sub_segs[-1]["b_end"])
                r1 = round(f1, 4)
                r3 = round(f2, 4)
                new_el.set_multi_section(all_sub_segs[0]["section"], all_sub_segs[0]["section"], all_sub_segs[-1]["section"], (r1, 0.0, r3))

        elif alignment in ("tapered", "tapered_top_flush", "tapered_bottom_flush", "tapered_center"):
            # Explicit continuous linear taper option
            t_align = "bottom_haunch" if "top" in alignment else ("top_haunch" if "bottom" in alignment else "symmetric")
            base_sec = CrossSection(f"K{int(avg_b)}/Tapered", b=avg_b, h=(h_start + h_end) / 2.0)
            new_el = Element(
                id=new_el_id,
                node_start_id=start_node_id,
                node_end_id=end_node_id,
                section=base_sec,
                concrete=conc,
                steel=steel,
                element_type="beam",
                length=L_tot
            )
            new_el.set_tapered(
                h_start=h_start,
                h_end=h_end,
                b_start=b_start,
                b_end=b_end,
                taper_alignment=t_align,
                taper_type="linear"
            )

        else:  # uniform
            sec = uniform_section or (seg1.section if seg1.section.h >= seg2.section.h else seg2.section)
            new_el = Element(
                id=new_el_id,
                node_start_id=start_node_id,
                node_end_id=end_node_id,
                section=sec,
                concrete=conc,
                steel=steel,
                element_type="beam",
                length=L_tot
            )
            new_el.is_multi_section = False
            new_el.is_tapered = False

        self.elements.pop(el1_id, None)
        self.elements.pop(el2_id, None)
        self.elements[new_el_id] = new_el

        for ld in loads_to_migrate:
            self.add_distributed_load(
                element_id=new_el_id,
                q=ld["q1"],
                q1=ld["q1"],
                q2=ld["q2"],
                x_start_rel=ld["x_start_rel"],
                x_end_rel=ld["x_end_rel"],
                load_type=ld["load_type"],
                load_case=ld["load_case"],
                clear_existing=False
            )
        for ep in epl_to_migrate:
            self.add_element_point_load(
                element_id=new_el_id,
                x_rel=ep["x_rel"],
                P=ep["P"],
                Px=ep["Px"],
                load_case=ep["load_case"]
            )

        if remove_intermediate_node and info["can_remove_mid_node"]:
            for pl in list(self.point_loads):
                if pl.node_id == common_id:
                    if abs(pl.Fy) > 1e-4 or abs(pl.Fx) > 1e-4:
                        self.add_element_point_load(
                            element_id=new_el_id,
                            x_rel=f1,
                            P=pl.Fy,
                            Px=pl.Fx,
                            load_case=pl.load_case
                        )
            self.point_loads = [pl for pl in self.point_loads if pl.node_id != common_id]
            self.nodes.pop(common_id, None)

        return new_el

    def to_dict(self) -> dict:
        """Serialize model to a dictionary."""
        return {
            "name": self.name,
            "nodes": [asdict(n) for n in self.nodes.values()],
            "elements": [
                {
                    "id": el.id,
                    "node_start_id": el.node_start_id,
                    "node_end_id": el.node_end_id,
                    "section": asdict(el.section),
                    "concrete": el.concrete.name,
                    "steel": el.steel.name,
                    "element_type": el.element_type,
                    "is_multi_section": el.is_multi_section,
                    "section_left": asdict(el.section_left) if el.section_left else None,
                    "section_mid": asdict(el.section_mid) if el.section_mid else None,
                    "section_right": asdict(el.section_right) if el.section_right else None,
                    "zone_ratios": list(el.zone_ratios),
                    "step_alignment": getattr(el, "step_alignment", "top_flush"),
                    "sub_segments": [
                        {
                            "t_start": s["t_start"],
                            "t_end": s["t_end"],
                            "is_tapered": s.get("is_tapered", False),
                            "h_start": s.get("h_start", 600.0),
                            "h_end": s.get("h_end", 600.0),
                            "b_start": s.get("b_start", 300.0),
                            "b_end": s.get("b_end", 300.0),
                            "taper_alignment": s.get("taper_alignment", "bottom_haunch"),
                            "section": asdict(s["section"]) if hasattr(s["section"], "__dataclass_fields__") else (s["section"] if isinstance(s["section"], dict) else asdict(s["section"])),
                            "name": s.get("name", ""),
                            "length": s.get("length", 0.0),
                        }
                        for s in el.sub_segments
                    ] if el.sub_segments else None,
                    "is_tapered": el.is_tapered,
                    "taper_type": el.taper_type,
                    "h_start": el.h_start,
                    "h_end": el.h_end,
                    "h_mid": el.h_mid,
                    "b_start": el.b_start,
                    "b_end": el.b_end,
                    "taper_alignment": el.taper_alignment,
                    "lap_splice": el.lap_splice.to_dict() if el.lap_splice else None,
                    "joint_left": el.joint_left.to_dict() if el.joint_left else None,
                    "joint_right": el.joint_right.to_dict() if el.joint_right else None,
                }
                for el in self.elements.values()
            ],
            "supports": [s.to_dict() for s in self.supports.values()],
            "distributed_loads": [dl.to_dict() for dl in self.distributed_loads],
            "point_loads": [pl.to_dict() for pl in self.point_loads],
            "element_point_loads": [epl.to_dict() for epl in self.element_point_loads],
            "active_combination": self.active_combination,
            "dynamic_config": self.dynamic_config.to_dict(),
            "use_cracked_sections": self.use_cracked_sections,
        }

    @classmethod
    def from_dict(cls, data: dict) -> StructuralModel:
        """Construct model from a dictionary."""
        model = cls()
        model.name = data.get("name", "Betonarme Çerçeve")
        model.active_combination = data.get("active_combination", "Total (Unfactored)")
        if "dynamic_config" in data:
            model.dynamic_config = DynamicConfig.from_dict(data["dynamic_config"])
        model.use_cracked_sections = data.get("use_cracked_sections", False)

        for n_data in data.get("nodes", []):
            model.add_node(x=n_data["x"], y=n_data["y"], node_id=n_data["id"])

        def _parse_sec(sec_data: Optional[dict]) -> Optional[CrossSection]:
            if not sec_data:
                return None
            return CrossSection(
                name=sec_data["name"],
                b=sec_data["b"],
                h=sec_data["h"],
                shape=sec_data.get("shape", "rectangular"),
                b_f=sec_data.get("b_f", 0.0),
                h_f=sec_data.get("h_f", 0.0),
                d_prime=sec_data.get("d_prime", 40.0),
                orientation=sec_data.get("orientation", "up"),
                b_top=sec_data.get("b_top", 0.0)
            )

        for el_data in data.get("elements", []):
            sec = _parse_sec(el_data["section"])
            conc = get_concrete(el_data.get("concrete", "C30/37"))
            st = get_steel(el_data.get("steel", "B420C"))
            el = model.add_element(
                node_start_id=el_data["node_start_id"],
                node_end_id=el_data["node_end_id"],
                section=sec,
                concrete=conc,
                steel=st,
                element_type=el_data.get("element_type"),
                element_id=el_data["id"]
            )
            if el_data.get("sub_segments"):
                sub_segs = []
                for s_data in el_data["sub_segments"]:
                    sec_sub = _parse_sec(s_data.get("section")) or sec
                    sub_segs.append({
                        "t_start": s_data["t_start"],
                        "t_end": s_data["t_end"],
                        "is_tapered": s_data.get("is_tapered", False),
                        "h_start": s_data.get("h_start", 600.0),
                        "h_end": s_data.get("h_end", 600.0),
                        "b_start": s_data.get("b_start", 300.0),
                        "b_end": s_data.get("b_end", 300.0),
                        "taper_alignment": s_data.get("taper_alignment", "bottom_haunch"),
                        "section": sec_sub,
                        "name": s_data.get("name", sec_sub.name),
                        "length": s_data.get("length", 0.0),
                    })
                el.sub_segments = sub_segs
                el.is_multi_section = True
                el.step_alignment = el_data.get("step_alignment", "top_flush")
                el.taper_alignment = el_data.get("taper_alignment", "bottom_haunch")
                el.h_start = float(sub_segs[0]["h_start"])
                el.h_end = float(sub_segs[-1]["h_end"])
                el.b_start = float(sub_segs[0]["b_start"])
                el.b_end = float(sub_segs[-1]["b_end"])
                sec_left = sub_segs[0]["section"]
                sec_right = sub_segs[-1]["section"]
                r1 = round(sub_segs[0]["t_end"] - sub_segs[0]["t_start"], 4)
                r3 = round(sub_segs[-1]["t_end"] - sub_segs[-1]["t_start"], 4)
                el.set_multi_section(sec_left, sec_left, sec_right, (r1, 0.0, r3))
            elif el_data.get("is_multi_section"):
                sec_left = _parse_sec(el_data.get("section_left")) or sec
                sec_mid = _parse_sec(el_data.get("section_mid")) or sec
                sec_right = _parse_sec(el_data.get("section_right")) or sec
                ratios = tuple(el_data.get("zone_ratios", [0.2, 0.6, 0.2]))
                el.set_multi_section(sec_left, sec_mid, sec_right, ratios)
                el.step_alignment = el_data.get("step_alignment", "top_flush")
            elif el_data.get("is_tapered"):
                el.set_tapered(
                    h_start=el_data.get("h_start", 600.0),
                    h_end=el_data.get("h_end", 300.0),
                    b_start=el_data.get("b_start", sec.b),
                    b_end=el_data.get("b_end", sec.b),
                    taper_type=el_data.get("taper_type", "linear"),
                    h_mid=el_data.get("h_mid", 400.0),
                    taper_alignment=el_data.get("taper_alignment", "bottom_haunch")
                )

            if el_data.get("lap_splice"):
                el.lap_splice = LapSpliceConfig.from_dict(el_data["lap_splice"])
            if el_data.get("joint_left"):
                el.joint_left = JointConfig.from_dict(el_data["joint_left"])
            if el_data.get("joint_right"):
                el.joint_right = JointConfig.from_dict(el_data["joint_right"])

        for s_data in data.get("supports", []):
            if s_data.get("support_type") == "spring":
                model.set_spring_support(
                    node_id=s_data["node_id"],
                    spring_kx=s_data.get("spring_kx", 0.0),
                    spring_ky=s_data.get("spring_ky", 0.0),
                    spring_ktz=s_data.get("spring_ktz", 0.0)
                )
            else:
                model.set_support(node_id=s_data["node_id"], support_type=s_data["support_type"])

        for dl_data in data.get("distributed_loads", []):
            model.add_distributed_load(
                element_id=dl_data["element_id"],
                q=dl_data.get("q", -25.0),
                q1=dl_data.get("q1"),
                q2=dl_data.get("q2"),
                x_start_rel=dl_data.get("x_start_rel", 0.0),
                x_end_rel=dl_data.get("x_end_rel", 1.0),
                load_type=dl_data.get("load_type", "uniform"),
                load_case=dl_data.get("load_case", "G")
            )

        for pl_data in data.get("point_loads", []):
            model.add_point_load(
                node_id=pl_data["node_id"],
                Fx=pl_data.get("Fx", 0.0),
                Fy=pl_data.get("Fy", 0.0),
                Mz=pl_data.get("Mz", 0.0),
                load_case=pl_data.get("load_case", "G")
            )

        for epl_data in data.get("element_point_loads", []):
            model.add_element_point_load(
                element_id=epl_data["element_id"],
                x_rel=epl_data.get("x_rel", 0.5),
                P=epl_data.get("P", -50.0),
                Px=epl_data.get("Px", 0.0),
                load_case=epl_data.get("load_case", "G")
            )

        return model
