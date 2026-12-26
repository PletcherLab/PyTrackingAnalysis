# Outputs

pyTrack writes outputs at two levels: per-experiment outputs inside each replicate, and Project outputs at the Project root.

Every `.csv` below is UTF-8 with a byte order mark, the mark that tells Excel the file is UTF-8, so `µM` and `°C` show as written on every computer. pandas reads it without being told; in R, use `read.csv(path, fileEncoding = "UTF-8-BOM")`.

## Experiment outputs

For one loaded replicate, results are written relative to that Experiment Directory.

### `analysis/`

- `*_experiment_summary.txt` - rig, design, quality overview, and per-tracker table.
- `*_Summary.csv` - per-tracker summary statistics after any exclusions.
- `*_Summary_Facet.csv` - the same summaries split by `facet_cutoffs`. A flat run (the Hub's **Faceted** unticked, or a script step with facet off) writes none, and removes the `_Summary_Facet.csv`, `_Summary_Facet_PerFly.csv` and faceted plots an earlier run left, so a Project never pools a stale one.
- `*_Summary_PerFly.csv` and `*_Summary_Facet_PerFly.csv` - for a pairwise tracker (every Paired Open Field experiment), whose summaries are one row per Pair: the individual flies beside them, for inspection only.
- `*_Summary_PerTrial.csv` - for a DDrop Experiment, whose summary is one row per fly with its trials averaged: every tube of every trial.
- `*_Excluded.csv` - every fly left out of the analysis, with a `Reason` column: the experimenter's own removal (`Removed: dead at ~20 min`), the type's own criterion (Valence's low transitions, Paired Open Field's low tracking), or both on one row. While a script's filter step holds, the trackers it left out are listed too, as `Script filter: <why>`.
- `*_Stats.txt` - faceted pairwise comparisons across treatments: Welch's t-test for two, Tukey HSD for more. A phase with only one treatment has nothing to compare, so FinalPI is tested against 0 and FinalPercentage against 0.5 instead, in **Test against indifference** blocks (two-sided one-sample t-test); other metrics say `Not applicable`. A **Valence** experiment instead headlines the **Permutation Test**: each comparison's permutation p, with Welch's p beside it (Holm-adjusted for three or more levels), factors compared within each other's levels, and a Sign-Flip Test for a single treatment. See **Valence statistics**.
- `*_Stats_flat.txt` - the same tests when run without faceting, on an experiment that has time windows; `_Stats.txt` is left as it was. A DDrop Experiment, which has none, always writes its full `_Stats.txt`.
- `*_DDrop_Effects.csv` - DDrop only: every measure compared between every pair of treatments (Welch's t, Cohen's d and a Benjamini-Hochberg q), most significant first.
- `*_plot_*.png` - saved experiment-level figures.
- `*_Notes.txt` - optional run notes entered from the Hub.
- `*_AI_Summary.txt` - optional experiment AI Summary; deleted by the next `run_analysis()`. Its Markdown copy is `ai_narrative.md` (see **AI summary**).
- `.pytracking_run.json` - a hidden marker of the last analysis run: when, with which windows and tracking type, and where the recording came from.
- `made_with.json` - which version of pyTrack made these results, and from what: the version and its commit, the libraries, the settings, each raw file with its size and SHA-256, and the flies you removed. LabData reads it when the analysis is marked done. When part of the results is saved again on its own, that part has a file of its own until the next **Run Analysis**: `made_with_Summary.json` (**Summarize**), `made_with_Stats.json` and `made_with_Stats_flat.json` (**Pairwise**); a flat run writes `made_with_flat.json`.

The experiment PDF report, `<experiment>_report.pdf`, is written to the Experiment Directory root beside `tracking_config.yaml`, named for that directory rather than for the workbook, with a Markdown copy of the same report, `<experiment>_report.md`, and its figures in `<experiment>_report_figures/`. The Hub shows the Markdown copy as a tab in its output panel when the report finishes; it is still written if the PDF cannot be. With only one treatment, its statistics are a **Tests against indifference** table: mean, indifference value, difference and p-value for PI and Percentage in each phase. A Valence report's tables lead with the permutation (or sign-flip) p, which alone decides **Significant**, and start with a sentence naming any Directional Hypotheses.

### `qc/`

- `*_data_quality.csv` - per-tracker fraction of high-quality, not-found, and indiscernible frames.
- `*_qc_*.png` - the QC plots: every tracker's track in one grid (`*_qc_trackers_xy.png`; a DDrop Experiment's climbs, trial by trial, in `*_qc_ddrop_trials.png` instead) and, for an experiment with time windows, movement (and, for two-choice, transitions) by phase. The QC Viewer opens each as a tab.

The QC Viewer also shows per-tracker diagnostic plots when you select a row.

## Project outputs

Project-level outputs are written at the Project root. `<project>` is the Project folder's name, unless `project.yaml` sets a different `name:`.

- `analysis/<project>_Summary.csv` - Combined Analysis: filtered replicate summaries stacked with an `Experiment` column.
- `analysis/<project>_Summary_Facet.csv` - combined faceted summaries, when available.
- `analysis/<project>_Excluded.csv` - excluded flies across replicates.
- `analysis/<project>_Stats.txt` - pooled per-fly tests plus mixed-model p-values that account for replicate-to-replicate variation (for Valence, the permutation p comes first, with labels shuffled within each replicate and the statistic adjusted for replicate, followed by the same model's **Model p** and the mixed-model p). With only one treatment, a **Tests against indifference** section tests PI and Percentage the same two ways: all flies pooled, and an intercept-only mixed model with a per-experiment random intercept (only with two or more replicates). When the Project treats each experiment as a factor (`experiment_factor:`, on by default) and has two or more replicates, every other type's headline is the **Model p** (the experiment a fixed effect), before the pooled and mixed p, and a section **The experiments** says for each measure whether the experiments differ, whether its figures were corrected, and any warning that the treatment's effect differs between experiments. See **Project YAML**.
- `analysis/<project>_Experiment_Factor.csv` - written when the option is on and there are two or more replicates: one row per metric and phase, with `experiment_p` (do the experiments differ), `corrected`, `interaction_p` (does the treatment's effect differ between them), a `note` saying why a measure was analysed without the experiment, and `shifts`, how far each experiment's values were moved.
- `analysis/<project>_Summary_Facet_corrected.csv` (or `<project>_Summary_corrected.csv` for a Project without phases) - written when at least one measure was corrected: the table the figures are drawn from, with each corrected metric moved to the average experiment in the phases where its experiments differ. Every other cell is as measured. The tables as measured are unchanged, and a rebuild that corrects nothing removes an older corrected table.
- `analysis/made_with.json` - which version of pyTrack made the Combined Analysis, and from what, as each replicate's own `made_with.json` says of its results. The raw files are the replicates', each named `<replicate>/<file>`; one with no size and no SHA-256 belongs to a replicate analysed before pyTrack wrote this file.
- `analysis/<project>_AI_Summary.txt` - optional Project AI narrative; deleted by the next Combined Analysis build and then recreated by **AI narrative...** when requested.
- `plot_specs.yaml` - Plot Editor specs and styles.
- `figures/*.svg` and `figures/*.pdf` - pooled publication figures, corrected to the average experiment where the experiments differ (the Plot Editor and the Project report say which, with the p). Each has a PNG of the same figure beside it (`figures/*.png`), for LabData's AI summaries.
- `<project>_report.pdf` - Project Report with pooled figures (each captioned **Corrected for the experiment** or **Pooled as measured** when the Project treats each experiment as a factor), statistics (a **Tests against indifference** table, with pooled and mixed-model p, when there is only one treatment), a table **The experiments**, replicate summary, and any saved AI narrative. In the Hub, **Create report** / **Update report** refreshes all replicate analyses, rebuilds Combined Analysis, and then writes this PDF, a Markdown copy beside it (`<project>_report.md`, figures in `<project>_report_figures/`), and shows the copy as a tab in the output panel.

## Batch outputs

A Batch Run writes only into each Project: their replicates' analyses and the Project-level Combined Analysis, figures, and reports listed above. The Batch folder itself gains at most a `batch.yaml`; there are no batch-level analysis outputs. See the **Batch runs** help topic.

The Hub has no folder-opening buttons: a Project has an `analysis/` of its own *and* one per replicate, so *Open analysis folder* had no single target, and *Open qc folder* was one click on a path the run already logs. Open the folder you want from the paths listed above.
