"""Files alike on Windows, macOS and Linux (Scott, 2026-12-12): new names Windows can
make, result tables Excel opens as UTF-8, and ``\\n`` line endings everywhere.

The guards at the bottom read pyTrack's own source, so a writer added later that
forgets the table encoding or the line ending fails here, on Linux, rather than on a
Windows computer.
"""

from __future__ import annotations

import ast
import codecs
import os
from pathlib import Path

import pandas as pd
import pytest

from pytrackinganalysis import clock_repair, portable

PACKAGE = Path(portable.__file__).parent
_ON_WINDOWS = os.name == "nt"


# ---- new names ------------------------------------------------------------------

@pytest.mark.parametrize("name", ['Rep:2', 'Rep?2', 'a|b', 'a"b', 'Rep2.', 'Rep2 ',
                                  'CON', 'nul.txt', 'LPT1'])
def test_a_name_windows_cannot_make_is_refused_in_pytracks_words(name):
    refusal = portable.new_name_refusal(name, "an experiment's name")
    assert refusal.startswith(f"'{name}' cannot be an experiment's name: ")
    assert refusal.endswith(portable.EVERY_COMPUTER)


@pytest.mark.parametrize("name", ["Rep2", "Rep 2", "2026-12-12 run", "Dosé µM", "a.b"])
def test_a_name_every_computer_can_make_is_taken(name):
    assert portable.new_name_refusal(name, "an experiment's name") == ""


def test_only_the_folders_a_path_would_make_are_checked(tmp_path):
    assert portable.new_path_refusal(tmp_path) == ""
    assert portable.new_path_refusal(tmp_path / "new" / "Study") == ""
    refusal = portable.new_path_refusal(tmp_path / "new" / "bad?" / "Study")
    assert refusal.startswith("'bad?' cannot be a folder's name: it holds \"?\"")
    assert "'CON'" in portable.new_path_refusal(tmp_path / "CON")
    assert not (tmp_path / "new").exists()                  # nothing is made


@pytest.mark.skipif(_ON_WINDOWS, reason="Windows cannot make the folder to start with")
def test_a_folder_already_on_disk_is_taken_as_it_is(tmp_path):
    (tmp_path / "Old:Study").mkdir()
    assert portable.new_path_refusal(tmp_path / "Old:Study") == ""
    assert portable.new_path_refusal(tmp_path / "Old:Study" / "Rep1") == ""


def test_a_new_replicate_needs_a_name_windows_can_make(tmp_path):
    from test_experiment_factor import _project as analysed_project

    project = analysed_project(tmp_path, names=("Rep1",))
    with pytest.raises(ValueError, match="cannot be an experiment's name"):
        project.scaffold_replicate("Rep:2")
    assert not (tmp_path / "Rep:2").exists()
    assert os.path.isfile(project.scaffold_replicate("Rep2"))


@pytest.mark.skipif(_ON_WINDOWS, reason="Windows cannot make the folder to start with")
def test_a_replicate_folder_already_in_the_project_is_adopted_as_it_is(tmp_path):
    from test_experiment_factor import _project as analysed_project

    project = analysed_project(tmp_path, names=("Rep1",))
    (tmp_path / "Rep:2" / "data").mkdir(parents=True)
    assert os.path.isfile(project.scaffold_replicate("Rep:2"))


def test_clock_repair_refuses_a_new_folder_windows_cannot_make(tmp_path):
    with pytest.raises(ValueError, match="'copy:1' cannot be a folder's name"):
        clock_repair.repair_export(tmp_path, out_dir=tmp_path.parent / "copy:1")
    with pytest.raises(ValueError, match="'orig\\?' cannot be a folder's name"):
        clock_repair.repair_export(tmp_path, backup_dir=tmp_path / "orig?")


# ---- result tables --------------------------------------------------------------

def test_a_result_table_is_utf8_with_the_mark_and_newlines(tmp_path, monkeypatch):
    """As Windows writes it: pandas ends a line in os.linesep unless told."""
    monkeypatch.setattr(os, "linesep", "\r\n")
    path = tmp_path / "t.csv"
    portable.write_table(pd.DataFrame({"Dose": ["5 µM", None]}), path, na_rep="NA")
    data = path.read_bytes()
    assert data.startswith(codecs.BOM_UTF8) and b"\r" not in data
    assert data[3:].decode("utf-8") == "Dose\n5 µM\nNA\n"
    assert list(portable.read_table(path, keep_default_na=False)["Dose"]) == ["5 µM", "NA"]


def test_a_table_written_before_the_mark_still_reads(tmp_path):
    path = tmp_path / "old.csv"
    path.write_bytes("Name,Dose\nT_0,5 µM\n".encode("utf-8"))
    assert list(portable.read_table(path).columns) == ["Name", "Dose"]


def test_an_experiments_tables_carry_the_mark(tmp_path):
    from pytrackinganalysis import Experiment as ExperimentMod
    from test_experiment_integration import write_project

    exp = ExperimentMod.Experiment(str(write_project(tmp_path / "proj")))
    exp.save_summary()
    tables = sorted((tmp_path / "proj" / "analysis").glob("*.csv"))
    assert {p.name for p in tables} >= {"Synthetic_Summary.csv",
                                        "Synthetic_Summary_Facet.csv"}
    for path in tables:
        data = path.read_bytes()
        assert data.startswith(codecs.BOM_UTF8), path.name
        assert b"\r\n" not in data, path.name


def test_a_projects_tables_carry_the_mark_and_its_replicates_read_back(tmp_path):
    """The Combined Analysis reads the replicates' tables, which now carry the mark,
    and writes its own with it: the first column's name stays a name."""
    from test_experiment_factor import _project as analysed_project

    project = analysed_project(tmp_path)
    for name in project.experiment_names:
        for path in (tmp_path / name / "analysis").glob("*.csv"):
            frame = pd.read_csv(path)
            portable.write_table(frame, path)
    summary, _facet, _excluded, _missing = project.combined_frames()
    assert list(summary.columns[:2]) == ["Experiment", "Treatment"]
    written = project.build_combined_analysis()["written"]
    tables = [Path(w) for w in written if w.endswith(".csv")]
    assert {p.name for p in tables} >= {"Proj_Summary.csv", "Proj_Experiment_Factor.csv"}
    for path in tables:
        assert path.read_bytes().startswith(codecs.BOM_UTF8), path.name


# ---- guards over pyTrack's own source -------------------------------------------

#: The CSVs pyTrack reads as input, each in its own encoding: DTrack's exports and
#: a person's Removal Sheet. Every other CSV read is a result table.
INPUT_READERS = {"Arena.py", "ddrop.py", "clock_repair.py", "removals.py"}


def _calls():
    for path in sorted(PACKAGE.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                yield path, node


def _name(func) -> str:
    return func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")


def _where(path, node) -> str:
    return f"{path.relative_to(PACKAGE)}:{node.lineno}"


def test_every_result_table_is_written_through_write_table():
    stray = [_where(p, c) for p, c in _calls()
             if _name(c.func) == "to_csv" and p.name != "portable.py"]
    assert not stray, f"write these with portable.write_table: {stray}"


def test_every_result_table_is_read_with_the_mark_allowed():
    stray = [_where(p, c) for p, c in _calls()
             if _name(c.func) == "read_csv"
             and p.name not in INPUT_READERS | {"portable.py"}]
    assert not stray, f"read these with portable.read_table: {stray}"


def _writes_text(call) -> bool:
    name = _name(call.func)
    if name == "write_text":
        return True
    if name != "open" or isinstance(call.func, ast.Attribute):
        return False
    mode = call.args[1] if len(call.args) > 1 else next(
        (k.value for k in call.keywords if k.arg == "mode"), None)
    text = mode.value if isinstance(mode, ast.Constant) else ""
    return isinstance(text, str) and any(m in text for m in "wax") and "b" not in text


def test_every_text_file_pytrack_writes_names_its_line_ending():
    """``open(..., "w")`` and ``write_text`` write ``\\r\\n`` on Windows unless told."""
    stray = [_where(p, c) for p, c in _calls()
             if _writes_text(c) and not any(k.arg == "newline" for k in c.keywords)]
    assert not stray, f'give these newline="\\n": {stray}'
