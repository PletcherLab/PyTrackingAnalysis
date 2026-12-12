# DDrop analyses: latencies are censored times clustered by fly

**Amended 2026-12-08 (ADR-0027):** the tested metrics are no longer fixed here. A DDrop Experiment tests the measures its config ticks (`tested_measures`), by default the five focal ones (`AvgSpeed` primary, `TotalUpDist_mm`, the last checkpoint's climb, `SecFirstSeen`, `SecTo90`); `PercResting` is no longer tested by default.

Builds on ADR-0022. Adds analyses to a DDrop experiment's Stats and report,
and to its Project's. Changes no measure, no Metric Tier, and nothing the
pooled Welch/Tukey and mixed-model comparisons do.

## Context

On 2026-12-06 Scott asked for the analyses in the lab's example DDrop report
(`ddrop.pdf`): per-fly metrics, treatment effects with FDR, latencies as
censored data with Kaplan–Meier curves and log-rank tests, reached versus not,
the correlation and PCA of the measures, and a composite score. The lab's
published DDrop figures read the height at 9 s (`Sec9_mm`) and the total
upward distance (`TotalUpDist_mm`) per fly.

The Metric Tier comparisons test a few metrics per fly, uncorrected. Four
things in a DDrop recording do not fit them:

- A latency is a time to an event, and a fly that never passes the height is
  censored at the end of the observation, not missing. Averaging capped times
  (ADR-0022) keeps slow flies in, but compares means of censored data.
- A fly dropped in several Trials gives several latencies, which are not
  independent.
- There are about twenty measures, many near-duplicates (`AvgSpeed` and
  `AvgTop10Speed`, `MaxY_mm` and `Sec15_mm`). Testing them all needs a
  correction, and reading them needs to show which ones move together.
- No single measure is "how well a fly climbs".

## Decision

All of these are **exploratory**: they are in a section of `_Stats.txt`
headed "DDrop analyses (exploratory, ADR-0023)" and in the report, and none
replaces the primary metric's test. They live in
`pytrackinganalysis/ddrop_analysis.py`, which needs no Qt. The Experiment
Type reaches them through three hooks on `ExperimentType`, which every other
type leaves empty: `analysis_appendix` (lines and CSVs for one recording),
`project_analysis_appendix` and `project_report_sections` (for a Project).

**Latencies are survival times, per Trial, clustered by fly.** For each height
(25, 50, 75, 90% of the tube) every knock-down Trial is one observation: the
time it passed the height, or censored at the observation's end. Started High
Trials are left out. The curves are Kaplan–Meier; since censoring happens only
at the end, they equal the share of Trials past the height by each time. The
tests are a **Cox model**, each treatment against the first, with robust
standard errors clustered by fly (statsmodels `PHReg`, Efron ties), and a
**log-rank test**. The log-rank test treats every Trial as independent, and
the report says so. In a Project, the fly is `Experiment|Fly` and both
are stratified by replicate.

**Reaching the top** (90%) is a logistic GEE on knock-down Trials, clustered
by fly (exchangeable), with replicates as fixed effects in a Project. It is
not fitted when a treatment's share is 0 or 1, and says why.

**The Climbing Index** is each fly's mean signed z-score over `AvgSpeed`,
`Sec9_mm` and `TotalUpDist_mm` (higher is better) and `SecTo90` (negated), the
z taken over every assigned fly in the analysis; it uses whichever of the four
are present. It is a summary for reading the report, compared between
treatments by Welch's t, and never an extra outcome.

**Every measure, every pair of treatments**: Welch's t and Cohen's d per fly,
with a Benjamini–Hochberg q over the whole table, written to
`<name>_DDrop_Effects.csv`. The report shows the fifteen smallest p.

**How the measures hang together**: Spearman correlations between the
structure measures per fly, and a PCA (SVD of the standardized measures) over
the flies that have all of them. A measure that is constant over those flies is
dropped first.

Each section of the Stats text is computed on its own, so an analysis that
fails on a small recording says so and the others still run.

Alternatives considered: a mixed model on log latency (needs a distribution
for censored times; Cox needs none); averaging a fly's Trials first and
testing flies (throws away the censoring); one composite as the primary
metric (the lab has not chosen, and a composite's weights would be ours).

## Consequences

- A DDrop experiment writes `_DDrop_Effects.csv`, and its Project writes
  `<project>_DDrop_Effects.csv`. Neither is read by anything else.
- `Project.replicate_frames(suffix)` stacks one CSV from every replicate with
  an `Experiment` column: the Project's DDrop analyses read the replicates'
  `_Summary_PerTrial.csv` through it.
- The Climbing Index's components are a choice made from the lab's published
  readouts. Change `COMPOSITE` in `ddrop_analysis.py` if the lab prefers others.

## Amendment (2026-12): the replicate follows the Experiment factor

In a Project, the Cox model and log-rank test are stratified by replicate,
and the reached GEE adjusts for it, only while the Project treats each
experiment as a factor (ADR-0005 amendment, 2026-12) and the replicate can be
told apart from the treatment; otherwise the trials are pooled, and the
output says why. The GEE reports the joint Wald test of the replicates'
terms, whether the experiments differ; a stratified Cox model has none to
give. The effects table, the Climbing Index and the structure pool the flies
as before.
