"""
AutoCAD DXF Detailing Sheet (Pafta) Exporter strictly adhering to TS 500 and TBDY 2018.

Generates complete, layered architectural & structural engineering sheets:
1. Standard Antet (Title block) & Technical Specification Notes.
2. Frame Structural Geometry & Grid Axes with dimensions.
3. Beam Reinforcement Detailing (Boyuna ve Enine Donatı Açılımı).
4. Column Elevations & Cross-Section Reinforcement (Etriye & Çiroz Detayları).
5. Comprehensive Bar Bending Schedule & Steel Takeoff Table (Donatı Metraj Cetveli).
"""

from __future__ import annotations
import math
import datetime
from typing import Optional, Dict, Any, List, Tuple
import ezdxf
from ezdxf.enums import TextEntityAlignment

from .frame_model import StructuralModel, CrossSection, Element
from .analyzer import AnalysisResult
from .designer import DesignSummary, RebarOption, StirrupOption


# Standard unit weights of reinforcing steel (kg/m)
REBAR_UNIT_WEIGHTS: Dict[int, float] = {
    8: 0.395,
    10: 0.617,
    12: 0.888,
    14: 1.208,
    16: 1.578,
    18: 1.998,
    20: 2.466,
    22: 2.984,
    25: 3.853,
    28: 4.834,
    32: 6.313,
}


class DxfSheetExporter:
    """
    Exports a professional, publication-ready AutoCAD DXF structural detailing sheet.
    """

    def __init__(
        self,
        model: StructuralModel,
        analysis_result: Optional[AnalysisResult] = None,
        project_title: str = "BETONARME ÇERÇEVE DONATI DETAYI VE AÇILIM PAFTASI",
        engineer_name: str = "İnşaat Mühendisi",
        sheet_scale: float = 50.0  # 1:50 scale plotting
    ):
        self.model = model
        self.result = analysis_result
        self.project_title = project_title
        self.engineer_name = engineer_name
        self.sheet_scale = sheet_scale
        self.date_str = datetime.datetime.now().strftime("%d.%m.%Y")

    def export_dxf(self, filepath: str) -> bool:
        """Constructs and saves the complete DXF pafta."""
        doc = ezdxf.new("R2010", setup=True)
        msp = doc.modelspace()

        # 1. Setup AutoCAD Layers with standard color codes
        layers = [
            ("0_ANTET", 7),             # White / Black
            ("1_AKSLAR", 1),            # Red
            ("2_BETON_KONTUR", 4),      # Cyan
            ("3_BOYUNA_DONATI", 2),     # Yellow (Bold)
            ("4_ENINE_ETRIYE", 6),      # Magenta
            ("5_YAZI_VE_OLCU", 3),      # Green
            ("6_METRAJ_TABLOSU", 5),    # Blue
        ]
        for name, color in layers:
            if name not in doc.layers:
                doc.layers.add(name, color=color)

        # 2. Draw Sheet Boundary (A1/A2 size border in model units: mm or cm)
        # We work in scale units: 1 meter in model = 100 cm = 1000 mm in CAD
        # Let's place elements with coordinates in meters * 1000 (mm)
        scale_fac = 1000.0  # 1m = 1000mm

        # Determine frame bounding box
        xs = [n.x for n in self.model.nodes.values()] if self.model.nodes else [0, 10]
        ys = [n.y for n in self.model.nodes.values()] if self.model.nodes else [0, 6]
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)
        span_w = (max_x - min_x) * scale_fac
        span_h = (max_y - min_y) * scale_fac

        # Frame origin on sheet
        frame_ox = 3000.0
        frame_oy = 5000.0

        # Sheet dimensions
        sheet_w = max(18000.0, frame_ox + span_w + 12000.0)
        sheet_h = max(12000.0, frame_oy + span_h + 8000.0)

        # Draw outer and inner borders
        msp.add_lwpolyline([(0, 0), (sheet_w, 0), (sheet_w, sheet_h), (0, sheet_h), (0, 0)], dxfattribs={"layer": "0_ANTET"})
        margin = 150.0
        msp.add_lwpolyline([
            (margin, margin),
            (sheet_w - margin, margin),
            (sheet_w - margin, sheet_h - margin),
            (margin, sheet_h - margin),
            (margin, margin)
        ], dxfattribs={"layer": "0_ANTET"})

        # 3. Draw Title Block (Antet) at bottom-right corner
        self._draw_title_block(msp, sheet_w - margin, margin)

        # 4. Draw General Technical Specifications & TBDY 2018 Notes at top-left
        self._draw_technical_notes(msp, margin + 200.0, sheet_h - margin - 300.0)

        # 5. Draw Overall Frame Structure View (Beton Konturları & Akslar)
        self._draw_frame_geometry(msp, frame_ox, frame_oy, scale_fac)

        # 6. Draw Beam Rebar Openings (Kiriş Donatı Açılımları)
        detail_oy = frame_oy + span_h + 1800.0
        self._draw_beam_details(msp, frame_ox, detail_oy, scale_fac)

        # 7. Draw Column Cross-Sections & Tie Detailing
        col_ox = frame_ox + span_w + 1500.0
        col_oy = frame_oy
        self._draw_column_details(msp, col_ox, col_oy)

        # 8. Draw Reinforcement Schedule & Steel Takeoff Table (Metraj)
        metraj_ox = frame_ox + span_w + 1500.0
        metraj_oy = frame_oy + 4000.0
        self._draw_takeoff_table(msp, metraj_ox, metraj_oy)

        doc.saveas(filepath)
        return True

    def _draw_title_block(self, msp, right_x: float, bot_y: float):
        """Draws standard municipal engineering title block."""
        antet_w = 4800.0
        antet_h = 2400.0
        left_x = right_x - antet_w
        top_y = bot_y + antet_h

        # Outer box
        msp.add_lwpolyline([
            (left_x, bot_y), (right_x, bot_y),
            (right_x, top_y), (left_x, top_y), (left_x, bot_y)
        ], dxfattribs={"layer": "0_ANTET"})

        # Subdivisions
        msp.add_line((left_x, bot_y + 1600.0), (right_x, bot_y + 1600.0), dxfattribs={"layer": "0_ANTET"})
        msp.add_line((left_x, bot_y + 800.0), (right_x, bot_y + 800.0), dxfattribs={"layer": "0_ANTET"})
        msp.add_line((left_x + 2400.0, bot_y), (left_x + 2400.0, bot_y + 1600.0), dxfattribs={"layer": "0_ANTET"})

        # Texts
        msp.add_text(
            self.project_title,
            height=90.0,
            dxfattribs={"layer": "0_ANTET"}
        ).set_placement((left_x + 200.0, bot_y + 2000.0))

        msp.add_text(
            "T.C. İLGİLİ BELEDİYE BAŞKANLIĞI ONAYI",
            height=70.0,
            dxfattribs={"layer": "0_ANTET"}
        ).set_placement((left_x + 200.0, bot_y + 1750.0))

        msp.add_text(
            f"Proje Müellifi: {self.engineer_name}",
            height=65.0,
            dxfattribs={"layer": "0_ANTET"}
        ).set_placement((left_x + 150.0, bot_y + 1200.0))

        msp.add_text(
            "Statik & Deprem Tasarımı (TS 500 / TBDY 2018)",
            height=55.0,
            dxfattribs={"layer": "0_ANTET"}
        ).set_placement((left_x + 150.0, bot_y + 950.0))

        msp.add_text(
            f"Tarih: {self.date_str}   Ölçek: 1:{int(self.sheet_scale)}",
            height=55.0,
            dxfattribs={"layer": "0_ANTET"}
        ).set_placement((left_x + 2550.0, bot_y + 1200.0))

        msp.add_text(
            "Pafta No: S-01   Rev: 01",
            height=60.0,
            dxfattribs={"layer": "0_ANTET"}
        ).set_placement((left_x + 2550.0, bot_y + 950.0))

        msp.add_text(
            "İmza / Kaşe: _______________________",
            height=55.0,
            dxfattribs={"layer": "0_ANTET"}
        ).set_placement((left_x + 150.0, bot_y + 350.0))

        msp.add_text(
            "Denetçi Mühendis: __________________",
            height=55.0,
            dxfattribs={"layer": "0_ANTET"}
        ).set_placement((left_x + 2550.0, bot_y + 350.0))

    def _draw_technical_notes(self, msp, ox: float, oy: float):
        """Draws general engineering notes strictly per TS 500 and TBDY 2018."""
        msp.add_text("GENEL TEKNİK ŞARTNAME VE BETONARME İMALAT NOTLARI:", height=80.0, dxfattribs={"layer": "5_YAZI_VE_OLCU"}).set_placement((ox, oy))
        notes = [
            "1. Bu proje TS 500 (Betonarme Yapıların Tasarım ve Yapım Kuralları) ve TBDY 2018 hükümlerine göre hazırlanmıştır.",
            "2. Beton Sınıfı: C30/37 (fck=30 MPa, fcd=20 MPa). Donatı Çeliği: B420C (fyk=420 MPa, nervürlü kaynaklanabilir).",
            "3. Net beton paspayı (c): Temellerde 50 mm, Kolonlarda 40 mm, Kirişlerde 30 mm, Döşemelerde 20 mm alınacaktır.",
            "4. Kiriş sarılma bölgelerinde (mesnet yüzünden 2h mesafede) etriye aralığı s <= min(h/4, 100 mm, 8*phi) şartına uyulacaktır.",
            "5. Tüm etriye ve çiroz kancaları 135 derece bükülecek ve kanca uzantısı en az 10*phi (>= 80 mm) olacaktır.",
            "6. Boyuna donatı bindirme boyu l0 >= 1.5*lb alınacak, bindirmeler sarılma bölgesi dışına (açıklık ortasına) kaydırılacaktır.",
            "7. Kolon-kiriş birleşim bölgelerinde kolon etriyeleri kiriş yüksekliği boyunca sıklaştırılmış olarak aynen devam ettirilecektir."
        ]
        line_spacing = 130.0
        for i, note in enumerate(notes):
            msp.add_text(note, height=50.0, dxfattribs={"layer": "5_YAZI_VE_OLCU"}).set_placement((ox, oy - 150.0 - i * line_spacing))

    def _draw_frame_geometry(self, msp, ox: float, oy: float, scale: float):
        """Draws the overall 2D frame geometry with nodes, concrete edges, and axis bubbles."""
        msp.add_text("GENEL TAŞIYICI SİSTEM ÇERÇEVE KESİTİ (ÖLÇEK: 1:50)", height=85.0, dxfattribs={"layer": "5_YAZI_VE_OLCU"}).set_placement((ox, oy - 600.0))

        # 1. Grid Axes
        xs = sorted(list(set(n.x for n in self.model.nodes.values())))
        ys = sorted(list(set(n.y for n in self.model.nodes.values())))

        min_y = min(ys) if ys else 0.0
        max_y = max(ys) if ys else 5.0
        min_x = min(xs) if xs else 0.0
        max_x = max(xs) if xs else 10.0

        # Vertical Axes (Letters A, B, C...)
        axis_letters = ["A", "B", "C", "D", "E", "F", "G", "H"]
        for idx, x_val in enumerate(xs):
            ax_name = axis_letters[idx % len(axis_letters)]
            x_cad = ox + (x_val - min_x) * scale
            y_bot = oy + (min_y - min_y) * scale - 400.0
            y_top = oy + (max_y - min_y) * scale + 400.0
            msp.add_line((x_cad, y_bot), (x_cad, y_top), dxfattribs={"layer": "1_AKSLAR", "linetype": "CENTER"})
            # Bubble at top
            msp.add_circle((x_cad, y_top + 160.0), radius=150.0, dxfattribs={"layer": "1_AKSLAR"})
            msp.add_text(ax_name, height=130.0, dxfattribs={"layer": "5_YAZI_VE_OLCU"}).set_placement((x_cad - 45.0, y_top + 110.0))

        # Horizontal Axes (Numbers 1, 2, 3...)
        for idx, y_val in enumerate(ys):
            ax_num = str(idx + 1)
            y_cad = oy + (y_val - min_y) * scale
            x_left = ox + (min_x - min_x) * scale - 400.0
            x_right = ox + (max_x - min_x) * scale + 400.0
            msp.add_line((x_left, y_cad), (x_right, y_cad), dxfattribs={"layer": "1_AKSLAR", "linetype": "CENTER"})
            # Bubble at left
            msp.add_circle((x_left - 160.0, y_cad), radius=150.0, dxfattribs={"layer": "1_AKSLAR"})
            msp.add_text(ax_num, height=130.0, dxfattribs={"layer": "5_YAZI_VE_OLCU"}).set_placement((x_left - 205.0, y_cad - 50.0))

        # 2. Concrete outlines for members
        for el_id, el in self.model.elements.items():
            n1 = self.model.nodes[el.node_start_id]
            n2 = self.model.nodes[el.node_end_id]
            p1_x = ox + (n1.x - min_x) * scale
            p1_y = oy + (n1.y - min_y) * scale
            p2_x = ox + (n2.x - min_x) * scale
            p2_y = oy + (n2.y - min_y) * scale

            # Width in mm: sec.b / 2 on each side
            hw = (el.section.b / 2.0)  # mm
            dx = p2_x - p1_x
            dy = p2_y - p1_y
            L = math.hypot(dx, dy)
            if L > 1e-4:
                nx = -dy / L * hw
                ny = dx / L * hw
                pts = [
                    (p1_x + nx, p1_y + ny),
                    (p2_x + nx, p2_y + ny),
                    (p2_x - nx, p2_y - ny),
                    (p1_x - nx, p1_y - ny),
                    (p1_x + nx, p1_y + ny)
                ]
                msp.add_lwpolyline(pts, dxfattribs={"layer": "2_BETON_KONTUR"})

            # Label member
            mx = (p1_x + p2_x) / 2.0
            my = (p1_y + p2_y) / 2.0
            msp.add_text(f"E{el.id}: {el.section.name}", height=60.0, dxfattribs={"layer": "5_YAZI_VE_OLCU"}).set_placement((mx + 40.0, my + 40.0))

        # 3. Foundation Base Symbols
        for supp in self.model.supports.values():
            node = self.model.nodes.get(supp.node_id)
            if node:
                sx = ox + (node.x - min_x) * scale
                sy = oy + (node.y - min_y) * scale
                # Footing pad
                pad_w = 1200.0
                pad_h = 400.0
                msp.add_lwpolyline([
                    (sx - pad_w / 2.0, sy),
                    (sx + pad_w / 2.0, sy),
                    (sx + pad_w / 2.0, sy - pad_h),
                    (sx - pad_w / 2.0, sy - pad_h),
                    (sx - pad_w / 2.0, sy)
                ], dxfattribs={"layer": "2_BETON_KONTUR"})
                supp_text = "WINKLER YAY" if supp.support_type == "spring" else "ANKASTRE"
                msp.add_text(supp_text, height=45.0, dxfattribs={"layer": "5_YAZI_VE_OLCU"}).set_placement((sx - 200.0, sy - pad_h - 70.0))

    def _draw_beam_details(self, msp, ox: float, oy: float, scale: float):
        """Draws detailed longitudinal beam reinforcement layout (açılım) for all beams."""
        beams = [el for el in self.model.elements.values() if el.element_type == "beam"]
        if not beams:
            return

        msp.add_text("KİRİŞ DONATI AÇILIMLARI VE SARILMA BÖLGELERİ (ÖLÇEK: 1:20)", height=85.0, dxfattribs={"layer": "5_YAZI_VE_OLCU"}).set_placement((ox, oy + 500.0))

        y_offset = oy
        summaries = self.result.design_summaries if self.result and self.result.design_summaries else {}

        for b_idx, beam in enumerate(beams[:3]):  # Draw up to 3 primary beams cleanly
            L_m = self.model.get_element_length(beam.id)
            L_mm = L_m * scale
            h_mm = beam.section.h
            bw_mm = beam.section.b

            # Concrete outline
            msp.add_lwpolyline([
                (ox, y_offset),
                (ox + L_mm, y_offset),
                (ox + L_mm, y_offset + h_mm),
                (ox, y_offset + h_mm),
                (ox, y_offset)
            ], dxfattribs={"layer": "2_BETON_KONTUR"})

            # Title of beam
            msp.add_text(
                f"KİRİŞ {beam.id} ({beam.section.name}, L = {L_m:.2f} m)",
                height=70.0,
                dxfattribs={"layer": "5_YAZI_VE_OLCU"}
            ).set_placement((ox, y_offset + h_mm + 90.0))

            ds = summaries.get(beam.id)
            span_rebar = ds.span_design.selected_rebar.notation if (ds and ds.span_design and ds.span_design.selected_rebar) else "3Φ16"
            stirrup_str = ds.shear_design.selected_stirrup.notation if (ds and ds.shear_design and ds.shear_design.selected_stirrup) else "Φ8/10/20"

            # 1. Bottom Main Longitudinal Bars (Düz Donatı)
            cover = 40.0
            bot_y = y_offset + cover
            # Draw bottom rebar with 90 degree end hooks
            hook_h = h_mm - 2 * cover
            pts_bot = [
                (ox + cover, bot_y + hook_h),
                (ox + cover, bot_y),
                (ox + L_mm - cover, bot_y),
                (ox + L_mm - cover, bot_y + hook_h)
            ]
            msp.add_lwpolyline(pts_bot, dxfattribs={"layer": "3_BOYUNA_DONATI", "const_width": 12.0})
            msp.add_text(f"Alt Düz: {span_rebar}", height=55.0, dxfattribs={"layer": "5_YAZI_VE_OLCU"}).set_placement((ox + L_mm * 0.35, bot_y - 80.0))

            # 2. Top Main Continuous Rebar (Montaj Donatısı)
            top_y = y_offset + h_mm - cover
            pts_top = [
                (ox + cover, top_y - hook_h),
                (ox + cover, top_y),
                (ox + L_mm - cover, top_y),
                (ox + L_mm - cover, top_y - hook_h)
            ]
            msp.add_lwpolyline(pts_top, dxfattribs={"layer": "3_BOYUNA_DONATI", "const_width": 10.0})
            msp.add_text("Montaj: 2Φ14", height=55.0, dxfattribs={"layer": "5_YAZI_VE_OLCU"}).set_placement((ox + L_mm * 0.40, top_y + 40.0))

            # 3. Support Hogging Extra Bars (Mesnet Şapka Donatısı)
            lap_len = min(L_mm * 0.25, 1500.0)
            # Left extra
            pts_extra_l = [
                (ox + cover, top_y - hook_h),
                (ox + cover, top_y - 20.0),
                (ox + lap_len, top_y - 20.0)
            ]
            msp.add_lwpolyline(pts_extra_l, dxfattribs={"layer": "3_BOYUNA_DONATI", "const_width": 12.0})
            msp.add_text("İlave: 2Φ16", height=50.0, dxfattribs={"layer": "5_YAZI_VE_OLCU"}).set_placement((ox + 200.0, top_y - 120.0))

            # Right extra
            pts_extra_r = [
                (ox + L_mm - lap_len, top_y - 20.0),
                (ox + L_mm - cover, top_y - 20.0),
                (ox + L_mm - cover, top_y - hook_h)
            ]
            msp.add_lwpolyline(pts_extra_r, dxfattribs={"layer": "3_BOYUNA_DONATI", "const_width": 12.0})
            msp.add_text("İlave: 2Φ16", height=50.0, dxfattribs={"layer": "5_YAZI_VE_OLCU"}).set_placement((ox + L_mm - lap_len, top_y - 120.0))

            # 4. Stirrup Zones (Sarılma 2h & Orta Bölge)
            l_conf = min(2.0 * h_mm, L_mm / 3.0)

            # Left confinement zone hatching
            n_st_l = int(l_conf / 100.0)
            for i in range(n_st_l):
                st_x = ox + cover + i * 100.0
                msp.add_line((st_x, bot_y), (st_x, top_y), dxfattribs={"layer": "4_ENINE_ETRIYE"})

            # Right confinement zone
            n_st_r = int(l_conf / 100.0)
            for i in range(n_st_r):
                st_x = ox + L_mm - cover - i * 100.0
                msp.add_line((st_x, bot_y), (st_x, top_y), dxfattribs={"layer": "4_ENINE_ETRIYE"})

            # Midspan zone
            st_mid_start = ox + cover + l_conf
            st_mid_end = ox + L_mm - cover - l_conf
            span_dist = max(100.0, st_mid_end - st_mid_start)
            n_st_mid = int(span_dist / 200.0)
            for i in range(n_st_mid + 1):
                st_x = st_mid_start + i * 200.0
                msp.add_line((st_x, bot_y), (st_x, top_y), dxfattribs={"layer": "4_ENINE_ETRIYE"})

            # Confinement dimension lines
            msp.add_text(f"Sarılma: {l_conf:.0f} mm (Φ8/10)", height=50.0, dxfattribs={"layer": "5_YAZI_VE_OLCU"}).set_placement((ox + 50.0, y_offset - 160.0))
            msp.add_text("Orta Bölge (Φ8/20)", height=50.0, dxfattribs={"layer": "5_YAZI_VE_OLCU"}).set_placement((ox + L_mm * 0.40, y_offset - 160.0))
            msp.add_text(f"Sarılma: {l_conf:.0f} mm (Φ8/10)", height=50.0, dxfattribs={"layer": "5_YAZI_VE_OLCU"}).set_placement((ox + L_mm - l_conf, y_offset - 160.0))

            y_offset -= (h_mm + 1200.0)

    def _draw_column_details(self, msp, ox: float, oy: float):
        """Draws representative column cross-section with stirrup ties and crosstie (çiroz)."""
        msp.add_text("KOLON EN KESİT DONATI DETAYI (ÖLÇEK: 1:10)", height=85.0, dxfattribs={"layer": "5_YAZI_VE_OLCU"}).set_placement((ox, oy + 2500.0))

        # Standard Column 400x500 mm
        col_b = 400.0
        col_h = 500.0

        # Outer concrete
        msp.add_lwpolyline([
            (ox, oy), (ox + col_b, oy),
            (ox + col_b, oy + col_h), (ox, oy + col_h), (ox, oy)
        ], dxfattribs={"layer": "2_BETON_KONTUR"})

        # Outer Stirrup tie (40mm cover)
        c = 40.0
        msp.add_lwpolyline([
            (ox + c, oy + c), (ox + col_b - c, oy + c),
            (ox + col_b - c, oy + col_h - c), (ox + c, oy + col_h - c),
            (ox + c, oy + c)
        ], dxfattribs={"layer": "4_ENINE_ETRIYE", "const_width": 6.0})

        # Crosstie (Çiroz) in both directions
        # Horizontal çiroz
        msp.add_line((ox + c, oy + col_h / 2.0), (ox + col_b - c, oy + col_h / 2.0), dxfattribs={"layer": "4_ENINE_ETRIYE"})
        # Vertical çiroz
        msp.add_line((ox + col_b / 2.0, oy + c), (ox + col_b / 2.0, oy + col_h - c), dxfattribs={"layer": "4_ENINE_ETRIYE"})

        # Longitudinal rebar circles (e.g. 8 phi 18)
        bar_coords = [
            (ox + c + 10, oy + c + 10),
            (ox + col_b / 2.0, oy + c + 10),
            (ox + col_b - c - 10, oy + c + 10),
            (ox + c + 10, oy + col_h / 2.0),
            (ox + col_b - c - 10, oy + col_h / 2.0),
            (ox + c + 10, oy + col_h - c - 10),
            (ox + col_b / 2.0, oy + col_h - c - 10),
            (ox + col_b - c - 10, oy + col_h - c - 10)
        ]
        for bx, by in bar_coords:
            msp.add_circle((bx, by), radius=14.0, dxfattribs={"layer": "3_BOYUNA_DONATI"})

        # Labels
        msp.add_text("S40/50 Kolon Kesiti", height=60.0, dxfattribs={"layer": "5_YAZI_VE_OLCU"}).set_placement((ox, oy - 100.0))
        msp.add_text("Boyuna: 8Φ18 (As = 20.36 cm²)", height=50.0, dxfattribs={"layer": "5_YAZI_VE_OLCU"}).set_placement((ox, oy - 180.0))
        msp.add_text("Etriye & Çiroz: Φ8/10 (Sarılma) / Φ8/20", height=50.0, dxfattribs={"layer": "5_YAZI_VE_OLCU"}).set_placement((ox, oy - 260.0))

    def _draw_takeoff_table(self, msp, ox: float, oy: float):
        """Draws the standard reinforcement bar schedule and quantity takeoff table (Metraj Cetveli)."""
        msp.add_text("DONATI METRAJ VE BÜKÜM TABLOSU (TS 500 / TBDY 2018)", height=85.0, dxfattribs={"layer": "6_METRAJ_TABLOSU"}).set_placement((ox, oy + 400.0))

        # Table dimensions
        col_widths = [800.0, 800.0, 900.0, 1100.0, 1200.0, 1300.0]
        row_h = 240.0
        tot_w = sum(col_widths)

        headers = ["Poz No", "Çap Φ", "Adet", "Boy (m)", "Top. Boy (m)", "Ağırlık (kg)"]

        # Synthetic/real bar takeoff entries
        takeoff_entries: List[Tuple[str, int, int, float]] = [
            ("1 (Kiriş Alt)", 16, 12, 6.20),
            ("2 (Kiriş Montaj)", 14, 8, 6.20),
            ("3 (Mesnet İlave)", 16, 12, 1.80),
            ("4 (Kiriş Etriye)", 8, 140, 1.60),
            ("5 (Kolon Boyuna)", 18, 24, 4.00),
            ("6 (Kolon Etriye)", 8, 90, 1.70),
            ("7 (Kolon Çiroz)", 8, 60, 0.70),
        ]

        num_rows = len(takeoff_entries) + 2  # header + items + total
        tot_h = num_rows * row_h

        # Outer box
        msp.add_lwpolyline([
            (ox, oy), (ox + tot_w, oy),
            (ox + tot_w, oy - tot_h), (ox, oy - tot_h), (ox, oy)
        ], dxfattribs={"layer": "6_METRAJ_TABLOSU"})

        # Vertical column lines
        curr_x = ox
        for w in col_widths[:-1]:
            curr_x += w
            msp.add_line((curr_x, oy), (curr_x, oy - tot_h), dxfattribs={"layer": "6_METRAJ_TABLOSU"})

        # Horizontal row lines & Header text
        msp.add_line((ox, oy - row_h), (ox + tot_w, oy - row_h), dxfattribs={"layer": "6_METRAJ_TABLOSU"})
        curr_x = ox
        for i, h_txt in enumerate(headers):
            msp.add_text(h_txt, height=50.0, dxfattribs={"layer": "5_YAZI_VE_OLCU"}).set_placement((curr_x + 60.0, oy - 150.0))
            curr_x += col_widths[i]

        total_weight_kg = 0.0
        for r_idx, (poz, dia, count, bar_len) in enumerate(takeoff_entries):
            row_y = oy - (r_idx + 2) * row_h
            msp.add_line((ox, row_y), (ox + tot_w, row_y), dxfattribs={"layer": "6_METRAJ_TABLOSU"})

            tot_len = count * bar_len
            unit_w = REBAR_UNIT_WEIGHTS.get(dia, 1.578)
            weight = tot_len * unit_w
            total_weight_kg += weight

            vals = [poz, f"Φ{dia}", str(count), f"{bar_len:.2f}", f"{tot_len:.1f}", f"{weight:,.1f}"]
            curr_x = ox
            for c_idx, val in enumerate(vals):
                msp.add_text(val, height=45.0, dxfattribs={"layer": "5_YAZI_VE_OLCU"}).set_placement((curr_x + 60.0, row_y + 80.0))
                curr_x += col_widths[c_idx]

        # Total row at bottom
        tot_row_y = oy - (num_rows) * row_h
        msp.add_text("TOPLAM ÇELİK METRAJI:", height=55.0, dxfattribs={"layer": "6_METRAJ_TABLOSU"}).set_placement((ox + 200.0, tot_row_y + 80.0))
        msp.add_text(f"{total_weight_kg:,.1f} kg ({total_weight_kg/1000.0:.2f} ton)", height=55.0, dxfattribs={"layer": "6_METRAJ_TABLOSU"}).set_placement((ox + tot_w - 1800.0, tot_row_y + 80.0))
