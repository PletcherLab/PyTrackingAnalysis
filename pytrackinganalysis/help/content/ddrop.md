# DDrop trials and flies

A DDrop recording is a chamber of tubes, one fly per tube, knocked down and filmed while the flies climb. Each drop is a **trial** with a CSV of its own, `<anything>_Data_<N>.csv`, where **N is the trial number**. The design maps trials by that number.

The **fly** is the unit of every result: a fly dropped in several trials is the same fly, and its trials are averaged.

## The Trials tab

The Config Editor shows the **Trials** tab when the tracking type is the D-Drop Tracker. Each row is one tube in one trial. The trials are the trial files in the data folder, plus any the config names or you add. The tubes are the rows of the **Tracking regions** tab.

- **Fly** - the fly's id, a number or a name. Give a tube dropped again the same id as before. Left blank, the tube holds a fly of its own, dropped once.
- **One column per design factor** - a treatment for this trial alone. Left blank, the tube's level from the Tracking regions tab applies.
- **As analysed** - the fly and treatment the analysis will give the row.

The buttons:

- **Same flies as the trial before** - select a row of each trial that re-dropped the chamber, then press it. Every tube of that trial gets the fly it held in the trial before, numbered 1, 2, 3, ... where that trial named none. Select trials 2 and 3 together to make one set of flies of trials 1, 2 and 3.
- **Add trial** - a trial whose file is not in the data folder yet.
- **Clear selected** - blank the selected rows. A trial you added goes once all of its rows are cleared.

A fly keeps one treatment and sits in one tube per trial. Anything else is listed in red under the table, and a typed experiment cannot be saved until it is fixed. Only rows that say something are saved, under `trials:` in `tracking_config.yaml`.

## A design from a CSV

You do not have to click through every tube. **Import design CSV…**, on this tab or the Tracking regions tab, reads a design from a spreadsheet saved as CSV. Two layouts work:

- The lab's R code's `ExpDesign.csv`: `Run` (the trial), `TrackingRegion`, `Treatment` and `Fly`. `ObjectID` is not read.
- One column per design factor, named as the factor: `Trial, TrackingRegion, Fly, Genotype, Diet`.

Without a `Run` or `Trial` column, each row gives one tube its treatment; that works for any experiment type. With one, each row is a tube in a trial. Each tube takes the treatment it has in most of its trials, and the trials that differ keep their own.

Before anything changes you see what the file will do: how many tubes, the treatments, levels it adds to the design, names that are not tracking regions of the recording. Importing trials replaces the trials the tab assigned before. Nothing is saved until you press **Save**.

**Export design CSV…** writes the design as it stands, one column per factor. Fill it in a spreadsheet and import it again.

## What is analysed

Measured per tube per trial: when the fly was first seen, the seconds until it first passed 25, 50, 75 and 90% of the tube, its climb by each checkpoint, and its speed and resting. A height never reached counts as the whole observation. A fly first seen above 25% of the tube was not knocked down, so its latencies are left out.

`AvgSpeed` is the primary metric for now. The report adds the latency to each height (Cox model and log-rank test, clustered by fly), reaching the top, a Climbing Index, how the measures correlate, and every measure compared between every pair of treatments.
