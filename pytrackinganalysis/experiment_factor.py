"""The Experiment as a factor, when a Project pools its replicates.

The Lab Hub's ``docs/PROJECT_REPLICATES_PLAN.md`` (okayed by Scott on
2026-12-11), on pyLabKit's :mod:`labkit.project.experiment`. One option for
each Project, ``experiment_factor:`` at the top of its ``project.yaml``, on by
default and never part of the design its replicates must match (ADR-0005
amendment, 2026-12). With it on:

* every pooled statistic has the replicate (the ``Experiment`` column) in its
  model as a fixed effect, without a treatment-by-experiment interaction. A
  Valence Permutation Test already did (ADR-0017); every other type's headline
  becomes the same replicate-adjusted Welch t on a t distribution, the
  **Model p** (:func:`model_pairs`, :func:`model_vs_null`), with the pooled
  Welch/Tukey p (:func:`pooled_pairs`) and the mixed model beside it;
* each *measure*, one metric in one phase, gets a joint test of whether the
  experiments differ, the Experiment row of ``Value ~ treatment + Experiment``,
  and a test of the treatment's effect differing between them, reported only
  as a warning (:func:`assess`);
* when the experiments differ at p < 0.05, the figures move each value to the
  average experiment before pooling (:func:`correct_tidy`), and a corrected
  table of those values is written beside the one as measured
  (:func:`correct_frame`);
* when the experiment cannot be told apart from the treatment, the measure is
  analysed without it, and the output says why.

With it off, every statistic pools the flies as before this option existed.
A Project of one experiment has no factor at all, and is not changed.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass

import numpy as np
import pandas as pd

from labkit.project import experiment as xf

#: The Experiment factor as the model's formula names it.
TERM = "C(Experiment)"
#: The phase of a Project without phases (``Project._metric_frames``).
WHOLE = "Whole recording"


def measure_name(metric: str, phase: str) -> str:
    """How a report names one measure: the metric, and its phase when there
    are phases."""
    return str(metric) if str(phase) == WHOLE else f"{metric}, {phase}"


@dataclass(frozen=True)
class Assessment:
    """What a Project says of its experiments for one metric in one phase."""

    metric: str
    phase: str
    verdict: xf.Verdict
    #: The Experiment factor is in this measure's headline model: the option
    #: is on and it can be estimated.
    blocked: bool = False
    #: How each value moves to the average experiment, when the experiments
    #: differ; None when the values are pooled as measured.
    correction: xf.Correction | None = None


# ---------------------------------------------------------------------------
# The experiment test, the interaction and the correction
# ---------------------------------------------------------------------------

def _ols(formula: str, data: pd.DataFrame):
    import warnings

    import statsmodels.formula.api as smf
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return smf.ols(formula, data).fit()


def _fits(data: pd.DataFrame):
    """The additive model ``Value ~ treatment + Experiment`` (``Value ~
    Experiment`` with one treatment) and the p of the treatment-by-experiment
    interaction, from comparing it with the full model (None when the data
    leave no interaction to test)."""
    frame = pd.DataFrame({"Value": data["Value"].to_numpy(dtype=float),
                          "Treatment": data["Treatment"].astype(str).to_numpy(),
                          "Experiment": data["Experiment"].astype(str).to_numpy()})
    if frame["Treatment"].nunique() < 2:
        return _ols(f"Value ~ {TERM}", frame), None
    additive = _ols(f"Value ~ C(Treatment) + {TERM}", frame)
    interaction_p = None
    try:
        full = _ols(f"Value ~ C(Treatment) * {TERM}", frame)
        if full.df_resid > 0 and additive.df_resid - full.df_resid > 0.5:
            import warnings
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                p = float(full.compare_f_test(additive)[1])
            interaction_p = p if np.isfinite(p) else None
    except Exception:  # noqa: BLE001 — a warning that cannot be computed is not given
        interaction_p = None
    return additive, interaction_p


def assess(data: pd.DataFrame, metric: str, phase: str, on: bool) -> Assessment:
    """The verdict on the experiments for *metric* in *phase*.

    *data* holds the flies with a treatment and a value: ``Treatment``,
    ``Experiment`` and ``Value``. The test is the joint Wald F of the
    Experiment terms in ``Value ~ treatment + Experiment`` (the ANOVA row,
    the treatment being each fly's whole cell); when it is below
    :data:`labkit.project.experiment.ALPHA`, the correction moves each value
    by its experiment's estimated effect less the average one."""
    name = measure_name(metric, phase)
    if not on:
        return Assessment(metric, phase, xf.Verdict.off(name))
    if data is None or not len(data):
        return Assessment(metric, phase, xf.Verdict(name))
    reason = xf.why_not(data["Treatment"].astype(str), data["Experiment"].astype(str))
    if reason:
        return Assessment(metric, phase, xf.Verdict(name, why_not=reason))
    try:
        additive, interaction_p = _fits(data)
        p = xf.joint_test(additive, TERM)
    except Exception:  # noqa: BLE001 — no test: pooled as measured, said so
        return Assessment(metric, phase, xf.Verdict(name), blocked=True)
    verdict = xf.Verdict(name, p, interaction_p=interaction_p)
    correction = None
    if verdict.differ:
        levels = sorted(set(data["Experiment"].astype(str)))
        try:
            correction = xf.Correction.from_effects(
                xf.effects_from_params(dict(additive.params), TERM, levels))
        except (ValueError, KeyError):
            correction = None
    return Assessment(metric, phase, verdict, blocked=True, correction=correction)


def _phases(tidy: pd.DataFrame) -> list:
    if isinstance(tidy["Phase"].dtype, pd.CategoricalDtype):
        return list(tidy["Phase"].cat.categories)
    return list(dict.fromkeys(tidy["Phase"]))


def assigned(frame: pd.DataFrame) -> pd.DataFrame:
    """The rows of a tidy frame a statistic uses: a treatment and a value."""
    treatment = frame["Treatment"].fillna("").astype(str).str.strip()
    value = pd.to_numeric(frame["Value"], errors="coerce")
    keep = (treatment != "") & value.notna()
    return frame.assign(Treatment=treatment, Value=value)[keep]


#: Assessments already made, keyed by the data's content: Stats.txt, the
#: report, the figures and the corrected tables ask for the same ones.
_CACHE: dict = {}
_CACHE_LIMIT = 512


def assess_tidy(tidy: pd.DataFrame, metric: str, on: bool) -> dict:
    """``{phase: Assessment}`` for every phase of a tidy ``Treatment / Phase
    / Value / Experiment`` frame (:func:`comparisons.tidy_frame`). Empty when
    the frame holds fewer than two experiments: a Project of one experiment
    has no factor."""
    if tidy is None or not len(tidy) or "Experiment" not in tidy.columns:
        return {}
    if tidy["Experiment"].nunique() < 2:
        return {}
    cols = [c for c in ("Treatment", "Phase", "Value", "Experiment") if c in tidy.columns]
    frame = tidy[cols].astype({"Phase": str, "Experiment": str})
    key = (metric, bool(on), tuple(map(str, _phases(tidy))), len(frame),
           int(pd.util.hash_pandas_object(frame, index=False).sum()))
    if key not in _CACHE:
        if len(_CACHE) >= _CACHE_LIMIT:
            _CACHE.pop(next(iter(_CACHE)))
        out = {}
        for phase in _phases(tidy):
            data = assigned(tidy[tidy["Phase"] == phase])
            out[str(phase)] = assess(data, metric, str(phase), on)
        _CACHE[key] = out
    return _CACHE[key]


def pooled_phases(assessments: dict) -> frozenset:
    """The phases whose statistics leave the experiment out of the model."""
    return frozenset(phase for phase, a in assessments.items() if not a.blocked)


def correct_tidy(tidy: pd.DataFrame, assessments: dict) -> pd.DataFrame:
    """*tidy* with each value of a corrected phase moved to the average
    experiment; every other value as measured."""
    corrections = {phase: a.correction for phase, a in assessments.items()
                   if a.correction is not None}
    if not corrections:
        return tidy
    out = tidy.copy()
    values = pd.to_numeric(out["Value"], errors="coerce").to_numpy(dtype=float).copy()
    phases = out["Phase"].astype(str).to_numpy()
    experiments = out["Experiment"].astype(str).to_numpy()
    for i, (phase, experiment) in enumerate(zip(phases, experiments)):
        correction = corrections.get(phase)
        if correction is None or not np.isfinite(values[i]):
            continue
        try:
            values[i] = correction.apply(values[i], experiment)
        except KeyError:            # a fly the model did not see: no treatment
            continue
    out["Value"] = values
    return out


def correct_frame(frame: pd.DataFrame, assessments: list, phase_of) -> pd.DataFrame:
    """A copy of a Combined Analysis table (``<project>_Summary.csv`` or
    ``_Summary_Facet.csv``) with each corrected measure's column moved to the
    average experiment in the rows of its phase. *phase_of* maps a row to its
    phase label (a Series aligned with *frame*). Every other cell as
    measured; rows without a treatment stay as measured, as the model never
    saw them."""
    out = frame.copy()
    phase = phase_of.astype(str)
    treatment = frame["Treatment"].fillna("").astype(str).str.strip() \
        if "Treatment" in frame.columns else pd.Series("", index=frame.index)
    experiment = frame["Experiment"].astype(str)
    for a in assessments:
        if a.correction is None or a.metric not in out.columns:
            continue
        rows = (phase == a.phase) & (treatment != "")
        values = pd.to_numeric(out[a.metric], errors="coerce")
        moved = [a.correction.apply(v, e) if np.isfinite(v) and e in a.correction.shifts
                 else v for v, e in zip(values[rows], experiment[rows])]
        out[a.metric] = values
        out.loc[rows, a.metric] = moved
    return out


def verdict_table(assessments: list) -> pd.DataFrame:
    """One row per measure: :meth:`labkit.project.experiment.Verdict.row`,
    with the metric and phase first and how far each experiment was moved."""
    rows = []
    for a in assessments:
        row = {"metric": a.metric, "phase": a.phase, **a.verdict.row()}
        row.pop("measure", None)
        if a.correction is not None:
            row["shifts"] = "; ".join(f"{e}: {a.correction.amount(e):+.4g}"
                                      for e in a.correction.shifts)
        else:
            row["shifts"] = ""
        rows.append(row)
    return pd.DataFrame(rows, columns=["metric", "phase", "experiment_factor",
                                       "experiment_p", "corrected", "interaction_p",
                                       "note", "shifts"])


def verdict_texts(assessments: dict) -> dict:
    """``{phase: (caption, warning)}``: what a figure says of each phase."""
    return {phase: (a.verdict.caption(), a.verdict.warning())
            for phase, a in assessments.items()}


def caption(texts: dict, phases=None) -> str:
    """The sentence a pooled figure carries, from :func:`verdict_texts`
    (or ``{phase: Assessment}``): one verdict when every shown phase says the
    same, else one per phase, named; then any warning."""
    texts = {p: ((t.verdict.caption(), t.verdict.warning())
                 if isinstance(t, Assessment) else tuple(t))
             for p, t in (texts or {}).items()}
    shown = [p for p in (phases or texts) if p in texts]
    if not shown:
        return ""
    captions = [texts[p][0] for p in shown]
    named = len(set(captions)) > 1 and len(shown) > 1
    if named:
        sentence = " ".join(f"{p}: {c}" for p, c in zip(shown, captions))
    else:
        sentence = captions[0]
    warned = [p for p in shown if texts[p][1]]
    if warned:
        sentence += " " + " ".join(
            (f"{p}: " if len(shown) > 1 else "") + texts[p][1] for p in warned)
    return sentence


# ---------------------------------------------------------------------------
# The tests: pooled (as before), and with the experiment as a fixed effect
# ---------------------------------------------------------------------------

def test_groups(data: pd.DataFrame) -> dict:
    """``{treatment: values}`` of the treatments with at least two flies,
    in the order they appear."""
    return {t: g["Value"].to_numpy(dtype=float)
            for t, g in data.groupby("Treatment", sort=False) if len(g) >= 2}


def pooled_pairs(groups: dict) -> list[tuple]:
    """``(a, b, mean(b) − mean(a), p)`` per pair, every fly pooled: Welch's
    t-test for two treatments, Tukey HSD for more (the Combined Analysis's
    pooled policy, matching the figures as measured)."""
    if len(groups) < 2:
        return []
    from scipy import stats as sstats
    if len(groups) == 2:
        (na, va), (nb, vb) = groups.items()
        _s, p = sstats.ttest_ind(va, vb, equal_var=False)
        return [(na, nb, float(np.mean(vb) - np.mean(va)), float(p))]
    from statsmodels.stats.multicomp import pairwise_tukeyhsd
    endog = np.concatenate(list(groups.values()))
    labels = np.concatenate([[t] * len(v) for t, v in groups.items()])
    res = pairwise_tukeyhsd(endog=endog, groups=labels, alpha=0.05)
    return [(str(a), str(b), float(d), float(p))
            for (a, b), d, p in zip(itertools.combinations(res.groupsunique, 2),
                                    res.meandiffs, res.pvalues)]


def model_pairs(data: pd.DataFrame, treatments) -> dict:
    """``{(a, b): p}`` for every pair of *treatments*: each pair's contrast in
    ``Value ~ Experiment + treatment`` (the experiment a fixed effect) over a
    heteroscedasticity-robust HC2 standard error, on a t distribution with
    Satterthwaite df, Holm-adjusted for three or more treatments — the
    Valence Project's Model p (ADR-0017), here the headline. None for a pair
    the model cannot estimate."""
    from . import permutation

    treatments = list(treatments)
    sub = data[data["Treatment"].isin(treatments)]
    sub = sub.sort_values(["Experiment", "Treatment", "Value"], kind="mergesort")
    code = {t: i for i, t in enumerate(treatments)}
    pairs = list(itertools.combinations(range(len(treatments)), 2))
    p = permutation.parametric_family(
        sub["Value"].to_numpy(dtype=float), sub["Treatment"].map(code).to_numpy(),
        sub["Experiment"].astype(str).to_numpy(), pairs, [0] * len(pairs))
    out = {}
    for (i, j), value in zip(pairs, p):
        value = None if value is None or not np.isfinite(value) else float(value)
        out[(treatments[i], treatments[j])] = value
        out[(treatments[j], treatments[i])] = value
    return out


def model_vs_null(data: pd.DataFrame, null: float) -> float | None:
    """p that the average experiment's mean differs from *null*: the
    intercept of ``Value − null ~ Experiment`` (sum-coded, so the intercept is
    the mean of the experiments' means) over an HC2 standard error, on a t
    distribution with Satterthwaite df — the single-treatment counterpart of
    :func:`model_pairs`, and the one-sample t-test with one experiment."""
    from scipy import stats as sstats

    cells = []
    for _e, g in data.groupby(data["Experiment"].astype(str), sort=True):
        v = g["Value"].to_numpy(dtype=float) - float(null)
        cells.append((len(v), float(v.mean()),
                      float(v.var(ddof=1)) / len(v) if len(v) > 1 else 0.0))
    if not cells:
        return None
    k = len(cells)
    estimate = sum(m for _n, m, _v in cells) / k
    variance = sum(v for _n, _m, v in cells) / k ** 2
    if not variance > 0:
        return None
    den = sum((v / k ** 2) ** 2 / (n - 1) for n, _m, v in cells if n > 1)
    df = variance ** 2 / den if den > 0 else np.inf
    t = estimate / np.sqrt(variance)
    p = float(2 * sstats.t.sf(abs(t), df))
    return p if np.isfinite(p) else None


def headline_brackets(tidy: pd.DataFrame, metric: str, assessments: dict) -> list[tuple]:
    """``(phase, a, b, p, one_sided)`` per headline result of a type without
    the Permutation Test, for the figure brackets to look up (``b`` None for
    a test against indifference): the Model p where the experiment is in the
    model, the pooled p where it is not — the same numbers as Stats.txt."""
    from . import indifference

    rows: list[tuple] = []
    for phase, a in assessments.items():
        data = assigned(tidy[tidy["Phase"].astype(str) == phase])
        if not len(data):
            continue
        levels = data["Treatment"].nunique()
        if levels == 1:
            null = indifference.null_for(metric)
            if null is None:
                continue
            treatment = str(data["Treatment"].iloc[0])
            if a.blocked:
                p = model_vs_null(data, null)
            else:
                result = indifference.one_sample(data["Value"], metric)
                p = None if result is None else result["p"]
            if p is not None:
                rows.append((phase, treatment, None, float(p), False))
            continue
        groups = test_groups(data)
        if len(groups) < 2:
            continue
        try:
            pooled = pooled_pairs(groups)
        except Exception:  # noqa: BLE001
            continue
        model = model_pairs(data, list(groups)) if a.blocked else {}
        for ta, tb, _diff, p in pooled:
            if a.blocked:
                p = model.get((ta, tb))
            if p is not None and np.isfinite(p):
                rows.append((phase, ta, tb, float(p), False))
    return rows
