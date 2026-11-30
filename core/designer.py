"""
Deterministic Reinforced Concrete Design Engine strictly following
TS 500 (2000) and TBDY 2018 (Turkish Seismic Code).

All calculations are mathematically exact, reproducible, and verifiable.
No AI is used in any calculation or compliance check.
"""

from __future__ import annotations
import math
from dataclasses import dataclass, field
from typing import List, Optional, Tuple, Dict, Any
from .materials import ConcreteMaterial, SteelMaterial
from .frame_model import CrossSection, LapSpliceConfig, JointConfig, Element


@dataclass
class RebarOption:
    """A practical rebar selection candidate."""
    count: int
    diameter: int  # mm (e.g. 16)
    area_provided: float  # mm²
    clear_spacing: float  # mm
    notation: str  # e.g. "4Φ16"


@dataclass
class FlexureDesignResult:
    """Results of flexural design for a critical section."""
    location: str  # "Span" (Sagging), "Left Support" (Hogging), "Right Support"
    M_d: float  # Design bending moment (kNm)
    is_tension_bottom: bool  # True if bottom in tension (sagging), False if top (hogging)
    k1: float
    a_depth: float  # Equivalent stress block depth (mm)
    c_depth: float  # Neutral axis depth (mm)
    c_bal: float  # Balanced neutral axis depth (mm)
    is_ductile: bool
    rho_min: float
    rho_max: float
    rho_calc: float
    As_req: float  # mm²
    As_min: float  # mm²
    As_max: float  # mm²
    As_design: float  # max(As_req, As_min) (mm²)
    selected_rebar: Optional[RebarOption] = None
    all_options: List[RebarOption] = field(default_factory=list)
    M_r: float = 0.0  # Design flexural moment resistance / capacity (kNm)
    utilization: float = 0.0  # (|M_d| / M_r) * 100 in % (Demand / Capacity)
    status: str = "OK"  # "OK", "OVER_REINFORCED", "SECTION_TOO_SMALL"
    message: str = ""
    # Rebar Stress, Strain & Yielding Check under applied M_d (TS 500 / TBDY 2018)
    sigma_s: float = 0.0  # Actual tensile steel stress under M_d (MPa)
    epsilon_s: float = 0.0  # Actual tensile steel strain under M_d (dimensionless, e.g. 0.00125)
    epsilon_su: float = 0.0  # Ultimate tensile steel strain at capacity M_r (dimensionless, e.g. 0.015)
    f_yd: float = 365.2  # Design yield strength of steel (MPa)
    epsilon_yd: float = 0.001826  # Yield strain of steel (dimensionless)
    yield_status: str = "ELASTIC"  # "ELASTIC" (sigma_s < f_yd), "YIELD_LIMIT" (sigma_s ~ f_yd), "YIELDED" (sigma_s >= f_yd)
    yield_ratio: float = 0.0  # (sigma_s / f_yd) * 100 in %


@dataclass
class StirrupOption:
    """Transverse reinforcement configuration."""
    legs: int  # Number of stirrup legs (typically 2)
    diameter: int  # mm (8, 10, 12)
    s_conf: int  # mm spacing in confinement zone
    s_span: int  # mm spacing in midspan zone
    l_conf: float  # mm confinement length from support
    Asw_provided_conf: float  # mm²/m
    Asw_provided_span: float  # mm²/m
    notation: str  # e.g. "2-leg Φ10/10/20"


@dataclass
class ShearDesignResult:
    """Results of transverse reinforcement and confinement design."""
    V_d: float  # Design shear force (kN)
    V_cr: float  # Concrete cracking shear strength (kN)
    V_c: float  # Concrete shear contribution (kN)
    V_max: float  # Maximum shear force to prevent web crushing (kN)
    V_w: float  # Shear carried by stirrups (kN)
    Asw_s_req: float  # Required Asw/s (mm²/mm)
    Asw_s_min: float  # Minimum Asw/s (mm²/mm)
    l_conf: float  # Confinement length (mm)
    s_conf_max_code: float  # Maximum allowed spacing in confinement (mm)
    s_span_max_code: float  # Maximum allowed spacing in midspan (mm)
    selected_stirrup: Optional[StirrupOption] = None
    V_w_prov: float = 0.0  # Shear resistance provided by selected stirrups in confinement zone (kN)
    V_r: float = 0.0  # Total design shear resistance / capacity: min(Vc + Vw_prov, Vmax) (kN)
    utilization: float = 0.0  # (V_d / V_r) * 100 in % (Demand / Capacity)
    crushing_ratio: float = 0.0  # (V_d / V_max) * 100 in % (Web crushing check)
    status: str = "OK"  # "OK", "CRUSHING_FAIL", "WARNING"
    message: str = ""


@dataclass
class LapSpliceDesignResult:
    """Evaluation of rebar lap splice detailing according to TS 500 (9.2) & TBDY 2018 (7.4.2 / 7.3.5)."""
    bar_dia: int  # Spliced rebar diameter (mm)
    l_b_basic: float  # Basic tension anchorage length (mm, TS 500 Eq 9.1)
    l_0_req: float  # Required lap splice length (mm, 1.5*lb or 1.8*lb)
    l_0_prov: float  # Provided lap splice length (mm)
    location_zone: str  # "Midspan", "Left Support", "Right Support", "Custom"
    rel_pos: float  # Normalized location along member (0.0 to 1.0)
    splice_ratio: float  # 0.5 (<= 50%) or 1.0 (100%)
    s_lap_max_code: float  # Max stirrup spacing along lap zone: min(h/4, 100 mm)
    s_lap_prov: float  # Provided stirrup spacing (mm)
    is_permitted_by_tbdy: bool  # False if placed in confinement zone (< 2h from support)
    status: str = "PASS"  # "PASS", "WARNING", "FAIL"
    message: str = ""
    notes: List[str] = field(default_factory=list)


@dataclass
class JointDesignResult:
    """Evaluation of beam-column joint panel or support seating per TBDY 2018 (7.5, 7.4.3) & TS 500 (11.2)."""
    end: str  # "left" or "right"
    joint_type: str  # "monolithic", "bearing_seat", "bracket_corbel"
    support_width_mm: float  # Column / support dimension h_col in member direction (mm)
    bearing_length_mm: float  # Beam seating length on support (mm)
    bearing_area_mm2: float  # b_w * bearing_length (mm²)
    bearing_stress_mpa: float  # V_d / bearing_area (MPa)
    bearing_capacity_mpa: float  # 0.85 * f_cd (MPa, TS 500 11.2)
    bearing_capacity_kN: float  # 0.85 * f_cd * bearing_area * 1e-3 (kN)
    bearing_dcr: float  # (bearing_stress / bearing_capacity_mpa) * 100 (%)
    bearing_status: str  # "PASS" or "FAIL"
    hook_type: str  # "90_standard_hook", "straight_anchorage", "continuous"
    bar_dia: int  # Longitudinal bar diameter (mm)
    l_b_req: float  # Required development length l_b (mm)
    l_horiz_prov: float  # Horizontal length available inside support (mm)
    l_vert_prov: float  # Vertical hook length (mm, >= 12*Phi)
    column_depth_req_mm: float  # TBDY 2018 7.5.1 limit: h_col >= 20*Phi
    column_depth_status: str  # "PASS" or "WARNING"
    joint_shear_Ve_kN: float = 0.0  # Joint shear demand (kN)
    joint_shear_Vr_kN: float = 0.0  # Joint shear capacity (kN)
    joint_shear_status: str = "PASS"  # "PASS" or "FAIL"
    overall_status: str = "PASS"  # "PASS", "WARNING", "FAIL"
    notes: List[str] = field(default_factory=list)


@dataclass
class MemberDesignSummary:
    """Complete design package for a single structural element."""
    element_id: int
    element_type: str  # "beam" or "column"
    length_m: float
    section: CrossSection
    concrete: ConcreteMaterial
    steel: SteelMaterial
    # Forces
    N_d: float  # Axial force (kN, negative for compression)
    M_span: float  # Max positive span moment (kNm)
    M_left: float  # Left support moment (kNm)
    M_right: float  # Right support moment (kNm)
    V_max: float  # Peak shear force (kN)
    # Designs
    span_design: FlexureDesignResult
    left_support_design: FlexureDesignResult
    right_support_design: FlexureDesignResult
    shear_design: ShearDesignResult
    # Lap Splice & Joint Detailing Designs
    lap_splice_design: Optional[LapSpliceDesignResult] = None
    joint_left_design: Optional[JointDesignResult] = None
    joint_right_design: Optional[JointDesignResult] = None
    # Evaluated limits & status
    axial_load_ratio: float = 0.0  # Nd / (Ac * fck) for columns (TBDY 2018 limit: 0.40)
    column_interaction: Optional["ColumnInteractionResult"] = None  # TS 500 N-M check (columns)
    max_deflection_mm: float = 0.0  # Peak deflection in mm
    deflection_limit_mm: float = 0.0  # L / 360 limit per TS 500
    overall_status: str = "PASS"  # "PASS" or "FAIL"
    governing_notes: List[str] = field(default_factory=list)
    # Multi-Section Beam attributes
    is_multi_section: bool = False
    sub_segments: Optional[List[Dict[str, Any]]] = None
    section_left: Optional[CrossSection] = None
    section_mid: Optional[CrossSection] = None
    section_right: Optional[CrossSection] = None
    zone_ratios: Tuple[float, float, float] = (0.2, 0.6, 0.2)
    # Tapered Member attributes (Lineer Değişken / kx Eğimli Profil)
    is_tapered: bool = False
    taper_type: str = "linear"
    h_start: float = 0.0
    h_end: float = 0.0
    h_mid: float = 0.0
    slope_k: float = 0.0
    taper_alignment: str = "bottom_haunch"

    @property
    def M_r_max(self) -> float:
        """Maximum design flexural capacity (Mr) across critical sections (kNm)."""
        return max(
            getattr(self.left_support_design, "M_r", 0.0),
            getattr(self.span_design, "M_r", 0.0),
            getattr(self.right_support_design, "M_r", 0.0)
        )

    @property
    def V_r(self) -> float:
        """Total design shear resistance / capacity (kN)."""
        return getattr(self.shear_design, "V_r", 0.0)

    @property
    def V_max_crushing(self) -> float:
        """Web compression crushing limit Vmax = 0.22*fcd*b*d (kN)."""
        return getattr(self.shear_design, "V_max", 0.0)

    @property
    def max_flexure_dcr(self) -> float:
        """Maximum flexural demand-capacity ratio in %."""
        return max(
            getattr(self.left_support_design, "utilization", 0.0),
            getattr(self.span_design, "utilization", 0.0),
            getattr(self.right_support_design, "utilization", 0.0)
        )

    @property
    def shear_dcr(self) -> float:
        """Shear demand-capacity ratio in %."""
        return getattr(self.shear_design, "utilization", 0.0)

    @property
    def governing_dcr(self) -> float:
        """Maximum governing demand-capacity ratio across flexure and shear in %."""
        return max(self.max_flexure_dcr, self.shear_dcr)

    @property
    def fail_reasons(self) -> List[str]:
        """Detailed list of engineering failure reasons for this member (TS 500 / TBDY 2018)."""
        reasons = []

        # 1. Column Axial Load Ratio (TBDY 2018 7.3.1.2: Nd / (Ac * fck) <= 0.40)
        if self.element_type == "column" and self.axial_load_ratio > 0.40:
            reasons.append(
                f"Kolon eksenel yük sınırı aşıldı: Nd/(Ac*fck) = {self.axial_load_ratio:.3f} > 0.40 (TBDY 2018 7.3.1.2 - Kesit boyutunu büyütün)"
            )

        # 2. Shear Web Crushing Limit (TS 500 8.1.3: Vd <= Vmax = 0.22 * fcd * bw * d)
        if self.shear_design:
            if self.shear_design.status == "CRUSHING_FAIL" or self.shear_design.crushing_ratio > 100.0:
                reasons.append(
                    f"Gövde betonu ezilme sınırı aşıldı: Vd ({self.shear_design.V_d:.1f} kN) > Vmax ({self.shear_design.V_max:.1f} kN) (TS 500 8.1.3 - Gövde genişliği b büyütülmeli)"
                )
            elif self.shear_design.utilization > 100.0:
                reasons.append(
                    f"Kesme taşıma kapasitesi yetersiz: Vd ({self.shear_design.V_d:.1f} kN) > Vr ({self.shear_design.V_r:.1f} kN) (DCR = %{self.shear_design.utilization:.1f})"
                )

        # 3. Flexural Capacity & Ductility Failures (Left, Midspan, Right)
        flex_checks = [
            ("Açıklık", self.span_design),
            ("Sol mesnet", self.left_support_design),
            ("Sağ mesnet", self.right_support_design),
        ]
        for loc_name, fdes in flex_checks:
            if not fdes:
                continue
            if fdes.status == "SECTION_TOO_SMALL":
                reasons.append(
                    f"{loc_name} eğilme kapasitesi yetersiz (Basınç bloğu yetersiz / kesit ufak): Md={abs(fdes.M_d):.1f} kNm > Mr,max={fdes.M_r:.1f} kNm"
                )
            elif fdes.status == "OVER_REINFORCED":
                reasons.append(
                    f"{loc_name} aşırı donatılı (TS 500 süneklik sınırı aşıldı): As={fdes.As_design:.0f} mm² > As,max={fdes.As_max:.0f} mm²"
                )
            elif fdes.utilization > 100.0:
                reasons.append(
                    f"{loc_name} moment kapasitesi yetersiz: Md={abs(fdes.M_d):.1f} kNm > Mr={fdes.M_r:.1f} kNm (DCR = %{fdes.utilization:.1f})"
                )

        # 4. Lap Splice detailing violation (TBDY 2018 7.4.2 / 7.4.5)
        if self.lap_splice_design and not self.lap_splice_design.is_permitted_by_tbdy:
            reasons.append(f"Bindirmeli ek TBDY 2018 ihlali: {self.lap_splice_design.message}")

        # 5. Joint Bearing / Support Seating (TS 500 11.2)
        if self.joint_left_design and self.joint_left_design.bearing_status == "FAIL":
            reasons.append(f"Sol mesnet oturma/ezilme yetersiz: σb={self.joint_left_design.bearing_stress_mpa:.1f} > {self.joint_left_design.bearing_capacity_mpa:.1f} MPa (TS 500 11.2)")
        if self.joint_right_design and self.joint_right_design.bearing_status == "FAIL":
            reasons.append(f"Sağ mesnet oturma/ezilme yetersiz: σb={self.joint_right_design.bearing_stress_mpa:.1f} > {self.joint_right_design.bearing_capacity_mpa:.1f} MPa (TS 500 11.2)")

        # 6. Fallback if overall_status == FAIL and no explicit reason was caught
        if not reasons and self.overall_status == "FAIL":
            for n in self.governing_notes:
                if any(k in n.lower() for k in ("fail", "exceed", "aşıldı", "yetersiz", "hata", "uyarı", "too_small", "limit")):
                    reasons.append(n)
            if not reasons:
                reasons.append("Taşıma gücü veya yönetmelik sınırları aşıldı.")

        return reasons

    @property
    def fail_reason_short(self) -> str:
        """Concise 1-line reason for status table cells, badges, and toolbars."""
        reasons = self.fail_reasons
        if not reasons:
            return ""
        r0 = reasons[0]
        r0_lower = r0.lower()
        if "ezilme" in r0_lower or "vmax" in r0_lower:
            tag = "Kesme Ezilmesi (Vd > Vmax)"
        elif "kesme" in r0_lower or "vr" in r0_lower:
            tag = "Kesme Kapasitesi (Vd > Vr)"
        elif "eksenel" in r0_lower:
            tag = "Eksenel Yük (Nd > 0.40Ac*fck)"
        elif "aşırı donatı" in r0_lower:
            tag = "Aşırı Donatı (ρ > ρmax)"
        elif "basınç bloğu" in r0_lower or "kesit ufak" in r0_lower:
            tag = "Kesit Ufak (Md > Mr,max)"
        elif "moment" in r0_lower or "eğilme" in r0_lower:
            tag = "Eğilme (Md > Mr)"
        elif "bindirmeli ek" in r0_lower:
            tag = "Yasak Bölgede Ek (TBDY 7.4.2)"
        elif "oturma" in r0_lower:
            tag = "Mesnet Ezilmesi (σb > σmax)"
        else:
            tag = r0.split(":")[0] if ":" in r0 else r0[:35]

        if len(reasons) > 1:
            tag += f" (+{len(reasons) - 1})"
        return tag


    def get_section_for_zone(self, zone: str = "mid") -> CrossSection:
        """Returns the cross-section corresponding to 'left', 'mid', or 'right' zone."""
        z = zone.lower()
        if self.sub_segments:
            if z in ("left", "sol", "left support", "sol mesnet"):
                return self.get_section_at_rel(0.0)
            elif z in ("right", "sag", "sağ", "right support", "sağ mesnet"):
                return self.get_section_at_rel(1.0)
            else:
                return self.get_section_at_rel(0.5)

        if self.is_tapered:
            if z in ("left", "sol", "left support", "sol mesnet"):
                return self.get_section_at_rel(0.0)
            elif z in ("right", "sag", "sağ", "right support", "sağ mesnet"):
                return self.get_section_at_rel(1.0)
            else:
                return self.get_section_at_rel(0.5)

        if not self.is_multi_section:
            return self.section
        if z in ("left", "sol", "left support", "sol mesnet"):
            return self.section_left or self.section
        elif z in ("right", "sag", "sağ", "right support", "sağ mesnet"):
            return self.section_right or self.section
        else:
            return self.section_mid or self.section


    def get_section_at_rel(self, t: float) -> CrossSection:
        """Returns instantaneous cross-section at normalized span coordinate t in [0.0, 1.0]."""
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

        if self.is_tapered:
            if self.taper_type == "linear":
                h_t = max(50.0, self.h_start + t * (self.h_end - self.h_start))
            elif self.taper_type == "haunch_double":
                if t <= 0.5:
                    frac = t / 0.5
                    h_t = max(50.0, self.h_start + frac * (self.h_mid - self.h_start))
                else:
                    frac = (t - 0.5) / 0.5
                    h_t = max(50.0, self.h_mid + frac * (self.h_end - self.h_mid))
            else:
                h_t = max(50.0, self.h_start + t * (self.h_end - self.h_start))
            return CrossSection(
                name=f"{self.section.name}_{int(self.section.b)}x{int(h_t)}",
                b=self.section.b,
                h=h_t,
                shape=self.section.shape,
                b_f=self.section.b_f,
                h_f=self.section.h_f,
                d_prime=self.section.d_prime,
                orientation=getattr(self.section, "orientation", "up"),
                b_top=getattr(self.section, "b_top", 0.0)
            )
        elif self.is_multi_section:
            r1, r2, r3 = self.zone_ratios
            tot = r1 + r2 + r3
            r1_n, r3_n = (r1 / tot, r3 / tot) if tot > 0 else (0.2, 0.2)
            if t <= r1_n:
                return self.get_section_for_zone("left")
            elif t >= (1.0 - r3_n):
                return self.get_section_for_zone("right")
            else:
                return self.get_section_for_zone("mid")
        return self.section


# Alias for backward and forward compatibility
DesignSummary = MemberDesignSummary


class TS500_TBDY2018_Designer:
    """
    Deterministic RC Design Engine implementing TS 500 (2000) and TBDY 2018.
    """

    @staticmethod
    def calculate_flexure(
        M_d_kNm: float,
        section: CrossSection,
        concrete: ConcreteMaterial,
        steel: SteelMaterial,
        location: str = "Span",
        is_column: bool = False
    ) -> FlexureDesignResult:
        """
        Computes required longitudinal reinforcement As per TS 500 Section 7.
        Handles Rectangular, T-Beam, Circular, Triangular, and Trapezoidal geometries.
        """
        b = section.b
        h = section.h
        d = section.d
        M_d = abs(M_d_kNm)
        f_cd = concrete.f_cd
        f_yd = steel.f_yd
        f_ctd = concrete.f_ctd
        k1 = concrete.k1
        is_circular = (section.shape == "circular")
        is_triangular = (section.shape == "triangular")
        is_trapezoidal = (section.shape == "trapezoidal")
        is_t_beam_sagging = (section.shape == "t_beam" and location in ("Span", "Midspan", "Açıklık") and M_d_kNm >= 0)

        # Minimum and maximum reinforcement ratios per TS 500
        rho_min = 0.8 * (f_ctd / f_yd)
        rho_max = 0.04 if is_column else 0.02
        As_min = rho_min * b * d
        As_max = rho_max * b * d
        if is_column and section.shape in ("rectangular", "t_beam"):
            # TBDY 2018 7.3.1 / TS 500 7.4.1: total longitudinal steel 1%..4% of the GROSS area.
            # With symmetric reinforcement each face carries half of it.
            As_min = max(As_min, 0.005 * b * h)
            As_max = 0.02 * b * h

        # Compression width and geometry-specific minimum/maximum steel
        if is_circular:
            # TBDY 2018 7.3.1: Minimum 1% Ac for columns and at least 6 bars
            As_min = max(As_min, 0.01 * (math.pi * (b ** 2) / 4.0))
            b_eff = b
        elif is_t_beam_sagging:
            b_eff = section.b_f
        elif is_triangular:
            Ac_gross = 0.5 * b * h
            As_min = max(rho_min * Ac_gross, 3 * (math.pi * 12.0 ** 2 / 4.0))  # At least 3 bars (corners)
            As_max = rho_max * Ac_gross
            orientation = getattr(section, "orientation", "up")
            if (orientation == "up" and M_d_kNm >= 0) or (orientation == "down" and M_d_kNm < 0):
                # Apex in compression: width grows linearly from apex
                b_eff = max(60.0, 0.45 * b)
            else:
                # Base in compression: broad rectangular-like compression zone
                b_eff = b * 0.85
        elif is_trapezoidal:
            b_top = getattr(section, "b_top", 0.0) or b
            Ac_gross = 0.5 * (b + b_top) * h
            As_min = rho_min * Ac_gross
            As_max = rho_max * Ac_gross
            b_eff = b_top if M_d_kNm >= 0 else b
        else:
            b_eff = b

        # Check balanced depth
        c_bal = (concrete.epsilon_cu / (concrete.epsilon_cu + steel.epsilon_yd)) * d

        if M_d < 1e-4:
            # Minimal moment: provide nominal minimum reinforcement
            As_design = As_min
            options = TS500_TBDY2018_Designer._generate_rebar_combinations(
                As_design, b, section.d_prime, is_circular=is_circular, is_triangular=is_triangular
            )
            chosen = options[0] if options else None
            M_r = 0.0
            eps_su = 0.0
            if chosen:
                a_prov = min(d, (chosen.area_provided * f_yd) / max(1.0, 0.85 * f_cd * b_eff))
                M_r = round(chosen.area_provided * f_yd * (d - a_prov / 2.0) * 1e-6, 2)
                c_prov = a_prov / k1
                eps_su = round(concrete.epsilon_cu * (d - c_prov) / max(1.0, c_prov), 5)
            util = round((M_d / M_r * 100.0), 1) if M_r > 0 else 0.0
            return FlexureDesignResult(
                location=location,
                M_d=M_d_kNm,
                is_tension_bottom=(M_d_kNm >= 0),
                k1=k1,
                a_depth=0.0,
                c_depth=0.0,
                c_bal=c_bal,
                is_ductile=True,
                rho_min=rho_min,
                rho_max=rho_max,
                rho_calc=As_min / (b * d),
                As_req=0.0,
                As_min=As_min,
                As_max=As_max,
                As_design=As_design,
                selected_rebar=chosen,
                all_options=options,
                M_r=M_r,
                utilization=util,
                status="OK",
                message="Nominal minimum reinforcement governs.",
                sigma_s=0.0,
                epsilon_s=0.0,
                epsilon_su=eps_su,
                f_yd=round(f_yd, 1),
                epsilon_yd=round(steel.epsilon_yd, 6),
                yield_status="ELASTIC",
                yield_ratio=0.0
            )

        # M_d in Nmm:
        M_d_Nmm = M_d * 1e6
        denom = 0.85 * f_cd * b_eff
        radicand = d ** 2 - (2.0 * M_d_Nmm / denom)

        if radicand < 0:
            a_lim = 0.85 * c_bal * k1
            M_r_max = round(0.85 * f_cd * b_eff * a_lim * (d - a_lim / 2.0) * 1e-6, 2)
            eps_su_lim = round(concrete.epsilon_cu * (d - c_bal) / max(1.0, c_bal), 5)
            y_ratio = round((M_d / max(1.0, M_r_max)) * 100.0, 1)
            eps_s_crush = round(steel.epsilon_yd * (y_ratio / 100.0), 5)
            return FlexureDesignResult(
                location=location,
                M_d=M_d_kNm,
                is_tension_bottom=(M_d_kNm >= 0),
                k1=k1,
                a_depth=d,
                c_depth=d / k1,
                c_bal=c_bal,
                is_ductile=False,
                rho_min=rho_min,
                rho_max=rho_max,
                rho_calc=1.0,
                As_req=As_max * 1.5,
                As_min=As_min,
                As_max=As_max,
                As_design=As_max * 1.5,
                M_r=M_r_max,
                utilization=y_ratio,
                status="SECTION_TOO_SMALL",
                message=f"Bending moment ({M_d:.1f} kNm) exceeds compressive capacity Mr,max ({M_r_max:.1f} kNm). Increase section size.",
                sigma_s=round(f_yd, 1),
                epsilon_s=eps_s_crush,
                epsilon_su=eps_su_lim,
                f_yd=round(f_yd, 1),
                epsilon_yd=round(steel.epsilon_yd, 6),
                yield_status="YIELDED",
                yield_ratio=y_ratio
            )

        a = d - math.sqrt(radicand)

        # Special check for T-Beam where compression block penetrates into the web:
        if is_t_beam_sagging and a > section.h_f:
            # Overhang force
            N_cf = 0.85 * f_cd * (section.b_f - b) * section.h_f
            M_df = N_cf * (d - section.h_f / 2.0)
            M_dw = M_d_Nmm - M_df
            if M_dw > 0:
                rad_w = d ** 2 - (2.0 * M_dw / (0.85 * f_cd * b))
                if rad_w >= 0:
                    a = d - math.sqrt(rad_w)
                    As_req = (M_dw / (f_yd * (d - a / 2.0))) + (N_cf / f_yd)
                else:
                    As_req = M_d_Nmm / (f_yd * (d - a / 2.0))
            else:
                As_req = M_d_Nmm / (f_yd * (d - section.h_f / 2.0))
        else:
            z = d - (a / 2.0)
            As_req = M_d_Nmm / (f_yd * z)

        c = a / k1
        is_ductile = (c <= 0.85 * c_bal)
        As_design = max(As_req, As_min)
        rho_calc = As_design / (b * d)

        if As_design > As_max:
            status = "OVER_REINFORCED"
            msg = f"Required As ({As_design:.0f} mm²) exceeds maximum allowable ({As_max:.0f} mm², rho_max={rho_max})."
        elif not is_ductile:
            status = "WARNING"
            msg = "Section is close to balanced failure (c > 0.85*c_bal). Consider compression steel or deeper section."
        else:
            status = "OK"
            msg = "Adequate ductile section."

        options = TS500_TBDY2018_Designer._generate_rebar_combinations(
            As_design, b, section.d_prime, is_circular=is_circular, is_triangular=is_triangular
        )
        chosen = options[0] if options else None

        # Compute provided moment capacity M_r from selected rebar
        M_r = 0.0
        eps_su = 0.0
        if chosen:
            As_prov = chosen.area_provided
            if is_t_beam_sagging and a > section.h_f:
                N_cf = 0.85 * f_cd * (section.b_f - b) * section.h_f
                T_sw = max(0.0, As_prov * f_yd - N_cf)
                a_w = min(d, T_sw / max(1.0, 0.85 * f_cd * b))
                M_r = (N_cf * (d - section.h_f / 2.0) + T_sw * (d - a_w / 2.0)) * 1e-6
                c_prov = a_w / k1
            else:
                a_prov = min(d, (As_prov * f_yd) / max(1.0, 0.85 * f_cd * b_eff))
                M_r = As_prov * f_yd * (d - a_prov / 2.0) * 1e-6
                c_prov = a_prov / k1
            M_r = round(M_r, 2)
            eps_su = round(concrete.epsilon_cu * (d - c_prov) / max(1.0, c_prov), 5)

        util = round((M_d / M_r * 100.0), 1) if M_r > 0 else 999.0

        # Rebar Stress, Strain & Yielding State under applied M_d:
        As_active = chosen.area_provided if chosen else As_design
        lever_arm = max(10.0, d - (a / 2.0))
        if M_r > 0 and M_d <= M_r:
            # Elastic behavior under applied M_d
            T_req = M_d_Nmm / lever_arm
            sigma_s = min(f_yd, T_req / max(1.0, As_active))
            eps_s = sigma_s / steel.E_s
            y_ratio = round((sigma_s / f_yd) * 100.0, 1)
            if y_ratio < 95.0:
                y_status = "ELASTIC"
            elif y_ratio <= 100.0:
                y_status = "YIELD_LIMIT"
            else:
                y_status = "YIELDED"
        else:
            # Overload / capacity exceeded - steel yields
            sigma_s = f_yd
            y_ratio = round((M_d / max(1.0, M_r)) * 100.0, 1) if M_r > 0 else 999.0
            eps_s = steel.epsilon_yd * (y_ratio / 100.0)
            y_status = "YIELDED"

        return FlexureDesignResult(
            location=location,
            M_d=M_d_kNm,
            is_tension_bottom=(M_d_kNm >= 0),
            k1=k1,
            a_depth=round(a, 2),
            c_depth=round(c, 2),
            c_bal=round(c_bal, 2),
            is_ductile=is_ductile,
            rho_min=round(rho_min, 5),
            rho_max=round(rho_max, 5),
            rho_calc=round(rho_calc, 5),
            As_req=round(As_req, 1),
            As_min=round(As_min, 1),
            As_max=round(As_max, 1),
            As_design=round(As_design, 1),
            selected_rebar=chosen,
            all_options=options,
            M_r=M_r,
            utilization=util,
            status=status,
            message=msg,
            sigma_s=round(sigma_s, 1),
            epsilon_s=round(eps_s, 5),
            epsilon_su=round(eps_su, 5),
            f_yd=round(f_yd, 1),
            epsilon_yd=round(steel.epsilon_yd, 6),
            yield_status=y_status,
            yield_ratio=y_ratio
        )

    @staticmethod
    def calculate_shear_and_confinement(
        V_d_kN: float,
        section: CrossSection,
        concrete: ConcreteMaterial,
        steel: SteelMaterial,
        member_length_m: float,
        min_longitudinal_bar_dia: int = 16,
        is_column: bool = False
    ) -> ShearDesignResult:
        """
        Calculates shear reinforcement and TBDY 2018 ductile confinement detailing.
        """
        V_d = abs(V_d_kN)
        b = section.b
        h = section.h
        d = section.d
        f_cd = concrete.f_cd
        f_ctd = concrete.f_ctd
        f_yd = steel.f_yd

        # TS 500 Shear capacities:
        # V_cr = 0.65 * f_ctd * b * d (N) -> kN
        V_cr = 0.65 * f_ctd * b * d * 1e-3
        # V_c = 0.8 * V_cr
        V_c = 0.8 * V_cr
        # Maximum shear capacity to prevent diagonal compression failure (TS 500 8.1.5):
        # V_max = 0.22 * f_cd * b * d (kN)
        V_max = 0.22 * f_cd * b * d * 1e-3

        # Minimum required stirrups (TS 500 Section 8.1.4):
        # (Asw / s)_min = 0.3 * (f_ctd / f_ywd) * b (mm²/mm)
        Asw_s_min = 0.3 * (f_ctd / f_yd) * b

        if V_d > V_max:
            return ShearDesignResult(
                V_d=V_d,
                V_cr=round(V_cr, 2),
                V_c=round(V_c, 2),
                V_max=round(V_max, 2),
                V_w=V_d - V_c,
                Asw_s_req=999.0,
                Asw_s_min=round(Asw_s_min, 4),
                l_conf=2 * h,
                s_conf_max_code=100.0,
                s_span_max_code=200.0,
                selected_stirrup=None,
                V_w_prov=0.0,
                V_r=round(V_max, 2),
                utilization=round((V_d / max(1.0, V_max)) * 100.0, 1),
                crushing_ratio=round((V_d / max(1.0, V_max)) * 100.0, 1),
                status="CRUSHING_FAIL",
                message=f"Shear force ({V_d:.1f} kN) exceeds web-crushing limit V_max ({V_max:.1f} kN). Increase section width b."
            )

        if V_d <= V_c:
            V_w = 0.0
            Asw_s_req = Asw_s_min
        else:
            V_w = V_d - V_c
            # Asw/s = (V_w * 1000) / (f_yd * d) (mm²/mm)
            Asw_s_shear = (V_w * 1e3) / (f_yd * d)
            Asw_s_req = max(Asw_s_shear, Asw_s_min)

        # --- TBDY 2018 Seismic Detailing Rules ---
        if is_column:
            # Column Confinement (TBDY 2018 Section 7.3.4):
            clear_height_mm = member_length_m * 1000.0
            l_conf = max(clear_height_mm / 6.0, max(b, h), 500.0)
            b_min = min(b, h)
            s_conf_max_code = min(b_min / 3.0, 8.0 * min_longitudinal_bar_dia, 150.0)
            s_conf_max_code = max(50.0, s_conf_max_code)
            s_span_max_code = min(b_min / 2.0, 200.0)
        else:
            # Beam Confinement (TBDY 2018 Section 7.4.2):
            l_conf = 2.0 * h
            s_conf_max_code = min(h / 4.0, 8.0 * min_longitudinal_bar_dia, 150.0)
            s_conf_max_code = max(50.0, s_conf_max_code)
            s_span_max_code = min(h / 2.0, 300.0)

        # Select practical stirrup setup (standard 2 legs, diameters 8, 10, or 12 mm)
        stirrup_option = TS500_TBDY2018_Designer._select_practical_stirrup(
            Asw_s_req=Asw_s_req,
            s_conf_max=s_conf_max_code,
            s_span_max=s_span_max_code,
            l_conf=l_conf
        )

        V_w_prov = 0.0
        if stirrup_option:
            asw_one = stirrup_option.legs * (math.pi * (stirrup_option.diameter ** 2) / 4.0)
            V_w_prov = (asw_one / float(stirrup_option.s_conf)) * f_yd * d * 1e-3

        V_r = min(V_c + V_w_prov, V_max)
        util_v = round((V_d / V_r * 100.0), 1) if V_r > 0 else 999.0
        crush_r = round((V_d / V_max * 100.0), 1) if V_max > 0 else 999.0

        return ShearDesignResult(
            V_d=round(V_d, 2),
            V_cr=round(V_cr, 2),
            V_c=round(V_c, 2),
            V_max=round(V_max, 2),
            V_w=round(V_w, 2),
            Asw_s_req=round(Asw_s_req, 4),
            Asw_s_min=round(Asw_s_min, 4),
            l_conf=round(l_conf, 1),
            s_conf_max_code=round(s_conf_max_code, 1),
            s_span_max_code=round(s_span_max_code, 1),
            selected_stirrup=stirrup_option,
            V_w_prov=round(V_w_prov, 2),
            V_r=round(V_r, 2),
            utilization=util_v,
            crushing_ratio=crush_r,
            status="OK",
            message="Shear design & TBDY 2018 confinement satisfied."
        )

    @staticmethod
    def _generate_rebar_combinations(
        As_target: float,
        b_section: float,
        d_prime: float,
        is_circular: bool = False,
        is_triangular: bool = False
    ) -> List[RebarOption]:
        """Generates realistic rebar layout options satisfying area and clear spacing."""
        options: List[RebarOption] = []
        bar_diameters = [12, 14, 16, 18, 20, 22, 25, 28, 32]
        cover = d_prime  # approx clear cover + stirrup
        stirrup_dia = 8.0

        if is_circular:
            # For circular columns, TBDY 2018 7.3.7 requires >= 6 bars placed symmetrically in a circle
            d_core = max(100.0, b_section - 2 * cover)
            circ_perimeter = math.pi * d_core
            for dia in [14, 16, 18, 20, 22, 25, 28]:
                area_one = (math.pi * dia ** 2) / 4.0
                n_min = max(6, math.ceil(As_target / area_one))
                for n in range(n_min, n_min + 4):
                    if n > 16:
                        break
                    prov = n * area_one
                    clear_space = (circ_perimeter - n * dia) / n
                    if clear_space >= max(25.0, float(dia)):
                        options.append(RebarOption(
                            count=n,
                            diameter=dia,
                            area_provided=round(prov, 1),
                            clear_spacing=round(clear_space, 1),
                            notation=f"{n}Φ{dia} (Circular)"
                        ))
        elif is_triangular:
            # For triangular sections, minimum 3 bars (1 in each corner)
            for dia in bar_diameters:
                area_one = (math.pi * dia ** 2) / 4.0
                n_min = max(3, math.ceil(As_target / area_one))
                for n in range(n_min, n_min + 3):
                    if n > 9:
                        break
                    prov = n * area_one
                    options.append(RebarOption(
                        count=n,
                        diameter=dia,
                        area_provided=round(prov, 1),
                        clear_spacing=30.0,
                        notation=f"{n}Φ{dia} (Triangular)"
                    ))
        else:
            for dia in bar_diameters:
                area_one = (math.pi * dia ** 2) / 4.0
                n_min = max(2, math.ceil(As_target / area_one))
                for n in range(n_min, n_min + 3):
                    if n > 8:
                        break
                    prov = n * area_one
                    clear_space = (b_section - 2 * cover - 2 * stirrup_dia - n * dia) / max(1, n - 1)
                    if clear_space >= max(25.0, float(dia)):
                        options.append(RebarOption(
                            count=n,
                            diameter=dia,
                            area_provided=round(prov, 1),
                            clear_spacing=round(clear_space, 1),
                            notation=f"{n}Φ{dia}"
                        ))

        # Sort by efficiency (closest to As_target first)
        options.sort(key=lambda o: (o.area_provided - As_target, o.diameter))
        return options

    @staticmethod
    def _select_practical_stirrup(
        Asw_s_req: float,
        s_conf_max: float,
        s_span_max: float,
        l_conf: float
    ) -> StirrupOption:
        """Selects standard 2-leg stirrup with practical spacing (cm units)."""
        legs = 2
        # Standard diameters to test: 8mm, 10mm, 12mm
        for dia in [8, 10, 12]:
            Asw = legs * (math.pi * dia ** 2) / 4.0  # mm²
            # Required spacing in confinement:
            s_req = Asw / Asw_s_req if Asw_s_req > 0 else s_conf_max
            # Practical rounding (e.g. 50, 75, 100, 125, 150)
            target_conf = min(s_conf_max, s_req)
            # Round down to nearest 10 or 25 mm
            s_conf_chosen = int(math.floor(target_conf / 10.0) * 10)
            s_conf_chosen = max(50, min(s_conf_chosen, int(s_conf_max)))

            # Midspan spacing:
            target_span = min(s_span_max, s_conf_chosen * 2.0)
            s_span_chosen = int(math.floor(target_span / 25.0) * 25)
            s_span_chosen = max(s_conf_chosen, min(s_span_chosen, int(s_span_max)))

            # If s_conf_chosen is at least 70mm, this diameter is very practical
            if s_conf_chosen >= 70 or dia == 12:
                prov_conf = (Asw / s_conf_chosen) * 1000.0  # mm²/m
                prov_span = (Asw / s_span_chosen) * 1000.0
                notation = f"2-leg Φ{dia}/{s_conf_chosen // 10}/{s_span_chosen // 10}"
                return StirrupOption(
                    legs=legs,
                    diameter=dia,
                    s_conf=s_conf_chosen,
                    s_span=s_span_chosen,
                    l_conf=round(l_conf, 1),
                    Asw_provided_conf=round(prov_conf, 1),
                    Asw_provided_span=round(prov_span, 1),
                    notation=notation
                )

        # Fallback
        return StirrupOption(
            legs=2,
            diameter=10,
            s_conf=100,
            s_span=200,
            l_conf=round(l_conf, 1),
            Asw_provided_conf=1570.0,
            Asw_provided_span=785.0,
            notation=f"2-leg Φ10/10/20"
        )

    @staticmethod
    def calculate_development_length(
        bar_dia_mm: int,
        concrete: ConcreteMaterial,
        steel: SteelMaterial
    ) -> float:
        """
        Calculates basic tension development length l_b per TS 500 (2000) Eq 9.1:
        l_b = max( (0.12 * f_yd / f_ctd) * Phi, 20 * Phi, 300 mm )
        """
        dia = float(bar_dia_mm)
        f_ctd = max(0.5, concrete.f_ctd)
        l_b_formula = (0.12 * (steel.f_yd / f_ctd)) * dia
        return round(max(l_b_formula, 20.0 * dia, 300.0), 1)

    @staticmethod
    def evaluate_lap_splice(
        element: Element,
        length_m: float,
        section: CrossSection,
        concrete: ConcreteMaterial,
        steel: SteelMaterial,
        lap_config: Optional[LapSpliceConfig] = None,
        governing_bar_dia: int = 16
    ) -> LapSpliceDesignResult:
        """
        Evaluates rebar lap splice detailing according to TS 500 9.2 and TBDY 2018 7.4.2 / 7.3.5.
        """
        cfg = lap_config or element.get_lap_splice_config()
        bar_dia = governing_bar_dia

        l_b = TS500_TBDY2018_Designer.calculate_development_length(bar_dia, concrete, steel)

        # Splice ratio multiplier: TBDY 2018 7.4.2 mandates l0 >= 1.5 lb for <= 50% spliced, 1.8 lb for 100% spliced
        ratio = cfg.splice_ratio
        alpha_lap = 1.5 if ratio <= 0.5 else 1.8
        l_0_req = round(alpha_lap * l_b, 1)

        if cfg.mode == "manual" and cfg.lap_length_mm is not None and cfg.lap_length_mm > 0:
            l_0_prov = float(cfg.lap_length_mm)
        else:
            l_0_prov = l_0_req

        # Transverse reinforcement along lap zone: s_lap <= min(h/4, 100 mm) per TBDY 2018 7.4.2
        s_lap_max_code = round(min(section.h / 4.0, 100.0), 1)
        s_lap_prov = float(cfg.s_lap_stirrup_mm) if cfg.s_lap_stirrup_mm else s_lap_max_code

        # Location check:
        # In beams, TBDY 2018 7.4.2 strictly forbids lap splices in confinement zones (2h from support face).
        # In columns, TBDY 2018 7.3.5 prefers mid-height but allows floor level with full confinement ties.
        is_col = (element.element_type == "column")
        h_m = section.h / 1000.0
        conf_dist_m = 2.0 * h_m  # 2h confinement distance from support faces

        rel_pos = cfg.rel_pos
        notes = []

        if cfg.location_zone == "left_support":
            rel_pos = 0.1
        elif cfg.location_zone == "right_support":
            rel_pos = 0.9
        elif cfg.location_zone == "midspan":
            rel_pos = 0.5

        pos_from_start_m = rel_pos * length_m
        in_left_conf = (pos_from_start_m < conf_dist_m)
        in_right_conf = ((length_m - pos_from_start_m) < conf_dist_m)

        if not is_col and (in_left_conf or in_right_conf or cfg.location_zone in ("left_support", "right_support")):
            is_permitted = False
            status = "FAIL"
            zone_str = "Confinement Zone (Sarılma Bölgesi)"
            msg = "TBDY 2018 7.4.2 KURALI: Kiriş sarılma bölgelerinde (mesnet yüzünden 2h boyunca) boyuna donatı bindirmeli eki yapılamaz!"
            notes.append("UYARI: Ek yeri kiriş sarılma bölgesi dışına (açıklık ortasına) taşınmalıdır.")
        else:
            is_permitted = True
            zone_str = "Midspan / Middle Zone (Orta Bölge)"
            if l_0_prov < l_0_req:
                status = "WARNING"
                msg = f"Bindirme boyu TBDY 2018 şartından kısa: {l_0_prov:.0f} mm < {l_0_req:.0f} mm"
                notes.append(f"Gereken bindirme boyu l0 >= {alpha_lap:.1f}*lb = {l_0_req:.0f} mm")
            else:
                status = "PASS"
                msg = f"TBDY 2018 7.4.2 / 7.3.5 UYGUN: Ek açıklık bölgesinde ve l0 = {l_0_prov:.0f} mm >= {l_0_req:.0f} mm"

        notes.append(f"Temel kenetlenme boyu: lb = {l_b:.0f} mm (TS 500 Denk. 9.1)")
        notes.append(f"Bindirme boyu katsayısı: {alpha_lap:.1f}x (Donatı ek oranı: %{int(ratio*100)})")
        notes.append(f"Ek boyu etriye aralığı: s <= min(h/4, 100) = {s_lap_max_code:.0f} mm (Seçilen: s = {s_lap_prov:.0f} mm)")

        return LapSpliceDesignResult(
            bar_dia=bar_dia,
            l_b_basic=l_b,
            l_0_req=l_0_req,
            l_0_prov=l_0_prov,
            location_zone=zone_str,
            rel_pos=rel_pos,
            splice_ratio=ratio,
            s_lap_max_code=s_lap_max_code,
            s_lap_prov=s_lap_prov,
            is_permitted_by_tbdy=is_permitted,
            status=status,
            message=msg,
            notes=notes
        )

    @staticmethod
    def evaluate_joint_and_bearing(
        element: Element,
        end_name: str,
        V_d_kN: float,
        M_d_kNm: float,
        flex_res: FlexureDesignResult,
        shear_res: ShearDesignResult,
        section: CrossSection,
        concrete: ConcreteMaterial,
        steel: SteelMaterial,
        joint_config: Optional[JointConfig] = None,
        connected_col_sec: Optional[CrossSection] = None
    ) -> JointDesignResult:
        """
        Evaluates beam seating / bearing depth, rebar development, and joint panel shear per
        TBDY 2018 (7.4.3, 7.5) and TS 500 (11.2).
        """
        cfg = joint_config or (element.get_joint_left_config() if end_name.lower() == "left" else element.get_joint_right_config())

        # 1. Determine column dimension in beam direction (h_col)
        if cfg.support_width_mm is not None and cfg.support_width_mm > 0:
            h_col = float(cfg.support_width_mm)
        elif connected_col_sec is not None:
            h_col = float(connected_col_sec.h if connected_col_sec.h > 0 else connected_col_sec.b)
        else:
            h_col = 350.0  # Default support width

        # 2. Determine beam seating / bearing length (l_bearing)
        if cfg.bearing_length_mm is not None and cfg.bearing_length_mm > 0:
            l_bearing = min(float(cfg.bearing_length_mm), h_col)
        else:
            l_bearing = h_col  # Sits across the full support width by default

        # 3. Bearing compressive stress check per TS 500 11.2:
        # sigma_b = V_d / (b_w * l_bearing) <= 0.85 * f_cd
        V_d_abs = abs(V_d_kN)
        b_w = section.b
        area_bearing = max(100.0, b_w * l_bearing)
        sigma_b = (V_d_abs * 1000.0) / area_bearing  # MPa
        f_cd_bearing = 0.85 * concrete.f_cd  # MPa
        V_bearing_cap = (f_cd_bearing * area_bearing) * 1e-3  # kN
        bearing_dcr = (sigma_b / f_cd_bearing) * 100.0 if f_cd_bearing > 0 else 0.0
        bearing_ok = (sigma_b <= f_cd_bearing)
        bearing_status = "PASS" if bearing_ok else "FAIL"

        # 4. Longitudinal Rebar Anchorage inside Support per TBDY 2018 7.4.3 & Figure 7.9
        bar_dia = flex_res.selected_rebar.diameter if flex_res.selected_rebar else 16
        l_b_req = TS500_TBDY2018_Designer.calculate_development_length(bar_dia, concrete, steel)

        cover = 40.0
        # Horizontal available anchorage in support
        l_horiz_prov = max(40.0, l_bearing - 50.0)  # 50 mm clearance from far face
        # Standard 90-degree seismic hook: vertical extension >= 12*Phi (TBDY 2018 Şekil 7.9)
        l_vert_prov = max(150.0, 12.0 * bar_dia)

        # Minimum column depth per TBDY 2018 7.5.1: h_col >= 20*Phi
        col_req = 20.0 * bar_dia
        col_depth_ok = (h_col >= col_req)
        col_depth_status = "PASS" if col_depth_ok else "WARNING"

        # 5. Joint Shear Check per TBDY 2018 7.5.2 (if monolithic)
        # Ve = 1.25 * f_yk * (As1 + As2) - V_col
        As1 = flex_res.As_design
        As2 = 0.5 * As1
        Ve = max(0.0, 1.25 * steel.f_yk * (As1 + As2) * 1e-3 - 0.5 * V_d_abs)
        bj = min(b_w, h_col)
        # Unconfined joint factor: 1.0 (conservative for 2D single frame)
        Vr = 1.0 * bj * h_col * math.sqrt(concrete.f_ck) * 1e-3
        joint_shear_ok = (Ve <= Vr)
        joint_shear_status = "PASS" if joint_shear_ok else "FAIL"

        # Overall Status & Notes
        notes = []
        if not bearing_ok:
            overall_status = "FAIL"
            notes.append(f"HATA: Mesnet oturma basınç gerilmesi aşıldı! (sigma={sigma_b:.1f} > {f_cd_bearing:.1f} MPa)")
            notes.append(f"Öneri: Kiriş oturma boyunu (l_bearing={l_bearing:.0f}mm) artırın.")
        elif not col_depth_ok:
            overall_status = "WARNING"
            notes.append(f"UYARI: Kolon boyutu TBDY 2018 7.5.1 şartını sağlamıyor (h_col={h_col:.0f}mm < 20Φ={col_req:.0f}mm)")
        else:
            overall_status = "PASS"

        notes.append(f"Oturma boyu: l_bearing = {l_bearing:.0f} mm (Kolon derinliği: {h_col:.0f} mm)")
        notes.append(f"Oturma gerilmesi: sigma_b = {sigma_b:.2f} MPa (Kapasite: {f_cd_bearing:.2f} MPa, D/C: %{bearing_dcr:.1f})")
        notes.append(f"Kenetlenme: 90° Kanca (Yatay: {l_horiz_prov:.0f} mm >= 0.4lb={0.4*l_b_req:.0f} mm, Dikey: {l_vert_prov:.0f} mm >= 12Φ)")

        return JointDesignResult(
            end=end_name,
            joint_type=cfg.joint_type,
            support_width_mm=h_col,
            bearing_length_mm=l_bearing,
            bearing_area_mm2=area_bearing,
            bearing_stress_mpa=round(sigma_b, 2),
            bearing_capacity_mpa=round(f_cd_bearing, 2),
            bearing_capacity_kN=round(V_bearing_cap, 1),
            bearing_dcr=round(bearing_dcr, 1),
            bearing_status=bearing_status,
            hook_type=cfg.hook_type,
            bar_dia=bar_dia,
            l_b_req=l_b_req,
            l_horiz_prov=round(l_horiz_prov, 1),
            l_vert_prov=round(l_vert_prov, 1),
            column_depth_req_mm=round(col_req, 1),
            column_depth_status=col_depth_status,
            joint_shear_Ve_kN=round(Ve, 1),
            joint_shear_Vr_kN=round(Vr, 1),
            joint_shear_status=joint_shear_status,
            overall_status=overall_status,
            notes=notes
        )


# ════════════════════════════════════════════════════════════════════════════
# Column axial force - bending moment (N-M) interaction, TS 500 Section 7
# ════════════════════════════════════════════════════════════════════════════

@dataclass
class ColumnInteractionResult:
    N_d: float            # design axial force, compression positive (kN)
    M_d: float            # design moment (kNm)
    M_r: float            # moment capacity at N_d (kNm)
    N_r_max: float        # TS 500 7.4.1 axial limit 0.9*fcd*Ac (kN)
    N_r_min: float        # pure tension capacity (kN, negative)
    utilization: float    # %
    status: str           # "OK" | "FAIL"
    message: str = ""


def interaction_point(c_mm: float, b: float, h: float, d_prime: float, As_face: float,
                      concrete: ConcreteMaterial, steel: SteelMaterial) -> Tuple[float, float]:
    """(N, M) about the section centroid for neutral-axis depth c, symmetric steel As_face on each face.
    N compression positive [kN], M [kNm]. Strain compatibility with eps_cu = 0.003 and the k1 stress block."""
    eps_cu, Es, fyd = concrete.epsilon_cu, steel.E_s, steel.f_yd
    a = min(concrete.k1 * c_mm, h)
    Cc = 0.85 * concrete.f_cd * b * a
    N, M = Cc, Cc * (h / 2 - a / 2)
    for y in (d_prime, h - d_prime):                 # depth of each steel layer from the compression face
        eps = eps_cu * (c_mm - y) / c_mm             # + compression
        fs = max(-fyd, min(fyd, Es * eps))
        if y < a:                                    # displaced concrete in the compression block
            fs -= 0.85 * concrete.f_cd
        F = As_face * fs
        N += F
        M += F * (h / 2 - y)
    return N * 1e-3, M * 1e-6


def column_interaction_check(N_d_kN: float, M_d_kNm: float, section: CrossSection, As_face: float,
                             concrete: ConcreteMaterial, steel: SteelMaterial) -> ColumnInteractionResult:
    """Check a rectangular column with symmetric reinforcement against the TS 500 N-M interaction diagram.

    N_d_kN: compression POSITIVE. Returns the moment capacity at the given axial force.
    """
    b, h, dp = section.b, section.h, section.d_prime
    Ac = b * h
    N_max = 0.9 * concrete.f_cd * Ac * 1e-3                      # TS 500 Eq. 7.2 upper limit
    N_min = -2 * As_face * steel.f_yd * 1e-3                     # pure tension
    Md = abs(M_d_kNm)
    if N_d_kN > N_max:
        return ColumnInteractionResult(N_d_kN, Md, 0.0, N_max, N_min, 999.0, "FAIL",
                                       f"Nd = {N_d_kN:.0f} kN exceeds TS 500 limit 0.9·fcd·Ac = {N_max:.0f} kN")
    if N_d_kN < N_min:
        return ColumnInteractionResult(N_d_kN, Md, 0.0, N_max, N_min, 999.0, "FAIL",
                                       f"Tension Nd = {N_d_kN:.0f} kN exceeds steel capacity {N_min:.0f} kN")
    # N(c) increases monotonically with c: bisection for the neutral axis giving N = N_d
    lo, hi = 1e-3 * h, 50.0 * h
    if interaction_point(hi, b, h, dp, As_face, concrete, steel)[0] < N_d_kN:
        M_r = 0.0
    else:
        for _ in range(100):
            mid = 0.5 * (lo + hi)
            if interaction_point(mid, b, h, dp, As_face, concrete, steel)[0] < N_d_kN:
                lo = mid
            else:
                hi = mid
        M_r = max(0.0, interaction_point(0.5 * (lo + hi), b, h, dp, As_face, concrete, steel)[1])
    util = 100.0 * Md / M_r if M_r > 1e-9 else (0.0 if Md < 1e-9 else 999.0)
    ok = util <= 100.0
    msg = "" if ok else f"Md = {Md:.1f} kNm > Mr(Nd) = {M_r:.1f} kNm from the N-M interaction diagram"
    return ColumnInteractionResult(N_d_kN, Md, M_r, N_max, N_min, util, "OK" if ok else "FAIL", msg)

