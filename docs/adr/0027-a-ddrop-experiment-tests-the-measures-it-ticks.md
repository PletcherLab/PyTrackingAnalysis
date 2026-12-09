# A DDrop Experiment tests the measures it ticks

Amends ADR-0023 (its tested metrics) and ADR-0016's Metric Tier for DDrop.

## Context

ADR-0023 fixed what a DDrop Experiment tests: `AvgSpeed` primary, and
`SecTo90`, `SecFirstSeen` and `PercResting` exploratory, provisionally, until
the lab chose. The lab's choice is five focal measures, plotted fly by fly in
both reports (Scott, 2026-12-08): `SecFirstSeen`, `AvgSpeed`,
`TotalUpDist_mm`, `SecTo90` and the climb by the end of the observation
(`Sec15_mm` at 15 s). Other assays will want others, and a summary has 23
measures. pyFLIC lets the experimenter tick what Run QC, Run analysis and
Generate plots produce, per experiment type, and keeps the ticks in the
config (its ADR-0018).

## Decision

**A box per measure on the Analyze panel.** For a DDrop Experiment the
Analyze card shows **Tested between treatments**: every measure a DDrop
summary has, one short row per aspect of the climb, with short labels and the
column and its meaning in the tooltip. The boxes sit on one grid, so each
column lines up down the card, and Reached starts one column in, so its
percentages sit under Latency's (Scott, 2026-12-08); a group longer than five
boxes (short checkpoints) wraps. Small **Choose All** and **Choose None**
buttons beside the heading tick or untick every box, saved once:

```
Speed     [x] Mean   [ ] Top 10%
Distance  [ ] Total  [x] Up       [ ] Vertical  [ ] Highest
Climb by  [ ] 3 s    [ ] 6 s      [ ] 9 s       [ ] 12 s     [x] 15 s
Latency   [x] Seen   [ ] 25%      [ ] 50%       [ ] 75%      [x] 90%
Reached              [ ] 25%      [ ] 50%       [ ] 75%      [ ] 90%
Activity  [ ] Walk   [ ] Micro    [ ] Rest
```

The five focal measures are ticked by default. The checkpoints follow the
config's `checkpoint_seconds` and `observation_seconds`, and the Faceted box,
which a DDrop trial has no use for, gives way to the rows. The panel is as
wide as the grid asks (about 490 px), only while a DDrop Experiment is
loaded.

**The ticks are configuration**, as pyFLIC's are: `global.tested_measures`,
a list of column names in reading order. With no key the five focal measures
are tested, so a config nobody ticked is unchanged; ticking back to the
default removes the key. A replicate of a Project with a design saves the
ticks in the design and in every replicate's own config, as Directional
Hypotheses are saved (ADR-0017), so the Project keeps matching its
replicates; a replicate reading its recording's config takes them from the
design (ADR-0020). Anything else saves them in its own config. A replicate
whose list differs from the design's stops the Project loading, with the
way out in the message; each side is resolved with the replicate's own
checkpoints, so a design stating the default matches a replicate that leaves
the key out.

**What a tick does.** A ticked measure is tested between treatments in
`_Stats.txt` and the report's statistics table, for the recording and in the
Project's combined analysis, and is plotted in **Key measures, per fly** in
both reports. `AvgSpeed` stays the primary measure when ticked; every other
ticked measure is secondary (exploratory). `PercResting` is no longer tested
by default. The effect table (every measure, every pair of treatments, with a
Benjamini–Hochberg q) and the other analyses of ADR-0023 are unchanged: they
are the exploratory screen over all measures.

A name the summary does not have (a checkpoint past a shortened observation)
is warned about by the config check and not tested; with none ticked
(`tested_measures: []`) `_Stats.txt` says so, and the other analyses still run; `tested_measures` in a
config that is not DDrop is warned about and ignored.

## Consequences

- `ddrop.TESTED_KEY`, `FOCAL_MEASURES`, `MEASURE_GROUPS`, `default_tested`,
  `config_tested`, `parameters_tested`, `tiers`, `short_label`;
  `Parameters.tested_measures`; `metric_tiers(..., tested=)`;
  `project.save_tested_measures` and `Project.tested_measures`.
- Saving rewrites YAML with PyYAML, as the hypotheses writer does, so a
  comment in a config it changes is lost.

**For LabData:** `tracking_config.yaml`'s `global:` and `project.yaml`'s
`design.global` can hold `tested_measures:`, a list of DDrop summary column
names. It is an analysis setting, like `facet_cutoffs`; LabData need not read
it, and copies it with the rest of `global:`.
