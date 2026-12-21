"""The script and batch engine's defects, fixed in phase A of the Lab Hub's batch
plan (``../PletcherLabHub/docs/BATCH_SCRIPTING_PLAN.md``, package BS-A3).

Each test is named for its defect in the audit
(``../PletcherLabHub/docs/batch-audit/pytrack.md``): B1 to B4, W1 to W8, W11,
M4, M6, M10, C4 and C7. Every recording is made up, under ``tmp_path``, by the
builders the other tests use.
"""

from __future__ import annotations

import os
import threading
from pathlib import Path

import matplotlib
import pandas as pd
import pytest
import yaml

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from pytrackinganalysis import project as prj  # noqa: E402
from pytrackinganalysis import removals  # noqa: E402
from pytrackinganalysis.Experiment import Experiment  # noqa: E402
from pytrackinganalysis.script_editor import actions  # noqa: E402
from pytrackinganalysis.script_editor import project_actions as pa  # noqa: E402
from pytrackinganalysis.script_editor import runner  # noqa: E402
from pytrackinganalysis.script_editor.runner import (  # noqa: E402
    load_scripts,
    run_script,
    save_scripts,
)
from test_ddrop import write_ddrop_recording  # noqa: E402
from test_experiment_integration import write_project  # noqa: E402
from test_project import _make_project, qapp  # noqa: E402,F401  (fixture reuse)
from test_project_scripts import _FakeProject  # noqa: E402


def _script(*steps, name="t"):
    return {"name": name, "steps": list(steps)}


def _step(action, **params):
    return {"action": action, "params": params}


def _shown(_title, _figure):
    """A viewer that takes every figure (and closes it, as a tab would own it)."""
    plt.close(_figure)


def _run(root, *steps, exp=None, figure_cb=_shown):
    log: list[str] = []
    ctx = run_script(_script(*steps), project_dir=root, log_cb=log.append,
                     figure_cb=figure_cb, exp=exp)
    return ctx, log


def _analysis(root) -> list[str]:
    return sorted(p.name for p in (Path(root) / "analysis").iterdir())


def _project_of_recordings(root, names=("Rep1", "Rep2"), **kwargs):
    """A Project whose replicates are real (made-up) recordings."""
    for name in names:
        write_project(root / name, **kwargs)
    prj.create_project_file(str(root))
    return root


# ---------------------------------------------------------------------------
# B1: a blank cutoffs list, as the Inspector writes it
# ---------------------------------------------------------------------------

def test_b1_a_blank_cutoffs_list_takes_the_configs_windows(tmp_path):
    """The Inspector saves a blank cutoffs field as ``[]``. It used to become
    the windows "()" and stop the run part-way, where blank means the
    config's windows."""
    assert actions._parse_cutoffs([]) is None
    root = write_project(tmp_path / "rec")              # facet_cutoffs [2, 4]
    _run(root, _step("load_experiment"),
         _step("summarize", facet=True, cutoffs=[]))
    assert "Synthetic_Summary_Facet.csv" in _analysis(root)


# ---------------------------------------------------------------------------
# B2: params left empty, and a step that is not a mapping
# ---------------------------------------------------------------------------

def test_b2_a_step_whose_params_are_left_empty_runs(tmp_path):
    """``params:`` with nothing after it is YAML null. The editor read it as
    ``{}`` and called the script valid; the run then crashed."""
    fake = _FakeProject(tmp_path)
    script = _script({"action": "project_report", "params": None})
    assert pa.project_validation_issues(script["steps"]) == []
    pa.run_project_script(script, fake, log_cb=lambda _m: None)
    assert fake.calls == [("run_all", True, False), ("combined",), ("report",)]

    root = write_project(tmp_path / "rec")
    assert actions.validation_issues(
        [{"action": "load_experiment", "params": None}], None) == []
    ctx, _log = _run(root, {"action": "load_experiment", "params": None})
    assert ctx.exp is not None


def test_b2_a_step_that_is_not_a_mapping_is_refused_with_a_message(tmp_path):
    issues = actions.validation_issues(["run_qc"], None)
    assert issues and issues[0][0] == 0 and "not a mapping" in issues[0][1]
    issues = pa.project_validation_issues(["project_report"])
    assert issues and "not a mapping" in issues[0][1]

    fake = _FakeProject(tmp_path)
    with pytest.raises(pa.ProjectScriptError, match="not a mapping"):
        pa.run_project_script(_script("project_report"), fake,
                              log_cb=lambda _m: None)
    assert fake.calls == []
    with pytest.raises(runner.ScriptError, match="not a mapping"):
        _run(tmp_path, "run_qc")


# ---------------------------------------------------------------------------
# B3: a choice is checked against its list
# ---------------------------------------------------------------------------

def test_b3_a_choice_outside_its_list_is_refused_before_anything_runs(tmp_path):
    issues = pa.project_validation_issues(
        [_step("render_publication_figures", format="bogus")])
    assert issues and "bogus" in issues[0][1]
    assert pa.project_validation_issues(
        [_step("generate_ai_narrative", provider="bogus")])
    # A PNG of each figure works, so it is offered, not refused.
    assert "png" in pa.PROJECT_ACTIONS["render_publication_figures"].params[0].choices
    assert pa.project_validation_issues(
        [_step("render_publication_figures", format="png")]) == []

    fake = _FakeProject(tmp_path)
    with pytest.raises(pa.ProjectScriptError, match="validation failed"):
        pa.run_project_script(
            _script(_step("project_report"),
                    _step("render_publication_figures", format="bogus")),
            fake, log_cb=lambda _m: None)
    assert fake.calls == []          # no replicate analysed again first


# ---------------------------------------------------------------------------
# B4: a step for another tracking type is skipped, with a line in the log
# ---------------------------------------------------------------------------

def test_b4_a_step_for_another_tracking_type_is_skipped_with_a_line(tmp_path):
    root = write_project(tmp_path / "rec")               # a TRACKER recording
    exp = Experiment(str(root))
    _ctx, log = _run(root, _step("plot_pi", facet=False),
                     _step("summarize", facet=False), exp=exp)
    assert any("PI" in line and "skipped" in line and "TRACKER" in line
               for line in log)
    assert "Synthetic_Summary.csv" in _analysis(root)    # the run went on

    # The type is known only once the script has loaded the experiment.
    _ctx, log = _run(root, _step("load_experiment"), _step("plot_pi"))
    assert any("skipped" in line for line in log)


# ---------------------------------------------------------------------------
# W1: facet off gives a flat run
# ---------------------------------------------------------------------------

def test_w1_summarize_with_facet_off_writes_no_faceted_summary(tmp_path):
    root = write_project(tmp_path / "rec")               # facet_cutoffs [2, 4]
    _run(root, _step("load_experiment"), _step("summarize", facet=False))
    assert "Synthetic_Summary.csv" in _analysis(root)
    assert "Synthetic_Summary_Facet.csv" not in _analysis(root)


def test_w1_run_analysis_with_facet_off_is_flat_throughout(tmp_path):
    root = write_project(tmp_path / "rec")
    ctx, _log = _run(root, _step("load_experiment"),
                     _step("run_analysis", facet=False))
    written = _analysis(root) + sorted(p.name for p in (root / "qc").iterdir())
    assert not [name for name in written if "facet" in name.lower()]
    manifest = yaml.safe_load(
        (root / "analysis" / ".pytracking_run.json").read_text(encoding="utf-8"))
    assert manifest["facet_cutoffs"] is None
    assert ctx.exp.facet_cutoffs == (2, 4)               # the config's, again


def test_w1_the_experiment_writes_a_flat_summary_when_asked(tmp_path):
    """What the Hub's flat Summarize will call: cutoffs=None means the
    config's windows, so flat needs a word of its own."""
    root = write_project(tmp_path / "rec")
    exp = Experiment(str(root))
    _summary, facet = exp.save_summary(faceted=False)
    assert facet is None
    assert "Synthetic_Summary_Facet.csv" not in _analysis(root)


# ---------------------------------------------------------------------------
# W2: a region filter that keeps nothing
# ---------------------------------------------------------------------------

def test_w2_a_region_filter_that_keeps_nothing_stops_the_script(tmp_path):
    root = write_project(tmp_path / "rec", regions=("A_1", "A_2"))
    with pytest.raises(ValueError, match="A_1, A_2"):
        _run(root, _step("load_experiment"),
             _step("filter_by_region", regions="T_0, T_1"),
             _step("summarize", facet=False))
    assert not (root / "analysis" / "Synthetic_Summary.csv").exists()

    # "T_1" names region T_1, not T_10 and T_11 by the start of their names.
    root = write_project(tmp_path / "rec10", regions=("T_10", "T_11"))
    with pytest.raises(ValueError, match="T_10, T_11"):
        _run(root, _step("load_experiment"), _step("filter_by_region",
                                                   regions="T_1"))


def test_w2_regions_must_be_named_and_are_read_as_the_inspector_writes_them(
        tmp_path):
    spec = actions.ACTIONS["filter_by_region"].params[0]
    assert spec.default == ""
    for params in ({}, {"regions": ""}, {"regions": []}):
        issues = actions.validation_issues(
            [{"action": "filter_by_region", "params": params}], None)
        assert issues, params

    root = write_project(tmp_path / "rec", regions=("T_1", "T_2", "T_3"))
    _run(root, _step("load_experiment"),
         _step("filter_by_region", regions=["T_1", "T_3"]),   # the Inspector's form
         _step("summarize", facet=False))
    summary = pd.read_csv(root / "analysis" / "Synthetic_Summary.csv",
                          encoding="utf-8-sig")
    assert list(summary["Name"]) == ["T_1_0", "T_3_0"]


# ---------------------------------------------------------------------------
# W3 (decision 12): a step's own cutoffs
# ---------------------------------------------------------------------------

def _summary_cutoffs(monkeypatch, exp) -> list:
    seen: list = []
    monkeypatch.setattr(exp, "save_summary",
                        lambda cutoffs=None, **_k: seen.append(cutoffs))
    return seen


def test_w3_step_cutoffs_are_ignored_for_a_type_without_windows(tmp_path):
    root = tmp_path / "ddrop"
    root.mkdir()
    write_ddrop_recording(root)
    _ctx, log = _run(root, _step("load_experiment"),
                     _step("summarize", facet=True, cutoffs="1, 2"))
    assert "Drop_Summary_Facet.csv" not in _analysis(root)
    assert any("ignored" in line and "DDrop" in line for line in log)


def test_w3_step_cutoffs_are_ignored_in_a_project(tmp_path, monkeypatch):
    project = _project_of_recordings(tmp_path / "P")
    exp = Experiment(str(project / "Rep1"))
    seen = _summary_cutoffs(monkeypatch, exp)
    _ctx, log = _run(project / "Rep1",
                     _step("summarize", facet=True, cutoffs="1, 3"), exp=exp)
    assert seen == [(2, 4)]                              # the config's windows
    assert any("ignored" in line and "Project" in line for line in log)


def test_w3_step_cutoffs_still_apply_to_a_lone_experiment_with_windows(
        tmp_path, monkeypatch):
    root = write_project(tmp_path / "rec")
    exp = Experiment(str(root))
    seen = _summary_cutoffs(monkeypatch, exp)
    _run(root, _step("summarize", facet=True, cutoffs="1, 3"), exp=exp)
    assert seen == [(1, 3)]


# ---------------------------------------------------------------------------
# W4: pairwise comparisons run the full statistics when there are no windows
# ---------------------------------------------------------------------------

def test_w4_pairwise_on_ddrop_runs_the_full_statistics(tmp_path):
    root = tmp_path / "ddrop"
    root.mkdir()
    write_ddrop_recording(root)
    _run(root, _step("load_experiment"), _step("run_pairwise_comparisons"))
    written = _analysis(root)
    assert "Drop_Stats.txt" in written and "Drop_DDrop_Effects.csv" in written
    assert "Drop_Stats_flat.txt" not in written
    assert "Climbing Index" in (root / "analysis" / "Drop_Stats.txt").read_text(
        encoding="utf-8")


def test_w4_flat_pairwise_on_a_windowed_experiment_keeps_its_own_file(tmp_path):
    root = write_project(tmp_path / "rec")               # facet_cutoffs [2, 4]
    _run(root, _step("load_experiment"),
         _step("run_pairwise_comparisons", facet=False))
    assert "Synthetic_Stats_flat.txt" in _analysis(root)
    exp = Experiment(str(root))
    text = exp.pairwise_comparisons(faceted=False)       # what the Hub will call
    assert text == (root / "analysis" / "Synthetic_Stats_flat.txt").read_text(
        encoding="utf-8")


# ---------------------------------------------------------------------------
# W5 (decision 13): what a filter dropped is recorded, and lifted afterwards
# ---------------------------------------------------------------------------

def test_w5_a_region_filter_is_recorded_in_excluded_csv(tmp_path):
    root = write_project(tmp_path / "rec", regions=("T_1", "T_2", "T_3", "T_4"))
    exp = Experiment(str(root))
    _run(root, _step("filter_by_region", regions="T_1, T_2"),
         _step("summarize", facet=False), exp=exp)
    summary = pd.read_csv(root / "analysis" / "Synthetic_Summary.csv",
                          encoding="utf-8-sig")
    assert list(summary["Name"]) == ["T_1_0", "T_2_0"]
    excluded = pd.read_csv(root / "analysis" / "Synthetic_Excluded.csv",
                           encoding="utf-8-sig")
    assert list(excluded["Name"]) == ["T_3_0", "T_4_0"]
    assert all(str(r).startswith("Script filter") for r in excluded["Reason"])

    # The experiment the caller handed in is whole again: a filter lasts
    # for its script, not for every button pressed after it.
    assert len(exp.arena.trackers) == 4
    assert exp.arena.excluded_names == set()
    assert exp.excluded_flies is None


def test_w5_a_quality_filter_is_recorded_and_one_that_keeps_nothing_stops(
        tmp_path):
    root = write_project(tmp_path / "rec", regions=("T_1", "T_2"))
    data = root / "data" / "Synthetic_Data_1.csv"
    frame = pd.read_csv(data)
    frame.loc[frame["TrackingRegion"] == "T_2", "DataQuality"] = "NotFound"
    frame.to_csv(data, index=False)

    _run(root, _step("load_experiment"),
         _step("filter_by_quality", min_high_quality=0.8),
         _step("summarize", facet=False))
    excluded = pd.read_csv(root / "analysis" / "Synthetic_Excluded.csv",
                           encoding="utf-8-sig")
    assert list(excluded["Name"]) == ["T_2_0"]
    assert excluded["Reason"].iloc[0].startswith("Script filter")

    frame["DataQuality"] = "NotFound"
    frame.to_csv(data, index=False)
    with pytest.raises(ValueError, match="nothing"):
        _run(root, _step("load_experiment"),
             _step("filter_by_quality", min_high_quality=0.8))


# ---------------------------------------------------------------------------
# W6: the narrative step puts the narrative in the report
# ---------------------------------------------------------------------------

def test_w6_the_narrative_step_rebuilds_the_report_with_it(tmp_path):
    fake = _FakeProject(tmp_path)

    def narrative(provider):
        fake.calls.append(("ai", provider))
        return "text"

    fake.generate_ai_summary = narrative
    logs: list[str] = []
    pa.run_project_script(
        _script(_step("generate_ai_narrative", provider="anthropic")),
        fake, log_cb=logs.append)
    assert fake.calls == [("ai", "anthropic"), ("report",)]
    assert not any("next Project report" in line for line in logs)


# ---------------------------------------------------------------------------
# W7: plot steps save their figures when nobody is watching
# ---------------------------------------------------------------------------

def test_w7_a_plot_step_with_nobody_watching_saves_and_closes_its_figure(
        tmp_path):
    root = write_project(tmp_path / "rec")
    plt.close("all")
    _run(root, _step("load_experiment"),
         _step("plot_totaldistance", facet=False), figure_cb=None)
    assert "Synthetic_plot_totaldistance.png" in _analysis(root)
    assert plt.get_fignums() == []


def test_w7_a_plot_step_hands_its_figure_to_a_viewer(tmp_path):
    root = write_project(tmp_path / "rec")
    shown: list[str] = []
    _run(root, _step("load_experiment"),
         _step("plot_totaldistance", facet=False),
         figure_cb=lambda title, fig: (shown.append(title), plt.close(fig)))
    assert shown == ["Total distance"]
    assert "Synthetic_plot_totaldistance.png" not in _analysis(root)


def test_w7_replicate_plot_steps_in_a_project_script_leave_files_not_figures(
        tmp_path):
    project = _project_of_recordings(tmp_path / "P")
    save_scripts(project / "project.yaml",
                 [_script(_step("plot_totaldistance", facet=True),
                          _step("plot_totaldistance", facet=False),
                          name="plots")], key="experiment_scripts")
    plt.close("all")
    titles: list[str] = []
    pa.run_project_script(
        _script(_step("run_in_experiments", script="plots")),
        prj.Project(str(project)), log_cb=lambda _m: None,
        figure_cb=lambda title, _fig: titles.append(title))  # as the Hub does
    for rep in ("Rep1", "Rep2"):
        written = _analysis(project / rep)
        assert "Synthetic_plot_totaldistance.png" in written
        assert "Synthetic_plot_totaldistance_facet.png" in written
    assert plt.get_fignums() == []


# ---------------------------------------------------------------------------
# W8 and M10: where Load experiment loads from
# ---------------------------------------------------------------------------

def test_w8_a_central_script_that_loads_one_fixed_replicate_is_refused(
        tmp_path, monkeypatch):
    project = _project_of_recordings(tmp_path / "P")
    save_scripts(project / "project.yaml",
                 [_script(_step("load_experiment", path=str(project / "Rep1")),
                          _step("summarize"), name="nightly")],
                 key="experiment_scripts")
    p = prj.Project(str(project))
    batch = _script(_step("run_in_experiments", script="nightly"))

    issues = pa.preflight_project_script_issues(batch, p)
    assert issues and "Rep2" in issues[0] and "nightly" in issues[0]

    ran: list[str] = []
    monkeypatch.setattr(
        "pytrackinganalysis.script_editor.runner.run_script",
        lambda script, *, project_dir, log_cb, figure_cb, exp:
        ran.append(os.path.basename(str(project_dir))))
    monkeypatch.setattr(prj.Project, "load_experiment",
                        lambda self, name: object())
    ctx = pa.ProjectRunContext(project=p, log=lambda _m: None)
    pa._exec_run_in_experiments({"script": "nightly"}, ctx)
    assert ran == ["Rep1"]
    assert len(ctx.failures) == 1 and "Rep2" in ctx.failures[0]


def test_m10_a_relative_load_path_is_read_from_the_experiments_folder(
        tmp_path, monkeypatch):
    """Written on any computer: relative to the experiment's folder, with
    either separator."""
    project = _project_of_recordings(tmp_path / "P")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    for written in ("../Rep2", "..\\Rep2", "."):
        ctx = actions.RunContext(project_dir=project / "Rep1",
                                 log=lambda _m: None)
        actions._exec_load_experiment({"path": written}, ctx)
        expected = "Rep1" if written == "." else "Rep2"
        assert Path(ctx.exp.project_directory) == (project / expected).resolve()


# ---------------------------------------------------------------------------
# W11: a Removal Sheet never writes into a run folder
# ---------------------------------------------------------------------------

def test_w11_a_removal_sheet_never_writes_into_a_run_folder(tmp_path):
    write_project(tmp_path / "P1" / "Rep1")
    prj.create_project_file(str(tmp_path / "P1"))
    (tmp_path / "P1" / "Rep1" / "run.yaml").write_text(
        "id: R-20261020-test-01\n", encoding="utf-8")
    (tmp_path / "removed_regions.csv").write_text(
        "project,experiment,region,reason\nP1,Rep1,T_1,dead fly\n",
        encoding="utf-8")
    logged: list[str] = []
    result = removals.apply_sheet(str(tmp_path), log=logged.append)
    assert not (tmp_path / "P1" / "Rep1" / "removed_regions.yaml").exists()
    assert result["written"] == []
    assert any("run folder" in note for note in result["failed"])
    assert any("run folder" in line for line in logged)


# ---------------------------------------------------------------------------
# M4: a comment inside scripts: costs no other comment
# ---------------------------------------------------------------------------

_SCRIPT_A = _script(_step("run_qc"), name="a")


def test_m4_a_comment_inside_the_scripts_block_keeps_the_files_other_comments(
        tmp_path):
    path = tmp_path / "tracking_config.yaml"
    path.write_text(
        "# The lab's config, hand-documented.\n"
        "global:\n"
        "  tracking_type: TRACKER   # measured 2026-03-11\n"
        "scripts:\n"
        "- name: a\n"
        "  steps:\n"
        "  - action: run_qc\n"
        "    params: {}\n"
        "# the second script\n"
        "- name: b\n"
        "  steps:\n"
        "  - action: run_qc\n"
        "    params: {}\n"
        "\n"
        "# The regions follow.\n"
        "tracking_regions:\n"
        "  T_1: {}   # keep me\n", encoding="utf-8")
    note = save_scripts(path, [_SCRIPT_A])
    after = path.read_text(encoding="utf-8")
    for comment in ("# The lab's config", "# measured 2026-03-11",
                    "# The regions follow.", "# keep me"):
        assert comment in after
    assert load_scripts(path) == [_SCRIPT_A]
    assert note is None


def test_m4_a_save_that_must_rewrite_the_whole_file_says_so(tmp_path):
    path = tmp_path / "tracking_config.yaml"
    path.write_text("scripts: &shared\n- name: old\n  steps: []\n"
                    "experiment_scripts: *shared\n# a comment\n",
                    encoding="utf-8")
    note = save_scripts(path, [_SCRIPT_A])
    assert note and "comment" in note
    assert load_scripts(path) == [_SCRIPT_A]


# ---------------------------------------------------------------------------
# M6: what the check lets through
# ---------------------------------------------------------------------------

def test_m6_the_check_refuses_a_misspelt_setting_but_not_a_retired_one():
    issues = actions.validation_issues([_step("summarize", facett=False)], None)
    assert issues and "facett" in issues[0][1]
    issues = pa.project_validation_issues([_step("project_report", report=False)])
    assert issues and "report" in issues[0][1]
    # qc_cutoff was a setting of these steps until 2026-04-25; scripts saved
    # then still read.
    for action in ("run_qc", "run_analysis", "create_report"):
        assert actions.validation_issues(
            [_step(action, qc_cutoff=0.9)], None) == [], action


def test_m6_the_check_refuses_a_value_of_the_wrong_kind():
    for step in (_step("summarize", facet="false"),
                 _step("filter_by_quality", min_high_quality="high"),
                 _step("filter_by_quality", min_high_quality=True),
                 _step("load_experiment", force_preprocessing="yes")):
        assert actions.validation_issues([step], None), step
    assert pa.project_validation_issues([_step("project_report", reports="yes")])
    assert actions.validation_issues(
        [_step("filter_by_quality", min_high_quality=1)], None) == []


def test_m6_two_scripts_of_one_name_or_a_script_with_no_steps_are_named():
    issues = runner.script_list_issues([
        _script(_step("run_qc"), name="batch"),
        _script(_step("run_qc"), name="batch"),
        _script(name="empty"),
        _script(_step("run_qc"), name=" "),
    ])
    assert any("batch" in issue and "2" in issue for issue in issues)
    assert any("empty" in issue and "no steps" in issue for issue in issues)
    assert any("no name" in issue for issue in issues)
    assert runner.script_list_issues([_SCRIPT_A]) == []


def test_m6_a_run_refuses_a_name_two_project_scripts_share(tmp_path):
    fake = _FakeProject(tmp_path)
    first = _script(_step("project_report"), name="batch")
    fake.scripts = [first, _script(_step("validate_design"), name="batch")]
    with pytest.raises(pa.ProjectScriptError, match="'batch'"):
        pa.run_project_script(first, fake, log_cb=lambda _m: None)
    assert fake.calls == []
    issues = pa.preflight_project_script_issues(first, fake)
    assert issues and "'batch'" in issues[0]


def test_m6_the_bridge_refuses_a_name_two_experiment_scripts_share(
        tmp_path, monkeypatch):
    _make_project(tmp_path)
    save_scripts(tmp_path / "project.yaml",
                 [_script(_step("run_qc"), name="central"),
                  _script(_step("summarize"), name="central")],
                 key="experiment_scripts")
    p = prj.Project(str(tmp_path))
    ran: list = []
    monkeypatch.setattr(
        "pytrackinganalysis.script_editor.runner.run_script",
        lambda script, *, project_dir, log_cb, figure_cb, exp: ran.append(1))
    monkeypatch.setattr(prj.Project, "load_experiment",
                        lambda self, name: object())
    ctx = pa.ProjectRunContext(project=p, log=lambda _m: None)
    pa._exec_run_in_experiments({"script": "central"}, ctx)
    assert ran == []
    assert ctx.failures and "'central'" in ctx.failures[0]
    issues = pa.preflight_project_script_issues(
        _script(_step("run_in_experiments", script="central")), p)
    assert issues and "'central'" in issues[0]


# ---------------------------------------------------------------------------
# C4: one flat helper, and pyLabKit's capture
# ---------------------------------------------------------------------------

def test_c4_flat_statistics_keep_only_their_own_threads_output(
        tmp_path, monkeypatch):
    """sys.stdout is one global: swapping it took what other threads printed
    meanwhile into the statistics file."""
    root = write_project(tmp_path / "rec")
    exp = Experiment(str(root))
    original = exp.arena.run_pairwise_comparisons

    def noisy(*args, **kwargs):
        other = threading.Thread(target=lambda: print("ANOTHER THREAD SPEAKING"))
        other.start()
        other.join()
        return original(*args, **kwargs)

    monkeypatch.setattr(exp.arena, "run_pairwise_comparisons", noisy)
    _run(root, _step("run_pairwise_comparisons", facet=False), exp=exp)
    text = (root / "analysis" / "Synthetic_Stats_flat.txt").read_text(
        encoding="utf-8")
    assert "ANOTHER THREAD" not in text
    assert not hasattr(actions, "_run_flat_pairwise")


def test_c4_plot_steps_capture_figures_through_pylabkit(tmp_path, monkeypatch):
    from contextlib import contextmanager

    from labkit.worker import capture_figures

    used: list[int] = []

    @contextmanager
    def spy():
        used.append(1)
        with capture_figures() as figures:
            yield figures

    monkeypatch.setattr(actions, "capture_figures", spy)
    root = write_project(tmp_path / "rec")
    _run(root, _step("load_experiment"), _step("plot_totaldistance", facet=False))
    assert used == [1]


# ---------------------------------------------------------------------------
# C7: later steps use the Project that Validate design checked
# ---------------------------------------------------------------------------

def test_c7_validate_design_hands_later_steps_the_project_it_checked(tmp_path):
    before = _make_project(tmp_path)
    ctx = pa.ProjectRunContext(project=before, log=lambda _m: None)
    pa._exec_validate_design({}, ctx)
    assert ctx.project is not before
    assert ctx.project.project_directory == before.project_directory


# ---------------------------------------------------------------------------
# The Script Editor's side: M6 (c, d) at its save gate, M4's note, M10's
# browse button
# ---------------------------------------------------------------------------

@pytest.fixture
def editor_dialogs(monkeypatch):
    """The Script Editor's message boxes, recorded instead of shown."""
    from pytrackinganalysis.script_editor import window as win

    seen = {"information": [], "warning": [], "critical": []}
    for kind in seen:
        monkeypatch.setattr(
            win.QMessageBox, kind,
            lambda *args, _kind=kind, **kwargs: seen[_kind].append(args))
    return seen


def _editor_on(path):
    from pytrackinganalysis.script_editor.window import ScriptEditorWindow

    return ScriptEditorWindow(str(path))


def test_m6_the_editor_will_not_save_two_scripts_of_one_name_or_one_with_no_steps(
        qapp, tmp_path, editor_dialogs):
    path = tmp_path / "tracking_config.yaml"
    path.write_text(yaml.safe_dump({
        "global": {"tracking_type": "TRACKER"},
        "scripts": [_script(_step("run_qc"), name="nightly"),
                    _script(_step("summarize"), name="nightly"),
                    _script(name="empty")],
    }, sort_keys=False), encoding="utf-8")
    original = path.read_text(encoding="utf-8")
    window = _editor_on(path)
    try:
        errors = window.script_validation_errors()
        assert any("'nightly'" in e and "2" in e for e in errors), errors
        assert any("'empty'" in e and "no steps" in e for e in errors), errors
        window._save()
        assert editor_dialogs["warning"] and not editor_dialogs["information"]
        assert path.read_text(encoding="utf-8") == original
    finally:
        window.close()


def test_m4_the_editor_says_when_a_save_rewrote_the_whole_file(
        qapp, tmp_path, editor_dialogs):
    path = tmp_path / "tracking_config.yaml"
    path.write_text("global:\n  tracking_type: TRACKER\n"
                    "scripts: &shared\n- name: old\n  steps:\n  - action: run_qc\n"
                    "experiment_scripts: *shared\n# a comment\n",
                    encoding="utf-8")
    window = _editor_on(path)
    try:
        assert window._save()
        (_parent, _title, text), = [args[:3] for args in editor_dialogs["information"]]
        assert "comment" in text
    finally:
        window.close()


def test_m10_the_browse_button_writes_a_path_relative_to_the_config(
        qapp, tmp_path, monkeypatch):
    from PyQt6.QtWidgets import QFileDialog, QLineEdit, QPushButton

    from pytrackinganalysis.script_editor.inspector import Inspector

    here = tmp_path / "Rep1"
    there = tmp_path / "Rep2"
    here.mkdir()
    there.mkdir()
    started: list[str] = []
    picked = {"folder": str(there)}
    monkeypatch.setattr(QFileDialog, "getExistingDirectory",
                        lambda *args: (started.append(args[2]), picked["folder"])[1])
    inspector = Inspector()
    inspector.set_base_folder(here)
    inspector.show_step(0, actions.ACTIONS["load_experiment"], {"path": ""})
    field = inspector._widgets_by_name["path"]
    edit = field.findChild(QLineEdit, "pathField")
    browse = field.findChild(QPushButton)

    browse.click()
    assert edit.text() == "../Rep2"
    assert Path(started[-1]) == here           # a blank path is the folder itself

    browse.click()                             # starts where the path points
    assert Path(started[-1]).resolve() == there.resolve()

    picked["folder"] = str(here)
    browse.click()
    assert edit.text() == "."
    inspector.deleteLater()


def test_m10_the_editor_tells_the_inspector_its_configs_folder(qapp, tmp_path):
    path = tmp_path / "tracking_config.yaml"
    path.write_text(yaml.safe_dump({"global": {"tracking_type": "TRACKER"}}),
                    encoding="utf-8")
    window = _editor_on(path)
    try:
        assert Path(window._inspector._base_folder) == tmp_path.resolve()
    finally:
        window.close()


# ---------------------------------------------------------------------------
# The Hub's own buttons: W1, W4 and C4 on the Hub's side
# ---------------------------------------------------------------------------

@pytest.fixture
def hub_window(qapp):  # noqa: F811
    from pytrackinganalysis.apps.hub import HubWindow

    window = HubWindow()
    yield window
    window.close()


def _hub_holding(hub, monkeypatch, exp, *, facet: bool):
    """*hub* with *exp* loaded and the facet switch as given; its tasks run
    at once, on this thread."""
    hub._exp = exp
    monkeypatch.setattr(hub, "_is_facet_active", lambda: facet)
    monkeypatch.setattr(hub, "_spawn_task", lambda _name, fn: fn())


def test_w1_the_hubs_flat_summarize_writes_no_faceted_summary(
        hub_window, tmp_path, monkeypatch):
    root = write_project(tmp_path / "rec")               # facet_cutoffs [2, 4]
    _hub_holding(hub_window, monkeypatch, Experiment(str(root)), facet=False)
    hub_window._run_summarize()
    assert "Synthetic_Summary.csv" in _analysis(root)
    assert "Synthetic_Summary_Facet.csv" not in _analysis(root)


def test_w4_the_hubs_pairwise_on_ddrop_runs_the_full_statistics(
        hub_window, tmp_path, monkeypatch):
    root = tmp_path / "ddrop"
    root.mkdir()
    write_ddrop_recording(root)
    _hub_holding(hub_window, monkeypatch, Experiment(str(root)), facet=False)
    hub_window._run_pairwise()
    written = _analysis(root)
    assert "Drop_Stats.txt" in written and "Drop_DDrop_Effects.csv" in written
    assert "Drop_Stats_flat.txt" not in written


def test_w4_the_hubs_faceted_pairwise_still_writes_the_windowed_statistics(
        hub_window, tmp_path, monkeypatch):
    root = write_project(tmp_path / "rec")
    _hub_holding(hub_window, monkeypatch, Experiment(str(root)), facet=True)
    hub_window._run_pairwise()
    assert "Synthetic_Stats.txt" in _analysis(root)
    assert "Synthetic_Stats_flat.txt" not in _analysis(root)


def test_c4_the_hubs_flat_pairwise_keeps_only_its_own_threads_output(
        hub_window, tmp_path, monkeypatch):
    from pytrackinganalysis.apps import hub as hub_module

    root = write_project(tmp_path / "rec")
    exp = Experiment(str(root))
    original = exp.arena.run_pairwise_comparisons

    def noisy(*args, **kwargs):
        other = threading.Thread(target=lambda: print("ANOTHER THREAD SPEAKING"))
        other.start()
        other.join()
        return original(*args, **kwargs)

    monkeypatch.setattr(exp.arena, "run_pairwise_comparisons", noisy)
    _hub_holding(hub_window, monkeypatch, exp, facet=False)
    hub_window._run_pairwise()
    text = (root / "analysis" / "Synthetic_Stats_flat.txt").read_text(
        encoding="utf-8")
    assert text.strip()
    assert "ANOTHER THREAD" not in text
    assert not hasattr(hub_module, "_run_pairwise_flat")


# ---------------------------------------------------------------------------
# From the contract review of bs-a3
# ---------------------------------------------------------------------------

def test_m6_a_create_report_step_saved_with_its_old_cutoffs_still_runs(
        tmp_path, monkeypatch):
    """create_report had cutoffs and qc_cutoff until 2026-04-25 (410290c):
    a script saved then is not refused now."""
    assert actions.validation_issues(
        [_step("create_report", cutoffs=[2, 4], qc_cutoff=0.9)], None) == []
    root = write_project(tmp_path / "rec")
    exp = Experiment(str(root))
    monkeypatch.setattr(exp, "create_report", lambda: str(root / "rec_report.pdf"))
    _ctx, log = _run(root, _step("create_report", cutoffs=[2, 4]), exp=exp)
    assert any("'cutoffs'" in line and "ignored" in line for line in log), log


def test_m10_a_members_browsed_path_is_read_from_the_member_folder(
        qapp, tmp_path, monkeypatch):
    """An analysis member's config is its run's, in another folder; its
    script's Load path is read from the member folder, so a browsed one is
    written relative to that."""
    from PyQt6.QtWidgets import QFileDialog, QLineEdit, QMessageBox, QPushButton

    from pytrackinganalysis.apps.config_editor import ConfigEditorWindow
    from test_member_names_config import analysis_dir, pointer
    from test_referenced_data import RUN1, make_run, managed_root

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    for kind in ("warning", "critical", "information", "question"):
        monkeypatch.setattr(QMessageBox, kind, staticmethod(
            lambda *_a, **_k: QMessageBox.StandardButton.Ok))
    store = managed_root(tmp_path)
    run = make_run(store, RUN1, regions=("T_1", "T_2"))
    analysis = analysis_dir(store)
    member = pointer(analysis / RUN1, RUN1)
    other = analysis / "Other"
    other.mkdir()
    monkeypatch.setattr(QFileDialog, "getExistingDirectory",
                        lambda *_args: str(other))

    window = ConfigEditorWindow(str(member))
    try:
        assert Path(window._current_path).resolve() == (
            run / "tracking_config.yaml").resolve()
        window._launch_script_editor()
        inspector = window._script_editor._inspector
        inspector.show_step(0, actions.ACTIONS["load_experiment"], {"path": ""})
        field = inspector._widgets_by_name["path"]
        field.findChild(QPushButton).click()
        written = field.findChild(QLineEdit, "pathField").text()
        assert written == "../Other"
        # Where the run reads it: from the member folder.
        assert Path(actions.load_experiment_path(written, member)).resolve() \
            == other.resolve()
    finally:
        if window._script_editor is not None:
            window._script_editor.close()
        window.close()


def test_w1_a_flat_run_keeps_the_windowed_statistics_and_writes_its_own(
        tmp_path):
    root = write_project(tmp_path / "rec")               # facet_cutoffs [2, 4]
    exp = Experiment(str(root))
    exp.run_analysis()
    windowed = (root / "analysis" / "Synthetic_Stats.txt").read_text(
        encoding="utf-8")
    exp.run_analysis(faceted=False)
    assert (root / "analysis" / "Synthetic_Stats.txt").read_text(
        encoding="utf-8") == windowed
    assert (root / "analysis" / "Synthetic_Stats_flat.txt").read_text(
        encoding="utf-8").strip()


def _window_files(root) -> list[str]:
    return [name for folder in ("analysis", "qc")
            for name in sorted(p.name for p in (Path(root) / folder).iterdir())
            if "facet" in name.lower()]


def test_w1_a_flat_run_leaves_no_earlier_faceted_file_for_a_project_to_pool(
        tmp_path):
    project = _project_of_recordings(tmp_path / "P")
    for rep in ("Rep1", "Rep2"):
        Experiment(str(project / rep)).run_analysis()
    assert "Synthetic_Summary_Facet.csv" in _window_files(project / "Rep1")
    assert any(name.endswith("_facet.png") for name in _window_files(project / "Rep1"))

    Experiment(str(project / "Rep1")).run_analysis(faceted=False)
    assert _window_files(project / "Rep1") == []
    _summary, facet, _excluded, missing = prj.Project(str(project)).combined_frames()
    assert missing == ["Rep1"]
    assert set(facet["Experiment"]) == {"Rep2"}


def test_w1_a_flat_summary_removes_an_earlier_faceted_one(tmp_path):
    """What the Hub's flat Summarize calls: the summaries in analysis/ are
    always one set."""
    root = write_project(tmp_path / "rec")
    exp = Experiment(str(root))
    exp.save_summary()
    assert "Synthetic_Summary_Facet.csv" in _analysis(root)
    exp.save_summary(faceted=False)
    assert "Synthetic_Summary_Facet.csv" not in _analysis(root)


def test_the_run_qc_step_writes_the_qc_plots_as_the_button_does(tmp_path):
    """The Hub's Run QC runs the whole QC suite since the Lab Hub's
    APP_FAULTS_PLAN (decision 3); the run_qc step, which mirrors it, wrote
    the data-quality table alone."""
    from pytrackinganalysis import Experiment as ExperimentMod

    root = write_project(tmp_path / "Rec")
    exp = ExperimentMod.Experiment(str(root))
    _run(root, _step("run_qc"), exp=exp)
    qc_dir = Path(exp.qc_path)
    assert list(qc_dir.glob("*_data_quality.csv"))
    assert list(qc_dir.glob("*_qc_*.png")), "the run_qc step wrote no QC plot"


def test_the_run_qc_step_says_it_writes_the_qc_plots():
    from pytrackinganalysis.script_editor.actions import ACTIONS

    assert "QC plots" in ACTIONS["run_qc"].description
