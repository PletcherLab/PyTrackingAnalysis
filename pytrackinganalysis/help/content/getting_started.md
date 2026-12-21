# Getting started

pyTrack analyzes insect-tracking data exported from DTrack. The Hub is now Project-first: a **Project** is a parent directory with a `project.yaml`, and each replicate is an **Experiment Directory** underneath it.

## What you need

1. A **Project directory** with `project.yaml`. This file holds the shared design: experiment type, factors and levels, facets, quality criteria, and counting-region names.
2. One **Experiment Directory** per replicate. Each one has a top-level `tracking_config.yaml` with the rig, tracking-region treatment assignments, counting-region aliases, and optional experiment scripts.
3. A `data/` folder inside each Experiment Directory, containing the DTrack workbook (`.xlsx`) and its `*_Data_*.csv` files.

The pipeline creates `analysis/` and `qc/` folders when it writes results.

## First-time workflow

1. Open the **Analysis Hub** (`pytrack`) and make or open the Project from the **Project -> Create/Load** section. Which button depends on what is already on disk:
   - **Open Project** - the directory and its `project.yaml` both exist.
   - **Create project...** - neither exists yet; you choose where it goes and name it, and the directory is created for you.
   - **Initialize existing directory...** - the directory exists (often with replicate subdirectories already in it) but has no `project.yaml`. It keeps its own name, and the design is inferred from the first replicate that has a config.
2. Check the design in the Project editor. **Project design...** reopens it at any time; if you point at a folder that is already an Experiment Directory, the Hub offers to create the Project on the parent so that experiment becomes a replicate.
3. Add or adopt replicates from the Project panel's **Experiments** card, which mirrors the same three cases one level down: **Create experiment...** for a replicate that does not exist yet, **Initialize existing directory...** for a folder that is already there but has no `tracking_config.yaml` (its loose files are filed into `data/` and `data/extra_files/` on the way), and **Experiment configs...** to create or edit configs in bulk.
4. Finish the new replicate's config. **Create experiment...** asks how: **Edit config...** opens the scaffold in the Config Editor, or **Copy config from...** replaces it with one taken from an experiment that already works — the usual choice for the second and later replicates of a run. A copied config is checked against the project design before it is written, so one that would not conform is refused with the scaffold left in place.
5. In the Config Editor, choose the rig, assign every tracking region to the design factors, and check counting-region aliases. Choosing a rig for a typed experiment lays out its plate for you, geometry included — on Valence + Arena Max the first 18 wells come out with an X multiplier of `-1`. A region left blank is unassigned and its flies are left out of the results; in a design with only one treatment, new regions start assigned to it.
6. Load a replicate by **double-clicking its row** in the Project table. This is the Hub's only experiment-loading path. A replicate that has not been analyzed yet runs QC as it loads and opens the QC Viewer; an analyzed one loads as it is, without running QC again, and the **QC** tile's **Open QC Viewer** and **Run QC** are there when you want them.
7. Run a single replicate from **Analyze -> Run Analysis**, or run the whole study from the Project panel with **Create report**. After the PDF exists, the same button reads **Update report**; both labels analyze every replicate, rebuild Combined Analysis, and write the Project report.

## Describing a recording first

A recording can be described before any Project exists. Run `pytrack-config /path/to/MyRecording` on its folder: the Config Editor opens even when there is no `tracking_config.yaml` yet, and its **About** tab holds a title, the purpose, who ran it, the flies, the protocol and what each factor and level means. Saving writes the config and nothing else. Every field is optional and no analysis reads any of it - see `about` under **Config file overview**. When the recording later becomes a replicate, its description comes with it, and the next replicate can start from it.

Later, when several sibling Projects sit in one folder, the Hub's **Batch** tile can run them all unattended - pick the parent with the Batch panel's **Choose batch folder...** button; see the **Batch runs** help topic.

## Apps

- **Analysis Hub** (`pytrack` / `pytrack-hub`) - day-to-day Project workflow: load replicates, run analyses, view plots, build combined results, run Project scripts and Batch runs.
- **Config Editor** (`pytrack-config`) - structured editor for each replicate's `tracking_config.yaml`, plus the Script Editor for experiment scripts.
- **QC Viewer** (`pytrack-qc`) - per-tracker data-quality table and diagnostic plots for one Experiment Directory.
- **Plot Editor** (`pytrack-plots`) - Project-level publication figures: live preview, Plot Specs and Styles in `plot_specs.yaml`, vector exports to `figures/`.

On Linux, run `pytrack-install-desktop` once per environment to install launcher entries and an icon for all four apps. Without them each app logs `App info not found for 'pytrack-…'` at startup and shows a generic taskbar icon. Re-run it after moving the project or recreating the virtualenv.

Use the **?** buttons next to controls for topic-specific help. The full help browser opens from the Hub's question-mark button at the right end of the Output / Errors row, after **Clear Errors**, and from the top-bar **Help** button in the other apps.

## On Windows and macOS

- **Close results before running again.** On Windows, close a results file (a `*_Summary.csv` in Excel, a report PDF in a viewer) before you run the analysis again: Windows will not let pyTrack replace a file another program has open. The run fails, and its message names the file and says to close it; the Hub's **Errors** tab keeps the full traceback. Whatever stops a task, its message says why on the first line.
- **Folder names every computer can make.** Give Projects and experiment folders names without `< > : " / \ | ? *`, without a trailing dot or space, and not `CON`, `PRN`, `AUX`, `NUL`, `COM1`... or `LPT1`..., so that they open on every computer the lab uses. pyTrack refuses such a name for anything new, on every system, and says why: **Create project...**, **Create experiment...**, the Config Editor's new project, a file saved under a new name. A folder already on disk is taken as it is. Windows and macOS ignore case in names, so never let two names differ only in case.
- **Tables open right in Excel.** Every CSV pyTrack writes is UTF-8 with a byte order mark, so Excel shows `µM` and `°C` as written. In R, read one with `read.csv(path, fileEncoding = "UTF-8-BOM")`.
- **Short paths on Windows.** Windows limits a path to 260 characters unless long paths are turned on. A Project deep inside a long folder, with pyTrack's output names added, can pass that: keep Projects near the top of a drive or share.

## Stuck?

**Stuck? Ask Claude.** Press **Chat with Claude…** at the top of the Lab Hub and tell Claude what you were doing and the message you saw, word for word. Claude reads the lab's help and guides, explains what the message means and what to do next, and does the work with you, asking for your folder when the work needs one. It asks before it saves anything, and it never changes anything already filed or writes in the Lab Data Store. A Chat needs Claude Code on the computer, signed in to your own Claude account (see the Lab Hub's help, Chat with Claude). If it does not help, ask the person who looks after the lab's software.
