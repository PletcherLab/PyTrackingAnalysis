"""The Experiment as a factor when a Project pools its replicates (the Lab
Hub's PROJECT_REPLICATES_PLAN.md, on pyLabKit's labkit.project.experiment):
the option in project.yaml and Project design…, the experiment test and its
warning, the correction to the average experiment, the Model p headline, the
Valence and DDrop policies following the option, and the corrected tables,
figures and report — on made-up flies whose answers are known."""

from __future__ import annotations

import copy
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import pandas as pd
import pytest
import yaml

from labkit.project import experiment as xf

from pytrackinganalysis import ddrop_analysis as da
from pytrackinganalysis import experiment_factor as xfac
from pytrackinganalysis import project as prj
from pytrackinganalysis import pubfigures as pf

WINDOWS = ["(0, 10)", "(10, 70)", "(70, inf)"]
#: How far each replicate's flies sit from the others: a plate effect.
SHIFTS = {"Rep1": 0.0, "Rep2": 0.4, "Rep3": -0.3}


def _config(experiment_type="Custom", levels=("chr", "control")):
    g = {"experiment_type": experiment_type, "tracking_rig": "arena_max",
         "facet_cutoffs": [10, 70],
         "experimental_design_factors": {"genotype": list(levels)}}
    if experiment_type == "Custom":
        g["tracking_type"] = "TWOCHOICETRACKER"
    else:
        g.update(min_transitions=5, min_movement=140)
    return {"global": g,
            "counting_regions": {"Light": {"alias": "L"}, "NoLight": {"alias": "N"}},
            "tracking_regions": {"T_0": {"experimental_factors": "chr"}}}


def _flies(name, i, treatments=("chr", "control"), n=8, effect=0.3, shift=None):
    """One replicate's flies in one window: chr prefers Light by *effect*,
    and the whole replicate sits *shift* (default: SHIFTS) away."""
    rng = np.random.default_rng(100 + i)
    shift = SHIFTS.get(name, 0.0) if shift is None else shift
    treat = [t for t in treatments for _ in range(n)]
    pi = np.where(np.array(treat) == "chr", effect, 0.0) + shift
    return pd.DataFrame({
        "Treatment": treat, "Name": [f"T_{k}_0" for k in range(len(treat))],
        "FinalPI": pi + rng.normal(0, 0.1, len(treat)),
        "FinalPercentage": rng.uniform(0.3, 0.8, len(treat)),
        "TotalDistancePerMin": rng.uniform(80, 300, len(treat)),
        "TransitionsPerMin": rng.uniform(0.2, 3.0, len(treat)),
        "LowMovementFlag": [False] * len(treat),
    })


def _project(root, experiment_type="Custom", names=("Rep1", "Rep2", "Rep3"),
             treatments_of=None, factor=None, levels=("chr", "control")):
    """A Project of *names*, each analysed: summaries with three phases."""
    prj.create_project_file(str(root), "Proj", experiment_factor=factor)
    for i, name in enumerate(names):
        d = root / name
        (d / "analysis").mkdir(parents=True)
        (d / "data").mkdir()
        (d / "data" / "Rec.xlsx").write_bytes(b"")
        (d / "tracking_config.yaml").write_text(
            yaml.safe_dump(_config(experiment_type, levels)), encoding="utf-8")
        treatments = (treatments_of or (lambda _n: ("chr", "control")))(name)
        frames = []
        for w, win in enumerate(WINDOWS):
            f = _flies(name, 10 * i + w, treatments)
            f["FacetRange"] = win
            frames.append(f)
        frames[0].drop(columns="FacetRange").to_csv(
            d / "analysis" / "Rec_Summary.csv", index=False)
        pd.concat(frames).to_csv(d / "analysis" / "Rec_Summary_Facet.csv", index=False)
    return prj.Project(str(root))


def _phases(p, facet):
    """The Project's phase labels, in order (a Custom type's are minutes)."""
    return list(p.window_labels(facet)[1].values())


def _tidy(rows):
    return pd.DataFrame(rows, columns=["Treatment", "Experiment", "Value"])


def _rows(shifts, effects, n=8, seed=0, counts=None):
    """Flies of every treatment in every experiment: value = treatment
    effect + experiment shift + noise. *counts* overrides n per cell."""
    rng = np.random.default_rng(seed)
    rows = []
    for e, shift in shifts.items():
        for t, effect in effects.items():
            for _ in range((counts or {}).get((e, t), n)):
                rows.append((t, e, effect + shift + rng.normal(0, 0.1)))
    return _tidy(rows)


# ---- the option ---------------------------------------------------------------

def test_the_option_is_on_unless_project_yaml_says_false(tmp_path):
    prj.create_project_file(str(tmp_path), "P")
    meta = yaml.safe_load((tmp_path / "project.yaml").read_text())
    assert xf.OPTION not in meta                     # absent: the default
    p = _project(tmp_path / "on", names=("Rep1", "Rep2"))
    assert p.experiment_factor is True

    p = _project(tmp_path / "off", names=("Rep1", "Rep2"), factor=False)
    meta = yaml.safe_load((tmp_path / "off" / "project.yaml").read_text())
    assert meta[xf.OPTION] is False                  # at the top of the file
    assert p.experiment_factor is False


def test_a_value_neither_true_nor_false_is_a_problem_a_person_can_act_on(tmp_path):
    _project(tmp_path, names=("Rep1", "Rep2"))
    meta = yaml.safe_load((tmp_path / "project.yaml").read_text())
    meta[xf.OPTION] = "sometimes"
    (tmp_path / "project.yaml").write_text(yaml.safe_dump(meta))
    with pytest.raises(ValueError, match="experiment_factor.*Project design"):
        prj.Project(str(tmp_path))
    meta[xf.OPTION] = "no"                            # a word yaml leaves a string
    (tmp_path / "project.yaml").write_text(yaml.safe_dump(meta))
    assert prj.Project(str(tmp_path)).experiment_factor is False


def test_the_option_is_never_a_setting_the_replicates_must_match(tmp_path):
    """Turning it on or off asks for the Combined Analysis again, never for
    every replicate's analysis: no replicate carries it, and one placed in
    the design by hand is not enforced on them."""
    design = {"global": copy.deepcopy(_config()["global"]),
              "counting_regions": ["Light", "NoLight"]}
    design["global"].pop("tracking_rig")
    prj.create_project_file(str(tmp_path), "P", design=design,
                            experiment_factor=False)
    for name in ("Rep1", "Rep2"):
        (tmp_path / name).mkdir()
        (tmp_path / name / "tracking_config.yaml").write_text(
            yaml.safe_dump(_config()), encoding="utf-8")
    p = prj.Project(str(tmp_path))
    assert p.experiment_factor is False and p.design_problems_for(_config()) == []
    prj.create_project_file(str(tmp_path), experiment_factor=True)
    assert prj.Project(str(tmp_path)).experiment_factor is True
    meta = yaml.safe_load((tmp_path / "project.yaml").read_text())
    meta["design"]["global"][xf.OPTION] = True
    (tmp_path / "project.yaml").write_text(yaml.safe_dump(meta))
    assert prj.Project(str(tmp_path)).design_problems_for(_config()) == []


# ---- the test, the warning and the correction ----------------------------------

def test_experiments_that_differ_are_corrected_to_the_average_experiment():
    data = _rows({"R1": 0.0, "R2": 0.5, "R3": -0.2}, {"chr": 0.3, "control": 0.0})
    a = xfac.assess(data, "FinalPI", "Experiment", on=True)
    assert a.blocked and a.verdict.differ and a.verdict.p < 0.001
    assert a.correction.link == "identity"
    assert set(a.correction.shifts) == {"R1", "R2", "R3"}
    assert sum(a.correction.shifts.values()) == pytest.approx(0.0)
    tidy = data.assign(Phase="Experiment")
    corrected = xfac.correct_tidy(tidy, {"Experiment": a})
    means = corrected.groupby("Experiment")["Value"].mean()
    assert means.max() - means.min() < 0.05          # one average experiment
    # Units kept: the pooled mean is the average experiment's.
    assert corrected["Value"].mean() == pytest.approx(
        tidy.groupby("Experiment")["Value"].mean().mean())
    assert "Corrected for the experiment" in a.verdict.caption()
    assert "p < 0.001" in a.verdict.caption()


def test_the_experiment_is_estimated_beside_the_treatment():
    """An experiment that happened to hold more of the high treatment is
    not mistaken for a strong experiment: no experiment effect, unbalanced."""
    data = _rows({"R1": 0.0, "R2": 0.0}, {"chr": 0.5, "control": 0.0}, seed=3,
                 counts={("R1", "chr"): 14, ("R1", "control"): 3,
                         ("R2", "chr"): 3, ("R2", "control"): 14})
    raw = data.groupby("Experiment")["Value"].mean()
    assert raw["R1"] - raw["R2"] > 0.2                # the pooled means differ...
    a = xfac.assess(data, "FinalPI", "Experiment", on=True)
    assert not a.verdict.differ and a.correction is None   # ...the experiments do not
    assert "Pooled as measured: the experiments do not differ" in a.verdict.caption()


def test_a_treatment_effect_that_differs_between_experiments_is_only_a_warning():
    rng = np.random.default_rng(4)
    rows = [(t, e, (0.5 if (t == "chr") == (e == "R1") else 0.0) + rng.normal(0, 0.1))
            for e in ("R1", "R2") for t in ("chr", "control") for _ in range(8)]
    a = xfac.assess(_tidy(rows), "FinalPI", "Experiment", on=True)
    assert a.verdict.interaction and a.verdict.interaction_p < 0.001
    assert "differs between experiments" in a.verdict.warning()
    assert a.blocked                                  # still the additive model


def test_an_experiment_that_is_the_treatment_is_analysed_without_it():
    data = _rows({"R1": 0.0}, {"chr": 0.3}, seed=1)
    data = pd.concat([data, _rows({"R2": 0.4}, {"control": 0.0}, seed=2)])
    a = xfac.assess(data, "FinalPI", "Experiment", on=True)
    assert not a.blocked and a.correction is None
    assert "cannot be told apart from the treatment" in a.verdict.caption()


def test_with_the_option_off_nothing_is_assessed():
    data = _rows({"R1": 0.0, "R2": 0.9}, {"chr": 0.3, "control": 0.0})
    a = xfac.assess(data, "FinalPI", "Experiment", on=False)
    assert not a.blocked and a.correction is None and not a.verdict.on
    tidy = data.assign(Phase="Experiment")
    assert xfac.assess_tidy(tidy.assign(Experiment="R1"), "FinalPI", True) == {}


def test_the_model_p_adjusts_for_the_experiment_and_is_welch_with_one():
    from scipy import stats

    data = _rows({"R1": 0.0, "R2": 0.8, "R3": -0.6}, {"chr": 0.1, "control": 0.0},
                 seed=5)
    model = xfac.model_pairs(data, ["chr", "control"])[("chr", "control")]
    groups = xfac.test_groups(data)
    (_a, _b, _d, pooled), = xfac.pooled_pairs(groups)
    assert model < 0.01 < pooled                      # the plate offsets hid it
    one = data[data["Experiment"] == "R1"]
    welch = stats.ttest_ind(*(g["Value"] for _t, g in one.groupby("Treatment")),
                            equal_var=False).pvalue
    assert xfac.model_pairs(one, ["chr", "control"])[("chr", "control")] \
        == pytest.approx(welch)
    single = data[data["Treatment"] == "chr"]
    p = xfac.model_vs_null(single.assign(Value=single["Value"] - 0.1), 0.0)
    assert p is not None and p > 0.05                 # the experiments' mean is 0.1
    r1 = single[single["Experiment"] == "R1"]
    assert xfac.model_vs_null(r1, 0.0) == pytest.approx(
        stats.ttest_1samp(r1["Value"], 0.0).pvalue)


# ---- a Project of another type: the Model p headline ---------------------------

def test_a_custom_project_headlines_the_model_p_and_writes_corrected_tables(tmp_path):
    from labkit.report import model as m

    p = _project(tmp_path)
    summary, facet, _excluded, _missing = p.combined_frames()
    phases = _phases(p, facet)
    rows = [r for r in p.comparison_rows(summary, facet) if r["metric"] == "FinalPI"]
    assert rows and all(r["headline"] == "model" for r in rows)
    assert all(r["p_model"] < 0.001 and r["significant"] for r in rows)
    assert all(r["p_pooled"] is not None and r["p_mixed"] is not None for r in rows)

    text = p.stats_text(summary, facet)
    assert "model p" in text and "pooled p" in text and "mixed p" in text
    assert "The experiments (experiment_factor: on)" in text
    assert f"FinalPI, {phases[1]}: Corrected for the experiment" in text

    written = {os.path.basename(w) for w in p.build_combined_analysis()["written"]}
    assert {"Proj_Experiment_Factor.csv", "Proj_Summary_Facet_corrected.csv"} <= written
    verdicts = pd.read_csv(tmp_path / "analysis" / "Proj_Experiment_Factor.csv")
    pi = verdicts[verdicts["metric"] == "FinalPI"]
    assert list(pi["phase"]) == phases
    assert pi["corrected"].all() and (pi["experiment_p"] < 0.001).all()
    measured = pd.read_csv(tmp_path / "analysis" / "Proj_Summary_Facet.csv")
    corrected = pd.read_csv(tmp_path / "analysis" / "Proj_Summary_Facet_corrected.csv")
    assert list(corrected.columns) == list(measured.columns)
    assert len(corrected) == len(measured)
    spread = corrected.groupby("Experiment")["FinalPI"].mean()
    assert spread.max() - spread.min() < 0.05
    assert measured.groupby("Experiment")["FinalPI"].mean().pipe(
        lambda s: s.max() - s.min()) > 0.5          # the table as measured stays
    ## A measure whose experiments do not differ keeps its values.
    for metric in ("FinalPercentage", "TotalDistancePerMin"):
        rows_ = verdicts[verdicts["metric"] == metric]
        if not rows_["corrected"].any():
            assert np.allclose(corrected[metric], measured[metric])

    model = p.build_report_model(include_ai_summary=False)
    tables = {b.title: b for b in model.blocks if isinstance(b, m.Table)}
    stats = tables["Statistical comparisons (experiment as a factor)"]
    assert stats.columns[-3:] == ["Model p", "Pooled p", "Mixed p"]
    assert tables["The experiments"].columns[2] == "Experiment p"
    figures = [b for b in model.blocks if isinstance(b, m.Figure)]
    pi_fig = next(f for f in figures if "Preference index" in f.title)
    assert "Corrected for the experiment" in pi_fig.caption
    assert "model p" in p.ai_prompt()


def test_the_figure_is_corrected_and_brackets_the_model_p(tmp_path):
    p = _project(tmp_path)
    summary, facet, _e, _m = p.combined_frames()
    phases = _phases(p, facet)
    windows, label_of = p.window_labels(facet)
    args = (facet, "FinalPI", [label_of[w] for w in windows],
            lambda v: label_of[p.parse_window(v)], p.experiment_type,
            p._design_global())
    df = pf.faceted_data_from_combined(*args, experiment_factor=True)
    spread = df[df["Phase"] == phases[1]].groupby("Experiment")["Value"].mean()
    assert spread.max() - spread.min() < 0.05
    assert df.attrs["corrected_phases"] == phases
    assert "Corrected for the experiment" in pf.experiment_caption(df)
    row = next(r for r in p.comparison_rows(summary, facet)
               if r["metric"] == "FinalPI" and r["phase"] == phases[1])
    (bracket,) = [b for b in df.attrs["headline"] if b[0] == phases[1]]
    assert bracket[1:3] == (row["a"], row["b"]) and not bracket[4]
    assert bracket[3] == pytest.approx(row["p_model"])
    spec = pf.default_spec("faceted_pi")
    spec.p_values = True
    pf.build_ggplot(df, spec, pf.PlotStyle())          # draws
    spec.facets = [phases[2]]
    assert pf.experiment_caption(df, spec).startswith("Corrected")

    ## Outside a Project, or with the option off, the figure is as before.
    plain = pf.faceted_data_from_combined(*args)
    off = pf.faceted_data_from_combined(*args, experiment_factor=False)
    for other in (plain, off):
        assert "headline" not in other.attrs and pf.experiment_caption(other) == ""
        measured = other[other["Phase"] == phases[1]].groupby("Experiment")["Value"].mean()
        assert measured.max() - measured.min() > 0.5


def test_with_the_option_off_the_combined_analysis_reads_as_before(tmp_path):
    p = _project(tmp_path)
    p.build_combined_analysis()
    assert (tmp_path / "analysis" / "Proj_Summary_Facet_corrected.csv").exists()
    prj.create_project_file(str(tmp_path), experiment_factor=False)
    p = prj.Project(str(tmp_path))
    summary, facet, _e, _m = p.combined_frames()
    rows = p.comparison_rows(summary, facet)
    assert all(r["p_model"] is None and r["headline"] == "pooled" for r in rows)
    assert all(r["significant"] == (r["p_pooled"] < 0.05) for r in rows)
    text = p.stats_text(summary, facet)
    assert "The experiments" not in text and "Model p (the headline)" not in text
    written = {os.path.basename(w) for w in p.build_combined_analysis()["written"]}
    assert written == {"Proj_Excluded.csv", "Proj_Stats.txt", "Proj_Summary.csv",
                       "Proj_Summary_Facet.csv"}
    ## The tables the last build corrected are gone, not left to mislead.
    assert not (tmp_path / "analysis" / "Proj_Summary_Facet_corrected.csv").exists()
    assert not (tmp_path / "analysis" / "Proj_Experiment_Factor.csv").exists()


def test_a_project_of_one_experiment_is_not_changed(tmp_path):
    p = _project(tmp_path, names=("Rep1",))
    summary, facet, _e, _m = p.combined_frames()
    assert p.experiment_assessments(summary, facet) == []
    assert all(r["headline"] == "pooled" for r in p.comparison_rows(summary, facet))
    assert "The experiments" not in p.stats_text(summary, facet)


def test_replicates_that_are_the_treatment_are_pooled_and_said_so(tmp_path):
    p = _project(tmp_path, names=("Rep1", "Rep2"),
                 treatments_of=lambda n: ("chr",) if n == "Rep1" else ("control",))
    summary, facet, _e, _m = p.combined_frames()
    rows = p.comparison_rows(summary, facet)
    assert rows and all(r["headline"] == "pooled" and r["p_model"] is None
                        for r in rows)
    text = p.stats_text(summary, facet)
    assert "cannot be told apart from the treatment" in text
    written = {os.path.basename(w) for w in p.build_combined_analysis()["written"]}
    assert "Proj_Summary_Facet_corrected.csv" not in written


def test_a_single_treatment_is_tested_with_the_experiment_as_a_factor(tmp_path):
    p = _project(tmp_path, levels=("chr",), treatments_of=lambda _n: ("chr",))
    summary, facet, _e, _m = p.combined_frames()
    rows = p.indifference_rows(summary, facet)
    pi = next(r for r in rows if r["metric"] == "FinalPI"
              and r["phase"] == _phases(p, facet)[1])
    assert pi["headline"] == "model" and pi["p_model"] is not None
    assert pi["significant"] == (pi["p_model"] < 0.05)
    assert "Model p (the headline)" in p.stats_text(summary, facet)


# ---- Valence: the Permutation Test follows the option --------------------------

def test_valence_shuffles_within_replicates_only_with_the_option_on(tmp_path):
    from labkit.report import model as m

    on = _project(tmp_path / "on", experiment_type="Valence")
    summary, facet, _e, _m = on.combined_frames()
    row = next(r for r in on.headline_results(summary, facet)["FinalPI"]["comparisons"]
               if r["phase"] == "Experiment")
    assert row["replicate_adjusted"] and row["p_mixed"] is not None
    text = on.stats_text(summary, facet)
    assert "labels shuffled within each replicate" in " ".join(text.split())
    assert "FinalPI, Experiment: Corrected for the experiment" in text
    model = on.build_report_model(include_ai_summary=False)
    assert "The experiments" in [b.title for b in model.blocks if isinstance(b, m.Table)]

    off = _project(tmp_path / "off", experiment_type="Valence", factor=False)
    summary, facet, _e, _m = off.combined_frames()
    row_off = next(r for r in off.headline_results(summary, facet)["FinalPI"]["comparisons"]
                   if r["phase"] == "Experiment")
    assert not row_off["replicate_adjusted"] and row_off["p_mixed"] is not None
    assert row_off["p_param"] != pytest.approx(row["p_param"])
    text = off.stats_text(summary, facet)
    assert "The Experiment factor is off" in " ".join(text.split())
    assert "The experiments (experiment_factor" not in text
    ## The figure's brackets follow the same headline.
    windows, label_of = off.window_labels(facet)
    df = pf.faceted_data_from_combined(
        facet, "FinalPI", [label_of[w] for w in windows],
        lambda v: label_of[off.parse_window(v)], off.experiment_type,
        off._design_global(), experiment_factor=off.experiment_factor)
    assert ("Experiment", row_off["a_treatment"], row_off["b_treatment"],
            row_off["p_perm"], False) in df.attrs["headline"]


def test_valence_replicates_that_are_the_treatment_are_pooled_not_untested(tmp_path):
    p = _project(tmp_path, experiment_type="Valence", names=("Rep1", "Rep2"),
                 treatments_of=lambda n: ("chr",) if n == "Rep1" else ("control",))
    summary, facet, _e, _m = p.combined_frames()
    rows = p.headline_results(summary, facet)["FinalPI"]["comparisons"]
    assert rows and not any(r["replicate_adjusted"] for r in rows)
    assert "cannot be told apart from the treatment" in p.stats_text(summary, facet)


def test_valence_single_treatment_flips_the_replicate_adjusted_t(tmp_path):
    from scipy import stats

    from pytrackinganalysis import permutation

    d = np.random.default_rng(1).normal(0.2, 0.3, 12)
    one = permutation.sign_flip_test(np.sort(d), strata=np.zeros(12))
    assert one["t"] == pytest.approx(stats.ttest_1samp(d, 0).statistic)

    def row(factor):
        p = _project(tmp_path / str(factor), experiment_type="Valence",
                     levels=("chr",), treatments_of=lambda _n: ("chr",),
                     factor=factor)
        summary, facet, _e, _m = p.combined_frames()
        return next(r for r in p.headline_results(summary, facet)["FinalPI"]["indifference"]
                    if r["phase"] == "Experiment")

    on, off = row(None), row(False)
    assert on["replicate_adjusted"] and not off["replicate_adjusted"]
    assert on["p"] == pytest.approx(off["p"])          # the pooled t-test beside it
    assert on["t"] == pytest.approx(off["t"])          # (its t, as reported)


# ---- DDrop: stratified while the option is on ---------------------------------

def _trials(experiment, shift=0.0, seed=0, treatments=("Slow", "Fast"), n=12):
    rng = np.random.default_rng(seed)
    rows = []
    for t in treatments:
        rate = (0.3 if t == "Fast" else 0.15) * np.exp(shift)
        for f in range(n):
            for trial in (1, 2):
                row = {"Fly": f"{t}{f}", "Treatment": t, "Trial": trial,
                       "StartedHigh": False, "Experiment": experiment}
                time = 0.0
                for h in (25, 50, 75, 90):
                    time += rng.exponential(1 / rate) / 2
                    row[f"SecTo{h}"] = min(time, 15.0)
                    row[f"Reached{h}"] = int(time < 15.0)
                rows.append(row)
    return pd.DataFrame(rows)


def test_ddrop_models_take_the_replicate_only_with_the_option_on():
    trials = pd.concat([_trials("R1", 0.0, 1), _trials("R2", 0.0, 2),
                        _trials("R3", 1.0, 3)], ignore_index=True)
    reached = da.reached_tests(trials, 90)
    assert reached["adjusted"] and 0 <= reached["p_experiment"] <= 1
    (latency,) = da.latency_tests(trials, 15.0, heights=(50,))
    assert latency["stratified"]
    off = da.reached_tests(trials, 90, block=False)
    assert not off["adjusted"] and np.isnan(off["p_experiment"])
    (latency,) = da.latency_tests(trials, 15.0, heights=(50,), block=False)
    assert not latency["stratified"]
    text = "\n".join(da.stats_lines(None, trials, 15.0, block=True))
    assert "Joint Wald test of the replicates' terms" in text

    confounded = pd.concat([_trials("R1", seed=1, treatments=("Slow",)),
                            _trials("R2", seed=2, treatments=("Fast",))],
                           ignore_index=True)
    (latency,) = da.latency_tests(confounded, 15.0, heights=(50,))
    assert not latency["stratified"]
    assert "cannot be told apart" in latency["experiment_note"]


# ---- Project design… ------------------------------------------------------------

@pytest.fixture
def qapp():
    from PyQt6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def test_project_design_has_the_tick_box_and_saves_it_outside_the_design(qapp, tmp_path):
    from pytrackinganalysis.apps.hub import ProjectInfoDialog

    _project(tmp_path, names=("Rep1", "Rep2"))
    dlg = ProjectInfoDialog(None, start_dir=str(tmp_path))
    assert dlg.experiment_box.text() == xf.LABEL
    assert dlg.experiment_box.isChecked()             # absent from the file: on
    dlg.experiment_box.setChecked(False)
    dlg._save()
    meta = yaml.safe_load((tmp_path / "project.yaml").read_text())
    assert meta[xf.OPTION] is False
    assert xf.OPTION not in meta["design"]["global"]
    assert prj.Project(str(tmp_path)).experiment_factor is False
    dlg.close()

    dlg = ProjectInfoDialog(None, start_dir=str(tmp_path))
    assert not dlg.experiment_box.isChecked()
    dlg.dir_edit.setText(str(tmp_path / "Brand new"))
    assert dlg.experiment_box.isChecked()             # a new Project's default
    dlg.close()
