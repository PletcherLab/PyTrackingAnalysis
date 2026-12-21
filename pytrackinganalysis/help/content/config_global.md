# Global settings

The **Global** tab edits the `global:` section of one replicate's `tracking_config.yaml`, plus the top-level `data_folder:` (see **Data folder** below).

The **Experiment type**, **Tracking type**, **Tracking rig** and the design factors are on the **Design** tab; they are described below because they decide which of the settings on this tab apply.

## Experiment type

An **Experiment Type** is a named assay bundle. For example, **Valence Experiment** fixes the tracking type to two-choice tracking, constrains the rig to Arena Max, Colosseum, or Small Arena, requires Light and NoLight counting regions, supplies default phases, and adds Valence-specific quality criteria.

The types are **Valence Experiment**, **Paired Open Field Experiment** (two flies of one treatment per region of an open arena; the Pair is the unit), **DDrop Experiment** (a climbing assay of trials; see **DDrop trials and flies**) and **Custom**. Choose **Custom** when you want the older freeform behavior driven directly by `tracking_type`.

## Tracking type

For Custom experiments, choose the analysis mode that matches the DTrack data:

- `TRACKER` - distance and speed
- `TWOCHOICETRACKER` - preference index, percentage, transitions, distance
- `XCHOICETRACKER` - adjusted X position plus distance
- `PAIRWISEINTERACTIONTRACKER` - proximity interactions plus distance
- `DDROPTRACKER` - the D-Drop Tracker: one file per trial, the fly as the unit (the DDrop Experiment type fixes it)
- `COUNTER`, `TWOCHOICECOUNTER`, `PAIRWISEINTERACTIONCOUNTER` - occupancy-based modes with no continuous identity between frames

The dropdown shows each as a name (**Tracker**, **Two Choice Tracker**, ...) and saves the value above. `CENTROPHOBISMTRACKER` is not offered: no analysis is built for it yet, and loading an experiment set to it stops with "Invalid tracking type". A config that already names it opens on **Centrophobism Tracker (cannot be analysed yet)** and is saved back as it is, unless you choose another type. Centrophobism is measured by the Paired Open Field Experiment instead.

Typed experiments may lock this field because the type owns it.

## Tracking rig

The rig sets calibration defaults such as frames per second and millimeters per pixel. Presets include `small_arena`, `arena_max`, `colosseum`, `obscura`, `movie` and `ddrop` (the DDrop chamber). The `movie` rig has no preset calibration, so `fps` and `mm_per_pixel` are required.

Some Experiment Types constrain the allowed rigs. Valence accepts Arena Max (36 wells), Colosseum (24 or 18 — new configs are laid out with 24) and Small Arena (6 wells); Paired Open Field accepts Small Arena, Arena Max, Colosseum or Movie; DDrop takes only `ddrop`. For Valence the Config Editor can lay out the matching plate automatically. The layout includes the plate's **geometry**, not just its region names: on Arena Max the first 18 wells come out with an **X multiplier** of `-1` because they face the other way. See **Tracking and counting regions** for the full plate.

## Data folder

Leave **Data folder** empty and the experiment reads its recording from its own `data/`, as always. Fill it in to read the recording from another folder instead — for example a locked run folder several studies share. It is saved as `data_folder:` at the top of the file, beside `global:` rather than inside it.

Write the path relative to this experiment's folder, with forward slashes (`../../../../../runs/tracking/2026/R-20261020-asmith-01/data`). An absolute path works, but saving and **Validate YAMLs** note that it is not portable. The folder is only read: `analysis/`, `qc/` and the report are still written here. **From data** on the Tracking regions tab reads the plate from that folder. See **Config file overview** for the full rules.

## Experimental design factors

Define factor names and levels, such as `Genotype: CS, Mutant`. Tracking-region rows then choose one level for each factor. When every factor has a single level (`Genotype: Chr`), the design admits only one treatment, and new tracking-region rows start assigned to it.

In a Project, these factors must match the shared design in `project.yaml`. The replicate config carries the matching values so a single Experiment can still load on its own.

## Facets and phase names

Enable faceted analysis to split the recording by minute cutoffs. `10, 70` creates three windows: `0-10`, `10-70`, and `70+`. Phase names are optional, but if present they must name every window.

The Hub's **Faceted** checkbox, plot buttons, summaries, and pairwise comparisons use the loaded experiment's configured cutoffs.

## Quality criteria

Experiment Types may expose quality knobs:

- **`min_transitions`** - for Valence, flies with fewer transitions than this during the primary phase are excluded from every result and listed in `*_Excluded.csv`; `0` turns the exclusion off.
- **`min_movement`** - for Valence, flies below this movement rate during the first phase are flagged in `LowMovementFlag` but kept in the results; `0` turns the flag off.
- **`min_valid_fraction`** - for Paired Open Field, a Pair tracked (or merged) for under this fraction of the primary phase is excluded, both flies; `0` turns the exclusion off.

## Directional Hypotheses

Shown only for Valence, whose statistics are the Permutation Test. Each row is one prediction made before the data existed. Write it as `Mutant < WT` (mutants prefer Light less), naming levels of one design factor, or as `WT > indifference` for a single treatment. **Phases** lists the phase names it covers, or stays blank for the Primary Phase. A predicted comparison is tested one-sided, for `FinalPI` and `FinalPercentage`, within every level of the other factors. Everything else stays two-sided. Saving is blocked when a prediction names an unknown level, levels of two different factors, or a phase the current cutoffs do not create. In a Project the predictions are part of the shared design. See **Valence statistics**.

## Pairwise analysis

Shown only for a pairwise tracking type (the Pairwise Interaction Tracker or Counter — and so for every Paired Open Field experiment). Leave a field blank to use the default its placeholder states.

- **Proximity and Encounters** — `interaction_distances` (mm; Paired Open Field defaults to 4, 8, 10), `merge_distance_mm` (a lost run bracketed by distances under it is the two flies touching and counts as contact; `0` = never), and the Encounter settings `encounter_hysteresis_mm`, `encounter_gap_s`, `encounter_min_s`.
- **Open field** — `wall_zone_mm` (the wall-contact ring) and the body ellipse used for exploration, `fly_length_mm` × `fly_width_mm`. Centrophobism and exploration take the ROI drawn in DTrack as the arena wall.

A counter has no fly identity between frames, so it shows only the interaction distances and merge distance; Encounters and the open-field measures need the tracker. Settings a tracking type does not use are not written to the file.

## Parameter overrides

Leave overrides blank to use rig defaults. Fill them only when the recording needs a deliberate departure from the preset: `fps`, `mm_per_pixel`, speed windows, walking/sleep thresholds, micro-movement thresholds, or pairwise interaction distances. Pairwise trackers also read `merge_distance_mm`, `encounter_hysteresis_mm`, `encounter_gap_s`, `encounter_min_s`, `wall_zone_mm`, `fly_length_mm` and `fly_width_mm` (see the user guide, §4.1.1).
