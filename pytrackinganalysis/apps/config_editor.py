"""Config Editor — the standalone editor for ``tracking_config.yaml``.

``pytrack-config [folder | tracking_config.yaml] [--person HANDLE]`` (or
``python -m pytrackinganalysis config``).

Wraps the form-based tab widgets (:mod:`._config_tabs`) in a pyflic-style
chrome: :class:`TopBar` with Open/Save/Save-As and a theme toggle, a path
bar with an amber dirty indicator, and a five-tab :class:`QTabWidget` hosted
inside a :class:`Card`.  The Script Editor opens from the toolbar as a
non-modal child window, one at a time; closing this window asks it first
about scripts changed and not saved.

The first tab, About, edits the optional ``about:`` section — what the
recording is, which no analysis reads (ADR-0019).  It is also why
``pytrack-config <folder>`` is where a recording is described before any
Project exists: the editor opens on a folder with no config yet and writes
one, without loading the recording or creating anything else in the folder.

**Opened for a person** (the Lab Hub's Current Person, handed over as
``--person`` or ``LABHUB_PERSON``: :mod:`labkit.handover`), the
window's title names them and keeps them while it is open, and a recording
whose ``about:`` names no experimenter starts with their handle in
Experimenter, as the organism starts with its default
(:meth:`AboutTab.starting_values`). Opened for nobody, it is as it always was.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Optional

from labkit.gui_env import run_event_loop, sanitize_input_method_environment

sanitize_input_method_environment()

import yaml
from PyQt6.QtCore import QSize, QTimer
from PyQt6.QtWidgets import (
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QTabWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from labkit import about as about_mod
from labkit.description.disk_conflict import (
    UNREADABLE,
    DiffWords,
    DiskQuestionLabels,
    ask_changed_on_disk,
    what_differs,
)
from labkit.handover import take_person, titled
from labkit.io_utils import atomic_write_text
from labkit.ui import settings as ui_settings
from labkit.ui.excepthook import install_excepthook
from labkit.ui.icons import configure_identity, icon
from labkit.ui.theme import Category, apply_theme, theme_toggle_icon, toggle_theme
from labkit.ui.widgets import ActionButton, Card, TopBar

from .. import APP_NAME
from .. import config_validation
from .. import design_csv
from .. import layout
from .. import portable
from .. import experiment_types as _et
from .. import project as project_mod
from .. import ui as _pytrack_ui  # noqa: F401 - pyTrack's choices for the kit
from ..help import HelpButton, topbar_help_button
from .common import status_bar, status_bar_message
from ._config_tabs import (
    AboutTab,
    CountingRegionsTab,
    DesignTab,
    GlobalTab,
    TrackingRegionsTab,
    TrialsTab,
)

#: The window's title with no file open, and the title the Lab Hub's App
#: Manifest gives it (``labapp.toml``, ``[windows.config]``).
WINDOW_TITLE = f"{APP_NAME} — Config Editor"

#: The question asked when the config changed on disk since the window read
#: it, in pyTrack's words (pyLabKit's ``ask_changed_on_disk``).
DISK_QUESTION = DiskQuestionLabels(
    title="The file changed on disk",
    text="{name} has changed on disk since this window read it.",
    informative=(
        "Another program or window wrote it: a catalogue that files the "
        "recording rewrites its description, for one.\n\n{differs}\n\n"
        "Reload it to see what it holds now: the edits in this window are "
        "lost and nothing is written. Or overwrite it with what this window "
        "shows."),
    reload="Reload from disk",
    overwrite="Overwrite",
    gone_title="The file is gone",
    gone_text="{name} is no longer on disk.",
    gone_informative=(
        "It was there when this window read it, and has since been moved, "
        "renamed or deleted.\n\nSaving writes it again, here, with what this "
        "window shows."),
    gone_button="Save it again",
)

#: How the file differs, said in that question.
DIFF_WORDS = DiffWords(not_yaml="It no longer reads as YAML.")


class ConfigEditorWindow(QMainWindow):
    """Main window for the Config Editor app."""

    def __init__(self, initial_path: str | None = None,
                 person: str | None = None) -> None:
        super().__init__()
        #: Whom the window was opened for, a lab handle such as ``scott``, or
        #: ``None`` (labkit.handover). Fixed for as long as the
        #: window is open: it is in the title and is the Experimenter of a
        #: recording that names none.
        self.person: str | None = person
        ## 25% narrower than it was (1200): the widest thing in it is the
        ## regions table, and the Parameter-override fields that used to
        ## stretch to fill the rest are now two narrow columns.
        self.resize(900, 820)
        self._current_path: Optional[Path] = None
        self._disk_text: str = ""  # yaml serialized at last load/save
        # True while _load_path is populating the tabs, so the experiment-type
        # change signal does not pop a "seed regions?" dialog during a load.
        self._loading: bool = False
        # The document as loaded. Saving edits only the sections this editor
        # owns, so keys it does not display (scripts:, anything hand-added)
        # survive a load/save round trip.
        self._loaded_config: dict = {}
        # A single non-modal Script Editor. Two of them would both hold a
        # snapshot of the same file and the last one to save would win.
        self._script_editor: Optional[QMainWindow] = None
        # Each file's text as this window last read or wrote it (None: there
        # was no file). Another program may write the config while it is
        # open here — a catalogue rewrites about: once the recording is
        # filed — so a save compares the file with this first and never
        # overwrites a change silently (ADR-0019).
        self._file_as_read: dict[str, Optional[str]] = {}
        # The folder the window works for (:meth:`_set_replicate`): the
        # config's own, or the replicate it was opened on when that reads its
        # recording's config (ADR-0020). None until a config is in hand.
        self._replicate: Optional[Path] = None

        self._build_ui()
        ## Titled from the start, and for whom: the config named below may be
        ## one the window cannot open, and then nothing else titles it.
        self._set_title(None)

        # Resolve initial path: explicit arg, cwd, or package default.
        if initial_path:
            candidate = Path(initial_path).expanduser().resolve()
            ## The replicate's own folder: where its removed_regions.yaml
            ## is, even when its config is its recording's (ADR-0021).
            replicate = candidate if candidate.is_dir() else candidate.parent
            if candidate.is_dir():
                ## A replicate holding tracking_member.yaml reads its
                ## recording's own config, which is the one to open and save
                ## (ADR-0020): no copy is made.
                named = layout.config_location(candidate)
                if named.problem:
                    ## Never adopt a path the pointer cannot reach: saving
                    ## would create a config where none should be.
                    QMessageBox.warning(self, "Cannot open the config",
                                        named.problem)
                    return
                candidate = Path(named.path)
            if candidate.exists():
                self._load_path(candidate, replicate=replicate)
                return
            # An explicit target that doesn't exist yet stays the target: the
            # cwd/package fallback below would silently open an unrelated
            # config — and then save the user's edits over that file.
            self._current_path = candidate
            self._remember_as_read(candidate, None)
            self._about_tab.set_location(candidate)
            ## Its recording is there already, so From data is offered from
            ## the start: the Lab Hub's wizard opens the editor this way.
            self._set_replicate(replicate)
            self._set_title(candidate)
            return

        for cwd_candidate in (
            Path.cwd() / "tracking_config.yaml",
            Path(__file__).resolve().parents[2] / "tracking_config.yaml",
        ):
            if cwd_candidate.exists():
                self._load_path(cwd_candidate)
                return

        self._set_title(None)

    # ==================================================================
    # UI construction
    # ==================================================================

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        outer = QVBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # ── Top bar ─────────────────────────────────────────────────────
        self._top_bar = TopBar("Config Editor")
        btn_new = QToolButton()
        btn_new.setIcon(icon("new"))
        btn_new.setIconSize(QSize(18, 18))
        btn_new.setAutoRaise(True)
        btn_new.setToolTip("New project from an Experiment Type…")
        btn_new.clicked.connect(self._new_project)
        self._top_bar.add_right(btn_new)

        btn_open = QToolButton()
        btn_open.setIcon(icon("open"))
        btn_open.setIconSize(QSize(18, 18))
        btn_open.setAutoRaise(True)
        btn_open.setToolTip("Open a YAML config")
        btn_open.clicked.connect(self._open_dialog)
        self._top_bar.add_right(btn_open)

        btn_save = QToolButton()
        btn_save.setIcon(icon("save"))
        btn_save.setIconSize(QSize(18, 18))
        btn_save.setAutoRaise(True)
        btn_save.setToolTip("Save")
        btn_save.clicked.connect(self._save)
        self._top_bar.add_right(btn_save)

        btn_save_as = QToolButton()
        btn_save_as.setIcon(icon("save_as"))
        btn_save_as.setIconSize(QSize(18, 18))
        btn_save_as.setAutoRaise(True)
        btn_save_as.setToolTip("Save as…")
        btn_save_as.clicked.connect(self._save_as)
        self._top_bar.add_right(btn_save_as)

        btn_script = QToolButton()
        btn_script.setIcon(icon("scripts", category=Category.SCRIPTS))
        btn_script.setIconSize(QSize(18, 18))
        btn_script.setAutoRaise(True)
        btn_script.setToolTip("Open the Script Editor")
        btn_script.clicked.connect(self._launch_script_editor)
        self._top_bar.add_right(btn_script)

        self._top_bar.add_right(
            topbar_help_button("config_overview", self)
        )

        self._btn_theme = QToolButton()
        self._btn_theme.setIcon(
            theme_toggle_icon()
        )
        self._btn_theme.setIconSize(QSize(18, 18))
        self._btn_theme.setAutoRaise(True)
        self._btn_theme.setToolTip("Toggle light / dark theme")
        self._btn_theme.clicked.connect(self._toggle_theme)
        self._top_bar.add_right(self._btn_theme)
        outer.addWidget(self._top_bar)

        # ── File path bar ───────────────────────────────────────────────
        path_bar = QWidget()
        pbl = QHBoxLayout(path_bar)
        pbl.setContentsMargins(16, 8, 16, 8)
        pbl.setSpacing(8)
        self._path_label = QLabel("No file loaded")
        self._path_label.setStyleSheet("color: palette(text); font-weight: 500;")
        self._dirty_label = QLabel("")
        self._dirty_label.setStyleSheet("color: #f59e0b; font-weight: 600;")
        pbl.addWidget(self._path_label, 1)
        pbl.addWidget(self._dirty_label)
        outer.addWidget(path_bar)

        # Tabs (wrapped in a Card)
        tabs_card = Card(
            "Configuration",
            category=Category.NEUTRAL,
            subtitle="Say what the recording is, set its design, edit the "
                     "global settings, and the tracking and counting regions.",
            icon_name="config",
        )
        tabs_card.add_title_widget(
            HelpButton("config_overview", tooltip="Config file overview")
        )
        self._tabs = QTabWidget()
        self._global_tab = GlobalTab()
        self._tracking_tab = TrackingRegionsTab(self._global_tab)
        self._counting_tab = CountingRegionsTab()
        self._about_tab = AboutTab(self._global_tab, person=self.person)
        self._design_tab = DesignTab(self._global_tab, self._about_tab)
        ## A DDrop experiment's trials and flies (ADR-0022): in the tab bar
        ## only for the DDrop tracker, or while the config has a trials:
        ## section, so every other experiment keeps the tabs it always had.
        ## A DDrop design is by trial, so it takes the place of Tracking
        ## regions there (ADR-0025).
        self._trials_tab = TrialsTab(self._global_tab, self._tracking_tab)
        self._tabs.addTab(self._about_tab, "About")
        self._tabs.addTab(self._design_tab, "Design")
        self._tabs.addTab(self._global_tab, "Global")
        self._tabs.addTab(self._tracking_tab, "Tracking regions")
        self._tabs.addTab(self._counting_tab, "Counting regions")
        self._tabs.setCurrentWidget(self._about_tab)
        self._update_region_tabs()
        self._global_tab.tracking_type.currentIndexChanged.connect(self._update_region_tabs)
        self._global_tab.experimentTypeChanged.connect(self._update_region_tabs)
        ## Tubes edited on the Tracking regions tab show up as rows.
        self._tabs.currentChanged.connect(self._on_tab_changed)
        for tab in (self._tracking_tab, self._trials_tab):
            tab.import_btn.clicked.connect(self._import_design_csv)
            tab.export_btn.clicked.connect(self._export_design_csv)
        # When the user picks a typed Experiment Type, offer to seed its required
        # counting regions (never deleting existing ones).
        self._global_tab.experimentTypeChanged.connect(self._maybe_seed_required_regions)
        # When a typed rig fixes the plate (Valence Max=36, Colosseum=24), lay
        # out the tracking regions on rig change.
        self._global_tab.rigChanged.connect(self._maybe_populate_tracking_regions)
        tabs_card.add_body(self._tabs)
        outer.addWidget(tabs_card, 1)

        # Poll the form vs. disk so the "unsaved changes" indicator stays live.
        self._refresh_timer = QTimer(self)
        self._refresh_timer.setInterval(400)
        self._refresh_timer.timeout.connect(self._refresh_dirty)
        self._refresh_timer.start()

    # ==================================================================
    # Load / save
    # ==================================================================

    @staticmethod
    def scaffold_project(parent_dir, name: str, type_name: str):
        """Create a new project folder for an Experiment Type and return the path
        to its ``tracking_config.yaml``.

        Makes ``<parent>/<name>/`` with ``data/``, ``analysis/``, ``qc/`` and a
        minimal, intentionally-incomplete ``tracking_config.yaml`` from the
        type's scaffold (rig unset, required regions stubbed). Pure filesystem
        work — no Qt — so it is unit-testable. Raises if the folder exists, and
        ``ValueError`` for a name Windows cannot make, on every system
        (:mod:`pytrackinganalysis.portable`).
        """
        project = Path(parent_dir) / name
        if project.exists():
            raise FileExistsError(f"'{project}' already exists.")
        refusal = portable.new_name_refusal(name, "a project folder's name")
        if refusal:
            raise ValueError(refusal)
        (project / "data").mkdir(parents=True, exist_ok=False)
        (project / "analysis").mkdir(exist_ok=True)
        (project / "qc").mkdir(exist_ok=True)
        config = _et.get_experiment_type(type_name).scaffold_config()
        config_path = project / "tracking_config.yaml"
        atomic_write_text(
            config_path,
            lambda handle: yaml.dump(config, handle, default_flow_style=False,
                                     allow_unicode=True, sort_keys=False),
        )
        return config_path

    def _new_project(self) -> None:
        types = _et.available_experiment_types()
        labels = [t.display_name for t in types]
        label, ok = QInputDialog.getItem(
            self, "New project", "Experiment type:", labels, 0, False)
        if not ok:
            return
        chosen = next(t for t in types if t.display_name == label)
        name, ok = QInputDialog.getText(self, "New project", "Project folder name:")
        name = name.strip()
        if not ok or not name:
            return
        ## Asked before the place: a name Windows cannot make is refused on
        ## every system, wherever it would go.
        refusal = portable.new_name_refusal(name, "a project folder's name")
        if refusal:
            QMessageBox.warning(self, "New project", refusal)
            return
        parent = QFileDialog.getExistingDirectory(self, "Choose where to create the project")
        if not parent:
            return
        try:
            config_path = self.scaffold_project(parent, name, chosen.name)
        except FileExistsError:
            QMessageBox.warning(self, "New project",
                                f"A folder named '{name}' already exists there.")
            return
        except Exception as err:  # noqa: BLE001
            QMessageBox.critical(self, "New project", f"Could not create project:\n{err}")
            return
        self._load_path(config_path)
        QMessageBox.information(
            self, "New project",
            f"Created {config_path.parent}.\n\nNext: choose a rig, fill in the "
            "tracking regions, and put the DTrack export in data/.")

    def _open_dialog(self) -> None:
        start = str(self._current_path.parent) if self._current_path else os.getcwd()
        path, _ = QFileDialog.getOpenFileName(
            self, "Open config", start, "YAML files (*.yaml *.yml);;All files (*)"
        )
        if path:
            self._load_path(Path(path))

    def _load_path(self, path: Path, replicate=None) -> None:
        """Open the config at *path*. *replicate* is the folder whose removed
        regions the Tracking Regions tab shows: the config's own folder unless
        the window was opened on a replicate that reads another's config."""
        if path.name.lower() == layout.MEMBER_FILENAME:
            ## The pointer is the catalogue's file, never a config: open the
            ## config it names, for the replicate holding it (ADR-0020), as
            ## opening the replicate's folder does. Loaded as it is, a save
            ## would write a config into it.
            named = layout.config_location(path.parent)
            if named.problem:
                QMessageBox.warning(self, "Cannot open the config", named.problem)
                return
            path, replicate = Path(named.path), path.parent
        try:
            with open(path, encoding="utf-8") as f:
                text = f.read()
                config = yaml.safe_load(text) or {}
        except Exception as err:  # noqa: BLE001
            QMessageBox.critical(self, "Error", f"Could not load file:\n{err}")
            return
        self._loaded_config = config if isinstance(config, dict) else {}
        self._about_tab.set_location(path)
        self._set_replicate(Path(replicate) if replicate is not None else path.parent)
        self._loading = True
        try:
            self._global_tab.load(config)
            self._tracking_tab.load(config)
            self._counting_tab.load(config)
            ## Last: its level rows follow the factors the Design tab now holds.
            self._about_tab.load(config)
        finally:
            self._loading = False
        # A freshly opened project with no regions yet gets them laid out
        # silently: the rig's fixed plate for a type that has one (e.g. a
        # scaffolded Valence project), else the plate the recording holds.
        # Only when empty — an existing plate is never touched on load.
        t = self._global_tab.current_experiment_type()
        rig = self._global_tab.tracking_rig.currentData()
        expected = t.regions_for_rig(rig) if hasattr(t, "regions_for_rig") else None
        if not self._tracking_tab.region_names():
            if expected:
                self._tracking_tab.set_region_names(expected, self._plate(t, rig))
            else:
                self._tracking_tab.merge_region_names(self._tracking_tab.data_region_names())
        ## After the tubes: a trial's rows are its tubes.
        self._trials_tab.load(config, ddrop_design=self._is_ddrop())
        self._update_region_tabs()
        self._current_path = path
        self._remember_as_read(path, text)
        self._disk_text = yaml.safe_dump(config, default_flow_style=False, sort_keys=False)
        self._set_title(path)
        self._refresh_dirty()
        ui_settings.add_recent_project(path.parent)

    def _set_replicate(self, folder: Path) -> None:
        """Work for the replicate in *folder*: its removed regions are kept
        there (ADR-0021), and its recording is the one From data reads, found
        as the loader finds it (ADR-0016, ADR-0018). It is the config's own
        folder, unless the window was opened on a replicate that reads its
        recording's config (ADR-0020), which it stays for as long as that
        config is open, a reload from disk included."""
        self._replicate = folder
        self._tracking_tab.set_regions_source(
            lambda: project_mod.tracking_regions_in_data(folder))
        self._tracking_tab.set_removals_location(folder)
        self._trials_tab.set_trials_source(
            lambda: project_mod.trial_files_in_data(folder))

    def _is_ddrop(self) -> bool:
        return self._global_tab.tracking_type.currentData() == "DDROPTRACKER"

    def _update_region_tabs(self, *_args) -> None:
        """For a DDrop tracker, the Trials tab in the place of Tracking
        regions: its design is trial by trial (ADR-0025). Otherwise Tracking
        regions, and the Trials tab after it only while it holds trials (so a
        trials: section the analysis would refuse can be seen and cleared)."""
        ddrop = self._is_ddrop()
        index = self._tabs.indexOf(self._tracking_tab)
        if ddrop and index >= 0:
            self._tabs.removeTab(index)
        elif not ddrop and index < 0:
            self._tabs.insertTab(self._tabs.indexOf(self._global_tab) + 1,
                                 self._tracking_tab, "Tracking regions")
        shown = ddrop or bool(self._trials_tab.dump()["trials"])
        index = self._tabs.indexOf(self._trials_tab)
        if shown and index < 0:
            anchor = self._tracking_tab if not ddrop else self._global_tab
            self._tabs.insertTab(self._tabs.indexOf(anchor) + 1,
                                 self._trials_tab, "Trials")
        elif not shown and index >= 0:
            self._tabs.removeTab(index)

    def _on_tab_changed(self, index: int) -> None:
        if self._tabs.widget(index) is self._trials_tab:
            self._trials_tab.refresh()

    # ==================================================================
    # A design from a CSV
    # ==================================================================

    def _design_csv_start(self) -> str:
        """Where the import dialog opens: the R code's ExpDesign.csv when the
        recording has one, else the replicate's folder."""
        folder = self._replicate or (self._current_path.parent if self._current_path
                                     else Path.cwd())
        location = layout.data_location(str(folder))
        if not location.problem:
            for name in sorted(os.listdir(location.path)) if os.path.isdir(location.path) else ():
                if name.lower() == "expdesign.csv":
                    return os.path.join(location.path, name)
        return str(folder)

    def _import_design_csv(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Import design CSV", self._design_csv_start(),
            "CSV files (*.csv *.txt);;All files (*)")
        if path:
            self.import_design_csv(Path(path))

    def import_design_csv(self, path: Path, *, ask: bool = True) -> bool:
        """Fill the tables from the design CSV at *path*, once the user has
        seen what it does; True when it was imported. Nothing is saved."""
        title = "Import design CSV"
        try:
            design = design_csv.read_design_csv(path, self._global_tab.get_factors())
        except (OSError, UnicodeDecodeError, ValueError) as err:
            QMessageBox.warning(self, title, f"{path.name} was not imported.\n\n{err}")
            return False
        if design.trials and not self._is_ddrop():
            QMessageBox.warning(
                self, title,
                f"{path.name} was not imported: its Run or Trial column gives "
                "each trial its tubes, and only a DDrop experiment has trials. "
                "Choose the DDrop Experiment type first, or leave the column out.")
            return False
        if self._is_ddrop() and not design.trials:
            QMessageBox.warning(
                self, title,
                f"{path.name} was not imported: a DDrop experiment's tracking "
                "regions hold different flies in different trials, so its "
                "design gives each trial's regions their own. Add a Trial (or "
                "Run) column, and a Fly column for flies dropped again.")
            return False
        summary = "\n".join(self._design_summary(design, path))
        if ask and QMessageBox.question(
                self, title, f"{summary}\n\nImport it? Nothing is saved until "
                             "you press Save.") != QMessageBox.StandardButton.Yes:
            return False
        self._global_tab.add_levels(design.added)
        if design.trials:
            self._trials_tab.apply_design(design.trials)
        else:
            self._tracking_tab.apply_treatments(design.regions)
        self._update_region_tabs()
        self._tabs.setCurrentWidget(self._trials_tab if design.trials
                                    else self._tracking_tab)
        return True

    def _design_summary(self, design, path: Path) -> list[str]:
        """What importing *design* will do, in a few lines."""
        from collections import Counter

        from .. import ddrop

        lines = [f"{path.name}: {design.rows} rows."]
        have = self._tracking_tab.region_names()
        if design.trials:
            trials = sorted({t for t, _ in design.trials})
            flies = ddrop.flies_by_treatment(
                (e["fly"] or ddrop.default_fly(t, tube), design.treatment(e["levels"]))
                for (t, tube), e in design.trials.items())
            named = len({e["fly"] for e in design.trials.values() if e["fly"]})
            lines.append(
                f"Trials {ddrop._spans(trials)}: {len(design.trials)} tracking "
                f"regions across them, in {len(design.tubes())} tracking regions; "
                f"{named} flies named, the rest a fly each.")
            lines.append("Flies by treatment: " + ", ".join(
                f"{name} ×{n}" for name, n in flies.items()) + ".")
            if self._trials_tab.dump()["trials"]:
                lines.append("The trials, flies and treatments the Trials tab "
                             "assigns now are replaced by the file's.")
        else:
            new = [t for t in design.regions if t not in have]
            line = f"{len(design.regions)} tubes"
            if new:
                line += (f", {len(new)} of them not in the table yet and added: "
                         + ", ".join(new[:12]) + (" ..." if len(new) > 12 else ""))
            lines.append(line + ".")
            counts = Counter(design.treatment(levels) or "no treatment"
                             for levels in design.regions.values())
            lines.append("Tube treatments: " + ", ".join(
                f"{name} ×{n}" for name, n in counts.items()) + ".")
        if design.added:
            lines.append("Added to the design: " + "; ".join(
                f"{f}: {', '.join(levels)}" for f, levels in design.added.items()) + ".")
        if design.ignored:
            lines.append("Columns not read: " + ", ".join(design.ignored) + ".")
        kept = [t for t in have if t not in design.regions]
        if kept and not design.trials:
            lines.append("Tubes not in the file keep their treatments: "
                         + ", ".join(kept[:12]) + (" ..." if len(kept) > 12 else "") + ".")
        recorded = self._tracking_tab.data_region_names()
        strangers = [t for t in design.tubes() if recorded and t not in recorded]
        if strangers:
            lines.append("Not tracking regions of the recording (check the "
                         "names): " + ", ".join(strangers[:12])
                         + (" ..." if len(strangers) > 12 else "") + ".")
        return lines

    def _export_design_csv(self) -> None:
        factors = self._global_tab.get_factors()
        if self._is_ddrop():
            self._trials_tab.refresh()
            rows = self._trials_tab.design_rows()
        else:
            rows = {}
        text = (design_csv.design_csv_text(factors, {}, rows) if rows else
                design_csv.design_csv_text(factors, self._tracking_tab.levels_by_region()))
        folder = self._replicate or (self._current_path.parent if self._current_path
                                     else Path.cwd())
        path, _ = QFileDialog.getSaveFileName(
            self, "Export design CSV", str(Path(folder) / "design.csv"),
            "CSV files (*.csv);;All files (*)")
        if not path:
            return
        refusal = portable.new_path_refusal(path, "a file's name")
        if refusal:
            QMessageBox.warning(self, "Export design CSV", refusal)
            return
        try:
            ## Filled in Excel, so written as the result tables are: with the
            ## mark that makes Excel read it as UTF-8. Import reads it back.
            atomic_write_text(path, lambda handle: handle.write(text),
                              encoding=portable.TABLE_ENCODING)
        except OSError as err:
            QMessageBox.critical(self, "Export design CSV", f"Could not write it:\n{err}")
            return
        QMessageBox.information(
            self, "Export design CSV",
            f"Design written to:\n{path}\n\nFill it in, then Import design "
            "CSV to bring it back.")

    def _save(self) -> None:
        if self._current_path is None:
            self._save_as()
            return
        self._write(self._current_path)

    def _save_as(self) -> None:
        start = str(self._current_path) if self._current_path else "tracking_config.yaml"
        path, _ = QFileDialog.getSaveFileName(
            self, "Save config", start, "YAML files (*.yaml *.yml);;All files (*)"
        )
        refusal = portable.new_path_refusal(path, "a file's name") if path else ""
        if refusal:
            QMessageBox.warning(self, "Save config", refusal)
            return
        ## Only a file that was written is adopted: a refused save leaves the
        ## window on its own file, with its unsaved removals still ticked.
        if path and self._write(Path(path)):
            self._current_path = Path(path)
            self._about_tab.set_location(self._current_path)
            ## The removals just saved were the old folder's; the new
            ## config's folder has its own.
            self._set_replicate(self._current_path.parent)
            self._set_title(self._current_path)

    def _maybe_seed_required_regions(self) -> None:
        """Offer to add a typed Experiment Type's required counting regions.

        Fires when the user changes the Experiment Type (suppressed during a
        load). Never deletes existing regions — it only appends the missing
        required ones, so the user resolves any extras themselves.
        """
        if self._loading:
            return
        t = self._global_tab.current_experiment_type()
        required = getattr(t, "required_counting_regions", None)
        if not required:
            return
        have = self._counting_tab.labels()
        missing = [k for k in required if k not in have]
        if not missing:
            return
        stub = t.scaffold_config().get("counting_regions") or {}
        resp = QMessageBox.question(
            self,
            f"{t.display_name} counting regions",
            f"{t.display_name} requires counting regions {list(required)} "
            f"(in that order).\nMissing: {missing}.\n\n"
            "Add the missing region(s) now? Existing regions are kept — remove "
            "any extras manually.",
        )
        if resp == QMessageBox.StandardButton.Yes:
            for key in missing:
                aliases = (stub.get(key) or {}).get("alias", key)
                self._counting_tab.add_region(key, aliases)
            self._tabs.setCurrentWidget(self._counting_tab)

    @staticmethod
    def _plate(experiment_type, rig) -> dict | None:
        """The rig's plate geometry from the Experiment Type, or None.

        The type owns which wells face which way (Valence on Arena Max flips
        T_0..T_17); laying the plate out without asking it produced an all-+1
        table that disagreed with the same config built from scratch."""
        getter = getattr(experiment_type, "tracking_regions_for_rig", None)
        return getter(rig) if getter is not None else None

    def _maybe_populate_tracking_regions(self, rig: str) -> None:
        """Lay out a typed Experiment Type's fixed plate when the rig is chosen.

        Fires on rig change (suppressed during a load). Fills an empty table
        silently; if regions are already present and don't match, asks before
        replacing them, so treatment assignments are never wiped without consent.
        """
        if self._loading:
            return
        t = self._global_tab.current_experiment_type()
        expected = t.regions_for_rig(rig) if hasattr(t, "regions_for_rig") else None
        if not expected:
            ## No fixed plate: an empty table takes the recording's regions
            ## (Paired Open Field); a filled one is the user's to change, with
            ## the From-data button.
            if not self._tracking_tab.region_names():
                self._tracking_tab.merge_region_names(self._tracking_tab.data_region_names())
            return
        have = self._tracking_tab.region_names()
        ## Not just the default plate: a rig run at more than one size (the
        ## 18- and 24-well Colosseum) must not have a perfectly valid plate
        ## offered up for replacement — accepting would reset every treatment
        ## assignment on it.
        if hasattr(t, "regions_match_rig"):
            if t.regions_match_rig(rig, have) and have:
                return
        elif have == expected:
            return
        if have:
            sizes = getattr(t, "region_counts_for_rig", lambda _r: ())(rig)
            wanted = (f"{len(expected)}" if len(sizes) < 2 else
                      " or ".join(str(n) for n in sorted(sizes)))
            resp = QMessageBox.question(
                self,
                f"{t.display_name} tracking regions",
                f"{t.display_name} on this rig needs {wanted} tracking "
                f"regions (T_0..T_n).\n\n"
                f"Replace the current {len(have)} region(s) with "
                f"{len(expected)}? Treatment assignments will be reset.",
            )
            if resp != QMessageBox.StandardButton.Yes:
                return
        self._tracking_tab.set_region_names(expected, self._plate(t, rig))
        self._tabs.setCurrentWidget(self._tracking_tab)

    def _write(self, path: Path) -> bool:
        """Write the config to *path*; True when it was written."""
        errors = self._global_tab.validation_errors()
        if errors:
            # Writing anyway would drop the offending fields from the file and
            # leave the analysis running on rig defaults without telling anyone.
            QMessageBox.warning(
                self,
                "Fix these fields first",
                "The config was not saved:\n\n  • " + "\n  • ".join(errors),
            )
            return False

        config = self._dump_config()

        # A typed experiment fails hard at load (ADR-0001), so block a save that
        # would produce a config the pipeline will refuse. Custom stays lenient.
        exp_type = self._global_tab.current_experiment_type()
        if not exp_type.is_custom:
            problems = config_validation.validate_config(config)
            if problems:
                QMessageBox.warning(
                    self,
                    f"{exp_type.display_name} configuration is incomplete",
                    "The config was not saved — a typed experiment must be valid "
                    "to load:\n\n  • " + "\n  • ".join(problems),
                )
                return False
        if not self._settle_change_on_disk(path):
            return False
        try:
            # Atomic: the config is the project's only definition of the
            # experiment, and a plain open(path, "w") truncates it before the
            # first byte is written.
            atomic_write_text(
                path,
                lambda handle: yaml.dump(
                    config, handle,
                    default_flow_style=False, allow_unicode=True, sort_keys=False,
                ),
            )
        except Exception as err:  # noqa: BLE001
            QMessageBox.critical(self, "Error", f"Could not save file:\n{err}")
            return False
        self._remember_as_read(path, self._text_on_disk(path))
        self._about_tab.note_saved(config)
        self._disk_text = yaml.safe_dump(config, default_flow_style=False, sort_keys=False)
        ## The replicate's removed regions are a file of their own, written
        ## only once the config is (ADR-0021).
        try:
            removals_saved = self._tracking_tab.save_removals()
        except (OSError, ValueError) as err:
            removals_saved = ""
            QMessageBox.warning(
                self, "Removed regions not saved",
                f"The config was saved, but the removed regions were not:\n\n{err}")
        self._refresh_dirty()
        message = f"Config saved to:\n{path}"
        if removals_saved:
            message += f"\n\n{removals_saved}"
        ## Advice, never a refusal (an absolute data_folder: still works, and
        ## nothing in about: is ever more than a note).
        notes = config_validation.config_warnings(config)
        if notes:
            message += "\n\nNote:\n  • " + "\n  • ".join(notes)
        QMessageBox.information(self, "Saved", message)
        return True

    # ==================================================================
    # Changed on disk
    # ==================================================================

    #: The text of a file that is there but cannot be read: equal to nothing
    #: this window ever read, so it always counts as a change.
    _UNREADABLE = UNREADABLE

    @staticmethod
    def _file_key(path) -> str:
        """One name per file, however it was reached."""
        return os.path.normcase(os.path.realpath(str(path)))

    @classmethod
    def _text_on_disk(cls, path):
        """The file's text now, ``None`` when there is no such file."""
        try:
            with open(path, encoding="utf-8") as handle:
                return handle.read()
        except FileNotFoundError:
            return None
        except (OSError, UnicodeDecodeError):
            return cls._UNREADABLE

    def _remember_as_read(self, path, text) -> None:
        """Note *text* as what *path* held when this window last read or
        wrote it. A file that could not be read back is not watched: there
        is nothing to compare the next save with."""
        key = self._file_key(path)
        if text is self._UNREADABLE:
            self._file_as_read.pop(key, None)
        else:
            self._file_as_read[key] = text

    def _settle_change_on_disk(self, path: Path) -> bool:
        """True when the save to *path* may go ahead.

        If the file is not as this window last read or wrote it, another
        program has written it since, and the person decides: reload it,
        which discards the edits here and writes nothing, or overwrite it. A
        file this window never opened (Save as) is the file dialog's to ask
        about.
        """
        key = self._file_key(path)
        if key not in self._file_as_read:
            return True
        before, now = self._file_as_read[key], self._text_on_disk(path)
        if now == before:
            return True
        choice = self._ask_changed_on_disk(path, before, now)
        if choice == "reload":
            ## Still the same replicate: for one reading its recording's
            ## config, the removals are not beside the config.
            same = (self._current_path is not None
                    and self._file_key(self._current_path) == key)
            self._load_path(path, replicate=self._replicate if same else None)
        return choice == "overwrite"

    def _ask_changed_on_disk(self, path: Path, before, now) -> str:
        """Ask what to do about *path* having changed on disk:
        ``"reload"``, ``"overwrite"`` or ``"cancel"`` (Enter and Esc both
        write nothing). The question is pyLabKit's, in pyTrack's words."""
        if now is None:
            return ask_changed_on_disk(self, DISK_QUESTION, name=path.name, gone=True)
        return ask_changed_on_disk(self, DISK_QUESTION, name=path.name,
                                   differs=self._what_differs(before, now))

    @classmethod
    def _what_differs(cls, before, now) -> str:
        """One sentence on how the file differs from what this window read,
        for the person deciding."""
        return what_differs(before, now, DIFF_WORDS)

    def _dump_config(self) -> dict:
        """The document to write: the loaded YAML with this editor's sections replaced.

        Rebuilding the document from the three visible tabs alone would drop every
        top-level key the editor does not render — ``scripts:`` most importantly —
        and any hand-added key inside ``global:``.
        """
        config: dict = dict(self._loaded_config)

        dumped_global = self._global_tab.dump().get("global", {})
        owned = self._global_tab.owned_keys()
        # Walk the loaded keys first so the on-disk key order survives a save.
        merged_global: dict = {}
        for key, value in (config.get("global") or {}).items():
            if key in dumped_global:
                merged_global[key] = dumped_global[key]
            elif key not in owned:
                merged_global[key] = value  # not ours to touch — keep verbatim
            # An owned key the tab no longer produces was cleared by the user.
        for key, value in dumped_global.items():
            merged_global.setdefault(key, value)
        config["global"] = merged_global

        # data_folder: is top level and this config's alone (ADR-0018). An
        # empty field means "read data/", so the key is dropped rather than
        # written blank; a config that never had one stays without it.
        data_folder = self._global_tab.data_folder_value()
        if data_folder:
            config["data_folder"] = data_folder
        else:
            config.pop("data_folder", None)

        # The region tabs always emit their key, so an empty table means "the
        # user deleted every region" — not "this tab has nothing to say".
        # config.update({}) used to be a no-op, which silently wrote the
        # previous plate's regions back out.
        sections = [self._trials_tab.dump(), self._counting_tab.dump()]
        if self._is_ddrop():
            # A DDrop recording's tubes are its trial files' and their design
            # is trials:, so tracking_regions says nothing (ADR-0025): empty,
            # as a new DDrop config writes it.
            if "tracking_regions" in config or not self._loaded_config:
                config["tracking_regions"] = {}
        else:
            sections.insert(0, self._tracking_tab.dump())
        for section in sections:
            for key, value in section.items():
                if value:
                    config[key] = value
                else:
                    config.pop(key, None)
        return self._with_about(config)

    def _with_about(self, config: dict) -> dict:
        """*config* with the About tab's ``about:`` (ADR-0019): none when
        the form is blank, and the file's own value, untouched, while nobody
        has edited it. A config that never had one stays without it."""
        key = about_mod.ABOUT_KEY
        dumped = self._about_tab.dump()
        if key not in dumped:
            config.pop(key, None)
            return config
        if key in config:
            config[key] = dumped[key]          # where the file already has it
            return config
        ## New to this file: first, so what the recording is reads before how
        ## it is analysed — after data_folder: when the file leads with one.
        lead = [name for name in list(config)[:1]
                if name == config_validation.DATA_FOLDER_KEY]
        return {**{name: config[name] for name in lead}, key: dumped[key],
                **{name: value for name, value in config.items()
                   if name not in lead}}

    # ==================================================================
    # Dirty indicator
    # ==================================================================

    def _refresh_dirty(self) -> None:
        try:
            text = yaml.safe_dump(
                self._dump_config(), default_flow_style=False, sort_keys=False
            )
        except Exception:  # noqa: BLE001
            return
        dirty = text != self._disk_text or self._tracking_tab.removals_changed()
        self._dirty_label.setText("●  unsaved changes" if dirty else "")

    def _set_title(self, path: Path | None) -> None:
        """Title the window: its name, the person it was opened for, and the
        file open, as ``pyTrack — Config Editor · scott — tracking_config.yaml``."""
        name = titled(WINDOW_TITLE, self.person)
        if path is None:
            self.setWindowTitle(name)
            self._path_label.setText("No file loaded")
            self._path_label.setToolTip("")
        else:
            self.setWindowTitle(f"{name} — {path.name}")
            self._path_label.setText(path.name)
            self._path_label.setToolTip(str(path))

    # ==================================================================
    # Theme toggle / Script Editor launcher
    # ==================================================================

    def _toggle_theme(self) -> None:
        toggle_theme(button=self._btn_theme)

    def _launch_script_editor(self) -> None:
        if self._current_path is None:
            QMessageBox.information(
                self,
                "Script Editor",
                "Open or save a YAML config first — scripts are stored alongside it.",
            )
            return
        # One editor per window. A second one would open its own snapshot of
        # the same file and whichever saved last would silently win.
        if self._script_editor is not None:
            try:
                self._script_editor.show()
                self._script_editor.raise_()
                self._script_editor.activateWindow()
                return
            except RuntimeError:  # the C++ object is gone — build a fresh one
                self._script_editor = None

        try:
            from ..script_editor.window import ScriptEditorWindow
        except Exception as err:  # noqa: BLE001
            QMessageBox.information(
                self,
                "Script Editor",
                f"The Script Editor could not be loaded:\n\n{err}",
            )
            return

        try:
            # The construction has to be inside the guard: a malformed
            # ``scripts:`` block raises in __init__, and an exception escaping a
            # Qt slot is escalated by PyQt6 to qFatal() — SIGABRT, taking the
            # user's unsaved config edits with it.
            ## A script's paths are read from the replicate's folder. That is
            ## the config's own, except for an analysis member, whose config
            ## is its run's (ADR-0020): only then is the folder named.
            replicate = self._replicate
            member = (replicate is not None and Path(replicate).resolve()
                      != Path(self._current_path).resolve().parent)
            editor = ScriptEditorWindow(
                self._current_path, parent=self,
                **({"experiment_dir": replicate} if member else {}))
        except Exception as err:  # noqa: BLE001
            QMessageBox.critical(self, "Script Editor", f"Could not open:\n{err}")
            return

        # The Script Editor writes the same file we do. Without this the next
        # Save here would rewrite the document from a snapshot predating the
        # scripts: it just stored, deleting every saved script.
        editor.scriptsSaved.connect(self._reload_external_changes)
        editor.destroyed.connect(self._forget_script_editor)
        self._script_editor = editor
        editor.show()

    def _forget_script_editor(self, *_args) -> None:
        self._script_editor = None

    def closeEvent(self, event) -> None:  # noqa: N802 — Qt API
        """The Script Editor is this window's child and goes with it: ask it
        first, so scripts changed and not saved are never dropped unasked."""
        editor = self._script_editor
        if editor is not None:
            try:
                settled = not editor.isVisible() or editor.close()
            except RuntimeError:  # its C++ side is already gone
                settled = True
            if not settled:
                event.ignore()
                return
        super().closeEvent(event)

    # Top-level sections this window renders and therefore owns; everything
    # else in the document belongs to whoever wrote it.
    _OWNED_SECTIONS = ("global", "tracking_regions", "trials", "counting_regions",
                       about_mod.ABOUT_KEY)

    def _reload_external_changes(self, path: str = "") -> None:
        """Re-read the sections this window does not own after a child wrote the file."""
        target = Path(path) if path else self._current_path
        if target is None:
            return
        try:
            with open(target, encoding="utf-8") as f:
                text = f.read()
            fresh = yaml.safe_load(text) or {}
        except Exception:  # noqa: BLE001 — a re-read failure must not kill the slot
            return
        if not isinstance(fresh, dict):
            return

        for key, value in fresh.items():
            if key not in self._OWNED_SECTIONS:
                self._loaded_config[key] = value
        # A section the other writer *removed* must not be resurrected either.
        for key in [k for k in self._loaded_config
                    if k not in self._OWNED_SECTIONS and k not in fresh]:
            del self._loaded_config[key]

        # The on-disk baseline moved, so re-anchor the dirty indicator to it.
        self._disk_text = yaml.safe_dump(fresh, default_flow_style=False, sort_keys=False)
        self._refresh_dirty()
        self._accept_child_write(target, text, fresh)

    def _accept_child_write(self, path, text: str, fresh: dict) -> None:
        """The Script Editor just wrote *path*: this window's own child, not
        a change to ask about at the next save — unless the sections this
        window shows are no longer what it read. Then another program wrote
        the file before the child did (the child starts from the file as it
        is, so it kept that), and the next save must still say so."""
        key = self._file_key(path)
        if key not in self._file_as_read:
            return
        before = self._file_as_read[key]
        try:
            read = yaml.safe_load(before) if isinstance(before, str) else None
        except yaml.YAMLError:
            return
        read = read if isinstance(read, dict) else {}
        shown = (*self._OWNED_SECTIONS, config_validation.DATA_FOLDER_KEY)
        missing = object()
        if all(read.get(name, missing) == fresh.get(name, missing) for name in shown):
            self._remember_as_read(path, text)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> int:
    """``pytrack-config [folder | tracking_config.yaml] [--person HANDLE]``:
    with no folder or file, the current folder's config.  The person is
    ``--person HANDLE`` or ``--person=HANDLE``, before or after the folder,
    else ``LABHUB_PERSON`` (:func:`labkit.handover.take_person`);
    with neither, the window is opened for nobody, as it always was."""
    app = QApplication.instance() or QApplication(sys.argv)
    app.setDesktopFileName("pytrack-config")
    # The badge on every window, and on Windows the taskbar's identity.
    configure_identity(app)
    mode = ui_settings.get("theme", "auto")
    apply_theme(app, mode=mode)

    person, rest = take_person(sys.argv[1:])
    initial = rest[0] if rest else None
    win = ConfigEditorWindow(initial_path=initial, person=person)
    install_excepthook(status_bar(win), owner=win, message=status_bar_message)
    win.show()
    return run_event_loop(app)


if __name__ == "__main__":
    raise SystemExit(main())
