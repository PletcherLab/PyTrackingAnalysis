# DDrop: a Trial is a file, the fly is the unit

## Context

The DDrop Tracking Type existed only as an enum value and a policy-table row:
no tracker, and loading one raised. The lab's DDrop analysis lives in R
(`../Arena_R_Code`). A DDrop recording is not one long recording: the chamber
of tubes is knocked down again and again, and DTrack writes each drop as its
own `<name>_Data_<N>.csv`, with `Frame` and `MSec` restarting in every file.
The same tubes may be dropped two or three times in a row, so one fly can
appear in several files. Read the way every other tracker reads its data
(all CSVs concatenated), the clock runs backwards at every file boundary and
the Clock Rollback check refuses the recording; worse, nothing would say
which drop a row came from, or which fly.

The R implementation also carries rules this one should not copy: latencies
averaged only over the drops that reached each height (survivor bias, and a
fly's averaged `SecTo50` can exceed its `SecTo75`), lost-tracking rows
counted as positions, a checkpoint past the end of a drop repeating the last
value, and older scripts measuring speed in pixels per second.

## Decision

**A Trial is a file.** The DDrop loader reads each `<name>_Data_<N>.csv` on
its own; N is the trial number. The files need not share the workbook's name
or one another's (the lab's exports do not), two files claiming one number
are refused, and numbers that do not run 1, 2, 3, ... are reported — in the
experiment summary and the log — never refused. Each tube in each Trial is
one `DDropTracker`, named `<region>_<object>_trial<N>` so removals still match
it by region.

**The design maps Trials.** A new top-level `trials:` section of
`tracking_config.yaml`:

```yaml
trials:
  1:
    T0: {fly: 7}
    T1: {fly: 8, experimental_factors: Treated}
  2:
    T0: {fly: 7}
```

A tube a Trial does not name takes its region's treatment from
`tracking_regions` and a fly of its own (`trial<N>-<region>`). Validation
refuses `trials:` outside a DDrop experiment, unknown regions or keys, one fly
in two tubes of a Trial, and one fly with two treatments.
*(Superseded 2026-12-07 by ADR-0025: `trials:` is the whole design; a tube
it does not name is unassigned, and `tracking_regions` stays empty.)*

**The fly is the unit.** `Arena.summarize()` returns one row per fly, the
mean of its Trials, after exclusions (a removed region takes every Trial of
its tube). Every tube of every Trial is in `_Summary_PerTrial.csv`, which
nothing statistical reads — the precedent of the Pair (ADR-0013).

**The measures** (`pytrackinganalysis/ddrop.py`), over the first
`observation_seconds` (default 15) of each Trial, from High-quality frames
only, height measured up from the bottom of the tube's ROI:
`SecFirstSeen`, `FirstSeenY_mm`, `SecTo25/50/75/90` and `Reached<h>`,
`MaxY_mm` (climb above the first-seen height), `Sec<t>_mm` every
`checkpoint_seconds` (default 3), `TotalYDist_mm`, `TotalUpDist_mm`,
`AvgTop10Speed`, plus the base tracker's movement measures in mm/s. Where they
differ from R, on purpose:

- A height never reached counts as the whole observation, with `Reached<h>`
  0, so a fly's average is over all its knock-down Trials and stays in order.
- A fly first seen above 25% of the tube was not knocked down: `StartedHigh`
  is set and its latencies are NA.
- A checkpoint past the end of a short Trial is NA.

**The Experiment Type** `DDrop` (*DDrop Experiment*) fixes `DDROPTRACKER` on
the new `ddrop` rig (0.079 mm/pixel, the R default for the current camera;
overridable, as the older rig was 0.087). It has no phases: `facet_cutoffs`
is refused and the editors hide them. Metric Tiers: primary `AvgSpeed` — the
measure that separated treatments most clearly in the lab's example analysis
(tied with total distance, which it nearly duplicates) — and secondary
`SecTo90`, `SecFirstSeen`, `PercResting`. The choice is provisional until
the lab picks.

Alternatives considered: concatenating the Trials with a synthetic clock
(hides which drop a row came from, and the fly); one Replicate per Trial
(a Trial is one drop of many tubes, and the Project would count drops, not
flies); the drop as the unit (repeated drops of one fly are not independent).

## Consequences

- LabData's description of a tracking recording (`<name>.xlsx` plus one
  `<name>_Data_<N>.csv` per tracking region) is not true of DDrop, where N is
  the Trial and the names may differ. This is a change to a shared contract
  and goes to LabData before DDrop recordings are filed.
- The per-trial design is edited as YAML for now; a trial-by-tube grid in the
  Config Editor is planned. *(Done, 2026-12-07: the Config Editor's Trials tab,
  and a design imported from a CSV, ADR-0024.)*
- The Project's Combined Analysis pools flies across Replicates as for any
  type; DDrop-specific Project analyses (latency survival curves, reached /
  not reached, a composite score) are planned. *(Done, 2026-12-07: ADR-0023,
  for one recording and for a Project.)*
