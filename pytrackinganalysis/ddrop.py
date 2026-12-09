"""DDrop: the climbing measures, trial files and per-fly averaging (ADR-0022).

A DDrop recording drops a chamber of tubes, one fly per tube, and films the
flies climbing for a few seconds. Each drop is a **Trial** and is written as
its own ``<name>_Data_<N>.csv``, N being the trial number; one workbook holds
the tubes' ROIs. A **Fly** may be dropped in several consecutive trials (the
design names it with the same fly id), and the fly is the unit every result
counts: its trials are averaged.

Heights are measured up from the bottom of the tube's ROI, as a fraction of
the ROI's height (the climb heights) or in mm. Only frames tracked with
``High`` quality give positions: DTrack holds a lost fly at its last position,
which is not a measurement.

Rules that differ from the lab's earlier R implementation, on purpose:

* A climb height a fly never reached within the observation counts as the
  whole observation (``SecTo<h>``) with ``Reached<h>`` 0, so a fly's average
  is over all its trials and stays in order (``SecTo25 <= SecTo50 <= ...``).
  R averaged only the trials that reached each height.
* A fly first seen above the lowest climb height was not knocked down:
  ``StartedHigh`` is set and its latencies are left out (NA).
* A checkpoint past the end of the trial's recording is NA rather than a
  repeat of the last value.
"""

from __future__ import annotations

import math
import os
import re
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

#: Climb heights, in percent of the tube's height. Each gives ``SecTo<h>`` and
#: ``Reached<h>``; the lowest also decides ``StartedHigh``.
CLIMB_HEIGHTS = (25, 50, 75, 90)

#: The defaults of the lab's R implementation (``ParametersClass.DDrop``).
DEFAULT_OBSERVATION_SECONDS = 15.0
DEFAULT_CHECKPOINT_SECONDS = 3.0

#: A trial whose recording ends more than this before the observation window
#: does is reported, and its later checkpoints are NA.
SHORT_RECORDING_TOLERANCE_S = 0.5

#: One trial file: ``<name>_Data_<N>.csv``.
TRIAL_FILE_RE = re.compile(r"^(?P<prefix>.+)_Data_(?P<trial>\d+)\.csv$", re.IGNORECASE)

#: The location multipliers of every DDrop tube (ADR-0025). The tubes stand
#: upright: DTrack's Y grows down the image and a climb goes up it, so Y is
#: flipped and X is not. Fixed by the type, never set in a config.
X_LOCATION_MULTIPLIER = 1
Y_LOCATION_MULTIPLIER = -1


#: The primary metric (Metric Tier, ADR-0016): AvgSpeed separated the
#: treatments most clearly in the lab's example analysis (with TotalDistance,
#: which it nearly duplicates). Every other tested measure is secondary.
PRIMARY_METRICS = ["AvgSpeed"]

#: The config key naming the measures tested between treatments and plotted
#: fly by fly (``global.tested_measures``), ticked in the Hub's Analyze panel.
#: Absent, the focal measures are (:func:`default_tested`).
TESTED_KEY = "tested_measures"

#: The focal measures (Scott, 2026-12-08), tested and plotted unless the
#: config says otherwise, with the climb at the last checkpoint (``Sec15_mm``
#: at the default 15 s).
FOCAL_MEASURES = ["AvgSpeed", "TotalUpDist_mm", "SecFirstSeen", "SecTo90"]

#: Every measure that can be tested, by aspect of the climb, in reading
#: order. ``"<checkpoints>"`` stands for the recording's ``Sec<t>_mm``.
CHECKPOINTS = "<checkpoints>"
MEASURE_GROUPS = (
    ("Speed", ["AvgSpeed", "AvgTop10Speed"]),
    ("Distance", ["TotalDistance", "TotalUpDist_mm", "TotalYDist_mm", "MaxY_mm"]),
    ("Climb by", [CHECKPOINTS]),
    ("Latency", ["SecFirstSeen"] + [f"SecTo{h}" for h in CLIMB_HEIGHTS]),
    ("Reached", [f"Reached{h}" for h in CLIMB_HEIGHTS]),
    ("Activity", ["PercWalking", "PercMicro", "PercResting"]),
)

#: Reader-facing names of the DDrop measures, for plots, the stats file and
#: the Hub's tooltips. Checkpoints, latencies and reached shares are named
#: by :func:`metric_label`.
METRIC_LABELS = {
    "AvgSpeed": "mean speed (mm/s)",
    "AvgTop10Speed": "mean of the fastest 10% of frames (mm/s)",
    "TotalDistance": "total distance moved (mm)",
    "TotalUpDist_mm": "total distance climbed (mm)",
    "TotalYDist_mm": "total vertical distance, up and down (mm)",
    "MaxY_mm": "highest climb (mm)",
    "SecFirstSeen": "seconds until first seen",
    "PercWalking": "share of time walking",
    "PercMicro": "share of time in small movements",
    "PercResting": "share of time resting",
}

#: The Hub's checkbox labels, short so the whole list fits a narrow panel;
#: the group title says what they measure, the tooltip names the column.
SHORT_LABELS = {
    "AvgSpeed": "Mean", "AvgTop10Speed": "Top 10%",
    "TotalDistance": "Total", "TotalUpDist_mm": "Up", "TotalYDist_mm": "Vertical",
    "MaxY_mm": "Highest", "SecFirstSeen": "Seen",
    "PercWalking": "Walk", "PercMicro": "Micro", "PercResting": "Rest",
}

_CHECKPOINT_RE = re.compile(r"^Sec(\d+(?:\.\d+)?)_mm$")
_HEIGHT_RE = re.compile(r"^(SecTo|Reached)(\d+)$")


def checkpoint_names(checkpoint_seconds=DEFAULT_CHECKPOINT_SECONDS,
                     observation_seconds=DEFAULT_OBSERVATION_SECONDS) -> list:
    """``Sec<t>_mm`` for every checkpoint of the observation."""
    return [f"Sec{_fmt(s)}_mm" for s in checkpoints(checkpoint_seconds,
                                                     observation_seconds)]


def measure_groups(checkpoint_seconds=DEFAULT_CHECKPOINT_SECONDS,
                   observation_seconds=DEFAULT_OBSERVATION_SECONDS) -> list:
    """:data:`MEASURE_GROUPS` with the checkpoints of these settings."""
    marks = checkpoint_names(checkpoint_seconds, observation_seconds)
    return [(title, [n for name in names
                     for n in (marks if name == CHECKPOINTS else [name])])
            for title, names in MEASURE_GROUPS]


def measure_names(checkpoint_seconds=DEFAULT_CHECKPOINT_SECONDS,
                  observation_seconds=DEFAULT_OBSERVATION_SECONDS) -> list:
    """Every measure that can be tested, in reading order."""
    return [name for _title, names in measure_groups(checkpoint_seconds,
                                                     observation_seconds)
            for name in names]


def in_reading_order(names) -> list:
    """*names* in :data:`MEASURE_GROUPS` order, checkpoints by time; a name
    that is not a DDrop measure keeps its place after them."""
    def rank(name):
        name = str(name)
        mark = _CHECKPOINT_RE.match(name)
        for i, (_title, group) in enumerate(MEASURE_GROUPS):
            if mark and CHECKPOINTS in group:
                return (i, group.index(CHECKPOINTS), float(mark.group(1)))
            if name in group:
                return (i, group.index(name), 0.0)
        return (len(MEASURE_GROUPS), 0, 0.0)
    return sorted(dict.fromkeys(str(n) for n in names), key=rank)


def default_tested(checkpoint_seconds=DEFAULT_CHECKPOINT_SECONDS,
                   observation_seconds=DEFAULT_OBSERVATION_SECONDS) -> list:
    """The focal measures and the climb at the last checkpoint."""
    marks = checkpoint_names(checkpoint_seconds, observation_seconds)
    return in_reading_order(FOCAL_MEASURES + marks[-1:])


def tested_measures(stated, checkpoint_seconds=DEFAULT_CHECKPOINT_SECONDS,
                    observation_seconds=DEFAULT_OBSERVATION_SECONDS) -> list:
    """The measures tested: *stated* (a config's ``tested_measures``) in
    reading order, or the default when it states none. An empty list tests
    nothing."""
    if stated is None:
        return default_tested(checkpoint_seconds, observation_seconds)
    if isinstance(stated, str):
        stated = [stated]
    return in_reading_order(str(n).strip() for n in stated if str(n).strip())


def config_tested(global_cfg) -> list:
    """The measures a config's ``global:`` tests."""
    g = global_cfg if isinstance(global_cfg, dict) else {}

    def number(key, default):
        value = g.get(key, default)
        return value if isinstance(value, (int, float)) \
            and not isinstance(value, bool) else default
    return tested_measures(g.get(TESTED_KEY),
                           number("checkpoint_seconds", DEFAULT_CHECKPOINT_SECONDS),
                           number("observation_seconds", DEFAULT_OBSERVATION_SECONDS))


def parameters_tested(parameters) -> list:
    """The measures an experiment's Parameters test."""
    return tested_measures(
        getattr(parameters, "tested_measures", None),
        getattr(parameters, "checkpoint_seconds", DEFAULT_CHECKPOINT_SECONDS),
        getattr(parameters, "observation_seconds", DEFAULT_OBSERVATION_SECONDS))


def tiers(tested) -> tuple:
    """``(primary, secondary)`` of the measures *tested*."""
    tested = list(tested)
    return ([m for m in tested if m in PRIMARY_METRICS],
            [m for m in tested if m not in PRIMARY_METRICS])


def tested_problems(global_cfg) -> list:
    """What is wrong with a config's ``tested_measures``, as warnings: the
    analysis still runs, testing the measures the recording has."""
    g = global_cfg if isinstance(global_cfg, dict) else {}
    stated = g.get(TESTED_KEY)
    if stated is None:
        return []
    if not isinstance(stated, (list, str)):
        return [f"{TESTED_KEY} should be a list of measure names; "
                "tick them in the Hub's Analyze panel."]
    known = set(measure_names(g.get("checkpoint_seconds", DEFAULT_CHECKPOINT_SECONDS),
                              g.get("observation_seconds", DEFAULT_OBSERVATION_SECONDS)))
    unknown = [n for n in config_tested(g) if n not in known]
    if unknown:
        return [f"{TESTED_KEY} names {', '.join(unknown)}, which a DDrop "
                "summary with these settings does not have, so "
                f"{'it is' if len(unknown) == 1 else 'they are'} not tested."]
    return []


def metric_label(name) -> str:
    """The reader-facing name of the DDrop measure *name*."""
    name = str(name)
    mark = _CHECKPOINT_RE.match(name)
    if mark:
        return f"climb by {mark.group(1)} s (mm)"
    height = _HEIGHT_RE.match(name)
    if height:
        kind, h = height.groups()
        return (f"seconds to {h}% of the tube" if kind == "SecTo"
                else f"share of knock-down trials reaching {h}% of the tube")
    return METRIC_LABELS.get(name, name)


def short_label(name) -> str:
    """The Hub checkbox's label for *name*: :data:`SHORT_LABELS`, ``15 s``
    for a checkpoint, ``90%`` for a latency or a reached share."""
    name = str(name)
    mark = _CHECKPOINT_RE.match(name)
    if mark:
        return f"{mark.group(1)} s"
    height = _HEIGHT_RE.match(name)
    if height:
        return f"{height.group(2)}%"
    return SHORT_LABELS.get(name, name)


class NothingObserved(ValueError):
    """A tube has no frames inside the observation window."""


# ---------------------------------------------------------------------------
# Trial files
# ---------------------------------------------------------------------------

@dataclass
class TrialFiles:
    """The trial files of one recording, in trial order, and what is odd
    about their numbering or names."""
    files: dict = field(default_factory=dict)
    notes: list = field(default_factory=list)

    @property
    def trials(self) -> list:
        return list(self.files)


def _spans(numbers) -> str:
    """``[1, 2, 3, 5]`` as ``1–3, 5``."""
    numbers = sorted(numbers)
    parts, start = [], None
    for i, n in enumerate(numbers):
        if start is None:
            start = n
        if i + 1 == len(numbers) or numbers[i + 1] != n + 1:
            parts.append(str(start) if start == n else f"{start}–{n}")
            start = None
    return ", ".join(parts)


def fly_trials(trackers) -> dict:
    """The flies of a recording's DDrop trackers (``{name: tracker}``):
    ``{fly: {"treatment": str, "trials": [(trial, tube, tracker name)]}}``,
    flies in natural order and each fly's trials in order. A tube the design
    leaves unassigned is a fly of its own (:func:`default_fly`)."""
    from natsort import natsorted

    out: dict = {}
    for name, tracker in trackers.items():
        fly = str(getattr(tracker, "fly", "") or "")
        if not fly:
            continue
        entry = out.setdefault(fly, {"treatment": "", "trials": []})
        try:
            treatment = str(tracker.get_treatment() or "").strip()
        except Exception:  # noqa: BLE001 - a tracker without a design
            treatment = ""
        if treatment and not entry["treatment"]:
            entry["treatment"] = treatment
        entry["trials"].append((int(tracker.trial),
                                str(tracker.tracking_region_id), str(name)))
    for entry in out.values():
        entry["trials"].sort()
    return {fly: out[fly] for fly in natsorted(out)}


def trials_text(trials) -> str:
    """A fly's ``(trial, tube, ...)`` as ``T0 in 1–2; T5 in 4``."""
    from natsort import natsorted

    by_tube: dict = {}
    for trial, tube, *_rest in trials:
        by_tube.setdefault(str(tube), []).append(int(trial))
    ordered = sorted(by_tube.items(), key=lambda item: min(item[1]))
    return "; ".join(f"{tube} in {_spans(numbers)}" for tube, numbers in ordered) \
        if ordered else ""


def find_trial_files(directory) -> TrialFiles:
    """Every ``<name>_Data_<N>.csv`` in *directory*, keyed by trial N.

    The files need not share the workbook's name, nor one another's. Two files
    claiming one trial number are refused: the design maps trials by number.
    Numbers that do not run 1, 2, 3, ... are reported, never refused.
    """
    directory = str(directory)
    by_trial: dict = {}
    prefixes = set()
    for name in sorted(os.listdir(directory)):
        if name.startswith(("~$", ".")):
            continue
        match = TRIAL_FILE_RE.match(name)
        if not match or not os.path.isfile(os.path.join(directory, name)):
            continue
        trial = int(match.group("trial"))
        if trial in by_trial:
            raise ValueError(
                f"Two files are trial {trial} in {directory}: "
                f"{os.path.basename(by_trial[trial])} and {name}. The design maps "
                "trials by the number after _Data_, so each trial needs one file: "
                "rename or move one of them.")
        by_trial[trial] = os.path.join(directory, name)
        prefixes.add(match.group("prefix"))
    if not by_trial:
        raise FileNotFoundError(
            f"No trial files (<name>_Data_<N>.csv) in {directory}.")
    trials = sorted(by_trial)
    notes = []
    if trials != list(range(1, len(trials) + 1)):
        missing = sorted(set(range(1, max(trials) + 1)) - set(trials))
        detail = f"; missing {_spans(missing)}" if missing else ""
        notes.append(
            f"Trial numbers do not run 1, 2, 3, ...: found {_spans(trials)}"
            f"{detail}. Trials are mapped to the design by these numbers, so "
            "check no trial file was lost or renamed.")
    if len(prefixes) > 1:
        notes.append(
            f"The trial files carry {len(prefixes)} different names "
            f"({', '.join(sorted(prefixes))}); they are read as one recording.")
    return TrialFiles({t: by_trial[t] for t in trials}, notes)


def read_trial_file(path) -> pd.DataFrame:
    """One trial's DTrack export, with the column names DTrack writes today.

    Older exports call the tracking region ``Name`` and the counting region
    ``Region``; the lab's R code renamed them the same way.
    """
    raw = pd.read_csv(path, keep_default_na=False, na_values=["NaN"])
    if "TrackingRegion" not in raw.columns and "Name" in raw.columns:
        raw = raw.rename(columns={"Name": "TrackingRegion", "Region": "CountingRegion"})
    return raw


# ---------------------------------------------------------------------------
# The design: trial -> tube -> treatment and fly
# ---------------------------------------------------------------------------

TRIALS_KEY = "trials"
_ENTRY_KEYS = ("experimental_factors", "fly")


def default_fly(trial, region) -> str:
    """The fly id a tube gets when the design names none: a fly of its own,
    dropped once."""
    return f"trial{int(trial)}-{region}"


def _trial_number(key):
    """*key* as a trial number, or None when it is not one."""
    if isinstance(key, bool):
        return None
    if isinstance(key, int):
        return key
    try:
        return int(str(key).strip())
    except ValueError:
        return None


def read_trials(config) -> dict:
    """``{(trial, region): {"treatment": str | None, "fly": str | None}}`` from
    *config*'s ``trials:`` section, leniently: whatever cannot be read is
    skipped (:func:`trial_problems` reports it)."""
    section = config.get(TRIALS_KEY) if isinstance(config, dict) else None
    out: dict = {}
    if not isinstance(section, dict):
        return out
    for key, tubes in section.items():
        trial = _trial_number(key)
        if trial is None or not isinstance(tubes, dict):
            continue
        for region, entry in tubes.items():
            if not isinstance(entry, dict):
                continue
            factors = entry.get("experimental_factors")
            fly = entry.get("fly")
            out[(trial, str(region))] = {
                "treatment": None if factors is None else str(factors),
                "fly": None if fly is None or isinstance(fly, (bool, list, dict))
                else str(fly),
            }
    return out


def assignment(trials: dict, trial, region) -> tuple:
    """``(treatment, fly)`` of the tube *region* in *trial*, from its
    ``trials:`` entry: blank and a fly of its own where the entry names
    neither (ADR-0025)."""
    entry = trials.get((int(trial), str(region))) or {}
    return str(entry.get("treatment") or "").strip(), str(entry.get("fly")
                                                         or default_fly(trial, region))


def flies_by_treatment(assigned) -> dict:
    """``{treatment: number of flies}`` from *assigned*, ``(fly, treatment)``
    pairs (one per tube-trial), a blank treatment as ``(unassigned)``; in
    the order the treatments first come."""
    flies: dict = {}
    for fly, treatment in assigned:
        flies.setdefault(str(treatment).strip() or "(unassigned)", set()).add(str(fly))
    return {treatment: len(names) for treatment, names in flies.items()}


def config_flies_by_treatment(config) -> dict:
    """:func:`flies_by_treatment` of the tube-trials *config*'s ``trials:``
    names."""
    trials = read_trials(config)
    return flies_by_treatment(
        assignment(trials, trial, region)[::-1] for trial, region in sorted(trials))


def region_problems(config) -> list:
    """What a DDrop config says in ``tracking_regions`` that a DDrop
    analysis does not read, in words (ADR-0025): its tubes come from the
    trial files and each one's fly and treatment from ``trials:``."""
    regions = config.get("tracking_regions") if isinstance(config, dict) else None
    if not isinstance(regions, dict):
        return []
    problems = []
    treated = [str(name) for name, body in regions.items()
               if isinstance(body, dict) and str(body.get("experimental_factors") or "").strip()]
    if treated:
        problems.append(
            "tracking_regions gives " + ", ".join(treated[:6])
            + (" ..." if len(treated) > 6 else "") + " a treatment, but a DDrop "
            "experiment's tubes hold different flies in each trial: give each "
            "tube its treatment trial by trial in trials: (the Config Editor's "
            "Trials tab) and leave tracking_regions empty.")
    fixed = {"x_location_multiplier": X_LOCATION_MULTIPLIER,
             "y_location_multiplier": Y_LOCATION_MULTIPLIER}
    flipped = [str(name) for name, body in regions.items() if isinstance(body, dict)
               and any(axis in body and body[axis] != value for axis, value in fixed.items())]
    if flipped:
        problems.append(
            "tracking_regions sets location multipliers for " + ", ".join(flipped[:6])
            + (" ..." if len(flipped) > 6 else "") + ", but a DDrop tube's are fixed "
            f"(x {X_LOCATION_MULTIPLIER}, y {Y_LOCATION_MULTIPLIER}): remove them.")
    return problems


def trial_problems(config) -> list:
    """What is wrong with *config*'s ``trials:`` section, in words."""
    section = config.get(TRIALS_KEY) if isinstance(config, dict) else None
    if section is None:
        return []
    if not isinstance(section, dict):
        return ["'trials:' must map each trial number to its tubes."]
    problems = []
    for key, tubes in section.items():
        trial = _trial_number(key)
        if trial is None or trial < 0:
            problems.append(f"trials: '{key}' is not a trial number (the N of _Data_<N>.csv).")
            continue
        if not isinstance(tubes, dict):
            problems.append(f"trials.{key} must map each tube to its "
                            "experimental_factors and fly.")
            continue
        for region, entry in tubes.items():
            where = f"trials.{key}.{region}"
            if not isinstance(entry, dict):
                problems.append(f"{where} must be a mapping with experimental_factors "
                                "and/or fly.")
                continue
            unknown = [k for k in entry if k not in _ENTRY_KEYS]
            if unknown:
                problems.append(f"{where}: unknown key(s) {', '.join(map(str, unknown))}; "
                                "a tube takes experimental_factors and fly.")
            fly = entry.get("fly")
            if "fly" in entry and (fly is None or isinstance(fly, (bool, list, dict))
                                   or str(fly).strip() == ""):
                problems.append(f"{where}.fly must be a fly id (a number or a name).")
    if problems:
        return problems

    ## One fly, one treatment, one tube per trial: its trials are averaged.
    trials = read_trials(config)
    seen: dict = {}
    for (trial, region) in sorted(trials):
        entry = trials[(trial, region)]
        if not entry.get("fly"):
            continue
        treatment, fly = assignment(trials, trial, region)
        for other_trial, other_region, other_treatment in seen.get(fly, []):
            if other_trial == trial:
                problems.append(
                    f"fly {fly} is in two tubes of trial {trial} "
                    f"({other_region} and {region}); a fly id names one fly.")
            elif other_treatment != treatment:
                problems.append(
                    f"fly {fly} is '{other_treatment}' in trial {other_trial} but "
                    f"'{treatment}' in trial {trial}; a fly's trials are averaged, "
                    "so it keeps one treatment.")
        seen.setdefault(fly, []).append((trial, region, treatment))
    return problems


# ---------------------------------------------------------------------------
# The measures of one tube in one trial
# ---------------------------------------------------------------------------

def climb_columns(checkpoint_seconds=DEFAULT_CHECKPOINT_SECONDS,
                  observation_seconds=DEFAULT_OBSERVATION_SECONDS) -> list:
    """The DDrop measure columns, in summary order."""
    return (["ObsSeconds", "SecFirstSeen", "FirstSeenY_mm", "StartedHigh"]
            + [f"SecTo{h}" for h in CLIMB_HEIGHTS]
            + [f"Reached{h}" for h in CLIMB_HEIGHTS]
            + ["MaxY_mm"]
            + [f"Sec{_fmt(s)}_mm" for s in checkpoints(checkpoint_seconds,
                                                       observation_seconds)]
            + ["TotalYDist_mm", "TotalUpDist_mm", "AvgTop10Speed"])


def _fmt(value) -> str:
    return str(int(value)) if float(value) == int(value) else f"{value:g}"


def checkpoints(checkpoint_seconds, observation_seconds) -> list:
    """Every *checkpoint_seconds* up to and including the observation."""
    step = float(checkpoint_seconds)
    end = float(observation_seconds)
    if step <= 0:
        return []
    n = int(math.floor(end / step + 1e-9))
    return [step * i for i in range(1, n + 1)]


def trial_measures(seconds, height_px, high_quality, tube_height_px, mm_per_pixel,
                   speeds=None, observation_seconds=DEFAULT_OBSERVATION_SECONDS,
                   checkpoint_seconds=DEFAULT_CHECKPOINT_SECONDS,
                   recording_seconds=None) -> dict:
    """The climbing measures of one fly in one trial.

    *seconds* since the trial's recording began, *height_px* up from the
    bottom of the tube's ROI and *high_quality* are parallel, in frame order;
    only high-quality frames inside ``[0, observation_seconds)`` give
    positions. *speeds* (mm/s, per frame) gives ``AvgTop10Speed``.
    *recording_seconds* is when the trial's recording ended: checkpoints after
    it are NA.
    """
    seconds = np.asarray(seconds, dtype=float)
    height = np.asarray(height_px, dtype=float)
    good = np.asarray(high_quality, dtype=bool) & (seconds < observation_seconds)
    ts, hs = seconds[good], height[good]
    tube = float(tube_height_px)
    mm = float(mm_per_pixel)
    marks = checkpoints(checkpoint_seconds, observation_seconds)
    end = observation_seconds if recording_seconds is None else float(recording_seconds)

    out = {column: np.nan for column in climb_columns(checkpoint_seconds,
                                                     observation_seconds)}
    out["StartedHigh"] = pd.NA
    if speeds is not None:
        s = np.asarray(speeds, dtype=float)
        s = s[(seconds < observation_seconds) & ~np.isnan(s)]
        if len(s):
            k = max(1, int(math.ceil(0.1 * len(s))))
            out["AvgTop10Speed"] = float(np.sort(s)[-k:].mean())
    if len(ts) == 0:
        return out

    start = max(hs[0], 0.0)
    out["ObsSeconds"] = float(ts[-1] - ts[0])
    out["SecFirstSeen"] = float(ts[0])
    out["FirstSeenY_mm"] = start * mm
    started_high = bool(start > tube * CLIMB_HEIGHTS[0] / 100)
    out["StartedHigh"] = started_high
    for h in CLIMB_HEIGHTS:
        if started_high:
            out[f"SecTo{h}"] = np.nan
            out[f"Reached{h}"] = np.nan
            continue
        above = np.flatnonzero(hs > tube * h / 100)
        out[f"SecTo{h}"] = float(ts[above[0]]) if len(above) else float(observation_seconds)
        out[f"Reached{h}"] = 1.0 if len(above) else 0.0
    out["MaxY_mm"] = float(hs.max() - start) * mm
    for mark in marks:
        column = f"Sec{_fmt(mark)}_mm"
        if mark > end + SHORT_RECORDING_TOLERANCE_S:
            out[column] = np.nan
            continue
        within = hs[ts < mark]
        ## Not yet seen: the fly has not climbed (as in the R implementation).
        out[column] = float(within.max() - start) * mm if len(within) else 0.0
    steps = np.diff(hs) * mm
    out["TotalYDist_mm"] = float(np.abs(steps).sum())
    out["TotalUpDist_mm"] = float(steps[steps > 0].sum())
    return out


# ---------------------------------------------------------------------------
# One row per fly
# ---------------------------------------------------------------------------

#: Columns that identify a trial row, or mean nothing averaged over trials.
_NOT_AVERAGED = ("Treatment", "Fly", "Trial", "Name", "TrackingRegion", "ObjectID",
                 "StartedHigh", "StartMinutes", "EndMinutes")


def fly_name(fly) -> str:
    """The ``Name`` of a fly's summary row."""
    return f"Fly_{fly}"


def fly_rows(trial_rows: pd.DataFrame) -> pd.DataFrame:
    """Collapse one row per trial into one row per fly.

    Every measure is the mean over the fly's trials; a latency or a reached
    fraction is over the trials it was knocked down in (a trial with
    ``StartedHigh`` has them NA). ``NTrials`` counts the fly's trials and
    ``NTrialsStartedHigh`` those it started high in.
    """
    columns = ["Treatment", "Fly", "Name", "TrackingRegion", "NTrials",
               "NTrialsStartedHigh"]
    if len(trial_rows) == 0 or "Fly" not in trial_rows.columns:
        return pd.DataFrame(columns=columns)
    from natsort import natsorted

    flies = trial_rows["Fly"].astype(str)
    measures = [c for c in trial_rows.columns if c not in _NOT_AVERAGED]
    numeric = trial_rows[measures].apply(pd.to_numeric, errors="coerce")
    means = numeric.groupby(flies, sort=False).mean()
    started = trial_rows.get("StartedHigh", pd.Series(False, index=trial_rows.index))
    started = started.map(lambda v: bool(v) if not pd.isna(v) else False)

    def _joined(values):
        unique = list(dict.fromkeys(str(v) for v in values))
        return ", ".join(unique)

    grouped = trial_rows.groupby(flies, sort=False)
    identity = pd.DataFrame({
        "Treatment": grouped["Treatment"].agg(_joined) if "Treatment" in trial_rows
        else "",
        "Fly": means.index,
        "Name": [fly_name(f) for f in means.index],
        "TrackingRegion": grouped["TrackingRegion"].agg(_joined),
        "NTrials": grouped.size(),
        "NTrialsStartedHigh": started.groupby(flies, sort=False).sum().astype(int),
    }, index=means.index)
    out = pd.concat([identity, means], axis=1)
    order = natsorted(out.index, key=str)
    return out.loc[order].reset_index(drop=True)
