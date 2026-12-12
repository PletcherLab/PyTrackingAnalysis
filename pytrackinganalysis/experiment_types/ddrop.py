"""The DDrop Experiment Type: negative geotaxis, fly by fly (ADR-0022).

A chamber of tubes, one fly per tube, is knocked down and filmed while the
flies climb for a few seconds. Each drop is a Trial with its own data file;
a fly may be dropped in several Trials, and the fly is the unit of every
result. The measures belong to :mod:`pytrackinganalysis.ddrop` and the
tracker; this module is the policy on top: the rig, the defaults, validation
and the report text.
"""

from __future__ import annotations

import pandas as pd

from .. import Parameters, config_validation, ddrop
from .base import ExperimentType


class DDropExperimentType(ExperimentType):
    name = "DDrop"
    display_name = "DDrop Experiment"

    tracking_type = Parameters.TrackingType.DDROPTRACKER
    allowed_rigs = ("ddrop",)
    # A trial lasts seconds: there are no phases.
    facet_cutoffs = None
    has_phases = False
    facets_fixed = False
    required_counting_regions = None
    # Two DDrop rigs have run with different cameras (0.079 and 0.087 mm per
    # pixel in the lab's R code): the calibration is the user's to correct.
    allow_calibration_override = True
    region_counts = {}

    # ---- report text --------------------------------------------------

    def report_intro(self) -> str:
        return ("Flies knocked to the bottom of their tubes and filmed while "
                "they climbed (negative geotaxis). Each drop is a trial; a fly "
                "dropped in several trials is the same fly, and every result "
                "counts flies, each fly's trials averaged. Climbing is read "
                "from how fast the fly moved, how soon it reached each height "
                "(25, 50, 75 and 90% of the tube) and how high it got. A "
                "height a fly never reached counts as the whole observation, "
                "so slow flies are not dropped from the latencies; trials in "
                "which a fly started above 25% of the tube were not knock-"
                "downs and are left out of them.")

    def report_sections(self, experiment) -> list:
        from .. import report_figures
        return report_figures.build_ddrop_sections(experiment)

    def output_manifest(self) -> list[str]:
        return ["_Summary.csv", "_Summary_PerTrial.csv", "_Stats.txt",
                "_DDrop_Effects.csv"]

    # ---- analyses beyond the per-metric tests (ADR-0023) ---------------

    def analysis_appendix(self, experiment) -> tuple[list, dict]:
        from .. import ddrop_analysis
        flies = experiment.arena.summarize()
        trials = experiment.arena.summarize(per_trial=True)
        observation = float(experiment.parameters.observation_seconds)
        return (ddrop_analysis.stats_lines(flies, trials, observation),
                {"_DDrop_Effects.csv": ddrop_analysis.effects(flies)})

    def _project_tables(self, project, summary):
        """The pooled flies, the replicates' trials and the observation."""
        names = list(dict.fromkeys(summary["Experiment"].astype(str)))
        trials = project.replicate_frames("_Summary_PerTrial.csv", names)
        seconds = {float(project._global(n).get(
            "observation_seconds", ddrop.DEFAULT_OBSERVATION_SECONDS)) for n in names}
        return summary, trials, max(seconds or {ddrop.DEFAULT_OBSERVATION_SECONDS})

    def project_analysis_appendix(self, project, summary) -> tuple[list, dict]:
        from .. import ddrop_analysis
        flies, trials, observation = self._project_tables(project, summary)
        block = bool(getattr(project, "experiment_factor", True))
        return (ddrop_analysis.stats_lines(flies, trials, observation, block=block),
                {"_DDrop_Effects.csv": ddrop_analysis.effects(flies)})

    def project_report_sections(self, project, summary) -> list:
        from .. import experiment_factor as xfac
        from .. import report_figures
        flies, trials, observation = self._project_tables(project, summary)
        ## The key-measures figure pools the tested measures, so it is drawn
        ## as the Project's figures are: corrected to the average experiment
        ## where the experiments differ.
        assessments = project.experiment_assessments(summary, None)
        figure_flies, caption = flies, ""
        if assessments:
            figure_flies = xfac.correct_frame(
                flies, assessments, pd.Series(xfac.WHOLE, index=flies.index))
            caption = " ".join(a.verdict.sentences()[0] for a in assessments
                               if a.metric in project.tested_measures())
        return report_figures.ddrop_analysis_blocks(
            flies, trials, observation, project.name,
            measures=project.tested_measures(),
            block=bool(getattr(project, "experiment_factor", True)),
            figure_flies=figure_flies, figure_caption=caption)

    def ai_summary_prompt(self) -> str:
        return super().ai_summary_prompt() + (
            "\n"
            "\nAssay context (DDrop Experiment): flies were knocked to the "
            "bottom of vertical tubes and filmed climbing for a fixed "
            "observation (negative geotaxis). Each drop is a trial; flies "
            "dropped in several trials were the same flies, and every number "
            "is per fly, its trials averaged. AvgSpeed (mm/s) is the primary "
            "metric; SecTo<h> is the seconds to first pass h% of the tube "
            "(the whole observation when never reached, with Reached<h> the "
            "share of trials that did); MaxY_mm is the highest climb above "
            "the starting point; Sec<t>_mm the climb by t seconds. There are "
            "no phases: describe the design as trials and flies. Secondary "
            "metrics are exploratory."
        )

    # ---- validation ---------------------------------------------------

    def validate(self, config: dict) -> list[str]:
        global_cfg = config.get("global") or {}
        problems: list[str] = []
        problems += self._validate_owned_fields(global_cfg)
        problems += self._validate_rig(global_cfg)
        if global_cfg.get("facet_cutoffs") is not None:
            problems.append(
                f"{self.display_name}: a trial lasts seconds and has no phases; "
                "remove facet_cutoffs (observation_seconds sets how much of "
                "each trial is analysed).")
        observation = global_cfg.get("observation_seconds",
                                     ddrop.DEFAULT_OBSERVATION_SECONDS)
        checkpoint = global_cfg.get("checkpoint_seconds",
                                    ddrop.DEFAULT_CHECKPOINT_SECONDS)
        numeric = all(isinstance(v, (int, float)) and not isinstance(v, bool)
                      for v in (observation, checkpoint))
        if numeric and observation > 0 and checkpoint > observation:
            problems.append(
                f"{self.display_name}: checkpoint_seconds ({checkpoint:g}) is "
                f"longer than observation_seconds ({observation:g}), so no "
                "height checkpoint would fall inside a trial.")
        ## No tracking_regions to require: the tubes are the trial files'
        ## and their design is trials: (ADR-0025, checked with the trials).
        return problems

    # ---- new-project scaffold -----------------------------------------

    def _knobs(self) -> dict:
        """The yaml-overridable defaults, written into a new config so they
        are visible where users already edit settings."""
        return {"observation_seconds": int(ddrop.DEFAULT_OBSERVATION_SECONDS),
                "checkpoint_seconds": int(ddrop.DEFAULT_CHECKPOINT_SECONDS)}

    def scaffold_config(self) -> dict:
        return {
            "global": {"experiment_type": self.name, "tracking_rig": "ddrop",
                       **self._knobs()},
            "tracking_regions": {},
        }

    def build_config(self, *, rig=None, factors=None, **_) -> dict:
        """Full DDrop config for the create wizard. Tubes come from the
        recording and their design from trials:, so tracking regions stay
        empty (ADR-0025); facets are never written."""
        g: dict = {"experiment_type": self.name,
                   "tracking_rig": config_validation.normalize_rig(rig) or "ddrop"}
        if factors:
            g["experimental_design_factors"] = dict(factors)
        g.update(self._knobs())
        return {"global": g, "tracking_regions": {}}
