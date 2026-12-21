# Scripts and Script Editor

Scripts are saved, re-runnable recipes: an ordered list of steps such as load, filter, analyze, plot, and report. They can operate at either the experiment level or the Project level.

## Two script levels

- **Experiment Scripts** use experiment actions. They live in a replicate's `tracking_config.yaml` under `scripts:`, or centrally in a Project's `project.yaml` under `experiment_scripts:`.
- **Project Scripts** use Project actions. They live in `project.yaml` under `scripts:` and can create the Project report (which analyzes every replicate and pools the results), render publication figures, validate the design, and generate Project AI narratives.

The levels do not mix. The bridge is the Project action `run_in_experiments`, which runs a named Experiment Script in every replicate. Its optional `only:` parameter lists replicate directory names to include - blank means all replicates, and when editing a `project.yaml` the editor shows it as a checkable replicate list. A name matching no replicate is logged and counted in the failure summary while the run continues. The Hub also pre-checks a Project Script before running it: an unknown `only:` name, or a script name that resolves nowhere it is asked to run, aborts with a message before anything executes.

## Opening the editor

- For a replicate's Experiment Scripts, open its config in **Config Editor** and click the scripts icon in the top bar.
- For Project Scripts or centrally held Experiment Scripts, use the Hub Project panel's **Edit scripts...** button. The editor opens on `project.yaml` and shows a level switcher. One editor is open per file: pressing the button again brings the open one forward, so two windows never save over each other.

## Editor panes

- **Palette** - available actions, filtered by tracking type where needed. Double-click an action to append a step.
- **Canvas** - ordered step cards with move, delete, and validation markers.
- **Inspector** - parameter form for the selected step. A value that is not one of a setting's choices (typed into the file by hand) is shown as it is, marked "not one of the choices", and kept until you pick another.
- **Preview + Save** - live YAML preview; Save writes the script section back to the same YAML while preserving the rest of the file, its comments included (when it cannot, the message after saving says so). Save refuses a script with no name, a script with no steps, and two scripts of one name, naming each, because a run finds a script by its name. **Reload** reads the file again. When the scripts on show were changed and not saved, Reload asks before dropping the changes, and closing the editor (or the window it was opened from) asks whether to save them first: **Save**, **Discard** or **Cancel**.

A path field's browse button writes the folder you pick relative to the experiment's folder, with `/` (or `.` for that folder itself), so the script still works on another computer.

**Validate YAMLs**, on the Hub's Project panel, checks scripts too: the Project's own, the Experiment Scripts it holds for every replicate, and each replicate config's own, by the same check a run makes before its first step.

## Checked before it runs

Every script is checked as a whole before its first step, and nothing runs when it fails: a step that is not written as `action:` with its settings under `params:`, a step the level does not know, a setting a step does not know, a value of the wrong kind or outside its choices, a number outside its range, or a required value left blank. The message names each step and what is wrong. Settings a step had once and no longer reads (such as `qc_cutoff`) still pass, with a note in the log that they are ignored. A step that does not apply to the experiment's tracking type, such as a two-choice plot on a single-arena recording, is skipped with a line in the log.

## Running experiment scripts

The Hub's **Scripts** tile lists scripts from the loaded replicate's own `tracking_config.yaml` only, read as the replicate loads - centrally held Experiment Scripts never appear there; they run through the `run_in_experiments` bridge. **Run Script** runs the one chosen, **Run All** every one in turn, and **Reload** reads the file again. Each step's lines reach the Output tab as the step runs. A script can begin with **Load experiment**, or it can reuse the experiment already loaded in the Hub. A relative path in **Load experiment** is read from the experiment's folder, with `/` or `\`. Scripts run by `run_in_experiments` receive each replicate pre-loaded, so they usually do not need their own load step; one held centrally whose **Load experiment** names a fixed folder is refused, since it would analyse that folder once per replicate.

- **Filters** (**Filter trackers by quality**, **Filter trackers by region**) leave trackers out for the rest of that script only, the way a removed region is left out: every summary, figure and statistic the script writes leaves them out, and `_Excluded.csv` lists them as `Script filter: <why>`. When the script ends, the experiment is whole again. A filter that would leave nothing stops the script. Regions are matched by name.
- **Plot steps** open a tab for each figure when run from the Scripts tile, unless **Suppress new plot / output tabs** on the Batch panel is ticked (it is when the Hub opens); then the figure is neither shown nor saved. Run in a replicate by a Project Script, where nobody watches, each figure is saved as a PNG into that replicate's `analysis/`, and the log names it.
- **Facet** off is flat throughout: no faceted summary, statistics or plot is written, and faceted summaries left by an earlier run are removed. A step's own **cutoffs** are used only for an experiment on its own whose type has time windows; in a Project, or for a type without windows such as DDrop, they are ignored with a line in the log, and the config's windows are used.

## Running Project scripts

The Project panel's **Script** picker runs Project Scripts from `project.yaml`, listing that file's own scripts first. **Run script** unloads the loaded replicate first, as **Create report** does, because the run rewrites the replicates' analysis. Every Project is created with one already written there, named **`batch`** - the name says what it is for: it is the script a Batch run executes in this Project. It runs: create / update the Project report, then render publication figures. The report step is the whole **Create report** button - it analyzes every replicate and pools the results before building the PDF - which is why it comes first and why nothing else needs to precede it. The figure step skips itself when the Project has no `plot_specs.yaml`, so an unattended run never invents figures nobody curated. Because it lives in the file, you can open it in the Script Editor to see exactly what the default run does, and edit it. This is also what a Batch run executes by default (see the **Batch runs** help topic).

Two built-ins are listed below your own scripts as explicit choices. **Standard pipeline**: validate design, create the Project report, render publication figures. **Report pipeline**: the same, minus the `validate_design` gate.

**Generate AI narrative** writes the narrative and then builds the Project report again with it: put it after the report step, which removes an earlier narrative. Steps after **Validate design** work on the Project it checked.

## Two different scripts named `batch`

The name appears at both levels, and the level tells them apart:

- A **Project Script** named `batch`, in `project.yaml` under `scripts:`, is the default every Project is created with - what a Batch run executes in that Project.
- An **Experiment Script** named `batch`, in a replicate's `tracking_config.yaml` under `scripts:` (or centrally under `experiment_scripts:`), is the legacy name from the retired batch-over-experiments mode.

They never collide: each level reads its own section, and the levels do not mix. The legacy script is still useful for migration - create a Project around the old parent folder, then run a Project Script with `run_in_experiments` and `script: batch`. That action first looks in `project.yaml`'s `experiment_scripts:`, then falls back to each replicate's own `tracking_config.yaml`.
