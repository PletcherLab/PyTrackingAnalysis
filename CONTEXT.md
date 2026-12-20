# PyTrackingAnalysis

Analysis pipeline and desktop UI for insect-tracking data exported from DTrack.
This glossary fixes the domain language; it is not a spec.

## Language

**Batch**:
A directory with at least one Project anywhere beneath it. Discovery is
**recursive and prunes at each Project**: the walk descends until it finds a
Project — `project.yaml` plus at least one Experiment Directory — and never
looks inside one, because a Project's subdirectories are its Experiments by
definition. Projects therefore need not be immediate children, and grouping
folders (`Sept2026/`, `Archive/2025/`) are transparent. A **Member** is
identified by its **path relative to the Batch root** (`Sept2026/ProjA`; a
top-level Project is just `ProjA`), which is what `batch.yaml`, a Removal
Sheet's `project` column, and a Batch Run's target list all name. Only
existing Projects qualify: a **Batch Run** (one execution of
batch mode over a Batch) never creates or upgrades a `project.yaml`, and
directories that are not Projects are skipped with a log line. Purely a
processing convenience: it exists to run many Projects unattended, it is not
itself a Project and holds no analysis outputs of its own, it never pools
results across Projects (each Project has its own design; there is no
cross-Project analysis), and its only product is a per-Project run summary.
Nothing marks a Batch — being one is structural, and a `batch.yaml` at its
root appears only once batch-level scripting is authored, because unlike a
Project a Batch has no authority to declare. A Batch Run executes one
**designated Project Script** in every Project (continue-on-error,
per-Project log prefixes; default: each Project's own `batch` script, seeded
with the Report Pipeline's steps, so zero authoring means "Create report on
every Project"). `batch.yaml` holds that
designation (`script:`) and a
central `project_scripts:` section — one recipe serving every Project without
being copied, the `experiment_scripts:` idea one level up.
_Avoid_: study, collection, batch root (the Batch IS the directory), batch
parent, batch script (there is no third script level — the thing a Batch Run
runs IS a Project Script). Unrelated to the retired batch-over-experiments
mode, and to the Batch Tools dialog removed in 2026-08.

**Project**:
A directory with a `project.yaml` at its root whose immediate subdirectories
holding a `tracking_config.yaml` are its Experiments — replicates of one
design. The `project.yaml`'s `design:` section is the **authority** for the
shared parameters (experiment type, factors and levels, facets, quality
criteria, counting-region names); a Project owns the Combined Analysis, the
project-level `plot_specs.yaml`/`figures/`, and the Project Report. Its name
is its folder's name — `project.yaml` stores a `name:` only when one was
chosen that differs — so a copied `project.yaml` or a renamed folder never
carries a stale name into output filenames.
_Avoid_: batch parent, parent directory

**Experiment Directory**:
One recording's directory — `tracking_config.yaml` (its design, and
optionally an **About**), `data/` (or a **Data Folder** its config names
instead), `analysis/`, `qc/`, its own report — either standalone or as a
replicate inside a Project.
(Formerly called the "project directory".)

**Data Folder**:
The folder an Experiment Directory reads its recording from when its
`tracking_config.yaml` names one with the top-level `data_folder:` key, in
place of its own `data/` — so a study's Project can analyse a recording that
lives, locked, somewhere else (a labdata run) without copying it. Written
relative to the Experiment Directory, with forward slashes
(`../../../../../runs/tracking/2026/R-20261020-asmith-01/data`); an absolute
path works but is warned about as not portable. The folder is only ever
**read**: `analysis/`, `qc/`, the report, the run manifest and every sidecar
are still written in the Experiment Directory, and nothing ever files,
repairs or writes there. The key belongs to that one config — never under
`global:`, never in a Project design, never copied into a new replicate. An
Experiment Directory whose Data Folder is missing, is a file, or competes with
a recording of its own is a Blocked Experiment, never an Unfiled Recording;
two replicates of one Project reading the same folder are one, and the later
in name order is reported as a **duplicate** (ADR-0018).
_Avoid_: data_dir (pyflic's retired key), linked data, external data, data
root

**About**:
The optional top-level `about:` section of an Experiment Directory's
`tracking_config.yaml`: what the recording is, in the person's own words — a
title, the purpose, who ran it, the series it belongs to, the flies (organism,
sex, age at start), the protocol, notes, and for each design factor its kind
and what each level means. Every field is optional, and **no analysis reads
any of it**: no number, report, AI input or "re-run needed" depends on it, and
anything odd in it is a warning, never an error. It belongs to that one
recording — never under `global:`, never in a Project design, never
inherited; a Project only notes when two replicates describe one level
differently, because the Combined Analysis pools levels by name. Replicates
share most of it, so a new one starts from an earlier one's **shared About**
(experimenter, series, organism, sex, age at start, protocol, factors) — never
its title, purpose, notes or `run:`. Another program may write here: a
catalogue that files the recording adds `run:` (its id there — nothing to do
with an analysis run or a Batch Run) and, inside a level's mapping, `term:`,
`label:` and `role:`. The package shows or keeps those and never edits them.
Filled in on the Config Editor's About tab, which is also how a recording is
described before any Project exists (`pytrack-config <folder>`). The module
that knows its shape is a verbatim copy of pyflic's (ADR-0019).
_Avoid_: metadata, annotations (say description); run notes (those are
`<name>_Notes.txt`, typed at Run Analysis and printed on the report —
`about.notes` never is); README

**Unfiled Recording**:
An Experiment Directory whose DTrack export sits loose at its root instead of
inside `data/`, where the loader looks. The data is intact — only its filing
is wrong — so **filing** it (moving the `.xlsx`/`.csv` into `data/`, any other
loose file into `data/extra_files/`, and never a `.yaml`, which at an experiment
root is configuration or declaration) makes it loadable with nothing lost.
Folders filed before 2026-11-26 have `extra_files/` at the root instead.
_Avoid_: malformed, non-compliant, unconverted, needs conversion

**Clock Rollback**:
A DTrack export whose recording clock was set back while the recording ran —
a time-sync service undoing a time-zone or DST mismatch on the tracking PC is
the usual cause. `MSec`, `Time` and `Millisec` all come from that clock, so
they jump backwards together by the size of the adjustment while `Frame`
carries on; every later frame then looks earlier than it is, a Phase can
empty out, and every fly can be excluded for "too few transitions". The
loader refuses such an export by name (`ClockRollbackError`) rather than
analysing it. The fix is a **repair**: `python -m
pytrackinganalysis.clock_repair <experiment>` puts the lost time back into
those three columns from each rollback onwards (snapped to whole hours when
that is what was lost), changes nothing else, and keeps the untouched files
in `data_original/` beside `data/`. A recording read through a Data Folder is
never repaired in place: `--out <new folder>` writes a complete repaired copy
elsewhere, leaves the originals untouched, and the replicate's `data_folder:`
is pointed at the copy. Only elapsed time matters to the
analysis, so absolute wall-clock values after a repair are a reconstruction.
_Avoid_: time drift (drift is gradual; this is a step), corrupt data (nothing
is lost — the frames are intact), negative time

**Blocked Experiment**:
An Experiment Directory a run cannot use as it stands: an Unfiled Recording,
a recording with no `tracking_config.yaml`, a configured directory with no
recording at all, a Data Folder the loader cannot read (missing, a file, or
beside a recording of the directory's own), or a **duplicate** — a second
replicate reading a recording an earlier one already reads. Each reason names
its own fix — file the recording, scaffold the config, supply the missing
data, decide which replicate reads that recording. Blocked is a property of the
Experiment Directory, never of the Project or the Member: a Member with four
healthy replicates and one blocked replicate runs the four. Blocked
Experiments are named before a Batch Run starts and again in its summary —
being reported is the whole point, and a Batch Run is never refused because
of one (a stale folder must not stop ten Projects at 2am).
_Avoid_: invalid project, broken project (nothing is broken — the run just
cannot use it yet), blocked project

**Replicate**:
An Experiment inside a Project. Every replicate's resolved config is
hard-validated against the Project's `design:` section (experiment type,
factors and levels, facets, quality criteria, counting-region names in
order); region→treatment assignments, counting-region aliases, fly counts,
and rigs may differ. New replicates are scaffolded from the design.
A replicate may instead hold a **Member File**.

**Member File**:
`tracking_member.yaml` in a replicate folder, in place of a config: its
`config:` names the recording's own `tracking_config.yaml` where the lab's
catalogue keeps it, and its optional `data_folder:` the data (ADR-0020). The
recording then has one config however many Projects analyse it, and edits
made in the Config Editor go to that config. Inside a Project with a design,
the recording's config gives the description (type, tracking type, rig,
factors, regions) and the design gives every analysis setting.
_Avoid_: link file, shortcut, copy

**Combined Analysis**:
The Project-level results built by stacking each replicate's *filtered*
summaries (exclusions and flags already applied) with an `Experiment` column:
combined summary CSVs, aggregated exclusions, and statistics — pooled
per-fly (per-Pair, for a pairwise tracker) tests (Welch/Tukey, matching the
plots) beside a linear mixed model
(treatment fixed, experiment random) that accounts for between-replicate
variation — or, for a single treatment, a Test against Indifference with the
same pooled + mixed pairing. A Valence Project adds the Permutation Test,
shuffled within replicates, as its headline p. While the Project treats each
experiment as a factor (the **Experiment Factor**), every other type's
headline is the **model p** instead, and the figures are corrected where the
experiments differ.

**Experiment Factor**:
Which replicate (Experiment) a fly came from, as a fixed effect in a
Project's pooled statistics: `experiment_factor:` at the top of
`project.yaml`, on unless it says false, set by **Treat each experiment as a
factor** in Project design…. Never part of the design, so never enforced on
a replicate. On: every headline test has the replicate in its model (no
treatment-by-replicate term); each measure — one metric in one phase — is
tested for a difference between the experiments, with the interaction a
warning only; where they differ (p < 0.05) the figures move each value to
the average experiment and `<project>_Summary_Facet_corrected.csv` holds
those values; where the replicate cannot be told apart from the treatment,
the measure is analysed without it, said so. A Project of one replicate has
none (ADR-0005 amendment, 2026-12; the Lab Hub's
`docs/PROJECT_REPLICATES_PLAN.md`).
_Avoid_: batch effect correction, normalization

**Test against Indifference**:
What a single-treatment experiment gets instead of a between-treatment
comparison: each phase's `FinalPI` tested against 0 and `FinalPercentage`
against 0.5 — the values meaning "no preference between the counting
regions" — with a two-sided one-sample t-test. Reported in `*_Stats.txt`, the
experiment and Project reports, and (one shown treatment, p-value option on)
as `p = …` on the publication figures. Metrics without such a value
(movement, transitions) have none. In a Valence Experiment its
non-parametric partner and headline is the **Sign-Flip Test**: each fly's
distance from the null value has its sign flipped at random, assuming only
that values are symmetric about the null under no preference; same p formula
and layout as the Permutation Test.
_Avoid_: one-sample comparison, vs-zero test

**Permutation Test**:
The non-parametric treatment comparison a Valence Experiment headlines. Per
Phase, each tested metric (`FinalPI`, `FinalPercentage`,
`TotalDistancePerMin`) is compared by shuffling treatment labels between
flies — keeping the real group sizes — and locating the observed
**replicate-adjusted Welch t** in the shuffled distribution: each pair's
contrast in Value ~ replicate + treatment (replicate a fixed effect), over a
heteroscedasticity-robust (HC2) standard error. With one replicate that is
Welch's t exactly. Studentized, not a raw mean difference, so a treatment
whose flies are more variable cannot fake an effect; signed, not an F, so a
Directional Hypothesis keeps its direction. Two-sided unless one is declared;
p = (shuffles at least as extreme + 1) / (shuffles + 1), never 0. Three or
more levels in one comparison use **max-T** (each shuffle keeps its largest
pairwise |t|), the family-wise control Tukey HSD gives; correction stops at
the comparison, so Strata, Phases and metrics stay uncorrected as everywhere
else. In a Combined Analysis each replicate is one more Stratum — labels move
only between flies recorded together, and the replicate term takes its offset
out of the statistic — so a plate effect can neither pose as a treatment
effect nor hide one; a replicate holding a single level is fixed in every
shuffle and named, and a pair never recorded in a shared replicate is not
estimable and not tested. Reproducible to the digit (fixed seed; every relabelling
when there are fewer than the shuffle count), and the output states the
smallest achievable p when that caps the result — 3 vs 3 on one Small Arena
plate cannot go below 0.1.
The permutation p alone decides what is reported as significant, what a
Publication Figure brackets (looked up, never recomputed on the treatments a
Plot Spec shows) and what an AI Summary quotes. The parametric test always
runs beside it so a reader can see the two agree: the same t on a t
distribution (Satterthwaite df; Welch's t-test for one experiment, the
**model p** in a Project), Holm-corrected for three or more levels (replacing
Tukey, which has no one-sided form), plus the mixed model in a Project. Valence policy, not a
two-choice-tracker one: a Custom Experiment on the same tracker keeps flat
Welch/Tukey. Lab practice before this was `2Choice_Stats.R` (ADR-0017).
_Avoid_: simulation test, bootstrap (resampling *with* replacement is a
different method), randomization test (fine in prose, but say Permutation
Test in output)

**Factor Comparison**:
How a Valence Experiment with two or more declared factors is compared: each
factor's levels against each other **within a Stratum** — the flies sharing
every other factor's level — so a Sex × Genotype design asks Genotype within
Female, Genotype within Male, Sex within WT and Sex within Mutant, and never
`Female, WT` vs `Male, Mutant`. A Permutation Test shuffles labels only
inside the Stratum, and the Welch test beside it compares the same two groups.
With one declared factor the Treatments themselves are compared, as for any
other type. The first statistics in the app that read factors rather than
the flat Treatment label (ADR-0017).
_Avoid_: main effect (that pools over the other factor), cell comparison

**Directional Hypothesis**:
An experimenter's advance declaration that one treatment's light preference
is lower (or higher) than another's — `Mutant < WT` — which turns that
comparison's tests one-sided in the declared direction, the Welch test as well
as the Permutation Test. It covers `FinalPI` and `FinalPercentage` together
(higher means more time on Light for both) in the Phases it lists, the Primary
Phase when it lists none; every other metric, phase and comparison stays
two-sided. With declared factors it names levels of one factor and holds in
every Stratum (no sex-specific predictions yet); with three levels, each
predicted pair is its own entry and undeclared pairs stay two-sided in the
same family. A listed Phase that does not exist at the current cutoffs is a
design error, never a silent fall-back to the Primary Phase. Part of the
design (`project.yaml` `design:`, or `global:` for a standalone experiment)
and hard-validated across Replicates, because a direction chosen after seeing
the data is not a hypothesis. A result in the
opposite direction is reported as such, with its large one-sided p. With a
single treatment it is stated against indifference — `WT > indifference`
(prefers Light) — and reaches the t-test and the Sign-Flip Test alike.
Changing a Project's predictions offers to write them into its replicates,
since a prediction depends on no replicate's data (ADR-0017).
_Avoid_: one-tailed test (the test is one-sided *because of* the hypothesis;
say what was predicted), expected direction

**Project Report**:
`<project>/<project>_report.pdf`: pooled publication figures rendered by the
same Plot Spec/Style system the Plot Editor saves, the pooled + mixed
statistics tables (Tests against Indifference for a single treatment), a per-replicate summary table, a table naming every
Excluded Fly across the Project with its reason, and an opt-in AI-written
narrative (same rule as AI Summary: it summarizes, never analyzes).

**Analysis Hub**:
The main app (`pytrack`): a horizontal **tile ribbon** across the
top — three wide **container tiles** (Batch · Project · Experiment, one per
level of the hierarchy; each shows only live status, with a **status
readout** filling the strip to their right: the loaded project and
experiment in words) and, when the Experiment tile is expanded, a
**sub-strip** of five **sub-tiles** beneath it (QC · Analyze · Plots ·
Scripts · AI — the tools that act on the loaded experiment; ADR-0012) — and a
full-width output/plots area below. All controls live in a tile's
**anchored panel** under the ribbon's last row (one open at a time; a
running task greys the cards in place rather than closing the panel).
Tiles never move or hide — an inapplicable tile dims and its panel holds the
fix; the Experiment tile alone is also *inert* while dimmed, since it holds
no fix (nothing loads from it). The **selection names the working container
— a Batch or a Project** —
and does only that one job: selecting a Batch lights the Batch tile and dims
the rest; double-clicking a row in its projects table is an ordinary selection
change down to that Project (no drill-in state, no up-button; ADR-0009). The
Hub is **Project-first**: an experiment is loaded only by
double-clicking its row in the Project panel's replicates table (ADR-0008),
and the Experiment tile reports the loaded experiment (ADR-0012).
_Avoid_: card column (the pre-2026-08 layout), Experiment *panel* (ADR-0008
removed it; the ADR-0012 tile is a group, not a panel), "strip" for the
whole two-row ribbon

**Experiment Script**:
A saved, re-runnable step list of experiment-level actions (run analysis,
plots, report…). Lives in an Experiment's `tracking_config.yaml` `scripts:` —
or, for replicates, centrally in the Project's `experiment_scripts:` section,
where one recipe serves every replicate without being copied into their
configs. Central scripts run only through the bridge (`run_in_experiments`,
broadcast or targeted); the Hub's Scripts tile lists solely the loaded
experiment's own `scripts:`.
_Avoid_: recipe, macro

**Project Script**:
A saved step list of project-level actions (`run_in_experiments`,
`project_report`, `render_publication_figures`,
`generate_ai_narrative`, `validate_design`) in
`project.yaml` `scripts:`. Same shape and visual editor as an Experiment
Script, but a separate action registry — levels cannot mix; the only bridge
is `run_in_experiments`, which runs a named Experiment Script in every
replicate — or, with its optional `only:` list of replicate directory names,
in just those replicates (project-defined first, each replicate's own as
fallback, continue-on-error). A replicate where the name resolves nowhere is
logged, counted in the failure summary, and the run continues; unknown
replicate names and unresolvable script names are flagged by pre-run
validation when a Project is in hand.

**Standard Pipeline**:
A built-in Project Script every Project can run without authoring anything:
validate design → project report → render publication figures. Never written
to `project.yaml`, so it tracks the shipped default.

**Report Pipeline**:
The built-in Project Script matching the Hub's Create report button plus
curated figures: project report → render publication figures (skipped when
the Project has no `plot_specs.yaml`). Preferred over the Standard Pipeline
for an unattended run because it does not gate on `validate_design` (which
would fail Projects mid-migration). Its steps are what every new
`project.yaml` is seeded with, under the name `batch`. Listed beside the
Standard Pipeline in every script picker, Project and Batch alike.
_Avoid_: default batch, batch pipeline

**batch (Project Script)**:
The Project Script named `batch` written into every new `project.yaml` — the
Project's own copy of the Report Pipeline's steps, and what a Batch Run
executes there when nothing else is designated. Named for the job rather than
the built-in it was seeded from, so a reader of the yaml can see what a batch
run will do. Distinct from the legacy `batch` **Experiment** Script
(ADR-0006), which lives under a replicate's `scripts:` or a Project's
`experiment_scripts:` — different level, different key, no collision.
_Avoid_: batch script (ambiguous across the two levels)

**Batch AI Narrative**:
`batch_ai_narrative.md` at the Batch root: an AI synthesis of the Projects'
own `ai_narrative.md` files — results across the batch, compromised designs,
and Projects that lost many flies — deliberately skipping the per-Project
detail that lives one level down. Opt-in per Batch Run. It is a synthesis,
not a pooling: a Batch never combines data across Projects. Because the
default `batch` script rebuilds each Combined Analysis (which deletes that
Project's narrative), Projects without one get a narrative generated first.
The front matter names which Projects the prose actually covers.
_Avoid_: batch summary, combined narrative (nothing is pooled)

**Absorbed Action**:
A project action retired into the one that already does its work —
`run_all_analyses` and `build_combined_analysis` into `project_report`, when
that action became the whole Create-report button. A script action mirrors a
Project-card button, and neither retired action had one. Saved scripts naming
them still run: `absorb_legacy_steps` drops the step (or promotes it to the
replacement, if the script has no `project_report` of its own) and moves the
replacement to the absorbed step's position, so later steps still find
analyzed replicates. The Script Editor flags them for cleanup.
_Avoid_: deprecated action, legacy step

**Experiment Type**:
A named bundle (e.g. Valence, Paired Open Field, DDrop) that selects one Tracking Type and constrains the
rest of an experiment — the allowed rigs, the facets, the required counting
regions, the set of analyses that run, and the report produced. It is the
top-level thing a scientist chooses; everything else is derived or constrained
from it.
_Avoid_: assay, assay type, protocol, template

**Custom Experiment**:
The absence of a chosen Experiment Type — today's freeform mode, where the
config is driven directly by `tracking_type` with no constraints. A config with
no `experiment_type` key IS a Custom Experiment. Selectable explicitly too.
_Avoid_: generic, freeform, none

**Tracking Type**:
The tracker/counter class used to turn raw frames into metrics (e.g.
`TWOCHOICETRACKER`). An Experiment Type selects exactly one Tracking Type. This
is a lower-level, implementation-facing concept than Experiment Type.
_Avoid_: assay type

**Valence Experiment**:
The first Experiment Type. A two-choice light-preference assay: a two-choice
tracker, Light vs NoLight counting regions (in that order), on a Max, Colosseum,
or Small Arena rig (preset calibration only), with the fixed three-phase
structure below.

**Small Arena**:
A 6-well tracking rig (`tracking_rig: small_arena`; regions `T_0..T_5`, no
mirrored wells, preset 0.056 mm/px, frame timing from the DTrack MSec column
like every rig — there is no fps). Four interchangeable physical units exist
in the lab (Red1/Red2/Green1/Green2); the config never names the unit, only
the rig, because all four share one configuration. Valence-eligible with the
standard defaults (Light/NoLight aliases, 10/70 phases, min_transitions 5,
min_movement 140).
_Avoid_: SmallArenas (plural, as a rig name), chamber type (say rig), naming
Red1/Green1 etc. in configs

**Counting Region**:
A named group of raw DTrack region labels (its aliases) that an animal can
occupy. A Valence Experiment has exactly two: **Light** and **NoLight**, in that
order.

**Preference Index (PI)**:
A −1..+1 score of how strongly an animal favours the first counting region over
the second. For a Valence Experiment, Light is region-1, so **positive PI means
light-preference**; the group order is fixed to keep that sign stable.
_Avoid_: preference score

**Phase**:
A named time span within an Experiment Type's facet structure. A Valence
Experiment's phases come from its **default** cutoffs [10, 70] (which the user
may change):
- **Acclimation** — 0–10 min.
- **Experiment** — 10–70 min. The phase the primary result is read from.
- **Cooldown** — 70+ min.
The phase names apply only while the cutoffs are the default; changing them
yields plain minute-range labels instead.
_Avoid_: facet (facet = the generic windowing mechanism; a Phase is a named
facet at the type's default cutoffs); baseline / preference / persistence
(lab shorthand from the R scripts for the same three windows).

**Primary Phase**:
The facet window the headline result — and the Low-Transition Exclusion — is
read from: the second window when there are two or more, else the only one.
Equals the Experiment phase at Valence's default cutoffs.
_Avoid_: middle facet, experiment window

**Low-Transition Exclusion**:
Valence-only inclusion criterion: a fly is kept only if its Transitions count
during the Primary Phase is at least `min_transitions` (yaml `global:` key;
Valence default 5; 0 = off; no data in the window counts as excluded).
_Avoid_: QC filter (data quality is a separate, always-reported concern)

**AI Summary**:
An optional, AI-written narrative (up to one page) of an experiment's analysis,
generated from the report's own content — figures, stats, and summary tables —
by a user-chosen provider (Anthropic or OpenAI). Opt-in per report, and offered
only when a provider API key is configured in `.env`. A failed generation never
blocks the report; the user gets an error message instead. The AI *summarizes*
the pipeline's analysis; it does not perform its own. An AI Summary is a
derivative of a single analysis run: re-running the analysis deletes it, and
the report embeds it only while the saved file exists. It is saved twice: as
`<name>_AI_Summary.txt` (what the report reads) and as `ai_narrative.md`
beside it — a fixed, name-independent filename so every narrative in a tree
is findable with one glob. Both die together.
_Avoid_: AI analysis, AI interpretation

**Excluded Fly**:
A fly removed from the **analysis population** for a recorded reason — absent
from figures, summary measures, statistics, and the summary CSVs, but listed
with its **Reason** in the report's removal table and `<exp>_Excluded.csv`,
and still shown in data-quality output. The reason is a column, not a class:
there is one exclusion list per experiment, and one row per fly, however many
criteria produced it. Today's reasons are the Low-Transition Exclusion, the
Low-Tracking Exclusion and a **Removed Region**; when two apply the reason
string names both, the
experimenter's observation first (`Removed: dead at ~20 min; Low
transitions`), because an observation outranks an inferred rule.
_Avoid_: dropped fly, filtered fly

**Removed Region**:
A tracking region the experimenter declares out of the analysis, with a
free-text reason (default `Undefined`). Only the experimenter can know it —
death, escape, a flooded well, a mis-loaded plate — so it is entered by hand,
never inferred from the data. Declared in **`removed_regions.yaml`** at the
Experiment Directory root: an observation about how the run went, deliberately
outside `tracking_config.yaml`, which is a design specification. The unit is
the **region, not the fly**: every tracker in a removed region becomes an
Excluded Fly, so a well holding two animals loses both. Removal is
all-or-nothing — the whole recording for that region goes, not just the part
after the event, because a dead animal still registers as occupancy in
whichever region it died in and corrupts the fly's numbers throughout. Unlike
the Low-Transition Exclusion it is not an Experiment Type's policy but an
observation about the recording, so it applies to every type, Custom
Experiments included (ADR-0010).
_Avoid_: dead fly (death is one reason among several), bad well, censored

**Removal Sheet**:
`removed_regions.csv` (or `.xlsx`) at a Batch root — or a Project root — whose
`project, experiment, region, reason` rows declare Removed Regions in bulk,
the way lab notes actually arrive: a spreadsheet, authored without the app.
It is a **writer, not an authority**: applying it writes the declarations into
each Experiment's `removed_regions.yaml` and nothing reads it at analysis
time, so a Project carries its own removals wherever it is copied. Applied at
the start of a Batch Run and on an explicit button — never merely by browsing
to a folder — merging into what is already declared, where the standing
declaration wins and a differing reason is reported as a conflict.
_Avoid_: removal manifest, exclusion list (that is `<exp>_Excluded.csv`, an
output)

**Low-Movement Flag**:
Valence-only QC flag: a fly averaging less than `min_movement` mm/min (yaml
`global:` key; Valence default 140; 0 = off; no data counts as flagged) during
the *first* facet window is reported as potentially an issue — never removed
(`LowMovementFlag` column in the summary CSVs, table in the report). An
experiment with more than half of its analysed flies flagged is itself noted
as potentially an issue on the report cover.
_Avoid_: exclusion (a flag never removes a fly), QC filter

**Paired Open Field Experiment**:
The second Experiment Type (`experiment_type: PairedOpenField`). Two flies
of the same treatment share each tracking region, and the experiment asks
both whether they engage socially and whether they are healthy and behaving
normally in an open arena. A pairwise-interaction tracker on a Small Arena,
Arena Max, Colosseum (preset calibration only) or Movie rig (fps and
mm/pixel required); plates are whatever regions the data holds; default
phases [10, 70] as for Valence (ADR-0016).
_Avoid_: social assay, pairwise experiment (pairwise is the Tracking Type),
open field (that name is kept for a future single-fly type)

**Pair**:
The two flies sharing a tracking region in a pairwise-tracker experiment,
and the **unit of analysis** there: the summary CSVs hold one row per Pair,
per-fly measures averaged across its two flies, and every test counts Pairs
(ADR-0013). The flies' own rows are in `_Summary_PerFly.csv`, which nothing
statistical reads. Treatment belongs to the region, so both flies always
share every factor level.
_Avoid_: dyad, couple, partner (the other fly of a Pair is its partner; the
two together are the Pair)

**Merged Frame**:
A frame in which the two flies of a Pair touch and DTrack resolves them as
one blob, losing one fly. Recognised by context: a run of lost frames whose
last valid distance before and first valid distance after are both under
`merge_distance_mm` (default 3 mm). Counted as contact — valid, distance 0 —
and reported as `MergedFraction`. Any other lost run is a genuinely
unknown distance and stays out (ADR-0014).
_Avoid_: occlusion, lost frame (a lost frame is the general case; a Merged
Frame is the lost frame we can account for)

**Encounter**:
One bout of a Pair's flies being within an interaction distance `d`: it
starts below `d`, ends only above `d` + 0.5 mm, survives breaks shorter than
0.5 s, and must last at least 0.5 s. Summarised per `d` as a rate, a mean
duration and a latency. Distinguishes many brief meetings from one long
huddle, which `PercentInteracting` cannot.
_Avoid_: interaction (the time-fraction measure), contact (distance 0 /
Merged Frames)

**Centrophobism Index (CI)**:
A −1..+1 score of how much a fly avoids the open centre of its arena:
P(periphery) − P(centre zone), over its walking frames, where the **centre
zone** is the scaled copy of the arena holding exactly half its area. 0 =
uses the arena uniformly; positive = wall-hugging (the PI's sign
convention). Scale-free, so it compares across rigs; walking-only, so it
does not re-measure activity — flies rest at the wall (ADR-0015).
_Avoid_: thigmotaxis score, wall preference

**Exploration**:
How much of the arena a fly's body has touched. The body is a 2.5 × 1.0 mm
ellipse oriented along the fly's path and swept between frames; coverage is
counted on the pixel raster inside the ROI, for the whole arena and for the
centre zone and periphery separately. **Exploration AUC** is mean coverage
over a window — it keeps separating fast from slow explorers after both have
covered everything (ADR-0015).
_Avoid_: arena coverage grid, percent explored (say Explored Fraction for the
end-of-window value)

**ROI Check**:
Per-region test that the ROI drawn in DTrack matches the physical arena,
because the ROI *is* the wall for centrophobism and exploration:
`ReachGap_mm`, how close both flies come to the ROI edge (0.5th percentile),
flagged beyond ±1 mm. About +0.5 mm is a well-drawn ROI; much more means the
ROI is too big or the pair barely moved, negative means positions outside
it.
_Avoid_: calibration check (calibration is mm/pixel)

**Low-Tracking Exclusion**:
Paired Open Field inclusion criterion: a Pair is excluded when its valid
frames — Merged Frames included — are under `min_valid_fraction` (yaml
`global:`; default 0.8; 0 = off) of the Primary Phase. Acts on the region,
so both flies go; no frames counts as failing (ADR-0016).
_Avoid_: QC filter, low-quality exclusion

**Possibly-Dead Flag**:
Paired Open Field advisory flag: a fly whose positions over the final 20
minutes stay within one body length of their median (99th percentile, so a
glitch frame cannot clear it). Never removes — death is an observation,
declared as a Removed Region once the experimenter confirms it (ADR-0010).
_Avoid_: dead fly (unconfirmed), immobility exclusion

**DDrop Experiment**:
The third Experiment Type (`experiment_type: DDrop`): negative geotaxis. A
chamber of vertical tubes, one fly per tube (each tube a tracking region),
is knocked down and filmed while the flies climb. A DDrop tracker on the
DDrop rig (0.079 mm/pixel, overridable); no phases — `observation_seconds`
(default 15) sets how much of each Trial is measured and
`checkpoint_seconds` (default 3) the climb checkpoints. Every result counts
flies, each fly's Trials averaged; `AvgSpeed` is the primary metric for now
(ADR-0022).
_Avoid_: climbing assay, RING (a different apparatus), geotaxis experiment

**Trial**:
One drop of a DDrop chamber, recorded as its own data file
`<name>_Data_<N>.csv`; N is the trial number the design maps by. Trials are
numbered 1, 2, 3, ... — a gap is reported, never refused. Each tube in a
Trial gets its fly and treatment from the config's `trials:` section, the
whole of a DDrop design (`tracking_regions` stays empty); a tube it does not
name is unassigned, a fly of its own. One Trial holds many tubes, so a Trial
is not a Replicate (one recording folder, all its Trials, is) (ADR-0022,
ADR-0025).
_Avoid_: run (LabData's word for a recording), drop file, replicate

**DDrop Fly**:
The unit of a DDrop Experiment: one fly, dropped in one or more Trials. The
design's `fly:` id ties a tube's Trials together — the same id in several
Trials is the same fly dropped again, which must keep one treatment and one
tube per Trial. The summary CSV holds one row per fly (`Fly_<id>`); every
tube of every Trial is in `_Summary_PerTrial.csv`, which nothing statistical
reads. A Trial in which the fly was first seen above 25% of the tube
(**Started High**) was not a knock-down: its latencies are left out of the
fly's average (ADR-0022).
_Avoid_: tube (the tracking region), animal

**Removed Fly**:
A DDrop Fly the experimenter declares out of the analysis, with a reason: the
DDrop counterpart of a Removed Region, because a fly changes tube between
Trials. Ticked in the QC Viewer's **Removed flies** card and declared under
`removed_flies:` in the same `removed_regions.yaml`; every Trial of the fly
leaves the analysis, whichever tube it was in (ADR-0026).
_Avoid_: removed tube, dead fly

**Tested Measures**:
The DDrop measures compared between treatments and plotted fly by fly,
ticked in the Hub's Analyze panel and saved as `global.tested_measures`
(with a design, in the design and every replicate). Absent, the five focal
measures: `AvgSpeed` (primary), `TotalUpDist_mm`, the climb at the last
checkpoint, `SecFirstSeen`, `SecTo90`. Every other ticked measure is
secondary in the Metric Tier (ADR-0027).
_Avoid_: key metrics, outcome list

**Climbing Index**:
A DDrop Fly's mean signed z-score over `AvgSpeed`, `Sec9_mm`,
`TotalUpDist_mm` and `SecTo90` (negated), the z taken over every assigned fly
in the analysis: above 0 climbs better than the average fly. Exploratory, a
summary for reading the report, never an extra outcome (ADR-0023).
_Avoid_: composite score, climbing score, primary metric

**Design CSV**:
A spreadsheet of the design, one row per tracking region (or, for a DDrop
Experiment, per tube per Trial), that the Config Editor imports into its
tables and exports as a template. The R code's `ExpDesign.csv` is one. The
config stays the only design an analysis reads; nothing looks for the CSV at
load (ADR-0024).
_Avoid_: design file (ambiguous with the config), ExpDesign (R's name only)

**Metric Tier**:
Which of three roles a summary measure plays in a Tracking Type's
statistics: **primary** (tested and headlined), **secondary** (tested,
labelled exploratory) or **descriptive** (in the CSVs, never tested).
P-values are uncorrected at every tier; the tier tells the reader how much
weight a result was designed to carry.
_Avoid_: outcome level, endpoint

**Publication Figure**:
A hand-curated, journal-ready vector figure (SVG with editable text, or PDF)
rendered by plotnine from a Plot Spec + Plot Style and saved under
`<project>/figures/` — distinct from the matplotlib figures embedded in the
PDF report, and always regenerable from the spec.
_Avoid_: report figure, plot export

**Plot Style**:
A named, reusable look shared by every Publication Figure that references it:
figure size, theme, fonts, point/mean styling, and the treatment→color
mapping. Stored in the Project root's `plot_specs.yaml` under `styles:`;
`default_style:` names the one the Plot Editor auto-loads.
_Avoid_: theme (a plotnine theme is one field inside a style)

**Plot Spec**:
One Publication Figure's content decisions — axis labels, facet and treatment
inclusion/order/display names, y-limits, reference line, p-values — plus the name of
the Plot Style it uses. Stored in `plot_specs.yaml` under `plots:`, keyed by
plot id (e.g. `faceted_pi`).
_Avoid_: plot config, settings

**Plot Editor**:
The fourth PyQt6 app (`pytrack-plots`), a **Project-level** tool: opens a
Project, renders a live preview of the pooled figures from the same
Spec+Style that saving uses, and writes the vector Publication Figures.
Every edit reaches `plot_specs.yaml` within about half a second, so what the
Project Report renders is always what the editor shows.
Presentation only — it never alters `tracking_config.yaml`; opening a
replicate redirects up to its Project.
