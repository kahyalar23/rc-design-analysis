"""
Finite Element 2D Structural Analyzer using anastruct.
Performs matrix stiffness method frame analysis, computes N, V, M diagrams,
detects critical sections, and runs deterministic TS 500 & TBDY 2018 design.
"""

from __future__ import annotations
import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple, Any
import numpy as np
from anastruct import SystemElements
from anastruct.fem.plotter.values import plot_values_deflection

from .frame_model import (
    StructuralModel, Node, Element, CrossSection, LOAD_COMBINATIONS,
    ModalResult, ModeShape, DynamicConfig
)
from .materials import ConcreteMaterial, SteelMaterial
from .designer import (
    column_interaction_check,
    TS500_TBDY2018_Designer,
    MemberDesignSummary,
    FlexureDesignResult,
    ShearDesignResult,
)


@dataclass
class ElementDiagramData:
    """Discretized diagram curves along the length of an element."""
    element_id: int
    length_m: float
    x_coords: np.ndarray  # Local x along element (0 to L)
    axial_force: np.ndarray  # kN (tension positive)
    shear_force: np.ndarray  # kN
    bending_moment: np.ndarray  # kNm (sagging positive / tension bottom per TS 500)
    deflection: np.ndarray  # mm (transverse deflection)
    ux_mm: Optional[np.ndarray] = None  # Global X displacement (mm)
    uy_mm: Optional[np.ndarray] = None  # Global Y displacement (mm)
    bx_coords: Optional[np.ndarray] = None  # Base X (m)
    by_coords: Optional[np.ndarray] = None  # Base Y (m)


@dataclass
class ReactionResult:
    """Support reaction at a node."""
    node_id: int
    Fx: float = 0.0  # kN
    Fy: float = 0.0  # kN
    Tz: float = 0.0  # kNm


@dataclass
class AnalysisResult:
    """Aggregated analysis and design output for the structure."""
    success: bool
    error_message: str = ""
    diagrams: Dict[int, ElementDiagramData] = field(default_factory=dict)
    reactions: Dict[int, ReactionResult] = field(default_factory=dict)
    design_summaries: Dict[int, MemberDesignSummary] = field(default_factory=dict)
    system_elements: Optional[Any] = None
    active_combination: str = "1.4G + 1.6Q"
    combination_name: str = "TS 500 Temel Düşey (Yerçekimi)"
    modal_result: Optional[ModalResult] = None

    @property
    def max_moment(self) -> float:
        """Global maximum bending moment magnitude in structure (kNm)."""
        if not self.diagrams:
            return 0.0
        return max(float(np.max(np.abs(d.bending_moment))) for d in self.diagrams.values())

    @property
    def max_shear(self) -> float:
        """Global maximum shear force in structure (kN)."""
        if not self.diagrams:
            return 0.0
        return max(float(np.max(np.abs(d.shear_force))) for d in self.diagrams.values())

    @property
    def max_axial(self) -> float:
        """Global maximum axial compression in structure (kN)."""
        if not self.diagrams:
            return 0.0
        return max(float(np.max(np.abs(d.axial_force))) for d in self.diagrams.values())


class StructuralAnalyzer:
    """
    Executes 2D Frame Stiffness Analysis and deterministic TS 500 / TBDY 2018 Design.
    """

    def __init__(self, model: StructuralModel):
        self.model = model

    def validate_model(self) -> Tuple[bool, str]:
        """Verify model completeness before analysis."""
        if len(self.model.nodes) < 2:
            return False, "Model must have at least 2 nodes."
        if len(self.model.elements) < 1:
            return False, "Model must have at least 1 member/element."
        if len(self.model.supports) < 1:
            return False, "Model must have at least 1 support."
        has_loads = (
            len(self.model.distributed_loads) > 0 or
            len(self.model.point_loads) > 0 or
            len(getattr(self.model, "element_point_loads", [])) > 0
        )
        if not has_loads:
            return False, "Model has no loads applied. Add a distributed load or point load before solving."
        return True, ""

    def solve(self, combination: Optional[str] = None) -> AnalysisResult:
        """Runs finite element analysis and TS 500 / TBDY 2018 member design."""
        is_valid, err_msg = self.validate_model()
        if not is_valid:
            return AnalysisResult(success=False, error_message=err_msg)

        comb_name = combination or getattr(self.model, "active_combination", "Total (Unfactored)")
        comb_info = LOAD_COMBINATIONS.get(comb_name, {"G": 1.0, "Q": 1.0, "E": 1.0, "W": 1.0, "name": comb_name})
        g_fac = comb_info.get("G", 1.0)
        q_fac = comb_info.get("Q", 1.0)
        e_fac = comb_info.get("E", 0.0)
        w_fac = comb_info.get("W", 0.0)

        def get_load_factor(case: str) -> float:
            if case == "G":
                return g_fac
            elif case == "Q":
                return q_fac
            elif case == "E":
                return e_fac
            elif case == "W":
                return w_fac
            elif case == "Total":
                return 1.0
            return g_fac

        try:
            ss = SystemElements()
            # Map user element id to list of anastruct element ids
            our_to_ana_el: Dict[int, List[int]] = {}
            our_to_ana_node: Dict[int, int] = {}

            # Anastruct builds nodes sequentially as elements are added.
            # We map our elements and their node locations:
            for el_id, el in self.model.elements.items():
                n1 = self.model.nodes[el.node_start_id]
                n2 = self.model.nodes[el.node_end_id]

                # Elastic constants:
                # E in kN/m² = E_c (MPa) * 1000
                # EA in kN = E * A, EI in kNm² = E * I
                E_kN_m2 = el.concrete.E_c * 1000.0

                dls_for_el = [dl for dl in self.model.distributed_loads if dl.element_id == el_id]
                epls_for_el = [epl for epl in getattr(self.model, "element_point_loads", []) if epl.element_id == el_id]

                has_shaped_load = any(
                    dl.load_type != "uniform" or
                    abs(dl.x_start_rel) > 1e-4 or
                    abs(dl.x_end_rel - 1.0) > 1e-4 or
                    abs((dl.q1 if dl.q1 is not None else dl.q) - (dl.q2 if dl.q2 is not None else dl.q)) > 1e-4
                    for dl in dls_for_el
                )
                has_span_pt = len(epls_for_el) > 0

                cracked_fac = 1.0
                if getattr(self.model, "use_cracked_sections", False):
                    cracked_fac = 0.35 if el.element_type == "beam" else 0.70

                if getattr(el, "sub_segments", None):
                    # Composite multi-segment element (preserving individual tapers and stepped sections)
                    dx_tot = n2.x - n1.x
                    dy_tot = n2.y - n1.y
                    seg_sub_ids = []
                    for sub in el.sub_segments:
                        ts = sub["t_start"]
                        te = sub["t_end"]
                        p_start_x = n1.x + ts * dx_tot
                        p_start_y = n1.y + ts * dy_tot
                        p_end_x = n1.x + te * dx_tot
                        p_end_y = n1.y + te * dy_tot
                        if sub.get("is_tapered"):
                            N_slice = 6
                            sub_dx = (p_end_x - p_start_x) / float(N_slice)
                            sub_dy = (p_end_y - p_start_y) / float(N_slice)
                            for s_idx in range(N_slice):
                                loc_start = [p_start_x + s_idx * sub_dx, p_start_y + s_idx * sub_dy]
                                loc_end = [p_start_x + (s_idx + 1) * sub_dx, p_start_y + (s_idx + 1) * sub_dy]
                                tau_mid = (s_idx + 0.5) / float(N_slice)
                                t_global = ts + tau_mid * (te - ts)
                                sec_slice = el.get_section_at_rel(t_global)
                                EA_slice = E_kN_m2 * sec_slice.area_m2
                                EI_slice = E_kN_m2 * sec_slice.Iz_m4 * cracked_fac
                                sub_id = ss.add_element(
                                    location=[loc_start, loc_end],
                                    EA=EA_slice,
                                    EI=EI_slice
                                )
                                seg_sub_ids.append(sub_id)
                                q_seg = sum(get_load_factor(dl.load_case) * dl.get_q_at(t_global) for dl in dls_for_el)
                                if abs(q_seg) > 1e-4:
                                    ss.q_load(q=q_seg, element_id=sub_id)
                        else:
                            sec_sub = sub.get("section") or el.section
                            EA_sub = E_kN_m2 * sec_sub.area_m2
                            EI_sub = E_kN_m2 * sec_sub.Iz_m4 * cracked_fac
                            sub_id = ss.add_element(
                                location=[[p_start_x, p_start_y], [p_end_x, p_end_y]],
                                EA=EA_sub,
                                EI=EI_sub
                            )
                            seg_sub_ids.append(sub_id)
                            t_mid = (ts + te) / 2.0
                            q_seg = sum(get_load_factor(dl.load_case) * dl.get_q_at(t_mid) for dl in dls_for_el)
                            if abs(q_seg) > 1e-4:
                                ss.q_load(q=q_seg, element_id=sub_id)
                    our_to_ana_el[el_id] = seg_sub_ids

                elif el.is_tapered:
                    # Non-prismatic / Tapered member (kx slope): discretize into N sub-elements
                    N_sub = 10
                    dx = (n2.x - n1.x) / float(N_sub)
                    dy = (n2.y - n1.y) / float(N_sub)
                    taper_sub_ids = []
                    for seg in range(N_sub):
                        pt_start = [n1.x + seg * dx, n1.y + seg * dy]
                        pt_end = [n1.x + (seg + 1) * dx, n1.y + (seg + 1) * dy]
                        t_mid = (seg + 0.5) / float(N_sub)
                        sec_sub = el.get_section_at_rel(t_mid)
                        EA_sub = E_kN_m2 * sec_sub.area_m2
                        EI_sub = E_kN_m2 * sec_sub.Iz_m4 * cracked_fac
                        sub_id = ss.add_element(
                            location=[pt_start, pt_end],
                            EA=EA_sub,
                            EI=EI_sub
                        )
                        taper_sub_ids.append(sub_id)
                        # Apply factored q on this segment
                        q_seg = sum(get_load_factor(dl.load_case) * dl.get_q_at(t_mid) for dl in dls_for_el)
                        if abs(q_seg) > 1e-4:
                            ss.q_load(q=q_seg, element_id=sub_id)
                    our_to_ana_el[el_id] = taper_sub_ids

                elif el.is_multi_section:
                    # Multi-section: distinct zones along span
                    r1, r2, r3 = el.zone_ratios
                    tot = r1 + r2 + r3
                    r1, r2, r3 = (r1 / tot, r2 / tot, r3 / tot) if tot > 0 else (0.2, 0.6, 0.2)

                    dx = n2.x - n1.x
                    dy = n2.y - n1.y

                    sec_left = el.get_left_section()
                    sec_mid = el.get_mid_section()
                    sec_right = el.get_right_section()

                    if r2 <= 1e-4:
                        # 2 distinct segments (e.g. merged beam keeping original sections in their locations)
                        p1_x = n1.x + r1 * dx
                        p1_y = n1.y + r1 * dy
                        id1 = ss.add_element(
                            location=[[n1.x, n1.y], [p1_x, p1_y]],
                            EA=E_kN_m2 * sec_left.area_m2,
                            EI=E_kN_m2 * sec_left.Iz_m4 * cracked_fac
                        )
                        id2 = ss.add_element(
                            location=[[p1_x, p1_y], [n2.x, n2.y]],
                            EA=E_kN_m2 * sec_right.area_m2,
                            EI=E_kN_m2 * sec_right.Iz_m4 * cracked_fac
                        )
                        our_to_ana_el[el_id] = [id1, id2]

                        z_mids = [r1 / 2.0, r1 + (1.0 - r1) / 2.0]
                        for zid, zmid in zip([id1, id2], z_mids):
                            q_seg = sum(get_load_factor(dl.load_case) * dl.get_q_at(zmid) for dl in dls_for_el)
                            if abs(q_seg) > 1e-4:
                                ss.q_load(q=q_seg, element_id=zid)
                    else:
                        # 3 distinct zones (Left Support, Midspan, Right Support)
                        p1_x = n1.x + r1 * dx
                        p1_y = n1.y + r1 * dy
                        p2_x = n1.x + (r1 + r2) * dx
                        p2_y = n1.y + (r1 + r2) * dy

                        # Zone 1: Left Support
                        id1 = ss.add_element(
                            location=[[n1.x, n1.y], [p1_x, p1_y]],
                            EA=E_kN_m2 * sec_left.area_m2,
                            EI=E_kN_m2 * sec_left.Iz_m4 * cracked_fac
                        )
                        # Zone 2: Midspan
                        id2 = ss.add_element(
                            location=[[p1_x, p1_y], [p2_x, p2_y]],
                            EA=E_kN_m2 * sec_mid.area_m2,
                            EI=E_kN_m2 * sec_mid.Iz_m4 * cracked_fac
                        )
                        # Zone 3: Right Support
                        id3 = ss.add_element(
                            location=[[p2_x, p2_y], [n2.x, n2.y]],
                            EA=E_kN_m2 * sec_right.area_m2,
                            EI=E_kN_m2 * sec_right.Iz_m4 * cracked_fac
                        )
                        our_to_ana_el[el_id] = [id1, id2, id3]

                        z_mids = [r1 / 2.0, r1 + r2 / 2.0, r1 + r2 + r3 / 2.0]
                        for zid, zmid in zip([id1, id2, id3], z_mids):
                            q_seg = sum(get_load_factor(dl.load_case) * dl.get_q_at(zmid) for dl in dls_for_el)
                            if abs(q_seg) > 1e-4:
                                ss.q_load(q=q_seg, element_id=zid)

                elif has_shaped_load or has_span_pt:
                    # Discretize into piecewise sub-elements to capture exact load variation and span point loads
                    st_set = {0.0, 1.0}
                    if has_shaped_load:
                        for i in range(1, 12):
                            st_set.add(round(i / 12.0, 4))
                        for dl in dls_for_el:
                            st_set.add(round(dl.x_start_rel, 4))
                            st_set.add(round(dl.x_end_rel, 4))
                    for epl in epls_for_el:
                        st_set.add(round(epl.x_rel, 4))
                    stations = sorted(list(st_set))

                    sub_ids = []
                    dx_tot = n2.x - n1.x
                    dy_tot = n2.y - n1.y
                    EA = E_kN_m2 * el.section.area_m2
                    EI = E_kN_m2 * el.section.Iz_m4 * cracked_fac

                    for i in range(len(stations) - 1):
                        s1, s2 = stations[i], stations[i + 1]
                        pt_start = [n1.x + s1 * dx_tot, n1.y + s1 * dy_tot]
                        pt_end = [n1.x + s2 * dx_tot, n1.y + s2 * dy_tot]
                        sub_id = ss.add_element(location=[pt_start, pt_end], EA=EA, EI=EI)
                        sub_ids.append(sub_id)

                        s_mid = (s1 + s2) / 2.0
                        q_seg = sum(get_load_factor(dl.load_case) * dl.get_q_at(s_mid) for dl in dls_for_el)
                        if abs(q_seg) > 1e-4:
                            ss.q_load(q=q_seg, element_id=sub_id)

                    our_to_ana_el[el_id] = sub_ids

                else:
                    EA = E_kN_m2 * el.section.area_m2
                    EI = E_kN_m2 * el.section.Iz_m4 * cracked_fac
                    ana_id = ss.add_element(
                        location=[[n1.x, n1.y], [n2.x, n2.y]],
                        EA=EA,
                        EI=EI
                    )
                    our_to_ana_el[el_id] = [ana_id]
                    q_tot = sum(get_load_factor(dl.load_case) * (dl.q1 if dl.q1 is not None else dl.q) for dl in dls_for_el)
                    if abs(q_tot) > 1e-4:
                        ss.q_load(q=q_tot, element_id=ana_id)

            # Anastruct provides node_map with locations. Map our nodes:
            for our_node_id, our_node in self.model.nodes.items():
                # Find corresponding anastruct node
                for ana_node_id, ana_node in ss.node_map.items():
                    vx = float(ana_node.vertex.x)
                    vy = float(ana_node.vertex.y)
                    if math.hypot(vx - our_node.x, vy - our_node.y) < 1e-3:
                        our_to_ana_node[our_node_id] = ana_node_id
                        break

            # Assign Supports
            for supp in self.model.supports.values():
                ana_node = our_to_ana_node.get(supp.node_id)
                if ana_node is None:
                    continue
                if supp.support_type == "fixed":
                    ss.add_support_fixed(node_id=ana_node)
                elif supp.support_type == "pinned":
                    ss.add_support_hinged(node_id=ana_node)
                elif supp.support_type == "roller":
                    ss.add_support_roll(node_id=ana_node, direction=2)
                elif supp.support_type == "spring":
                    if abs(supp.spring_kx) > 1e-4:
                        ss.add_support_spring(node_id=ana_node, translation=1, k=supp.spring_kx)
                    if abs(supp.spring_ky) > 1e-4:
                        ss.add_support_spring(node_id=ana_node, translation=2, k=supp.spring_ky)
                    if abs(supp.spring_ktz) > 1e-4:
                        ss.add_support_spring(node_id=ana_node, translation=3, k=supp.spring_ktz)

            # Assign Span Point Loads (ElementPointLoad)
            for epl in getattr(self.model, "element_point_loads", []):
                el = self.model.elements.get(epl.element_id)
                if not el:
                    continue
                n1 = self.model.nodes[el.node_start_id]
                n2 = self.model.nodes[el.node_end_id]
                tx = n1.x + epl.x_rel * (n2.x - n1.x)
                ty = n1.y + epl.x_rel * (n2.y - n1.y)
                best_ana_node = min(
                    ss.node_map.keys(),
                    key=lambda nid: math.hypot(float(ss.node_map[nid].vertex.x) - tx, float(ss.node_map[nid].vertex.y) - ty)
                )
                fac = get_load_factor(epl.load_case)
                if abs(epl.P) > 1e-4 or abs(epl.Px) > 1e-4:
                    ss.point_load(node_id=best_ana_node, Fy=fac * epl.P, Fx=fac * epl.Px)

            # Assign Nodal Point Loads & Moments
            for pl in self.model.point_loads:
                ana_node = our_to_ana_node.get(pl.node_id)
                if ana_node is not None:
                    fac = get_load_factor(pl.load_case)
                    if abs(pl.Fx) > 1e-4 or abs(pl.Fy) > 1e-4:
                        ss.point_load(node_id=ana_node, Fx=fac * pl.Fx, Fy=fac * pl.Fy)
                    if abs(pl.Mz) > 1e-4:
                        ss.moment_load(node_id=ana_node, Tz=fac * pl.Mz)

            # Solve the structural matrix system
            ss.solve()

            diagrams: Dict[int, ElementDiagramData] = {}
            design_summaries: Dict[int, MemberDesignSummary] = {}

            for our_el_id, el in self.model.elements.items():
                ana_ids = our_to_ana_el[our_el_id]
                n1 = self.model.nodes[el.node_start_id]
                n2 = self.model.nodes[el.node_end_id]
                length_m = max(1e-4, n1.distance_to(n2))

                # Unit direction and unit normal for parent member
                ex = (n2.x - n1.x) / length_m
                ey = (n2.y - n1.y) / length_m
                nx = -(n2.y - n1.y) / length_m
                ny = (n2.x - n1.x) / length_m

                m_list, v_list, n_list, d_list, x_list = [], [], [], [], []
                ux_list, uy_list, bx_list, by_list = [], [], [], []

                for a_idx, aid in enumerate(ana_ids):
                    sub_el = ss.element_map[aid]

                    # Anastruct defines M & V opposite to TS 500 convention:
                    # In anastruct, sagging is negative; in TS 500 sagging (+M) produces tension at the bottom.
                    # We negate M and V to match standard civil engineering / TS 500 conventions.
                    m_sub = -np.array(sub_el.bending_moment) if sub_el.bending_moment is not None else np.zeros(50)
                    v_sub = -np.array(sub_el.shear_force) if sub_el.shear_force is not None else np.zeros(50)
                    n_sub = np.array(sub_el.axial_force) if sub_el.axial_force is not None else np.zeros(50)

                    # Continuous displaced coordinates across all sub-elements
                    xd, yd = plot_values_deflection(sub_el, factor=1.0)
                    bx_sub = np.linspace(sub_el.vertex_1.x, sub_el.vertex_2.x, len(xd))
                    by_sub = np.linspace(sub_el.vertex_1.y, sub_el.vertex_2.y, len(yd))
                    ux_sub = (xd - bx_sub) * 1000.0  # mm
                    uy_sub = (yd - by_sub) * 1000.0  # mm

                    # Transverse deflection perpendicular to parent member axis (mm)
                    w_sub = (ux_sub * nx + uy_sub * ny)

                    # Exact physical station coordinate along parent member axis (meters)
                    s_sub = (bx_sub - n1.x) * ex + (by_sub - n1.y) * ey
                    s_sub = np.clip(s_sub, 0.0, length_m)

                    m_list.append(m_sub)
                    v_list.append(v_sub)
                    n_list.append(n_sub)
                    d_list.append(w_sub)
                    x_list.append(s_sub)
                    ux_list.append(ux_sub)
                    uy_list.append(uy_sub)
                    bx_list.append(bx_sub)
                    by_list.append(by_sub)

                M_arr = np.concatenate(m_list)
                V_arr = np.concatenate(v_list)
                N_arr = np.concatenate(n_list)
                defl_arr = np.concatenate(d_list)
                x_pts = np.concatenate(x_list)
                ux_arr = np.concatenate(ux_list)
                uy_arr = np.concatenate(uy_list)
                bx_arr = np.concatenate(bx_list)
                by_arr = np.concatenate(by_list)

                diagrams[our_el_id] = ElementDiagramData(
                    element_id=our_el_id,
                    length_m=length_m,
                    x_coords=x_pts,
                    axial_force=N_arr,
                    shear_force=V_arr,
                    bending_moment=M_arr,
                    deflection=defl_arr,  # already in mm
                    ux_mm=ux_arr,
                    uy_mm=uy_arr,
                    bx_coords=bx_arr,
                    by_coords=by_arr
                )

                # Identify Critical Sections
                # In TS 500 convention:
                # Start of element is index 0, end is index -1
                M_left = float(M_arr[0])
                M_right = float(M_arr[-1])
                # Max positive span moment (sagging):
                pos_moments = M_arr[M_arr > 0]
                if len(pos_moments) > 0:
                    M_span = float(np.max(pos_moments))
                else:
                    M_span = float(M_arr[len(M_arr) // 2])

                V_max = float(np.max(np.abs(V_arr)))
                N_d = float(np.mean(N_arr))

                is_col = (el.element_type == "column")

                if getattr(el, "sub_segments", None):
                    sec_left = el.get_section_at_rel(0.0)
                    sec_mid = el.get_section_at_rel(0.5)
                    sec_right = el.get_section_at_rel(1.0)
                elif el.is_tapered:
                    sec_left = el.get_section_at_rel(0.0)
                    sec_mid = el.get_section_at_rel(0.5)
                    sec_right = el.get_section_at_rel(1.0)
                elif el.is_multi_section:
                    sec_left = el.get_left_section()
                    sec_right = el.get_right_section()
                    sec_mid = el.get_section_at_rel(0.5) if (el.zone_ratios[1] <= 1e-4) else el.get_mid_section()
                else:
                    sec_left = el.section
                    sec_mid = el.section
                    sec_right = el.section

                # Flexure Design at Left Support, Span, and Right Support with their respective sections
                left_des = TS500_TBDY2018_Designer.calculate_flexure(
                    M_d_kNm=M_left,
                    section=sec_left,
                    concrete=el.concrete,
                    steel=el.steel,
                    location="Left Support",
                    is_column=is_col
                )

                span_des = TS500_TBDY2018_Designer.calculate_flexure(
                    M_d_kNm=M_span if abs(M_span) > 1e-3 else max(abs(M_left), abs(M_right)) * 0.5,
                    section=sec_mid,
                    concrete=el.concrete,
                    steel=el.steel,
                    location="Midspan",
                    is_column=is_col
                )

                right_des = TS500_TBDY2018_Designer.calculate_flexure(
                    M_d_kNm=M_right,
                    section=sec_right,
                    concrete=el.concrete,
                    steel=el.steel,
                    location="Right Support",
                    is_column=is_col
                )

                # Determine minimum longitudinal bar diameter from flexure
                min_bar_dia = 16
                for res in [left_des, span_des, right_des]:
                    if res.selected_rebar:
                        min_bar_dia = min(min_bar_dia, res.selected_rebar.diameter)

                # Shear & Confinement Design per TS 500 & TBDY 2018
                # Critical shear check on governing support section
                shear_sec = min([sec_left, sec_mid, sec_right], key=lambda s: s.d) if (el.is_tapered or el.is_multi_section) else el.section
                shear_des = TS500_TBDY2018_Designer.calculate_shear_and_confinement(
                    V_d_kN=V_max,
                    section=shear_sec,
                    concrete=el.concrete,
                    steel=el.steel,
                    member_length_m=length_m,
                    min_longitudinal_bar_dia=min_bar_dia,
                    is_column=is_col
                )

                # Check overall pass/fail status
                overall_status = "PASS"
                notes = []

                # Column Axial Load Ratio Check per TBDY 2018 (Section 7.3.1.2):
                # Nd / (Ac * fck) <= 0.40
                axial_ratio = 0.0
                if is_col:
                    ac_mm2 = sec_mid.b * sec_mid.h
                    axial_ratio = abs(N_d * 1000.0) / max(1.0, (ac_mm2 * el.concrete.f_ck))
                    if axial_ratio > 0.40:
                        overall_status = "FAIL"
                        notes.append(f"TBDY 2018 7.3.1.2: Axial ratio Nd/(Ac*fck) = {axial_ratio:.3f} exceeds 0.40 limit. Increase column dimensions.")

                # Column N-M interaction (TS 500 Section 7): flexure design alone ignores the axial force
                column_check = None
                if is_col and sec_mid.shape == "rectangular":
                    end_designs = [d_ for d_ in (left_des, right_des) if d_.selected_rebar is not None]
                    if end_designs:
                        As_face = min(d_.selected_rebar.area_provided for d_ in end_designs)
                        M_col = max(abs(M_left), abs(M_right), abs(M_span))
                        column_check = column_interaction_check(-N_d, M_col, sec_mid, As_face, el.concrete, el.steel)
                        if column_check.status == "FAIL":
                            overall_status = "FAIL"
                            notes.append(f"TS 500 N-M interaction: {column_check.message}")

                # Beam Deflection Check per TS 500 (Table 13.1): delta <= L / 360
                max_defl_mm = float(np.max(np.abs(defl_arr * 1000.0)))
                defl_limit_mm = (length_m * 1000.0) / 360.0
                if not is_col and max_defl_mm > defl_limit_mm:
                    notes.append(f"TS 500 Deflection Warning: Max deflection ({max_defl_mm:.1f} mm) > L/360 ({defl_limit_mm:.1f} mm). Increase section depth h.")

                if left_des.status in ["SECTION_TOO_SMALL", "OVER_REINFORCED"]:
                    overall_status = "FAIL"
                    notes.append(f"Left support flexure: {left_des.message}")
                elif left_des.utilization > 100.0:
                    overall_status = "FAIL"
                    notes.append(f"Left support flexure: Md ({abs(left_des.M_d):.1f} kNm) > Mr ({left_des.M_r:.1f} kNm)")

                if span_des.status in ["SECTION_TOO_SMALL", "OVER_REINFORCED"]:
                    overall_status = "FAIL"
                    notes.append(f"Midspan flexure: {span_des.message}")
                elif span_des.utilization > 100.0:
                    overall_status = "FAIL"
                    notes.append(f"Midspan flexure: Md ({abs(span_des.M_d):.1f} kNm) > Mr ({span_des.M_r:.1f} kNm)")

                if right_des.status in ["SECTION_TOO_SMALL", "OVER_REINFORCED"]:
                    overall_status = "FAIL"
                    notes.append(f"Right support flexure: {right_des.message}")
                elif right_des.utilization > 100.0:
                    overall_status = "FAIL"
                    notes.append(f"Right support flexure: Md ({abs(right_des.M_d):.1f} kNm) > Mr ({right_des.M_r:.1f} kNm)")

                if shear_des.status == "CRUSHING_FAIL":
                    overall_status = "FAIL"
                    notes.append(f"Shear failure: {shear_des.message}")
                elif shear_des.utilization > 100.0:
                    overall_status = "FAIL"
                    notes.append(f"Shear failure: Vd ({shear_des.V_d:.1f} kN) > Vr ({shear_des.V_r:.1f} kN)")

                # Lap Splice (Bindirmeli Ek) Detailing Evaluation
                lap_splice_des = TS500_TBDY2018_Designer.evaluate_lap_splice(
                    element=el,
                    length_m=length_m,
                    section=sec_mid,
                    concrete=el.concrete,
                    steel=el.steel,
                    lap_config=el.lap_splice,
                    governing_bar_dia=min_bar_dia
                )

                # Beam-Column Joint & Seating Detailing Evaluation
                col_start = self.model.get_connected_column_for_beam(our_el_id, at_start_node=True)
                col_end = self.model.get_connected_column_for_beam(our_el_id, at_start_node=False)

                joint_left_des = TS500_TBDY2018_Designer.evaluate_joint_and_bearing(
                    element=el,
                    end_name="left",
                    V_d_kN=float(np.abs(V_arr[0])),
                    M_d_kNm=M_left,
                    flex_res=left_des,
                    shear_res=shear_des,
                    section=sec_left,
                    concrete=el.concrete,
                    steel=el.steel,
                    joint_config=el.joint_left,
                    connected_col_sec=col_start.section if col_start else None
                )

                joint_right_des = TS500_TBDY2018_Designer.evaluate_joint_and_bearing(
                    element=el,
                    end_name="right",
                    V_d_kN=float(np.abs(V_arr[-1])),
                    M_d_kNm=M_right,
                    flex_res=right_des,
                    shear_res=shear_des,
                    section=sec_right,
                    concrete=el.concrete,
                    steel=el.steel,
                    joint_config=el.joint_right,
                    connected_col_sec=col_end.section if col_end else None
                )

                if not lap_splice_des.is_permitted_by_tbdy:
                    overall_status = "FAIL"
                    notes.append(lap_splice_des.message)
                if joint_left_des.bearing_status == "FAIL":
                    overall_status = "FAIL"
                    notes.append(f"Sol Mesnet: {joint_left_des.notes[0]}")
                if joint_right_des.bearing_status == "FAIL":
                    overall_status = "FAIL"
                    notes.append(f"Sağ Mesnet: {joint_right_des.notes[0]}")

                if getattr(el, "sub_segments", None):
                    seg_descs = [f"{s.get('name', 'Segment')} ({s.get('length', 0.0):.2f}m)" for s in el.sub_segments]
                    notes.append(f"Birleşik Kiriş: {' + '.join(seg_descs)}")
                elif el.is_tapered:
                    slope_k = el.get_slope_k(length_m)
                    slope_desc = f"+{slope_k:.4f} (+kx artan)" if slope_k >= 0 else f"{slope_k:.4f} (-kx azalan)"
                    notes.append(f"Tapered: h={el.h_start:.0f}mm -> h={el.h_end:.0f}mm (k={slope_desc})")
                elif el.is_multi_section:
                    notes.append(f"Multi-Section: Left={sec_left.name}, Mid={sec_mid.name}, Right={sec_right.name}")

                if not notes:
                    notes.append("Satisfies TS 500 strength and TBDY 2018 seismic detailing requirements.")

                design_summaries[our_el_id] = MemberDesignSummary(
                    element_id=our_el_id,
                    element_type=el.element_type or "beam",
                    length_m=round(length_m, 2),
                    section=sec_mid if (el.is_multi_section or el.is_tapered) else el.section,
                    concrete=el.concrete,
                    steel=el.steel,
                    N_d=round(N_d, 2),
                    M_span=round(M_span, 2),
                    M_left=round(M_left, 2),
                    M_right=round(M_right, 2),
                    V_max=round(V_max, 2),
                    axial_load_ratio=round(axial_ratio, 3),
                    column_interaction=column_check,
                    max_deflection_mm=round(max_defl_mm, 2),
                    deflection_limit_mm=round(defl_limit_mm, 1),
                    span_design=span_des,
                    left_support_design=left_des,
                    right_support_design=right_des,
                    shear_design=shear_des,
                    lap_splice_design=lap_splice_des,
                    joint_left_design=joint_left_des,
                    joint_right_design=joint_right_des,
                    overall_status=overall_status,
                    governing_notes=notes,
                    is_multi_section=el.is_multi_section,
                    sub_segments=el.sub_segments,
                    section_left=sec_left if el.is_multi_section else None,
                    section_mid=sec_mid if el.is_multi_section else None,
                    section_right=sec_right if el.is_multi_section else None,
                    zone_ratios=el.zone_ratios if el.is_multi_section else (0.2, 0.6, 0.2),
                    is_tapered=el.is_tapered,
                    taper_type=el.taper_type,
                    h_start=el.h_start if el.is_tapered else 0.0,
                    h_end=el.h_end if el.is_tapered else 0.0,
                    h_mid=el.h_mid if el.is_tapered else 0.0,
                    slope_k=el.get_slope_k(length_m) if el.is_tapered else 0.0,
                    taper_alignment=el.taper_alignment,
                )

            # Reactions
            reactions: Dict[int, ReactionResult] = {}
            for our_node_id, ana_node_id in our_to_ana_node.items():
                if ana_node_id in ss.reaction_forces:
                    rf_node = ss.reaction_forces[ana_node_id]
                    reactions[our_node_id] = ReactionResult(
                        node_id=our_node_id,
                        Fx=round(float(getattr(rf_node, "Fx", 0.0)), 2),
                        Fy=round(float(getattr(rf_node, "Fy", 0.0)), 2),
                        Tz=round(float(getattr(rf_node, "Tz", 0.0)), 2)
                    )

            # Modal Analysis per TBDY 2018 (Eigenvalue Problem [K]{phi} = w^2 [M]{phi})
            modal_res = self.solve_modal_analysis()

            return AnalysisResult(
                success=True,
                diagrams=diagrams,
                reactions=reactions,
                design_summaries=design_summaries,
                system_elements=ss,
                active_combination=comb_name,
                combination_name=comb_info.get("name", comb_name),
                modal_result=modal_res
            )

        except Exception as e:
            return AnalysisResult(success=False, error_message=f"Analysis failed: {str(e)}")

    def solve_modal_analysis(self, num_modes: int = 3) -> Optional[ModalResult]:
        """
        Solves 2D Frame Generalized Eigenvalue Problem:
            [K] {phi} = omega^2 [M] {phi}
        and computes:
        1. Natural vibration periods (T1, T2, T3) and frequencies per TBDY 2018.
        2. Mode shapes normalized to unit maximum displacement.
        3. Modal mass participation factors and effective masses (TBDY 2018 Bölüm 4).
        4. TBDY 2018 Response spectrum acceleration SaR(Ti) and modal base shear.
        5. Combined base shear via SRSS and CQC.
        """
        if len(self.model.nodes) < 2 or len(self.model.elements) < 1:
            return None

        # Sort nodes for deterministic ordering
        sorted_nodes = sorted(list(self.model.nodes.values()), key=lambda n: n.id)
        node_to_idx = {n.id: i for i, n in enumerate(sorted_nodes)}
        n_nodes = len(sorted_nodes)
        total_dofs = 3 * n_nodes

        K = np.zeros((total_dofs, total_dofs), dtype=float)
        M = np.zeros((total_dofs, total_dofs), dtype=float)

        g_accel = 9.80665  # m/s^2
        dyn_cfg = getattr(self.model, "dynamic_config", None) or DynamicConfig()
        live_n = getattr(dyn_cfg, "live_load_reduction_n", 0.30)
        use_cracked = getattr(self.model, "use_cracked_sections", False) or getattr(dyn_cfg, "use_cracked_sections", False)

        for el in self.model.elements.values():
            n1 = self.model.nodes[el.node_start_id]
            n2 = self.model.nodes[el.node_end_id]
            dx = n2.x - n1.x
            dy = n2.y - n1.y
            L = math.hypot(dx, dy)
            if L < 1e-4:
                continue
            c, s = dx / L, dy / L

            E_kPa = el.concrete.E_c * 1e3  # kN/m^2
            A_m2 = el.section.area_m2
            Iz_m4 = el.section.Iz_m4

            if use_cracked:
                cracked_factor = 0.35 if el.element_type == "beam" else 0.70
                Iz_m4 *= cracked_factor

            # Local 2D beam stiffness matrix
            k_loc = np.array([
                [E_kPa * A_m2 / L, 0.0, 0.0, -E_kPa * A_m2 / L, 0.0, 0.0],
                [0.0, 12.0 * E_kPa * Iz_m4 / (L**3), 6.0 * E_kPa * Iz_m4 / (L**2), 0.0, -12.0 * E_kPa * Iz_m4 / (L**3), 6.0 * E_kPa * Iz_m4 / (L**2)],
                [0.0, 6.0 * E_kPa * Iz_m4 / (L**2), 4.0 * E_kPa * Iz_m4 / L, 0.0, -6.0 * E_kPa * Iz_m4 / (L**2), 2.0 * E_kPa * Iz_m4 / L],
                [-E_kPa * A_m2 / L, 0.0, 0.0, E_kPa * A_m2 / L, 0.0, 0.0],
                [0.0, -12.0 * E_kPa * Iz_m4 / (L**3), -6.0 * E_kPa * Iz_m4 / (L**2), 0.0, 12.0 * E_kPa * Iz_m4 / (L**3), -6.0 * E_kPa * Iz_m4 / (L**2)],
                [0.0, 6.0 * E_kPa * Iz_m4 / (L**2), 2.0 * E_kPa * Iz_m4 / L, 0.0, -6.0 * E_kPa * Iz_m4 / (L**2), 4.0 * E_kPa * Iz_m4 / L],
            ], dtype=float)

            T = np.zeros((6, 6), dtype=float)
            T[0:2, 0:2] = [[c, s], [-s, c]]
            T[2, 2] = 1.0
            T[3:5, 3:5] = [[c, s], [-s, c]]
            T[5, 5] = 1.0

            k_glob = T.T @ k_loc @ T

            i1 = node_to_idx[n1.id]
            i2 = node_to_idx[n2.id]
            dof_indices = [3 * i1, 3 * i1 + 1, 3 * i1 + 2, 3 * i2, 3 * i2 + 1, 3 * i2 + 2]
            K[np.ix_(dof_indices, dof_indices)] += k_glob

            # 1. Element self-weight mass (ton): rho = 2.5 ton/m^3
            m_self_ton = 2.5 * A_m2 * L
            # 2. Gravity loads along span: G + n*Q
            q_g = sum(abs(dl.q1 if dl.q1 is not None else dl.q) for dl in self.model.distributed_loads if dl.element_id == el.id and dl.load_case in ("G", "Total"))
            q_q = sum(abs(dl.q1 if dl.q1 is not None else dl.q) for dl in self.model.distributed_loads if dl.element_id == el.id and dl.load_case == "Q")
            w_comb = q_g + live_n * q_q
            m_load_ton = (w_comb * L) / g_accel

            m_tot_half = 0.5 * (m_self_ton + m_load_ton)
            # Lumped mass to nodes
            M[3 * i1, 3 * i1] += m_tot_half
            M[3 * i1 + 1, 3 * i1 + 1] += m_tot_half
            M[3 * i1 + 2, 3 * i1 + 2] += max(1e-4, 0.05 * m_tot_half * (L**2))

            M[3 * i2, 3 * i2] += m_tot_half
            M[3 * i2 + 1, 3 * i2 + 1] += m_tot_half
            M[3 * i2 + 2, 3 * i2 + 2] += max(1e-4, 0.05 * m_tot_half * (L**2))

        # Add point loads mass at nodes
        for pl in self.model.point_loads:
            if pl.node_id in node_to_idx:
                idx = node_to_idx[pl.node_id]
                p_g = abs(pl.Fy) if pl.load_case in ("G", "Total") else 0.0
                p_q = abs(pl.Fy) if pl.load_case == "Q" else 0.0
                p_mass = (p_g + live_n * p_q) / g_accel
                M[3 * idx, 3 * idx] += p_mass
                M[3 * idx + 1, 3 * idx + 1] += p_mass

        # Boundary conditions
        restr_dofs = set()
        for supp in self.model.supports.values():
            if supp.node_id not in node_to_idx:
                continue
            idx = node_to_idx[supp.node_id]
            st = supp.support_type
            if st == "fixed":
                restr_dofs.update([3 * idx, 3 * idx + 1, 3 * idx + 2])
            elif st == "pinned":
                restr_dofs.update([3 * idx, 3 * idx + 1])
            elif st == "roller":
                restr_dofs.update([3 * idx + 1])
            elif st == "spring":
                if abs(supp.spring_kx) > 1e-4:
                    K[3 * idx, 3 * idx] += supp.spring_kx
                if abs(supp.spring_ky) > 1e-4:
                    K[3 * idx + 1, 3 * idx + 1] += supp.spring_ky
                if abs(supp.spring_ktz) > 1e-4:
                    K[3 * idx + 2, 3 * idx + 2] += supp.spring_ktz

        free_dofs = [d for d in range(total_dofs) if d not in restr_dofs]
        if len(free_dofs) < 1:
            return None

        # Solve generalized eigenvalue problem
        try:
            from scipy.linalg import eigh
            eigenvalues, eigenvectors = eigh(K[np.ix_(free_dofs, free_dofs)], M[np.ix_(free_dofs, free_dofs)])
        except Exception:
            return None

        # Filter positive frequencies
        valid_indices = [i for i, val in enumerate(eigenvalues) if val > 1e-4]
        if not valid_indices:
            return None

        # Total building mass in X direction
        total_mass_ton = float(np.sum([M[3 * i, 3 * i] for i in range(n_nodes)]))
        if total_mass_ton < 1e-4:
            total_mass_ton = 1.0

        r_x = np.zeros(total_dofs, dtype=float)
        for i in range(n_nodes):
            r_x[3 * i] = 1.0

        modes_list = []
        actual_num_modes = min(num_modes, len(valid_indices))
        running_cum_mass = 0.0

        for m_rank in range(actual_num_modes):
            v_idx = valid_indices[m_rank]
            val = eigenvalues[v_idx]
            omega = math.sqrt(max(1e-4, float(val)))
            f_hz = omega / (2.0 * math.pi)
            T_s = (2.0 * math.pi) / omega

            # Reconstruct full eigenvector
            phi_full = np.zeros(total_dofs, dtype=float)
            for local_i, free_d in enumerate(free_dofs):
                phi_full[free_d] = eigenvectors[local_i, v_idx]

            # Normalize by max absolute displacement
            max_disp = float(np.max(np.abs(phi_full)))
            if max_disp > 1e-6:
                phi_norm = phi_full / max_disp
            else:
                phi_norm = phi_full

            # Modal participation & effective mass
            gen_mass = float(phi_norm.T @ M @ phi_norm)
            L_x = float(phi_norm.T @ M @ r_x)
            M_eff_x = (L_x ** 2) / max(1e-6, gen_mass) if gen_mass > 1e-6 else 0.0
            part_pct = (M_eff_x / total_mass_ton) * 100.0
            running_cum_mass += part_pct

            # Spectral acceleration per TBDY 2018 SaR(T)
            sa_r_g = dyn_cfg.SaR(T_s)
            modal_base_shear = M_eff_x * (sa_r_g * g_accel)  # kN

            # Node displacement dictionary: node_id -> (ux, uy, rz)
            node_disps = {}
            for nid, idx in node_to_idx.items():
                node_disps[nid] = (
                    float(phi_norm[3 * idx]),
                    float(phi_norm[3 * idx + 1]),
                    float(phi_norm[3 * idx + 2])
                )

            modes_list.append(ModeShape(
                mode_index=m_rank + 1,
                period_s=round(T_s, 4),
                frequency_hz=round(f_hz, 3),
                omega_rad_s=round(omega, 3),
                effective_mass_x_ton=round(M_eff_x, 2),
                mass_participation_x_pct=round(part_pct, 2),
                displacements=node_disps,
                spectral_accel_g=round(sa_r_g, 4),
                modal_base_shear_kN=round(modal_base_shear, 2),
                cumulative_mass_pct=round(running_cum_mass, 2)
            ))

        # Base shear combination: SRSS & CQC
        v_srss = math.sqrt(sum(m.modal_base_shear_kN ** 2 for m in modes_list))

        # CQC with 5% damping
        xi = 0.05
        n_m = len(modes_list)
        v_cqc_sq = 0.0
        for i in range(n_m):
            for j in range(n_m):
                w_i = modes_list[i].omega_rad_s
                w_j = modes_list[j].omega_rad_s
                r = w_j / max(1e-4, w_i)
                rho_ij = (8.0 * (xi**2) * (1.0 + r) * (r**1.5)) / (
                    ((1.0 - r**2)**2) + 4.0 * (xi**2) * r * ((1.0 + r)**2)
                )
                v_cqc_sq += modes_list[i].modal_base_shear_kN * rho_ij * modes_list[j].modal_base_shear_kN
        v_cqc = math.sqrt(max(0.0, v_cqc_sq))

        return ModalResult(
            modes=modes_list,
            total_mass_ton=round(total_mass_ton, 2),
            base_shear_CQC_kN=round(v_cqc, 2),
            base_shear_SRSS_kN=round(v_srss, 2),
            cracked_stiffness_used=use_cracked
        )


# Provide FrameAnalyzer as an alias to StructuralAnalyzer for backward compatibility
FrameAnalyzer = StructuralAnalyzer

