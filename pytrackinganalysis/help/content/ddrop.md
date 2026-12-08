# DDrop trials and flies

A DDrop recording is a chamber of tubes, one fly per tube, knocked down and filmed while the flies climb. Each drop is a **trial** with a CSV of its own, `<anything>_Data_<N>.csv`, where **N is the trial number**. The design maps trials by that number.

The **fly** is the unit of every result: a fly dropped in several trials is the same fly, and its trials are averaged.

## The Trials tab

For the D-Drop Tracker, the Config Editor shows a **Trials** tab in place of **Tracking regions**. A tracking region (tube) holds different flies in different trials, so its design is set trial by trial. Each row is one tracking region in one trial. The trials are the trial files in the data folder, plus any the config names or you add. The tracking regions are the ones in the recording's workbook.

- **Fly** - the fly's id, a number or a name. Give a fly dropped again the same id as before. Left blank, the row holds a fly of its own, dropped once.
- **One column per design factor** - the fly's level. Left blank, the fly has none, and the statistics leave it out.

The buttons:

- **Same flies as the trial before** - select a row of each trial that re-dropped the chamber, then press it. Every tracking region of that trial gets the fly it held in the trial before, with its treatment, numbered 1, 2, 3, ... where that trial named none. Select trials 2 and 3 together to make one set of flies of trials 1, 2 and 3.
- **Same treatments as the trial before** - the same, but with new flies: every tracking region takes the treatment it had in the trial before, and a fly of its own. Set the first trial's treatments, select every row, and press it to give every trial the same layout.
- **Add trial** - a trial whose file is not in the data folder yet.
- **Clear selected** - blank the selected rows. A trial you added goes once all of its rows are cleared.

A fly keeps one treatment and sits in one tracking region per trial. Anything else is listed in red under the table, and a typed experiment cannot be saved until it is fixed. Only rows that say something are saved, under `trials:` in `tracking_config.yaml`. The config's `tracking_regions:` stays empty: a DDrop analysis does not read it.

Every tracking region's location multipliers are fixed, X 1 and Y -1. DTrack's Y grows down the image and a climb goes up it, so nothing is set per region.

An older DDrop config gave each tracking region its treatment under `tracking_regions:`. Opened in the Config Editor, those treatments become each trial's own; press **Save** to write them that way.

## A design from a CSV

You do not have to click through every row. **Import design CSV…** reads a design from a spreadsheet saved as CSV. Two layouts work:

- The lab's R code's `ExpDesign.csv`: `Run` (the trial), `TrackingRegion`, `Treatment` and `Fly`. `ObjectID` is not read.
- One column per design factor, named as the factor: `Trial, TrackingRegion, Fly, Genotype, Diet`.

A DDrop design needs the `Run` or `Trial` column: each row gives one tracking region in one trial its fly and treatment. (Without it, each row gives one tracking region its treatment, which works on the Tracking regions tab of any other experiment type.)

Before anything changes you see what the file will do: the trials, the flies by treatment, levels it adds to the design, names that are not tracking regions of the recording. Importing trials replaces the trials the tab assigned before. Nothing is saved until you press **Save**.

**Export design CSV…** writes the design as it stands, one row per trial and tracking region, one column per factor. Fill it in a spreadsheet and import it again.

## What is analysed

Measured per tube per trial: when the fly was first seen, the seconds until it first passed 25, 50, 75 and 90% of the tube, its climb by each checkpoint, and its speed and resting. A height never reached counts as the whole observation. A fly first seen above 25% of the tube was not knocked down, so its latencies are left out.

`AvgSpeed` is the primary metric for now. The report adds the latency to each height (Cox model and log-rank test, clustered by fly), reaching the top, a Climbing Index, how the measures correlate, and every measure compared between every pair of treatments.
