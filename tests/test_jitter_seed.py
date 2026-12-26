"""A Publication Figure drawn twice is the same figure: its jittered points do
not move.

plotnine reads ``random_state=0`` as "no seed", so a figure seeded with 0 moved
its points sideways each time it was drawn (the Lab Hub's
``docs/REVIEW_FIXES_PLAN.md``, REV-track). The test builds a figure twice, with
draws from numpy's own generator in between, and compares where its points are.
"""

from __future__ import annotations

from copy import deepcopy

import numpy as np
import pandas as pd
import pytest
from plotnine.positions.position_jitter import position_jitter

from pytrackinganalysis import pubfigures as pf


def _tidy() -> pd.DataFrame:
    """What ``faceted_data`` gives: eight flies of two treatments, two phases."""
    rows = [{"Treatment": treatment, "Phase": phase, "Value": base + fly * 0.05,
             "Experiment": f"rep{fly % 2 + 1}"}
            for phase in ("Acclimation", "Experiment")
            for treatment, base in (("chr", -0.4), ("control", 0.3))
            for fly in range(4)]
    df = pd.DataFrame(rows)
    df["Phase"] = pd.Categorical(df["Phase"], ["Acclimation", "Experiment"], ordered=True)
    return df


def _points(figure) -> pd.DataFrame:
    """The x and y of the figure's jittered layer, as it is drawn."""
    plot = deepcopy(figure)
    plot._build()
    [layer] = [one for one in plot.layers if isinstance(one.position, position_jitter)]
    return layer.data[["x", "y"]].astype(float).reset_index(drop=True)


@pytest.mark.parametrize("marked", [False, True], ids=["", "experiments marked"])
@pytest.mark.parametrize("stroke", [0.0, 0.8], ids=["plain", "outlined"])
@pytest.mark.parametrize("geom", ["dots", "box+dots"])
def test_a_figure_is_the_same_twice(geom, stroke, marked):
    df = _tidy()
    spec = pf.default_spec("faceted_pi")
    spec.mark_experiments = marked
    figure = pf.build_ggplot(df, spec, pf.PlotStyle(geom=geom, point_stroke=stroke))

    first = _points(figure)
    np.random.random(17)
    second = _points(figure)
    pd.testing.assert_frame_equal(first, second, check_exact=True)

    ## Each point is at its measured value, beside its own treatment, and still
    ## jittered: the points of a treatment are not stacked on its centre.
    place = df["Treatment"].map({"chr": 1, "control": 2})
    assert (sorted(zip(first["x"].round().astype(int), first["y"]))
            == sorted(zip(place, df["Value"])))
    assert (first["x"] != first["x"].round()).all()
