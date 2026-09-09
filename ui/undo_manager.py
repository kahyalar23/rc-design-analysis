"""
Undo/Redo Manager for RC Structural App.
Maintains snapshot-based history stacks for model state, geometry, loads,
sections, supports, and selection states with application-wide Ctrl+Z / Ctrl+Y.
"""

from typing import Optional, Dict, Any, List


class UndoManager:
    """
    Manages undo and redo stacks using lightweight model state serialization.
    Ensures complete consistency across all structural elements, loads,
    supports, and canvas states.
    """
    def __init__(self, main_window):
        self.main_window = main_window
        self.undo_stack: List[Dict[str, Any]] = []
        self.redo_stack: List[Dict[str, Any]] = []
        self.max_depth: int = 60
        self.is_restoring: bool = False

    def snapshot(self, description: str = "Command"):
        """Captures model and selection state BEFORE a command executes."""
        if self.is_restoring:
            return
        model = getattr(self.main_window, "model", None)
        if model is None:
            return

        canvas = getattr(self.main_window, "canvas", None)
        sel_el = getattr(canvas, "selected_element_id", None) if canvas else None
        sel_node = getattr(canvas, "selected_node_id", None) if canvas else None
        sel_ids = set(getattr(canvas, "selected_element_ids", set())) if canvas else set()

        entry = {
            "desc": description,
            "data": model.to_dict(),
            "selected_el": sel_el,
            "selected_node": sel_node,
            "selected_ids": sel_ids,
        }
        self.undo_stack.append(entry)
        if len(self.undo_stack) > self.max_depth:
            self.undo_stack.pop(0)

        # New action clears redo stack
        self.redo_stack.clear()
        self._update_actions()

    def can_undo(self) -> bool:
        return len(self.undo_stack) > 0

    def can_redo(self) -> bool:
        return len(self.redo_stack) > 0

    def get_undo_desc(self) -> str:
        return self.undo_stack[-1]["desc"] if self.undo_stack else ""

    def get_redo_desc(self) -> str:
        return self.redo_stack[-1]["desc"] if self.redo_stack else ""

    def undo(self):
        """Reverts model to previous state."""
        from PyQt6.QtWidgets import QApplication, QLineEdit, QTextEdit, QPlainTextEdit
        focus_w = QApplication.focusWidget()
        if focus_w and isinstance(focus_w, (QLineEdit, QTextEdit, QPlainTextEdit)):
            if hasattr(focus_w, "undo"):
                focus_w.undo()
                return

        if not self.can_undo():
            if hasattr(self.main_window, "status_bar"):
                self.main_window.status_bar.showMessage("Geri alınacak işlem yok (Nothing to undo).", 2500)
            return

        self.is_restoring = True
        try:
            model = self.main_window.model
            canvas = getattr(self.main_window, "canvas", None)
            sel_el = getattr(canvas, "selected_element_id", None) if canvas else None
            sel_node = getattr(canvas, "selected_node_id", None) if canvas else None
            sel_ids = set(getattr(canvas, "selected_element_ids", set())) if canvas else set()

            # Push current state onto redo stack
            current_entry = {
                "desc": self.get_undo_desc(),
                "data": model.to_dict(),
                "selected_el": sel_el,
                "selected_node": sel_node,
                "selected_ids": sel_ids,
            }
            self.redo_stack.append(current_entry)

            # Pop target state from undo stack
            target = self.undo_stack.pop()
            self._apply_state(target)

            desc = target.get("desc", "İşlem")
            if hasattr(self.main_window, "status_bar"):
                self.main_window.status_bar.showMessage(f"↩️ Geri alındı: {desc}", 3000)
        finally:
            self.is_restoring = False
            self._update_actions()

    def redo(self):
        """Re-applies previously undone state."""
        from PyQt6.QtWidgets import QApplication, QLineEdit, QTextEdit, QPlainTextEdit
        focus_w = QApplication.focusWidget()
        if focus_w and isinstance(focus_w, (QLineEdit, QTextEdit, QPlainTextEdit)):
            if hasattr(focus_w, "redo"):
                focus_w.redo()
                return

        if not self.can_redo():
            if hasattr(self.main_window, "status_bar"):
                self.main_window.status_bar.showMessage("Yinelenecek işlem yok (Nothing to redo).", 2500)
            return

        self.is_restoring = True
        try:
            model = self.main_window.model
            canvas = getattr(self.main_window, "canvas", None)
            sel_el = getattr(canvas, "selected_element_id", None) if canvas else None
            sel_node = getattr(canvas, "selected_node_id", None) if canvas else None
            sel_ids = set(getattr(canvas, "selected_element_ids", set())) if canvas else set()

            target = self.redo_stack.pop()
            # Push current state onto undo stack
            self.undo_stack.append({
                "desc": target.get("desc", "İşlem"),
                "data": model.to_dict(),
                "selected_el": sel_el,
                "selected_node": sel_node,
                "selected_ids": sel_ids,
            })

            self._apply_state(target)

            desc = target.get("desc", "İşlem")
            if hasattr(self.main_window, "status_bar"):
                self.main_window.status_bar.showMessage(f"↪️ Yinelendi: {desc}", 3000)
        finally:
            self.is_restoring = False
            self._update_actions()

    def _apply_state(self, entry: Dict[str, Any]):
        from core.frame_model import StructuralModel
        new_model = StructuralModel.from_dict(entry["data"])
        self.main_window.model = new_model

        canvas = getattr(self.main_window, "canvas", None)
        if canvas:
            canvas.set_model(new_model)
            canvas.selected_element_id = entry.get("selected_el")
            canvas.selected_node_id = entry.get("selected_node")
            canvas.selected_element_ids = entry.get("selected_ids", set())
            canvas.selected_load = None
            canvas.draw_start_node_id = None
            if hasattr(canvas, "hud") and canvas.hud:
                canvas.hud.hide()
            canvas.update()

        # Update combination selector
        if hasattr(self.main_window, "combo_combination"):
            self.main_window.combo_combination.blockSignals(True)
            self.main_window.combo_combination.setCurrentText(new_model.active_combination)
            self.main_window.combo_combination.blockSignals(False)

        # Run analysis if model has elements, otherwise clear analysis state
        if len(new_model.elements) > 0:
            self.main_window.run_analysis()
        else:
            self.main_window.analysis_result = None
            if hasattr(self.main_window, "diagram_view"):
                self.main_window.diagram_view.set_data(new_model, None)
            if hasattr(self.main_window, "table_schedule"):
                self.main_window.table_schedule.setRowCount(0)
            if canvas:
                canvas.update()

    def _update_actions(self):
        act_undo = getattr(self.main_window, "act_undo", None)
        act_redo = getattr(self.main_window, "act_redo", None)
        btn_undo = getattr(self.main_window, "btn_undo", None)
        btn_redo = getattr(self.main_window, "btn_redo", None)

        if act_undo:
            act_undo.setEnabled(self.can_undo())
            if self.can_undo():
                act_undo.setText(f"&Geri Al ({self.get_undo_desc()})")
            else:
                act_undo.setText("&Geri Al (Undo)")
        if btn_undo:
            btn_undo.setEnabled(self.can_undo())
            btn_undo.setToolTip(f"Geri Al: {self.get_undo_desc()} (Ctrl+Z)" if self.can_undo() else "Geri Al (Ctrl+Z)")

        if act_redo:
            act_redo.setEnabled(self.can_redo())
            if self.can_redo():
                act_redo.setText(f"&Yinele ({self.get_redo_desc()})")
            else:
                act_redo.setText("&Yinele (Redo)")
        if btn_redo:
            btn_redo.setEnabled(self.can_redo())
            btn_redo.setToolTip(f"Yinele: {self.get_redo_desc()} (Ctrl+Y)" if self.can_redo() else "Yinele (Ctrl+Y)")
