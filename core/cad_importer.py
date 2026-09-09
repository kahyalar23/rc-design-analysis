"""
CAD / DXF Importer using ezdxf.
Parses lines and polylines, snaps vertices into structural nodes,
auto-classifies beams and columns, and sets ground supports.
"""

from __future__ import annotations
import math
from typing import Tuple, List, Optional
import ezdxf

from .frame_model import StructuralModel, CrossSection, Node
from .materials import get_concrete, get_steel


class DxfFrameImporter:
    """
    Imports 2D structural frames from AutoCAD DXF files.
    """

    @staticmethod
    def import_dxf(
        filepath: str,
        snap_tolerance_m: float = 0.05,
        default_beam_section: Optional[CrossSection] = None,
        default_column_section: Optional[CrossSection] = None,
        auto_support_ground: bool = True
    ) -> Tuple[StructuralModel, int, int]:
        """
        Reads DXF file, extracts frame lines, and populates a StructuralModel.
        Returns (model, imported_nodes_count, imported_members_count).
        """
        doc = ezdxf.readfile(filepath)
        msp = doc.modelspace()

        model = StructuralModel()
        beam_sec = default_beam_section or CrossSection(name="K30/60", b=300.0, h=600.0)
        col_sec = default_column_section or CrossSection(name="S40/50", b=400.0, h=500.0)

        raw_segments: List[Tuple[Tuple[float, float], Tuple[float, float]]] = []

        # 1. Extract LINE entities
        for line in msp.query("LINE"):
            p1 = (float(line.dxf.start.x), float(line.dxf.start.y))
            p2 = (float(line.dxf.end.x), float(line.dxf.end.y))
            if math.hypot(p1[0] - p2[0], p1[1] - p2[1]) > snap_tolerance_m:
                raw_segments.append((p1, p2))

        # 2. Extract LWPOLYLINE entities
        for poly in msp.query("LWPOLYLINE"):
            pts = [(float(p[0]), float(p[1])) for p in poly.get_points()]
            for i in range(len(pts) - 1):
                p1, p2 = pts[i], pts[i + 1]
                if math.hypot(p1[0] - p2[0], p1[1] - p2[1]) > snap_tolerance_m:
                    raw_segments.append((p1, p2))

        if not raw_segments:
            raise ValueError("No valid LINE or LWPOLYLINE entities found in DXF file.")

        # Determine unit scale (if coordinates are in millimeters vs meters)
        # Check max coordinate span
        all_x = [p[0] for seg in raw_segments for p in seg]
        all_y = [p[1] for seg in raw_segments for p in seg]
        span_x = max(all_x) - min(all_x)
        span_y = max(all_y) - min(all_y)
        scale = 1.0
        # If coordinates are in mm (e.g. span > 200), convert to meters
        if max(span_x, span_y) > 50.0:
            scale = 0.001

        # Add elements and snapped nodes to model
        for (x1, y1), (x2, y2) in raw_segments:
            x1_m, y1_m = x1 * scale, y1 * scale
            x2_m, y2_m = x2 * scale, y2 * scale

            n1 = model.add_node(x1_m, y1_m, snap_tolerance=snap_tolerance_m)
            n2 = model.add_node(x2_m, y2_m, snap_tolerance=snap_tolerance_m)

            if n1.id != n2.id:
                # Check if duplicate element already exists
                exists = False
                for existing_el in model.elements.values():
                    if {existing_el.node_start_id, existing_el.node_end_id} == {n1.id, n2.id}:
                        exists = True
                        break
                if not exists:
                    # Auto classify beam vs column
                    dx = abs(n2.x - n1.x)
                    dy = abs(n2.y - n1.y)
                    is_col = (dy > dx)
                    sec = col_sec if is_col else beam_sec
                    model.add_element(
                        node_start_id=n1.id,
                        node_end_id=n2.id,
                        section=sec,
                        element_type="column" if is_col else "beam"
                    )

        # Auto assign ground fixed supports if requested
        if auto_support_ground and model.nodes:
            min_y = min(n.y for n in model.nodes.values())
            for n in model.nodes.values():
                if abs(n.y - min_y) <= snap_tolerance_m * 2.0:
                    model.set_support(n.id, support_type="fixed")

        return model, len(model.nodes), len(model.elements)
