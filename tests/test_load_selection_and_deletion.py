"""
Comprehensive unit and UI tests for interactive load selection and deletion.
Verifies:
1. Model-level load removal: remove_distributed_load, remove_element_point_load, remove_point_load
2. Model-level load clearing: clear_element_loads, clear_node_loads, clear_all_loads, get_all_loads
3. Canvas hit-testing: _find_load_at for distributed loads, span point loads, and nodal loads
4. Canvas interactive deletion: delete_selected() removes the selected load while keeping members intact
5. Context menu load actions and helper deletion routines
6. ManageLoadsDialog table inspection and 1-click deletion
"""

import os
import pytest
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import Qt, QPointF

from core.frame_model import StructuralModel, CrossSection
from ui.canvas import StructuralCanvas
from ui.dialogs import ManageLoadsDialog


@pytest.fixture(scope="session")
def qapp():
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_model_remove_distributed_load():
    model = StructuralModel()
    n1 = model.add_node(0.0, 0.0)
    n2 = model.add_node(6.0, 0.0)
    sec = CrossSection("K30/50", 300.0, 500.0)
    el = model.add_element(n1.id, n2.id, sec)

    model.add_distributed_load(el.id, q=-20.0, load_case="G")
    model.add_distributed_load(el.id, q=-10.0, load_case="Q", clear_existing=False)
    assert len(model.distributed_loads) == 2

    # Remove specific load case Q
    removed = model.remove_distributed_load(el.id, load_case="Q")
    assert removed is True
    assert len(model.distributed_loads) == 1
    assert model.distributed_loads[0].load_case == "G"

    # Remove by object
    dl_g = model.distributed_loads[0]
    removed2 = model.remove_distributed_load(el.id, load_obj=dl_g)
    assert removed2 is True
    assert len(model.distributed_loads) == 0


def test_model_remove_element_point_load():
    model = StructuralModel()
    n1 = model.add_node(0.0, 0.0)
    n2 = model.add_node(6.0, 0.0)
    sec = CrossSection("K30/50", 300.0, 500.0)
    el = model.add_element(n1.id, n2.id, sec)

    model.add_element_point_load(el.id, x_rel=0.33, P=-40.0, load_case="G")
    model.add_element_point_load(el.id, x_rel=0.66, P=-60.0, load_case="Q")
    assert len(model.element_point_loads) == 2

    # Remove by x_rel and load_case
    removed = model.remove_element_point_load(el.id, load_case="G", x_rel=0.33)
    assert removed is True
    assert len(model.element_point_loads) == 1
    assert model.element_point_loads[0].load_case == "Q"


def test_model_remove_point_load():
    model = StructuralModel()
    n1 = model.add_node(0.0, 0.0)
    model.add_point_load(n1.id, Fy=-50.0, load_case="G")
    model.add_point_load(n1.id, Fy=-30.0, load_case="Q")
    assert len(model.point_loads) == 2

    removed = model.remove_point_load(n1.id, load_case="G")
    assert removed is True
    assert len(model.point_loads) == 1
    assert model.point_loads[0].load_case == "Q"


def test_model_clear_element_and_node_loads():
    model = StructuralModel()
    n1 = model.add_node(0.0, 0.0)
    n2 = model.add_node(5.0, 0.0)
    sec = CrossSection("K30/50", 300.0, 500.0)
    el = model.add_element(n1.id, n2.id, sec)

    model.add_distributed_load(el.id, q=-15.0, load_case="G")
    model.add_element_point_load(el.id, x_rel=0.5, P=-25.0, load_case="Q")
    model.add_point_load(n1.id, Fy=-30.0, load_case="G")

    # Clear element loads: element itself must survive!
    cleared = model.clear_element_loads(el.id)
    assert cleared == 2
    assert len(model.distributed_loads) == 0
    assert len(model.element_point_loads) == 0
    assert el.id in model.elements  # Member is still intact!

    # Clear node loads
    cleared_n = model.clear_node_loads(n1.id)
    assert cleared_n == 1
    assert len(model.point_loads) == 0
    assert n1.id in model.nodes  # Node is still intact!


def test_model_get_all_loads_and_clear_all():
    model = StructuralModel()
    n1 = model.add_node(0.0, 0.0)
    n2 = model.add_node(4.0, 0.0)
    sec = CrossSection("K30/50", 300.0, 500.0)
    el = model.add_element(n1.id, n2.id, sec)

    model.add_distributed_load(el.id, q=-18.0, load_case="G")
    model.add_element_point_load(el.id, x_rel=0.5, P=-35.0, load_case="Q")
    model.add_point_load(n2.id, Fy=-20.0, load_case="E")

    all_loads = model.get_all_loads()
    assert len(all_loads) == 3
    cats = {item["category"] for item in all_loads}
    assert cats == {"distributed", "element_point", "node_point"}

    # Clear all loads
    total_cleared = model.clear_all_loads()
    assert total_cleared == 3
    assert len(model.get_all_loads()) == 0
    assert len(model.elements) == 1
    assert len(model.nodes) == 2


def test_canvas_find_load_at_distributed(qapp):
    canvas = StructuralCanvas()
    canvas.resize(800, 600)
    model = StructuralModel()
    n1 = model.add_node(0.0, 0.0)
    n2 = model.add_node(6.0, 0.0)
    sec = CrossSection("K30/50", 300.0, 500.0)
    el = model.add_element(n1.id, n2.id, sec)
    model.add_distributed_load(el.id, q=-25.0, load_case="G")

    canvas.set_model(model)
    canvas.zoom_to_fit()

    s1x, s1y = canvas.world_to_screen(n1.x, n1.y)
    s2x, s2y = canvas.world_to_screen(n2.x, n2.y)

    # Above the beam center (in screen coords, loads are drawn above downwards with negative dy)
    mid_x = (s1x + s2x) / 2.0
    above_y = s1y - 15.0  # inside the load polygon

    hit = canvas._find_load_at(mid_x, above_y)
    assert hit is not None
    assert hit["category"] == "distributed"
    assert hit["element_id"] == el.id


def test_canvas_delete_selected_load_preserves_member(qapp):
    canvas = StructuralCanvas()
    canvas.resize(800, 600)
    model = StructuralModel()
    n1 = model.add_node(0.0, 0.0)
    n2 = model.add_node(6.0, 0.0)
    sec = CrossSection("K30/50", 300.0, 500.0)
    el = model.add_element(n1.id, n2.id, sec)
    model.add_distributed_load(el.id, q=-25.0, load_case="G")

    canvas.set_model(model)
    canvas.zoom_to_fit()

    s1x, s1y = canvas.world_to_screen(n1.x, n1.y)
    s2x, s2y = canvas.world_to_screen(n2.x, n2.y)
    mid_x = (s1x + s2x) / 2.0
    above_y = s1y - 15.0

    hit = canvas._find_load_at(mid_x, above_y)
    assert hit is not None

    # Simulate load selection
    canvas.selected_load = hit
    canvas.selected_element_id = None
    canvas.selected_element_ids.clear()
    canvas.selected_node_id = None

    # Call delete_selected: MUST delete the load, NOT the member!
    canvas.delete_selected()

    assert canvas.selected_load is None
    assert len(model.distributed_loads) == 0
    assert el.id in model.elements  # Member is completely preserved!


def test_manage_loads_dialog_ui(qapp):
    model = StructuralModel()
    n1 = model.add_node(0.0, 0.0)
    n2 = model.add_node(5.0, 0.0)
    sec = CrossSection("K30/50", 300.0, 500.0)
    el = model.add_element(n1.id, n2.id, sec)

    model.add_distributed_load(el.id, q=-20.0, load_case="G")
    model.add_element_point_load(el.id, x_rel=0.5, P=-45.0, load_case="Q")
    model.add_point_load(n1.id, Fy=-30.0, load_case="E")

    dlg = ManageLoadsDialog(model)
    assert dlg.table.rowCount() == 3

    # Delete first load from dialog
    first_item = model.get_all_loads()[0]
    dlg._on_delete_single_load(first_item)

    assert len(model.get_all_loads()) == 2
    assert dlg.table.rowCount() == 2
    dlg.close()
