# A DDrop design is trial by trial

**Followed up 2026-12-08:** the removal left open under Consequences is answered by ADR-0026: a DDrop fly is removed, not its tube, in the QC Viewer's **Removed flies**.

## Context

ADR-0022 kept a DDrop tube's treatment where every other experiment keeps a
region's: in `tracking_regions`, with `trials:` adding the fly and, where a
Trial differed, a treatment of its own. The Config Editor followed: a Trials
tab after Tracking regions, whose blank factor meant "the tube's level", and
an import (ADR-0024) that gave each tube the treatment it had in most Trials.

That is not how a DDrop chamber is used. A tube is a position in the
chamber; between drops its fly is swapped for another, often of another
genotype, so what a tracking region holds is a property of the Trial, not of
the region. In the lab's first recording made with pyTrack (Aiden1:
18 trial files, 12 tubes each) no tube has a treatment of its own. The
Tracking regions tab then asks for a treatment that means nothing, and a
tube-level default silently fills in any Trial the design forgot.

The tab's other columns did not mean anything for DDrop either. The R code
writes `XLocationMultiplier` 1 and `YLocationMultiplier` -1 for every DDrop
tube: the tubes stand upright, DTrack's Y grows down the image and a climb
goes up it. pyTrack's tracker already flipped Y by hand, whatever the config
said, so a config that wrote the R values flipped it twice in any plot that
reads the multiplier.

## Decision

**`trials:` is the whole of a DDrop design.** Each tube in each Trial gets
its fly and its treatment from its own entry. A tube no entry names is
unassigned (left out of the statistics, with the usual warning) and a fly of
its own. Nothing falls back to `tracking_regions`.

**`tracking_regions` says nothing for a DDrop tracker.** The tubes come from
the trial files, so the section is empty (as a new DDrop config already
wrote it) or absent, and validation no longer requires it. A treatment
written there is refused, because it would not be analysed, with a message
that says to give it trial by trial. A location multiplier other than the
fixed ones is refused too.

**The location multipliers are the type's:** X 1, Y -1
(`ddrop.X_LOCATION_MULTIPLIER`, `ddrop.Y_LOCATION_MULTIPLIER`). The
`DDropTracker` keeps `RelY` as DTrack wrote it, like every other tracker,
records the fixed multipliers in its design, and applies Y's where it
measures height. The measures do not change.

**In the Config Editor, the Trials tab takes the place of Tracking regions**
for a DDrop tracker. Its columns are Trial, Tracking region, Fly and one per
design factor. A blank factor is no level, and the "As analysed" column,
which only echoed the row once nothing is inherited, is gone. Beside **Same
flies as the trial before**, **Same treatments as the trial before** copies
each tracking region's treatment with a new fly, so that one Trial's layout
can be carried through every Trial in one press. A config written before
this decision, with treatments under `tracking_regions`, opens with those
treatments in each Trial's rows; saving writes them there and empties
`tracking_regions`.

**A DDrop design CSV needs its Trial (or Run) column.** It gives every row its
own levels; the tube-level majority of ADR-0024 is gone. A CSV without the
column is refused for DDrop with a sentence saying what to add. For every
other experiment type the import is unchanged.

The loader also notes a tube that the design names in a Trial whose file has
no such tracking region (a misspelt name, or a design meant for another
recording). The experiment summary, the report and the config summary count
flies by treatment instead of tracking regions.

**Nothing of Valence's carries over.** The new-Project dialog opens on the
first typed experiment, Valence, and filled its Light and NoLight counting
regions, `min_transitions` 5 and `min_movement` 140 into the design. It only
filled empty fields, so choosing DDrop afterwards kept them: the lab's first
DDrop Project was made with all four. A type chosen now replaces the
previous type's defaults that are still untouched, and keeps what was typed.
`min_transitions` and `min_movement` are switched off and left out of the
design for a type without that criterion (only Valence has one), as the
Config Editor already hid them. A config that still sets them gets a note
that they are ignored, not a refusal: they never changed a result. A Project
resolves its design's values for them through the type, as it already did a
replicate's. Comparing the design's raw 5 with the replicate's resolved
"none" had refused the lab's DDrop Project at load. For a type without the
criterion both sides now resolve to none (not applicable). A design that
still states them loads with a warning, and Edit project then Save drops them.

Alternatives considered: keeping the tube-level fallback and only hiding the
tab (the fallback would still fill in forgotten Trials, now where nobody can
see it); ignoring a treatment written in `tracking_regions` instead of
refusing it (a design silently not applied).

## Consequences

- Supersedes, for DDrop, ADR-0022's "a tube a Trial does not name takes its
  region's treatment" and ADR-0024's tube majority. DDrop configs written
  earlier with tube treatments are refused at load until they are opened and
  saved in the Config Editor, or edited by hand. None had been filed, and
  slices 1 and 2 were on the unmerged `ddrop` branch.
- The Removed and Reason columns live on the hidden Tracking regions tab, so
  removing a DDrop tube (every Trial of it) is now done in
  `removed_regions.yaml` by hand. Removing one tube in one Trial has no form
  yet; `removed_regions.yaml` is LabData's contract and names regions only.
- For LabData: a DDrop config has `tracking_regions: {}`. Its units are the
  flies of `trials:`, each with the levels of its entries. Its tubes are the
  tracking regions in its trial files. This adds to the DDrop change to
  SOURCE_FORMATS.md that ADR-0022 already owes.
- For the Lab Hub: the tracking file-recording wizard tells every recording
  to fill **Tracking regions**. A DDrop recording fills **Trials** instead.
