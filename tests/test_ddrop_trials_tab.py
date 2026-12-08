"""The Config Editor's Trials tab (ADR-0022) and its design-CSV import and
export: a DDrop design entered without clicking through every tube.

Qt runs under the offscreen platform plugin; the module is skipped when a
QApplication cannot be created.
"""

from __future__ import annotations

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


def _write(root: Path, trials=None, tracker=True) -> Path:
    config = {
        "global": {"experiment_type": "DDrop", "tracking_rig": "ddrop",
                   "experimental_design_factors": {"Genotype": ["Ctrl", "Mut"]}}
        if tracker else
        {"tracking_type": "TRACKER", "tracking_rig": "small_arena",
         "experimental_design_factors": {"Genotype": ["Ctrl", "Mut"]}},
        "tracking_regions": {
            t: {"experimental_factors": level, "x_location_multiplier": 1,
                "y_location_multiplier": 1}
            for t, level in zip(TUBES, ["Ctrl", "Ctrl", "Mut"])},
    }
    if trials is not None:
        config["trials"] = trials
    data = root / "data"
    data.mkdir(parents=True, exist_ok=True)
    if tracker:
        for n in (1, 2, 3):
            (data / f"Drop_Data_{n}.csv").write_text("x\n")
    path = root / "tracking_config.yaml"
    path.write_text(yaml.safe_dump(config, sort_keys=False))
    return path


@pytest.fixture
def window(qapp, dialogs, tmp_path):
    from pytrackinganalysis.apps.config_editor import ConfigEditorWindow

    made = []

    def _open(trials=None, tracker=True):
        w = ConfigEditorWindow(str(_write(tmp_path, trials, tracker)))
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


def _shown(w):
    index = w._tabs.indexOf(w._trials_tab)
    return index >= 0 and w._tabs.tabText(index) == "Trials" \
        and w._tabs.tabText(index - 1) == "Tracking regions"


def test_the_tab_lists_every_tube_of_every_trial_in_the_data(window):
    w = window()
    tab = w._trials_tab
    assert _shown(w)
    assert tab.table.rowCount() == 9
    assert "trials 1–3" in tab.data_note.text()
    r = _row(tab, 2, "T_2")
    assert tab.table.item(r, tab._analysed_col()).text() == "fly trial2-T_2 · Mut"
    assert w._dump_config().get("trials") is None


def test_the_tab_is_hidden_for_another_tracker(window):
    assert not _shown(window(tracker=False))


def test_a_trials_section_round_trips_untouched(window, tmp_path):
    trials = {1: {"T_0": {"fly": 1}, "T_2": {"experimental_factors": "Ctrl", "fly": "x"}},
              "2": {"T_0": {"fly": 1}}}
    w = window(trials)
    assert w._dump_config()["trials"] == trials
    assert w._dirty_label.text() == ""


def test_same_flies_as_the_trial_before(window):
    w = window()
    tab = w._trials_tab
    tab.table.selectRow(_row(tab, 2, "T_0"))
    tab.same_flies_as_before()
    assert w._dump_config()["trials"] == {
        1: {"T_0": {"fly": 1}, "T_1": {"fly": 2}, "T_2": {"fly": 3}},
        2: {"T_0": {"fly": 1}, "T_1": {"fly": 2}, "T_2": {"fly": 3}}}
    ## The next set of flies is numbered on from there.
    tab.table.clearSelection()
    tab.table.selectRow(_row(tab, 3, "T_1"))
    tab.same_flies_as_before()
    assert w._dump_config()["trials"][3]["T_1"] == {"fly": 2}


def test_the_first_trial_has_no_trial_before(window, dialogs):
    w = window()
    tab = w._trials_tab
    tab.table.selectRow(_row(tab, 1, "T_0"))
    tab.same_flies_as_before()
    assert dialogs["information"] and w._dump_config().get("trials") is None


def test_a_treatment_of_a_trial_alone_is_merged_and_checked(window):
    w = window({1: {"T_0": {"fly": 7}}, 2: {"T_0": {"fly": 7}}})
    tab = w._trials_tab
    r = _row(tab, 2, "T_0")
    tab.table.cellWidget(r, 3).setCurrentText("Mut")
    assert w._dump_config()["trials"][2]["T_0"] == {"fly": 7, "experimental_factors": "Mut"}
    assert tab.table.item(r, tab._analysed_col()).text() == "fly 7 · Mut"
    assert "fly 7 is 'Ctrl' in trial 1 but 'Mut' in trial 2" in tab.problems_note.text()
    tab.table.cellWidget(r, 3).setCurrentText("")
    assert tab.problems_note.text() == ""


def test_typing_a_fly_and_clearing_it(window):
    w = window()
    tab = w._trials_tab
    r = _row(tab, 3, "T_1")
    tab.table.item(r, 2).setText("Bob")
    assert w._dump_config()["trials"] == {3: {"T_1": {"fly": "Bob"}}}
    tab.table.selectRow(r)
    tab.clear_selected()
    assert w._dump_config().get("trials") is None


def test_an_added_trial_has_a_row_per_tube_until_cleared(window):
    w = window()
    tab = w._trials_tab
    tab.add_trial()
    assert tab.trials() == [1, 2, 3, 4] and tab.table.rowCount() == 12
    tab.table.setSelectionMode(tab.table.SelectionMode.MultiSelection)
    tab.table.clearSelection()
    for tube in TUBES:
        tab.table.selectRow(_row(tab, 4, tube))
    tab.clear_selected()
    assert tab.trials() == [1, 2, 3]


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
    assert "1 of them not in the table yet and added: T_3" in question
    assert "replaced by the file's" in question
    assert "Tubes not in the file keep their treatments: T_2" in question
    config = w._dump_config()
    regions = {k: v["experimental_factors"] for k, v in config["tracking_regions"].items()}
    assert regions == {"T_0": "Mut", "T_1": "Ctrl", "T_2": "Mut", "T_3": "Mut"}
    assert config["trials"] == {
        1: {"T_0": {"fly": 1}, "T_1": {"fly": 2}},
        2: {"T_0": {"fly": 1}, "T_1": {"fly": 2}},
        3: {"T_0": {"fly": 3, "experimental_factors": "Ctrl"},
            "T_1": {"fly": 4, "experimental_factors": "Mut"}, "T_3": {"fly": 5}}}
    assert w._tabs.currentWidget() is w._trials_tab


def test_a_new_level_lands_in_the_design(window, tmp_path):
    w = window()
    csv = tmp_path / "d.csv"
    csv.write_text("TrackingRegion,Genotype\nT_0,Ctrl\nT_1,Rescue\n")
    assert w.import_design_csv(csv)
    factors = w._dump_config()["global"]["experimental_design_factors"]
    assert factors == {"Genotype": ["Ctrl", "Mut", "Rescue"]}
    assert w._dump_config()["tracking_regions"]["T_1"]["experimental_factors"] == "Rescue"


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

    w = window({1: {"T_0": {"fly": 1}, "T_1": {"fly": 2}},
                2: {"T_0": {"fly": 1}, "T_1": {"fly": 2}},
                3: {"T_2": {"fly": 3, "experimental_factors": "Ctrl"}}})
    before = w._dump_config()
    target = tmp_path / "out.csv"
    monkeypatch.setattr(ce.QFileDialog, "getSaveFileName",
                        lambda *a, **kw: (str(target), ""))
    w._export_design_csv()
    lines = target.read_text().splitlines()
    assert lines[0] == "Trial,TrackingRegion,Fly,Genotype"
    assert len(lines) == 1 + 9
    assert w.import_design_csv(target)
    after = w._dump_config()
    assert after["tracking_regions"] == before["tracking_regions"]
    ## The same design, if not the same words: a tube's own trials now say
    ## nothing, as the file had nothing more to say about them.
    from pytrackinganalysis import ddrop
    for trial in (1, 2, 3):
        for tube in TUBES:
            assert (ddrop.assignment(ddrop.read_trials(after),
                                     ddrop.region_treatments(after), trial, tube)
                    == ddrop.assignment(ddrop.read_trials(before),
                                        ddrop.region_treatments(before), trial, tube))
