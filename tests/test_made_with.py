"""``made_with.json`` beside every set of results: which pyTrack made it, from what
(pytrackinganalysis.stamps; the Lab Hub's INTEGRITY_FEATURES_PLAN, MADE-track)."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from pathlib import Path

import pytest
import yaml

import pytrackinganalysis
from labkit.project import made_with
from pytrackinganalysis import batch, stamps
from pytrackinganalysis import project as prj
from pytrackinganalysis.Experiment import Experiment
from pytrackinganalysis.script_editor.runner import run_script

from test_ddrop import _REPEATED, write_ddrop_recording
from test_experiment_integration import write_project

CLONE = Path(pytrackinganalysis.__file__).resolve().parents[1]
#: Never in a stamp: a person, and the place on a computer the test runs in.
PERSON = "Dana Example"


def _recording(root, **kwargs):
    """A recording whose config also names a person."""
    return write_project(root, extra_top_level={
        "about": {"experimenter": PERSON, "purpose": f"for {PERSON}"}}, **kwargs)


def _stamps(folder) -> dict:
    """``{file name: stamp}`` of every stamp in *folder*'s ``analysis/``."""
    return {path.name: json.loads(path.read_text(encoding="utf-8"))
            for path in sorted((Path(folder) / "analysis").glob("made_with*.json"))}


def _raw(data, name=None) -> list[dict]:
    """The files of *data* as a stamp names them, *name* being the replicate's."""
    return [{"file": f"{name}/{path.name}" if name else path.name,
             "bytes": path.stat().st_size,
             "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
            for path in (data / "Synthetic.xlsx", data / "Synthetic_Data_1.csv")]


@pytest.fixture
def quick(monkeypatch):
    """A whole analysis without its figures, which take nearly all of its time."""
    for name in ("run_qc", "save_plots"):
        monkeypatch.setattr(Experiment, name, lambda self, *a, **k: None)


# ---------------------------------------------------------------------------
# A Project analysed by its own script, twice
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def runs(tmp_path_factory):
    """A Batch Run over one Project of two replicates, run twice with nothing changed:
    the Project, each run's stamps and other files, and the raw files hashed."""
    root = tmp_path_factory.mktemp("batch")
    project = root / "Study"
    for name, samples in (("Rep 1", 8), ("Rep 2", 9)):
        _recording(project / name, n_samples=samples)
    (project / "Rep 2" / "removed_regions.yaml").write_text(
        "removed_regions:\n  T_2: escaped\n", encoding="utf-8")
    prj.create_project_file(str(project))

    hashed: list[str] = []
    real = made_with.file_input
    patch = pytest.MonkeyPatch()
    patch.setattr(made_with, "file_input",
                  lambda path, name=None: hashed.append(str(path)) or real(path, name))
    found = []
    try:
        for _ in range(2):
            hashed.clear()
            log: list[str] = []
            assert batch.run_batch(str(root), log=log.append) == {"Study": "ok"}, log
            tables = {str(path.relative_to(root)): path.read_bytes()
                      for path in root.rglob("*")
                      if path.is_file() and path.suffix in (".csv", ".txt", ".xlsx")}
            found.append(({where: _stamps(project / where)
                           for where in ("", "Rep 1", "Rep 2")}, tables, list(hashed)))
    finally:
        patch.undo()
    return project, found


def test_a_run_stamps_each_replicate_once_and_the_project_once(runs):
    project, [(first, _tables, hashed), _second] = runs
    assert {where: list(held) for where, held in first.items()} == {
        "": ["made_with.json"], "Rep 1": ["made_with.json"], "Rep 2": ["made_with.json"]}
    assert first[""]["made_with.json"]["what"] == "Combined Analysis"
    assert first["Rep 1"]["made_with.json"]["what"] == "Experiment analysis"
    ## The Project takes its replicates' digests: no raw file is read for it.
    assert len(hashed) == len(set(hashed)) == 4


def test_a_stamp_names_this_version_this_commit_and_each_raw_file(runs):
    project, [(first, *_), _second] = runs
    commit = subprocess.run(["git", "-C", str(CLONE), "rev-parse", "--short", "HEAD"],
                            capture_output=True, text=True).stdout.strip() or None
    for held in first.values():
        app = held["made_with.json"]["app"]
        assert (app["name"], app["package"]) == ("pyTrack", "pytrackinganalysis")
        assert app["version"] == pytrackinganalysis.__version__
        assert app["commit"] == commit
    raw = {name: project / name / "data" for name in ("Rep 1", "Rep 2")}
    for name, data in raw.items():
        assert first[name]["made_with.json"]["inputs"] == _raw(data)
    assert first[""]["made_with.json"]["inputs"] == [
        *_raw(raw["Rep 1"], "Rep 1"), *_raw(raw["Rep 2"], "Rep 2")]


def test_a_stamp_says_whom_the_person_took_out(runs):
    _project, [(first, *_), _second] = runs
    assert first["Rep 1"]["made_with.json"]["left_out"] == []
    assert first["Rep 2"]["made_with.json"]["left_out"] == ["T_2_0"]
    assert first[""]["made_with.json"]["left_out"] == ["T_2_0 (Rep 2)"]


def test_a_stamp_holds_the_settings_as_they_were_used(runs):
    _project, [(first, *_), _second] = runs
    settings = first["Rep 1"]["made_with.json"]["settings"]
    assert settings["facet_cutoffs"] == [2, 4] and settings["tracking_type"] == "TRACKER"
    assert settings["parameters"]["mm_per_pixel"] == 0.056   # the rig's, not the config's
    assert settings["config"]["tracking_regions"]["T_1"] == {"experimental_factors": "Ctrl"}
    pooled = first[""]["made_with.json"]["settings"]
    assert pooled["experiments"] == ["Rep 1", "Rep 2"]
    assert pooled["experiment_factor"] is True and pooled["tested"] == ["TotalDistancePerMin"]


def test_a_second_run_with_nothing_changed_differs_only_in_when(runs):
    _project, [(first, tables, _), (second, again, _)] = runs
    for where, held in first.items():
        for name, stamp in held.items():
            assert {**stamp, "made": None} == {**second[where][name], "made": None}
    assert tables == again


def test_no_person_and_no_place_goes_into_a_stamp(runs):
    project, [(first, *_), _second] = runs
    text = json.dumps(first)
    assert PERSON not in text and "about" not in text
    assert project.parent.name not in text and str(Path.home().name) not in text


# ---------------------------------------------------------------------------
# The sets in one analysis/
# ---------------------------------------------------------------------------

def test_a_part_saved_alone_is_stamped_alone_until_a_whole_run_replaces_it(
        tmp_path, quick):
    exp = Experiment(str(_recording(tmp_path / "rec")))
    exp.run_analysis()
    whole = _stamps(tmp_path / "rec")
    exp.save_summary(faceted=False)
    exp.pairwise_comparisons(faceted=True)
    exp.pairwise_comparisons(faceted=False)
    held = _stamps(tmp_path / "rec")
    assert {name: stamp["what"] for name, stamp in held.items()} == {
        "made_with.json": "Experiment analysis",
        "made_with_Stats.json": "Statistics",
        "made_with_Stats_flat.json": "Statistics, flat (the whole recording)",
        "made_with_Summary.json": "Summary tables"}
    assert held["made_with.json"] == whole["made_with.json"]
    assert held["made_with_Stats.json"]["settings"]["facet_cutoffs"] == [2, 4]
    assert held["made_with_Summary.json"]["settings"]["facet_cutoffs"] is None
    ## The windowed run writes the summaries and _Stats.txt again; _Stats_flat.txt it
    ## leaves, and so its stamp.
    exp.run_analysis()
    assert list(_stamps(tmp_path / "rec")) == ["made_with.json", "made_with_Stats_flat.json"]


def test_a_flat_run_leaves_the_stamp_of_the_windowed_statistics(tmp_path, quick):
    root = _recording(tmp_path / "rec")
    exp = Experiment(str(root))
    exp.run_analysis()
    windowed = _stamps(root)["made_with.json"]
    exp.pairwise_comparisons(faceted=False)
    exp.run_analysis(faceted=False)
    assert (root / "analysis" / "Synthetic_Stats.txt").is_file()
    held = _stamps(root)
    assert list(held) == ["made_with.json", "made_with_flat.json"]
    assert held["made_with.json"] == windowed
    assert held["made_with_flat.json"]["what"].startswith("Experiment analysis, flat")


def test_what_is_not_saved_is_not_stamped(tmp_path):
    root = _recording(tmp_path / "rec")
    exp = Experiment(str(root))
    exp.stats(save=False)
    exp.flat_stats(save=False)
    assert _stamps(root) == {}


def test_a_scripts_filter_is_said_while_it_holds(tmp_path):
    root = _recording(tmp_path / "rec")
    exp = Experiment(str(root))
    run_script({"name": "t", "steps": [
        {"action": "filter_by_region", "params": {"regions": ["T_1"]}},
        {"action": "summarize", "params": {"facet": True}}]},
        project_dir=root, log_cb=lambda _line: None, exp=exp)
    assert _stamps(root)["made_with_Summary.json"]["left_out"] == ["T_2_0"]
    exp.save_summary()
    assert _stamps(root)["made_with_Summary.json"]["left_out"] == []


def test_a_ddrop_recording_names_each_trials_file(tmp_path):
    root = write_ddrop_recording(tmp_path / "drop", _REPEATED)
    Experiment(str(root)).save_summary()
    stamp = _stamps(root)["made_with_Summary.json"]
    assert [entry["file"] for entry in stamp["inputs"]] == [
        "Drop.xlsx", "Drop_Data_1.csv", "Drop_Data_2.csv", "Drop_Data_4.csv"]
    assert all(entry["sha256"] for entry in stamp["inputs"])
    assert stamp["settings"]["config"]["trials"]


# ---------------------------------------------------------------------------
# The raw files
# ---------------------------------------------------------------------------

def test_a_raw_file_is_read_once_however_many_sets_are_saved(tmp_path, monkeypatch):
    hashed = []
    real = made_with.file_input
    monkeypatch.setattr(made_with, "file_input",
                        lambda path, name=None: hashed.append(path) or real(path, name))
    exp = Experiment(str(_recording(tmp_path / "rec")))
    assert hashed == [], "loading works nothing out"
    exp.save_summary()
    exp.stats()
    assert len(hashed) == 2


def test_a_file_changed_since_it_was_read_has_no_digest(tmp_path):
    """A window stays open while the export is repaired: what the results came from is
    no longer there to be read."""
    root = _recording(tmp_path / "rec")
    data = root / "data" / "Synthetic_Data_1.csv"
    exp, size = Experiment(str(root)), data.stat().st_size
    data.write_bytes(data.read_bytes() + b"\n")
    exp.save_summary()
    workbook, export = _stamps(root)["made_with_Summary.json"]["inputs"]
    assert workbook["sha256"]
    assert export == {"file": "Synthetic_Data_1.csv", "bytes": size, "sha256": None}


def test_a_replicate_with_no_stamp_gives_its_files_names_alone(tmp_path):
    project = tmp_path / "Study"
    for name in ("Rep 1", "Rep 2"):
        Experiment(str(_recording(project / name))).save_summary()
    prj.create_project_file(str(project))
    (project / "Rep 1" / "analysis" / "made_with_Summary.json").unlink()
    prj.Project(str(project)).build_combined_analysis()
    assert _stamps(project)["made_with.json"]["inputs"] == [
        {"file": "Rep 1/Synthetic.xlsx", "bytes": None, "sha256": None},
        {"file": "Rep 1/Synthetic_Data_1.csv", "bytes": None, "sha256": None},
        *_raw(project / "Rep 2" / "data", "Rep 2")]


def test_the_stamp_that_speaks_for_the_pooled_summaries_is_the_one_used(tmp_path):
    analysis = tmp_path / "analysis"
    analysis.mkdir()

    def write(made, when):
        made_with.write(analysis / made.file, {
            "format": "made-with/1", "made": when,
            "inputs": [{"file": made.file, "bytes": 1, "sha256": "x"}]})

    def used():
        [entry] = stamps.member_inputs("Rep", tmp_path, tmp_path)
        return entry["file"]

    write(stamps.WHOLE, "2026-12-26T14:00:00-05:00")
    assert used() == "Rep/made_with.json"
    write(stamps.FLAT, "2026-12-26T13:00:00-06:00")      # the same moment, elsewhere
    assert used() == "Rep/made_with.json"
    write(stamps.FLAT, "2026-12-26T13:00:01-06:00")
    assert used() == "Rep/made_with_flat.json"
    write(stamps.SUMMARY, "2026-12-26T14:30:00-05:00")
    assert used() == "Rep/made_with_Summary.json"


# ---------------------------------------------------------------------------
# What must never stop an analysis
# ---------------------------------------------------------------------------

def test_a_clone_with_no_git_leaves_the_analysis_finished(tmp_path, quick, monkeypatch,
                                                          capsys):
    monkeypatch.setattr(made_with, "_git", lambda *a: None)
    made_with._clone.cache_clear()
    try:
        root = _recording(tmp_path / "rec")
        Experiment(str(root)).run_analysis()
        app = _stamps(root)["made_with.json"]["app"]
        assert (app["commit"], app["changed"]) == (None, None)
        assert app["version"] == pytrackinganalysis.__version__
        assert "=== Done." in capsys.readouterr().out
    finally:
        made_with._clone.cache_clear()


def test_a_stamp_that_cannot_be_written_leaves_the_analysis_finished(tmp_path, quick,
                                                                     capsys):
    root = _recording(tmp_path / "rec")
    (root / "analysis" / "made_with.json").mkdir(parents=True)   # in the file's place
    Experiment(str(root)).run_analysis()
    out = capsys.readouterr().out
    assert "Warning: made_with.json, which says what version made these results" in out
    assert "=== Done." in out
    assert (root / "analysis" / "Synthetic_Stats.txt").is_file()


def test_a_read_only_stamp_leaves_the_analysis_finished(tmp_path, quick, capsys):
    root = _recording(tmp_path / "rec")
    Experiment(str(root)).run_analysis()
    stamp = root / "analysis" / "made_with.json"
    os.chmod(stamp, 0o444)
    capsys.readouterr()
    try:
        Experiment(str(root)).run_analysis()
        out = capsys.readouterr().out
        assert "=== Done." in out
        ## Windows refuses to replace it; elsewhere the folder's own permission decides.
        assert os.name != "nt" or "The one there is of an earlier run." in out
    finally:
        if stamp.exists():
            os.chmod(stamp, 0o644)


def test_a_stamp_that_cannot_be_worked_out_is_said_and_takes_the_earlier_one_away(
        tmp_path, monkeypatch, capsys):
    root = _recording(tmp_path / "rec")
    exp = Experiment(str(root))
    exp.save_summary()

    def broken(self, _cutoffs):
        raise RuntimeError("no such setting")

    monkeypatch.setattr(Experiment, "_stamp_settings", broken)
    capsys.readouterr()
    exp.save_summary()
    assert "was not written: no such setting." in capsys.readouterr().out
    assert _stamps(root) == {}


def test_a_run_that_stops_part_way_leaves_no_stamp(tmp_path, quick, monkeypatch):
    root = _recording(tmp_path / "rec")
    exp = Experiment(str(root))
    exp.run_analysis()

    def stop(self, *args, **kwargs):
        raise OSError("the disk is full")

    with monkeypatch.context() as patch:
        patch.setattr(Experiment, "stats", stop)
        with pytest.raises(OSError):
            exp.run_analysis()
    assert _stamps(root) == {}
    exp.save_summary()
    assert list(_stamps(root)) == ["made_with_Summary.json"], "a part is stamped again"


def test_only_the_replicates_own_folder_is_written_in(tmp_path):
    """A recording read through data_folder: is only ever read (ADR-0018)."""
    run = _recording(tmp_path / "run")
    member = tmp_path / "study" / "member"
    member.mkdir(parents=True)
    config = yaml.safe_load((run / "tracking_config.yaml").read_text(encoding="utf-8"))
    (member / "tracking_config.yaml").write_text(
        yaml.safe_dump({"data_folder": "../../run/data", **config}), encoding="utf-8")
    before = {path: path.read_bytes() for path in run.rglob("*") if path.is_file()}
    Experiment(str(member)).save_summary()
    assert before == {path: path.read_bytes() for path in run.rglob("*") if path.is_file()}
    stamp = _stamps(member)["made_with_Summary.json"]
    assert stamp["inputs"] == _raw(run / "data")
    assert "data_folder" not in json.dumps(stamp) and "../" not in json.dumps(stamp)


# ---------------------------------------------------------------------------
# Where a person reads it
# ---------------------------------------------------------------------------

def test_the_report_says_the_version_where_it_says_when_it_was_made(tmp_path):
    exp = Experiment(str(_recording(tmp_path / "rec")))
    cover = exp.build_report_model().blocks[0]
    assert dict(cover.metadata)["Generated"].endswith(f" by {stamps.version_text()}")
    released = pytrackinganalysis.__version__.partition("+")[0]
    assert stamps.version_text().startswith(f"pyTrack {released}")


def test_the_help_says_what_the_file_is():
    text = (CLONE / "pytrackinganalysis" / "help" / "content" / "outputs.md").read_text(
        encoding="utf-8")
    assert text.count("`made_with.json`") + text.count("`analysis/made_with.json`") >= 2
