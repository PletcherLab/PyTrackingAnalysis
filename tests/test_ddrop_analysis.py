"""The DDrop analyses (ADR-0023): effects with BH q, latency survival models
clustered by fly, reaching the top, the Climbing Index, and the structure of
the measures, on made-up flies whose answers are known."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from pytrackinganalysis import ddrop_analysis as da

OBS = 15.0


def _flies(n=20, shift=1.0, seed=1):
    """Two treatments of *n* flies; Fast climbs *shift* SDs better."""
    rng = np.random.default_rng(seed)
    rows = []
    for treatment, d in (("Slow", 0.0), ("Fast", shift)):
        for i in range(n):
            speed = 10 + 2 * (rng.normal() + d)
            rows.append({
                "Fly": f"{treatment}{i}", "Treatment": treatment,
                "AvgSpeed": speed, "AvgTop10Speed": speed * 2,
                "TotalUpDist_mm": speed * 5 + rng.normal(),
                "MaxY_mm": 40 + speed + rng.normal(), "Sec9_mm": 20 + speed,
                "SecTo90": max(0.5, 12 - speed / 2 + rng.normal()),
                "SecFirstSeen": abs(rng.normal()), "PercResting": rng.uniform(),
            })
    return pd.DataFrame(rows)


def _trials(n_flies=15, drops=2, fast_rate=0.6, slow_rate=0.2, seed=2,
            experiment=None):
    """Knock-down trials; each fly dropped *drops* times. Fast passes each
    height sooner. Times past the observation are censored there."""
    rng = np.random.default_rng(seed)
    rows = []
    for treatment, rate in (("Slow", slow_rate), ("Fast", fast_rate)):
        for f in range(n_flies):
            for trial in range(1, drops + 1):
                row = {"Fly": f"{treatment}{f}", "Treatment": treatment,
                       "Trial": trial, "StartedHigh": False}
                t = 0.0
                for h in (25, 50, 75, 90):
                    t += rng.exponential(1 / rate) / 2
                    row[f"SecTo{h}"] = min(t, OBS)
                    row[f"Reached{h}"] = int(t < OBS)
                if experiment is not None:
                    row["Experiment"] = experiment
                rows.append(row)
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Every measure, every pair of treatments
# ---------------------------------------------------------------------------

def test_effects_find_the_measure_that_differs():
    table = da.effects(_flies(shift=1.5))
    top = table.iloc[0]
    assert top["Measure"] in ("AvgSpeed", "AvgTop10Speed", "Sec9_mm", "TotalUpDist_mm")
    assert top["q"] < 0.05
    row = table.set_index("Measure").loc["AvgSpeed"]
    assert (row["A"], row["B"]) == ("Fast", "Slow")     # natural order
    assert row["CohenD"] < 0                            # Slow - Fast
    assert row["Diff"] == pytest.approx(row["Mean_B"] - row["Mean_A"])
    noise = table.set_index("Measure").loc["SecFirstSeen"]
    assert noise["q"] >= noise["p"]


def test_bh_q_is_monotone_in_p():
    table = da.effects(_flies()).dropna(subset=["p"])
    assert table["p"].is_monotonic_increasing
    assert table["q"].is_monotonic_increasing
    assert (table["q"] >= table["p"] - 1e-12).all()


def test_unassigned_flies_and_single_flies_are_not_compared():
    flies = _flies(n=5)
    flies.loc[0, "Treatment"] = ""
    flies = pd.concat([flies, pd.DataFrame([{"Fly": "x", "Treatment": "Lonely",
                                             "AvgSpeed": 3.0}])], ignore_index=True)
    table = da.effects(flies, ["AvgSpeed"])
    assert set(table["A"]) | set(table["B"]) == {"Fast", "Slow"}
    assert table.loc[0, "n_A"] + table.loc[0, "n_B"] == 9


# ---------------------------------------------------------------------------
# Latencies
# ---------------------------------------------------------------------------

def test_started_high_trials_are_left_out_of_latencies():
    trials = _trials(n_flies=3, drops=2)
    trials.loc[0, "StartedHigh"] = True
    data = da.latency_data(trials, 25, OBS)
    assert len(data) == len(trials) - 1
    ## Its fly stays, with the trial it was knocked down in.
    assert set(data["Cluster"]) == set(trials["Fly"])


def test_cox_finds_faster_climbers_and_clusters_by_fly():
    trials = _trials()
    tests = da.latency_tests(trials, OBS, heights=(50,))
    (result,) = tests
    assert result["levels"] == ["Fast", "Slow"]
    assert result["n_flies"] == 30 and result["n_trials"] == 60
    (row,) = result["rows"]
    assert row["reference"] == "Fast" and row["level"] == "Slow"
    assert row["hr"] < 1 and row["lo"] < row["hr"] < row["hi"]
    assert result["p_cox"] < 0.05 and result["p_logrank"] < 0.05


def test_no_trial_reaching_a_height_is_a_note():
    trials = _trials(n_flies=4, drops=1)
    trials["Reached90"] = 0
    trials["SecTo90"] = OBS
    (result,) = da.latency_tests(trials, OBS, heights=(90,))
    assert result["note"] == "no trial reached this height"
    assert np.isnan(result["p_cox"])


def test_replicates_are_strata():
    trials = pd.concat([_trials(experiment="R1", seed=3),
                        _trials(experiment="R2", seed=4)], ignore_index=True)
    data = da.latency_data(trials, 50, OBS)
    ## A fly is a fly of its replicate: Slow0 of R1 is not Slow0 of R2.
    assert data["Cluster"].nunique() == 60
    (result,) = da.latency_tests(trials, OBS, heights=(50,))
    assert result["p_cox"] < 0.05


def test_reached_is_modelled_only_when_shares_vary():
    trials = _trials(fast_rate=0.5, slow_rate=0.15)
    result = da.reached_tests(trials, 90)
    shares = {t: r / n for t, (r, n) in result["reached"].items()}
    if 0 < min(shares.values()) and max(shares.values()) < 1:
        assert result["rows"] and result["rows"][0]["or"] > 0
    all_reach = trials.assign(Reached90=1)
    assert "not modelled" in da.reached_tests(all_reach, 90)["note"]


# ---------------------------------------------------------------------------
# The Climbing Index and the structure
# ---------------------------------------------------------------------------

def test_climbing_index_is_signed_and_centred():
    flies = _flies(shift=1.5)
    index, used = da.climbing_index(flies)
    assert used == ["AvgSpeed", "Sec9_mm", "TotalUpDist_mm", "SecTo90"]
    assert index.mean() == pytest.approx(0, abs=1e-9)
    by = index.groupby(flies["Treatment"]).mean()
    assert by["Fast"] > 0 > by["Slow"]
    table = da.climbing_index_tests(flies)
    assert table.loc[0, "p"] < 0.05 and "q" not in table.columns


def test_climbing_index_uses_what_there_is():
    flies = _flies().drop(columns=["Sec9_mm", "SecTo90"])
    _index, used = da.climbing_index(flies)
    assert used == ["AvgSpeed", "TotalUpDist_mm"]


def test_correlations_and_pca():
    flies = _flies()
    corr = da.correlations(flies)
    assert corr.loc["AvgSpeed", "AvgTop10Speed"] == pytest.approx(1.0)
    assert "Fly" not in corr.columns
    result = da.pca(flies)
    assert result["n"] == 40
    assert sum(result["explained"]) == pytest.approx(1.0)
    assert result["explained"][0] >= result["explained"][1]
    assert list(result["scores"].columns) == ["PC1", "PC2", "Treatment"]


def test_too_few_flies_give_no_pca():
    assert da.pca(_flies(n=1))["scores"].empty


def test_stats_lines_name_every_analysis():
    text = "\n".join(da.stats_lines(_flies(), _trials(), OBS))
    assert "DDrop analyses (exploratory" in text
    for words in ("Cox", "log-rank", "Climbing Index", "Benjamini"):
        assert words in text, words
