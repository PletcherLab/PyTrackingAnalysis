# Project YAML

`project.yaml` is the marker file that makes a parent folder a Project. It is also the authority for the shared design every replicate must match.

## What it owns

Typical keys:

```
name: My Study
notes: Optional Project notes.
experiment_factor: true            # optional; true unless it says false
design:
  global:
    experiment_type: Valence
    experimental_design_factors:
      Genotype: [CS, Mutant]
    facet_cutoffs: [10, 70]
    facet_labels: [Acclimation, Experiment, Cooldown]
    min_transitions: 5
    min_movement: 140
    hypotheses:                    # optional Directional Hypotheses (Valence)
    - expect: Mutant < CS
  counting_regions:
  - Light
  - NoLight
scripts: []
experiment_scripts: []
```

- **`name`** is optional: without it, the Project's name is its folder's name. It is the display name used in the Hub, combined output filenames (`analysis/<project>_Summary.csv` and the rest), and the Project report (`<project>_report.pdf`). It is written only when you give the Project a name that differs from its folder, so a `project.yaml` copied into another folder, or a renamed folder, takes the folder's name rather than carrying the old one into output filenames.
- **`notes`** are optional and appear near the top of the Project report.
- **`experiment_factor`** is optional, and `true` when absent. It is the tick box **Treat each experiment as a factor** in **Project design...**. On, every pooled statistic has the experiment in its model as a fixed effect, each measure is tested for a difference between the experiments, and where they differ the figures are corrected to the average experiment before pooling. Off, every replicate's flies are pooled as they were measured. See **The Experiment as a factor** below.
- **`design.global`** is the shared global design: experiment type, design factors and levels, facets, phase names, type-specific quality criteria, and any Directional Hypotheses (Valence; see **Valence statistics**).
- **`design.counting_regions`** fixes the treatment-region names and their order. Aliases stay per replicate.
- A **Custom** design (no Experiment Type) also names its **`tracking_type`**, because no type fixes one; **Create project** infers it from the first replicate. A Custom design without one takes the replicates' tracking type, and they must all agree on it.
- **`scripts`** and **`experiment_scripts`** hold the two script levels - see **Scripts sections** below.

Advanced hand-edited keys placed under `design.global` are enforced too. Use that deliberately: if you put a key there, every replicate must resolve to the same value. `experiment_factor` is the exception: it belongs at the top of the file, and is never enforced on the replicates. **Project design...** keeps every key it does not show, in `design:` and in `design.global`.

## The Experiment as a factor

`experiment_factor:` sits at the top of the file, never under `design:`. It is how the Project pools its replicates, not a setting the replicates share, so no replicate carries it and none is checked against it. Turning it on or off asks only for the Combined Analysis again (**Create report** / **Update report**), never for any replicate's analysis.

With it on, and two or more replicates:

- **The headline test has the experiment in its model.** A Valence Project's Permutation Test shuffles labels within each replicate, with the replicate a fixed effect in its statistic (see **Valence statistics**). Every other type's headline becomes the **Model p**: each pair's contrast in `Value ~ experiment + treatment`, the experiment a fixed effect, over a robust standard error. The pooled Welch/Tukey p and the mixed model stay beside it.
- **Each measure is tested for a difference between the experiments.** A measure is one metric in one phase. The test is the experiment's row in `Value ~ treatment + experiment`.
- **When the experiments differ (p < 0.05), that measure's figures are corrected.** Each value is moved to the average experiment: the experiment's own effect, as the model estimates it beside the treatments, is taken away. Units are kept, so a corrected figure reads like one as measured. The figure's caption says **Corrected for the experiment** or **Pooled as measured**, with the p.
- **Whether the treatment's effect differs between experiments is tested too**, and only ever reported as a warning. The models never include that interaction.
- **When the experiment cannot be told apart from the treatment** (each replicate holds treatments no other replicate holds), the measure is analysed without it, and the output says why.

The tables as measured are written as before. Beside them go `<project>_Experiment_Factor.csv`, each measure's verdict, and, when a measure was corrected, a corrected copy of the table the figures are drawn from (see **Outputs**).

A Project of one replicate has no factor, and is not changed. A value that is neither true nor false stops the Project loading, with the reason; **Project design...** shows it ticked, and saving writes `true` or `false`.

## Scripts sections

Two-level scripting lives in `project.yaml`:

- **`scripts`** holds Project Scripts: named step lists of project-level actions (`project_report`, `render_publication_figures`, `generate_ai_narrative`, `validate_design`, `run_in_experiments`). Each mirrors a button on the Project card, so `project_report` is the whole **Create report** sequence — analyze every replicate, pool the results, build the PDF — not three separate steps. (`run_all_analyses` and `build_combined_analysis` were folded into it; older scripts naming them still run, and the Script Editor flags the steps so you can delete them.) Every `project.yaml` is created with one already in it, named **`batch`** and holding the **Report pipeline**'s steps — the default run — so you can read and edit what a Run script or a Batch run will do. Run them from the Project panel's **Script** picker, which lists this file's scripts first, then the built-in **Standard pipeline** and **Report pipeline**; the built-ins themselves are never written to the file. A `project.yaml` with no `scripts:` section is not run by a Batch run unless the run names another script, and **Validate YAMLs** reports it. No two scripts in one section may share a name: a run finds a script by its name, so the Script Editor will not save two, and a run refuses them.
- **`experiment_scripts`** holds centrally managed Experiment Scripts: one recipe serving every replicate without being copied into their configs. They run only through a Project Script's `run_in_experiments` step - in every replicate, or just the ones its `only:` list names. The Hub's Scripts tile lists solely the loaded experiment's own scripts, not these.

Both sections are optional; **Edit scripts...** (the Script Editor) writes them, and other keys in the file are preserved. See the **Scripts and Script Editor** and **Project actions** help topics.

One level up, a Batch has the analogous lazy file: `batch.yaml`, holding the designated Project Script (`script:`) and centrally held Project Scripts (`project_scripts:`). Unlike `project.yaml` it never marks the folder - a Batch is structural, and the file appears only once batch-level scripting is authored. See the **Batch runs** help topic.

## What stays out

Do not put a `tracking_config.yaml` at the Project root. Each replicate directory has its own `tracking_config.yaml` for recording-specific details:

- tracking rig and calibration overrides
- tracking-region treatment assignments
- counting-region aliases from that DTrack export
- replicate-local experiment scripts
- what the recording is (`about:` - its title, purpose, who ran it, the flies, the protocol, and what each factor and level means). It is never part of the design and never compared for errors.

## Validation

When a Project loads, every configured replicate is checked against `project.yaml`.

Hard failures include:

- different Experiment Type
- missing or extra design factors
- different factor levels
- counting-region names out of order
- any enforced `design.global` key resolving to a different value
- different Directional Hypotheses (`hypotheses`) - compared as predictions, so `WT > Mutant` matches `Mutant < WT`, and a replicate predicting what the design does not is refused too. When **Project design...** changes a Project's predictions, it offers to write them into every replicate.

Region assignments, aliases, fly counts, and rigs may differ unless you explicitly enforce them in `design.global`.

One difference is only ever a note: two replicates whose `about:` describes the same factor level differently. The Combined Analysis pools levels by name, so the Project panel, **Validate YAMLs** and the `validate_design` step say so. The Project still loads, and the note is not printed on its report.

## Creating replicate configs

**Experiment configs...**, **Create experiment...** and **Initialize existing directory...** all scaffold `tracking_config.yaml` files from `project.yaml`. The scaffold matches the shared design by construction, but you still need to assign region treatments, check aliases, choose the rig when needed, and add the DTrack export under `data/`. (When every design factor has a single level, the regions the Config Editor adds start assigned to that one treatment.) When the Project already has a replicate, the scaffold is a copy of the *first* one, so its rig and treatments are that recording's, not this one's.

The same validation also runs **before** a config is brought in from outside. **Create experiment...** offers **Copy config from...**, and the chosen file is tested against `design:` exactly as a replicate is at load time. If it would fail, nothing is written and the scaffold stays — a non-conforming replicate would otherwise stop the whole Project from loading. In a legacy Project with no `design:` section, the incoming config is checked against the existing replicates instead. See **Creating experiments**.
