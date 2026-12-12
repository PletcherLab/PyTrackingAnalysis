"""DDrop analyses beyond the per-metric tests (ADR-0023).

The same analyses serve one recording and a Project. They read two tables:

* *flies*: one row per fly (``_Summary.csv``), its trials averaged;
* *trials*: one row per tube per trial (``_Summary_PerTrial.csv``).

A Project's tables carry an ``Experiment`` column. A fly is then
``Experiment`` + ``Fly``, and the replicate stratifies the latency model and
adjusts the reached model — while the Project treats each experiment as a
factor (``experiment_factor:``, on by default) and the experiment can be told
apart from the treatment. *block* False leaves the replicate out of both.

What is here:

* **Every measure, every pair of treatments:** Welch's t, Cohen's d and a
  Benjamini–Hochberg q over the whole table (:func:`effects`).
* **Latencies as censored times:** a trial in which the fly never passed a
  height is censored at the end of the observation. The test is a Cox model
  whose standard errors are clustered by fly, so a fly dropped three times is
  not three flies; the log-rank test, which treats trials as independent, is
  reported beside it (:func:`latency_tests`).
* **Reaching the top:** a logistic GEE on each knock-down trial's
  ``Reached90``, clustered by fly (:func:`reached_tests`).
* **A Climbing Index:** the mean of a fly's signed z-scores over the lab's
  established readouts (:data:`COMPOSITE`), tested between treatments
  (:func:`climbing_index`).
* **How the measures hang together:** Spearman correlations and a PCA over
  :data:`STRUCTURE` (:func:`correlations`, :func:`pca`).
"""

from __future__ import annotations

import math
import re
import warnings

import numpy as np
import pandas as pd

from . import ddrop

#: The Climbing Index: (measure, sign). Height at 9 s and total upward
#: distance are the readouts the lab publishes; speed and latency to the top
#: complete them. A measure a recording does not have is left out.
COMPOSITE = (("AvgSpeed", 1), ("Sec9_mm", 1), ("TotalUpDist_mm", 1), ("SecTo90", -1))

#: Measures for the correlations and the PCA: one or two per aspect of the
#: climb, so no aspect outweighs the others by sheer number of columns.
STRUCTURE = ("AvgSpeed", "AvgTop10Speed", "TotalUpDist_mm", "MaxY_mm", "Sec3_mm",
             "Sec9_mm", "SecFirstSeen", "SecTo50", "SecTo90", "Reached90",
             "PercResting")

_CHECKPOINT = re.compile(r"^Sec[\d.]+_mm$")

#: Latency heights shown and tested, in percent of the tube.
LATENCY_HEIGHTS = ddrop.CLIMB_HEIGHTS


def measures(frame) -> list:
    """The DDrop measures in *frame*, in reading order: movement, height,
    the checkpoints, latencies, reached shares, activity."""
    head = ["AvgSpeed", "AvgTop10Speed", "TotalDistance", "TotalUpDist_mm",
            "TotalYDist_mm", "MaxY_mm"]
    checkpoints = [c for c in frame.columns if _CHECKPOINT.match(str(c))]
    checkpoints.sort(key=lambda c: float(c[3:-3]))
    tail = (["SecFirstSeen"] + [f"SecTo{h}" for h in LATENCY_HEIGHTS]
            + [f"Reached{h}" for h in LATENCY_HEIGHTS]
            + ["PercWalking", "PercMicro", "PercResting"])
    return [c for c in head + checkpoints + tail if c in frame.columns]


def treatments(frame) -> list:
    """The treatment levels with flies, in natural order."""
    from natsort import natsorted
    if frame is None or "Treatment" not in frame.columns:
        return []
    levels = frame["Treatment"].dropna().astype(str).str.strip()
    return natsorted(set(levels[levels != ""]))


def _assigned(frame):
    t = frame["Treatment"].fillna("").astype(str).str.strip()
    out = frame[t != ""].copy()
    out["Treatment"] = t[t != ""]
    return out


def _cluster(frame):
    """One id per fly; across replicates the replicate is part of it."""
    fly = frame["Fly"].astype(str)
    if "Experiment" in frame.columns:
        return frame["Experiment"].astype(str) + "|" + fly
    return fly


def _replicates(frame) -> int:
    return frame["Experiment"].nunique() if "Experiment" in frame.columns else 1


def _blocking(data, trials, block: bool) -> tuple[bool, str]:
    """Whether the replicate goes into a model of *data* (latency_data
    rows), and if not, while asked to, why not."""
    if not block or trials is None or _replicates(trials) < 2:
        return False, ""
    from labkit.project import experiment as xf
    reason = xf.why_not(data["Treatment"].astype(str), data["Stratum"].astype(str))
    return (not reason), reason


# ---------------------------------------------------------------------------
# Every measure, every pair of treatments
# ---------------------------------------------------------------------------

def effects(flies, columns=None) -> pd.DataFrame:
    """Welch's t, Cohen's d and a BH q for every measure and pair of
    treatments, one row each, most significant first."""
    from scipy.stats import ttest_ind
    from statsmodels.stats.multitest import multipletests

    out_columns = ["Measure", "A", "B", "n_A", "n_B", "Mean_A", "Mean_B",
                   "Diff", "CohenD", "p", "q"]
    flies = _assigned(flies)
    levels = treatments(flies)
    rows = []
    for measure in columns or measures(flies):
        values = pd.to_numeric(flies[measure], errors="coerce")
        for i, a in enumerate(levels):
            for b in levels[i + 1:]:
                x = values[flies["Treatment"] == a].dropna().to_numpy()
                y = values[flies["Treatment"] == b].dropna().to_numpy()
                if len(x) < 2 or len(y) < 2:
                    continue
                pooled = math.sqrt(((len(x) - 1) * x.var(ddof=1)
                                    + (len(y) - 1) * y.var(ddof=1))
                                   / (len(x) + len(y) - 2))
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore", RuntimeWarning)
                    p = float(ttest_ind(x, y, equal_var=False).pvalue)
                rows.append([measure, a, b, len(x), len(y), x.mean(), y.mean(),
                             y.mean() - x.mean(),
                             (y.mean() - x.mean()) / pooled if pooled > 0 else np.nan,
                             p, np.nan])
    table = pd.DataFrame(rows, columns=out_columns)
    tested = table["p"].notna()
    if tested.any():
        table.loc[tested, "q"] = multipletests(table.loc[tested, "p"],
                                               method="fdr_bh")[1]
    return table.sort_values("p", na_position="last").reset_index(drop=True)


# ---------------------------------------------------------------------------
# Latencies: censored times
# ---------------------------------------------------------------------------

def latency_data(trials, height, observation) -> pd.DataFrame:
    """One row per knock-down trial with a treatment: ``Time`` to pass
    *height*% of the tube, ``Event`` 1 when it did (0 censored at the end of
    the observation), ``Treatment``, ``Cluster`` (the fly) and ``Stratum``
    (the replicate)."""
    columns = ["Time", "Event", "Treatment", "Cluster", "Stratum"]
    if trials is None or f"SecTo{height}" not in trials.columns:
        return pd.DataFrame(columns=columns)
    trials = _assigned(trials)
    started = trials.get("StartedHigh", pd.Series(False, index=trials.index))
    started = started.map(lambda v: str(v).strip().lower() in ("true", "1", "1.0"))
    trials = trials[~started]
    time = pd.to_numeric(trials[f"SecTo{height}"], errors="coerce")
    reached = pd.to_numeric(trials.get(f"Reached{height}"), errors="coerce")
    keep = time.notna() & reached.notna()
    trials, time, reached = trials[keep], time[keep], reached[keep]
    return pd.DataFrame({
        "Time": np.minimum(time.to_numpy(float), float(observation)),
        "Event": (reached.to_numpy(float) > 0).astype(int),
        "Treatment": trials["Treatment"].to_numpy(),
        "Cluster": _cluster(trials).to_numpy(),
        "Stratum": (trials["Experiment"].astype(str).to_numpy()
                    if "Experiment" in trials.columns else np.zeros(len(trials))),
    }, columns=columns)


def _dummies(levels_of, levels):
    return np.column_stack([(levels_of == level).astype(float) for level in levels[1:]])


def _wald(params, cov):
    from scipy.stats import chi2
    params = np.atleast_1d(params)
    try:
        stat = float(params @ np.linalg.solve(np.atleast_2d(cov), params))
    except np.linalg.LinAlgError:
        return np.nan
    return float(chi2.sf(stat, len(params)))


def latency_tests(trials, observation, heights=LATENCY_HEIGHTS,
                  block: bool = True) -> list:
    """Per height: the Cox model (treatment against the first level, robust
    standard errors clustered by fly, stratified by replicate) and the
    log-rank test, as dicts. Without *block*, or where the replicate cannot
    be told apart from the treatment (said in ``experiment_note``), neither
    is stratified. A stratified model gives no test of the replicates: each
    has a baseline of its own."""
    from statsmodels.duration.hazard_regression import PHReg
    from statsmodels.duration.survfunc import survdiff

    out = []
    for height in heights:
        data = latency_data(trials, height, observation)
        levels = treatments(data)
        result = {"height": height, "levels": levels, "n_trials": len(data),
                  "n_flies": data["Cluster"].nunique(), "rows": [],
                  "p_cox": np.nan, "p_logrank": np.nan, "note": "",
                  "stratified": False, "experiment_note": ""}
        counts = data.groupby("Treatment")["Event"].agg(["sum", "count"])
        result["reached"] = {t: (int(counts.loc[t, "sum"]), int(counts.loc[t, "count"]))
                             for t in counts.index}
        if len(levels) < 2:
            result["note"] = "fewer than two treatments"
            out.append(result)
            continue
        if data["Event"].sum() == 0:
            result["note"] = "no trial reached this height"
            out.append(result)
            continue
        blocked, reason = _blocking(data, trials, block)
        result["stratified"], result["experiment_note"] = blocked, reason
        strata = data["Stratum"].to_numpy() if blocked else None
        exog = _dummies(data["Treatment"].to_numpy(), levels)
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                fit = PHReg(data["Time"].to_numpy(float), exog,
                            status=data["Event"].to_numpy(int), strata=strata,
                            ties="efron").fit(groups=data["Cluster"].to_numpy())
            params, bse = np.asarray(fit.params), np.asarray(fit.bse)
            pvalues = np.asarray(fit.pvalues)
            for i, level in enumerate(levels[1:]):
                result["rows"].append({
                    "level": level, "reference": levels[0],
                    "hr": math.exp(params[i]),
                    "lo": math.exp(params[i] - 1.96 * bse[i]),
                    "hi": math.exp(params[i] + 1.96 * bse[i]),
                    "p": float(pvalues[i])})
            result["p_cox"] = (float(pvalues[0]) if len(params) == 1
                               else _wald(params, fit.cov_params()))
        except Exception as err:  # noqa: BLE001 — reported, not raised
            result["note"] = f"Cox model failed: {err}"
        try:
            result["p_logrank"] = float(survdiff(
                data["Time"].to_numpy(float), data["Event"].to_numpy(int),
                data["Treatment"].to_numpy(), strata=strata)[1])
        except Exception:  # noqa: BLE001
            pass
        out.append(result)
    return out


# ---------------------------------------------------------------------------
# Reaching the top
# ---------------------------------------------------------------------------

def reached_tests(trials, height=90, block: bool = True) -> dict:
    """Whether a knock-down trial reached *height*% of the tube, by
    treatment: counts, and a logistic GEE clustered by fly (replicates as
    fixed effects in a Project, with *block*) giving each level's odds ratio
    against the first, and ``p_experiment``, the joint Wald test of the
    replicates' terms: whether the experiments differ. Where the replicate
    cannot be told apart from the treatment, ``experiment_note`` says so and
    the model leaves it out."""
    import statsmodels.api as sm

    data = latency_data(trials, height, observation=np.inf)
    levels = treatments(data)
    counts = data.groupby("Treatment")["Event"].agg(["sum", "count"])
    result = {"height": height, "levels": levels, "rows": [], "p": np.nan,
              "p_experiment": np.nan, "adjusted": False, "experiment_note": "",
              "note": "", "n_trials": len(data), "n_flies": data["Cluster"].nunique(),
              "reached": {t: (int(counts.loc[t, "sum"]), int(counts.loc[t, "count"]))
                          for t in counts.index}}
    if len(levels) < 2:
        result["note"] = "fewer than two treatments"
        return result
    shares = data.groupby("Treatment")["Event"].mean()
    if ((shares == 0) | (shares == 1)).any():
        result["note"] = ("not modelled: every knock-down trial of a treatment "
                          "reached the height, or none did")
        return result
    exog = [np.ones(len(data)), *_dummies(data["Treatment"].to_numpy(), levels).T]
    blocked, reason = _blocking(data, trials, block)
    result["adjusted"], result["experiment_note"] = blocked, reason
    if blocked:
        strata = sorted(set(data["Stratum"]))
        exog += [(data["Stratum"].to_numpy() == s).astype(float) for s in strata[1:]]
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            fit = sm.GEE(data["Event"].to_numpy(float), np.column_stack(exog),
                         groups=data["Cluster"].to_numpy(),
                         family=sm.families.Binomial(),
                         cov_struct=sm.cov_struct.Exchangeable()).fit()
        k = len(levels) - 1
        params, bse = np.asarray(fit.params)[1:1 + k], np.asarray(fit.bse)[1:1 + k]
        pvalues = np.asarray(fit.pvalues)[1:1 + k]
        for i, level in enumerate(levels[1:]):
            result["rows"].append({
                "level": level, "reference": levels[0],
                "or": math.exp(params[i]),
                "lo": math.exp(params[i] - 1.96 * bse[i]),
                "hi": math.exp(params[i] + 1.96 * bse[i]),
                "p": float(pvalues[i])})
        full_cov = np.asarray(fit.cov_params())
        cov = full_cov[1:1 + k, 1:1 + k]
        result["p"] = float(pvalues[0]) if k == 1 else _wald(params, cov)
        if blocked:
            rest = np.asarray(fit.params)[1 + k:]
            if len(rest):
                result["p_experiment"] = _wald(rest, full_cov[1 + k:, 1 + k:])
    except Exception as err:  # noqa: BLE001
        result["note"] = f"model failed: {err}"
    return result


# ---------------------------------------------------------------------------
# The Climbing Index
# ---------------------------------------------------------------------------

def climbing_index(flies) -> tuple:
    """``(index, components)``: each assigned fly's mean signed z-score over
    the :data:`COMPOSITE` measures it has (z over every assigned fly here),
    and the measures used. Positive = climbs better than the average fly."""
    flies = _assigned(flies)
    used = [(m, sign) for m, sign in COMPOSITE if m in flies.columns]
    if not used or len(flies) == 0:
        return pd.Series(dtype=float), []
    scores = []
    for measure, sign in used:
        v = pd.to_numeric(flies[measure], errors="coerce")
        sd = v.std(ddof=1)
        scores.append(sign * (v - v.mean()) / sd if sd and sd > 0 else v * np.nan)
    index = pd.concat(scores, axis=1).mean(axis=1, skipna=True)
    return index.rename("ClimbingIndex"), [m for m, _ in used]


def climbing_index_tests(flies) -> pd.DataFrame:
    """The Climbing Index compared between every pair of treatments."""
    index, _used = climbing_index(flies)
    if index.empty:
        return pd.DataFrame()
    frame = _assigned(flies).assign(ClimbingIndex=index)
    table = effects(frame, ["ClimbingIndex"])
    return table.drop(columns=["q"])


# ---------------------------------------------------------------------------
# Structure: correlations and PCA
# ---------------------------------------------------------------------------

def _structure_matrix(flies):
    flies = _assigned(flies)
    cols = [c for c in STRUCTURE if c in flies.columns]
    data = flies[cols].apply(pd.to_numeric, errors="coerce")
    data = data.loc[:, data.notna().sum() >= 3]
    data = data.loc[:, data.std(ddof=1) > 0]
    return flies, data


def correlations(flies) -> pd.DataFrame:
    """Spearman correlations between the :data:`STRUCTURE` measures, over
    the flies that have each pair."""
    _flies, data = _structure_matrix(flies)
    return data.corr(method="spearman")


def pca(flies) -> dict:
    """A PCA of the standardized :data:`STRUCTURE` measures over the flies
    with all of them: ``scores`` (PC1, PC2, Treatment), ``explained`` (share
    of variance per component), ``loadings`` (measure x component)."""
    assigned, data = _structure_matrix(flies)
    complete = data.dropna()
    ## A measure that varies over every fly may not over the flies that
    ## have them all: its z-score would be NaN and the SVD would fail.
    complete = complete.loc[:, complete.std(ddof=1) > 0]
    if complete.shape[0] < 3 or complete.shape[1] < 2:
        return {"scores": pd.DataFrame(), "explained": [], "loadings": pd.DataFrame(),
                "n": int(complete.shape[0])}
    z = (complete - complete.mean()) / complete.std(ddof=1)
    _u, s, vt = np.linalg.svd(z.to_numpy(), full_matrices=False)
    explained = (s ** 2) / (s ** 2).sum()
    scores = z.to_numpy() @ vt.T
    names = [f"PC{i + 1}" for i in range(len(s))]
    return {
        "scores": pd.DataFrame({"PC1": scores[:, 0], "PC2": scores[:, 1],
                                "Treatment": assigned.loc[complete.index, "Treatment"]},
                               index=complete.index),
        "explained": list(explained),
        "loadings": pd.DataFrame(vt.T, index=complete.columns, columns=names),
        "n": int(complete.shape[0]),
    }


# ---------------------------------------------------------------------------
# Figures (pure: they return the Figure)
# ---------------------------------------------------------------------------

def palette(levels) -> dict:
    """One colour per treatment, the same in every DDrop figure."""
    import seaborn as sns
    from natsort import natsorted
    ordered = natsorted({str(t) for t in levels})
    colours = sns.color_palette("tab10", n_colors=max(len(ordered), 1))
    return {t: colours[i % len(colours)] for i, t in enumerate(ordered)}


def metrics_figure(flies, metrics, title, ncols: int = 3):
    """One dot per fly for each of *metrics*, by treatment, with the mean;
    *ncols* panels to a row."""
    import matplotlib.pyplot as plt
    import seaborn as sns

    data = _assigned(flies)
    if len(data) == 0:
        raise ValueError("Nothing to plot: no fly has a treatment.")
    metrics = [m for m in metrics if m in data.columns]
    if not metrics:
        raise ValueError("Nothing to plot: none of the measures is in the summary.")
    colours = palette(data["Treatment"])
    order = list(colours)
    ncols = max(1, min(ncols, len(metrics)))
    nrows = -(-len(metrics) // ncols)
    fig, axes = plt.subplots(nrows, ncols, figsize=(3.4 * ncols, 3.6 * nrows),
                             squeeze=False)
    for ax in axes.flat[len(metrics):]:
        ax.set_visible(False)
    for ax, metric in zip(axes.flat, metrics):
        values = data[["Treatment", metric]].copy()
        values[metric] = pd.to_numeric(values[metric], errors="coerce")
        values = values.dropna()
        sns.stripplot(data=values, x="Treatment", y=metric, order=order,
                      hue="Treatment", palette=colours, jitter=True, size=4,
                      ax=ax, legend=False)
        means = values.groupby("Treatment")[metric].mean()
        for i, label in enumerate(order):
            if label in means:
                ax.hlines(means[label], i - 0.25, i + 0.25, color="black", lw=1.5)
        ax.set_title(ddrop.metric_label(metric), fontsize=9)
        ax.set_xlabel("")
        ax.set_ylabel(metric)
        ax.tick_params(axis="x", labelrotation=30, labelsize=7)
    pooled = ""
    if "Experiment" in data.columns and data["Experiment"].nunique() > 1:
        pooled = f", pooled from {data['Experiment'].nunique()} replicates"
    fig.suptitle(f"{title} — per fly (n = {len(data)}{pooled})", fontsize=10)
    fig.tight_layout()
    return fig


def fly_climb_figure(fly, trackers, observation=None):
    """One fly's climb: its height in the tube over each trial, one line per
    trial, with the latency heights as dashed lines (the QC Viewer's
    Removed flies, ADR-0026). *trackers* are the fly's DDrop trackers."""
    import matplotlib.pyplot as plt

    trackers = sorted(trackers, key=lambda t: int(t.trial))
    fig, ax = plt.subplots(figsize=(7, 4))
    tube_mm = None
    for tracker in trackers:
        seconds, height = tracker.height_trace()
        tube = tracker.tube_height_px * tracker.parameters.mm_per_pixel
        tube_mm = tube if tube_mm is None else max(tube_mm, tube)
        ax.plot(seconds, height, lw=1.2,
                label=f"trial {tracker.trial} ({tracker.tracking_region_id})")
    if tube_mm:
        for h in LATENCY_HEIGHTS:
            ax.axhline(tube_mm * h / 100, color="0.7", lw=0.7, ls="--", zorder=0)
            ax.text(1.0, tube_mm * h / 100, f" {h}%", transform=ax.get_yaxis_transform(),
                    va="center", fontsize=7, color="0.45")
        ax.set_ylim(0, tube_mm * 1.02)
    if observation:
        ax.set_xlim(0, float(observation))
    treatment = ""
    if trackers:
        try:
            treatment = str(trackers[0].get_treatment() or "").strip()
        except Exception:  # noqa: BLE001
            treatment = ""
    ax.set_xlabel("Seconds")
    ax.set_ylabel("Height in the tube (mm)")
    ax.set_title(f"Fly {fly}" + (f" — {treatment}" if treatment else "")
                 + f" ({len(trackers)} trial{'s' if len(trackers) != 1 else ''})")
    if trackers:
        ax.legend(fontsize=8, frameon=False, loc="lower right")
    fig.tight_layout()
    return fig


def latency_figure(trials, observation, title, tests=None):
    """For each climb height, the share of knock-down trials in which the fly
    had passed it, over time, by treatment: Kaplan–Meier curves, which equal
    the plain shares because trials are only censored at the end."""
    import matplotlib.pyplot as plt

    heights = list(LATENCY_HEIGHTS)
    first = latency_data(trials, heights[0], observation)
    if len(first) == 0:
        raise ValueError("Nothing to plot: no knock-down trial has a treatment.")
    colours = palette(first["Treatment"])
    by_height = {t["height"]: t for t in (tests or [])}
    fig, axes = plt.subplots(1, len(heights), figsize=(3.4 * len(heights), 3.6),
                             sharey=True, squeeze=False)
    grid = np.linspace(0, float(observation), 301)
    for ax, height in zip(axes[0], heights):
        data = latency_data(trials, height, observation)
        for level in colours:
            sub = data[data["Treatment"] == level]
            if len(sub) == 0:
                continue
            times = np.where(sub["Event"] == 1, sub["Time"], np.inf)
            share = [(times <= t).mean() for t in grid]
            ax.step(grid, share, where="post", color=colours[level], lw=1.8,
                    label=f"{level} ({int(sub['Event'].sum())}/{len(sub)})")
        test = by_height.get(height)
        p = "" if test is None or np.isnan(test.get("p_cox", np.nan)) \
            else f"  (Cox p = {test['p_cox']:.3g})"
        ax.set_title(f"Past {height}% of the tube{p}", fontsize=9)
        ax.set_xlabel("Seconds")
        ax.set_ylim(0, 1)
        ax.legend(fontsize=6, frameon=False, title="reached / trials",
                  title_fontsize=6, loc="lower right")
    axes[0][0].set_ylabel("Share of knock-down trials")
    fig.suptitle(f"{title} — latency to each height", fontsize=10)
    fig.tight_layout()
    return fig


def structure_figure(flies, title):
    """Spearman correlations between the measures, the flies on the first
    two principal components, and the Climbing Index by treatment."""
    import matplotlib.pyplot as plt
    import seaborn as sns

    corr = correlations(flies)
    result = pca(flies)
    index, used = climbing_index(flies)
    if corr.empty and result["scores"].empty and index.empty:
        raise ValueError("Nothing to plot: too few flies with measures.")
    assigned = _assigned(flies)
    colours = palette(assigned["Treatment"])
    fig, (a, b, c) = plt.subplots(1, 3, figsize=(15, 4.8),
                                  gridspec_kw={"width_ratios": [1.25, 1, 0.8]})
    if not corr.empty:
        sns.heatmap(corr, ax=a, cmap="RdBu_r", vmin=-1, vmax=1, square=True,
                    cbar_kws={"shrink": 0.7, "label": "Spearman ρ"},
                    xticklabels=True, yticklabels=True)
        a.tick_params(labelsize=7)
        a.set_title("Correlations between measures (per fly)", fontsize=9)
    scores = result["scores"]
    if not scores.empty:
        for level, colour in colours.items():
            sub = scores[scores["Treatment"] == level]
            b.scatter(sub["PC1"], sub["PC2"], s=14, color=colour, alpha=0.8,
                      label=level)
        ex = result["explained"]
        b.set_xlabel(f"PC1 ({ex[0]:.0%})")
        b.set_ylabel(f"PC2 ({ex[1]:.0%})")
        b.axhline(0, color="0.85", lw=0.6)
        b.axvline(0, color="0.85", lw=0.6)
        top = result["loadings"]["PC1"].abs().sort_values(ascending=False).index[:3]
        b.set_title(f"PCA, {result['n']} flies (PC1 led by {', '.join(top)})",
                    fontsize=9)
        b.legend(fontsize=7, frameon=False)
    if not index.empty:
        frame = assigned.assign(ClimbingIndex=index).dropna(subset=["ClimbingIndex"])
        order = list(colours)
        sns.stripplot(data=frame, x="Treatment", y="ClimbingIndex", order=order,
                      hue="Treatment", palette=colours, jitter=True, size=4, ax=c,
                      legend=False)
        means = frame.groupby("Treatment")["ClimbingIndex"].mean()
        for i, level in enumerate(order):
            if level in means:
                c.hlines(means[level], i - 0.25, i + 0.25, color="black", lw=1.5)
        c.axhline(0, color="0.8", lw=0.6, ls="--")
        c.set_xlabel("")
        c.tick_params(axis="x", labelrotation=30, labelsize=7)
        c.set_title("Climbing Index", fontsize=9)
        c.set_ylabel("mean signed z-score")
    fig.suptitle(f"{title} — how the measures hang together", fontsize=10)
    fig.tight_layout()
    return fig


# ---------------------------------------------------------------------------
# Text for _Stats.txt
# ---------------------------------------------------------------------------

def _p(value) -> str:
    return "—" if value is None or (isinstance(value, float) and np.isnan(value)) \
        else f"{value:.4g}"


def stats_lines(flies, trials, observation, block: bool = True) -> list:
    """The DDrop analyses as lines for ``_Stats.txt``. Each analysis is
    its own section: one that fails says so and the others still run.
    *block*: the Project treats each experiment as a factor."""
    bar = "=" * 72
    project = flies is not None and "Experiment" in flies.columns \
        and flies["Experiment"].nunique() > 1
    lines = ["", bar, "DDrop analyses (exploratory, ADR-0023)", bar, ""]

    def latencies():
        out = ["Latency to each height: censored times. A trial in which the fly "
               "never", "passed the height is censored at the end of the observation; "
               "trials it", "started high in are left out. Cox p: treatment vs. the "
               "first level, standard", "errors clustered by fly"
               + (", stratified by replicate." if project and block
                  else "; replicates pooled (the experiment is not treated "
                       "as a factor)." if project else "."),
               "Log-rank p treats every trial as independent.", ""]
        for test in latency_tests(trials, observation, block=block):
            counts = ", ".join(f"{t} {r}/{n}" for t, (r, n) in test["reached"].items())
            out.append(f"  {test['height']}%: reached {counts} — Cox p = "
                       f"{_p(test['p_cox'])}, log-rank p = {_p(test['p_logrank'])}"
                       + (f" ({test['note']})" if test["note"] else ""))
            if test.get("experiment_note"):
                out.append(f"      not stratified: {test['experiment_note']}.")
            for row in test["rows"]:
                out.append(f"      {row['level']} vs {row['reference']}: hazard ratio "
                           f"{row['hr']:.3g} [{row['lo']:.3g}, {row['hi']:.3g}], "
                           f"p = {_p(row['p'])}")
        return out

    def reaching():
        reached = reached_tests(trials, block=block)
        counts = ", ".join(f"{t} {r}/{n}" for t, (r, n) in reached["reached"].items())
        out = [f"Reaching {reached['height']}% (knock-down trials): {counts}",
               "  Logistic GEE clustered by fly"
               + (" with replicates as fixed effects" if reached["adjusted"] else "")
               + f": p = {_p(reached['p'])}"
               + (f" ({reached['note']})" if reached["note"] else "")]
        if reached["adjusted"]:
            out.append(f"  The experiments differ? Joint Wald test of the "
                       f"replicates' terms: p = {_p(reached['p_experiment'])}.")
        elif reached["experiment_note"]:
            out.append(f"  Replicates pooled: {reached['experiment_note']}.")
        for row in reached["rows"]:
            out.append(f"      {row['level']} vs {row['reference']}: odds ratio "
                       f"{row['or']:.3g} [{row['lo']:.3g}, {row['hi']:.3g}], "
                       f"p = {_p(row['p'])}")
        return out

    def index():
        _index, used = climbing_index(flies)
        out = ["Climbing Index: each fly's mean signed z-score over "
               + ", ".join(used) + " (latencies negated)."]
        for _, r in climbing_index_tests(flies).iterrows():
            out.append(f"  {r['A']} (n={r['n_A']}, mean={r['Mean_A']:+.3f}) vs "
                       f"{r['B']} (n={r['n_B']}, mean={r['Mean_B']:+.3f}): d = "
                       f"{r['CohenD']:+.2f}, Welch p = {_p(r['p'])}")
        return out

    def every_pair():
        out = ["Every measure, every pair of treatments (per fly"
               + (", pooled across replicates" if project else "")
               + "): Welch p, Cohen's d,",
               "q = Benjamini-Hochberg over the whole table.", ""]
        header = (f"  {'Measure':<16} {'A':<14} {'B':<14} {'mean A':>9} {'mean B':>9} "
                  f"{'d':>6} {'p':>9} {'q':>9}")
        out += [header, "  " + "-" * (len(header) - 2)]
        for _, r in effects(flies).iterrows():
            out.append(f"  {r['Measure']:<16} {str(r['A'])[:14]:<14} {str(r['B'])[:14]:<14} "
                       f"{r['Mean_A']:>9.3g} {r['Mean_B']:>9.3g} {r['CohenD']:>+6.2f} "
                       f"{_p(r['p']):>9} {_p(r['q']):>9}")
        return out

    def structure():
        result = pca(flies)
        if not result["explained"]:
            return [f"PCA: too few flies ({result['n']}) with every structure measure."]
        ex = ", ".join(f"PC{i + 1} {v:.0%}" for i, v in enumerate(result["explained"][:3]))
        load = result["loadings"]["PC1"].sort_values(key=abs, ascending=False)
        return [f"PCA over {result['n']} flies with every structure measure: {ex}.",
                "  PC1 loadings: " + ", ".join(f"{m} {v:+.2f}" for m, v in load.items())]

    for name, section in (("latency", latencies), ("reaching the top", reaching),
                          ("Climbing Index", index), ("effects", every_pair),
                          ("PCA", structure)):
        try:
            lines += section()
        except Exception as err:  # noqa: BLE001 — one analysis, not all of them
            lines.append(f"The {name} analysis could not be run: {err}")
        lines.append("")
    return lines
