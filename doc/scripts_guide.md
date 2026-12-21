# PyTrackingAnalysis — Scripts & the Script Editor

Scripts are saved, re-runnable analysis recipes. Instead of clicking the same
sequence of Hub buttons for every experiment, you record the sequence once —
as an ordered list of *steps* — and run it with one click, or automatically
across every replicate of a Project.

This guide covers everything about scripts: where they live, how to author
them in the visual Script Editor, what every action does, how they run, and
Project-level scripting (`project.yaml`).

## Table of contents

1. [Concepts](#1-concepts)
2. [Opening the Script Editor](#2-opening-the-script-editor)
3. [The editor, pane by pane](#3-the-editor-pane-by-pane)
4. [Building your first script](#4-building-your-first-script)
5. [Action reference](#5-action-reference)
6. [Faceting: how `facet` and `cutoffs` work](#6-faceting-how-facet-and-cutoffs-work)
7. [Running scripts](#7-running-scripts)
8. [Project scripts (two-level scripting)](#8-project-scripts-two-level-scripting)
9. [The YAML behind it all](#9-the-yaml-behind-it-all)
10. [Validation and troubleshooting](#10-validation-and-troubleshooting)

---

## 1. Concepts

- A **script** is a named, ordered list of steps:
  `{name: "...", steps: [...]}`.
- A **step** is one action plus its parameters:
  `{action: run_analysis, params: {facet: true}}`.
- Scripts exist at **two levels** (see `docs/adr/0006`):
  - **Experiment Scripts** use experiment-level actions (load, QC, analysis,
    plots, report) and are stored in an experiment's `tracking_config.yaml`
    under `scripts:` — or, for the replicates of a Project, centrally in the
    Project's `project.yaml` under `experiment_scripts:` (one recipe for
    every replicate, never copied around).
  - **Project Scripts** use project-level actions (validate design, run in
    experiments, project report, publication figures, AI narrative) and
    live in `project.yaml` under `scripts:`. See [§8](#8-project-scripts-two-level-scripting).
- A file can hold **any number of scripts**, each with its own name.
- Steps execute **top to bottom**. State flows through the run: the
  `load_experiment` step sets the current experiment, and every later step
  operates on it. A filter step leaves trackers out for the rest of that
  script, the way a removed region is left out, and lists them in
  `_Excluded.csv` as `Script filter: <why>`; when the script ends the
  experiment is whole again. Filters never touch the data on disk.
- The whole script is **checked before its first step** (§10). A script
  that fails the check runs no step at all.

---

## 2. Opening the Script Editor

There are two routes into the same editor:

- **Experiment scripts** — open the experiment's `tracking_config.yaml` in
  the Config Editor (`pytrack-config` directly, or **Experiment configs…** in
  the Hub's Project panel → **Experiments** card), then click the **scripts
  icon** in its top bar.  (The Hub's **Project design…** button is the *Project*
  editor — it opens `project.yaml`, not a replicate's config.)
- **Project scripts** — click **Edit scripts…** in the Hub's Project panel →
  **Analysis** card.  The editor opens on `project.yaml` with a **level
  switcher** in the top bar: *Project scripts* shows the project-action
  palette; *Experiment scripts* shows the familiar experiment palette editing
  the centrally-held `experiment_scripts:` recipes.

The editor opens as its own window, titled with the YAML file it edits. It is
non-modal, so you can keep the Config Editor and Hub open alongside it. Each
file has one editor at a time: pressing **Edit scripts…** or the scripts icon
again brings the open one forward, so two windows never save over each other.

> The editor reads the YAML's `global.tracking_type` to decide which plot
> actions to offer, and `global.facet_cutoffs` to show inherited cutoff
> defaults — so open it on the same YAML your experiment uses.

---

## 3. The editor, pane by pane

```
┌─────────────┬──────────────────────┬────────────────┐
│   Palette   │        Canvas        │   Inspector    │
│  (actions)  │   (ordered steps)    │  (parameters)  │
├─────────────┴──────────────────────┴────────────────┤
│                YAML preview          [Reload] [Save] │
└──────────────────────────────────────────────────────┘
```

**Top bar — script switcher.** A drop-down of every script in the file, plus
three small buttons: **new** (create a named empty script), **rename**, and
**delete** (with confirmation). A new script cannot be saved until it has a
step, and no two scripts in a file may share a name; **Save** names each
script that breaks either rule, and one with no name. The path bar below shows
the YAML file being edited and an amber `● unsaved changes` indicator when
there are unsaved edits.

**Palette (left).** Every available action as a tile, grouped by category
(Load, QC, Analyze, Plots). Plot actions are filtered to the project's
`tracking_type` — e.g. the *PI* tile only appears for two-choice types.
**Double-click a tile** to append it as a step to the current script.

**Canvas (center).** The script itself: one card per step, in execution
order. Each card shows the action's icon and title, a short summary of its
parameters, and buttons to **move up / move down / delete**. Click a card to
select it and edit its parameters in the Inspector. Cards with invalid
parameters get a red error marker (hover it for the message).

**Inspector (right).** A form generated from the selected action's parameter
schema — spin boxes for numbers, checkboxes for booleans, browse buttons for
paths, plain text fields for comma-separated lists. Grey placeholder text
shows values inherited from the YAML (currently the project's
`facet_cutoffs`). A path field's browse button opens where the field's path
points, and writes the folder you pick relative to the experiment's folder,
with `/` (or `.` for that folder itself). Fields that only apply when a checkbox is on (like
`cutoffs` under `Faceted`) are greyed out when it's off; their values are kept
and restored when you re-enable the checkbox. A value the file holds that is
not one of a drop-down's choices (typed by hand) is shown as it is, marked
"not one of the choices", and kept until you pick another.

**Preview + Save (bottom).** A live YAML rendering of the current script —
exactly what will be written to disk. **Save** writes *all* scripts back into
the YAML the editor is open on — a `tracking_config.yaml`, or the relevant
section of a `project.yaml` (everything else in the file is preserved);
**Reload** re-reads the file. Saving keeps the file's comments; when the
`scripts:` block cannot be replaced on its own and the whole file has to be
written again, the **Saved** message says that its comments and layout were
not kept. When the scripts on show were changed and not
saved, **Reload** asks before dropping the changes, and closing the editor,
or the Hub or Config Editor it was opened from, asks whether to save them
first (**Save**, **Discard** or **Cancel**). Choosing another script in the
drop-down changes nothing in the file.

---

## 4. Building your first script

A typical everyday recipe — load, drop bad trackers, analyse, report:

1. Open the Script Editor, click **new**, and name the script (e.g.
   `full-run`).
2. Double-click **Load experiment** in the palette. Leave the path as `.` -
   it resolves to the Experiment Directory the script runs against.
3. Double-click **Filter trackers by quality**; in the Inspector set
   `min_high_quality` to `0.9`.
4. Double-click **Run Full Analysis**; leave *Faceted* checked and *cutoffs*
   blank to inherit the experiment's `facet_cutoffs`.
5. Double-click **Create PDF Report**.
6. Click **Save**.

The script now appears in the Hub's **Scripts** tile after that replicate is
loaded. If the Hub already had it loaded, click **Reload** in the Scripts
panel to re-read the file.

**Rule of thumb: start standalone experiment scripts with `Load experiment`.**
Steps that need an experiment raise *"no experiment loaded — add a 'Load
experiment' step first"* otherwise. The exceptions are scripts you always run
from the Hub after loading an experiment, and scripts run through
`run_in_experiments`; both receive a pre-loaded experiment.

---

## 5. Action reference

### Load

| Action | Key | Parameters | What it does |
|--------|-----|------------|--------------|
| **Load experiment** | `load_experiment` | `path` (default `.`), `force_preprocessing` (default off) | Loads the experiment from an Experiment Directory (`data/*.xlsx` + `tracking_config.yaml`) and makes it the current experiment for all later steps. `path` of `.` (or blank) resolves to the script's own directory — the loaded experiment's dir, or the replicate being processed in a `run_in_experiments` run. A relative path is read from that directory, written with `/` or `\`, never from the folder the program started in. `force_preprocessing` recomputes cached nearest-neighbour preprocessing. |

### QC / filtering

| Action | Key | Parameters | What it does |
|--------|-----|------------|--------------|
| **Filter trackers by quality** | `filter_by_quality` | `min_high_quality` (0–1, default 0.8) | Leaves out every tracker whose fraction of high-quality frames is below the threshold, for the rest of the script, and lists each in `_Excluded.csv` as `Script filter: …`. Logs how many were kept. Not available for a counter, which has no per-frame quality: the step logs that and leaves every tracker in. |
| **Filter trackers by region** | `filter_by_region` | `regions` (required; a list, or comma-separated, e.g. `T_0, T_1`) | Keeps only trackers in the regions named, matched by name (`T_1` never keeps `T_10`), and lists the others in `_Excluded.csv` as `Script filter: …`. |
| **Run QC** | `run_qc` | — | Runs the quality checks as the Hub's **Run QC** button does: prints the data-quality report and writes `{exp}_data_quality.csv` and the QC plots (`{exp}_qc_*.png`) to `qc/`. |

A filter lasts for the rest of its script: every summary, figure and
statistic written after it leaves the filtered trackers out, and the report
counts them. When the script ends they are brought back, so a button pressed
afterwards sees the whole experiment. A filter that would leave nothing to
analyse stops the script with a message saying which regions the experiment
has. Order matters: filter *before* the analysis steps.  (In the palette the two filters sit under **QC** and **Run
QC** under **Analyze**; they are grouped together here because that is the
order you use them in.)

### Analyze

| Action | Key | Parameters | What it does |
|--------|-----|------------|--------------|
| **Run Full Analysis** | `run_analysis` | `facet`, `cutoffs` | The complete pipeline: experiment summary → QC → summary CSVs → statistics → plots. Mirrors the Hub's Run Analysis button. With `facet` off it is a flat run throughout: no faceted file is written, and the faceted files an earlier run left are removed. |
| **Summarize** | `summarize` | `facet`, `cutoffs` | Writes `{exp}_Summary.csv` and, when faceted, `{exp}_Summary_Facet.csv`. Flat, it removes the faceted summaries an earlier run left, so a Project never pools a stale one. |
| **Run pairwise comparisons** | `run_pairwise_comparisons` | `facet`, `cutoffs` | Treatment-vs-treatment statistics for every metric relevant to the tracking type — or, with a single treatment level, PI and Percentage tested against indifference (0 / 0.5). Faceted runs write `{exp}_Stats.txt`; flat runs on an experiment with time windows write `{exp}_Stats_flat.txt`. A DDrop Experiment, which has no windows, always gets its full statistics: `{exp}_Stats.txt` and `{exp}_DDrop_Effects.csv`. |
| **Create PDF Report** | `create_report` | — | Builds `<folder>_report.pdf`, named for the Experiment Directory, at its root, with a Markdown copy beside it: QC tables, tracker grids, and plots. |

### Plots

One action per plot type; the palette only shows those valid for the
project's `tracking_type`. All take the same `facet` / `cutoffs` pair.

| Action | Key | Available for |
|--------|-----|---------------|
| **PI** | `plot_pi` | `TWOCHOICETRACKER`, `TWOCHOICECOUNTER` |
| **Percentage** | `plot_percentage` | `TWOCHOICETRACKER`, `TWOCHOICECOUNTER` |
| **Transitions** | `plot_transitions` | `TWOCHOICETRACKER` |
| **Total distance** | `plot_totaldistance` | `TRACKER`, `TWOCHOICETRACKER`, `XCHOICETRACKER`, `PAIRWISEINTERACTIONTRACKER` |
| **Adjusted X position** | `plot_adjusted_x_position` | `XCHOICETRACKER` |
| **Interactions** | `plot_interactions` | `PAIRWISEINTERACTIONTRACKER`, `PAIRWISEINTERACTIONCOUNTER` |

When run from the Hub's **Scripts** card, every figure a plot step produces
opens as a tab in the plot dock, unless **Suppress new plot / output tabs** is
checked on the Batch card. It is checked when the Hub opens, and then the
figures are neither shown nor saved (the log says how many were not shown).
Faceted variants get an "(facet)" suffix in the tab title. With nobody
watching — a replicate run by a Project Script's `run_in_experiments`, or a
Batch Run — each figure is saved as `analysis/<exp>_<plot>.png` instead, and
the log names it.

A plot step written for another tracking type (a *PI* step run on a
single-arena recording) is skipped, with a line in the log, and the script
goes on.

---

## 6. Faceting: how `facet` and `cutoffs` work

Every analysis and plot action shares the same two parameters:

- **`facet`** (checkbox) — run the faceted variant, splitting the recording
  into time phases.
- **`cutoffs`** (comma-separated minutes, e.g. `10, 70`) — the phase
  boundaries. `10, 70` creates three phases: 0–10, 10–70, 70+ minutes.

Resolution order at run time:

1. `facet` off → flat (non-faceted) behaviour throughout; `cutoffs` is
   ignored, and no faceted file is written.
2. `facet` on and `cutoffs` blank (an empty field or an empty list) → the
   experiment's own `global.facet_cutoffs` from its YAML is used. (The
   Inspector shows this inherited value as grey placeholder text.)
3. `facet` on and `cutoffs` filled in → those cutoffs are used, but only for
   an experiment on its own whose type has time windows. For a replicate of a
   Project, which is analysed in the windows its config states, and for a type
   without windows (DDrop), the step's cutoffs are ignored with a line in the
   log, and the experiment's own are used.
4. `facet` on but no cutoffs anywhere → the step logs a notice and **falls
   back to flat** — it never fails just because cutoffs are missing.

Leaving `cutoffs` blank is the recommended default: each experiment then
uses *its own* configured cutoffs.

---

## 7. Running scripts

### From the Hub (single project)

The **Scripts** card lists every script in the loaded replicate's own
`tracking_config.yaml` (or the recording's config its `tracking_member.yaml`
names):

- **Run Script** runs the one selected in the drop-down.
- **Run All** runs every script in file order. The experiment state carries
  over from one script to the next (a script without a load step continues on
  whatever the previous script loaded); each script's filters are lifted when
  it ends.

Runs execute on a background thread — the log streams to the **Output** tab in
real time as each step runs, a `Saved:` line a step logs opens that file as a
tab, failures (with tracebacks) also land in the **Errors** tab, and figures
open as plot tabs (see the note under §5 *Plots*).

If an experiment is already loaded in the Hub, a script that has *no*
`load_experiment` step operates directly on it — handy for quick
"filter-and-replot" recipes. A script *with* a load step always reloads
fresh.

### From a Project

The Hub's Project panel → **Analysis** card has its own **Script** picker and
**Run script** button for Project Scripts — including the two built-ins,
**Report pipeline** and **Standard pipeline**.  **Run script** checks the
script first, then unloads the loaded replicate, as **Create report** does,
because the run rewrites the replicates' analysis. It opens no figure tabs:
each replicate's plot steps save their PNGs into its own `analysis/`.  A **Batch Run** runs a designated Project Script
in every Project of a folder; see the user guide §8.5.  See §8 below for the
actions themselves.

### Editing while the Hub is open

The Hub re-reads scripts when the Project is (re)loaded — reopening it from
**Open Project** re-reads it from disk — and the **Scripts** card reads a
replicate's scripts as the replicate loads. After saving experiment scripts
in the Script Editor, **Reload** in the Hub's **Scripts** panel picks up the
changes without reloading anything else.

---

## 8. Project scripts (two-level scripting)

A **Project** (a directory of replicate experiments, see the user guide §3)
has its own scripting level. Project Scripts live in `project.yaml` under
`scripts:` and use **project actions**; they cannot contain experiment steps,
and experiment scripts cannot contain project steps — the two levels meet in
exactly one place, the `run_in_experiments` bridge.

### Project actions

| Action | Parameters | What it does |
|--------|------------|--------------|
| `validate_design` | — | Re-checks every replicate against the project design; fails the script on any mismatch. A cheap guard for the top of a pipeline. The steps after it work on the Project it checked, so a config edited since the run started is read afresh. |
| `run_in_experiments` | `script` (name), `only` (replicate names; blank = all) | Runs a named **Experiment Script** in every replicate — or just the ones named in `only` (see below). |
| `render_publication_figures` | `format` (`svg` / `pdf` / `both` / `png`, default `svg`) | Writes the pooled publication figures to `figures/` from `plot_specs.yaml` — the Plot Editor's settings (saved as you edit), headless. An SVG or PDF gets a 300 dpi PNG of the same figure beside it. Skips itself when the project has no `plot_specs.yaml`. |
| `project_report` | `reports` (per-replicate reports, default on), `skip_analyzed` (default off) | **The whole Create-report button in one step**: analyzes every replicate (with its own report), pools the results into `analysis/`, then builds `<project>_report.pdf`. Nothing needs to run before it. Leave `skip_analyzed` off to match the button, which always re-analyzes; note that a replicate whose removed regions have not reached its saved analysis is re-run even when it *is* on. |
| `generate_ai_narrative` | `provider` (`anthropic` / `openai`), `soft_fail` (default on) | Asks an AI provider to write the project narrative from the Combined Analysis, then builds the project report again with it, as the **AI narrative…** button does. Put it after `project_report`, which removes an earlier narrative. **Soft-fails by default** — a provider error is logged and the script continues. |

### The `run_in_experiments` bridge

`run_in_experiments` takes one parameter — the **name** of an Experiment
Script — and resolves it per replicate:

1. the Project's central **`experiment_scripts:`** section in `project.yaml`
   (author once, runs identically in every replicate), then
2. a script of that name in the replicate's own `tracking_config.yaml`.

Replicates run in order with a `[name]` prefix on every log line. A failing
replicate does **not** stop the others; all failures are summarized when the
script ends. Because each replicate is loaded fresh, the script does *not*
need a `load_experiment` step.

The optional **`only:`** parameter narrows the run to a list of replicate
directory names; blank means every replicate. The Inspector renders it as a
checkable replicate list when the editor is open on a `project.yaml`. A name
matching no replicate is logged and counted in the failure summary while the
run continues — and the Hub pre-checks the script before running, so an
unknown `only:` name (or a script name that resolves nowhere) aborts with a
message before anything runs.

Two more things are refused, by the pre-check and again by the run. Two
Experiment Scripts of one name in `experiment_scripts:` (or in a
replicate's own config) could never be told apart: rename all but one. A
central script whose `load_experiment` step names a fixed folder would
analyse that one folder once per replicate: clear the path, and each
replicate loads itself.

> **Migrating from the old batch mode:** the retired *Batch experiments* mode
> ran a script named `batch` from each sub-folder's own config. That still
> works unchanged through the fallback: give the parent a `project.yaml` with
> the Hub's **Initialize existing directory…** button, then run a Project
> Script containing `run_in_experiments` with `script: batch`.

### The two built-in pipelines

The Analysis card's script picker always offers both built-ins. Neither is
ever written to your yaml, so both always match the shipped default.

**Standard pipeline**

1. `validate_design`
2. `project_report`
3. `render_publication_figures` (SVG)

**Report pipeline**

1. `project_report`
2. `render_publication_figures` (SVG) — dropped for a Project that has no
   `plot_specs.yaml`, so an unattended run never invents uncurated
   default-spec figures

The Report pipeline is the **Create report** button plus curated figures. It
omits the `validate_design` gate on purpose: that would fail Projects
mid-migration and stop an overnight run. Its steps are also what every new
`project.yaml` is seeded with, under the script name `batch`, and that
script, the Project's own, is what a **Batch Run** executes in each Project
unless another script is designated (user guide §8.5). Choose the built-in
in the Batch card's picker to run it instead.

In both, the figure step comes *after* the report: `project_report` is what
analyzes the replicates, and `render_publication_figures` reads their saved
summaries.

Zero authoring gets a complete project run; your own scripts appear alongside
the built-ins in the picker.

> **Retired actions.** `run_all_analyses` and `build_combined_analysis` used
> to be separate steps. A script action mirrors an Analysis-card button, and
> there is no Run-all or Build-combined button — both are part of what
> **Create report** does — so both actions were folded into `project_report`.
> Scripts you saved before that still run: the retired steps are absorbed
> automatically (and `project_report` takes the position of the first one, so
> a later figure step still finds analyzed replicates). The Script Editor
> flags them so you can delete them.

### Central experiment scripts

`project.yaml`'s `experiment_scripts:` holds experiment-LEVEL scripts at the
project, in the same spirit as the `design:` section: one definition, every
replicate. Edit them in the Script Editor's *Experiment scripts* level — the
palette and validation are exactly the experiment ones (filtered by the
design's experiment type).

```yaml
# project.yaml
design: { ... }
experiment_scripts:
- name: nightly
  steps:
  - action: run_analysis
    params: {}
  - action: create_report
    params: {}
scripts:
- name: full-pipeline
  steps:
  - action: validate_design
    params: {}
  - action: run_in_experiments
    params: {script: nightly}
  - action: project_report
    params: {}
  - action: render_publication_figures
    params: {format: both}
```

---

## 9. The YAML behind it all

The Script Editor is a front-end for a plain YAML structure you can also read
and edit by hand. Scripts live under the top-level `scripts:` key of
`tracking_config.yaml`:

```yaml
scripts:
- name: nightly
  steps:
  - action: load_experiment
    params:
      path: '.'
      force_preprocessing: false
  - action: filter_by_quality
    params:
      min_high_quality: 0.9
  - action: run_analysis
    params:
      facet: true
      cutoffs: ''
  - action: create_report
    params: {}
- name: quick-pi                 # ← a second, ordinary script
  steps:
  - action: load_experiment
    params: {path: '.'}
  - action: plot_pi
    params: {facet: true, cutoffs: '10, 70'}
```

Hand-editing rules:

- `scripts:` is a **list**; each entry needs `name` (string) and `steps`
  (list). A missing name displays as "Untitled".
- Each step needs `action` (one of the keys in §5) and `params` (a mapping;
  `{}` or omitted is fine for actions without parameters).
- Unknown `action` keys and malformed parameter values are caught by
  validation before anything runs (§10).
- Parameters you omit take their defaults. A parameter the action does not
  have is refused by the check (`unknown setting 'x' (its settings: …)`),
  except a setting the step once had and no longer reads, such as
  `qc_cutoff`: that still runs, with a note in the log that it is ignored.
- No two scripts in one `scripts:` list may share a name: a run finds a
  script by its name.
- Saving from the Script Editor rewrites only the `scripts:` key — the rest
  of the YAML (global, regions) is preserved. Deleting the last script
  removes the `scripts:` key entirely.

---

## 10. Validation and troubleshooting

Scripts are validated at three points:

- **In the editor**, continuously: step cards with problems get a red marker,
  and the Inspector shows the messages inline. Some checks (anything
  depending on the tracking type) can only run once an experiment is loaded,
  so they are deferred to run time.
- **By Validate YAMLs**, on the Hub's Project panel: every script of the
  Project, the Experiment Scripts it holds for every replicate, and each
  replicate config's own, by the same check a run makes.
- **At run time**, before any step executes: the whole script is checked —
  a step that is not a mapping, an unknown action, a setting the step does
  not know, a value of the wrong kind (`'Faceted' must be true or false`), a
  choice outside its list, a number outside its range, a required value left
  blank, malformed `cutoffs`. If anything fails, the run aborts with
  `Script validation failed:` and a list like `Step 2: 'cutoffs (minutes,
  comma-sep)' must be whole minutes separated by commas`, and **no steps run
  at all** — a script never executes halfway on a validation error. A step
  that does not apply to the experiment's tracking type is not an error: it
  is skipped with a line in the log.

Common messages and their fixes:

| Message | Fix |
|---------|-----|
| `Script has no steps` | The script is empty — add steps, or delete it. |
| `<action>: no experiment loaded — add a 'Load experiment' step first.` | Put `Load experiment` at the top. (Not needed for scripts run via `run_in_experiments` — each replicate is pre-loaded.) |
| `'cutoffs (minutes, comma-sep)' must be whole minutes separated by commas` | Use e.g. `10, 70` — minutes, integers only. |
| `unknown action '<key>'` | Hand-edited YAML has a typo in `action:` — compare with the keys in §5. |
| `unknown setting '<name>' (its settings: …)` | Hand-edited YAML names a parameter the step does not have — use one of those listed. |
| `'<setting>' must be one of …, not '…'` | A choice outside its list, such as a mistyped `format:` — pick one of those listed. |
| `<n> scripts are named '<name>'`, or `project.yaml holds <n> Project Scripts named '<name>'` | Two scripts in one list share a name — rename all but one. |
| `filter_by_region: no tracker is in …` | The filter would leave nothing — the message lists the experiment's own regions. |
| `run_in_experiments: <rep>: no script named '…'` | Define the script in `project.yaml` `experiment_scripts:` (preferred) or in that replicate's own `tracking_config.yaml`. |
| Script ran but faceted output is missing | No cutoffs anywhere (step blank + no `facet_cutoffs` in the YAML) — the step fell back to flat. Add cutoffs in either place. |

Where to look when something goes wrong: the **Output** tab holds the full
chronological log of the run (each step logs a `── Step i/N: …` header), and
the **Errors** tab collects just the failures and warnings, with tracebacks,
so nothing scrolls out of sight.

**Stuck? Ask Claude.** Press **Chat with Claude…** at the top of the Lab Hub
and tell Claude what you were doing and the message you saw, word for word.
Claude reads the lab's help and guides, explains what the message means and
what to do next, and does the work with you, asking for your folder when the
work needs one. It asks before it saves anything, and it never changes
anything already filed or writes in the Lab Data Store. A Chat needs Claude
Code on the computer, signed in to your own Claude account (see the Lab Hub's
help, Chat with Claude). If it does not help, ask the person who looks after
the lab's software.
