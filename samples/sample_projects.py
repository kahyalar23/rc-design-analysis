"""
Sample Structural Frame Models and DXF generator for rapid testing.
"""

import ezdxf
from core.frame_model import StructuralModel, CrossSection
from core.materials import get_concrete, get_steel


def create_portal_frame() -> StructuralModel:
    """
    Standard single-bay RC portal frame:
    Bay span: 6.0 m, Story height: 3.5 m.
    Columns: 350x500 mm (C30/37, B420C)
    Beam: 300x600 mm (C30/37, B420C)
    Loads: Distributed load q = -28.0 kN/m on beam, Lateral wind/seismic Fx = 20.0 kN at joint 2.
    Fixed supports at ground.
    """
    model = StructuralModel()
    # Nodes:
    # 1: (0, 0) Ground Left
    # 2: (0, 3.5) Top Left
    # 3: (6.0, 3.5) Top Right
    # 4: (6.0, 0) Ground Right
    n1 = model.add_node(0.0, 0.0, node_id=1)
    n2 = model.add_node(0.0, 3.5, node_id=2)
    n3 = model.add_node(6.0, 3.5, node_id=3)
    n4 = model.add_node(6.0, 0.0, node_id=4)

    # Supports:
    model.set_support(n1.id, "fixed")
    model.set_support(n4.id, "fixed")

    # Sections:
    col_sec = CrossSection(name="S35/50", b=350.0, h=500.0, d_prime=40.0)
    beam_sec = CrossSection(name="K30/60", b=300.0, h=600.0, d_prime=40.0)
    conc = get_concrete("C30/37")
    steel = get_steel("B420C")

    # Elements:
    # Left Column
    model.add_element(n1.id, n2.id, section=col_sec, concrete=conc, steel=steel, element_type="column", element_id=1)
    # Roof Beam
    model.add_element(n2.id, n3.id, section=beam_sec, concrete=conc, steel=steel, element_type="beam", element_id=2)
    # Right Column
    model.add_element(n3.id, n4.id, section=col_sec, concrete=conc, steel=steel, element_type="column", element_id=3)

    # Loads:
    model.add_distributed_load(element_id=2, q=-28.0)  # kN/m
    model.add_point_load(node_id=2, Fx=20.0, Fy=0.0)   # Lateral seismic/wind

    return model


def create_two_story_frame() -> StructuralModel:
    """
    2-Story, 2-Bay RC Frame:
    Bays: 5.0m + 5.0m = 10.0m span.
    Stories: 3.5m + 3.0m = 6.5m total height.
    """
    model = StructuralModel()
    # Level 0 (Ground):
    n1 = model.add_node(0.0, 0.0, 1)
    n2 = model.add_node(5.0, 0.0, 2)
    n3 = model.add_node(10.0, 0.0, 3)

    # Level 1 (First Floor):
    n4 = model.add_node(0.0, 3.5, 4)
    n5 = model.add_node(5.0, 3.5, 5)
    n6 = model.add_node(10.0, 3.5, 6)

    # Level 2 (Roof):
    n7 = model.add_node(0.0, 6.5, 7)
    n8 = model.add_node(5.0, 6.5, 8)
    n9 = model.add_node(10.0, 6.5, 9)

    # Fixed supports at ground
    model.set_support(n1.id, "fixed")
    model.set_support(n2.id, "fixed")
    model.set_support(n3.id, "fixed")

    col_sec1 = CrossSection(name="S40/50", b=400.0, h=500.0, d_prime=40.0)
    beam_sec1 = CrossSection(name="K30/60", b=300.0, h=600.0, d_prime=40.0)
    beam_sec2 = CrossSection(name="K25/50", b=250.0, h=500.0, d_prime=40.0)

    conc = get_concrete("C30/37")
    steel = get_steel("B420C")

    # Columns Story 1:
    model.add_element(n1.id, n4.id, col_sec1, conc, steel, "column")
    model.add_element(n2.id, n5.id, col_sec1, conc, steel, "column")
    model.add_element(n3.id, n6.id, col_sec1, conc, steel, "column")

    # Beams Story 1:
    b1 = model.add_element(n4.id, n5.id, beam_sec1, conc, steel, "beam")
    b2 = model.add_element(n5.id, n6.id, beam_sec1, conc, steel, "beam")

    # Columns Story 2:
    model.add_element(n4.id, n7.id, col_sec1, conc, steel, "column")
    model.add_element(n5.id, n8.id, col_sec1, conc, steel, "column")
    model.add_element(n6.id, n9.id, col_sec1, conc, steel, "column")

    # Beams Story 2:
    b3 = model.add_element(n7.id, n8.id, beam_sec2, conc, steel, "beam")
    b4 = model.add_element(n8.id, n9.id, beam_sec2, conc, steel, "beam")

    # Loads:
    model.add_distributed_load(b1.id, -30.0)
    model.add_distributed_load(b2.id, -30.0)
    model.add_distributed_load(b3.id, -20.0)
    model.add_distributed_load(b4.id, -20.0)

    # Lateral loads (Story shears):
    model.add_point_load(n4.id, Fx=25.0)
    model.add_point_load(n7.id, Fx=40.0)

    return model


def generate_sample_dxf(filepath: str):
    """Creates a sample CAD frame in DXF format for testing the importer."""
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()
    # Portal frame lines:
    msp.add_line((0, 0), (0, 3.5))
    msp.add_line((0, 3.5), (6.0, 3.5))
    msp.add_line((6.0, 3.5), (6.0, 0))
    doc.saveas(filepath)


def create_multi_section_beam_frame() -> StructuralModel:
    """
    RC Frame showcasing a Multi-Section Beam:
    Span: 7.0 m, Height: 3.5 m.
    Columns: S40/50 (400x500 mm)
    Beam: Multi-Section RC Beam along span:
      - Sol Mesnet (Left Support): Rectangular K30/60 (0 to 1.4m = 20%)
      - Açıklık (Midspan): Flanged T-Beam T-K30/60 with bf=1000mm, hf=150mm (1.4m to 5.6m = 60%)
      - Sağ Mesnet (Right Support): Rectangular K30/60 (5.6m to 7.0m = 20%)
    Loads: Distributed load q = -32 kN/m on beam, Lateral load Fx = 25 kN at joint.
    Fixed ground supports.
    """
    model = StructuralModel()
    n1 = model.add_node(0.0, 0.0, 1)
    n2 = model.add_node(0.0, 3.5, 2)
    n3 = model.add_node(7.0, 3.5, 3)
    n4 = model.add_node(7.0, 0.0, 4)

    model.set_support(n1.id, "fixed")
    model.set_support(n4.id, "fixed")

    col_sec = CrossSection(name="S40/50", b=400.0, h=500.0)
    sec_left = CrossSection(name="K30/60", b=300.0, h=600.0, shape="rectangular")
    sec_mid = CrossSection(name="T-K30/60", b=300.0, h=600.0, shape="t_beam", b_f=1000.0, h_f=150.0)
    sec_right = CrossSection(name="K30/60", b=300.0, h=600.0, shape="rectangular")

    conc = get_concrete("C30/37")
    steel = get_steel("B420C")

    # Columns
    model.add_element(n1.id, n2.id, col_sec, conc, steel, "column", element_id=1)
    # Multi-Section Beam
    beam = model.add_element(n2.id, n3.id, sec_mid, conc, steel, "beam", element_id=2)
    beam.set_multi_section(sec_left, sec_mid, sec_right, zone_ratios=(0.2, 0.6, 0.2))
    # Right Column
    model.add_element(n3.id, n4.id, col_sec, conc, steel, "column", element_id=3)

    # Loads
    model.add_distributed_load(element_id=2, q=-32.0)
    model.add_point_load(node_id=2, Fx=25.0)

    return model


def create_tapered_cantilever_frame() -> StructuralModel:
    """
    RC Frame showcasing Linearly Tapered (-kx azalan) and Double-Haunch Members:
    Span: 6.0 m, Cantilever Overhang: 2.5 m, Story Height: 3.5 m.
    Columns: S40/50 (400x500 mm, C30/37, B420C)
    Main Span Beam (E2): Double haunch (h1=700mm -> hmid=450mm -> h2=700mm, b=300mm)
    Cantilever Beam (E4): Linearly tapered haunch (-kx azalan, h1=700mm -> h2=300mm, b=300mm, slope k = -0.160)
    Loads:
      - Distributed load q = -30.0 kN/m on main bay (E2)
      - Distributed load q = -25.0 kN/m on cantilever balcony (E4)
      - Point load P = -15.0 kN at cantilever tip (N5)
      - Lateral seismic/wind load Fx = 25.0 kN at joint N2
    Fixed ground supports at N1 and N4.
    """
    model = StructuralModel()
    n1 = model.add_node(0.0, 0.0, 1)
    n2 = model.add_node(0.0, 3.5, 2)
    n3 = model.add_node(6.0, 3.5, 3)
    n4 = model.add_node(6.0, 0.0, 4)
    n5 = model.add_node(8.5, 3.5, 5)  # Cantilever tip

    model.set_support(n1.id, "fixed")
    model.set_support(n4.id, "fixed")

    col_sec = CrossSection(name="S40/50", b=400.0, h=500.0)
    beam_sec = CrossSection(name="K30/60", b=300.0, h=600.0)
    conc = get_concrete("C30/37")
    steel = get_steel("B420C")

    # Left Column
    model.add_element(n1.id, n2.id, col_sec, conc, steel, "column", element_id=1)

    # Main Span Beam with Double Haunch (700 -> 450 -> 700 mm)
    b_main = model.add_element(n2.id, n3.id, beam_sec, conc, steel, "beam", element_id=2)
    b_main.set_tapered(h_start=700.0, h_end=700.0, h_mid=450.0, b_start=300.0, taper_type="double_haunch", taper_alignment="bottom_haunch")

    # Right Column
    model.add_element(n3.id, n4.id, col_sec, conc, steel, "column", element_id=3)

    # Cantilever Balcony Beam (-kx azalan haunch: 700mm -> 300mm)
    b_cant = model.add_element(n3.id, n5.id, beam_sec, conc, steel, "beam", element_id=4)
    b_cant.set_tapered(h_start=700.0, h_end=300.0, b_start=300.0, taper_type="linear", taper_alignment="bottom_haunch")

    # Loads
    model.add_distributed_load(element_id=2, q=-30.0)
    model.add_distributed_load(element_id=4, q=-25.0)
    model.add_point_load(node_id=5, Fx=0.0, Fy=-15.0)
    model.add_point_load(node_id=2, Fx=25.0, Fy=0.0)

    return model


def create_triangular_beam_frame() -> StructuralModel:
    """
    RC Frame with Gable Roof & Triangular Cross-Section Rafter Beams:
    Columns: S40/40 (400x400 mm), Height 3.5 m.
    Ridge Apex Node at X=4.0m, Y=5.2m.
    Rafters: Triangular Cross-Section TR30/50 (b=300mm, h=500mm, apex up).
    """
    model = StructuralModel()
    n1 = model.add_node(0.0, 0.0, 1)
    n2 = model.add_node(0.0, 3.5, 2)
    n3 = model.add_node(4.0, 5.2, 3)  # Roof ridge apex
    n4 = model.add_node(8.0, 3.5, 4)
    n5 = model.add_node(8.0, 0.0, 5)

    model.set_support(n1.id, "fixed")
    model.set_support(n5.id, "fixed")

    col_sec = CrossSection(name="S40/40", b=400.0, h=400.0)
    tri_sec = CrossSection(name="TR30/50-Up", b=300.0, h=500.0, shape="triangular", orientation="up")
    conc = get_concrete("C30/37")
    steel = get_steel("B420C")

    # Columns
    model.add_element(n1.id, n2.id, col_sec, conc, steel, "column", element_id=1)
    # Left Gable Rafter
    model.add_element(n2.id, n3.id, tri_sec, conc, steel, "beam", element_id=2)
    # Right Gable Rafter
    model.add_element(n3.id, n4.id, tri_sec, conc, steel, "beam", element_id=3)
    # Right Column
    model.add_element(n4.id, n5.id, col_sec, conc, steel, "column", element_id=4)

    # Loads
    model.add_distributed_load(element_id=2, q=-18.0)
    model.add_distributed_load(element_id=3, q=-18.0)
    model.add_point_load(node_id=3, Fx=0.0, Fy=-25.0)  # Ridge load
    model.add_point_load(node_id=2, Fx=15.0, Fy=0.0)   # Lateral wind

    return model


def create_complex_loads_showcase_frame() -> StructuralModel:
    """
    RC Frame showcasing all advanced load types and combination states:
    1. Shaped Triangular load (0 -> -35 kN/m) on Bay 1 beam (Dead G)
    2. Uniform load (q = -22 kN/m) + Midspan concentrated load (P = -60 kN) on Bay 2 beam (Live Q)
    3. Partial span trapezoidal load (-25 -> -10 kN/m) on Cantilever beam (Live Q)
    4. Lateral seismic story shear (Fx = 50 kN) at Node 2 (Earthquake E)
    5. Nodal moment (Mz = +30 kNm) at Node 3 (Dead G)
    Supports quick switching between TS 500 (1.4G + 1.6Q) and TBDY 2018 (1.0G + 1.0Q + 1.0E).
    """
    model = StructuralModel()
    # 3 Columns + 1 Cantilever
    # Nodes:
    # 1: (0, 0) Left Base
    # 2: (0, 3.5) Left Roof
    # 3: (5.5, 3.5) Center Roof
    # 4: (5.5, 0) Center Base
    # 5: (11.0, 3.5) Right Roof
    # 6: (11.0, 0) Right Base
    # 7: (13.5, 3.5) Cantilever Tip
    n1 = model.add_node(0.0, 0.0, 1)
    n2 = model.add_node(0.0, 3.5, 2)
    n3 = model.add_node(5.5, 3.5, 3)
    n4 = model.add_node(5.5, 0.0, 4)
    n5 = model.add_node(11.0, 3.5, 5)
    n6 = model.add_node(11.0, 0.0, 6)
    n7 = model.add_node(13.5, 3.5, 7)

    model.set_support(1, "fixed")
    model.set_support(4, "fixed")
    model.set_support(6, "fixed")

    col_sec = CrossSection(name="S35/50", b=350.0, h=500.0)
    circ_col_sec = CrossSection(name="D400", b=400.0, h=400.0, shape="circular")
    beam_sec = CrossSection(name="K30/60", b=300.0, h=600.0)
    conc = get_concrete("C30/37")
    steel = get_steel("B420C")

    # Columns
    model.add_element(1, 2, col_sec, conc, steel, "column", element_id=1)
    model.add_element(4, 3, circ_col_sec, conc, steel, "column", element_id=3)
    model.add_element(6, 5, col_sec, conc, steel, "column", element_id=5)

    # Beams
    # Bay 1 Beam (E2)
    model.add_element(2, 3, beam_sec, conc, steel, "beam", element_id=2)
    # Bay 2 Beam (E4)
    model.add_element(3, 5, beam_sec, conc, steel, "beam", element_id=4)
    # Cantilever Beam (E6)
    model.add_element(5, 7, beam_sec, conc, steel, "beam", element_id=6)

    # 1. Bay 1 Beam: Triangular load (0 -> -35 kN/m) [G]
    model.add_distributed_load(
        element_id=2,
        q1=0.0,
        q2=-35.0,
        load_type="triangular",
        load_case="G"
    )

    # 2. Bay 2 Beam: Uniform load (-20 kN/m) [G] + Midspan concentrated point load (-60 kN) [Q]
    model.add_distributed_load(
        element_id=4,
        q=-20.0,
        load_type="uniform",
        load_case="G"
    )
    model.add_element_point_load(
        element_id=4,
        x_rel=0.50,
        P=-60.0,
        load_case="Q"
    )

    # 3. Cantilever Beam: Trapezoidal load (-25 -> -10 kN/m) [Q]
    model.add_distributed_load(
        element_id=6,
        q1=-25.0,
        q2=-10.0,
        load_type="trapezoidal",
        load_case="Q"
    )

    # 4. Nodal Moments & Seismic Lateral Load
    model.add_point_load(node_id=2, Fx=50.0, Fy=0.0, Mz=0.0, load_case="E")
    model.add_point_load(node_id=3, Fx=0.0, Fy=0.0, Mz=30.0, load_case="G")

    return model


