# A Project is a marker-file parent of replicate Experiments

## Context

Real studies run the same design several times. The app's unit was one
recording directory (until now called the "project directory"), with a bolt-on
batch mode that ran sibling directories independently and a Combine-summaries
tool that stacked their CSVs. There was no first-class object for "these N
directories are replicates of one design", no combined statistics, no
combined publication figures, and no report above the single recording.

## Decision

- **Identity by marker file.** A **Project** is a directory containing
  `project.yaml`; its **Experiments** (replicates) are auto-discovered as
  immediate subdirectories holding a `tracking_config.yaml` — exactly the
  existing batch layout, upgraded in place by dropping in the marker. A bare
  Experiment directory opened alone keeps working unchanged. We rejected
  inference-only (an innocent folder of unrelated experiments must not
  silently become a Project) and an out-of-tree registry (the Project must
  travel with its data). Terminology shifts accordingly: the single-recording
  unit is now the *Experiment directory*.

  **Amendment (2026-10): the name follows the folder.** `project.yaml` stores
  `name:` only when it differs from the Project folder's own name; absent,
  the Project is named after its folder. Writing the default pinned the name
  at creation, so a `project.yaml` copied into a sibling folder (the natural
  way to start the next line of a screen) wrote every sibling's report and
  pooled CSVs under the original Project's name. A name typed differently in
  Create/Edit Project is still stored — a copied *custom* name still travels,
  which is the one case the marker cannot disambiguate.

  **Amendment (2026-11):** recordings may live outside the Project (ADR-0018).
- **Hard design-match validation.** At Project load, every replicate must
  agree on `experiment_type` and on experimental-design factor names AND
  levels; a mismatch is a load error naming the offender (the ADR-0001
  fail-hard philosophy — pooling by treatment is garbage if levels diverge).
  Region assignments, fly counts, rigs, facet cutoffs, and quality criteria
  may differ; differing cutoffs/criteria are surfaced, not fatal.

  **Amendment (2026-08): `project.yaml` is the design authority.** The
  original decision kept the canonical design implicit (what all replicates
  agree on). It is now explicit: `project.yaml` carries a `design:` section —
  `design.global` holds the shared parameters (experiment type, design
  factors and levels, facet cutoffs and labels, quality criteria, and any
  other global key placed there), and `design.counting_regions` fixes the
  counting-region NAMES in order — and every replicate's *resolved* config is
  hard-validated against it (a config that omits a key the type defaults
  still matches a design stating that default). Aliases and region→treatment
  assignments remain per-experiment. The Create/Edit Project dialog edits the
  design, seeds it from the Experiment Type's defaults, and infers it from an
  existing first replicate when wrapping old directories; Add Experiment
  scaffolds new replicate configs FROM the design, so an empty Project (no
  replicates yet) is now legal. Projects without a `design:` section keep the
  original agreement-based validation.
- **Combined Analysis from filtered summaries, not a mega-arena.** The
  Project stacks each replicate's saved, exclusion-filtered summary CSVs with
  an `Experiment` column (formalizing Combine-summaries into
  `<project>/analysis/`). Re-loading all raw data into one Arena was rejected:
  N× load cost, duplicated exclusion logic, and everything the combined layer
  needs already lives in the summaries.
- **Statistics: pooled tests plus a mixed-model companion.** Primary tables
  use the familiar per-fly policy (Welch/Tukey) on the pooled flies —
  matching what the plots show. Beside them, a linear mixed model per metric
  (treatment fixed effect, experiment random intercept) accounts for
  between-replicate variation; where the two disagree, that divergence is
  itself the finding. Pooled-only (pseudoreplication bait), mixed-only
  (fragile at 2 replicates, mismatched to the pooled dots), and
  experiment-means-as-n (discards fly-level information) were rejected.

  **Amendment (2026-10): a single treatment is tested against
  indifference.** With one treatment level there is no pair to compare, and
  "Not applicable" left single-genotype screens with no inference at all. Yet
  PI and Percentage carry a built-in null — 0 and 0.5 mean no preference
  between the counting regions — so each phase's `FinalPI` / `FinalPercentage`
  is tested against it with a two-sided one-sample t-test (the one-sample
  counterpart of the Welch policy), at both levels: the experiment's
  `*_Stats.txt` and report, and the Project's pooled test beside an
  intercept-only mixed model (experiment random intercept) on the deviation
  from the null — the same pooled + mixed pairing as above. Metrics with no
  natural null (movement, transitions) stay "Not applicable". The test lives
  in one module (`indifference.py`) so Stats.txt, both reports and the
  publication figures' `p = …` label cannot disagree. A phase whose values
  are all identical is reported as untestable rather than as p = 0. The
  mixed-model p shares this section's caveat: with two or three replicates
  its normal approximation is optimistic, so a disagreement with the pooled p
  is the signal, not either number alone.
- **The Project Report uses the publication renderer.** Pooled figures in
  `<project>_report.pdf` come from the plotnine Spec/Style system
  (`plot_specs.yaml` at the project root), so the report shows exactly what
  the paper will — a deliberate, contained exception to ADR-0004's
  "report stays matplotlib", which continues to hold for the per-experiment
  report. Plus the pooled + mixed stats tables (Tests against Indifference
  for a single treatment), a per-replicate health table,
  and an opt-in AI narrative through the existing `ai/` stack (summarizes the
  pipeline's numbers, never computes its own; failures never block the
  report).
- **The Hub becomes project-centric.** Opening a Project shows an Experiments
  table with per-replicate status and a Project card (Run all, Build combined
  analysis, Project report, Plot editor); the Single/Batch radio mode is
  absorbed, and batch tools move into the Project view. The Plot Editor is
  **Project-level only**: `plot_specs.yaml` and `figures/` live at the
  project root; opening a replicate redirects up to its Project, and a
  standalone experiment is refused with guidance.

## Consequences

- Directory contract change: docs, Hub, and wizard speak two levels now;
  existing batch parents upgrade by adding `project.yaml`, and nothing forces
  migration of standalone experiments.
- The combined layer depends on replicates having been analyzed (their
  summary CSVs exist); building it reports which replicates are missing
  rather than silently analyzing them.
- Pooled publication figures gain an optional per-experiment marker (point
  shape) so batch structure can be shown without re-plotting.
- Renaming "project directory" → "Experiment directory" leaves stale wording
  in older notes/history; CONTEXT.md is the authority.

## Amendment (2026-12): the Experiment as a factor

**Context.** Scott asked every Lab App that pools experiments to consider
the experiment "as a fixed effect" in a Project, as an analysis of variance
does with blocks, and to correct for it before pooling and plotting when the
experiments differ (the Lab Hub's `docs/PROJECT_REPLICATES_PLAN.md`, okayed
2026-12-11). The shared parts are pyLabKit's `labkit.project.experiment`.

**Decision.** One option for each Project, `experiment_factor:` at the top
of `project.yaml`, **on by default**, set in Project design… ("Treat each
experiment as a factor"). It is never under `design:` and never enforced on
the replicates: turning it on or off re-runs only the Combined Analysis. A
value that is neither true nor false stops the Project loading. With it on
and two or more replicates (`experiment_factor.py`):

- **The headline has the experiment in its model.** For every type but
  Valence the headline becomes the **Model p**: each pair's contrast in
  `Value ~ experiment + treatment` over an HC2 standard error, on a t
  distribution with Satterthwaite df, Holm-adjusted for three or more
  treatments — the statistic ADR-0017's amendment gave the Valence Project's
  model p. It decides significance. The pooled Welch/Tukey p and the mixed
  model above stay beside it, so the "pooled tests plus a mixed-model
  companion" of this ADR become the context, not the headline. A single
  treatment's Model p is the mean of the experiments' means against the
  null. Valence: ADR-0017's amendment below.
- **Each measure (one metric in one phase) is tested** for a difference
  between the experiments: the joint F of the experiment terms in
  `Value ~ treatment + experiment`. The treatment-by-experiment interaction
  is tested and only ever reported as a warning; no headline model has it.
- **Corrected figures.** Where the experiments differ (p < 0.05) the
  publication figures (Plot Editor, `render_figures`, Project Report) move
  each value to the average experiment, by the experiment's estimated effect
  less the average one; captions say "Corrected for the experiment" or
  "Pooled as measured", with the p. Brackets show the headline p of the
  values as measured. `<project>_Experiment_Factor.csv` holds each measure's
  verdict, and `<project>_Summary_Facet_corrected.csv` (`_Summary_corrected.csv`
  without phases) the corrected values; the tables as measured are unchanged.
- **When the experiment cannot be told apart from the treatment**
  (`why_not`), that measure is analysed without it, and the output says why.

With it off, a Project pools every replicate's flies, as before. A Project of
one replicate is not changed. pyTrack has no Project plot without a model
behind it, so the plan's per-experiment lines (its decision 9) have no place
here.
