# Valence headlines a Permutation Test; comparisons are factor-aware

## Context

The lab treats Valence PI and Percentage data as non-normal: they are bounded,
often bimodal, and from small plates. It ran its real statistics by hand in R
(`2Choice_Stats.R`): shuffle the PI values, recompute the Welch t, and count
how often the shuffled t reaches the observed one. That script had four bugs:

- It split the pooled values in half whatever the group sizes were, which
  gave the wrong null with unequal groups and dropped a fly when n was odd.
- Its p was one-sided, in a direction set by the alphabetical order of the
  level names.
- It tested Genotype with the sexes pooled.
- Its p could come out as 0.

Meanwhile the app computed p-values in four places: Stats.txt, the report
tables, the Project's pooled and mixed tables, and the publication figure
brackets. All four ran Welch/Tukey on the **flat Treatment label**. A
Sex × Genotype design therefore got a four-arm Tukey, including diagonal pairs
such as `Female, WT` vs `Male, Mutant` that nobody asks about, and the
brackets were recalculated on whatever treatments a Plot Spec showed.

## Decision

**The Permutation Test is the Valence headline, and Welch always runs beside
it.**

- Per Phase, every tested metric (FinalPI, FinalPercentage,
  TotalDistancePerMin) is tested by shuffling treatment labels between flies.
  Every shuffle keeps the real group sizes.
- The statistic is the Welch t, which makes this a studentized permutation
  test, valid when one treatment's flies are more variable than the other's.
- p = (shuffles at least as extreme + 1) / (shuffles + 1), with 100,000
  shuffles and a fixed seed. When there are fewer distinct relabellings than
  that, all of them are enumerated and the p is exact.
- When few relabellings cap the result, the output states the smallest
  achievable p. 3 vs 3 on one Small Arena plate cannot go below 0.1.
- The permutation p alone decides significance. The Welch p, and in a Project
  the mixed-model p, are context.
- We rejected a switch between the two methods: the computation is cheap, and
  a choice of test made after seeing the results is a forking path.

**Comparisons read the design factors.**

- With two or more varying factors, each factor's levels are compared within
  every Stratum of the others, and labels are shuffled only inside the
  Stratum.
- With one factor, the Treatments themselves are compared.
- Three or more levels use **max-T** for the family-wise error rate. The
  parametric column becomes Welch with a **Holm** correction instead of Tukey,
  because Tukey HSD has no one-sided form.
- Correction stops at the comparison: phases, strata and metrics stay
  uncorrected, as everywhere else in the app.

**Replicates are strata.** In a Combined Analysis, labels move only between
flies recorded together, so a plate effect cannot pose as a treatment effect.
This is the non-parametric counterpart of the mixed model. A replicate that
holds a single level is fixed in every shuffle, and the output names it.

**One treatment gets a Sign-Flip Test** of PI against 0 and Percentage
against 0.5. It assumes values are symmetric about the null under no
preference, and it sits beside the one-sample t-test.

**Directional Hypotheses are part of the design.**

- They are declared as `hypotheses: [{expect: "Mutant < WT", phases: [...]}]`
  in `global:`, or in `design.global` for a Project.
- They turn the matching comparisons one-sided: the permutation, Welch and
  mixed-model p alike.
- They cover FinalPI and FinalPercentage, in every Stratum, and only the
  listed phases (the Primary Phase by default).
- They are validated against the factors and the current phase names, and
  hard-validated across replicates as predictions, not as text.
- When the Hub dialog changes a Project's hypotheses, it offers to write them
  into existing replicates. A prediction depends on no replicate's data, and
  without this the Project would refuse to load.
- A per-stratum (`within:`) prediction was deferred until someone needs one.

**One computation, many readers.** `comparisons.py` plans and runs the tests
on one tidy frame layout and caches results by content. Stats.txt, the
report tables and the figure brackets therefore read the same rows. A figure
looks its brackets up, so hiding a level can never change a family, and only
pairs that form an actual comparison get a bracket. `permutation.py` is the
numerics only.

**Valence policy, not tracker policy.** The policy is enabled by
`ExperimentType.permutation_stats` (ADR-0002). A Custom Experiment on the same
two-choice tracker keeps flat Welch/Tukey, because Custom promises no
constraints. Another type can opt in with one line; Paired Open Field could,
shuffling Pairs (ADR-0013).

## Consequences

- Re-running an existing Valence experiment or Project changes its
  statistics:
  - flat Tukey on four labels becomes within-stratum Welch;
  - three-level Tukey becomes Holm;
  - the Significant flag and the highlights follow the permutation p.

  Old reports keep their numbers until they are regenerated.
- A Valence Stats.txt, report table and figure no longer match a Custom run
  on the same data. That difference is deliberate.
- The figure for a Valence experiment with two treatments, one of them
  hidden, draws no p. No single-treatment test was run, and nothing is
  recalculated on what is shown.
- An exact test on small plates can be unable to reach 0.05. The output
  says so rather than letting `p = 0.1` read as "nearly significant".

## Amendment (2026-10-15): the statistic adjusts for replicate

The first version shuffled labels within replicates but computed a **pooled**
Welch t over all flies. That was valid, since the replicate effect sat in the
observed and the shuffled t alike. But between-replicate spread stayed in the
standard error, which cost power when replicates differ in level. On the
Nanchung Project, Baseline movement moved from p = 0.56 to 0.52 once
replicate was adjusted for.

**Decision.** The statistic is now each pair's contrast in
`Value ~ replicate + treatment` (replicate a fixed effect), over a
heteroscedasticity-robust **HC2** standard error.

- **Shuffling is unchanged:** labels still move only within a replicate.
- **One replicate is Welch's t exactly**, so single-experiment results are
  unchanged.
- **It is signed,** so Directional Hypotheses stay one-sided.
- **Speed:** within-replicate shuffles keep every replicate × treatment cell
  count fixed, so (X'X)⁻¹, each cell's leverage and each contrast's weights
  are the same for every relabelling. A shuffle costs a few matrix products.

**The Project's parametric column** becomes the same t on a t distribution,
labelled **Model p**. Its df are Satterthwaite, built per replicate ×
treatment cell, which is Welch–Satterthwaite with one replicate. The mixed
model stays beside it.

**Rejected:**

- **The classic ANOVA F for genotype.** It is t², so it loses the sign and
  with it one-sided tests. Its pooled residual variance also brings back the
  equal-variance assumption the Welch t was chosen to avoid. With 26 v 31 flies
  that alone moved Exposure PI from 0.080 to 0.068.
- **Centring each replicate before a pooled t.** It is not exact when
  treatment proportions differ between replicates, which the model handles.

**Consequence.** A pair never recorded in a shared replicate has no
within-replicate difference to estimate. It is reported as not testable,
instead of the pooled comparison that confounded it with the replicates.

**Also in this amendment.** A prediction's comparison sign may have spaces
around it, so names that hold `>` themselves stay whole:
`Nanchung>Chrimson > WCS>Chrimson`.

## Amendment (2026-12): the Permutation Test follows the Experiment factor

A Project's `experiment_factor:` (ADR-0005 amendment, 2026-12) is on by
default, and then nothing above changes: labels move within replicates and
the statistic adjusts for replicate. Three things are new:

- **Off**, labels are shuffled among every replicate's flies and the
  statistic is the pooled Welch t; the mixed model stays beside it.
- **A pair the replicates cannot separate.** Where each replicate holds
  treatments no other holds (`why_not`), that phase is analysed without the
  replicate and the output says why, as the Lab Hub's plan decides for every
  app (its decision 10). This replaces "reported as not testable" above for
  that case; a comparison whose own groups no replicate holds together, in a
  design that is otherwise connected (a Factor Comparison within one
  stratum), is still not tested.
- **One treatment.** The Sign-Flip Test flips the replicate-adjusted t (the
  mean of the replicates' means over its HC2 standard error), which is the
  one-sample t with one replicate. The t-test beside it pools.

The experiment test, its warning and the corrected figures are ADR-0005's.
