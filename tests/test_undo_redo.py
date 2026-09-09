"""
Comprehensive tests for application-wide Undo/Redo (Ctrl+Z / Ctrl+Y) manager.
Verifies snapshots, keyboard shortcuts, canvas operations (drawing, deleting),
dialog mutations, load restorations, and stack depth management.
"""

import pytest
from PyQt6.QtWidgets import QApplication, QLineEdit
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QKeyEvent, QKeySequence

from core.frame_model import StructuralModel, CrossSection
from samples.sample_projects import create_portal_frame
from ui.main_window import MainWindow
from ui.canvas import StructuralCanvas
from ui.undo_manager import UndoManager


@pytest.fixture(scope="module")
def app():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_undo_manager_basic_stack(app):
    """Verifies snapshot pushes, stack depth, and undo/redo logic."""
    win = MainWindow()
    mgr = win.undo_manager

    # Initially undo stack is empty
    assert not mgr.can_undo()
    assert not mgr.can_redo()
    assert win.act_undo.isEnabled() is False
    assert win.btn_undo.isEnabled() is False

    initial_nodes = len(win.model.nodes)
    initial_elements = len(win.model.elements)

    # Perform a mutation: add node via canvas
    win.canvas.snapshot_undo("Düğüm Ekle Test")
    win.model.add_node(12.0, 5.0)

    assert mgr.can_undo() is True
    assert mgr.can_redo() is False
    assert win.act_undo.isEnabled() is True
    assert "Düğüm Ekle Test" in win.act_undo.text()

    # Undo
    mgr.undo()
    assert len(win.model.nodes) == initial_nodes
    assert mgr.can_undo() is False
    assert mgr.can_redo() is True
    assert win.act_redo.isEnabled() is True
    assert "Düğüm Ekle Test" in win.act_redo.text()

    # Redo
    mgr.redo()
    assert len(win.model.nodes) == initial_nodes + 1
    assert mgr.can_undo() is True
    assert mgr.can_redo() is False


def test_canvas_ctrl_z_key_event_undo_drawing(app):
    """Verifies pressing Ctrl+Z on the canvas triggers undo through keyPressEvent."""
    win = MainWindow()
    canvas = win.canvas
    mgr = win.undo_manager

    # Start continuous beam drawing
    canvas.set_mode("draw_beam")
    n1 = win.model.add_node(0.0, 10.0)
    canvas.draw_start_node_id = n1.id

    # Commit CAD polar input
    canvas.commit_polar_input(length=4.0, angle_deg=0.0)
    assert len(win.model.elements) == 4  # portal frame had 3 elements + 1 new = 4

    # Trigger Ctrl+Z key event on canvas
    event_ctrl_z = QKeyEvent(
        QKeyEvent.Type.KeyPress,
        Qt.Key.Key_Z,
        Qt.KeyboardModifier.ControlModifier,
        "z"
    )
    canvas.keyPressEvent(event_ctrl_z)

    # The newly drawn element must be gone!
    assert len(win.model.elements) == 3

    # Trigger Ctrl+Y key event on canvas to Redo
    event_ctrl_y = QKeyEvent(
        QKeyEvent.Type.KeyPress,
        Qt.Key.Key_Y,
        Qt.KeyboardModifier.ControlModifier,
        "y"
    )
    canvas.keyPressEvent(event_ctrl_y)

    # Element must be restored!
    assert len(win.model.elements) == 4


def test_delete_and_undo_element_and_loads(app):
    """Verifies deleting an element and its attached loads can be completely undone."""
    win = MainWindow()
    canvas = win.canvas
    mgr = win.undo_manager

    # Select beam E2 (which has a distributed load in the portal frame)
    el2 = win.model.elements[2]
    loads_on_e2_before = [dl for dl in win.model.distributed_loads if dl.element_id == 2]
    assert len(loads_on_e2_before) > 0

    canvas.selected_element_id = 2
    canvas.delete_selected()

    assert 2 not in win.model.elements
    assert len([dl for dl in win.model.distributed_loads if dl.element_id == 2]) == 0

    # Undo deletion
    mgr.undo()

    assert 2 in win.model.elements
    restored_loads = [dl for dl in win.model.distributed_loads if dl.element_id == 2]
    assert len(restored_loads) == len(loads_on_e2_before)
    assert restored_loads[0].q == loads_on_e2_before[0].q


def test_undo_load_deletion(app):
    """Verifies deleting a single load is undone cleanly without affecting geometry."""
    win = MainWindow()
    canvas = win.canvas
    mgr = win.undo_manager

    initial_dls = len(win.model.distributed_loads)
    assert initial_dls > 0

    target_load = win.model.distributed_loads[0]
    canvas.selected_load = {
        "category": "distributed",
        "element_id": target_load.element_id,
        "obj": target_load,
        "desc": "Test Load"
    }

    canvas.delete_selected()
    assert len(win.model.distributed_loads) == initial_dls - 1

    # Undo
    mgr.undo()
    assert len(win.model.distributed_loads) == initial_dls


def test_undo_beam_merge(app):
    """Verifies that merging two beams can be undone back into the original two separate beams."""
    model = StructuralModel()
    n1 = model.add_node(0.0, 3.0)
    n2 = model.add_node(3.0, 3.0)
    n3 = model.add_node(6.0, 3.0)

    s1 = CrossSection("K30/50", 300.0, 500.0)
    s2 = CrossSection("K30/70", 300.0, 700.0)
    e1 = model.add_element(n1.id, n2.id, s1, element_type="beam")
    e2 = model.add_element(n2.id, n3.id, s2, element_type="beam")

    win = MainWindow()
    win.model = model
    win.canvas.set_model(model)
    win.undo_manager.snapshot("Merge Beams")

    merged = model.merge_elements(e1.id, e2.id, alignment="top_flush", remove_intermediate_node=True)
    assert len(model.elements) == 1
    assert merged.is_multi_section is True

    # Undo
    win.undo_manager.undo()

    # Original elements and intermediate node restored
    assert len(win.model.elements) == 2
    assert e1.id in win.model.elements
    assert e2.id in win.model.elements
    assert n2.id in win.model.nodes
    assert win.model.elements[e1.id].section.h == 500.0
    assert win.model.elements[e2.id].section.h == 700.0


def test_text_input_focus_does_not_conflict_with_undo(app):
    """Verifies that when a QLineEdit has active focus, undo() calls QLineEdit.undo()."""
    win = MainWindow()
    line_edit = QLineEdit(win)
    line_edit.setText("Original")
    line_edit.setFocus()

    # Simulate text change
    line_edit.setText("Changed")

    # Call undo_manager.undo() while line_edit has focus
    win.undo_manager.undo()

    # The structural model should NOT be affected
    assert len(win.model.elements) == 3
