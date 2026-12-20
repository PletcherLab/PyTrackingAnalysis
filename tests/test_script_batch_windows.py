"""The windows of scripts and batches: the Hub's Scripts card, Project script
row and Batch Run, the Script Editor, and the help that describes them.

Regressions for the window side of the Lab Hub's batch and scripting audit
(``../PletcherLabHub/docs/batch-audit/pytrack.md``, work package BS-A4): W9,
W10, M1 to M3, M5, M7 to M9, C1, C3 and C6. Each test is named for its
defect. Everything runs on made-up recordings under ``tmp_path``, with Qt
offscreen; no dialog is ever left to block.
"""

from __future__ import annotations

import ast
import os
import time
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
import yaml  # noqa: E402

from test_project import (  # noqa: E402,F401  (fixture reuse)
    _FakeLoadedExperiment,
    _make_project,
    qapp,
)

REPO = Path(__file__).resolve().parents[1]
PACKAGE = REPO / "pytrackinganalysis"


@pytest.fixture
def hub(qapp):  # noqa: F811
    from pytrackinganalysis.apps.hub import HubWindow

    win = HubWindow()
    win.resize(1400, 900)
    win._launch_subapp = lambda *a, **k: None      # never start a child app
    win.show()
    qapp.processEvents()
    yield win
    win._worker = None
    win.close()


def _wait_for_task(hub, qapp, seconds=60):  # noqa: F811
    """Let the Hub's worker finish and its queued signals land."""
    deadline = time.monotonic() + seconds
    while hub._worker is not None and time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.01)
    for _ in range(20):
        qapp.processEvents()
    assert hub._worker is None, "the task did not finish"


def _editors_on(path: Path):
    """Every Script Editor window on screen for *path*."""
    from PyQt6.QtWidgets import QApplication

    from pytrackinganalysis.script_editor.window import ScriptEditorWindow

    target = Path(path).resolve()
    found = []
    for widget in QApplication.topLevelWidgets():
        try:
            if (isinstance(widget, ScriptEditorWindow) and widget.isVisible()
                    and widget._config_path == target):
                found.append(widget)
        except RuntimeError:            # deleted on close
            continue
    return found


class _Answers:
    """Stands in for ``QMessageBox.question``: answers each call with the next
    button given, and keeps what was asked."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.asked: list[tuple] = []

    def __call__(self, *args, **kwargs):
        self.asked.append(args)
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]


@pytest.fixture
def editor_dialogs(monkeypatch):
    """The Script Editor's dialogs, recorded instead of shown."""
    from pytrackinganalysis.script_editor import window as win

    seen = {"information": [], "warning": [], "critical": []}
    for kind in seen:
        monkeypatch.setattr(
            win.QMessageBox, kind,
            lambda *args, _kind=kind, **kwargs: seen[_kind].append(args))
    return seen


def _answer(monkeypatch, *buttons):
    from pytrackinganalysis.script_editor import window as win

    answers = _Answers(*buttons)
    monkeypatch.setattr(win.QMessageBox, "question", answers)
    return answers


def _buttons():
    from PyQt6.QtWidgets import QMessageBox

    return QMessageBox.StandardButton


def _config_with_a_script(tmp_path):
    from pytrackinganalysis.script_editor.runner import save_scripts

    path = tmp_path / "tracking_config.yaml"
    path.write_text(yaml.safe_dump({"global": {"tracking_type": "TRACKER"}}),
                    encoding="utf-8")
    save_scripts(path, [{"name": "quick",
                         "steps": [{"action": "run_qc", "params": {}}]}])
    return path


def _steps_on_disk(path, key="scripts"):
    from pytrackinganalysis.script_editor.runner import load_scripts

    return [[step["action"] for step in script["steps"]]
            for script in load_scripts(path, key=key)]


# ==========================================================================
# W9 — Run script rewrites every replicate, so the loaded one goes first
# ==========================================================================

def _choose_project_script(win, name):
    combo = win._project_script_combo
    combo.setCurrentIndex(next(i for i in range(combo.count())
                               if combo.itemData(i) == name))


def test_w9_run_script_unloads_the_loaded_replicate_first(
        qapp, tmp_path, monkeypatch):  # noqa: F811
    """Create report and Run batch unload first, because the run rewrites the
    replicate's files; Run script left the Hub holding the old results."""
    from pytrackinganalysis.apps.hub import HubWindow

    _make_project(tmp_path)              # seeded with its own 'batch' script
    win = HubWindow(initial_project=str(tmp_path))
    qapp.processEvents()
    win._exp = _FakeLoadedExperiment(tmp_path / "Rep1")
    spawned: list = []
    monkeypatch.setattr(HubWindow, "_spawn_task",
                        lambda self, label, fn: spawned.append(label))
    _choose_project_script(win, "batch")

    win._project_run_script()

    assert spawned == ["Project script: batch"]
    assert win._exp is None
    win.close()


def test_w9_a_script_its_precheck_refuses_leaves_the_replicate_loaded(
        qapp, tmp_path, monkeypatch):  # noqa: F811
    """Nothing runs, so nothing is unloaded."""
    from pytrackinganalysis.apps.hub import HubWindow
    from pytrackinganalysis.script_editor.runner import save_scripts

    _make_project(tmp_path)
    save_scripts(str(tmp_path / "project.yaml"),
                 [{"name": "target", "steps": [
                     {"action": "run_in_experiments",
                      "params": {"script": "qc", "only": ["Ghost"]}}]}])
    win = HubWindow(initial_project=str(tmp_path))
    qapp.processEvents()
    loaded = _FakeLoadedExperiment(tmp_path / "Rep1")
    win._exp = loaded
    monkeypatch.setattr(HubWindow, "_warn", lambda self, msg: None)
    spawned: list = []
    monkeypatch.setattr(HubWindow, "_spawn_task",
                        lambda self, label, fn: spawned.append(label))
    _choose_project_script(win, "target")

    win._project_run_script()

    assert spawned == []
    assert win._exp is loaded
    win._exp = None
    win.close()


# ==========================================================================
# W10 — one Script Editor per project.yaml
# ==========================================================================

def test_w10_edit_scripts_twice_brings_the_open_editor_forward(
        hub, qapp, tmp_path):
    """Each press opened a new window on its own snapshot of the file, and
    the last to save silently undid the other."""
    _make_project(tmp_path)
    hub._set_project_dir(str(tmp_path))
    qapp.processEvents()
    path = tmp_path / "project.yaml"

    hub._project_edit_scripts()
    first = _editors_on(path)
    hub._project_edit_scripts()
    qapp.processEvents()
    try:
        assert len(first) == 1
        assert _editors_on(path) == first
    finally:
        for window in _editors_on(path):
            window.close()
        qapp.processEvents()


def test_w10_a_closed_editor_is_opened_afresh(hub, qapp, tmp_path):
    """Once closed, the next press reads the file again in a new window."""
    from pytrackinganalysis.script_editor.runner import save_scripts

    _make_project(tmp_path)
    hub._set_project_dir(str(tmp_path))
    qapp.processEvents()
    path = tmp_path / "project.yaml"

    hub._project_edit_scripts()
    (first,) = _editors_on(path)
    first.close()
    qapp.processEvents()
    save_scripts(path, [{"name": "later", "steps": [
        {"action": "project_report", "params": {}}]}])
    hub._project_edit_scripts()
    qapp.processEvents()
    try:
        (second,) = _editors_on(path)
        assert [s["name"] for s in second._scripts] == ["later"]
    finally:
        for window in _editors_on(path):
            window.close()
        qapp.processEvents()


# ==========================================================================
# M1 — the Scripts card reads a replicate's scripts when it loads
# ==========================================================================

def test_m1_the_scripts_card_reads_a_replicates_scripts_when_it_loads(
        hub, qapp, tmp_path, monkeypatch):
    """At a Project root there is no config to read; the card stayed empty
    after the load until Reload was pressed."""
    from pytrackinganalysis import project as prj
    from pytrackinganalysis.script_editor.runner import save_scripts
    from test_experiment_integration import write_project

    root = tmp_path / "Proj"
    write_project(root / "Rep1")
    prj.create_project_file(str(root))
    save_scripts(root / "Rep1" / "tracking_config.yaml",
                 [{"name": "quick", "steps": [
                     {"action": "run_qc", "params": {}}]}])
    hub._set_project_dir(root)
    qapp.processEvents()
    assert hub._scripts == []                # a Project root holds no config

    def _now(label, task, on_ok, on_fail, **kwargs):
        on_ok(task())
        return True

    monkeypatch.setattr(hub, "_spawn_task_with_callbacks", _now)
    assert hub._load_experiment(root / "Rep1", run_qc=False)

    assert hub._exp is not None
    assert [s["name"] for s in hub._scripts] == ["quick"]
    assert hub._btn_run_script.isEnabled()
    assert hub._scripts_empty.isHidden()
    hub._exp = None


# ==========================================================================
# M2 — an Experiment Script's own lines reach the Output tab as it runs
# ==========================================================================

def test_m2_an_experiment_scripts_steps_reach_the_output_as_they_run(
        hub, qapp, tmp_path, monkeypatch):
    """The step headers were held in a list and written at the end, after
    the lines the analysis printed; and a Saved: line a step logged itself
    opened no tab."""
    from pytrackinganalysis.script_editor import runner

    summary = tmp_path / "Rec_Summary.csv"
    summary.write_text("a,b\n1,2\n", encoding="utf-8")
    stats = tmp_path / "Rec_Stats_flat.txt"
    stats.write_text("no differences\n", encoding="utf-8")

    def fake_run_script(script, *, project_dir, log_cb, figure_cb, exp=None):
        log_cb("── Step 1/1: Summarize")
        print(f"Saved: {summary}")          # what the analysis prints
        log_cb(f"Saved: {stats}")            # what a step logs itself
        return SimpleNamespace(exp=exp)

    monkeypatch.setattr(runner, "run_script", fake_run_script)
    hub._chk_suppress_tabs.setChecked(False)

    hub._spawn_script_task([{"name": "s", "steps": []}])
    _wait_for_task(hub, qapp)

    text = hub._log.toPlainText()
    assert text.index("Step 1/1") < text.index(f"Saved: {summary}")
    assert str(stats.resolve()) in hub._artifact_tabs


# ==========================================================================
# M3 — the Script Editor asks before it drops unsaved work
# ==========================================================================

def _editor(path):
    from pytrackinganalysis.script_editor.window import ScriptEditorWindow

    window = ScriptEditorWindow(str(path))
    window.show()
    return window


def test_m3_closing_with_unsaved_scripts_asks_and_cancel_keeps_them(
        qapp, tmp_path, monkeypatch, editor_dialogs):  # noqa: F811
    path = _config_with_a_script(tmp_path)
    window = _editor(path)
    window._on_action_activated("create_report")
    buttons = _buttons()
    answers = _answer(monkeypatch, buttons.Cancel)

    assert window.close() is False
    assert len(answers.asked) == 1
    assert window.isVisible() and window._dirty
    assert [s["action"] for s in window._canvas.steps()] == \
        ["run_qc", "create_report"]

    answers.answers = [buttons.Discard]
    assert window.close() is True
    assert _steps_on_disk(path) == [["run_qc"]]


def test_m3_save_from_the_question_saves_and_closes(
        qapp, tmp_path, monkeypatch, editor_dialogs):  # noqa: F811
    path = _config_with_a_script(tmp_path)
    window = _editor(path)
    window._on_action_activated("create_report")
    _answer(monkeypatch, _buttons().Save)

    assert window.close() is True
    assert _steps_on_disk(path) == [["run_qc", "create_report"]]


def test_m3_a_save_the_check_refuses_keeps_the_window_open(
        qapp, tmp_path, monkeypatch, editor_dialogs):  # noqa: F811
    path = _config_with_a_script(tmp_path)
    window = _editor(path)
    window._on_action_activated("filter_by_quality")
    window._on_params_changed(1, {"min_high_quality": 99.0})
    buttons = _buttons()
    _answer(monkeypatch, buttons.Save)

    assert window.close() is False
    assert editor_dialogs["warning"], "the person must be told why"
    assert _steps_on_disk(path) == [["run_qc"]]

    _answer(monkeypatch, buttons.Discard)
    assert window.close() is True


def test_m3_closing_with_nothing_changed_asks_nothing(
        qapp, tmp_path, monkeypatch, editor_dialogs):  # noqa: F811
    path = _config_with_a_script(tmp_path)
    window = _editor(path)
    answers = _answer(monkeypatch, _buttons().Cancel)

    assert window.close() is True
    assert answers.asked == []


def test_m3_a_window_shown_again_after_discard_shows_the_file(
        qapp, tmp_path, monkeypatch, editor_dialogs):  # noqa: F811
    """The Config Editor shows its closed Script Editor again on the next
    press: it must not come back holding the work the person discarded."""
    path = _config_with_a_script(tmp_path)
    window = _editor(path)
    window._on_action_activated("create_report")
    _answer(monkeypatch, _buttons().Discard)

    assert window.close() is True
    window.show()
    try:
        assert not window._dirty
        assert [s["action"] for s in window._canvas.steps()] == ["run_qc"]
    finally:
        window.close()


def test_m3_reload_with_unsaved_scripts_asks_first(
        qapp, tmp_path, monkeypatch, editor_dialogs):  # noqa: F811
    path = _config_with_a_script(tmp_path)
    window = _editor(path)
    window._on_action_activated("create_report")
    buttons = _buttons()
    answers = _answer(monkeypatch, buttons.Cancel)

    window._btn_reload.click()
    assert len(answers.asked) == 1
    assert window._dirty
    assert [s["action"] for s in window._canvas.steps()] == \
        ["run_qc", "create_report"]

    answers.answers = [buttons.Discard]
    window._btn_reload.click()
    assert not window._dirty
    assert [s["action"] for s in window._canvas.steps()] == ["run_qc"]
    window.close()


def test_m3_reload_of_a_file_whose_scripts_went_bad_says_why(
        qapp, tmp_path, monkeypatch, editor_dialogs):  # noqa: F811
    """Reload is a button: what goes wrong is said, never raised out of it."""
    path = _config_with_a_script(tmp_path)
    window = _editor(path)
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    doc["scripts"] = {"quick": {"steps": []}}
    path.write_text(yaml.safe_dump(doc), encoding="utf-8")

    window._btn_reload.click()

    assert editor_dialogs["critical"]
    assert "must be a list" in str(editor_dialogs["critical"][0])
    window.close()


def test_m3_the_hub_asks_its_open_script_editor_before_closing(
        qapp, tmp_path, monkeypatch, editor_dialogs):  # noqa: F811
    """The editor is the Hub's child: closing the Hub took it, unsaved work
    and all, without a word."""
    from pytrackinganalysis.apps.hub import HubWindow

    _make_project(tmp_path)
    win = HubWindow(initial_project=str(tmp_path))
    win.show()
    qapp.processEvents()
    win._project_edit_scripts()
    (window,) = _editors_on(tmp_path / "project.yaml")
    window._on_action_activated("validate_design")
    buttons = _buttons()
    answers = _answer(monkeypatch, buttons.Cancel)

    assert win.close() is False
    assert len(answers.asked) == 1
    assert win.isVisible()

    answers.answers = [buttons.Discard]
    assert win.close() is True


def test_m3_the_config_editor_asks_its_open_script_editor_before_closing(
        qapp, tmp_path, monkeypatch, editor_dialogs):  # noqa: F811
    from pytrackinganalysis.apps import config_editor
    from test_experiment_integration import write_project

    for kind in ("information", "warning", "critical"):
        monkeypatch.setattr(config_editor.QMessageBox, kind,
                            lambda *a, **k: None)
    root = write_project(tmp_path / "Rec")
    editor = config_editor.ConfigEditorWindow(
        str(root / "tracking_config.yaml"))
    editor.show()
    editor._launch_script_editor()
    scripts = editor._script_editor
    scripts._on_action_activated("run_qc")
    buttons = _buttons()
    answers = _answer(monkeypatch, buttons.Cancel)

    assert editor.close() is False
    assert len(answers.asked) == 1

    answers.answers = [buttons.Discard]
    assert editor.close() is True


# ==========================================================================
# M5 — Edit scripts… on a malformed scripts: block says why
# ==========================================================================

def test_m5_edit_scripts_on_a_malformed_block_says_why_and_opens_nothing(
        hub, qapp, tmp_path, monkeypatch):
    from pytrackinganalysis.apps import hub as hub_mod

    _make_project(tmp_path)
    path = tmp_path / "project.yaml"
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    doc["scripts"] = {"batch": {"steps": []}}
    path.write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")
    hub._set_project_dir(str(tmp_path))
    qapp.processEvents()
    told: list = []
    monkeypatch.setattr(hub_mod.QMessageBox, "critical",
                        lambda *args, **kwargs: told.append(args))

    hub._project_edit_scripts()              # must not raise

    assert told and "must be a list" in str(told[0])
    assert _editors_on(path) == []


# ==========================================================================
# M7 — Validate YAMLs checks Experiment Scripts too
# ==========================================================================

def test_m7_validate_yamls_checks_the_projects_experiment_scripts(
        hub, qapp, tmp_path):
    from pytrackinganalysis.script_editor.runner import save_scripts

    _make_project(tmp_path)
    save_scripts(str(tmp_path / "project.yaml"),
                 [{"name": "nightly", "steps": [
                     {"action": "bogus_step", "params": {}}]}],
                 key="experiment_scripts")
    hub._set_project_dir(str(tmp_path))
    qapp.processEvents()

    hub._validate_yaml()
    qapp.processEvents()

    errors = hub._err_log.toPlainText()
    assert "nightly" in errors and "bogus_step" in errors


def test_m7_validate_yamls_checks_a_replicates_own_scripts(
        hub, qapp, tmp_path):
    from pytrackinganalysis.script_editor.runner import save_scripts

    _make_project(tmp_path)
    save_scripts(tmp_path / "Rep2" / "tracking_config.yaml",
                 [{"name": "strict", "steps": [
                     {"action": "filter_by_quality",
                      "params": {"min_high_quality": 99.0}}]}])
    hub._set_project_dir(str(tmp_path))
    qapp.processEvents()

    hub._validate_yaml()
    qapp.processEvents()

    errors = hub._err_log.toPlainText()
    assert "Rep2" in errors and "strict" in errors
    assert "min_high_quality must be between 0 and 1" in errors


def test_m7_validate_yamls_reports_a_malformed_scripts_block_in_a_config(
        hub, qapp, tmp_path):
    _make_project(tmp_path)
    config = tmp_path / "Rep1" / "tracking_config.yaml"
    doc = yaml.safe_load(config.read_text(encoding="utf-8"))
    doc["scripts"] = {"quick": {"steps": []}}
    config.write_text(yaml.safe_dump(doc), encoding="utf-8")
    hub._set_project_dir(str(tmp_path))
    qapp.processEvents()

    hub._validate_yaml()
    qapp.processEvents()

    errors = hub._err_log.toPlainText()
    assert "Rep1" in errors and "must be a list" in errors


def test_m7_valid_scripts_leave_validate_yamls_clean(hub, qapp, tmp_path):
    from pytrackinganalysis.script_editor.runner import save_scripts

    _make_project(tmp_path)
    save_scripts(str(tmp_path / "project.yaml"),
                 [{"name": "nightly", "steps": [
                     {"action": "run_qc", "params": {}}]}],
                 key="experiment_scripts")
    save_scripts(tmp_path / "Rep1" / "tracking_config.yaml",
                 [{"name": "quick", "steps": [
                     {"action": "run_qc", "params": {}}]}])
    hub._set_project_dir(str(tmp_path))
    qapp.processEvents()

    hub._validate_yaml()
    qapp.processEvents()

    ## The made-up configs carry a rig problem of their own; scripts add none.
    errors = hub._err_log.toPlainText()
    assert "step 1:" not in errors and "scripts:" not in errors


# ==========================================================================
# C1 — switching scripts edits nothing; a value not among the choices stays
# ==========================================================================

def _project_with_two_scripts(tmp_path):
    _make_project(tmp_path)
    path = tmp_path / "project.yaml"
    doc = yaml.safe_load(path.read_text(encoding="utf-8"))
    doc["scripts"].append({"name": "figs", "steps": [
        {"action": "render_publication_figures",
         "params": {"format": "png"}}]})
    path.write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")
    return path


def test_c1_choosing_another_script_changes_nothing(
        qapp, tmp_path, editor_dialogs):  # noqa: F811
    from pytrackinganalysis.script_editor.window import ScriptEditorWindow

    window = ScriptEditorWindow(str(_project_with_two_scripts(tmp_path)))
    try:
        assert window._dirty is False
        window._script_combo.setCurrentIndex(1)
        assert window._active_idx == 1
        assert window._dirty is False
        assert window._dirty_lbl.text() == ""
    finally:
        window.close()


def test_c1_a_value_not_among_the_choices_is_shown_as_it_is(
        qapp, tmp_path, editor_dialogs):  # noqa: F811
    from pytrackinganalysis.script_editor.window import ScriptEditorWindow

    window = ScriptEditorWindow(str(_project_with_two_scripts(tmp_path)))
    try:
        window._script_combo.setCurrentIndex(1)
        combo = window._inspector._widgets_by_name["format"]
        assert combo.currentData() == "png"
        assert "png" in combo.currentText()
        assert window._inspector._collect_params() == {"format": "png"}
    finally:
        window.close()


def test_c1_editing_another_field_keeps_a_value_not_among_the_choices(qapp):  # noqa: F811
    """It was written back as the first choice on the next edit of the step."""
    from pytrackinganalysis.script_editor.inspector import Inspector
    from pytrackinganalysis.script_editor.project_actions import PROJECT_ACTIONS

    inspector = Inspector()
    emitted: list = []
    inspector.paramsChanged.connect(lambda _i, params: emitted.append(params))
    inspector.show_step(0, PROJECT_ACTIONS["generate_ai_narrative"],
                        {"provider": "gemini", "soft_fail": True})

    inspector._widgets_by_name["soft_fail"].setChecked(False)

    assert emitted and emitted[-1] == {"provider": "gemini", "soft_fail": False}


def test_c1_a_choice_made_from_the_list_is_written(qapp):  # noqa: F811
    from pytrackinganalysis.script_editor.inspector import Inspector
    from pytrackinganalysis.script_editor.project_actions import PROJECT_ACTIONS

    inspector = Inspector()
    emitted: list = []
    inspector.paramsChanged.connect(lambda _i, params: emitted.append(params))
    inspector.show_step(0, PROJECT_ACTIONS["render_publication_figures"],
                        {"format": "png"})

    inspector._widgets_by_name["format"].setCurrentText("pdf")

    assert emitted[-1] == {"format": "pdf"}


# ==========================================================================
# C3 — the editor's files import nothing they do not use
# ==========================================================================

def _unused_imports(path: Path) -> list[str]:
    """Names a module imports and never mentions. An import marked
    ``noqa: F401`` is kept for what importing it does, and is not counted."""
    source = path.read_text(encoding="utf-8")
    lines = source.splitlines()
    tree = ast.parse(source)
    imported: dict[str, int] = {}
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Import, ast.ImportFrom)):
            continue
        if isinstance(node, ast.ImportFrom) and node.module == "__future__":
            continue
        if "noqa: F401" in lines[node.lineno - 1]:
            continue
        for alias in node.names:
            imported[(alias.asname or alias.name).split(".")[0]] = node.lineno
    used = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
    return sorted(f"{name} (line {line})" for name, line in imported.items()
                  if name not in used)


@pytest.mark.parametrize("name", ["canvas.py", "inspector.py", "palette.py",
                                  "window.py"])
def test_c3_the_editor_files_import_nothing_they_do_not_use(name):
    assert _unused_imports(PACKAGE / "script_editor" / name) == []


# ==========================================================================
# C6 — a batch with a failed Project ends on a plain line, not a traceback
# ==========================================================================

def test_c6_a_batch_with_a_failed_project_is_marked_failed_in_plain_words(
        hub, qapp, tmp_path, monkeypatch):
    from pytrackinganalysis import batch as batch_mod
    from pytrackinganalysis.apps import hub as hub_mod
    from test_hub_tiles import _accept_preflight, _make_batch

    _make_batch(tmp_path)
    hub._set_project_dir(str(tmp_path))
    qapp.processEvents()

    def fake_run_batch(root, script_name=None, project_names=None, log=print,
                       apply_removals=True):
        log("[P2] FAILED: design mismatch in Rep2")
        return {"P1": "ok", "P2": "design mismatch in Rep2"}

    monkeypatch.setattr(batch_mod, "run_batch", fake_run_batch)
    _accept_preflight(monkeypatch)
    told: list = []
    monkeypatch.setattr(hub_mod.QMessageBox, "warning",
                        lambda *args, **kwargs: told.append(args))

    hub._run_batch()
    _wait_for_task(hub, qapp)

    errors = hub._err_log.toPlainText()
    assert "P2" in errors and "design mismatch in Rep2" in errors
    assert "Traceback" not in errors
    last = [line for line in hub._log.toPlainText().splitlines()
            if line.strip()][-1]
    assert "1/2" in last and "P2" in last
    assert len(told) == 1
    assert "P2" in told[0][2] and "traceback" not in told[0][2].lower()


def test_c6_a_batch_where_every_project_completed_is_one_plain_line(
        hub, qapp, tmp_path, monkeypatch):
    from pytrackinganalysis import batch as batch_mod
    from pytrackinganalysis.apps import hub as hub_mod
    from test_hub_tiles import _accept_preflight, _make_batch

    _make_batch(tmp_path)
    hub._set_project_dir(str(tmp_path))
    qapp.processEvents()
    monkeypatch.setattr(
        batch_mod, "run_batch",
        lambda root, script_name=None, project_names=None, log=print,
        apply_removals=True: {"P1": "ok", "P2": "ok"})
    _accept_preflight(monkeypatch)
    told: list = []
    monkeypatch.setattr(hub_mod.QMessageBox, "warning",
                        lambda *args, **kwargs: told.append(args))

    hub._run_batch()
    _wait_for_task(hub, qapp)

    assert told == []
    assert hub._err_log.toPlainText().strip() == ""
    assert "Batch Run complete: 2/2 Project(s) succeeded." in \
        hub._log.toPlainText()


# ==========================================================================
# M8 — the help and the guides say what the code does
# ==========================================================================

def _text(relative: str) -> str:
    return (REPO / relative).read_text(encoding="utf-8")


HELP = "pytrackinganalysis/help/content/"


def test_m8_the_batch_help_names_every_reason_an_experiment_is_blocked():
    from pytrackinganalysis import layout

    page = _text(HELP + "batch_run.md")
    section = page.split("## Blocked experiments", 1)[1].split("\n## ", 1)[0]
    blocked = [layout.UNFILED, layout.NO_CONFIG, layout.NO_RECORDING,
               layout.AMBIGUOUS, layout.UNREADABLE, layout.DUPLICATE]
    for status in blocked:
        assert f"**{status.capitalize()}**" in section, status
    assert "five reasons" not in section


def test_m8_no_page_calls_the_seeded_script_report_pipeline():
    """Every project.yaml is seeded with a script named batch; a Batch Run
    runs it by default, and the built-in Report pipeline only when chosen."""
    from pytrackinganalysis.script_editor.project_actions import (
        DEFAULT_PROJECT_SCRIPT_NAME,
    )

    assert DEFAULT_PROJECT_SCRIPT_NAME == "batch"
    joined = " ".join(_text(HELP + "batch_run.md").split())
    assert "named **Report pipeline**" not in joined
    joined = " ".join(_text(HELP + "project_yaml.md").split())
    assert "**Report pipeline**, the default run" not in joined
    joined = " ".join(_text(HELP + "ai_summary.md").split())
    assert "default Report pipeline" not in joined
    guide = " ".join(_text("doc/guide.md").split())
    assert "The default designation is the built-in **Report pipeline**" \
        not in guide
    assert "(default: the built-in **Report pipeline**)" not in guide
    assert "the default designated script for Batch Runs" not in guide
    scripts_guide = " ".join(_text("doc/scripts_guide.md").split())
    assert "it is what a **Batch Run** executes in every Project unless " \
           "another script is designated" not in scripts_guide


def test_m8_the_guide_says_the_walk_goes_into_folders_without_a_project():
    guide = " ".join(_text("doc/guide.md").split())
    assert "Sub-directories without a `project.yaml` are skipped" not in guide


def test_m8_the_scripts_guide_names_no_control_the_hub_lacks():
    guide = " ".join(_text("doc/scripts_guide.md").split())
    assert "**Interactive plots** toggle" not in guide


def test_m8_no_page_lists_steps_that_were_folded_into_the_report():
    """Replicate analysis and the Combined Analysis are part of Create /
    update project report, and have no step of their own."""
    for relative in (HELP + "hub_workflow.md", "doc/guide.md"):
        text = " ".join(_text(relative).split())
        assert "replicate analysis, Combined Analysis" not in text, relative


def test_m8_the_old_plan_does_not_read_as_unfinished():
    plan = _text("docs/plans/batch-scripting-implementation.md")
    assert "not started" not in plan
    assert "Delete once shipped" not in plan


# ==========================================================================
# M9 — no words left from April
# ==========================================================================

@pytest.mark.parametrize("relative", [
    "apps/config_editor.py", "script_editor/window.py",
    "script_editor/inspector.py"])
def test_m9_no_word_left_from_april(relative):
    source = (PACKAGE / relative).read_text(encoding="utf-8")
    assert "Phase 4" not in source
    assert "still under development" not in source
    assert "method dropdown" not in source


def test_m9_the_editor_says_it_edits_a_project_yaml_too():
    from pytrackinganalysis.script_editor import window

    for doc in (window.__doc__, window.ScriptEditorWindow.__doc__):
        assert "project.yaml" in doc
