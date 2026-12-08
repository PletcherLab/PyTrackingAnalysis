# A design CSV fills the Config Editor; the analysis never reads it

## Context

On 2026-12-07 Scott asked for "an ability to upload a csv file with the
experimental design, like R allows, to avoid having to click on every single
tracking region in a config table." A 36-well plate is 36 dropdowns per
factor. A DDrop recording of 18 Trials of 12 tubes is 216 rows on the new
Trials tab (ADR-0022).

The lab's R code reads an optional `ExpDesign.csv` from the data folder at
load time. For DDrop it has the columns `Run` (the Trial), `TrackingRegion`,
`ObjectID`, `Treatment` and `Fly`. For the other trackers it has
`TrackingRegion`, `ObjectID`, `CountingRegion` and `Treatment`.

## Decision

**The CSV is a way to fill the tables, not a second source of the design.**
The Config Editor's **Import design CSV…** (on the Tracking regions and Trials
tabs) reads a CSV into the tables. The user sees what it will change and
confirms. The config is written only by **Save**, and it stays the only thing
an analysis reads. Nothing looks for `ExpDesign.csv` at load.

`pytrackinganalysis/design_csv.py`, with no Qt, reads two layouts. Headers
are matched ignoring case, spaces and underscores:

- **R's:** `TrackingRegion` and `Treatment`, a comma-list of levels split
  over the declared factors as a config's `experimental_factors` is.
  `ObjectID`, `CountingRegion` and `PIMult` are not read.
- **One column per factor**, named as the factor.

A `Trial` or `Run` column makes each row a tube in a Trial, with `Fly`. Only a
DDrop experiment takes it. Each tube's treatment is the one it has in most of
its Trials (the earliest on a tie), and a Trial that differs keeps its own.
*(Superseded 2026-12-07 by ADR-0025: every row keeps its own levels, and a
DDrop design needs the Trial column.)*
Importing Trials replaces the Trials tab's rows, so fly ids from two sources
cannot collide. Tubes the file does not name keep their treatments; tubes it
names that the table lacks are added. A level the design does not declare is
added to the factor: with a Treatment column, only to a design of at most one
factor, since otherwise the token's factor is ambiguous and the import says
so. Two rows that assign one tube (or one tube in one Trial) differently are
refused.

**Export design CSV…** writes the design as it stands, one column per factor
(and per Trial for DDrop), as a template to fill in a spreadsheet and import.

Alternatives considered: reading `ExpDesign.csv` at load, as R does (two
sources of one design, and the config the Lab Hub and LabData read would no
longer say what was analysed); a CSV only for DDrop's Trials (the 36-well
plate has the same problem).

## Consequences

- No file LabData reads changes: the import writes the same
  `tracking_regions:` and `trials:` the editor always wrote.
- The import adds levels to the design factors. In a Project, the design is
  `project.yaml`'s, and a replicate whose config adds a level is refused at
  load as before. Declare the level in the Project first.
