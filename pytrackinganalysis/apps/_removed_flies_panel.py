"""The QC Viewer's removed flies: a DDrop Experiment's, ticked while looking
at each fly's climbs (ADR-0026).

A DDrop fly moves between tubes from trial to trial (ADR-0022), so it is the
fly, not the tube, that is removed: each fly of the recording is a row, with
its treatment and the tube it was in in each trial. Ticking it takes every
one of its trials out of the analysis. Selecting a row shows the fly's
climbs, one line per trial. Saving writes only what was changed here into
the replicate's ``removed_regions.yaml``, under ``removed_flies:``
(:func:`removals.update_removed_flies`), so a removal declared meanwhile in
another window is kept, and its removed regions are left as they are.
"""

from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .. import ddrop, removals

_REMOVE, _FLY, _TREATMENT, _TRIALS, _REASON = range(5)


class RemovedFliesPanel(QWidget):
    """Tick the flies of one DDrop replicate to remove, say why, and save."""

    #: Emitted after a save with the removed flies as they now stand on disk.
    saved = pyqtSignal(dict)
    #: Emitted with a fly's id when its row is selected.
    fly_selected = pyqtSignal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._dir: str | None = None
        self._refusal = ""
        #: ``ddrop.fly_trials`` of the recording.
        self._flies: dict = {}
        #: The removed flies as read, which saving compares the table with.
        self._at_load: dict[str, str] = {}
        #: True while the table is being filled, so that is not an edit.
        self._filling = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(
            ["Remove", "Fly", "Treatment", "Tube in trials", "Reason"])
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(_REASON, QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setMinimumHeight(180)
        self.table.itemChanged.connect(self._on_item_changed)
        self.table.itemSelectionChanged.connect(self._on_selection)
        outer.addWidget(self.table, 1)

        row = QHBoxLayout()
        self.note = QLabel("(load a project to remove flies)")
        self.note.setWordWrap(True)
        self.note.setStyleSheet("color: palette(mid); font-size: 9pt;")
        row.addWidget(self.note, 1)
        self.save_button = QPushButton("Save removed flies")
        self.save_button.setToolTip(
            "Write the ticked flies and their reasons to this replicate's "
            "removed_regions.yaml, under removed_flies:. Every trial of a "
            "removed fly leaves the analysis; re-run it for saved results to "
            "change.")
        self.save_button.clicked.connect(self.save)
        self.save_button.setEnabled(False)
        row.addWidget(self.save_button)
        outer.addLayout(row)

    # ------------------------------------------------------------------

    def load(self, experiment_dir, flies: dict) -> None:
        """Show the replicate in *experiment_dir*: its *flies*
        (:func:`ddrop.fly_trials`) and the flies it declares removed. A
        declared fly the recording does not have gets a row too, so nothing
        declared is out of sight."""
        self._dir = str(experiment_dir)
        self._refusal = removals.edit_refusal(self._dir)
        self._flies = dict(flies)
        self._show(removals.read_removed_flies(self._dir))

    def clear(self) -> None:
        self._dir, self._refusal = None, ""
        self._flies, self._at_load = {}, {}
        self.table.setRowCount(0)
        self.note.setText("(load a project to remove flies)")
        self.save_button.setEnabled(False)

    def _show(self, declared: dict) -> None:
        self._at_load = dict(declared)
        names = list(self._flies) + [fly for fly in declared if fly not in self._flies]
        editable = not self._refusal
        self._filling = True
        try:
            self.table.setRowCount(0)
            for fly in names:
                row = self.table.rowCount()
                self.table.insertRow(row)
                check = QTableWidgetItem()
                flags = Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsEnabled
                if editable:
                    flags |= Qt.ItemFlag.ItemIsUserCheckable
                check.setFlags(flags)
                check.setCheckState(Qt.CheckState.Checked if fly in declared
                                    else Qt.CheckState.Unchecked)
                self.table.setItem(row, _REMOVE, check)
                entry = self._flies.get(fly)
                if entry is None:
                    treatment, trials = "", "not in this recording"
                else:
                    treatment = entry["treatment"] or "(unassigned)"
                    trials = ddrop.trials_text(entry["trials"])
                for col, text in ((_FLY, fly), (_TREATMENT, treatment),
                                  (_TRIALS, trials)):
                    item = QTableWidgetItem(text)
                    item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
                    self.table.setItem(row, col, item)
                self.table.setItem(row, _REASON, QTableWidgetItem(declared.get(fly, "")))
                self._set_reason_editable(row)
        finally:
            self._filling = False
        self._update_state()

    def _set_reason_editable(self, row: int) -> None:
        """Only a ticked fly has a reason to edit."""
        reason = self.table.item(row, _REASON)
        flags = Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsEnabled
        if not self._refusal and self._ticked(row):
            flags |= Qt.ItemFlag.ItemIsEditable
        was = self._filling
        self._filling = True
        try:
            reason.setFlags(flags)
        finally:
            self._filling = was

    def _ticked(self, row: int) -> bool:
        item = self.table.item(row, _REMOVE)
        return item is not None and item.checkState() == Qt.CheckState.Checked

    def _on_item_changed(self, item: QTableWidgetItem) -> None:
        if self._filling:
            return
        row = item.row()
        if item.column() == _REMOVE:
            reason = self.table.item(row, _REASON)
            fly = self.table.item(row, _FLY).text()
            self._filling = True
            try:
                ## Ticked again: the reason it was read with comes back.
                reason.setText(self._at_load.get(fly, "") if self._ticked(row) else "")
            finally:
                self._filling = False
            self._set_reason_editable(row)
        self._update_state()

    def _on_selection(self) -> None:
        fly = self.selected_fly()
        if fly is not None and fly in self._flies:
            self.fly_selected.emit(fly)

    def _update_state(self) -> None:
        if self._dir is None:
            return
        self.save_button.setEnabled(self.has_unsaved_changes())
        if self._refusal:
            self.note.setText("Removed flies cannot be edited here. " + self._refusal)
            return
        removed = len(self.wanted())
        self.note.setText(
            f"{removed} of {self.table.rowCount()} fly(ies) removed"
            + (" (unsaved)" if self.has_unsaved_changes() else "")
            + f". Saved to {removals.removals_path(self._dir)}.")

    # ------------------------------------------------------------------

    def selected_fly(self) -> str | None:
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return None
        item = self.table.item(rows[0].row(), _FLY)
        return item.text() if item is not None else None

    def wanted(self) -> dict[str, str]:
        """Fly → reason for every ticked row, as it would be saved."""
        out = {}
        for row in range(self.table.rowCount()):
            if self._ticked(row):
                out[self.table.item(row, _FLY).text()] = \
                    self.table.item(row, _REASON).text()
        return removals.normalized(out)

    def has_unsaved_changes(self) -> bool:
        return (self._dir is not None and not self._refusal
                and self.wanted() != removals.normalized(self._at_load))

    def save(self) -> bool:
        """Write the edits; True when the file now says what the table does.
        What failed is said in a dialog, never raised."""
        if not self.has_unsaved_changes():
            return True
        try:
            merged = removals.update_removed_flies(self._dir, self._at_load,
                                                   self.wanted())
        except (OSError, ValueError) as err:
            QMessageBox.warning(self, "Removed flies not saved", str(err))
            return False
        selected = self.selected_fly()
        self._show(merged)
        if selected is not None:
            self.select_fly(selected)
        self.saved.emit(dict(merged))
        return True

    def select_fly(self, fly: str) -> None:
        for row in range(self.table.rowCount()):
            if self.table.item(row, _FLY).text() == str(fly):
                self.table.selectRow(row)
                self.table.scrollToItem(self.table.item(row, _FLY))
                return

    def select_fly_of(self, tracker_name: str) -> None:
        """Select the row of the fly the tracker *tracker_name* followed."""
        for fly, entry in self._flies.items():
            if any(name == str(tracker_name) for *_rest, name in entry["trials"]):
                self.select_fly(fly)
                return
