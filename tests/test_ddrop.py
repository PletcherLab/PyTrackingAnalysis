"""The DDrop Experiment (ADR-0022, ADR-0025): trial files, the per-trial
design, the climbing measures and the per-fly averaging, end to end over a
synthetic recording written to disk.

The recording has three tubes (400 px tall at 0.1 mm per pixel: 40 mm) and
three trial files, numbered 1, 2 and 4 (so the numbering is reported). The
design gives every tube of every trial its treatment:

* T_0 (Ctrl)    — climbs steadily in every trial: fly A in trials 1 and 2.
* T_1 (Treated) — stalls at 75% of the tube: fly B in trials 1 and 2.
* T_2 (Treated) — climbs, except in trial 2, where it starts above 25%.

Trial 4 lasts only 10 s, so its later checkpoints are NA.
"""

from __future__ import annotations

import re

from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

from pytrackinganalysis import Experiment as ExperimentMod
from pytrackinganalysis import config_validation, ddrop
from pytrackinganalysis import experiment_types as et
from pytrackinganalysis.Parameters import TrackingType

TUBE_PX = 400
MM_PER_PX = 0.1


# ---------------------------------------------------------------------------
# The climbing measures of one trial
# ---------------------------------------------------------------------------

def _climb(start_px=20, rate_px_per_frame=4, top_px=390, frames=161):
    """Heights (px) of a fly climbing from *start_px*, one frame per 0.1 s."""
    k = np.arange(frames)
    return k / 10, np.minimum(start_px + rate_px_per_frame * k, top_px).astype(float)


def _measures(seconds, heights, high=None, **kwargs):
    high = np.ones(len(seconds), bool) if high is None else high
    return ddrop.trial_measures(seconds, heights, high, TUBE_PX, MM_PER_PX, **kwargs)


def test_a_steady_climb():
    seconds, heights = _climb()
    m = _measures(seconds, heights)
    assert m["SecFirstSeen"] == 0
    assert m["FirstSeenY_mm"] == pytest.approx(2.0)
    assert m["StartedHigh"] is False
    ## A height is passed on the first frame strictly above it.
    assert [m[f"SecTo{h}"] for h in ddrop.CLIMB_HEIGHTS] == pytest.approx(
        [2.1, 4.6, 7.1, 8.6])
    assert [m[f"Reached{h}"] for h in ddrop.CLIMB_HEIGHTS] == [1, 1, 1, 1]
    assert m["MaxY_mm"] == pytest.approx(37.0)
    ## Frames before 3 s: k <= 29, h = 136 px.
    assert m["Sec3_mm"] == pytest.approx(11.6)
    assert m["Sec15_mm"] == pytest.approx(37.0)
    ## Only the first 15 s are observed.
    assert m["ObsSeconds"] == pytest.approx(14.9)
    assert m["TotalUpDist_mm"] == pytest.approx(37.0)
    assert m["TotalYDist_mm"] == pytest.approx(37.0)


def test_a_height_never_reached_counts_the_whole_observation():
    seconds, heights = _climb(top_px=300)
    m = _measures(seconds, heights)
    assert m["SecTo50"] == pytest.approx(4.6)
    assert m["SecTo75"] == 15.0 and m["Reached75"] == 0
    assert m["SecTo90"] == 15.0 and m["Reached90"] == 0


def test_a_fly_first_seen_high_was_not_knocked_down():
    seconds, heights = _climb(start_px=150)
    m = _measures(seconds, heights)
    assert m["StartedHigh"] is True
    for h in ddrop.CLIMB_HEIGHTS:
        assert np.isnan(m[f"SecTo{h}"]) and np.isnan(m[f"Reached{h}"])
    assert m["MaxY_mm"] == pytest.approx(24.0)


def test_a_fly_not_yet_seen_has_not_climbed():
    seconds, heights = _climb()
    high = seconds >= 3.0
    m = _measures(seconds, heights, high=high)
    assert m["SecFirstSeen"] == pytest.approx(3.0)
    assert m["Sec3_mm"] == 0.0
    ## Heights are measured from where the fly was first seen.
    assert m["FirstSeenY_mm"] == pytest.approx(14.0)


def test_checkpoints_after_a_short_recording_are_na():
    seconds, heights = _climb(frames=101)
    m = _measures(seconds, heights, recording_seconds=10.0)
    assert not np.isnan(m["Sec9_mm"])
    assert np.isnan(m["Sec12_mm"]) and np.isnan(m["Sec15_mm"])


def test_lost_frames_give_no_position():
    seconds, heights = _climb()
    heights[30:40] = 0.0     # DTrack's placeholder while the fly is lost
    high = np.ones(len(seconds), bool)
    high[30:40] = False
    m = _measures(seconds, heights, high=high)
    assert m["TotalYDist_mm"] == pytest.approx(37.0)


def test_top_ten_percent_speed():
    seconds = np.arange(20) / 10
    m = _measures(seconds, np.full(20, 20.0), speeds=np.arange(1, 21))
    assert m["AvgTop10Speed"] == pytest.approx(19.5)


def test_checkpoint_columns_follow_the_settings():
    columns = ddrop.climb_columns(checkpoint_seconds=2.5, observation_seconds=10)
    assert [c for c in columns if c.startswith("Sec") and c.endswith("_mm")] == [
        "Sec2.5_mm", "Sec5_mm", "Sec7.5_mm", "Sec10_mm"]


# ---------------------------------------------------------------------------
# One row per fly
# ---------------------------------------------------------------------------

def test_a_fly_is_its_trials_averaged():
    rows = pd.DataFrame([
        {"Treatment": "Ctrl", "Fly": "A", "Trial": 1, "Name": "T_0_0_trial1",
         "TrackingRegion": "T_0", "ObjectID": 0, "StartedHigh": False,
         "SecTo90": 8.6, "Reached90": 1.0, "AvgSpeed": 4.0},
        {"Treatment": "Ctrl", "Fly": "A", "Trial": 2, "Name": "T_0_0_trial2",
         "TrackingRegion": "T_0", "ObjectID": 0, "StartedHigh": False,
         "SecTo90": 15.0, "Reached90": 0.0, "AvgSpeed": 2.0},
        {"Treatment": "Ctrl", "Fly": "A", "Trial": 3, "Name": "T_0_0_trial3",
         "TrackingRegion": "T_0", "ObjectID": 0, "StartedHigh": True,
         "SecTo90": np.nan, "Reached90": np.nan, "AvgSpeed": 3.0},
        {"Treatment": "Treated", "Fly": "trial1-T_1", "Trial": 1,
         "Name": "T_1_0_trial1", "TrackingRegion": "T_1", "ObjectID": 0,
         "StartedHigh": False, "SecTo90": 5.0, "Reached90": 1.0, "AvgSpeed": 6.0},
    ])
    flies = ddrop.fly_rows(rows).set_index("Fly")
    assert list(flies.index) == ["A", "trial1-T_1"]
    a = flies.loc["A"]
    assert a["Name"] == "Fly_A"
    assert a["NTrials"] == 3 and a["NTrialsStartedHigh"] == 1
    ## Latencies over the knock-down trials only; everything else over all.
    assert a["SecTo90"] == pytest.approx(11.8)
    assert a["Reached90"] == pytest.approx(0.5)
    assert a["AvgSpeed"] == pytest.approx(3.0)
    assert "Trial" not in flies.columns and "StartedHigh" not in flies.columns


# ---------------------------------------------------------------------------
# Trial files
# ---------------------------------------------------------------------------

def _touch(directory, *names):
    for name in names:
        (directory / name).write_text("x\n")


def test_trial_files_are_numbered_by_the_file(tmp_path):
    _touch(tmp_path, "Rec_Data_2.csv", "Rec_Data_1.csv", "Rec_Data_10.csv",
           "~$Rec_Data_3.csv", "notes.csv", "Rec.xlsx")
    found = ddrop.find_trial_files(tmp_path)
    assert found.trials == [1, 2, 10]
    assert len(found.notes) == 1
    assert "missing 3–9" in found.notes[0]


def test_consecutive_trials_raise_no_note(tmp_path):
    _touch(tmp_path, "A_Data_1.csv", "A_Data_2.csv")
    assert ddrop.find_trial_files(tmp_path).notes == []


def test_files_named_unlike_one_another_are_noted(tmp_path):
    _touch(tmp_path, "A_Data_1.csv", "B_Data_2.csv")
    notes = ddrop.find_trial_files(tmp_path).notes
    assert any("2 different names" in n for n in notes)


def test_two_files_for_one_trial_are_refused(tmp_path):
    _touch(tmp_path, "A_Data_1.csv", "B_Data_01.csv")
    with pytest.raises(ValueError, match="Two files are trial 1"):
        ddrop.find_trial_files(tmp_path)


def test_no_trial_files_is_an_error(tmp_path):
    _touch(tmp_path, "Rec.xlsx")
    with pytest.raises(FileNotFoundError, match="_Data_"):
        ddrop.find_trial_files(tmp_path)


def test_old_exports_name_the_region_name(tmp_path):
    pd.DataFrame({"Name": ["T_0"], "Region": ["None"], "ObjectID": [0]}).to_csv(
        tmp_path / "Old_Data_1.csv", index=False)
    raw = ddrop.read_trial_file(tmp_path / "Old_Data_1.csv")
    assert {"TrackingRegion", "CountingRegion"} <= set(raw.columns)


# ---------------------------------------------------------------------------
# The trials: design and its validation
# ---------------------------------------------------------------------------

#: Each tube's treatment, the same in every trial of the synthetic recording.
_TUBE_TREATMENT = {"T_0": "Ctrl", "T_1": "Treated", "T_2": "Treated"}


def _design(flies=None, trials=(1, 2, 4)):
    """``trials:`` giving every tube of *trials* its treatment, and the fly
    *flies* names (``{(trial, tube): fly}``)."""
    out: dict = {}
    for trial in trials:
        for tube, treatment in _TUBE_TREATMENT.items():
            fly = (flies or {}).get((trial, tube))
            entry = {"experimental_factors": treatment}
            out.setdefault(trial, {})[tube] = entry if fly is None else {"fly": fly, **entry}
    return out


def _config(trials=None, **global_extra):
    config = {
        "global": {"experiment_type": "DDrop", "tracking_rig": "ddrop", **global_extra},
        "tracking_regions": {},
    }
    if trials is not None:
        config["trials"] = trials
    return config


def test_a_tube_takes_its_trials_treatment_and_fly():
    config = _config({1: {"T_0": {"fly": "A", "experimental_factors": "Ctrl"}},
                      2: {"T_1": {"experimental_factors": "Treated"}}})
    trials = ddrop.read_trials(config)
    assert ddrop.assignment(trials, 1, "T_0") == ("Ctrl", "A")
    assert ddrop.assignment(trials, 2, "T_1") == ("Treated", "trial2-T_1")
    ## A tube the design does not name: unassigned, a fly of its own.
    assert ddrop.assignment(trials, 3, "T_2") == ("", "trial3-T_2")


def test_flies_are_counted_by_treatment():
    config = _config(_design({(1, "T_0"): "A", (2, "T_0"): "A"}, trials=(1, 2)))
    assert ddrop.config_flies_by_treatment(config) == {"Ctrl": 1, "Treated": 4}


def test_a_valid_design_has_no_problems():
    config = _config({1: {"T_0": {"fly": 7, "experimental_factors": "Ctrl"},
                          "T_1": {"fly": 8, "experimental_factors": "Treated"}},
                      "2": {"T_0": {"fly": 7, "experimental_factors": "Ctrl"},
                            "T_1": {"fly": 8, "experimental_factors": "Treated"}}})
    assert config_validation.validate_config(config) == []


def test_a_config_with_no_tracking_regions_is_valid():
    config = _config(_design())
    del config["tracking_regions"]
    assert config_validation.validate_config(config) == []


@pytest.mark.parametrize("regions, expected", [
    ({"T_0": {"experimental_factors": "Ctrl"}}, "trial by trial in trials:"),
    ({"T_0": {"y_location_multiplier": 1}}, "fixed (x 1, y -1)"),
    ({"T_0": {"x_location_multiplier": -1}}, "fixed (x 1, y -1)"),
])
def test_tracking_regions_say_nothing_for_ddrop(regions, expected):
    config = _config(_design())
    config["tracking_regions"] = regions
    problems = config_validation.validate_config(config)
    assert any(expected in p for p in problems), problems


def test_the_fixed_multipliers_may_be_written():
    config = _config(_design())
    config["tracking_regions"] = {"T_0": {"x_location_multiplier": 1,
                                          "y_location_multiplier": -1}}
    assert config_validation.validate_config(config) == []


@pytest.mark.parametrize("trials, expected", [
    ({1: {"T_0": {"fly": "A"}, "T_1": {"fly": "A"}}}, "two tubes of trial 1"),
    ({1: {"T_0": {"fly": "A", "experimental_factors": "Ctrl"}},
      2: {"T_1": {"fly": "A", "experimental_factors": "Treated"}}}, "keeps one treatment"),
    ({"first": {"T_0": {"fly": "A"}}}, "not a trial number"),
    ({1: {"T_0": {"flies": "A"}}}, "unknown key"),
    ({1: {"T_0": {"fly": ""}}}, "must be a fly id"),
    ({1: ["T_0"]}, "must map each tube"),
])
def test_a_broken_design_is_reported(trials, expected):
    problems = config_validation.validate_config(_config(trials))
    assert any(expected in p for p in problems), problems


def test_trials_belong_to_ddrop_only():
    config = _config({1: {"T_0": {"fly": "A"}}})
    config["global"] = {"tracking_type": "TRACKER", "tracking_rig": "small_arena"}
    problems = config_validation.validate_config(config)
    assert any("only a DDrop experiment reads it" in p for p in problems)


# ---------------------------------------------------------------------------
# The Experiment Type
# ---------------------------------------------------------------------------

def test_the_type_is_registered_after_the_others():
    t = et.get_experiment_type("ddrop")
    assert t.display_name == "DDrop Experiment"
    assert t.tracking_type == TrackingType.DDROPTRACKER
    assert not t.has_phases
    assert [x.name for x in et.available_experiment_types()][-1] == "DDrop"


@pytest.mark.parametrize("extra, expected", [
    ({"facet_cutoffs": [1]}, "no phases"),
    ({"checkpoint_seconds": 20}, "no height checkpoint"),
    ({"tracking_rig": "small_arena"}, "tracking_rig must be ddrop"),
    ({"tracking_type": "TRACKER"}, "fixed to DDROPTRACKER"),
])
def test_the_type_refuses(extra, expected):
    problems = config_validation.validate_config(_config(**extra))
    assert any(expected in p for p in problems), problems


def test_a_new_config_is_valid_as_built():
    t = et.get_experiment_type("DDrop")
    config = t.build_config(rig="ddrop", factors={"Genotype": ["Ctrl", "Treated"]})
    assert config["global"]["tracking_rig"] == "ddrop"
    assert "facet_cutoffs" not in config["global"]
    assert config["tracking_regions"] == {}
    assert config_validation.validate_config(config) == []


def test_a_ddrop_config_is_summarized_by_trials_and_flies():
    from pytrackinganalysis import config_summary

    rows = dict(config_summary.summarize(_config(_design({(1, "T_0"): "A"}))))
    assert rows["Trials named"] == "3"
    assert rows["Flies"] == "Ctrl ×3, Treated ×6"
    assert "Tracking regions" not in rows


def test_metric_tiers():
    primary, secondary = ExperimentMod.metric_tiers(TrackingType.DDROPTRACKER)
    assert primary == ["AvgSpeed"]
    assert "SecTo90" in secondary


# ---------------------------------------------------------------------------
# End to end
# ---------------------------------------------------------------------------

#: (trial, tube) -> (start height px, top px) of the fly's climb.
_TRACES = {
    (1, "T_0"): (20, 390), (1, "T_1"): (20, 300), (1, "T_2"): (20, 390),
    (2, "T_0"): (20, 390), (2, "T_1"): (20, 300), (2, "T_2"): (150, 390),
    (4, "T_0"): (20, 390), (4, "T_1"): (20, 300), (4, "T_2"): (20, 390),
}


def write_ddrop_recording(root, trials=None, global_extra=None):
    data_dir = root / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    config = _config(trials, mm_per_pixel=MM_PER_PX, **(global_extra or {}))
    (root / "tracking_config.yaml").write_text(yaml.safe_dump(config, sort_keys=False))
    for trial in (1, 2, 4):
        frames = 101 if trial == 4 else 161        # trial 4 lasts 10 s
        rows = []
        for tube in ("T_0", "T_1", "T_2"):
            start, top = _TRACES[(trial, tube)]
            seconds, heights = _climb(start, 4, top, frames)
            for k, (t, h) in enumerate(zip(seconds, heights)):
                rel_y = TUBE_PX / 2 - h          # DTrack: down from the centre
                rows.append({
                    "Frame": k + 1, "MSec": round(t * 1000, 3), "Time": "00:00:00",
                    "Millisec": 0, "TrackingRegion": tube, "ObjectID": 0,
                    "RelX": 0.0, "RelY": rel_y, "X": 0.0, "Y": rel_y,
                    "DataQuality": "High", "NObjects": 1,
                    "CountingRegion": "None", "Indicator": 0,
                })
        pd.DataFrame(rows).to_csv(data_dir / f"Drop_Data_{trial}.csv", index=False)
    pd.DataFrame({
        "Name": ["T_0", "T_1", "T_2"], "Type": ["Tracking"] * 3,
        "Shape": ["Rectangle"] * 3, "X": [0, 60, 120], "Y": [0, 0, 0],
        "Width": [50] * 3, "Height": [TUBE_PX] * 3,
    }).to_excel(data_dir / "Drop.xlsx", sheet_name="ROI", index=False)
    return root


_REPEATED = _design({(1, "T_0"): "A", (2, "T_0"): "A",
                     (1, "T_1"): "B", (2, "T_1"): "B"})


@pytest.fixture(scope="module")
def drop(tmp_path_factory):
    root = write_ddrop_recording(tmp_path_factory.mktemp("ddrop"), _REPEATED)
    return ExperimentMod.Experiment(str(root))


def test_one_tracker_per_tube_per_trial(drop):
    names = list(drop.arena.trackers)
    assert len(names) == 9
    assert names[:3] == ["T_0_0_trial1", "T_1_0_trial1", "T_2_0_trial1"]
    assert drop.arena.trial_files.trials == [1, 2, 4]


def test_every_tube_has_the_fixed_multipliers(drop):
    for tracker in drop.arena.trackers.values():
        design = tracker.tracking_region_design.iloc[0]
        assert (design["XLocationMultiplier"], design["YLocationMultiplier"]) == (1, -1)


def test_a_tube_the_design_names_that_its_file_lacks_is_noted(tmp_path):
    trials = _design()
    trials[2]["T_9"] = {"experimental_factors": "Ctrl"}
    root = write_ddrop_recording(tmp_path, trials)
    notes = " ".join(ExperimentMod.Experiment(str(root)).arena.ddrop_notes)
    assert "trials: names T_9 in trial(s) 2, but that file has no tracking region T_9" in notes


def test_a_tube_the_design_leaves_out_is_unassigned(tmp_path):
    trials = _design()
    del trials[4]["T_2"]
    root = write_ddrop_recording(tmp_path, trials)
    flies = ExperimentMod.Experiment(str(root)).arena.summarize(per_trial=True)
    row = flies.loc[flies["Name"] == "T_2_0_trial4"].iloc[0]
    assert row["Treatment"] == "" and row["Fly"] == "trial4-T_2"


def test_the_load_reports_what_is_odd(drop):
    notes = " ".join(drop.arena.ddrop_notes)
    assert "missing 3" in notes
    assert "Trial 4 recorded 10.0 s" in notes


def test_the_summary_is_one_row_per_fly(drop):
    flies = drop.arena.summarize().set_index("Fly")
    assert sorted(flies.index) == sorted(
        ["A", "B", "trial1-T_2", "trial2-T_2", "trial4-T_0", "trial4-T_1",
         "trial4-T_2"])
    a, b = flies.loc["A"], flies.loc["B"]
    assert a["Treatment"] == "Ctrl" and b["Treatment"] == "Treated"
    assert a["NTrials"] == 2
    assert a["SecTo90"] == pytest.approx(8.6, abs=1e-6)
    assert b["SecTo90"] == 15.0 and b["Reached90"] == 0
    assert flies.loc["trial2-T_2", "NTrialsStartedHigh"] == 1
    assert np.isnan(flies.loc["trial2-T_2", "SecTo90"])
    assert np.isnan(flies.loc["trial4-T_0", "Sec15_mm"])
    assert flies.loc["trial4-T_0", "AvgSpeed"] > 0


def test_the_per_trial_summary_keeps_every_tube(drop):
    trials = drop.arena.summarize(per_trial=True)
    assert len(trials) == 9
    assert {"Fly", "Trial", "StartedHigh"} <= set(trials.columns)
    assert trials.loc[trials["Name"] == "T_1_0_trial2", "Fly"].item() == "B"


def test_a_removed_tube_takes_all_its_trials(tmp_path):
    root = write_ddrop_recording(tmp_path, _REPEATED)
    (root / "removed_regions.yaml").write_text(
        "removed_regions:\n  T_1: escaped\n", encoding="utf-8")
    exp = ExperimentMod.Experiment(str(root))
    flies = set(exp.arena.summarize()["Fly"])
    assert "B" not in flies and "trial4-T_1" not in flies
    assert "A" in flies


def test_a_removed_fly_takes_every_trial_it_was_in(tmp_path):
    """The fly is the unit (ADR-0026): removing it takes it out of every
    trial, whichever tube it was in, and nothing else."""
    root = write_ddrop_recording(tmp_path, _REPEATED)
    (root / "removed_regions.yaml").write_text(
        "removed_regions: {}\nremoved_flies:\n  A: died\n  Z: typo\n",
        encoding="utf-8")
    exp = ExperimentMod.Experiment(str(root))
    flies = set(exp.arena.summarize()["Fly"])
    assert "A" not in flies and {"B", "trial4-T_0"} <= flies
    excluded = exp.excluded_flies
    assert sorted(excluded["Trial"]) == [1, 2] and set(excluded["Fly"]) == {"A"}
    assert set(excluded["Reason"]) == {"Removed: died"}
    notes = exp.exclusion_notes()
    assert "Excluded 1 fly(ies) in 2 tube-trial(s): 2 removed by the experimenter." in notes
    assert any("removed fly Z is in no trial" in line for line in notes)


def test_regions_written_elsewhere_keep_the_removed_flies(tmp_path):
    from pytrackinganalysis import removals

    removals.write_removals(tmp_path, {}, {"A": "died"})
    text = (tmp_path / "removed_regions.yaml").read_text()
    ## A reader that knows only regions finds an empty removed_regions:.
    assert "removed_regions: {}" in text
    assert removals.read_removals(tmp_path) == {}
    removals.update_removals(tmp_path, {}, {"T_1": "escaped"})
    assert removals.read_removed_flies(tmp_path) == {"A": "died"}
    assert removals.read_removals(tmp_path) == {"T_1": "escaped"}
    removals.update_removed_flies(tmp_path, {"A": "died"}, {})
    assert removals.read_removals(tmp_path) == {"T_1": "escaped"}
    removals.update_removals(tmp_path, {"T_1": "escaped"}, {})
    assert not (tmp_path / "removed_regions.yaml").exists()
    ## A file naming only flies is not read as a region called removed_flies.
    (tmp_path / "removed_regions.yaml").write_text("removed_flies:\n  A: x\n")
    assert removals.read_removals(tmp_path) == {}
    assert removals.is_readable_declaration(tmp_path)


def test_a_fly_removed_after_the_analysis_needs_a_rerun(tmp_path):
    import matplotlib
    matplotlib.use("Agg")
    from pytrackinganalysis import project as prj
    from pytrackinganalysis import removals

    prj.create_project_file(str(tmp_path), "Drops")
    write_ddrop_recording(tmp_path / "Run1", _REPEATED)
    removals.write_removals(tmp_path / "Run1", {}, {"A": "died"})
    project = prj.Project(str(tmp_path))
    assert project.run_all(make_reports=False, log=lambda *_a: None) == []
    status = project.experiment_status("Run1")
    assert status["declared"] == 1 and not status["stale"]
    removals.update_removed_flies(tmp_path / "Run1", {}, {"B": "escaped"})
    assert prj.Project(str(tmp_path)).experiment_status("Run1")["stale"]


def test_run_analysis_writes_the_manifest(tmp_path, monkeypatch):
    import matplotlib
    matplotlib.use("Agg")
    root = write_ddrop_recording(tmp_path, _REPEATED)
    exp = ExperimentMod.Experiment(str(root))
    exp.run_analysis()
    name = exp.arena.experiment_name
    for suffix in exp.experiment_type.output_manifest():
        assert (root / "analysis" / f"{name}{suffix}").is_file(), suffix
    stats = (root / "analysis" / f"{name}_Stats.txt").read_text(encoding="utf-8")
    assert "Metric: AvgSpeed  [primary]" in stats
    assert "Metric: SecTo90  [secondary - exploratory]" in stats
    assert "Unit            : the fly" in stats
    assert (root / "qc" / f"{name}_qc_ddrop_trials.png").is_file()
    summary = (root / "analysis" / f"{name}_experiment_summary.txt").read_text(
        encoding="utf-8")
    assert "Flies : 7 in 9 tube-trials; 2 dropped in more than one trial" in summary
    assert "Flies by treatment : Ctrl ×2, Treated ×5" in summary
    assert "Location multipliers : fixed for DDrop, x=+1, y=-1" in summary
    ## The DDrop analyses (ADR-0023) follow the metrics.
    assert "DDrop analyses (exploratory" in stats
    effects = pd.read_csv(root / "analysis" / f"{name}_DDrop_Effects.csv")
    assert {"Measure", "CohenD", "p", "q"} <= set(effects.columns)
    assert set(effects["A"]) | set(effects["B"]) == {"Ctrl", "Treated"}


def test_a_ddrop_project_says_it_has_no_phase_summaries_to_draw(tmp_path):
    """The Plot Editor and Render figures draw phase summaries, which a
    DDrop analysis never writes; they said "No replicate has a saved
    analysis yet" of an analysed DDrop Project (the Lab Hub's
    APP_FAULTS_PLAN, decision 5). No DDrop plotting is added."""
    import matplotlib
    matplotlib.use("Agg")
    from pytrackinganalysis import project as prj

    prj.create_project_file(str(tmp_path), "Drops")
    write_ddrop_recording(tmp_path / "Run1", _REPEATED)
    project = prj.Project(str(tmp_path))
    assert project.run_all(make_reports=False, log=lambda *_a: None) == []
    with pytest.raises(ValueError) as err:
        prj.Project(str(tmp_path)).render_figures()
    text = str(err.value)
    assert "saved analysis yet" not in text
    assert "D-Drop" in text and "phase summaries" in text


def test_a_project_pools_the_replicates_trials(tmp_path):
    import matplotlib
    matplotlib.use("Agg")
    from pytrackinganalysis import project as prj

    prj.create_project_file(str(tmp_path), "Drops")
    for name in ("Run1", "Run2"):
        write_ddrop_recording(tmp_path / name, _REPEATED)
    project = prj.Project(str(tmp_path))
    assert project.run_all(make_reports=False, log=lambda *_a: None) == []
    trials = project.replicate_frames("_Summary_PerTrial.csv")
    assert len(trials) == 18 and set(trials["Experiment"]) == {"Run1", "Run2"}
    assert project.replicate_frames("_No_Such.csv") is None

    result = project.build_combined_analysis()
    written = sorted(Path(w).name for w in result["written"])
    assert "Drops_DDrop_Effects.csv" in written
    text = (Path(project.analysis_path) / "Drops_Stats.txt").read_text(encoding="utf-8")
    assert "DDrop analyses (exploratory" in text
    assert "stratified by replicate" in text

    ## The Project report plots the key measures, every replicate's flies
    ## pooled (Scott, 2026-12-08).
    report = project.build_report_model(include_ai_summary=False)
    figure = next(b for b in report.blocks
                  if getattr(b, "title", "") == "Key measures, per fly")
    assert "every replicate's flies pooled" in figure.caption
    assert "Sec15_mm: climb by 15 s (mm)" in figure.caption


def test_the_five_focal_measures_are_tested_by_default():
    """Ticked in the Hub's Analyze panel; absent, the five focal measures
    (Scott, 2026-12-08), in reading order, AvgSpeed the primary one."""
    assert ddrop.default_tested() == [
        "AvgSpeed", "TotalUpDist_mm", "Sec15_mm", "SecFirstSeen", "SecTo90"]
    ## The climb by the end of the observation, whatever its length.
    assert "Sec10_mm" in ddrop.default_tested(2, 10)
    assert ddrop.config_tested({}) == ddrop.default_tested()
    assert ddrop.config_tested({"tested_measures": ["SecTo50", "AvgSpeed"]}) \
        == ["AvgSpeed", "SecTo50"]
    assert ddrop.config_tested({"tested_measures": []}) == []
    assert ddrop.tiers(["SecTo50", "AvgSpeed"]) == (["AvgSpeed"], ["SecTo50"])
    primary, secondary = ExperimentMod.metric_tiers(
        TrackingType.DDROPTRACKER, tested=["PercResting"])
    assert (primary, secondary) == ([], ["PercResting"])


def test_every_measure_can_be_ticked_under_a_short_label():
    from pytrackinganalysis import ddrop_analysis

    names = ddrop.measure_names()
    frame = pd.DataFrame(columns=names + ["Treatment", "Fly", "ObsSeconds"])
    assert names == ddrop_analysis.measures(frame)      # one reading order
    assert len(names) == 23
    labels = {name: ddrop.short_label(name) for name in names}
    assert labels["Sec15_mm"] == "15 s" and labels["SecTo90"] == "90%"
    assert labels["TotalUpDist_mm"] == "Up" and labels["AvgSpeed"] == "Mean"
    assert max(len(label) for label in labels.values()) <= 8
    assert all(ddrop.metric_label(name) != name for name in names)
    groups = dict(ddrop.measure_groups(2, 6))
    assert groups["Climb by"] == ["Sec2_mm", "Sec4_mm", "Sec6_mm"]


def test_tested_measures_are_checked_against_the_summary():
    config = _config(_design(), tested_measures=["AvgSpeed", "Sec30_mm"])
    assert config_validation.validate_config(config) == []
    assert ("tested_measures names Sec30_mm, which a DDrop summary with these "
            "settings does not have, so it is not tested."
            in config_validation.config_warnings(config))
    valence = {"global": {"experiment_type": "Valence", "tested_measures": ["X"]}}
    assert any("used only by a DDrop Experiment" in w
               for w in config_validation.config_warnings(valence))


def test_a_recording_tests_and_plots_what_its_config_ticks(tmp_path):
    import matplotlib
    matplotlib.use("Agg")
    from pytrackinganalysis import report_figures

    root = write_ddrop_recording(tmp_path / "Run1", _REPEATED,
                                 {"tested_measures": ["SecTo50", "AvgSpeed"]})
    exp = ExperimentMod.Experiment(str(root))
    assert exp._stats_metrics() == ["AvgSpeed", "SecTo50"]
    stats = exp.stats(save=False)
    assert "Metric: SecTo50  [secondary - exploratory]" in stats
    assert "Metric: SecTo90" not in stats
    figure = next(b for b in report_figures.build_ddrop_sections(exp)
                  if getattr(b, "title", "") == "Key measures, per fly")
    assert "SecTo50: seconds to 50% of the tube" in figure.caption
    assert "SecTo90" not in figure.caption


def test_ticks_are_saved_in_a_standalone_recordings_config(tmp_path):
    from pytrackinganalysis import project as prj

    root = write_ddrop_recording(tmp_path / "Run1", _REPEATED)
    config_file = root / "tracking_config.yaml"
    assert prj.save_tested_measures(root, ["SecTo50", "AvgSpeed"]) == [str(config_file)]
    saved = yaml.safe_load(config_file.read_text())["global"]
    assert saved["tested_measures"] == ["AvgSpeed", "SecTo50"]
    assert prj.save_tested_measures(root, ["AvgSpeed", "SecTo50"]) == []
    ## The default ticks again: the key goes.
    assert prj.save_tested_measures(root, None) == [str(config_file)]
    assert "tested_measures" not in yaml.safe_load(config_file.read_text())["global"]


def test_ticks_in_a_project_go_to_the_design_and_every_replicate(tmp_path):
    import matplotlib
    matplotlib.use("Agg")
    from pytrackinganalysis import project as prj

    prj.create_project_file(str(tmp_path), "Drops", design={"global": {
        "experiment_type": "DDrop"}})
    for name in ("Run1", "Run2"):
        write_ddrop_recording(tmp_path / name, _REPEATED)
    changed = prj.save_tested_measures(tmp_path / "Run1", ["SecTo50", "AvgSpeed"])
    assert sorted(Path(c).name for c in changed) == \
        ["project.yaml", "tracking_config.yaml", "tracking_config.yaml"]
    project = prj.Project(str(tmp_path))
    assert project.tested_measures() == ["AvgSpeed", "SecTo50"]
    assert project._metrics(["AvgSpeed", "SecTo50", "SecTo90"]) == ["AvgSpeed", "SecTo50"]

    ## A replicate edited by hand to differ is named, with the way out.
    run2 = tmp_path / "Run2" / "tracking_config.yaml"
    config = yaml.safe_load(run2.read_text())
    config["global"]["tested_measures"] = ["AvgSpeed"]
    run2.write_text(yaml.safe_dump(config, sort_keys=False))
    with pytest.raises(ValueError, match=re.escape(
            "Run2: tested_measures are ['AvgSpeed'] but the project design "
            "tests ['AvgSpeed', 'SecTo50']")):
        prj.Project(str(tmp_path))

    ## Back to the default: gone from every file, and the Project loads.
    prj.save_tested_measures(tmp_path / "Run1", None)
    assert prj.Project(str(tmp_path)).tested_measures() == ddrop.default_tested()


def test_a_design_stating_the_default_matches_a_replicate_without_the_key(tmp_path):
    from pytrackinganalysis import project as prj

    prj.create_project_file(str(tmp_path), "Drops", design={"global": {
        "experiment_type": "DDrop", "tested_measures": ddrop.default_tested()}})
    write_ddrop_recording(tmp_path / "Run1", _REPEATED)
    assert prj.Project(str(tmp_path)).tested_measures() == ddrop.default_tested()


def test_the_recording_report_plots_them_too(drop):
    import matplotlib
    matplotlib.use("Agg")
    from pytrackinganalysis import report_figures

    titles = [getattr(b, "title", "") for b in report_figures.build_ddrop_sections(drop)]
    assert titles.count("Key measures, per fly") == 1
    assert "Tested metrics, per fly" not in titles


def test_movement_thresholds_are_noted_as_unused():
    config = _config(_design(), min_transitions=5, min_movement=140)
    assert config_validation.validate_config(config) == []
    assert ("min_transitions and min_movement are not used by a DDrop Experiment "
            "and are ignored; remove them from global:."
            in config_validation.config_warnings(config))


def test_a_project_design_stating_unused_thresholds_still_loads(tmp_path):
    """A DDrop Project made in the old dialog carried Valence's
    min_transitions 5 and min_movement 140; neither means anything for
    DDrop, so they cannot make a replicate differ from the design."""
    from pytrackinganalysis import project as prj

    prj.create_project_file(str(tmp_path), "Drops", design={"global": {
        "experiment_type": "DDrop", "min_transitions": 5, "min_movement": 140}})
    write_ddrop_recording(tmp_path / "Run1", _REPEATED)
    project = prj.Project(str(tmp_path))
    assert project.experiment_names == ["Run1"]
    assert any("min_transitions and min_movement in project.yaml's design are "
               "not used by a DDrop Experiment" in w for w in project.warnings)


def test_a_recording_with_nothing_ticked_says_so(tmp_path):
    import matplotlib
    matplotlib.use("Agg")
    from pytrackinganalysis import project as prj

    root = write_ddrop_recording(tmp_path / "Run1", _REPEATED,
                                 {"tested_measures": []})
    stats = ExperimentMod.Experiment(str(root)).stats(save=False)
    assert "No measures are ticked to test between treatments" in stats
    ## The rest of the analyses still run.
    assert "DDrop analyses (exploratory" in stats

    prj.create_project_file(str(tmp_path), "Drops")
    project = prj.Project(str(tmp_path))
    assert project.tested_measures() == []
    assert project.run_all(make_reports=True, log=lambda *_a: None) == []
    assert project.build_combined_analysis()["written"]
