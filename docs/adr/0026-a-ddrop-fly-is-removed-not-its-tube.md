# A DDrop fly is removed, not its tube

Amends ADR-0010 (experimenter-declared region removal) and ADR-0021 (one
replicate's removals in the QC Viewer) for a DDrop Experiment. Answers the
removal question ADR-0025 left open.

## Context

The unit of a DDrop Experiment is the fly, and a fly changes tube from trial
to trial (ADR-0022, ADR-0025): in the lab's design, fly 1 was in T0 in trials
2, 8 and 14, and in another design a fly could be in T0, then T5, then T11.
Removal was still by region: ticking T0 took T0 out of every trial, so it took
out every fly that was ever in T0, and never all of a fly that moved. A dead
or escaped fly, a fly the tracking lost, is what the experimenter sees and
wants out. The QC Viewer showed one tracker at a time, so it could not show a
fly's trials together.

## Decision

**The QC Viewer removes flies.** For a DDrop Experiment the **Removed regions**
card gives way to **Removed flies** (Scott, 2026-12-08): one row per fly of the
recording, with its treatment and the tube it was in in each trial
(`T0 in 2, 8, 14`), a **Remove** box and a **Reason**. A tube the design leaves
unassigned is a fly of its own (`trial4-T_1`) and has its row too. Selecting a
row draws the fly's climbs in the **Fly — climbs** tab: its height in the tube
over each trial, one line per trial (three for the lab's three drops), with
the 25, 50, 75 and 90% heights dashed. Selecting a tracker in the table above
selects its fly. **Save removed flies** writes them and re-applies the
exclusions to the loaded experiment, as Save removed regions does.

**The same file, a second section.** The flies are declared in the replicate's
`removed_regions.yaml`, beside its regions:

```yaml
removed_regions: {}
removed_flies:
  "5": tracking lost in trial 8
  A: died
```

One file stays the one place the experimenter's removals live (ADR-0010). A
file with flies always states `removed_regions:`, even empty, so a reader that
knows only regions, LabData's or an older pyTrack, finds no region in it and
never reads the flies as one. Every writer of regions keeps the flies, and the
file is deleted only when both sections are empty.

**A removed fly leaves every trial it was in**, whichever tube: each of its
trackers is excluded with `Removed: <reason>`. A DDrop `_Excluded.csv` gains
`Fly` and `Trial` columns, and the exclusion notes count flies and their
tube-trials (`Excluded 1 fly(ies) in 3 tube-trial(s)`). A declared fly that is
in no trial is warned about, never fatal, as an unmatched region is. A region
removal still works and still takes its tube from every trial; the Hub's
**Removed regions…** window and a Removal Sheet still write regions only.

**Re-run needed** compares the declaration with the saved `_Excluded.csv` by
content, as before: every removal row must be explained by a declared region
or a declared fly, and every declaration must have rows.

## Consequences

- `removals.read_removed_flies`, `update_removed_flies` and `write_removals`'s
  `flies` argument; `Experiment.read_removed_flies`; the
  `apps/_removed_flies_panel.py` panel; `ddrop.fly_trials` and
  `ddrop_analysis.fly_climb_figure`.
- No other type has flies to remove: `Experiment.read_removed_flies` reads
  them only for a DDrop Experiment.

**For LabData:** `removed_regions.yaml` (SOURCE_FORMATS, "removed_regions.yaml")
can now hold a `removed_flies:` section, `{fly id: reason}`, beside
`removed_regions:`, for a DDrop recording. A file with it always has
`removed_regions:` too (possibly `{}`), so the current reader stays right
about regions. For a DDrop run, whose units are the flies of `trials:`
(ADR-0025), each fly named there is an exclusion of that fly with its reason.
A fly id is text as written (`"5"` is quoted by the writer).

**For the Lab Hub:** in a DDrop analysis the QC Viewer's card is **Removed
flies**, not **Removed regions**, and its button **Save removed flies**. The
wizard text that says to tick a region on the **Removed regions** card
(`wizard-track-make-analysis.md`, "Removing regions in an analysis") is right
for every other type; for DDrop it is a fly on **Removed flies**.
