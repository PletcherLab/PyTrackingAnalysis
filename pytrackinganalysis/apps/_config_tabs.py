"""Form-based editors for each top-level YAML section.

Ported verbatim from ``config_ui.py`` so the visual layout matches the
legacy editor.  The wrapping :class:`~pytrackinganalysis.apps.config_editor.ConfigEditorWindow`
is responsible for the surrounding pyflic-style chrome (TopBar, Card,
dirty indicator, Script Editor launcher).

:class:`AboutTab` is the newcomer: the optional ``about:`` section, which
describes the recording and is never read for an analysis (ADR-0019).
"""

from __future__ import annotations

import copy
import os
from collections.abc import Mapping
from pathlib import Path

import yaml
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from labkit import about as about_mod
from labkit.description.genotype_field import GenotypeField
from labkit.description.design_tables import ColumnShares, fit_rows
from labkit.ui.theme import Category
from labkit.ui.widgets import ActionButton, Card

from .. import Parameters as _ParametersMod
from .. import experiment_types as _et
from .. import removals
from ..help import HelpButton
from .. import ui as _pytrack_ui  # noqa: F401 - pyTrack's choices for the kit
from ._hypotheses import HypothesesEditor


# (display_label, yaml/enum_value). The dropdowns show the label; we read and
# write the value so the YAML stays unchanged.
TRACKING_TYPES: list[tuple[str, str]] = [
    ("Tracker", "TRACKER"),
    ("Two Choice Tracker", "TWOCHOICETRACKER"),
    ("X Choice Tracker", "XCHOICETRACKER"),
    ("D-Drop Tracker", "DDROPTRACKER"),
    ("Pairwise Interaction Tracker", "PAIRWISEINTERACTIONTRACKER"),
    ("Counter", "COUNTER"),
    ("Two Choice Counter", "TWOCHOICECOUNTER"),
    ("Pairwise Interaction Counter", "PAIRWISEINTERACTIONCOUNTER"),
]

# Tracking types Parameters names but pyTrack cannot analyse, so they are not
# offered: an experiment set to one stops loading with "Invalid tracking type"
# (the Lab Hub's APP_FAULTS_PLAN, decision 4). A config that already names one
# opens on it, under this label, and is saved back unchanged, rather than
# turning silently into a Tracker.
UNANALYSABLE_TRACKING_TYPES: dict[str, str] = {
    "CENTROPHOBISMTRACKER": "Centrophobism Tracker (cannot be analysed yet)",
}

_UNANALYSABLE_TIP = (
    "This config names a tracking type pyTrack cannot analyse yet: loading "
    "the experiment stops with \"Invalid tracking type\". It is kept as it "
    "is unless you choose another. Centrophobism is measured by the Paired "
    "Open Field Experiment.")

TRACKING_RIGS: list[tuple[str, str]] = [
    ("Small Arena", "small_arena"),
    ("Arena Max", "arena_max"),
    ("Colosseum", "colosseum"),
    ("Obscura", "obscura"),
    ("Movie", "movie"),
    ("DDrop", "ddrop"),
]

_RIG_LABELS: dict[str, str] = {value: label for label, value in TRACKING_RIGS}

# mm_per_pixel calibrations, read from the single source of truth in Parameters so
# the editor's placeholders cannot drift from what the analysis actually applies.
# A movie has no preset — the user must supply its calibration.
RIG_MM_PER_PIXEL: dict[str, float | None] = {
    **_ParametersMod.RIG_MM_PER_PIXEL,
    "movie": None,
}


#: Widest a Parameter-override field gets. Every value there is a few
#: characters; the placeholders ("required for 'movie' rig") set the floor.
_OVERRIDE_FIELD_WIDTH = 200

#: What each pairwise tracking type measures. A tracker follows identified
#: flies, so it has Encounters and the open-field measures; a counter has no
#: fly identity between frames — only the pair's distance (ADR-0014, -0015).
_PAIRWISE_MODES = {
    "PAIRWISEINTERACTIONTRACKER": "tracker",
    "PAIRWISEINTERACTIONCOUNTER": "counter",
}

#: The pairwise settings beside ``interaction_distances``: ``(yaml key,
#: rule, a counter uses it too)``. A ``nonneg`` setting switches off at 0.
_PAIRWISE_SETTINGS = (
    ("merge_distance_mm", "nonneg", True),
    ("encounter_hysteresis_mm", "nonneg", False),
    ("encounter_gap_s", "nonneg", False),
    ("encounter_min_s", "nonneg", False),
    ("wall_zone_mm", "positive", False),
    ("fly_length_mm", "positive", False),
    ("fly_width_mm", "positive", False),
)
_OPEN_FIELD_KEYS = ("wall_zone_mm", "fly_length_mm", "fly_width_mm")


def _clean_number(value):
    """Whole numbers as ints (8.0 -> 8). Interaction distances name summary
    columns (``PercentInteracting_8``): a replicate saved as ``8.0`` would
    produce ``PercentInteracting_8.0`` and stop lining up with its Project."""
    value = float(value)
    return int(value) if value == int(value) else value


def _number_list(text: str) -> list:
    """A comma-separated list of numbers, whole ones as ints. Raises ValueError."""
    return [_clean_number(part.strip()) for part in text.split(",") if part.strip()]


def _parse_cutoffs(text: str) -> list[int]:
    """Parse the facet-cutoff field into whole minutes.

    ``validation_errors`` and ``dump`` must agree on what is acceptable. They
    used to disagree — ``float()`` in the first, ``int()`` in the second — so a
    fractional cutoff passed validation and was then silently discarded, taking
    the previously saved value with it. Raises ``ValueError`` on bad input.
    """
    return [int(part.strip()) for part in text.split(",") if part.strip()]


def _parse_labels(text: str) -> list[str]:
    """Parse the phase-names field into a list of names (blank entries dropped)."""
    return [part.strip() for part in text.split(",") if part.strip()]


#: What the Data folder field is for (ADR-0018).
DATA_FOLDER_TOOLTIP = (
    "data_folder: — read this experiment's recording from another folder "
    "instead of its own data/.\n"
    "Leave it empty to use data/ as always.\n\n"
    "Write a path relative to this experiment's folder, with forward slashes, "
    "e.g. ../../runs/R-20261020-asmith-01/data. An absolute path works but is "
    "not portable.\n"
    "The folder is only ever read: analysis/, qc/ and the report are still "
    "written here.\n"
    "This experiment's own data/ must then be empty or absent, and no other "
    "experiment in the Project may read the same folder.")


def _section_label(text: str) -> QLabel:
    lbl = QLabel(text)
    font = QFont()
    font.setBold(True)
    lbl.setFont(font)
    return lbl


def _find_data(combo: QComboBox, value: str) -> int:
    """Locate an item by its userData (case-insensitive fallback for legacy YAML)."""
    for i in range(combo.count()):
        if combo.itemData(i) == value:
            return i
    needle = str(value).lower()
    for i in range(combo.count()):
        if str(combo.itemData(i)).lower() == needle:
            return i
    return -1


class _NoScrollComboBox(QComboBox):
    """QComboBox that ignores wheel events so the surrounding table scrolls
    instead of accidentally changing the selection when the user spins the
    wheel over the regions grid."""

    def wheelEvent(self, event):  # noqa: N802 — Qt API
        event.ignore()


def _style_label_combo(combo: QComboBox) -> None:
    """Make a combo's closed text left-aligned and wide enough for its longest item.

    qdarktheme's style draws non-editable combo text in a way that ignores
    ``text-align: left`` and right-justifies long values. Switching to an
    editable + read-only combo lets the internal QLineEdit honour alignment.
    """
    combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
    combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    combo.setEditable(True)
    le = combo.lineEdit()
    le.setReadOnly(True)
    le.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    # Strip the line-edit chrome so the combo still looks like a combo.
    le.setStyleSheet("background: transparent; border: none;")
    le.setFocusPolicy(Qt.FocusPolicy.NoFocus)


def _set_kind(combo: QComboBox, kind: str) -> None:
    """Choose *kind* in a Kind dropdown (kept as the file has it when it is
    not one of the offered kinds), without firing its signals."""
    combo.blockSignals(True)
    if kind and combo.findData(kind) < 0:
        combo.addItem(kind, kind)
    combo.setCurrentIndex(max(combo.findData(kind), 0))
    combo.blockSignals(False)


def _kind_combo(kind: str) -> QComboBox:
    combo = _NoScrollComboBox()
    combo.addItem("", "")
    for value in about_mod.FACTOR_KINDS:
        combo.addItem(value, value)
    _set_kind(combo, kind)
    combo.setToolTip("What kind of variable this factor is "
                     "(about.factors.<factor>.kind)")
    return combo


class GlobalTab(QWidget):
    # Emitted whenever the experimental-design factors change (name/levels
    # edited, row added/removed). Payload: {factor_name: [levels]}.
    factorsChanged = pyqtSignal(dict)
    # Emitted when the selected Experiment Type changes (including on load).
    experimentTypeChanged = pyqtSignal()
    # Emitted (with the canonical rig name) whenever the rig selection changes.
    rigChanged = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        # Calibration keys the user (or the file) supplied explicitly, as opposed
        # to values this tab auto-filled for a rig. Changing the rig dropdown may
        # only discard the latter — see _on_rig_changed.
        self._explicit_overrides: set[str] = set()

        outer = QVBoxLayout(self)
        outer.setAlignment(Qt.AlignmentFlag.AlignTop)

        help_row = QHBoxLayout()
        help_row.addStretch(1)
        help_row.addWidget(
            HelpButton("config_global", tooltip="Global settings help")
        )
        outer.addLayout(help_row)

        # Experiment type selector (Custom + registered types). Choosing a type
        # constrains the rig and fixes+hides the fields the type owns (ADR-0001).
        # The signal is connected at the end of __init__, after the widgets it
        # manipulates exist, so populating the combo here does not fire it early.
        ## These widgets belong to this tab's logic but are laid out on the
        ## Design tab (DesignTab), which puts them in its Experiment card.
        self.experiment_type = QComboBox()
        for _t in _et.available_experiment_types():
            self.experiment_type.addItem(_t.display_name, _t.name)
        _style_label_combo(self.experiment_type)
        self._type_summary = QLabel("")
        self._type_summary.setWordWrap(True)
        self._type_summary.setStyleSheet("color: palette(mid); font-style: italic;")

        self.tracking_type = QComboBox()
        for label, value in TRACKING_TYPES:
            self.tracking_type.addItem(label, value)
        _style_label_combo(self.tracking_type)

        self.tracking_rig = QComboBox()
        for label, value in TRACKING_RIGS:
            self.tracking_rig.addItem(label, value)
        self.tracking_rig.currentIndexChanged.connect(
            lambda _i: self._on_rig_changed(self.tracking_rig.currentData())
        )
        _style_label_combo(self.tracking_rig)

        # Where the recording is read from (ADR-0018). A top-level key, not a
        # global: one — the window writes it beside global:, never inside it.
        self.data_folder = QLineEdit()
        self.data_folder.setPlaceholderText("data/ (this experiment's own folder)")
        self.data_folder.setToolTip(DATA_FOLDER_TOOLTIP)
        data_row = QHBoxLayout()
        data_caption = QLabel("Data folder:")
        data_caption.setToolTip(DATA_FOLDER_TOOLTIP)
        data_row.addWidget(data_caption)
        data_row.addWidget(self.data_folder, 1)
        outer.addLayout(data_row)

        ## The design factors table is laid out on the Design tab; it is built
        ## here because this tab owns the factors (get_factors, load, dump).
        self.factors_table = QTableWidget(0, 3)
        self.factors_table.setHorizontalHeaderLabels(
            ["Factor", "Kind", "Levels (comma-separated)"])
        self.factors_table.itemChanged.connect(self._emit_factors_changed)
        m = self.factors_table.model()
        m.rowsInserted.connect(self._ensure_kind_combos)
        m.rowsInserted.connect(self._emit_factors_changed)
        m.rowsRemoved.connect(self._emit_factors_changed)

        outer.addSpacing(12)
        outer.addWidget(_section_label("Facet cutoffs (optional)"))

        facet_row = QHBoxLayout()
        self.use_facets = QCheckBox("Enable faceted analysis")
        self.use_facets.stateChanged.connect(self._on_facet_toggled)
        self.facet_cutoffs = QLineEdit()
        self.facet_cutoffs.setPlaceholderText("e.g. 10, 70")
        self.facet_cutoffs.setEnabled(False)
        facet_row.addWidget(self.use_facets)
        facet_row.addWidget(QLabel("Cutoffs (minutes):"))
        facet_row.addWidget(self.facet_cutoffs)
        outer.addLayout(facet_row)

        # Phase names: one per window (cutoffs + 1). Only meaningful when
        # faceting is on, so the field follows the checkbox's enabled state.
        label_row = QHBoxLayout()
        self._facet_labels_caption = QLabel("Phase names (optional):")
        self.facet_labels = QLineEdit()
        self.facet_labels.setPlaceholderText("e.g. Acclimation, Experiment, Cooldown")
        self.facet_labels.setEnabled(False)
        label_row.addWidget(self._facet_labels_caption)
        label_row.addWidget(self.facet_labels)
        outer.addLayout(label_row)

        # Quality criteria (ADR-0003): only shown for a type that has them
        # (Valence). Kept next to the facets because both are measured over
        # facet windows (the Primary Phase / the first phase).
        outer.addSpacing(12)
        self._exclusion_section = _section_label("Quality criteria")
        outer.addWidget(self._exclusion_section)
        excl_row = QHBoxLayout()
        self._min_transitions_caption = QLabel(
            "min_transitions (fewer during the primary phase excludes the fly; 0 = off):")
        self.min_transitions = QLineEdit()
        self.min_transitions.setPlaceholderText("e.g. 5")
        self.min_transitions.setMaximumWidth(80)
        excl_row.addWidget(self._min_transitions_caption)
        excl_row.addWidget(self.min_transitions)
        excl_row.addStretch()
        outer.addLayout(excl_row)

        flag_row = QHBoxLayout()
        self._min_movement_caption = QLabel(
            "min_movement (mm/min; slower flies in the first phase are flagged, not removed; 0 = off):")
        self.min_movement = QLineEdit()
        self.min_movement.setPlaceholderText("e.g. 140")
        self.min_movement.setMaximumWidth(80)
        flag_row.addWidget(self._min_movement_caption)
        flag_row.addWidget(self.min_movement)
        flag_row.addStretch()
        outer.addLayout(flag_row)

        valid_row = QHBoxLayout()
        self._min_valid_caption = QLabel(
            "min_valid_fraction (Pairs tracked for less of the primary phase "
            "are excluded, both flies; 0 = off):")
        self.min_valid_fraction = QLineEdit()
        self.min_valid_fraction.setPlaceholderText("e.g. 0.8")
        self.min_valid_fraction.setMaximumWidth(80)
        valid_row.addWidget(self._min_valid_caption)
        valid_row.addWidget(self.min_valid_fraction)
        valid_row.addStretch()
        outer.addLayout(valid_row)

        # Directional Hypotheses (ADR-0017): only for a type that runs the
        # Permutation Test, which is the only reader of them.
        outer.addSpacing(12)
        self._hypotheses_section = _section_label(
            "Directional Hypotheses (optional)")
        outer.addWidget(self._hypotheses_section)
        self.hypotheses = HypothesesEditor()
        outer.addWidget(self.hypotheses)

        outer.addSpacing(12)
        outer.addWidget(_section_label("Parameter overrides (leave blank to use rig defaults)"))

        ## Two columns of narrow fields, not one column of full-width ones:
        ## every value here is a handful of characters, and a text box the
        ## width of the window said otherwise while pushing the section to
        ## twice the height it needs.
        left = QFormLayout()
        right = QFormLayout()
        for form in (left, right):
            form.setFieldGrowthPolicy(
                QFormLayout.FieldGrowthPolicy.FieldsStayAtSizeHint)

        self.fps = QLineEdit()
        self.fps.setPlaceholderText("required for 'movie' rig")
        # textEdited (not textChanged) fires only for typing, so programmatic
        # setText during load/rig-change does not falsely mark an override.
        self.fps.textEdited.connect(lambda t: self._mark_override("fps", t))
        left.addRow("fps:", self.fps)

        self.mm_per_pixel = QLineEdit()
        self.mm_per_pixel.setPlaceholderText("required for 'movie' rig")
        self.mm_per_pixel.textEdited.connect(
            lambda t: self._mark_override("mm_per_pixel", t)
        )
        left.addRow("mm_per_pixel:", self.mm_per_pixel)

        self.speed_window = QLineEdit()
        self.speed_window.setPlaceholderText("default 1")
        left.addRow("speed_window_seconds:", self.speed_window)

        self.micromove_min = QLineEdit()
        self.micromove_min.setPlaceholderText("default 0.2")
        self.micromove_max = QLineEdit()
        self.micromove_max.setPlaceholderText("default 2")
        mmrow = QHBoxLayout()
        mmrow.setContentsMargins(0, 0, 0, 0)
        mmrow.addWidget(self.micromove_min)
        mmrow.addWidget(QLabel("–"))
        mmrow.addWidget(self.micromove_max)
        left.addRow("micromove_speed_mm_sec [min–max]:", mmrow)

        self.walking_speed = QLineEdit()
        self.walking_speed.setPlaceholderText("default 2")
        right.addRow("walking_speed_mm_sec:", self.walking_speed)

        self.sleep_threshold = QLineEdit()
        self.sleep_threshold.setPlaceholderText("default 5")
        right.addRow("sleep_threshold_min:", self.sleep_threshold)

        for field in (self.fps, self.mm_per_pixel, self.speed_window,
                      self.walking_speed, self.sleep_threshold):
            field.setMaximumWidth(_OVERRIDE_FIELD_WIDTH)
        for field in (self.fps, self.mm_per_pixel):
            ## These two carry a placeholder that says something ("0.145
            ## (Arena Max)"), so they get the room to say it.
            field.setMinimumWidth(_OVERRIDE_FIELD_WIDTH)
        for field in (self.micromove_min, self.micromove_max):
            ## Two to a row, so half the width each (less the dash).
            field.setMaximumWidth(_OVERRIDE_FIELD_WIDTH // 2)

        pcols = QHBoxLayout()
        pcols.addLayout(left)
        pcols.addSpacing(24)
        pcols.addLayout(right)
        ## The columns keep their natural width; the leftover goes here rather
        ## than stretching the fields back out.
        pcols.addStretch(1)
        outer.addLayout(pcols)

        self._build_pairwise_section(outer)
        outer.addStretch()

        ## The pairwise section follows the tracking type, which a Custom
        ## experiment changes directly and a typed one fixes.
        self.tracking_type.currentIndexChanged.connect(
            lambda _i: self._update_pairwise_section())

        # Apply initial placeholders for the default-selected rig
        # (currentIndexChanged does not fire for the initial selection).
        self._on_rig_changed(self.tracking_rig.currentData())

        # Now that every widget exists, wire the experiment-type selector and
        # apply the initial locking for the default (Custom) selection.
        self.experiment_type.currentIndexChanged.connect(
            lambda _i: self._on_experiment_type_changed()
        )
        self._on_experiment_type_changed()

    def current_experiment_type(self):
        """The selected ``ExperimentType`` instance."""
        return _et.get_experiment_type(self.experiment_type.currentData())

    # ---- pairwise analysis (ADR-0014, ADR-0015) -----------------------

    def _build_pairwise_section(self, outer) -> None:
        """The settings behind the pair-proximity and open-field measures,
        shown only for a pairwise tracking type. Blank = the default, which
        the placeholder states, read from Parameters so it cannot drift."""
        defaults = _ParametersMod.Parameters()
        self._pairwise_section = QWidget()
        box = QVBoxLayout(self._pairwise_section)
        box.setContentsMargins(0, 12, 0, 0)
        box.addWidget(_section_label("Pairwise analysis (leave blank to use the defaults)"))
        self._pairwise_note = QLabel("")
        self._pairwise_note.setWordWrap(True)
        self._pairwise_note.setStyleSheet("color: palette(mid); font-style: italic;")
        box.addWidget(self._pairwise_note)

        def _column(title):
            widget = QWidget()
            col = QVBoxLayout(widget)
            col.setContentsMargins(0, 0, 0, 0)
            col.addWidget(QLabel(title))
            form = QFormLayout()
            form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.FieldsStayAtSizeHint)
            col.addLayout(form)
            col.addStretch()
            return widget, form

        prox_widget, self._proximity_form = _column("Proximity and Encounters")
        self._open_field_widget, self._open_field_form = _column(
            "Open field (centrophobism, exploration)")

        self.interaction_distances = QLineEdit()
        self.interaction_distances.setMinimumWidth(_OVERRIDE_FIELD_WIDTH)
        self.interaction_distances.setMaximumWidth(_OVERRIDE_FIELD_WIDTH)
        self._proximity_form.addRow("interaction_distances (mm):", self.interaction_distances)

        self.pairwise_fields: dict[str, QLineEdit] = {}
        for key, _rule, _counter_too in _PAIRWISE_SETTINGS:
            field = QLineEdit()
            hint = f"default {getattr(defaults, key):g}"
            if key == "merge_distance_mm":
                hint += "  (0 = off)"
            field.setPlaceholderText(hint)
            field.setMaximumWidth(_OVERRIDE_FIELD_WIDTH)
            form = self._open_field_form if key in _OPEN_FIELD_KEYS else self._proximity_form
            form.addRow(f"{key}:", field)
            self.pairwise_fields[key] = field

        cols = QHBoxLayout()
        cols.addWidget(prox_widget)
        cols.addSpacing(24)
        cols.addWidget(self._open_field_widget)
        cols.addStretch(1)
        box.addLayout(cols)
        outer.addWidget(self._pairwise_section)

    def _pairwise_settings_in_use(self) -> list[str]:
        """The pairwise setting keys the current tracking type uses."""
        mode = self._pairwise_mode()
        if mode is None:
            return []
        return [key for key, _rule, counter_too in _PAIRWISE_SETTINGS
                if mode == "tracker" or counter_too]

    def _pairwise_errors(self) -> list[str]:
        """Field problems in the pairwise section — checked only for the
        settings the current tracking type uses, the ones dump() writes."""
        if self._pairwise_mode() is None:
            return []
        errors: list[str] = []
        idist = self.interaction_distances.text().strip()
        if idist:
            try:
                values = _number_list(idist)
            except ValueError:
                errors.append(f"Interaction distances: '{idist}' is not a "
                              "comma-separated list of numbers")
            else:
                if any(v <= 0 for v in values):
                    errors.append("Interaction distances: every distance must be "
                                  "greater than zero")
                if len(set(values)) != len(values):
                    errors.append("Interaction distances: each distance once")
        rules = {key: rule for key, rule, _counter_too in _PAIRWISE_SETTINGS}
        values: dict[str, float] = {}
        for key in self._pairwise_settings_in_use():
            text = self.pairwise_fields[key].text().strip()
            if not text:
                continue
            try:
                value = float(text)
            except ValueError:
                errors.append(f"{key}: '{text}' is not a number")
                continue
            if rules[key] == "positive" and value <= 0:
                errors.append(f"{key}: must be greater than zero")
            elif rules[key] == "nonneg" and value < 0:
                errors.append(f"{key}: must be zero or more (0 turns it off)")
            values[key] = value
        if "fly_width_mm" in self._pairwise_settings_in_use():
            defaults = _ParametersMod.Parameters()
            length = values.get("fly_length_mm", defaults.fly_length_mm)
            width = values.get("fly_width_mm", defaults.fly_width_mm)
            if width > length:
                errors.append("fly_width_mm: the body cannot be wider than it is "
                              "long (fly_length_mm)")
        return errors

    def _pairwise_mode(self) -> str | None:
        """``'tracker'``, ``'counter'``, or None for a non-pairwise type."""
        return _PAIRWISE_MODES.get(self.tracking_type.currentData())

    def _default_distances(self) -> list:
        """The interaction distances that apply when the field is blank: the
        Experiment Type's own default, else the Parameters default."""
        typed = self.current_experiment_type().parameter_defaults.get("interaction_distances")
        return list(typed) if typed else list(_ParametersMod.Parameters().interaction_distance_mm)

    def _update_pairwise_section(self) -> None:
        """Show the section for a pairwise type, and within it only what that
        type measures."""
        mode = self._pairwise_mode()
        self._pairwise_section.setVisible(mode is not None)
        if mode is None:
            return
        tracker = mode == "tracker"
        for key, _rule, counter_too in _PAIRWISE_SETTINGS:
            if key not in _OPEN_FIELD_KEYS:
                self._proximity_form.setRowVisible(self.pairwise_fields[key],
                                                   tracker or counter_too)
        self._open_field_widget.setVisible(tracker)
        self.interaction_distances.setPlaceholderText(
            "default " + ", ".join(f"{_clean_number(d)}" for d in self._default_distances()))
        self._pairwise_note.setText(
            "Interaction is the share of tracked time within each distance; a "
            "lost run bracketed by distances under merge_distance_mm is the "
            "two flies touching and counts as contact. Centrophobism and "
            "exploration take the ROI drawn in DTrack as the arena wall."
            if tracker else
            "A counter has no fly identity between frames, so only the pair's "
            "distance applies; Encounters and the open-field measures need "
            "the Pairwise Interaction Tracker.")

    def _set_rig_options(self, rigs) -> None:
        """Rebuild the rig combo to *rigs* (canonical names), keeping the current
        selection if it is still allowed."""
        keep = self.tracking_rig.currentData()
        self.tracking_rig.blockSignals(True)
        self.tracking_rig.clear()
        for value in rigs:
            self.tracking_rig.addItem(_RIG_LABELS.get(value, value), value)
        idx = _find_data(self.tracking_rig, keep)
        self.tracking_rig.setCurrentIndex(idx if idx >= 0 else 0)
        self.tracking_rig.blockSignals(False)
        self._on_rig_changed(self.tracking_rig.currentData())

    def _on_experiment_type_changed(self) -> None:
        """Apply the selected type's constraints: fix+disable owned fields,
        constrain the rig, and show a one-line type summary. Custom restores the
        full, unconstrained form."""
        t = self.current_experiment_type()
        custom = t.is_custom

        # Tracking type: fixed and disabled for a typed experiment.
        if not custom:
            idx = _find_data(self.tracking_type, t.tracking_type.name)
            if idx >= 0:
                self.tracking_type.setCurrentIndex(idx)
        self.tracking_type.setEnabled(custom)

        # Rig: constrained to the type's allowed set, else the full list.
        allowed = list(t.allowed_rigs) if t.allowed_rigs is not None \
            else [value for _label, value in TRACKING_RIGS]
        self._set_rig_options(allowed)

        # Facets: a type may fix them (disabled) or only default them (editable).
        facets_owned = "facet_cutoffs" in t.owned_keys()
        if t.facet_cutoffs is not None:
            self.use_facets.setChecked(True)
            self.facet_cutoffs.setText(", ".join(str(c) for c in t.facet_cutoffs))
            if t.phase_labels:
                self.facet_labels.setText(", ".join(t.phase_labels))
        if not t.has_phases:
            ## A DDrop trial lasts seconds (ADR-0022): validation refuses
            ## facet_cutoffs, so the form offers none.
            self.use_facets.setChecked(False)
            facets_owned = True
        self.use_facets.setEnabled(not facets_owned)
        self.facet_cutoffs.setEnabled(not facets_owned and self.use_facets.isChecked())
        self.facet_labels.setEnabled(self.use_facets.isChecked())

        # Quality criteria: each row visible only for a type that has the
        # criterion, pre-filled with the type default when empty.
        has_exclusion = t.default_min_transitions is not None
        has_flag = t.default_min_movement is not None
        has_valid = t.default_min_valid_fraction is not None
        self._exclusion_section.setVisible(has_exclusion or has_flag or has_valid)
        for w in (self._min_transitions_caption, self.min_transitions):
            w.setVisible(has_exclusion)
        for w in (self._min_movement_caption, self.min_movement):
            w.setVisible(has_flag)
        for w in (self._min_valid_caption, self.min_valid_fraction):
            w.setVisible(has_valid)
        if has_valid and not self.min_valid_fraction.text().strip():
            self.min_valid_fraction.setText(f"{t.default_min_valid_fraction:g}")
        elif not has_valid:
            self.min_valid_fraction.clear()
        if has_exclusion and not self.min_transitions.text().strip():
            self.min_transitions.setText(str(t.default_min_transitions))
        elif not has_exclusion:
            self.min_transitions.clear()
        if has_flag and not self.min_movement.text().strip():
            self.min_movement.setText(f"{t.default_min_movement:g}")
        elif not has_flag:
            self.min_movement.clear()

        # Directional Hypotheses: a type that does not run the Permutation
        # Test would never read them, so the section hides and drops them.
        has_hypotheses = bool(t.permutation_stats)
        self._hypotheses_section.setVisible(has_hypotheses)
        self.hypotheses.setVisible(has_hypotheses)
        if not has_hypotheses:
            self.hypotheses.set_hypotheses([])

        # Calibration overrides: disabled when the type forbids them on this rig.
        self._apply_calibration_lock()

        # Pairwise settings follow the (possibly just fixed) tracking type, and
        # the default distances shown follow the type.
        self._update_pairwise_section()

        # Summary chip for the owned/derived fields the user can no longer edit.
        if custom:
            self._type_summary.setText("")
        else:
            phases = (" · ".join(t.phase_labels) if t.phase_labels else "—") \
                if t.has_phases else "none (trials last seconds)"
            self._type_summary.setText(
                f"Fixed by {t.display_name}: tracking type "
                f"{t.tracking_type.name}; rig one of "
                f"{', '.join(t.allowed_rigs)}. Default phases: {phases}."
            )

        self.experimentTypeChanged.emit()

    def _mark_override(self, key: str, text: str) -> None:
        """Record (or forget) a calibration the user typed by hand."""
        if text.strip():
            self._explicit_overrides.add(key)
        else:
            self._explicit_overrides.discard(key)

    def _on_rig_changed(self, rig: str) -> None:
        movie = rig == "movie"
        if not movie:
            # Only a value this tab auto-filled may be discarded. A calibration
            # the user typed — or that came out of the file — is a deliberate
            # override: clearing it here dropped the key on the next save and
            # silently reverted the analysis to the rig preset.
            for key, widget in (("fps", self.fps), ("mm_per_pixel", self.mm_per_pixel)):
                if key not in self._explicit_overrides:
                    widget.clear()
        # A surviving override stays editable so the user can still revise or
        # remove it without switching the rig back to Movie.
        self.fps.setEnabled(movie or bool(self.fps.text().strip()))
        self.mm_per_pixel.setEnabled(movie or bool(self.mm_per_pixel.text().strip()))

        rig_label = _RIG_LABELS.get(rig, rig)
        if movie:
            self.fps.setPlaceholderText(f"required for '{rig_label}' rig")
            self.mm_per_pixel.setPlaceholderText(f"required for '{rig_label}' rig")
        else:
            self.fps.setPlaceholderText("auto-detected from data")
            mm = RIG_MM_PER_PIXEL.get(rig)
            self.mm_per_pixel.setPlaceholderText(
                f"{mm} ({rig_label} default)" if mm is not None else ""
            )
        ## A type may lock calibration on preset rigs only (Paired Open Field,
        ## ADR-0016), so the lock follows the rig as well as the type.
        self._apply_calibration_lock()

        self.rigChanged.emit(rig or "")

    def _apply_calibration_lock(self) -> None:
        """Clear and disable fps / mm_per_pixel when the selected Experiment
        Type does not let this rig override its calibration."""
        selector = getattr(self, "experiment_type", None)
        if selector is None:
            return  # still building: the type selector does not exist yet
        t = self.current_experiment_type()
        if t.is_custom or t.calibration_overridable(self.tracking_rig.currentData()):
            return
        for w in (self.fps, self.mm_per_pixel):
            w.clear()
            w.setEnabled(False)

    def _on_facet_toggled(self, state) -> None:
        self.facet_cutoffs.setEnabled(bool(state))
        # Names only make sense when there are phases to name; the cutoffs may
        # be fixed by the type, but the names always stay the user's to edit.
        self.facet_labels.setEnabled(bool(state))

    def _ensure_kind_combos(self, *_args) -> None:
        """Every row has a Kind dropdown, whoever inserted it."""
        for r in range(self.factors_table.rowCount()):
            if self.factors_table.cellWidget(r, 1) is None:
                self.factors_table.setCellWidget(r, 1, _kind_combo(""))

    def _add_factor_row(self) -> None:
        r = self.factors_table.rowCount()
        self.factors_table.insertRow(r)

    def _move_factor_row(self, step: int) -> None:
        """Move the selected factor row up (-1) or down (+1). The rows swap
        contents (name, kind, levels) and the selection follows."""
        rows = sorted({idx.row() for idx in self.factors_table.selectedIndexes()})
        table = self.factors_table
        if len(rows) != 1:
            return
        a, b = rows[0], rows[0] + step
        if not 0 <= b < table.rowCount():
            return
        self._ensure_kind_combos()
        table.blockSignals(True)
        try:
            for column in (0, 2):
                first, second = table.item(a, column), table.item(b, column)
                one = first.text() if first else ""
                two = second.text() if second else ""
                table.setItem(a, column, QTableWidgetItem(two))
                table.setItem(b, column, QTableWidgetItem(one))
            ca, cb = table.cellWidget(a, 1), table.cellWidget(b, 1)
            ka, kb = ca.currentData() or "", cb.currentData() or ""
            _set_kind(ca, kb)
            _set_kind(cb, ka)
        finally:
            table.blockSignals(False)
        table.selectRow(b)
        self._emit_factors_changed()

    def _remove_factor_row(self) -> None:
        rows = {idx.row() for idx in self.factors_table.selectedIndexes()}
        for r in sorted(rows, reverse=True):
            self.factors_table.removeRow(r)

    def get_factors(self) -> dict[str, list[str]]:
        """Return the current factor → levels mapping (in row order)."""
        result: dict[str, list[str]] = {}
        for r in range(self.factors_table.rowCount()):
            name_item = self.factors_table.item(r, 0)
            levels_item = self.factors_table.item(r, 2)
            name = name_item.text().strip() if name_item else ""
            if not name:
                continue
            levels = [
                lvl.strip()
                for lvl in (levels_item.text() if levels_item else "").split(",")
                if lvl.strip()
            ]
            result[name] = levels
        return result

    def _emit_factors_changed(self, *_args) -> None:
        self.factorsChanged.emit(self.get_factors())

    def add_levels(self, added: dict[str, list[str]]) -> None:
        """Add *added* (factor → levels) to the design: new levels at the
        end of a factor's own, a new factor as a new row. One
        ``factorsChanged`` follows, not one per cell."""
        if not added:
            return
        rows = {}
        for r in range(self.factors_table.rowCount()):
            item = self.factors_table.item(r, 0)
            if item is not None and item.text().strip():
                rows[item.text().strip()] = r
        have = self.get_factors()
        self.factors_table.blockSignals(True)
        self.factors_table.model().blockSignals(True)
        try:
            for factor, levels in added.items():
                merged = list(have.get(factor, []))
                merged += [level for level in levels if level not in merged]
                r = rows.get(factor)
                if r is None:
                    r = self.factors_table.rowCount()
                    self.factors_table.insertRow(r)
                    self.factors_table.setItem(r, 0, QTableWidgetItem(factor))
                self.factors_table.setItem(r, 2, QTableWidgetItem(", ".join(merged)))
        finally:
            self.factors_table.model().blockSignals(False)
            self.factors_table.blockSignals(False)
        self._ensure_kind_combos()
        self._emit_factors_changed()

    def _offer_unanalysable_tracking_type(self, value) -> None:
        """List *value* only if it is a tracking type pyTrack cannot analyse
        that this config names, and drop one an earlier config added."""
        offered = {v for _label, v in TRACKING_TYPES}
        for i in reversed(range(self.tracking_type.count())):
            if self.tracking_type.itemData(i) not in offered:
                self.tracking_type.removeItem(i)
        key = str(value).upper() if value is not None else ""
        if key in UNANALYSABLE_TRACKING_TYPES:
            self.tracking_type.addItem(UNANALYSABLE_TRACKING_TYPES[key], key)
            self.tracking_type.setItemData(
                self.tracking_type.count() - 1, _UNANALYSABLE_TIP,
                Qt.ItemDataRole.ToolTipRole)

    def load(self, config: dict) -> None:
        g = config.get("global", {})
        value = config.get("data_folder")
        self.data_folder.setText("" if value is None else str(value))

        # Experiment type first — setting it applies the field constraints, so
        # the owned fields below are already fixed/disabled for a typed config.
        t = _et.get_experiment_type(g.get("experiment_type"))
        idx = _find_data(self.experiment_type, t.name)
        self.experiment_type.setCurrentIndex(idx if idx >= 0 else 0)
        self._on_experiment_type_changed()  # idempotent; covers "index unchanged"

        # Tracking type: from the yaml only for a Custom experiment; a typed one
        # takes it from the type (already set above, and disabled).
        tt = g.get("tracking_type", "TRACKER") if t.tracking_type is None else None
        self._offer_unanalysable_tracking_type(tt)
        if tt is not None:
            self.tracking_type.setCurrentIndex(max(_find_data(self.tracking_type, tt), 0))

        # A calibration present in the file is an explicit choice, whatever the
        # rig says; record it before the rig change can decide to clear it.
        self._explicit_overrides = {
            key for key in ("fps", "mm_per_pixel")
            if str(g.get(key, "")).strip()
        }

        rig = g.get("tracking_rig", "")
        self.tracking_rig.setCurrentIndex(max(_find_data(self.tracking_rig, rig), 0))

        self.factors_table.setRowCount(0)
        for name, levels in g.get("experimental_design_factors", {}).items():
            r = self.factors_table.rowCount()
            self.factors_table.insertRow(r)
            self.factors_table.setItem(r, 0, QTableWidgetItem(name))
            self.factors_table.setItem(r, 2, QTableWidgetItem(", ".join(str(l) for l in levels)))

        # Facets: read from the yaml unless the type fixes them (owns the key).
        # A type may still supply a default when the yaml has none (e.g. Valence).
        if "facet_cutoffs" not in t.owned_keys():
            cutoffs = g.get("facet_cutoffs")
            if cutoffs is None and t.facet_cutoffs is not None:
                cutoffs = list(t.facet_cutoffs)
            if cutoffs:
                self.use_facets.setChecked(True)
                self.facet_cutoffs.setText(", ".join(str(c) for c in cutoffs))
            else:
                self.use_facets.setChecked(False)
                self.facet_cutoffs.clear()

        # Directional Hypotheses: the yaml's, for a type that reads them;
        # always set or cleared so a previous file's never leak through.
        self.hypotheses.set_hypotheses(
            g.get("hypotheses") if t.permutation_stats else [])

        # Quality criteria: the yaml's values, else the type defaults.
        if t.default_min_transitions is not None:
            self.min_transitions.setText(
                str(g.get("min_transitions", t.default_min_transitions)))
        else:
            self.min_transitions.clear()
        if t.default_min_movement is not None:
            self.min_movement.setText(
                f"{float(g.get('min_movement', t.default_min_movement)):g}")
        else:
            self.min_movement.clear()

        # Phase names: the yaml's, else the type's defaults when they name every
        # window of the effective cutoffs; else cleared (never carried over from
        # a previously loaded file).
        labels = g.get("facet_labels")
        if labels:
            self.facet_labels.setText(", ".join(str(l) for l in labels))
        else:
            effective = g.get("facet_cutoffs")
            if effective is None and t.facet_cutoffs is not None:
                effective = list(t.facet_cutoffs)
            if (self.use_facets.isChecked() and effective and t.phase_labels
                    and len(t.phase_labels) == len(effective) + 1):
                self.facet_labels.setText(", ".join(t.phase_labels))
            else:
                self.facet_labels.clear()

        self.fps.setText(str(g["fps"]) if "fps" in g else "")
        self.mm_per_pixel.setText(str(g["mm_per_pixel"]) if "mm_per_pixel" in g else "")
        self.speed_window.setText(str(g["speed_window_seconds"]) if "speed_window_seconds" in g else "")
        ## Every field is set or cleared — never left holding the previously
        ## opened file's value, which the next save would write into this one.
        mm = g.get("micromove_speed_mm_sec")
        has_mm = isinstance(mm, (list, tuple)) and len(mm) == 2
        self.micromove_min.setText(str(mm[0]) if has_mm else "")
        self.micromove_max.setText(str(mm[1]) if has_mm else "")
        self.walking_speed.setText(str(g["walking_speed_mm_sec"]) if "walking_speed_mm_sec" in g else "")
        self.sleep_threshold.setText(str(g["sleep_threshold_min"]) if "sleep_threshold_min" in g else "")
        idist = g.get("interaction_distances")
        try:
            self.interaction_distances.setText(
                ", ".join(f"{_clean_number(d)}" for d in idist) if idist else "")
        except (TypeError, ValueError):
            self.interaction_distances.setText(", ".join(str(d) for d in idist))
        for key, field in self.pairwise_fields.items():
            value = g.get(key)
            try:
                field.setText("" if value is None else f"{_clean_number(value)}")
            except (TypeError, ValueError):
                field.setText(str(value))   # shown as typed; validation flags it
        if t.default_min_valid_fraction is not None:
            self.min_valid_fraction.setText(
                f"{float(g.get('min_valid_fraction', t.default_min_valid_fraction)):g}")
        else:
            self.min_valid_fraction.clear()

        # Refresh the calibration placeholders / enabled state last, so it sees
        # the values just loaded rather than the previous file's. Doing it here
        # also covers the case where the rig index did not change and
        # currentIndexChanged therefore never fired.
        self._on_rig_changed(self.tracking_rig.currentData())

    # Keys this tab owns. The window uses these to tell "the user cleared this
    # field" apart from "this key was hand-added and is none of our business".
    _OWNED_KEYS = (
        "experiment_type",
        "tracking_type",
        "tracking_rig",
        "experimental_design_factors",
        "facet_cutoffs",
        "facet_labels",
        "min_transitions",
        "min_movement",
        "min_valid_fraction",
        "hypotheses",
        "fps",
        "mm_per_pixel",
        "speed_window_seconds",
        "walking_speed_mm_sec",
        "sleep_threshold_min",
        "micromove_speed_mm_sec",
        "interaction_distances",
        *(key for key, _rule, _counter_too in _PAIRWISE_SETTINGS),
    )

    def data_folder_value(self) -> str:
        """The top-level ``data_folder:`` to write, or ``""`` for none."""
        return self.data_folder.text().strip()

    def owned_keys(self) -> tuple[str, ...]:
        """The ``global:`` keys this tab is responsible for."""
        return self._OWNED_KEYS

    def validation_errors(self) -> list[str]:
        """Field-level problems that must be fixed before the config can be saved.

        A malformed number used to be dropped on the floor by ``dump()``, so the
        value silently vanished from the saved file and the analysis quietly ran
        with a rig default instead.
        """
        errors: list[str] = []

        def _check_number(label, text, *, positive=False):
            text = text.strip()
            if not text:
                return
            try:
                value = float(text)
            except ValueError:
                errors.append(f"{label}: '{text}' is not a number")
                return
            if positive and value <= 0:
                errors.append(f"{label}: must be greater than zero")

        _check_number("FPS", self.fps.text())
        _check_number("mm per pixel", self.mm_per_pixel.text(), positive=True)
        _check_number("Speed window (s)", self.speed_window.text(), positive=True)
        _check_number("Walking speed (mm/s)", self.walking_speed.text())
        _check_number("Sleep threshold (min)", self.sleep_threshold.text())

        mn, mx = self.micromove_min.text().strip(), self.micromove_max.text().strip()
        if bool(mn) != bool(mx):
            errors.append("Micro-move speed: set both the minimum and the maximum, or neither")
        elif mn and mx:
            try:
                if float(mn) >= float(mx):
                    errors.append("Micro-move speed: the minimum must be below the maximum")
            except ValueError:
                errors.append(f"Micro-move speed: '{mn}, {mx}' is not a pair of numbers")

        if self.use_facets.isChecked():
            text = self.facet_cutoffs.text().strip()
            if not text:
                errors.append("Facet cutoffs: enter at least one minute boundary, or untick faceting")
            else:
                try:
                    # dump() writes whole minutes, so validation has to accept
                    # exactly what dump() can serialise. Parsing with float()
                    # here let '10.5' through, and dump() then dropped the key.
                    values = _parse_cutoffs(text)
                except ValueError:
                    errors.append(
                        f"Facet cutoffs: '{text}' must be whole minutes, comma-separated (e.g. 10, 70)"
                    )
                else:
                    if sorted(values) != values:
                        errors.append("Facet cutoffs: values must increase from left to right")
                    if len(set(values)) != len(values):
                        errors.append("Facet cutoffs: values must be distinct")
                    names = _parse_labels(self.facet_labels.text())
                    if names and len(names) != len(values) + 1:
                        errors.append(
                            f"Phase names: {len(values)} cutoffs create "
                            f"{len(values) + 1} phases, so give {len(values) + 1} "
                            f"names (or none) — got {len(names)}")

        errors += self._pairwise_errors()

        t = self.current_experiment_type()
        if t.default_min_valid_fraction is not None:
            text = self.min_valid_fraction.text().strip()
            if text:
                try:
                    if not 0 <= float(text) <= 1:
                        raise ValueError
                except ValueError:
                    errors.append(
                        f"min_valid_fraction: '{text}' must be a number from 0 to 1 "
                        f"(0 turns the exclusion off)")
        if t.default_min_transitions is not None:
            text = self.min_transitions.text().strip()
            if text:
                try:
                    value = float(text)
                    if value < 0 or value != int(value):
                        raise ValueError
                except ValueError:
                    errors.append(
                        f"min_transitions: '{text}' must be a whole number ≥ 0 "
                        f"(0 turns the exclusion off)")
        if t.default_min_movement is not None:
            text = self.min_movement.text().strip()
            if text:
                try:
                    if float(text) < 0:
                        raise ValueError
                except ValueError:
                    errors.append(
                        f"min_movement: '{text}' must be a number ≥ 0 in mm/min "
                        f"(0 turns the flagging off)")

        if t.permutation_stats:
            errors += [f"Directional Hypotheses: {p}"
                       for p in self.hypotheses.problems(
                           self.get_factors(), self._phase_labels_now(t))]

        if self.tracking_rig.currentData() == "movie":
            for label, widget in (("FPS", self.fps), ("mm per pixel", self.mm_per_pixel)):
                if not widget.text().strip():
                    errors.append(f"{label}: required when the rig is Movie (there is no preset to fall back on)")

        return errors

    def _phase_labels_now(self, t) -> list[str]:
        """The phase names the form's current facets produce — what a
        Directional Hypothesis's phases must name."""
        g: dict = {}
        if self.use_facets.isChecked():
            try:
                g["facet_cutoffs"] = _parse_cutoffs(self.facet_cutoffs.text())
            except ValueError:
                pass
            names = _parse_labels(self.facet_labels.text())
            if names:
                g["facet_labels"] = names
        return t.phase_labels_for_config(g)

    def dump(self) -> dict:
        g = {
            "tracking_type": self.tracking_type.currentData(),
            "tracking_rig": self.tracking_rig.currentData(),
        }

        factors: dict[str, list[str]] = {}
        for r in range(self.factors_table.rowCount()):
            name_item = self.factors_table.item(r, 0)
            levels_item = self.factors_table.item(r, 2)
            if name_item and name_item.text().strip():
                levels = [
                    l.strip()
                    for l in (levels_item.text() if levels_item else "").split(",")
                    if l.strip()
                ]
                factors[name_item.text().strip()] = levels
        if factors:
            g["experimental_design_factors"] = factors

        if self.use_facets.isChecked() and self.facet_cutoffs.text().strip():
            # No `except ValueError: pass` here. validation_errors() uses the
            # same parser and blocks the save, so anything that reaches this
            # point parses; swallowing the error instead deleted the key.
            g["facet_cutoffs"] = _parse_cutoffs(self.facet_cutoffs.text())
            names = _parse_labels(self.facet_labels.text())
            if names:
                g["facet_labels"] = names

        def _float(w):
            t = w.text().strip()
            return float(t) if t else None

        for key, fn, widget in [
            ("fps", _float, self.fps),
            ("mm_per_pixel", _float, self.mm_per_pixel),
            ("speed_window_seconds", _float, self.speed_window),
            ("walking_speed_mm_sec", _float, self.walking_speed),
            ("sleep_threshold_min", _float, self.sleep_threshold),
        ]:
            v = fn(widget)
            if v is not None:
                g[key] = v

        mn, mx = self.micromove_min.text().strip(), self.micromove_max.text().strip()
        if mn and mx:
            try:
                g["micromove_speed_mm_sec"] = [float(mn), float(mx)]
            except ValueError:
                pass

        ## Pairwise settings: written only for a pairwise type, and only the
        ## ones it uses — a setting the analysis never reads is not left in the
        ## file to suggest otherwise. Whole numbers stay whole (_clean_number).
        if self._pairwise_mode() is not None:
            idist = self.interaction_distances.text().strip()
            if idist:
                try:
                    g["interaction_distances"] = _number_list(idist)
                except ValueError:
                    pass  # validation_errors() blocks the save first
            for key in self._pairwise_settings_in_use():
                text = self.pairwise_fields[key].text().strip()
                if text:
                    try:
                        g[key] = _clean_number(text)
                    except ValueError:
                        pass  # validation_errors() blocks the save first

        # Experiment Type: a typed config names its type and omits the fields the
        # type owns (they are derived, ADR-0001). A Custom config carries no
        # experiment_type key at all (absence == Custom), so existing files are
        # unchanged.
        t = self.current_experiment_type()
        if t.is_custom:
            g.pop("experiment_type", None)
        else:
            g["experiment_type"] = t.name
            for key in t.owned_keys(g.get("tracking_rig")):
                g.pop(key, None)

        ## Quality criteria: written only for a type that has them. An empty
        ## field falls back to the type default at load, so nothing is written
        ## for it.
        if t.default_min_transitions is not None:
            text = self.min_transitions.text().strip()
            if text:
                try:
                    g["min_transitions"] = int(float(text))
                except ValueError:
                    pass  # validation_errors() blocks the save first
        if t.default_min_movement is not None:
            text = self.min_movement.text().strip()
            if text:
                try:
                    value = float(text)
                    g["min_movement"] = int(value) if value == int(value) else value
                except ValueError:
                    pass  # validation_errors() blocks the save first
        if t.default_min_valid_fraction is not None:
            text = self.min_valid_fraction.text().strip()
            if text:
                try:
                    g["min_valid_fraction"] = _clean_number(text)
                except ValueError:
                    pass  # validation_errors() blocks the save first
        ## Directional Hypotheses: written only when declared, for a type
        ## that reads them (ADR-0017).
        if t.permutation_stats:
            hypotheses = self.hypotheses.hypotheses()
            if hypotheses:
                g["hypotheses"] = hypotheses

        return {"global": g}


class TrackingRegionsTab(QWidget):
    """Regions table with one dropdown column per experimental-design factor.

    Columns are rebuilt whenever ``GlobalTab.factorsChanged`` fires. The on-disk
    YAML format is unchanged (``experimental_factors`` is a comma-joined string);
    we map each token to whichever factor's levels it belongs to on load, and
    re-join in factor declaration order on dump.

    The last two columns, Removed and Reason, are not the config's: they are
    this replicate's ``removed_regions.yaml`` (ADR-0010, ADR-0021), which the
    window saves beside the config's own save. They are kept by region name,
    not by row, so they outlive every rebuild of the rows. A declared region
    with no row (deleted, renamed, or never in the design) is kept as it is
    and listed under the table.
    """

    _FIXED_LEFT = 1   # "Region name"
    _FIXED_RIGHT = 4  # "X multiplier", "Y multiplier", "Removed", "Reason"

    def __init__(self, global_tab: GlobalTab):
        super().__init__()
        self._global_tab = global_tab
        # Current factor → levels mapping driving the dynamic columns.
        self._factors: dict[str, list[str]] = {}
        # The tracking_regions section as loaded, keyed by region name. dump()
        # merges over these so per-region keys this tab does not render
        # (``notes:``, anything hand-added) survive a load/save round trip.
        self._loaded_regions: dict[str, dict] = {}
        ## The replicate's removed regions (ADR-0021). The folder is the one
        ## the window was opened on, which for a replicate reading its
        ## recording's config (ADR-0020) is not the config's folder.
        self._removals_dir: str | None = None
        self._removals_refusal = removals.edit_refusal(None)
        #: Region → reason as read, and as the table has it now ("" while
        #: ticked with nothing typed, saved as Undefined).
        self._removed_at_load: dict[str, str] = {}
        self._removed: dict[str, str] = {}
        #: True while cells are being set from :attr:`_removed`, so the
        #: itemChanged that causes is not taken for an edit.
        self._rendering = False

        layout = QVBoxLayout(self)

        info_row = QHBoxLayout()
        info = QLabel(
            "Each row is one tracking region (tube/well). "
            "Pick a level for every experimental-design factor defined on the Design tab."
        )
        info.setWordWrap(True)
        info_row.addWidget(info, 1)
        info_row.addWidget(
            HelpButton("config_regions", tooltip="Tracking and counting regions")
        )
        layout.addLayout(info_row)

        btn_row = QHBoxLayout()
        add_btn = QPushButton("Add region")
        add_btn.clicked.connect(lambda: self._add_row())
        ## Not "Remove": that word is the Removed column's, which leaves the
        ## region in the design and its flies out of the analysis.
        rm_btn = QPushButton("Delete selected")
        rm_btn.setToolTip(
            "Delete the selected regions from this config. To leave a region's "
            "flies out of the analysis instead, tick Removed.")
        rm_btn.clicked.connect(self._remove_row)
        self.count_spin = QSpinBox()
        self.count_spin.setRange(1, 200)
        self.count_spin.setValue(24)
        bulk_btn = QPushButton("Generate N regions")
        bulk_btn.clicked.connect(self._bulk_generate)
        ## The plate as recorded: the region names in the DTrack export's ROI
        ## sheet. The window supplies the source (it knows where the config
        ## lives); without one the button stays hidden.
        self.regions_source = None
        self.from_data_btn = QPushButton("From data")
        self.from_data_btn.setToolTip(
            "Use the tracking regions in this experiment's DTrack export "
            "(data/*.xlsx, ROI sheet). Regions already here keep their "
            "treatments.")
        self.from_data_btn.clicked.connect(self.fill_from_data)
        self.from_data_btn.setVisible(False)
        ## The window does the import and export: they reach the design
        ## factors and, for a DDrop experiment, the Trials tab too.
        self.import_btn = QPushButton("Import design CSV…")
        self.import_btn.setToolTip(
            "Fill the treatments (and a DDrop experiment's trials and flies) "
            "from a CSV: the R code's ExpDesign.csv (TrackingRegion, Treatment, "
            "Run, Fly), or one column per design factor.")
        self.export_btn = QPushButton("Export design CSV…")
        self.export_btn.setToolTip(
            "Write the design as a CSV, one column per factor: a template to "
            "fill in a spreadsheet and import again.")
        btn_row.addWidget(add_btn)
        btn_row.addWidget(rm_btn)
        btn_row.addWidget(self.from_data_btn)
        btn_row.addWidget(self.import_btn)
        btn_row.addWidget(self.export_btn)
        btn_row.addStretch()
        btn_row.addWidget(QLabel("N:"))
        btn_row.addWidget(self.count_spin)
        btn_row.addWidget(bulk_btn)
        layout.addLayout(btn_row)

        self.table = QTableWidget(0, self._FIXED_LEFT + self._FIXED_RIGHT)
        self.table.itemChanged.connect(self._on_item_changed)
        layout.addWidget(self.table)
        self.removals_note = QLabel("")
        self.removals_note.setWordWrap(True)
        self.removals_note.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.removals_note)

        # Pull initial factor list (will be empty until GlobalTab loads), then
        # listen for changes so columns track factor edits live.
        self._factors = self._global_tab.get_factors()
        self._apply_columns()
        self._global_tab.factorsChanged.connect(self._on_factors_changed)

    # ------------------------------------------------------------------
    # Column management
    # ------------------------------------------------------------------

    def _factor_names(self) -> list[str]:
        return list(self._factors.keys())

    def _x_col(self) -> int:
        return self._FIXED_LEFT + len(self._factors)

    def _y_col(self) -> int:
        return self._x_col() + 1

    def _removed_col(self) -> int:
        return self._y_col() + 1

    def _reason_col(self) -> int:
        return self._y_col() + 2

    def _apply_columns(self) -> None:
        """Set the table headers + resize modes for the current factor list."""
        headers = (["Region name"] + self._factor_names()
                   + ["X multiplier", "Y multiplier", "Removed", "Reason"])
        self.table.setColumnCount(len(headers))
        self.table.setHorizontalHeaderLabels(headers)
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        for i in range(len(self._factors)):
            h.setSectionResizeMode(self._FIXED_LEFT + i, QHeaderView.ResizeMode.Stretch)
        h.setSectionResizeMode(self._x_col(), QHeaderView.ResizeMode.ResizeToContents)
        h.setSectionResizeMode(self._y_col(), QHeaderView.ResizeMode.ResizeToContents)
        h.setSectionResizeMode(self._removed_col(), QHeaderView.ResizeMode.ResizeToContents)
        h.setSectionResizeMode(self._reason_col(), QHeaderView.ResizeMode.Stretch)
        tips = {
            self._removed_col(): (
                "Tick to leave every fly in this region out of the analysis: "
                "death, escape, an empty well. Saved to removed_regions.yaml in "
                "this replicate's folder, not to the config."),
            self._reason_col(): (
                "Why the region was removed, in your own words. Left blank, "
                "it is saved as Undefined."),
        }
        for col, tip in tips.items():
            header_item = self.table.horizontalHeaderItem(col)
            if header_item is not None:
                header_item.setToolTip(tip)

    def _on_factors_changed(self, factors: dict[str, list[str]]) -> None:
        """Rebuild columns + cells when the Design tab's factors change."""
        # Snapshot using the *old* factor list, then swap and re-render.
        snapshot = self._snapshot_rows()
        self._factors = factors
        self._apply_columns()
        self.table.setRowCount(0)
        for row in snapshot:
            self._add_row(
                name=row["name"],
                factor_values=row["factors"],
                x=row["x"],
                y=row["y"],
                extra_factors=row["extras"],
            )

    def _snapshot_rows(self) -> list[dict]:
        """Capture current row state, keyed by factor name (so renames drop cleanly)."""
        rows: list[dict] = []
        prev_factor_names = self._factor_names()
        prev_x = self._FIXED_LEFT + len(prev_factor_names)
        prev_y = prev_x + 1
        for r in range(self.table.rowCount()):
            name_item = self.table.item(r, 0)
            name = name_item.text() if name_item else ""
            factor_values: dict[str, str] = {}
            for i, fname in enumerate(prev_factor_names):
                w = self.table.cellWidget(r, self._FIXED_LEFT + i)
                if w is not None:
                    factor_values[fname] = w.currentText()
            xw = self.table.cellWidget(r, prev_x)
            yw = self.table.cellWidget(r, prev_y)
            rows.append({
                "name": name,
                "factors": factor_values,
                "extras": list(name_item.data(Qt.ItemDataRole.UserRole) or []) if name_item else [],
                "x": xw.currentText() if xw else "1",
                "y": yw.currentText() if yw else "1",
            })
        return rows

    # ------------------------------------------------------------------
    # Row helpers
    # ------------------------------------------------------------------

    def _add_row(
        self,
        name: str = "",
        factor_values: dict[str, str] | None = None,
        x: str | int = 1,
        y: str | int = 1,
        extra_factors: list[str] | None = None,
    ) -> None:
        ## None means a brand-new row (Add, Generate, a rig's plate): give it
        ## the design's only treatment when there is just one. A row being
        ## loaded or re-rendered passes a dict and keeps exactly what it had —
        ## a blank there may be a deliberately empty well.
        if factor_values is None:
            factor_values = _et.sole_treatment(self._factors)
        r = self.table.rowCount()
        self.table.insertRow(r)
        name_item = QTableWidgetItem(name or f"T_{r}")
        # Factor tokens with no column of their own ride along on the row so
        # they survive both a column rebuild and the save.
        name_item.setData(Qt.ItemDataRole.UserRole, list(extra_factors or []))
        self.table.setItem(r, 0, name_item)
        for i, (fname, levels) in enumerate(self._factors.items()):
            combo = _NoScrollComboBox()
            combo.addItem("")  # blank = unset
            combo.addItems([str(l) for l in levels])
            current = factor_values.get(fname, "")
            idx = combo.findText(current, Qt.MatchFlag.MatchFixedString)
            combo.setCurrentIndex(idx if idx >= 0 else 0)
            self.table.setCellWidget(r, self._FIXED_LEFT + i, combo)
        xc = _NoScrollComboBox()
        xc.addItems(["1", "-1"])
        xc.setCurrentText(str(x))
        yc = _NoScrollComboBox()
        yc.addItems(["1", "-1"])
        yc.setCurrentText(str(y))
        self.table.setCellWidget(r, self._x_col(), xc)
        self.table.setCellWidget(r, self._y_col(), yc)
        self._render_removal(r)
        self._show_removals_note()

    def _remove_row(self) -> None:
        rows = {idx.row() for idx in self.table.selectedIndexes()}
        for r in sorted(rows, reverse=True):
            self.table.removeRow(r)
        ## A deleted region's removal is not this button's to drop: it is
        ## kept, and listed under the table.
        self._show_removals_note()

    # ------------------------------------------------------------------
    # Removed regions (ADR-0021)
    # ------------------------------------------------------------------

    def set_removals_location(self, experiment_dir) -> None:
        """Read the removed regions of the replicate in *experiment_dir*
        (None while the window has no folder) and show them.

        A folder the window must not write (a labdata run folder, or one whose
        file cannot be read: :func:`removals.edit_refusal`) still shows what
        it declares, with the columns greyed out and the reason underneath.
        """
        self._removals_dir = None if experiment_dir is None else str(experiment_dir)
        self._removals_refusal = removals.edit_refusal(self._removals_dir)
        declared = (removals.read_removals(self._removals_dir)
                    if self._removals_dir is not None else {})
        self._removed_at_load = dict(declared)
        self._removed = dict(declared)
        for row in range(self.table.rowCount()):
            self._render_removal(row)
        self._show_removals_note()

    def removed_regions(self) -> dict[str, str]:
        """Region → reason as the table has it now, as it would be saved."""
        return removals.normalized(self._removed)

    def removals_changed(self) -> bool:
        """True when the table's removals differ from what was read."""
        return (not self._removals_refusal
                and self.removed_regions() != removals.normalized(self._removed_at_load))

    def save_removals(self) -> str:
        """Write this table's removal edits to the replicate's
        ``removed_regions.yaml``, over the file as it is now, and show the
        result. Returns a line for the save message, or ``""`` when there
        was nothing to save. Raises ``OSError`` or ``ValueError``.
        """
        if not self.removals_changed():
            return ""
        merged = removals.update_removals(
            self._removals_dir, self._removed_at_load, self._removed)
        self._removed_at_load = dict(merged)
        self._removed = dict(merged)
        for row in range(self.table.rowCount()):
            self._render_removal(row)
        self._show_removals_note()
        path = removals.removals_path(self._removals_dir)
        if not merged:
            return f"No region is removed now, so {path} was deleted."
        return f"Removed regions ({len(merged)}) saved to:\n{path}"

    def _row_name(self, row: int) -> str:
        item = self.table.item(row, 0)
        return item.text().strip() if item else ""

    def _render_removal(self, row: int) -> None:
        """Set the row's Removed and Reason cells from :attr:`_removed`.

        Existing cells are updated, never replaced: this also runs from
        itemChanged, whose item must outlive the slot.
        """
        name = self._row_name(row)
        ticked = bool(name) and name in self._removed
        editable = bool(name) and not self._removals_refusal
        self._rendering = True
        try:
            check = self.table.item(row, self._removed_col())
            if check is None:
                check = QTableWidgetItem()
                self.table.setItem(row, self._removed_col(), check)
            flags = Qt.ItemFlag.ItemIsSelectable
            if editable:
                flags |= Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable
            check.setFlags(flags)
            check.setCheckState(Qt.CheckState.Checked if ticked
                                else Qt.CheckState.Unchecked)

            reason = self.table.item(row, self._reason_col())
            if reason is None:
                reason = QTableWidgetItem()
                self.table.setItem(row, self._reason_col(), reason)
            ## Only a ticked region has a reason to edit.
            flags = Qt.ItemFlag.ItemIsSelectable
            if editable and ticked:
                flags |= Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsEditable
            reason.setFlags(flags)
            reason.setText(self._removed.get(name, "") if ticked else "")
            reason.setToolTip("Saved as Undefined unless you say why."
                              if ticked and not self._removed.get(name) else "")
        finally:
            self._rendering = False

    def _on_item_changed(self, item: QTableWidgetItem) -> None:
        if self._rendering:
            return
        row, col = item.row(), item.column()
        name = self._row_name(row)
        if col == self._removed_col():
            if item.checkState() == Qt.CheckState.Checked and name:
                ## Ticked again: the reason it was read with comes back.
                self._removed.setdefault(name, self._removed_at_load.get(name, ""))
            else:
                self._removed.pop(name, None)
        elif col == self._reason_col():
            if name in self._removed:
                self._removed[name] = item.text().strip()
            return
        elif col != 0:
            return
        ## A tick, or a renamed row, which now shows what its new name
        ## declares: every row of that name follows.
        for other in range(self.table.rowCount()):
            if other == row or self._row_name(other) == name:
                self._render_removal(other)
        self._show_removals_note()

    def _show_removals_note(self) -> None:
        """Say under the table where removals are saved, why they cannot be
        here, and which declared regions have no row."""
        if self._removals_refusal:
            text = ("Removed regions cannot be edited here. "
                    + self._removals_refusal)
        else:
            text = ("Tick Removed to leave every fly in a region out of the "
                    "analysis, and say why. Saved to "
                    f"{removals.removals_path(self._removals_dir)}, not to the "
                    "config.")
        shown = set(self.region_names())
        unshown = [f"{name} ({removals.normalized({name: reason})[name]})"
                   for name, reason in self._removed.items() if name not in shown]
        if unshown:
            text += (" Also removed, with no row here, and kept as they are: "
                     + ", ".join(unshown) + ".")
        self.removals_note.setText(text)

    def _bulk_generate(self) -> None:
        self.table.setRowCount(0)
        n = self.count_spin.value()
        for i in range(n):
            self._add_row(name=f"T_{i}")

    def set_regions_source(self, source) -> None:
        """Give the tab a callable returning the recording's region names
        (or None to take it away); the From-data button follows it."""
        self.regions_source = source
        self.from_data_btn.setVisible(source is not None)

    def data_region_names(self) -> list[str]:
        """The region names in the recording, or [] without a source."""
        if self.regions_source is None:
            return []
        try:
            return list(self.regions_source() or [])
        except Exception:  # noqa: BLE001 — an unreadable export is no regions
            return []

    def merge_region_names(self, names) -> None:
        """Make the table exactly *names*, in that order, keeping every row
        whose region is still there — its treatments and multipliers intact —
        so filling from the data never wipes an assignment it can keep."""
        existing = {row["name"]: row for row in self._snapshot_rows()}
        self.table.setRowCount(0)
        for name in names:
            row = existing.get(name)
            if row is None:
                self._add_row(name=name)
            else:
                self._add_row(name=name, factor_values=row["factors"], x=row["x"],
                              y=row["y"], extra_factors=row["extras"])

    def fill_from_data(self) -> None:
        """The From-data button: take the plate from the recording."""
        from PyQt6.QtWidgets import QMessageBox

        names = self.data_region_names()
        if not names:
            QMessageBox.information(
                self, "Regions from data",
                "No tracking regions were found: put the DTrack export "
                "(.xlsx with its ROI sheet) in this experiment's data/ folder.")
            return
        have = self.region_names()
        if have == names:
            QMessageBox.information(self, "Regions from data",
                                    "The table already matches the recording.")
            return
        dropped = [n for n in have if n not in names]
        if dropped:
            resp = QMessageBox.question(
                self, "Regions from data",
                f"The recording has {len(names)} tracking regions. These "
                f"{len(dropped)} are not in it and will be removed: "
                f"{', '.join(dropped)}.\n\nRegions in both keep their treatments.")
            if resp != QMessageBox.StandardButton.Yes:
                return
        self.merge_region_names(names)

    def levels_by_region(self) -> dict[str, dict[str, str]]:
        """Each named region's levels as the table has them now."""
        return {row["name"].strip(): {f: v for f, v in row["factors"].items() if v}
                for row in self._snapshot_rows() if row["name"].strip()}

    def apply_treatments(self, levels_by_region: dict) -> None:
        """Give each region in *levels_by_region* (region → factor → level)
        those levels: a region already here keeps its multipliers and the
        tokens no factor has; one that is not is added at the end."""
        rows = self._snapshot_rows()
        index = {row["name"].strip(): i for i, row in enumerate(rows)}
        for name, levels in levels_by_region.items():
            factors = {f: levels.get(f, "") for f in self._factors}
            if name in index:
                rows[index[name]]["factors"] = factors
            else:
                rows.append({"name": name, "factors": factors, "extras": [],
                             "x": "1", "y": "1"})
        self.table.setRowCount(0)
        for row in rows:
            self._add_row(name=row["name"], factor_values=row["factors"],
                          x=row["x"], y=row["y"], extra_factors=row["extras"])

    def region_names(self) -> list[str]:
        """The non-empty region names currently in the table, in order."""
        out = []
        for r in range(self.table.rowCount()):
            item = self.table.item(r, 0)
            if item and item.text().strip():
                out.append(item.text().strip())
        return out

    def set_region_names(self, names, multipliers: dict | None = None) -> None:
        """Replace the table with one blank-treatment row per name in *names*
        (used to lay out an Experiment Type's fixed plate).

        *multipliers* maps a region name to its ``x_location_multiplier`` /
        ``y_location_multiplier`` — the plate's geometry, which is not all +1
        for every rig (Valence on Arena Max flips T_0..T_17). Without it every
        row would come out +1 and the laid-out plate would silently disagree
        with the one ``build_config`` writes."""
        self.table.setRowCount(0)
        for name in names:
            axes = (multipliers or {}).get(name) or {}
            self._add_row(name=name,
                          x=axes.get("x_location_multiplier", 1),
                          y=axes.get("y_location_multiplier", 1))

    # ------------------------------------------------------------------
    # Load / dump
    # ------------------------------------------------------------------

    def _split_factor_string(self, s: str) -> tuple[dict[str, str], list[str]]:
        """Split a comma-list into (factor → level, tokens matching no factor).

        Tokens that are not a level of any declared factor have no column to
        live in, so they used to be silently dropped on the next save
        (``'Starved, Female, Batch1'`` → ``'Starved, Female'``). They are
        returned instead and carried through to :meth:`dump` untouched.
        """
        out: dict[str, str] = {}
        extras: list[str] = []
        if not s:
            return out, extras
        tokens = [t.strip() for t in s.split(",") if t.strip()]
        for tok in tokens:
            for fname, levels in self._factors.items():
                if fname in out:
                    continue  # already filled, don't overwrite
                if tok in levels:
                    out[fname] = tok
                    break
            else:
                extras.append(tok)
        return out, extras

    def load(self, config: dict) -> None:
        # Re-sync factor columns from the current design, in case load
        # order put us ahead of factorsChanged.
        self._factors = self._global_tab.get_factors()
        self._apply_columns()
        self.table.setRowCount(0)
        loaded = config.get("tracking_regions") or {}
        self._loaded_regions = {
            name: dict(data) for name, data in loaded.items() if isinstance(data, dict)
        }
        for name, data in loaded.items():
            if not isinstance(data, dict):
                continue
            ef = data.get("experimental_factors", "")
            factor_values, extras = self._split_factor_string(str(ef))
            self._add_row(
                name=name,
                factor_values=factor_values,
                x=data.get("x_location_multiplier", 1),
                y=data.get("y_location_multiplier", 1),
                extra_factors=extras,
            )

    def dump(self) -> dict:
        regions: dict[str, dict] = {}
        factor_names = self._factor_names()
        for r in range(self.table.rowCount()):
            name_item = self.table.item(r, 0)
            if not (name_item and name_item.text().strip()):
                continue
            parts: list[str] = []
            for i, _fname in enumerate(factor_names):
                w = self.table.cellWidget(r, self._FIXED_LEFT + i)
                val = w.currentText().strip() if w else ""
                if val:
                    parts.append(val)
            parts.extend(name_item.data(Qt.ItemDataRole.UserRole) or [])
            xw = self.table.cellWidget(r, self._x_col())
            yw = self.table.cellWidget(r, self._y_col())
            name = name_item.text().strip()
            # Start from the entry as loaded so keys this tab does not render
            # survive, then overwrite the ones it owns.
            entry = dict(self._loaded_regions.get(name) or {})
            entry.update({
                "experimental_factors": ", ".join(parts),
                "x_location_multiplier": int(xw.currentText()) if xw else 1,
                "y_location_multiplier": int(yw.currentText()) if yw else 1,
            })
            regions[name] = entry
        # Always emit the key. Returning {} made config.update() a no-op, so
        # clearing every row silently resurrected the previous plate's regions.
        return {"tracking_regions": regions}


def _split_levels(text, factors: dict) -> tuple[dict[str, str], list[str]]:
    """A comma-list of levels as ``(factor → level, tokens matching no
    factor)``, each token given to the first factor that has it as a level
    and has none yet (:meth:`TrackingRegionsTab._split_factor_string`)."""
    out: dict[str, str] = {}
    extras: list[str] = []
    for tok in (t.strip() for t in str(text or "").split(",")):
        if not tok:
            continue
        for fname, levels in factors.items():
            if fname not in out and tok in levels:
                out[fname] = tok
                break
        else:
            extras.append(tok)
    return out, extras


def _fly_value(text: str):
    """A fly id as YAML should hold it: ``3`` for ``"3"``, else the text."""
    return int(text) if text.isdigit() and str(int(text)) == text else text


class TrialsTab(QWidget):
    """A DDrop recording's design, trial by trial (ADR-0022, ADR-0025): which
    fly each tracking region (tube) held in each trial, and its treatment.

    One row per trial and tracking region: the trials are the recording's
    trial files (``<name>_Data_<N>.csv``) and any the config names or the
    user adds; the tracking regions are the recording's. A blank Fly is a fly
    of its own, dropped once; a blank factor leaves the tube without a level
    (unassigned). Only rows that say something are saved, as
    ``trials: {N: {region: {fly, experimental_factors}}}``, and a row nobody
    touched is written back exactly as it was read.
    """

    _FIXED_LEFT = 3  # "Trial", "Tracking region", "Fly"
    _ENTRY_KEYS = ("fly", "experimental_factors")

    def __init__(self, global_tab: GlobalTab, tracking_tab: TrackingRegionsTab):
        super().__init__()
        self._global_tab = global_tab
        self._tracking_tab = tracking_tab
        self._factors: dict[str, list[str]] = global_tab.get_factors()
        #: (trial, region) → what the row says: ``fly`` (text, "" = its own),
        #: ``factors`` (factor → level, "" = none), and the entry as read
        #: (``raw``) with its factors split (``raw_factors``).
        self._entries: dict[tuple[int, str], dict] = {}
        #: Each trial's key as read (``1`` or ``"1"``), so a save keeps it.
        self._trial_keys: dict[int, object] = {}
        #: Trials added here that the recording does not have (yet).
        self._added: set[int] = set()
        #: The recording's trial numbers, and what to say about them.
        self._data_trials: list[int] = []
        #: Treatments an older config gave a region in ``tracking_regions``:
        #: each of its rows starts with one, once (ADR-0025).
        self._region_levels: dict[str, str] = {}
        self._from_region: set[tuple[int, str]] = set()
        self.trials_source = None
        self._rendering = False

        layout = QVBoxLayout(self)
        info_row = QHBoxLayout()
        info = QLabel(
            "Each row is one tracking region (tube) in one trial (one "
            "_Data_<N>.csv file), with the fly it held and that fly's "
            "treatment. Give a fly dropped again the same Fly as before: a "
            "fly's trials are averaged. A blank Fly is a fly of its own.")
        info.setWordWrap(True)
        info_row.addWidget(info, 1)
        info_row.addWidget(HelpButton("ddrop", tooltip="DDrop trials and flies"))
        layout.addLayout(info_row)

        btn_row = QHBoxLayout()
        self.same_btn = QPushButton("Same flies as the trial before")
        self.same_btn.setToolTip(
            "For each trial with a row selected: every tracking region holds "
            "the fly it held in the trial before (numbered 1, 2, 3, ... where "
            "that trial named none), with its treatment.")
        self.same_btn.clicked.connect(self.same_flies_as_before)
        self.same_treatments_btn = QPushButton("Same treatments as the trial before")
        self.same_treatments_btn.setToolTip(
            "For each trial with a row selected: every tracking region takes "
            "the treatment it had in the trial before, with new flies. Select "
            "every row to carry one trial's layout through all the trials after it.")
        self.same_treatments_btn.clicked.connect(self.same_treatments_as_before)
        add_btn = QPushButton("Add trial")
        add_btn.setToolTip("A trial whose file is not in the data folder yet.")
        add_btn.clicked.connect(self.add_trial)
        clear_btn = QPushButton("Clear selected")
        clear_btn.setToolTip(
            "Blank the selected rows: a fly of its own, no treatment. An "
            "added trial goes when all of its rows are cleared.")
        clear_btn.clicked.connect(self.clear_selected)
        self.import_btn = QPushButton("Import design CSV…")
        self.import_btn.setToolTip(
            "Fill the trials, flies and treatments from a CSV with Trial (or "
            "Run), TrackingRegion, Fly and Treatment columns, like the R "
            "code's ExpDesign.csv, or one column per design factor.")
        self.export_btn = QPushButton("Export design CSV…")
        self.export_btn.setToolTip(
            "Write every row here as a CSV: a template to fill in a "
            "spreadsheet and import again.")
        for button in (self.same_btn, self.same_treatments_btn, add_btn, clear_btn):
            btn_row.addWidget(button)
        btn_row.addStretch()
        btn_row.addWidget(self.import_btn)
        btn_row.addWidget(self.export_btn)
        layout.addLayout(btn_row)

        self.table = QTableWidget(0, 0)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.verticalHeader().setVisible(False)
        self.table.itemChanged.connect(self._on_item_changed)
        layout.addWidget(self.table)
        self.data_note = QLabel("")
        self.data_note.setWordWrap(True)
        layout.addWidget(self.data_note)
        self.problems_note = QLabel("")
        self.problems_note.setWordWrap(True)
        self.problems_note.setStyleSheet("color: #b91c1c;")
        self.problems_note.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.problems_note)

        self._apply_columns()
        global_tab.factorsChanged.connect(self._on_factors_changed)

    # ------------------------------------------------------------------
    # The rows
    # ------------------------------------------------------------------

    def _apply_columns(self) -> None:
        headers = ["Trial", "Tracking region", "Fly", *self._factors]
        self.table.setColumnCount(len(headers))
        self.table.setHorizontalHeaderLabels(headers)
        h = self.table.horizontalHeader()
        for col in range(self._FIXED_LEFT):
            h.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        for i in range(len(self._factors)):
            h.setSectionResizeMode(self._FIXED_LEFT + i, QHeaderView.ResizeMode.Stretch)
        tips = {2: "The fly's id: a number or a name. The same id in two trials "
                   "is the same fly, dropped again. Blank: a fly of its own."}
        for i in range(len(self._factors)):
            tips[self._FIXED_LEFT + i] = ("The fly's level. Blank: none, and the "
                                          "statistics leave the fly out.")
        for col, tip in tips.items():
            item = self.table.horizontalHeaderItem(col)
            if item is not None:
                item.setToolTip(tip)

    def _on_factors_changed(self, factors: dict[str, list[str]]) -> None:
        self._factors = dict(factors)
        self._apply_columns()
        self._render()

    def _blank(self) -> dict:
        return {"fly": "", "factors": {}, "raw": None, "raw_factors": {},
                "extras": None, "other": {}}

    def _entry(self, trial: int, tube: str) -> dict:
        key = (trial, tube)
        if key not in self._entries:
            entry = self._entries[key] = self._blank()
            if tube in self._region_levels and key not in self._from_region:
                ## An older config's region treatment, now this row's own.
                self._from_region.add(key)
                entry["factors"], entry["extras"] = _split_levels(
                    self._region_levels[tube], self._factors)
        return self._entries[key]

    @staticmethod
    def _says_something(entry: dict) -> bool:
        return bool(entry["fly"] or any(entry["factors"].values()) or entry["extras"]
                    or entry["raw"] is not None or entry["other"])

    def tubes(self) -> list[str]:
        """The recording's tracking regions (the hidden Tracking regions
        table, which the editor fills from the data)."""
        return self._tracking_tab.region_names()

    def trials(self) -> list[int]:
        """Every trial with a row: the recording's, the config's, the added."""
        return sorted(set(self._data_trials) | self._added
                      | {t for (t, _), e in self._entries.items()
                         if self._says_something(e)})

    def _rows(self) -> list[tuple[int, str]]:
        tubes = self.tubes()
        rows = []
        for trial in self.trials():
            named = [tube for (t, tube), e in self._entries.items()
                     if t == trial and tube not in tubes and self._says_something(e)]
            rows += [(trial, tube) for tube in tubes + named]
        return rows

    def _treatment(self, entry: dict):
        """What the entry saves as ``experimental_factors``, or None for
        none: the text as read while its levels are untouched, else each
        factor's level, then the tokens no factor has."""
        levels = {f: v for f, v in entry["factors"].items() if v}
        if entry["raw"] is not None and levels == entry["raw_factors"]:
            return entry["raw"]
        parts = [levels.get(f, "") for f in self._factors]
        text = ", ".join(p for p in [*parts, *(entry["extras"] or [])] if p)
        return text or None

    def _render(self) -> None:
        """Rebuild the table from the entries, the trials and the regions."""
        self._rendering = True
        try:
            self.table.setRowCount(0)
            for trial, tube in self._rows():
                entry = self._entry(trial, tube)
                r = self.table.rowCount()
                self.table.insertRow(r)
                for col, text in ((0, str(trial)), (1, tube)):
                    item = QTableWidgetItem(text)
                    item.setFlags(Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsEnabled)
                    item.setData(Qt.ItemDataRole.UserRole, (trial, tube))
                    self.table.setItem(r, col, item)
                self.table.setItem(r, 2, QTableWidgetItem(entry["fly"]))
                for i, (fname, levels) in enumerate(self._factors.items()):
                    combo = _NoScrollComboBox()
                    combo.addItem("")
                    combo.addItems([str(level) for level in levels])
                    idx = combo.findText(entry["factors"].get(fname, ""),
                                         Qt.MatchFlag.MatchFixedString)
                    combo.setCurrentIndex(max(idx, 0))
                    combo.currentTextChanged.connect(
                        lambda text, key=(trial, tube), f=fname: self._set_level(key, f, text))
                    self.table.setCellWidget(r, self._FIXED_LEFT + i, combo)
        finally:
            self._rendering = False
        self._show_problems()

    def _set_level(self, key, factor: str, level: str) -> None:
        if self._rendering:
            return
        self._entry(*key)["factors"][factor] = level
        self._show_problems()

    def _on_item_changed(self, item: QTableWidgetItem) -> None:
        if self._rendering or item.column() != 2:
            return
        key = self.table.item(item.row(), 0).data(Qt.ItemDataRole.UserRole)
        self._entry(*key)["fly"] = item.text().strip()
        self._show_problems()

    def _show_problems(self) -> None:
        from .. import ddrop

        config = self.dump()
        problems = ddrop.trial_problems(config) if config.get("trials") else []
        shown = problems[:6]
        if len(problems) > len(shown):
            shown.append(f"... and {len(problems) - len(shown)} more.")
        self.problems_note.setText("\n".join(shown))

    # ------------------------------------------------------------------
    # The buttons
    # ------------------------------------------------------------------

    def _selected_keys(self) -> list[tuple[int, str]]:
        rows = sorted({idx.row() for idx in self.table.selectedIndexes()})
        return [self.table.item(r, 0).data(Qt.ItemDataRole.UserRole) for r in rows]

    def _next_fly(self) -> int:
        used = [int(e["fly"]) for e in self._entries.values() if e["fly"].isdigit()]
        return max(used, default=0) + 1

    def _chosen_after_first(self, title: str) -> list[int]:
        """The trials with a row selected, but the first trial; [] (said)
        when none is left."""
        from PyQt6.QtWidgets import QMessageBox

        trials = self.trials()
        chosen = [t for t in sorted({trial for trial, _ in self._selected_keys()})
                  if trials.index(t) > 0]
        if not chosen:
            QMessageBox.information(
                self, title,
                "Select a row of each trial to fill from the trial before it "
                "(not the first trial).")
        return chosen

    def same_flies_as_before(self) -> None:
        """Every selected trial's regions hold the flies of the trial before."""
        chosen = self._chosen_after_first("Same flies as the trial before")
        trials = self.trials()
        for trial in chosen:
            before = trials[trials.index(trial) - 1]
            for tube in self.tubes():
                earlier = self._entry(before, tube)
                if not earlier["fly"]:
                    earlier["fly"] = str(self._next_fly())
                now = self._entry(trial, tube)
                now.update(copy.deepcopy({k: earlier[k] for k in
                                          ("fly", "factors", "raw", "raw_factors", "extras")}))
        if chosen:
            self._render()

    def same_treatments_as_before(self) -> None:
        """Every selected trial's regions take the treatments they had in the
        trial before, each with a fly of its own."""
        chosen = self._chosen_after_first("Same treatments as the trial before")
        trials = self.trials()
        for trial in chosen:
            before = trials[trials.index(trial) - 1]
            for tube in self.tubes():
                earlier = self._entry(before, tube)
                now = self._entry(trial, tube)
                now.update(copy.deepcopy({k: earlier[k] for k in
                                          ("factors", "raw", "raw_factors", "extras")}))
                now["fly"] = ""
        if chosen:
            self._render()

    def add_trial(self) -> None:
        trials = self.trials()
        self._added.add(max(trials, default=0) + 1)
        self._render()

    def clear_selected(self) -> None:
        keys = self._selected_keys()
        for key in keys:
            self._entries[key] = self._blank()
        for trial in {t for t, _ in keys} & self._added:
            if trial not in self._data_trials and all(
                    (t, tube) in keys for t, tube in self._rows() if t == trial):
                self._added.discard(trial)
        self._render()

    def apply_design(self, trials: dict) -> None:
        """Take *trials* (``(trial, region)`` → ``{"fly", "levels"}``, as
        :func:`pytrackinganalysis.design_csv.read_design_csv` gives them) as
        the whole trial design: every row they do not name is blank again,
        so no fly id from before can collide with one of theirs."""
        self._entries, self._added, self._region_levels = {}, set(), {}
        for (trial, tube), given in trials.items():
            entry = self._blank()
            entry["fly"] = str(given.get("fly") or "").strip()
            entry["factors"] = dict(given.get("levels") or {})
            self._entries[(trial, str(tube))] = entry
            if trial not in self._data_trials:
                self._added.add(trial)
        self._render()

    def design_rows(self) -> dict:
        """Every row as ``(trial, region)`` → ``{"fly", "levels"}``, for an
        export."""
        out = {}
        for trial, tube in self._rows():
            entry = self._entry(trial, tube)
            levels, _extras = _split_levels(self._treatment(entry) or "", self._factors)
            out[(trial, tube)] = {"fly": entry["fly"], "levels": levels}
        return out

    # ------------------------------------------------------------------
    # The recording
    # ------------------------------------------------------------------

    def set_trials_source(self, source) -> None:
        """Give the tab a callable returning the recording's
        :class:`~pytrackinganalysis.ddrop.TrialFiles` (or raising why there
        are none), or None to take it away."""
        self.trials_source = source
        self.refresh()

    def refresh(self) -> None:
        """Re-read the recording's trials and regions, keeping every row."""
        self._data_trials = []
        if self.trials_source is None:
            note = ""
        else:
            try:
                found = self.trials_source()
            except Exception as err:  # noqa: BLE001 — no trial files is a note
                note = f"No trials from the data folder: {err}"
            else:
                from .. import ddrop

                self._data_trials = list(found.trials)
                note = (f"The data folder has {len(self._data_trials)} trial "
                        f"files: trials {ddrop._spans(self._data_trials)}. "
                        + " ".join(found.notes))
        if self._region_levels:
            note += (" The treatments this config gave tracking regions are now "
                     "each trial's own, as a DDrop design keeps them: Save to "
                     "write them that way.")
        self.data_note.setText(note.strip())
        self._render()

    # ------------------------------------------------------------------
    # Load / dump
    # ------------------------------------------------------------------

    def load(self, config: dict, *, ddrop_design: bool = False) -> None:
        """Show *config*'s ``trials:``. With *ddrop_design* (a DDrop
        tracker's config), a treatment it gives a tracking region in
        ``tracking_regions``, as configs did before ADR-0025, becomes that
        region's in every trial."""
        from .. import ddrop

        self._factors = self._global_tab.get_factors()
        self._apply_columns()
        self._entries, self._trial_keys, self._added = {}, {}, set()
        self._from_region = set()
        regions = config.get("tracking_regions") if isinstance(config, dict) else None
        self._region_levels = {
            str(name): str(body.get("experimental_factors")).strip()
            for name, body in (regions.items() if isinstance(regions, dict) else ())
            if isinstance(body, dict) and str(body.get("experimental_factors") or "").strip()
        } if ddrop_design else {}
        section = config.get(ddrop.TRIALS_KEY) if isinstance(config, dict) else None
        for key, tubes in (section or {}).items() if isinstance(section, dict) else ():
            trial = ddrop._trial_number(key)
            if trial is None or not isinstance(tubes, dict):
                continue
            self._trial_keys[trial] = key
            self._added.add(trial)
            for tube, body in tubes.items():
                if not isinstance(body, dict):
                    continue
                entry = self._entry(trial, str(tube))
                fly = body.get("fly")
                entry["fly"] = "" if fly is None else str(fly).strip()
                entry["other"] = dict(body)
                if "experimental_factors" in body:
                    raw = body["experimental_factors"]
                    entry["raw"] = "" if raw is None else str(raw)
                    entry["factors"], entry["extras"] = _split_levels(entry["raw"],
                                                                      self._factors)
                    entry["raw_factors"] = dict(entry["factors"])
        self.refresh()

    def dump(self) -> dict:
        """``{"trials": {...}}`` with every row that says something; ``{}``
        under ``trials`` when none does."""
        out: dict = {}
        for (trial, tube), entry in sorted(self._entries.items(),
                                           key=lambda kv: kv[0][0]):
            values = {}
            if entry["fly"]:
                read = entry["other"].get("fly")
                values["fly"] = (read if read is not None and str(read).strip() == entry["fly"]
                                 else _fly_value(entry["fly"]))
            treatment = self._treatment(entry)
            if treatment is not None:
                values["experimental_factors"] = treatment
            ## Keys this tab does not show stay, in the order they were read.
            body = {k: v for k, v in entry["other"].items() if k not in self._ENTRY_KEYS}
            ordered = [k for k in entry["other"] if k in values]
            ordered += [k for k in self._ENTRY_KEYS if k in values and k not in ordered]
            body = {**{k: values[k] for k in ordered}, **body}
            if body:
                out.setdefault(self._trial_keys.get(trial, trial), {})[tube] = body
        return {"trials": out}


class CountingRegionsTab(QWidget):
    def __init__(self):
        super().__init__()
        # The counting_regions section as loaded, keyed by treatment label.
        # dump() merges over it so per-region keys this tab does not render
        # (``color:``, anything hand-added) survive a load/save round trip.
        self._loaded_regions: dict[str, dict] = {}

        layout = QVBoxLayout(self)

        info_row = QHBoxLayout()
        info = QLabel(
            "Each row defines a treatment and the strings that identify it in the "
            "tracking data file's counting_region column. Any value in that column "
            "matching one of the aliases (comma-separated) is mapped to the "
            "treatment label. Example: a row with label \"Light\" and aliases "
            "\"Light, LL, L\" assigns the \"Light\" treatment to every data row "
            "whose counting_region is Light, LL, or L."
        )
        info.setWordWrap(True)
        info_row.addWidget(info, 1)
        info_row.addWidget(
            HelpButton("config_regions", tooltip="Tracking and counting regions")
        )
        layout.addLayout(info_row)

        btn_row = QHBoxLayout()
        add_btn = QPushButton("Add region")
        add_btn.clicked.connect(self._add_row)
        rm_btn = QPushButton("Remove selected")
        rm_btn.clicked.connect(self._remove_row)
        btn_row.addWidget(add_btn)
        btn_row.addWidget(rm_btn)
        btn_row.addStretch()
        layout.addLayout(btn_row)

        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["Treatment label", "Aliases (comma-separated)"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.table)

    def _add_row(self, label: str = "", aliases: str = "") -> None:
        r = self.table.rowCount()
        self.table.insertRow(r)
        self.table.setItem(r, 0, QTableWidgetItem(label))
        self.table.setItem(r, 1, QTableWidgetItem(aliases))

    def labels(self) -> list[str]:
        """The non-empty treatment labels currently in the table."""
        out = []
        for r in range(self.table.rowCount()):
            item = self.table.item(r, 0)
            if item and item.text().strip():
                out.append(item.text().strip())
        return out

    def add_region(self, label: str, aliases: str = "") -> None:
        """Append a counting-region row (used to seed a type's required regions)."""
        self._add_row(label=label, aliases=aliases)

    def _remove_row(self) -> None:
        rows = {idx.row() for idx in self.table.selectedIndexes()}
        for r in sorted(rows, reverse=True):
            self.table.removeRow(r)

    def load(self, config: dict) -> None:
        self.table.setRowCount(0)
        loaded = config.get("counting_regions") or {}
        self._loaded_regions = {
            label: dict(data) for label, data in loaded.items() if isinstance(data, dict)
        }
        for label, data in loaded.items():
            if not isinstance(data, dict):
                continue
            self._add_row(label=label, aliases=data.get("alias", ""))

    def dump(self) -> dict:
        regions: dict[str, dict] = {}
        for r in range(self.table.rowCount()):
            label_item = self.table.item(r, 0)
            aliases_item = self.table.item(r, 1)
            if label_item and label_item.text().strip():
                label = label_item.text().strip()
                # Start from the entry as loaded so keys this tab does not
                # render survive, then overwrite the one it owns.
                entry = dict(self._loaded_regions.get(label) or {})
                entry["alias"] = aliases_item.text().strip() if aliases_item else ""
                regions[label] = entry
        # Always emit the key — see TrackingRegionsTab.dump.
        return {"counting_regions": regions}


#: A config with no ``about:`` key at all, as opposed to one whose key is empty.
_NO_ABOUT = object()

#: What the Organism field holds when the file names none. It is typed in, not
#: a placeholder, so the first edit to the section saves it with the rest.
DEFAULT_ORGANISM = "Drosophila melanogaster"

#: What the About tab is for (ADR-0019).
ABOUT_INTRO = (
    "What this recording is, in your own words. Every field is optional and "
    "is saved under about: in this file. Nothing here is used by an analysis "
    "or printed on a report: it is for whoever reads this config later.")
START_FROM_TOOLTIP = (
    "Fill in what replicate recordings share from another recording's "
    "tracking_config.yaml: who ran it, the series, the flies, the protocol, "
    "and the kind and meaning of each factor and level this config declares.\n"
    "The title, the purpose and the notes are this recording's own and are "
    "left as they are. Nothing is saved until you save.")
RUN_TOOLTIP = (
    "run: is this recording's id in the catalogue that filed it. The "
    "catalogue writes it; it is shown here and cannot be typed.")


#: Every row of the factors table and the meanings table is at least this tall
#: (pixels), so the two tables match.
ROW_HEIGHT = 34

#: Sex is one of the shared module's choices or mixed, or none (labdata's rule, ``biology.sex``): ``mixed``
#: is added to the shared module's choices (``about.SEX_CHOICES``), which
#: keeps any word a file holds. ``[female, male]`` reads as mixed.
MIXED_SEX = "mixed"
SEX_OPTIONS: tuple[str, ...] = (*about_mod.SEX_CHOICES, MIXED_SEX)
SEX_TOOLTIPS = {
    "female": "Every fly in the recording is female.",
    "male": "Every fly in the recording is male.",
    "hermaphrodite": "Every animal in the recording is a hermaphrodite, as "
                     "C. elegans usually is.",
    MIXED_SEX: "More than one sex in this recording: a factor of kind sex says "
               "which flies are which. Saved as the word 'mixed'.",
}


def _fixed_item(text: str) -> QTableWidgetItem:
    item = QTableWidgetItem(text)
    item.setFlags(Qt.ItemFlag.ItemIsEnabled)
    return item


def _text_of(widget: QLineEdit | QPlainTextEdit) -> str:
    """What a field of one line, or a box of several, holds."""
    return widget.toPlainText() if isinstance(widget, QPlainTextEdit) else widget.text()


def _show_text(widget: QLineEdit | QPlainTextEdit, text: str) -> None:
    """Put *text* in a field of one line, or a box of several."""
    if isinstance(widget, QPlainTextEdit):
        widget.setPlainText(text)
    else:
        widget.setText(text)


class AboutTab(QWidget):
    """What the recording is, in the person's own words: the top-level
    ``about:`` section (ADR-0019).

    Every field is optional and no analysis reads any of it. The tab writes
    the section in the shared contract's order (``about.KEY_ORDER``) and
    keeps what it has no field for: ``run:`` — a catalogue's, shown and never
    typed — any key it does not know, and the other keys of a level's
    mapping, where only ``definition`` is this tab's to change. A section
    nobody touched is written back exactly as the file had it, so opening a
    config never makes it look changed.

    The factor kinds (a column of the Design tab's factors table) and the
    level meanings follow the factors: one row per declared level, and what was typed is remembered while
    the factors change. A level the design stops declaring loses its row and
    is no longer written. A level the file describes but the design never
    declared has no row: it is not this tab's to drop, so it is kept, and
    saving warns that it is undeclared.

    Opened for a person (*person*, a lab handle such as ``scott``), a
    recording that names no experimenter starts with their handle in
    Experimenter, as one that names no organism starts with
    :data:`DEFAULT_ORGANISM` (:meth:`starting_values`).
    """

    def __init__(self, global_tab: GlobalTab, person: str | None = None):
        super().__init__()
        #: Whom the window was opened for, or ``None``. Fixed while it is
        #: open: the Experimenter of a recording that names none.
        self.person: str | None = person
        self._global_tab = global_tab
        #: The file's ``about:`` as loaded. Written back as it is for as long
        #: as the form says what it said at load.
        self._raw = _NO_ABOUT
        #: The section the form's edits are laid over: as loaded, or as
        #: started from another recording. Holds what the form has no field
        #: for.
        self._base: dict = {}
        #: :meth:`section` as it was right after the load.
        self._at_load: dict = {}
        #: Sex words the file holds that are not sexes; written back.
        self._other_sex: list[str] = []
        self._sex_note = ""
        #: ``about.genotype`` as the tab says it: a lab term's ID, ``mixed``,
        #: a name typed, or "". Changed only by the person's edits, so the
        #: lab's list arriving after the load never makes the file look changed.
        self._genotype = ""
        self._filling = False
        self._factors: dict[str, list[str]] = {}
        ## What was loaded or typed, by factor and by (factor, level). It
        ## outlives a row, so a level renamed and renamed back is as it was.
        self._kinds: dict[str, str] = {}
        self._meanings: dict[tuple[str, str], str] = {}
        ## Every factor and level that has had a row since the load. Only
        ## those are this tab's to stop writing.
        self._shown_factors: set[str] = set()
        self._shown_levels: set[tuple[str, str]] = set()
        self._config_path: Path | None = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        outer.addWidget(scroll)
        page = QWidget()
        scroll.setWidget(page)
        layout = QVBoxLayout(page)
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        def _notes(placeholder: str, height: int) -> QPlainTextEdit:
            edit = QPlainTextEdit()
            edit.setPlaceholderText(placeholder)
            edit.setFixedHeight(height)
            edit.setTabChangesFocus(True)
            return edit

        def _form() -> QFormLayout:
            form = QFormLayout()
            form.setFieldGrowthPolicy(
                QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
            form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
            return form

        # -- About this recording
        card = Card("About this recording", Category.LOAD, subtitle=ABOUT_INTRO)
        card.add_title_widget(
            HelpButton("config_overview", tooltip="The about: section"))
        form = self._form = _form()
        self.title = QLineEdit()
        self.title.setPlaceholderText(
            "One line, such as: Light preference, MBON10 silenced, replicate 1")
        self.title_count = QLabel("")
        self.title_count.setObjectName("PtrackCardSubtitle")
        self.title_count.setToolTip(
            f"A title of up to {about_mod.TITLE_LIMIT} characters fits on one "
            "line in a list of recordings. A longer one is still saved.")
        self.title.textChanged.connect(self._on_title_changed)
        title_row = QHBoxLayout()
        title_row.addWidget(self.title, 1)
        title_row.addWidget(self.title_count)
        form.addRow("Title:", title_row)
        self.purpose = _notes(
            "One or two sentences: what was varied, in which flies, and what "
            "was measured.", 64)
        form.addRow("Purpose:", self.purpose)
        self.experimenter = QLineEdit()
        self.experimenter.setPlaceholderText("Who ran it, such as your lab handle")
        form.addRow("Experimenter:", self.experimenter)
        self.series = QLineEdit()
        self.series.setPlaceholderText(
            "Shared by replicate recordings, such as valence-mbon10-2026")
        form.addRow("Series:", self.series)
        ## The catalogue's, shown and never typed: greyed, as pyflic's
        ## read-only fields are.
        self.run_value = QLabel("")
        self.run_value.setEnabled(False)
        self.run_value.setToolTip(RUN_TOOLTIP)
        self._run_row = form.rowCount()
        form.addRow("Run:", self.run_value)
        card.add_body(form)
        start_row = QHBoxLayout()
        self.start_button = ActionButton(
            "Start from another recording…", Category.LOAD, icon_name="open")
        self.start_button.setToolTip(START_FROM_TOOLTIP)
        self.start_button.setSizePolicy(
            QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.start_button.clicked.connect(self._choose_start_from)
        start_row.addWidget(self.start_button)
        start_row.addStretch(1)
        card.add_body(start_row)
        self.start_note = QLabel("")
        self.start_note.setWordWrap(True)
        self.start_note.setStyleSheet("font-style: italic;")
        card.add_body(self.start_note)
        layout.addWidget(card)

        # -- The flies
        flies = Card("The flies", Category.LOAD)
        form = _form()
        self.organism = QLineEdit(DEFAULT_ORGANISM)
        form.addRow("Organism:", self.organism)
        sex_row = QHBoxLayout()
        ## One of three, or none: radio buttons a second click clears, so
        ## "not said" is always one click away.
        self.sex_buttons: dict[str, QRadioButton] = {}
        for value in SEX_OPTIONS:
            button = QRadioButton(value)
            button.setAutoExclusive(False)
            button.setToolTip(SEX_TOOLTIPS.get(value, ""))
            button.toggled.connect(lambda on, v=value: self._on_sex_toggled(v, on))
            self.sex_buttons[value] = button
            sex_row.addWidget(button)
        self.other_sex_label = QLabel("")
        self.other_sex_label.setStyleSheet("color: palette(mid); font-style: italic;")
        sex_row.addWidget(self.other_sex_label)
        sex_row.addStretch(1)
        form.addRow("Sex:", sex_row)
        ## One genotype from the lab's list (asked of LabData through the Lab
        ## Hub), a name typed, or mixed: pyLabKit's field, as every app has.
        self.genotype = GenotypeField()
        self.genotype.changed.connect(self._on_genotype_edited)
        form.addRow("Genotype:", self.genotype)
        self.age_at_start = QLineEdit()
        self.age_at_start.setPlaceholderText(
            "At the start of the recording, such as 5-7 days")
        form.addRow("Age at start:", self.age_at_start)
        flies.add_body(form)
        layout.addWidget(flies)

        # -- Protocol and notes
        protocol = Card("Protocol and notes", Category.LOAD)
        form = _form()
        ## The protocol's name is a box as tall as Notes, so a person can
        ## write the protocol out; its version and link stay one line.
        notes_height = 80
        self.protocol_edits: dict[str, QLineEdit | QPlainTextEdit] = {
            field: (_notes("Such as Valence two-choice", notes_height)
                    if field == "name" else QLineEdit())
            for field in about_mod.PROTOCOL_FIELDS}
        self.protocol_edits["version"].setPlaceholderText("Such as 2")
        self.protocol_edits["link"].setPlaceholderText(
            "Where the protocol is written down")
        form.addRow("Protocol:", self.protocol_edits["name"])
        form.addRow("Version:", self.protocol_edits["version"])
        form.addRow("Link:", self.protocol_edits["link"])
        self.notes = _notes("Anything else worth knowing about this recording.",
                            notes_height)
        form.addRow("Notes:", self.notes)
        protocol.add_body(form)
        layout.addWidget(protocol)
        layout.addStretch(1)

        #: The text fields, by the key each is saved under.
        self._text_widgets = {
            "title": self.title, "purpose": self.purpose,
            "experimenter": self.experimenter, "series": self.series,
            "organism": self.organism, "age_at_start": self.age_at_start,
            "notes": self.notes,
        }
        #: The keys this form edits. Any other key of the section is kept.
        self._form_keys = {*self._text_widgets, about_mod.SEX_KEY,
                           about_mod.GENOTYPE_KEY, about_mod.PROTOCOL_KEY,
                           about_mod.FACTORS_KEY}

        ## What each level means: shown on the Design tab (DesignTab puts it
        ## in its card), kept here because this tab writes about.factors.
        self.meanings_table = QTableWidget(0, 3)
        self.meanings_table.setHorizontalHeaderLabels(
            ["Factor", "Level", "What it means"])
        ## pyflic's MeaningTable: Factor and Level three tenths each, plain
        ## editable cells (no cell widgets: they paint grey).
        self._meaning_shares = ColumnShares(self.meanings_table, (3, 3, 4))
        self.meanings_table.verticalHeader().setVisible(False)
        self.meanings_table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection)
        self.meanings_table.setEditTriggers(
            QAbstractItemView.EditTrigger.DoubleClicked
            | QAbstractItemView.EditTrigger.SelectedClicked
            | QAbstractItemView.EditTrigger.EditKeyPressed
            | QAbstractItemView.EditTrigger.AnyKeyPressed)
        self.meanings_table.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self._global_tab.factorsChanged.connect(self._on_factors_changed)
        self.load({})

    def _on_sex_toggled(self, value: str, on: bool) -> None:
        if not self._filling:
            self._sex_note = ""
        if on:
            for other, button in self.sex_buttons.items():
                if other != value and button.isChecked():
                    button.blockSignals(True)
                    button.setChecked(False)
                    button.blockSignals(False)
        self._show_other_sex()

    def sex(self) -> str:
        """The chosen sex (female, male, hermaphrodite or mixed), or ``""``."""
        return next((v for v, b in self.sex_buttons.items() if b.isChecked()), "")

    def _show_other_sex(self) -> None:
        parts = [self._sex_note] if self._sex_note else []
        if self._other_sex:
            parts.append(f"also kept: {', '.join(self._other_sex)}")
        self.other_sex_label.setText(" · ".join(parts))

    def _on_genotype_edited(self) -> None:
        self._genotype = self.genotype.value()
        self.genotype.set_note("")

    def has_genotype_factor(self) -> bool:
        """The design has a Genotype factor of two or more levels (a factor of
        kind genotype, or one named Genotype with no kind): the recording
        holds more than one genotype."""
        found = about_mod.genotype_factors(self._base, self._factors)
        return any(len(levels) > 1 for levels in found.values())

    def _odd_genotype(self) -> bool:
        """The file's ``genotype:`` is not one value: kept as it is while
        the field is blank."""
        raw = self._base.get(about_mod.GENOTYPE_KEY)
        return isinstance(raw, (Mapping, list, tuple, set)) and bool(raw)

    def has_sex_factor(self) -> bool:
        """The About gives a design factor the kind ``sex``: the recording
        holds more than one sex."""
        notes = about_mod.factor_notes(self._base)
        return any(body.get("kind") == "sex" for body in notes.values())

    @staticmethod
    def read_sex(words: list[str]) -> tuple[str, list[str]]:
        """``(choice, other words)`` from a file's sex words: one known sex is
        that sex; ``mixed`` among them, or more than one sex, is ``mixed``.
        Words that are not sexes are returned to be kept."""
        known = [w.lower() for w in words if w.lower() in SEX_OPTIONS]
        others = [w for w in words if w.lower() not in SEX_OPTIONS]
        if MIXED_SEX in known or len(set(known)) > 1:
            return MIXED_SEX, others
        return (known[0] if known else ""), others

    def _on_title_changed(self, text: str) -> None:
        n = len(text.strip())
        self.title_count.setText(f"{n}/{about_mod.TITLE_LIMIT}" if n else "")
        self.title_count.setStyleSheet(
            "color: #d97706;" if n > about_mod.TITLE_LIMIT else "")

    # ------------------------------------------------------------------
    # The factor and level rows
    # ------------------------------------------------------------------

    def _on_factors_changed(self, factors: dict[str, list[str]]) -> None:
        """Rebuild the rows when the Design tab's factors change, keeping
        what was typed."""
        self._harvest()
        self._factors = {str(name): list(levels) for name, levels in factors.items()}
        self._rebuild_rows()

    def _harvest(self) -> None:
        """Take what the rows now say into the tab's memory. Only a factor
        this tab has shown a row for is read back: a name just typed into a
        new row has no kind of its own yet."""
        table = self._global_tab.factors_table
        for r in range(table.rowCount()):
            item = table.item(r, 0)
            name = item.text().strip() if item else ""
            combo = table.cellWidget(r, 1)
            if not name or combo is None or name not in self._factors:
                continue
            kind = combo.currentData() or ""
            if kind:
                self._kinds[name] = kind
            else:
                self._kinds.pop(name, None)
        for r in range(self.meanings_table.rowCount()):
            key = (self.meanings_table.item(r, 0).text(),
                   self.meanings_table.item(r, 1).text())
            text = self.meanings_table.item(r, 2).text().strip()
            if text:
                self._meanings[key] = text
            else:
                self._meanings.pop(key, None)

    def _rebuild_rows(self) -> None:
        table = self._global_tab.factors_table
        self._global_tab._ensure_kind_combos()
        for r in range(table.rowCount()):
            item = table.item(r, 0)
            name = item.text().strip() if item else ""
            if name:
                _set_kind(table.cellWidget(r, 1), self._kinds.get(name, ""))
        self.meanings_table.blockSignals(True)
        self.meanings_table.setRowCount(0)
        for name, levels in self._factors.items():
            self._shown_factors.add(name)
            for level in dict.fromkeys(levels):
                r = self.meanings_table.rowCount()
                self.meanings_table.insertRow(r)
                self.meanings_table.setItem(r, 0, _fixed_item(name))
                self.meanings_table.setItem(r, 1, _fixed_item(level))
                cell = QTableWidgetItem(self._meanings.get((name, level), ""))
                cell.setToolTip("A few words: the cross, the dose, the diet. "
                                "Optional; saved under about.factors.")
                self.meanings_table.setItem(r, 2, cell)
                self._shown_levels.add((name, level))
        self.meanings_table.blockSignals(False)
        fit_rows(self.meanings_table, ROW_HEIGHT)

    def kinds(self) -> dict[str, str]:
        """Each declared factor's kind as the rows show it (``""`` for none)."""
        table = self._global_tab.factors_table
        out: dict[str, str] = {}
        for r in range(table.rowCount()):
            item = table.item(r, 0)
            name = item.text().strip() if item else ""
            if name and table.cellWidget(r, 1) is not None:
                out[name] = table.cellWidget(r, 1).currentData() or ""
        return out

    def meanings(self) -> dict[tuple[str, str], str]:
        """Each declared level's meaning as the rows show it, in row order."""
        return {(self.meanings_table.item(r, 0).text(),
                 self.meanings_table.item(r, 1).text()):
                self.meanings_table.item(r, 2).text().strip()
                for r in range(self.meanings_table.rowCount())}

    def kind_combo(self, factor: str) -> QComboBox:
        """The kind dropdown of *factor*'s row on the Design tab."""
        table = self._global_tab.factors_table
        for r in range(table.rowCount()):
            item = table.item(r, 0)
            if item and item.text().strip() == factor:
                return table.cellWidget(r, 1)
        raise KeyError(factor)

    def meaning_item(self, factor: str, level: str) -> QTableWidgetItem:
        """The What it means cell of the row for *level* of *factor*."""
        for r in range(self.meanings_table.rowCount()):
            if (self.meanings_table.item(r, 0).text() == factor
                    and self.meanings_table.item(r, 1).text() == level):
                return self.meanings_table.item(r, 2)
        raise KeyError((factor, level))

    def set_meaning(self, factor: str, level: str, text: str) -> None:
        """Type *text* into that row's What it means cell."""
        self.meaning_item(factor, level).setText(text)

    # ------------------------------------------------------------------
    # Load / dump
    # ------------------------------------------------------------------

    def set_location(self, config_path) -> None:
        """Tell the tab which config it is editing: where **Start from
        another recording…** starts looking, and the one file it refuses."""
        self._config_path = Path(config_path) if config_path else None

    def load(self, config: dict) -> None:
        config = config if isinstance(config, dict) else {}
        self._raw = config.get(about_mod.ABOUT_KEY, _NO_ABOUT)
        self._base = copy.deepcopy(about_mod.read_about(config))
        ## Read from the Global tab, not from the config: its table is what
        ## the rows follow from here on.
        self._factors = self._global_tab.get_factors()
        self._fill()
        self._at_load = self.section()
        self.start_note.setText("")

    def note_saved(self, config: dict) -> None:
        """*config* was just written: its ``about:`` is now the file's own,
        and what "untouched" means from here on. The form is left as it is."""
        self._harvest()
        self._raw = config.get(about_mod.ABOUT_KEY, _NO_ABOUT)
        self._base = copy.deepcopy(about_mod.read_about(config))
        ## What is still in the section without a row was never this tab's;
        ## what had a row and was dropped is not in the section any more.
        self._shown_factors = set(self._factors)
        self._shown_levels = {(name, level) for name, levels in self._factors.items()
                              for level in levels}
        self._at_load = self.section()

    def starting_values(self) -> dict[str, str]:
        """What a field holds when the file names nothing there: the
        organism's default and, opened for a person, their handle as the
        experimenter. Typed in, not placeholders, so the first edit to the
        section saves them with the rest."""
        values = {"organism": DEFAULT_ORGANISM}
        if self.person:
            values["experimenter"] = self.person
        return values

    def _fill(self) -> None:
        """Set every widget from :attr:`_base`."""
        section = self._base
        for key, widget in self._text_widgets.items():
            _show_text(widget, about_mod._text(section.get(key)))
        ## Filled before load() notes what the form says, so a file that names
        ## no organism (or, opened for a person, no experimenter) still opens
        ## untouched and is written back as it was.
        for key, value in self.starting_values().items():
            if not self._text_widgets[key].text():
                self._text_widgets[key].setText(value)
        run = about_mod._text(section.get(about_mod.RUN_KEY))
        self.run_value.setText(run)
        self._form.setRowVisible(self._run_row, bool(run))

        words = about_mod.sex_values(section.get(about_mod.SEX_KEY))
        chosen, self._other_sex = self.read_sex(words)
        self._filling = True
        try:
            for value, button in self.sex_buttons.items():
                button.setChecked(value == chosen)
        finally:
            self._filling = False
        known = [w for w in words if w.lower() in SEX_OPTIONS]
        self._sex_note = (f"the file says {', '.join(known)}: read as {chosen}"
                          if len(known) > 1 else "")
        ## A factor of kind sex means more than one sex, so mixed. No other
        ## default: a file that says nothing of sex stays that way.
        if not chosen and self.has_sex_factor():
            self._filling = True
            try:
                self.sex_buttons[MIXED_SEX].setChecked(True)
            finally:
                self._filling = False
            self._sex_note = "mixed: the design has a factor of kind sex"
        self._show_other_sex()

        genotype = about_mod.genotype_value(section.get(about_mod.GENOTYPE_KEY))
        if about_mod.is_mixed_genotype(genotype):
            genotype = about_mod.MIXED_GENOTYPE
        genotype_note = ""
        ## A Genotype factor of two or more levels means more than one
        ## genotype, so mixed, as a factor of kind sex makes the sex mixed.
        if not genotype and not self._odd_genotype() and self.has_genotype_factor():
            genotype = about_mod.MIXED_GENOTYPE
            genotype_note = self.genotype.labels.factor_note
        self._genotype = genotype
        self.genotype.set_value(genotype)
        self.genotype.set_note(genotype_note)

        protocol = section.get(about_mod.PROTOCOL_KEY)
        if isinstance(protocol, str):
            protocol = {"name": protocol}
        protocol = protocol if isinstance(protocol, Mapping) else {}
        for field, edit in self.protocol_edits.items():
            _show_text(edit, about_mod._text(protocol.get(field)))

        notes = about_mod.factor_notes(section)
        self._kinds = {name: body["kind"] for name, body in notes.items()
                       if body["kind"]}
        self._meanings = {(name, level): text for name, body in notes.items()
                          for level, text in body["levels"].items() if text}
        self._shown_factors, self._shown_levels = set(), set()
        self._rebuild_rows()

    def section(self) -> dict:
        """``about:`` as the tab describes it, in the order it is written:
        the form's fields over what the form has no field for. ``{}`` when
        there is nothing to write."""
        self._harvest()
        section = {key: copy.deepcopy(value) for key, value in self._base.items()
                   if key not in self._form_keys}
        for key, widget in self._text_widgets.items():
            section[key] = _text_of(widget).strip()
        section[about_mod.SEX_KEY] = (
            [value for value in [self.sex()] if value] + self._other_sex)
        genotype = " ".join(self._genotype.split())
        section[about_mod.GENOTYPE_KEY] = (
            copy.deepcopy(self._base[about_mod.GENOTYPE_KEY])
            if not genotype and self._odd_genotype() else genotype)
        kept = self._base.get(about_mod.PROTOCOL_KEY)
        protocol = ({key: copy.deepcopy(value) for key, value in kept.items()
                     if key not in about_mod.PROTOCOL_FIELDS}
                    if isinstance(kept, Mapping) else {})
        ## The name's lines are kept, as Notes' are: only its ends are trimmed.
        protocol.update({field: _text_of(edit).strip()
                         for field, edit in self.protocol_edits.items()})
        section[about_mod.PROTOCOL_KEY] = protocol
        section[about_mod.FACTORS_KEY] = self._factors_section()
        return about_mod.clean_about(section)

    def _factors_section(self) -> dict:
        """``about.factors`` to write: the base's entries with the rows laid
        over them."""
        base = self._base.get(about_mod.FACTORS_KEY)
        base = base if isinstance(base, Mapping) else {}
        out: dict = {}
        described: set[str] = set()
        for raw_name, body in base.items():
            name = str(raw_name).strip()
            described.add(name)
            if name not in self._shown_factors:
                out[raw_name] = copy.deepcopy(body)      # never had a row: kept
            elif name in self._factors:
                entry = self._factor_entry(name, body)
                if entry:
                    out[name] = entry
            ## else: the design stopped declaring it, and its rows went.
        for name in self._factors:
            if name not in described:
                entry = self._factor_entry(name, {})
                if entry:
                    out[name] = entry
        return out

    def _factor_entry(self, name: str, body) -> dict:
        body = body if isinstance(body, Mapping) else {}
        entry: dict = {}
        if self._kinds.get(name):
            entry["kind"] = self._kinds[name]
        base_levels = body.get("levels")
        base_levels = base_levels if isinstance(base_levels, Mapping) else {}
        declared = list(dict.fromkeys(self._factors.get(name, [])))
        levels: dict = {}
        described: set[str] = set()
        for raw_level, base_entry in base_levels.items():
            level = str(raw_level).strip()
            described.add(level)
            if (name, level) not in self._shown_levels:
                levels[raw_level] = copy.deepcopy(base_entry)    # never had a row: kept
            elif level in declared:
                ## Only the meaning is this tab's: text stays text, and a
                ## mapping keeps its other keys.
                value = about_mod.with_meaning(
                    base_entry, self._meanings.get((name, level), ""))
                if value is not None:
                    levels[level] = value
        for level in declared:
            if level not in described and self._meanings.get((name, level)):
                levels[level] = self._meanings[(name, level)]
        if levels:
            entry["levels"] = levels
        entry.update({key: copy.deepcopy(value) for key, value in body.items()
                      if key not in ("kind", "levels")})
        return entry

    def dump(self) -> dict:
        """``{"about": ...}`` to write, or ``{}`` for no key at all.

        While the form says what it said at load, that is the file's own
        value, untouched: a section in another order, or holding something
        this form would write differently, must not look like an edit.
        """
        section = self.section()
        if section == self._at_load:
            return {} if self._raw is _NO_ABOUT else {about_mod.ABOUT_KEY: self._raw}
        return {about_mod.ABOUT_KEY: section} if section else {}

    # ------------------------------------------------------------------
    # Start from another recording…
    # ------------------------------------------------------------------

    def start_from(self, earlier) -> list[str]:
        """Fill in the shared part of *earlier* — another recording's
        ``about:`` — and return the fields taken (none when it has nothing
        this config can use).

        ``about.start_from`` decides what that is: who ran it, the series,
        the flies, the protocol, and each factor's kind and each level's
        whole entry, limited to the factors and levels declared here. The
        title, the purpose, the notes and ``run:`` are never taken.
        """
        taken = list(about_mod.shared_about(earlier, self._factors))
        if not taken:
            return []
        self._base = about_mod.start_from(self.section(), earlier, self._factors)
        self._fill()
        return taken

    def start_from_file(self, path) -> bool:
        """:meth:`start_from` the ``about:`` of the config at *path*. What
        happened is said beside the button; True when something was taken."""
        path = Path(path)
        label = f"{path.parent.name}/{path.name}"
        if self._config_path is not None and _same_file(path, self._config_path):
            self.start_note.setText(
                f"{label} is this recording's own config: choose another "
                "recording's.")
            return False
        try:
            with open(path, encoding="utf-8") as handle:
                config = yaml.safe_load(handle)
        except Exception as err:  # noqa: BLE001 — said, never raised in a slot
            self.start_note.setText(f"Could not read {label}: {err}")
            return False
        earlier = about_mod.read_about(config)
        taken = self.start_from(earlier)
        if not taken:
            self.start_note.setText(
                f"{label} has nothing to start from: no about: section, or "
                "none of what replicates share for the factors declared here.")
            return False
        ## Only what this config declares is taken; say so when that left
        ## something behind, or a factor not declared yet looks forgotten.
        everything = about_mod.shared_about(earlier).get(about_mod.FACTORS_KEY)
        declared = about_mod.shared_about(earlier, self._factors).get(
            about_mod.FACTORS_KEY)
        left_out = ("" if everything == declared else
                    " What it says of factors or levels this config does not "
                    "declare was left out: declare them on the Design tab "
                    "first if they belong here.")
        self.start_note.setText(
            f"Started from {label}: {', '.join(taken)}.{left_out} The title, "
            "the purpose and the notes are this recording's own and were left "
            "as they are. Nothing is saved until you save.")
        return True

    def _choose_start_from(self) -> None:
        ## Beside this recording's folder is where its earlier replicates are.
        start = (str(self._config_path.parent.parent)
                 if self._config_path is not None else os.getcwd())
        chosen, _ = QFileDialog.getOpenFileName(
            self, "Start from another recording's config", start,
            "Tracking config (tracking_config.yaml);;"
            "YAML files (*.yaml *.yml);;All files (*)")
        if chosen:
            self.start_from_file(chosen)


#: Width (pixels) of the combos in the Experiment card: pyflic's form look.
_DESIGN_COMBO_WIDTH = 260


class DesignTab(QWidget):
    """The Design tab, as pyflic's and pyEggAnalysis's: the Experiment, the
    design factors as one table (Factor, Kind, Levels) and what each level
    means.

    It lays out widgets that the other two tabs own, so every old path keeps
    working: the experiment type, tracking type and rig, the factors table
    and the type summary are the :class:`GlobalTab`'s (they drive the
    tracking tab, the region seeding and the rig layout), and the meanings
    table and each factor's kind are the :class:`AboutTab`'s (it writes
    ``about.factors``).
    """

    def __init__(self, global_tab: GlobalTab, about_tab: AboutTab):
        super().__init__()
        self._global_tab = global_tab
        self._about_tab = about_tab

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        outer.addWidget(scroll)
        page = QWidget()
        scroll.setWidget(page)
        layout = QVBoxLayout(page)
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        # -- Experiment
        card = Card(
            "Experiment", Category.TOOLS,
            subtitle="What kind of experiment this is, which tracker reads it "
                     "and on which rig.")
        card.add_title_widget(
            HelpButton("config_global", tooltip="Experiment type help"))
        form = QFormLayout()
        form.setFieldGrowthPolicy(
            QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        for label, combo in (("Experiment type:", global_tab.experiment_type),
                             ("Tracking type:", global_tab.tracking_type),
                             ("Tracking rig:", global_tab.tracking_rig)):
            combo.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            combo.setFixedWidth(_DESIGN_COMBO_WIDTH)
            form.addRow(label, combo)
        card.add_body(form)
        card.add_body(global_tab._type_summary)
        layout.addWidget(card)

        # -- Design factors
        factors = Card(
            "Design factors", Category.TOOLS,
            subtitle="Each factor, what kind of variable it is, and its "
                     "levels. Every region is given one level of each.")
        table = self.factors_table = global_tab.factors_table
        header = table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        table.setColumnWidth(0, 200)
        table.setColumnWidth(1, 200)
        table.verticalHeader().setVisible(False)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        factors.add_body(table)
        buttons = QHBoxLayout()
        self.add_factor_button = ActionButton(
            "Add factor", Category.NEUTRAL, icon_name="new")
        self.add_factor_button.clicked.connect(
            lambda _c=False: global_tab._add_factor_row())
        self.remove_factor_button = ActionButton(
            "Remove", Category.NEUTRAL, icon_name="delete")
        self.remove_factor_button.clicked.connect(
            lambda _c=False: global_tab._remove_factor_row())
        self.factor_up_button = ActionButton(
            "Move up", Category.NEUTRAL, icon_name="up")
        self.factor_up_button.clicked.connect(
            lambda _c=False: global_tab._move_factor_row(-1))
        self.factor_down_button = ActionButton(
            "Move down", Category.NEUTRAL, icon_name="down")
        self.factor_down_button.clicked.connect(
            lambda _c=False: global_tab._move_factor_row(1))
        for button in (self.add_factor_button, self.remove_factor_button,
                       self.factor_up_button, self.factor_down_button):
            buttons.addWidget(button)
        buttons.addStretch(1)
        factors.add_body(buttons)
        layout.addWidget(factors)

        # -- What each level means
        meanings = Card(
            "What each level means", Category.TOOLS,
            subtitle="Optional: a few words per level, such as the cross or "
                     "the dose.")
        self.meanings_table = about_tab.meanings_table
        meanings.add_body(self.meanings_table)
        layout.addWidget(meanings)
        ## Spare height goes below the cards: shared out among them it swelled
        ## the title rows of the cards whose tables have a fixed height.
        layout.addStretch(1)

        global_tab.factorsChanged.connect(self._fit)
        self._fit()

    def _fit(self, *_args) -> None:
        """Size both tables to their rows, which are as tall as each other's."""
        fit_rows(self.factors_table, ROW_HEIGHT)
        fit_rows(self.meanings_table, ROW_HEIGHT)


def _same_file(a: Path, b: Path) -> bool:
    try:
        return a.resolve() == b.resolve()
    except OSError:
        return False
