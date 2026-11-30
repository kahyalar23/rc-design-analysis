"""
Material definitions and properties according to TS 500 and TBDY 2018.
Strict deterministic calculations for design strengths and elastic properties.
"""

import math
from dataclasses import dataclass
from typing import Dict


@dataclass(frozen=True)
class ConcreteMaterial:
    """
    Reinforced Concrete Material properties per TS 500 (2000).
    All stresses in MPa (N/mm²), modulus in MPa.
    """
    name: str
    f_ck: float  # Characteristic compressive cylinder strength (MPa)
    gamma_mc: float = 1.5  # Material safety factor for concrete

    @property
    def f_cd(self) -> float:
        """Design compressive strength: f_cd = f_ck / gamma_mc (MPa)."""
        return self.f_ck / self.gamma_mc

    @property
    def f_ctk(self) -> float:
        """Characteristic tensile strength: f_ctk = 0.35 * sqrt(f_ck) (MPa, TS 500 Eq 3.2)."""
        return 0.35 * math.sqrt(self.f_ck)

    @property
    def f_ctd(self) -> float:
        """Design tensile strength: f_ctd = f_ctk / gamma_mc (MPa)."""
        return self.f_ctk / self.gamma_mc

    @property
    def E_c(self) -> float:
        """
        Modulus of elasticity: E_c = 3250 * sqrt(f_ck) + 14000 (MPa, TS 500 Eq 3.3).
        """
        return 3250.0 * math.sqrt(self.f_ck) + 14000.0

    @property
    def k1(self) -> float:
        """
        Equivalent rectangular stress block depth factor k1 per TS 500 Section 7.1.
        k1 = 0.85 for f_ck <= 25 MPa.
        Decreases by 0.006 for each 1 MPa above 25 MPa, down to minimum 0.70.
        """
        if self.f_ck <= 25.0:
            return 0.85
        calculated_k1 = 0.85 - 0.006 * (self.f_ck - 25.0)
        return max(0.70, calculated_k1)

    @property
    def epsilon_cu(self) -> float:
        """Ultimate compressive strain of concrete: 0.003 (TS 500)."""
        return 0.003


@dataclass(frozen=True)
class SteelMaterial:
    """
    Reinforcing Steel Material properties per TS 500 and TBDY 2018.
    All stresses in MPa (N/mm²), modulus in MPa.
    """
    name: str
    f_yk: float  # Characteristic yield strength (MPa)
    E_s: float = 200000.0  # Modulus of elasticity (MPa)
    gamma_ms: float = 1.15  # Material safety factor for steel

    @property
    def f_yd(self) -> float:
        """Design yield strength: f_yd = f_yk / gamma_ms (MPa)."""
        return self.f_yk / self.gamma_ms

    @property
    def epsilon_yd(self) -> float:
        """Design yield strain: epsilon_yd = f_yd / E_s."""
        return self.f_yd / self.E_s


# Standard material factory
_CONCRETE_CLASSES = {"C16/20": 16.0, "C20/25": 20.0, "C25/30": 25.0, "C30/37": 30.0, "C35/45": 35.0,
                     "C40/50": 40.0, "C45/55": 45.0, "C50/60": 50.0}
_STEEL_CLASSES = {"B420C": 420.0, "B500C": 500.0, "S220": 220.0, "S420": 420.0, "B500A": 500.0}


def get_concrete(name: str = "C30/37") -> ConcreteMaterial:
    """Concrete by TS 500 class name, e.g. 'C30/37' (also accepts 'C30')."""
    key = name.strip().upper()
    if key in _CONCRETE_CLASSES:
        return ConcreteMaterial(name=key, f_ck=_CONCRETE_CLASSES[key])
    for full, fck in _CONCRETE_CLASSES.items():
        if full.split("/")[0] == key:
            return ConcreteMaterial(name=full, f_ck=fck)
    raise ValueError(f"Unknown concrete class '{name}'. Available: {', '.join(_CONCRETE_CLASSES)}")


def get_steel(name: str = "B420C") -> SteelMaterial:
    key = name.strip().upper()
    if key not in _STEEL_CLASSES:
        raise ValueError(f"Unknown reinforcing steel '{name}'. Available: {', '.join(_STEEL_CLASSES)}")
    return SteelMaterial(name=key, f_yk=_STEEL_CLASSES[key])
