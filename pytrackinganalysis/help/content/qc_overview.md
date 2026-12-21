# QC Viewer

Use the QC Viewer to inspect per-tracker data quality before trusting summaries, plots, and reports.

## Opening it

- The Hub opens QC automatically after a replicate that has not been analyzed loads.
- In the Hub, the **QC** tile of the Experiment group opens it on the loaded replicate at any time: press **Open QC Viewer**. **Run QC**, beside it, runs the quality checks again and rewrites the replicate's data-quality table, `qc/<experiment>_data_quality.csv`. The QC plots in `qc/` are written by a load that runs QC and by **Run Analysis**, not by **Run QC**.
- Run `pytrack-qc /path/to/ExperimentDirectory` to open it outside the Hub.

QC is experiment-level. Point it at the directory that contains `tracking_config.yaml` and `data/`.

## Trackers table

Typical columns include `Tracker`, `HighQuality`, `NotFound`, `Indiscernible`, `StartMinutes`, and `EndMinutes`.

Rows are tinted against the experiment's QC cutoff:

- **Green** - passes the cutoff.
- **Yellow** - within the warning band below the cutoff.
- **Red** - fails the cutoff.

The exact thresholds are shown under the table. The filter box (**Filter by tracker name…**) narrows rows by tracker name. The cutoff is the config's `qc_cutoff` when it sets one.

## Diagnostic plots

When it opens, every QC plot in the replicate's `qc/` folder (`*_qc_*.png`) opens as a tab. Select a tracker to update the four tracker tabs:

- **Tracker — XY** - its trajectory, colored by time.
- **Tracker — Distance** - cumulative distance through the recording.
- **Tracker — X/Y(t)** - position timelines.
- **Tracker — Quality** - frame-by-frame quality categories.

The refresh icon in the top bar (*Reload*) reads the replicate again.

## Removed regions

Under the trackers table, one row per tracking region of the replicate's config, with the number of flies the recording has in it (`no data` for an empty well). Tick a region to leave every fly in it out of the analysis and say why; **Save removed regions** writes `removed_regions.yaml` in the replicate's folder and re-filters the loaded experiment. Selecting a tracker selects its region. Closing or reloading with unsaved ticks asks first.

The trackers table keeps showing a removed fly: QC describes the recording, not the analysis population. Saved results change once the replicate is analyzed again. See **Removed regions**.

## Removed flies (DDrop)

A DDrop fly changes tube from trial to trial, so for a DDrop Experiment the card is **Removed flies** instead: one row per fly, with its treatment and the tube it was in in each trial. Select a fly to see its climbs in the **Fly — climbs** tab, one line per trial. Tick it, say why, and press **Save removed flies**: every trial of the fly leaves the analysis. Selecting a tracker selects its fly. See **DDrop trials and flies**.

## Export

**Export data_quality.csv** writes the current table for external review. Running QC from the Hub also writes `qc/<experiment>_data_quality.csv`.
