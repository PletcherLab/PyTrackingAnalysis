"""The Config Editor's Trials tab (ADR-0022, ADR-0025) and its design-CSV
import and export: a DDrop design entered trial by trial, without clicking
through every tube.

Qt runs under the offscreen platform plugin; the module is skipped when a
QApplication cannot be created.
"""

from __future__ import annotations

import codecs
import os
from pathlib import Path

import pytest
import yaml

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PyQt6.QtWidgets")

from PyQt6.QtWidgets import QApplication, QMessageBox  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        try:
            app = QApplication([])
        except Exception as err:  # noqa: BLE001
            pytest.skip(f"Qt is unavailable: {err}")
    return app


@pytest.fixture
def dialogs(monkeypatch):
    from pytrackinganalysis.apps import config_editor as ce

    seen: dict[str, list] = {"information": [], "warning": [], "critical": [],
                             "question": []}
    for kind in ("information", "warning", "critical"):
        monkeypatch.setattr(ce.QMessageBox, kind,
                            lambda *a, _k=kind, **kw: seen[_k].append(a))
    monkeypatch.setattr(ce.QMessageBox, "question",
                        lambda *a, **kw: (seen["question"].append(a),
                                          QMessageBox.StandardButton.Yes)[1])
    return seen


TUBES = ["T_0", "T_1", "T_2"]
FACTORS = {"Genotype": ["Ctrl", "Mut"]}


def _write(root: Path, trials=None, tracker=True, regions=None) -> Path:
    """A DDrop config (tracking_regions empty, unless *regions*) over a
    recording of trials 1-3 whose workbook lists the tubes; or, without
    *tracker*, a plain one whose tubes are its tracking_regions."""
    if tracker:
        config = {"global": {"experiment_type": "DDrop", "tracking_rig": "ddrop",
                             "experimental_design_factors": FACTORS},
                  "tracking_regions": regions or {}}
    else:
        config = {"global": {"tracking_type": "TRACKER", "tracking_rig": "small_arena",
                             "experimental_design_factors": FACTORS},
                  "tracking_regions": {
                      t: {"experimental_factors": level, "x_location_multiplier": 1,
                          "y_location_multiplier": 1}
                      for t, level in zip(TUBES, ["Ctrl", "Ctrl", "Mut"])}}
    if trials is not None:
        config["trials"] = trials
    data = root / "data"
    data.mkdir(parents=True, exist_ok=True)
    if tracker:
        import pandas as pd

        for n in (1, 2, 3):
            (data / f"Drop_Data_{n}.csv").write_text("x\n")
        pd.DataFrame({"Name": TUBES, "Type": ["Tracking"] * 3}).to_excel(
            data / "Drop.xlsx", sheet_name="ROI", index=False)
    path = root / "tracking_config.yaml"
    path.write_text(yaml.safe_dump(config, sort_keys=False))
    return path


@pytest.fixture
def window(qapp, dialogs, tmp_path):
    from pytrackinganalysis.apps.config_editor import ConfigEditorWindow

    made = []

    def _open(trials=None, tracker=True, regions=None):
        w = ConfigEditorWindow(str(_write(tmp_path, trials, tracker, regions)))
        made.append(w)
        return w
    yield _open
    for w in made:
        w.close()


def _row(tab, trial, tube):
    for r in range(tab.table.rowCount()):
        if (tab.table.item(r, 0).text(), tab.table.item(r, 1).text()) == (str(trial), tube):
            return r
    raise AssertionError((trial, tube))


def _tabs(w):
    return [w._tabs.tabText(i) for i in range(w._tabs.count())]


def _pick(tab, rows):
    from PyQt6.QtWidgets import QAbstractItemView

    tab.table.setSelectionMode(QAbstractItemView.SelectionMode.MultiSelection)
    tab.table.clearSelection()
    for r in rows:
        tab.table.selectRow(r)


def _level(tab, trial, tube, level):
    tab.table.cellWidget(_row(tab, trial, tube), 3).setCurrentText(level)


def test_trials_take_the_place_of_tracking_regions(window):
    w = window()
    assert _tabs(w) == ["About", "Design", "Global", "Trials", "Counting regions"]
    tab = w._trials_tab
    assert [tab.table.horizontalHeaderItem(c).text()
            for c in range(tab.table.columnCount())] == [
        "Trial", "Tracking region", "Fly", "Genotype"]
    assert tab.table.rowCount() == 9
    assert "trials 1–3" in tab.data_note.text()
    config = w._dump_config()
    assert config.get("trials") is None and config["tracking_regions"] == {}
    assert w._dirty_label.text() == ""


def test_another_tracker_keeps_tracking_regions(window):
    w = window(tracker=False)
    assert _tabs(w) == ["About", "Design", "Global", "Tracking regions",
                        "Counting regions"]


def test_switching_the_tracker_swaps_the_tabs(window):
    w = window(tracker=False)
    combo = w._global_tab.tracking_type
    combo.setCurrentIndex(combo.findData("DDROPTRACKER"))
    assert "Tracking regions" not in _tabs(w) and "Trials" in _tabs(w)
    combo.setCurrentIndex(combo.findData("TRACKER"))
    assert _tabs(w)[3] == "Tracking regions" and "Trials" not in _tabs(w)


def test_a_trials_section_round_trips_untouched(window, tmp_path):
    trials = {1: {"T_0": {"fly": 1, "experimental_factors": "Mut"},
                  "T_2": {"experimental_factors": "Ctrl", "fly": "x"}},
              "2": {"T_0": {"fly": 1, "experimental_factors": "Mut"}}}
    w = window(trials)
    assert w._dump_config()["trials"] == trials
    assert w._dirty_label.text() == ""


def test_each_row_has_its_own_treatment(window):
    w = window()
    tab = w._trials_tab
    _level(tab, 1, "T_0", "Mut")
    _level(tab, 2, "T_0", "Ctrl")
    assert w._dump_config()["trials"] == {1: {"T_0": {"experimental_factors": "Mut"}},
                                          2: {"T_0": {"experimental_factors": "Ctrl"}}}
    _level(tab, 2, "T_0", "")
    assert w._dump_config()["trials"] == {1: {"T_0": {"experimental_factors": "Mut"}}}


def test_same_flies_as_the_trial_before(window):
    w = window()
    tab = w._trials_tab
    _level(tab, 1, "T_2", "Mut")
    tab.table.selectRow(_row(tab, 2, "T_0"))
    tab.same_flies_as_before()
    assert w._dump_config()["trials"] == {
        1: {"T_0": {"fly": 1}, "T_1": {"fly": 2},
            "T_2": {"fly": 3, "experimental_factors": "Mut"}},
        2: {"T_0": {"fly": 1}, "T_1": {"fly": 2},
            "T_2": {"fly": 3, "experimental_factors": "Mut"}}}
    ## The next set of flies is numbered on from there.
    tab.table.clearSelection()
    tab.table.selectRow(_row(tab, 3, "T_1"))
    tab.same_flies_as_before()
    assert w._dump_config()["trials"][3]["T_1"] == {"fly": 2}


def test_same_treatments_carry_a_layout_through_every_trial(window):
    w = window()
    tab = w._trials_tab
    for tube, level in zip(TUBES, ["Ctrl", "Ctrl", "Mut"]):
        _level(tab, 1, tube, level)
    tab.table.item(_row(tab, 1, "T_0"), 2).setText("7")
    _pick(tab, range(tab.table.rowCount()))
    tab.same_treatments_as_before()
    trials = w._dump_config()["trials"]
    assert trials[1]["T_0"] == {"fly": 7, "experimental_factors": "Ctrl"}
    for trial in (2, 3):
        assert trials[trial] == {"T_0": {"experimental_factors": "Ctrl"},
                                 "T_1": {"experimental_factors": "Ctrl"},
                                 "T_2": {"experimental_factors": "Mut"}}
    assert tab.problems_note.text() == ""


def test_the_first_trial_has_no_trial_before(window, dialogs):
    w = window()
    tab = w._trials_tab
    tab.table.selectRow(_row(tab, 1, "T_0"))
    tab.same_flies_as_before()
    tab.same_treatments_as_before()
    assert len(dialogs["information"]) == 2 and w._dump_config().get("trials") is None


def test_a_fly_given_two_treatments_is_reported(window):
    w = window({1: {"T_0": {"fly": 7, "experimental_factors": "Ctrl"}},
                2: {"T_0": {"fly": 7, "experimental_factors": "Ctrl"}}})
    tab = w._trials_tab
    _level(tab, 2, "T_0", "Mut")
    assert w._dump_config()["trials"][2]["T_0"] == {"fly": 7, "experimental_factors": "Mut"}
    assert "fly 7 is 'Ctrl' in trial 1 but 'Mut' in trial 2" in tab.problems_note.text()
    _level(tab, 2, "T_0", "Ctrl")
    assert tab.problems_note.text() == ""


def test_typing_a_fly_and_clearing_it(window):
    w = window()
    tab = w._trials_tab
    r = _row(tab, 3, "T_1")
    tab.table.item(r, 2).setText("Bob")
    _level(tab, 3, "T_1", "Mut")
    assert w._dump_config()["trials"] == {3: {"T_1": {"fly": "Bob",
                                                      "experimental_factors": "Mut"}}}
    tab.table.selectRow(r)
    tab.clear_selected()
    assert w._dump_config().get("trials") is None


def test_an_added_trial_has_a_row_per_tube_until_cleared(window):
    w = window()
    tab = w._trials_tab
    tab.add_trial()
    assert tab.trials() == [1, 2, 3, 4] and tab.table.rowCount() == 12
    _pick(tab, [_row(tab, 4, tube) for tube in TUBES])
    tab.clear_selected()
    assert tab.trials() == [1, 2, 3]


def test_an_older_configs_region_treatments_become_each_trials(window):
    from pytrackinganalysis import config_validation

    w = window({2: {"T_0": {"fly": 5}}},
               regions={"T_0": {"experimental_factors": "Mut"},
                        "T_1": {"experimental_factors": "Ctrl"}})
    tab = w._trials_tab
    assert "now each trial's own" in tab.data_note.text()
    config = w._dump_config()
    assert config["tracking_regions"] == {}
    assert config["trials"][1] == {"T_0": {"experimental_factors": "Mut"},
                                   "T_1": {"experimental_factors": "Ctrl"}}
    assert config["trials"][2]["T_0"] == {"fly": 5, "experimental_factors": "Mut"}
    assert config_validation.validate_config(config) == []
    ## Cleared, a row stays blank: the region's treatment is not put back.
    tab.table.selectRow(_row(tab, 3, "T_1"))
    tab.clear_selected()
    assert "T_1" not in w._dump_config()["trials"][3]


# ---------------------------------------------------------------------------
# Import and export
# ---------------------------------------------------------------------------

def test_importing_an_r_style_ddrop_design(window, tmp_path, dialogs):
    w = window({1: {"T_0": {"fly": 99}}})
    csv = tmp_path / "ExpDesign.csv"
    csv.write_text("Run,TrackingRegion,ObjectID,Treatment,Fly\n"
                   "1,T_0,0,Mut,1\n1,T_1,0,Ctrl,2\n"
                   "2,T_0,0,Mut,1\n2,T_1,0,Ctrl,2\n"
                   "3,T_0,0,Ctrl,3\n3,T_1,0,Mut,4\n3,T_3,0,Mut,5\n")
    assert w.import_design_csv(csv)
    question = dialogs["question"][0][2]
    assert "Flies by treatment: Mut ×3, Ctrl ×2." in question
    assert "replaced by the file's" in question
    assert "Not tracking regions of the recording (check the names): T_3." in question
    config = w._dump_config()
    assert config["tracking_regions"] == {}
    assert config["trials"] == {
        1: {"T_0": {"fly": 1, "experimental_factors": "Mut"},
            "T_1": {"fly": 2, "experimental_factors": "Ctrl"}},
        2: {"T_0": {"fly": 1, "experimental_factors": "Mut"},
            "T_1": {"fly": 2, "experimental_factors": "Ctrl"}},
        3: {"T_0": {"fly": 3, "experimental_factors": "Ctrl"},
            "T_1": {"fly": 4, "experimental_factors": "Mut"},
            "T_3": {"fly": 5, "experimental_factors": "Mut"}}}
    assert w._tabs.currentWidget() is w._trials_tab


def test_a_new_level_lands_in_the_design(window, tmp_path):
    w = window()
    csv = tmp_path / "d.csv"
    csv.write_text("Trial,TrackingRegion,Genotype\n1,T_0,Ctrl\n1,T_1,Rescue\n")
    assert w.import_design_csv(csv)
    config = w._dump_config()
    assert config["global"]["experimental_design_factors"] == {
        "Genotype": ["Ctrl", "Mut", "Rescue"]}
    assert config["trials"][1]["T_1"] == {"experimental_factors": "Rescue"}


def test_a_ddrop_design_needs_its_trials(window, tmp_path, dialogs):
    w = window()
    csv = tmp_path / "d.csv"
    csv.write_text("TrackingRegion,Genotype\nT_0,Ctrl\n")
    assert not w.import_design_csv(csv)
    assert "Add a Trial (or Run) column" in dialogs["warning"][0][2]
    assert w._dump_config().get("trials") is None


def test_trials_are_refused_for_another_tracker(window, tmp_path, dialogs):
    w = window(tracker=False)
    csv = tmp_path / "d.csv"
    csv.write_text("Run,TrackingRegion,Treatment\n1,T_0,Mut\n")
    assert not w.import_design_csv(csv)
    assert "only a DDrop experiment has trials" in dialogs["warning"][0][2]


def test_a_plain_region_design_works_for_any_tracker(window, tmp_path):
    w = window(tracker=False)
    csv = tmp_path / "d.csv"
    csv.write_text("TrackingRegion,Treatment\nT_0,Mut\nT_1,Mut\nT_2,Ctrl\n")
    assert w.import_design_csv(csv)
    regions = w._dump_config()["tracking_regions"]
    assert [regions[t]["experimental_factors"] for t in TUBES] == ["Mut", "Mut", "Ctrl"]


def test_an_unreadable_design_changes_nothing(window, tmp_path, dialogs):
    w = window()
    before = w._dump_config()
    csv = tmp_path / "d.csv"
    csv.write_text("Treatment\nMut\n")
    assert not w.import_design_csv(csv)
    assert "No TrackingRegion column" in dialogs["warning"][0][2]
    assert w._dump_config() == before


def test_export_then_import_gives_the_same_trials(window, tmp_path, monkeypatch):
    from pytrackinganalysis.apps import config_editor as ce

    w = window({1: {"T_0": {"fly": 1, "experimental_factors": "Ctrl"},
                    "T_1": {"fly": 2, "experimental_factors": "Mut"}},
                2: {"T_0": {"fly": 1, "experimental_factors": "Ctrl"},
                    "T_1": {"fly": 2, "experimental_factors": "Mut"}},
                3: {"T_2": {"fly": 3, "experimental_factors": "Ctrl"}}})
    before = w._dump_config()
    target = tmp_path / "out.csv"
    monkeypatch.setattr(ce.QFileDialog, "getSaveFileName",
                        lambda *a, **kw: (str(target), ""))
    w._export_design_csv()
    ## Filled in Excel, so written with the mark that makes Excel read UTF-8.
    assert target.read_bytes().startswith(codecs.BOM_UTF8)
    lines = target.read_text(encoding="utf-8-sig").splitlines()
    assert lines[0] == "Trial,TrackingRegion,Fly,Genotype"
    assert len(lines) == 1 + 9
    assert w.import_design_csv(target)
    assert w._dump_config()["trials"] == before["trials"]


def test_export_refuses_a_new_file_name_windows_cannot_make(window, tmp_path, dialogs,
                                                           monkeypatch):
    from pytrackinganalysis.apps import config_editor as ce

    w = window()
    target = tmp_path / "design?.csv"
    monkeypatch.setattr(ce.QFileDialog, "getSaveFileName",
                        lambda *a, **kw: (str(target), ""))
    w._export_design_csv()
    assert not target.exists()
    assert dialogs["warning"][0][2].startswith("'design?.csv' cannot be a file's name")


# ---------------------------------------------------------------------------
# The QC Viewer
# ---------------------------------------------------------------------------

def test_the_qc_viewer_removes_a_ddrop_experiments_flies(qapp, dialogs, tmp_path,
                                                        monkeypatch):
    """A DDrop fly changes tube from trial to trial, so the QC Viewer
    removes flies, not regions (ADR-0026): one row per fly, its climbs drawn
    as it is selected, every one of its trials out once it is removed."""
    from PyQt6.QtCore import Qt

    from pytrackinganalysis import Experiment as ExperimentMod
    from pytrackinganalysis import removals
    from pytrackinganalysis.apps import qc_viewer
    from test_ddrop import _REPEATED, write_ddrop_recording

    root = write_ddrop_recording(tmp_path / "Drop", _REPEATED)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    window = qc_viewer.QcViewerWindow()
    window._project_dir = root
    window._on_project_loaded(root, ExperimentMod.Experiment(str(root)))
    assert not window._regions_card.isVisibleTo(window)
    assert window._flies_card.isVisibleTo(window)
    panel = window._flies_panel
    assert window._removals_panel is panel
    rows = {panel.table.item(r, 1).text(): (panel.table.item(r, 2).text(),
                                            panel.table.item(r, 3).text())
            for r in range(panel.table.rowCount())}
    assert rows["A"] == ("Ctrl", "T_0 in 1–2")
    assert rows["B"] == ("Treated", "T_1 in 1–2")
    assert rows["trial4-T_2"] == ("Treated", "T_2 in 4")
    assert len(rows) == 7

    ## Selecting a fly draws its climbs, one line per trial.
    drawn = []
    monkeypatch.setattr(window._plot_dock, "add_figure",
                        lambda title, fig, **k: drawn.append((title, fig)))
    panel.select_fly("A")
    assert drawn and drawn[-1][0] == "Fly — climbs"
    lines = [line.get_label() for line in drawn[-1][1].axes[0].get_lines()]
    assert [label for label in lines if label.startswith("trial")] == \
        ["trial 1 (T_0)", "trial 2 (T_0)"]
    ## A tracker selected above selects its fly.
    panel.select_fly_of("T_1_0_trial2")
    assert panel.selected_fly() == "B"

    row = next(r for r in range(panel.table.rowCount())
               if panel.table.item(r, 1).text() == "A")
    panel.table.item(row, 0).setCheckState(Qt.CheckState.Checked)
    panel.table.item(row, 4).setText("died")
    assert panel.save()
    assert removals.read_removed_flies(str(root)) == {"A": "died"}
    assert removals.read_removals(str(root)) == {}
    ## The loaded experiment drops every trial of the fly at once.
    excluded = window._exp.excluded_flies
    assert set(excluded["Fly"]) == {"A"} and sorted(excluded["Trial"]) == [1, 2]
    window.close()
