# PyTrackingAnalysis — User Guide

## Table of contents

1. [Overview](#1-overview)
2. [Environment setup with uv](#2-environment-setup-with-uv)
   - [Windows](#21-windows)
   - [macOS](#22-macos)
   - [Linux](#23-linux)
   - [Working on Windows and macOS](#24-working-on-windows-and-macos)
3. [Directory structure: experiments and Projects](#3-directory-structure-experiments-and-projects)
4. [The tracking\_config.yaml reference](#4-the-tracking_configyaml-reference)
5. [The desktop UI](#5-the-desktop-ui)
   - [Launching the apps](#51-launching-the-apps)
   - [Analysis Hub](#52-analysis-hub-pytrack-hub)
   - [Config Editor](#53-config-editor-pytrack-config)
   - [QC Viewer](#54-qc-viewer-pytrack-qc)
   - [Plot Editor](#55-plot-editor-pytrack-plots)
6. [Running the pipeline from a notebook or script](#6-running-the-pipeline-from-a-notebook-or-script)
7. [Understanding the outputs](#7-understanding-the-outputs)
8. [Projects: replicates and combined analysis](#8-projects-replicates-and-combined-analysis)
9. [Removed regions: excluding flies you observed](#9-removed-regions-excluding-flies-you-observed)
   - [What a removal means](#91-what-a-removal-means)
   - [Declaring a removal](#92-declaring-a-removal)
   - [What a removal does to the analysis](#93-what-a-removal-does-to-the-analysis)
   - [How removals are reported](#94-how-removals-are-reported)
   - [Worked examples](#95-worked-examples)
   - [Rules of thumb](#96-rules-of-thumb)
10. [Quick reference](#10-quick-reference)

> Scripts (saved analysis recipes) and the visual Script Editor have their own
> dedicated guide: **[scripts_guide.md](scripts_guide.md)**.

---

## 1. Overview

PyTrackingAnalysis is a Python pipeline for analysing insect-tracking data exported
from DTrack.  A single configuration file (`tracking_config.yaml`) describes the
experiment — the tracking hardware, the experimental design, and how each physical
tracking region maps to a treatment group.  From that one file the pipeline can
produce summary CSVs, statistical comparisons, publication-quality plots, and a
multi-page PDF report.  Several experiment directories can be grouped into a
**Project** of replicates (§8) with a pooled Combined Analysis, project-level
publication figures, and a Project Report; and any report can carry an
optional **AI-written summary** (§5.2, §6).

There are several ways to drive the pipeline:

| Interface | Best for |
|-----------|----------|
| **Analysis Hub** (`pytrack-hub`) | Day-to-day use; loads experiments and Projects, runs analyses, shows plots in a tabbed dock |
| **Config Editor** (`pytrack-config`) | Authoring `tracking_config.yaml` + visual Script Editor for saved recipes |
| **QC Viewer** (`pytrack-qc`) | Per-tracker data-quality tables + XY / distance / timeline plots |
| **Plot Editor** (`pytrack-plots`) | Project-level publication figures (plotnine, vector SVG/PDF output) |
| **Jupyter notebook** (`Notebooks/SimpleTracker.ipynb`) | Exploratory work; custom plots |
| **Python script / REPL** | Automation; integration with other tools |

---

## 2. Environment setup with uv

In the lab you rarely do this by hand: the **Lab Hub** finds pyTrack in the
Software Folder, builds its environment (**Build its environment**, in the
card's **…** menu) and starts it for you. The Lab Hub's user guide, chapter 2,
"Setting up a computer" (`PletcherLabHub/docs/user-guide/2-running-the-lab-hub.md`),
gives the whole setup. This section is the same thing for pyTrack alone.

[uv](https://docs.astral.sh/uv/) is a fast Python package manager that reads
`pyproject.toml` and locks exact dependency versions.  The project requires
**Python 3.13 or later**; uv fetches it when the computer has none.

What every computer needs:

- **git** and **uv**;
- a **GitHub account with access to the lab's private repositories**.
  pyTrack is built on **pyLabKit**, the lab's shared library, which is
  private, as are the Lab Hub, pyEggs, pyConEx and LabData;
- the **Software Folder**: one folder holding this repository's clone beside
  pyLabKit's, whose folder must be named exactly `pyLabKit`
  (`pyproject.toml` finds it at `../pyLabKit`). The Lab Hub and the other
  apps' clones go in the same folder.

Keep the Software Folder out of any online, synced folder: OneDrive, iCloud
Drive (a Mac's Desktop and Documents too, when iCloud syncs them), Dropbox or
Google Drive. Syncing makes building and running the apps slow, and can lock
or half-sync files. Use `C:\LabSoftware` on Windows and a `LabSoftware` folder
in your home folder on a Mac.

### 2.1 Windows

**Install git and uv**

Install [Git for Windows](https://git-scm.com/download/win), then open
PowerShell and run:

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

Restart the terminal so `uv` is on `PATH`.

**Clone the repositories and create the environment**

```powershell
mkdir C:\LabSoftware
cd C:\LabSoftware
git clone https://github.com/spletcher1/pyLabKit.git
git clone https://github.com/spletcher1/PyTrackingAnalysis.git
cd PyTrackingAnalysis

# Create a virtual environment using the Python version in .python-version (3.13)
uv sync
```

`uv sync` reads `pyproject.toml`, downloads and installs all dependencies into
`.venv\`, pyLabKit included, and is idempotent — safe to run again after
pulling updates.

**Activate the environment (optional — uv run works without it)**

```powershell
.venv\Scripts\Activate.ps1
```

**Run the UI**

```powershell
# With the environment activated:
pytrack                        # Analysis Hub (default entry point)
pytrack-hub                    # Analysis Hub (same as pytrack)
pytrack-config                 # Config Editor
pytrack-qc                     # QC Viewer
pytrack-plots                  # Plot Editor (publication figures)

# Or without activating, using uv run:
uv run pytrack-hub

# With an explicit experiment (or Project) directory:
uv run pytrack-hub "C:\Users\you\Experiments\Trial1"
```

> **PyQt6 note on Windows:** If a "platform plugin not found" error appears,
> install the Visual C++ Redistributable from Microsoft's website, then retry.

---

### 2.2 macOS

**Install git and uv**

git comes with Apple's Command Line Tools: run `xcode-select --install` once
if `git --version` asks for them. Then:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Restart the terminal (or run `source ~/.zshrc` / `source ~/.bash_profile`).

**Clone the repositories and create the environment**

```bash
mkdir -p ~/LabSoftware
cd ~/LabSoftware
git clone https://github.com/spletcher1/pyLabKit.git
git clone https://github.com/spletcher1/PyTrackingAnalysis.git
cd PyTrackingAnalysis
uv sync
```

**Activate the environment (optional)**

```bash
source .venv/bin/activate
```

**Run the UI**

```bash
# With environment activated:
pytrack                        # Analysis Hub (default entry point)
pytrack-hub                    # Analysis Hub (same as pytrack)
pytrack-config                 # Config Editor
pytrack-qc                     # QC Viewer
pytrack-plots                  # Plot Editor (publication figures)

# Without activating:
uv run pytrack-hub

# With an experiment (or Project) directory:
uv run pytrack-hub /path/to/Trial1
```

> **macOS display note:** PyQt6 draws with macOS's own windowing; XQuartz is
> not needed.  The same build runs on Apple silicon and Intel Macs.

---

### 2.3 Linux

**Install git and uv**

Install git from your distribution (`sudo apt install git`,
`sudo dnf install git`), then:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
# Or via pip if curl is unavailable:
pip install uv
```

Restart the terminal or run `source ~/.bashrc`.

**Install system Qt dependencies (if missing)**

On Debian/Ubuntu:

```bash
sudo apt install libxcb-cursor0 libxcb-xinerama0 libxkbcommon-x11-0
```

On Fedora/RHEL:

```bash
sudo dnf install xcb-util-cursor libxkbcommon-x11
```

**Clone the repositories and create the environment**

```bash
mkdir -p ~/LabSoftware
cd ~/LabSoftware
git clone https://github.com/spletcher1/pyLabKit.git
git clone https://github.com/spletcher1/PyTrackingAnalysis.git
cd PyTrackingAnalysis
uv sync
```

**Activate the environment (optional)**

```bash
source .venv/bin/activate
```

**Run the UI**

```bash
pytrack-hub                          # Analysis Hub
uv run pytrack-hub                   # works from any directory
uv run pytrack-hub /path/to/Trial1   # open a specific project
uv run pytrack-config                # Config Editor
uv run pytrack-qc /path/to/Trial1    # QC Viewer
uv run pytrack-plots /path/to/MyStudy  # Plot Editor (a Project)
```

> **Headless / SSH note:** PyQt6 requires an X11 or Wayland display.  If running
> over SSH, forward the display with `ssh -X` or use a VNC/RDP session.  For fully
> headless processing, use the Python API (§6) instead — its legacy
> `batch_analyze` helper covers many folders at once.

---

### 2.4 Working on Windows and macOS

- **Close results in Excel before running again (Windows).**  Windows will not
  let pyTrack replace a file another program holds open: a `*_Summary.csv`,
  `*_Stats.txt` or report PDF open in Excel or a PDF viewer makes **Run
  Analysis** or **Create report** fail.  The message that pops up names the
  file and says what to do (*Run analysis failed: Study_Summary.csv could not
  be written: it may be open in another program, such as Excel. Close it and
  run again.*); the **Errors** tab keeps the full traceback.  Whatever stops
  a task, the message says why on its first line.  Close a DTrack workbook
  too before filing a loose recording into `data/`: filing refuses while
  Excel has it open.
- **Folder names that work everywhere.**  The lab's data is shared between
  Windows, macOS and Linux computers.  Name Projects and experiment folders
  without `< > : " / \ | ? *`, without a trailing dot or space, and not
  `CON`, `PRN`, `AUX`, `NUL`, `COM1`… or `LPT1`…, or Windows cannot open them.
  pyTrack refuses such a name for anything new, on every system, and says
  why: **Create project…** (the folder and the Project's name, which its
  result files carry), **Create experiment…**, the Config Editor's *New
  project from an Experiment Type* button, and a file saved under a new
  name.  A folder already on disk is taken as it is.  Windows and macOS
  ignore case in names, so `Rep1` and `rep1` are one folder there: never let
  two names differ only in case.
- **Forward slashes in the files.**  Write paths in `tracking_config.yaml`
  (`data_folder:`, §4.7) and `tracking_member.yaml` relative and with forward
  slashes, so a file written on one system reads on the others.  pyTrack also
  reads a backslash as a separator on every system, but other programs may
  not; **Validate YAMLs** notes a backslash or an absolute path.
- **A file manager's own files stay put.**  Filing a loose recording into
  `data/` leaves `Thumbs.db`, `desktop.ini` and a Mac's folder icon where they
  are, as it does hidden files: Explorer holds `Thumbs.db` open.
- **Short paths on Windows.**  Windows limits a path to 260 characters unless
  long paths are turned on.  A Project deep inside a long folder, with
  pyTrack's output names added, can pass that; keep Projects near the top of
  a drive or share.
- **CSV files from Excel.**  **Import design CSV…** and a Removal Sheet
  (`removed_regions.csv`, §9.2.3) read Excel's CSV as saved on Windows as
  well as UTF-8.
- **Result tables open right in Excel.**  Every CSV pyTrack writes for you to
  read (§7: summaries, statistics, the Project's tables, the QC table, an
  exported design) is UTF-8 with a *byte order mark*, the mark that tells
  Excel the file is UTF-8, so `µM` and `°C` show as written on every
  computer.  pandas reads the mark without being told; in R, read a table
  with `read.csv(path, fileEncoding = "UTF-8-BOM")`, or the first column's
  name comes out garbled (`ï..Name` or `X.U.FEFF.Name`).  Every text file
  pyTrack writes ends its lines the same way (`\n`) on every system, so a
  file copied between computers is the same file.
- **Settings** are kept in `.config/pytrackinganalysis` in your home folder on
  every system (`C:\Users\<you>\.config\pytrackinganalysis` on Windows).

---

### Updating the environment

The Lab Hub's **Get the latest** brings every app's clone, pyLabKit's
included, to the newest code being tested and rebuilds each environment.  By
hand, from this clone, pull both clones and sync:

```bash
git -C ../pyLabKit pull
git pull
uv sync          # installs / removes packages to match the updated lock file
```

---

## 3. Directory structure: experiments and Projects

An **experiment directory** is the root folder for a single recording. It must
contain `tracking_config.yaml` and a `data/` sub-folder with the DTrack export
files — or a `data_folder:` key in its config naming a folder stored elsewhere
that holds them (§4.7).  The pipeline creates `analysis/` and `qc/`
automatically on first run.
(Several experiment directories become replicates of a **Project** — see the
Projects section below.)

```
MyExperiment/                        ← experiment directory (pass this to the UI)
├── tracking_config.yaml             ← experiment configuration (required)
├── removed_regions.yaml             ← regions you removed from the analysis (optional, §9)
├── data/                            ← DTrack export files (required)
│   ├── ExperimentName.xlsx          ← main DTrack workbook
│   ├── ExperimentName_Data_1.csv    ← per-tracker CSV, one per tracking region
│   ├── ExperimentName_Data_2.csv
│   ├── ...
│   ├── ExperimentName_BG.jpg        ← background image (optional)
│   ├── LeftProgram.txt              ← stimulus program files (optional)
│   └── RightProgram.txt
├── analysis/                        ← created by the pipeline
│   ├── ExperimentName_experiment_summary.txt
│   ├── ExperimentName_Summary.csv
│   ├── ExperimentName_Summary_Facet.csv
│   ├── ExperimentName_Stats.txt
│   ├── ExperimentName_Notes.txt     ← run notes typed in at Run Analysis (optional)
│   ├── ExperimentName_plot_pi_facet.png
│   ├── ExperimentName_plot_percentage_facet.png
│   ├── ExperimentName_plot_transitions_facet.png
│   └── ExperimentName_plot_totaldistance_facet.png
└── qc/                              ← created by the pipeline
    └── ExperimentName_data_quality.csv
```

**Naming rules:**

- The `.xlsx` file determines the experiment name.  Every output file is
  prefixed with that name.
- The per-tracker CSVs must follow the pattern `<name>_Data_<N>.csv`.
  `N` is matched to tracking region `T_N-1` in the YAML
  (i.e. `_Data_1.csv` → region `T_0`).
- `tracking_config.yaml` must be at the **top level** of the experiment
  directory — not inside `data/`.

### Projects (replicates of one design)

A **Project** is a directory with a `project.yaml` marker whose immediate
subdirectories containing a `tracking_config.yaml` are its **Experiments** —
replicates of one design (see `docs/adr/0005`):

```
MyProject/
├── project.yaml                 ← makes it a Project (notes, design, scripts; name and experiment_factor optional)
├── plot_specs.yaml              ← project-level publication figure specs
├── analysis/                    ← Combined Analysis (pooled CSVs + stats + AI narrative)
├── figures/                     ← project publication figures (SVG/PDF)
├── MyProject_report.pdf         ← Project Report
├── Trial1/                      ← an Experiment (replicate)
│   ├── tracking_config.yaml
│   ├── data/  analysis/  qc/
│   └── Trial1_report.pdf
└── Trial2/ ...
```

A Project's **name is its folder's name** — `MyProject/` above writes
`MyProject_report.pdf` and `analysis/MyProject_Summary.csv`. `project.yaml`
stores a `name:` only when you type a different one in Create/Edit Project,
so copying a `project.yaml` into another folder, or renaming the folder, never
carries the old name into the new Project's output filenames.

`project.yaml`'s **`design:` section is the authority** for everything the
replicates share: the experiment type, design factors *and levels*, facet
cutoffs and phase names, quality criteria (`min_transitions`,
`min_movement`), and the counting-region **names** (aliases stay
per-experiment). A Custom design (no experiment type) also names its
`tracking_type`; one that does not takes the replicates' tracking type, and
they must all agree on it. Opening the Project **hard-validates** every replicate's
resolved config against it (a config omitting a key the type defaults still
matches a design stating that default); region→treatment assignments, fly
counts, and rigs may differ. The Create/Edit Project dialog edits the design
and **Create experiment** scaffolds new replicate configs from it — so an empty
Project is a valid starting point. Projects also have their own scripts:
`project.yaml` can carry **Project Scripts** (`scripts:`) and centrally-held
**Experiment Scripts** (`experiment_scripts:`); the Analysis card's script
picker always includes the built-in **Report pipeline** and **Standard
pipeline**. See
**scripts_guide.md §8**. Flies from
the same treatments are **pooled across replicates** for the combined plots,
data, and statistics: the Combined Analysis stacks each replicate's
*filtered* summaries with an `Experiment` column, and by default treats each
experiment as a factor (§8.6): the headline tests have the experiment in
their model as a fixed effect, beside the pooled per-fly Welch/Tukey tests
and a **linear mixed model** (treatment fixed, experiment random intercept),
and where the experiments differ the figures are corrected to the average
experiment. A single-treatment Project has no pair to compare, so its PI and
Percentage are instead **tested against indifference** (0 and 0.5) — pooled,
with a mixed-model companion when there are two or more replicates (§7).
A parent folder from the retired batch-over-experiments mode
becomes a Project by writing a `project.yaml`
into it (the Hub's **Initialize existing directory…** button does exactly
that, inferring the design from the first replicate that has a config; §8.1).

`project.yaml` may also hold two script sections (see §8.3): `scripts:` —
**Project Scripts**, step lists of project-level actions — and
`experiment_scripts:` — experiment-level scripts held centrally so one recipe
serves every replicate without being copied into their configs.

---

## 4. The tracking\_config.yaml reference

`tracking_config.yaml` has four possible top-level sections: `global`,
`tracking_regions`, `counting_regions`, and `scripts`.  `global` and
`tracking_regions` are required for every experiment; `counting_regions` is
required for the two-choice and counter tracking types; `scripts` is optional.
One optional top-level key, `data_folder`, reads the recording from a folder
stored elsewhere instead of `data/` (§4.7).  One optional section, `about`,
says what the recording is; no analysis reads it (§4.8).

### Creating a valid file

There are three equally valid ways to create one:

1. **Config Editor** (recommended) — `pytrack-config` gives you structured
   forms for every section and bulk region generation, so the file is valid
   by construction.
2. **Copy an existing config** — copy a working `tracking_config.yaml` into
   the new experiment directory and edit it.
   Inside a Project, **Experiment configs…** scaffolds a design-conformant
   config for every experiment directory that lacks one; **Create
   experiment…** does it for a directory that does not exist yet, and
   **Initialize existing directory…** for one that exists without a config.
3. **Write it by hand** — any text editor works; the file is plain YAML.

Rules that make a file *valid*:

- The file must be named `tracking_config.yaml` (exact lowercase) and live in
  the experiment directory (next to `data/`, not inside it).
- An experimental design is **required** — an experiment will refuse to load
  without a parseable config.
- `tracking_type` must be one of the values in §4.1 (only a *missing* key
  falls back to `TRACKER`; a wrong value is an error).
- `TWOCHOICETRACKER` and `TWOCHOICECOUNTER` must define **exactly two**
  `counting_regions` entries.
- Every `counting_regions` entry must have an `alias` key.

Check at any time with **Validate YAMLs**, on its own row at the bottom of the
Project panel's **Create/Load** card.  With a Project selected it validates
the `project.yaml` and every replicate's `tracking_config.yaml` in one pass; parse errors and semantic problems are
reported per file in the Output and Errors tabs, with a total at the end.
It checks the scripts too, as a run checks them before its first step: each
config's own `scripts:`, and the `project.yaml`'s Project Scripts and
`experiment_scripts:` (a `project.yaml` with no Project Script is reported,
because a Batch Run cannot run it).  With a single experiment loaded instead
of a Project, it checks that one config.

### 4.1 `global` — required fields

```yaml
global:
  tracking_type: TWOCHOICETRACKER   # see table below
  tracking_rig:  colosseum          # see table below
```

#### `experiment_type` (recommended)

An **Experiment Type** is a named bundle that standardizes an assay end to end:
it fixes the tracking type, the phases, and the required regions, constrains the
rig, and produces a report tailored to that assay. Choose one and the fields it
owns are supplied for you — you do **not** write them in the file.

```yaml
global:
  experiment_type: Valence     # fixes tracking_type + phases; constrains the rig
  tracking_rig:    colosseum   # you choose: arena_max, colosseum, or small_arena
```

| Value | What it fixes |
|-------|---------------|
| `Valence` | Two-choice light-preference assay. Tracking type `TWOCHOICETRACKER`; **Light/NoLight** counting regions (in that order, so positive PI = light-preference); phases **Acclimation (0–10) / Experiment (10–70) / Cooldown (70+)**; rig must be `arena_max` (36 regions, `T_0`–`T_35`), `colosseum` (24 regions, `T_0`–`T_23`, or 18, `T_0`–`T_17`; a plate laid out from scratch gets 24), or `small_arena` (6 regions, `T_0`–`T_5`, one 6-well unit per recording); calibration from the rig preset only. |
| `PairedOpenField` | Two flies of the same treatment per region of an open arena: social behaviour (proximity, Encounters) plus general health and behaviour (movement, walking, centrophobism, exploration). Tracking type `PAIRWISEINTERACTIONTRACKER`; the **Pair** is the unit of every result; phases **Acclimation / Experiment / Cooldown** (10, 70 by default); rig `small_arena`, `arena_max`, `colosseum` (preset calibration only) or `movie` (`fps` and `mm_per_pixel` required); regions are whatever the data holds; interaction distances default to `[4, 8, 10]` mm. See §4.1.1 and `docs/adr/0013`–`0016`. |
| `DDrop` | Negative geotaxis: a chamber of tubes, one fly per tube, knocked down and filmed while the flies climb. Tracking type `DDROPTRACKER`; each drop is a **trial** with its own `<name>_Data_<N>.csv`; the **fly** is the unit of every result, its trials averaged; no phases (`facet_cutoffs` is refused); no counting regions, and no `min_transitions` or `min_movement` (unused, so a config that sets them is told they are ignored); rig `ddrop` (0.079 mm/pixel, overridable). See §4.1.2 and `docs/adr/0022`, `0025`. |

For a type whose plate is fixed by the rig (like Valence), the Config Editor
lays out the exact tracking regions when you choose the rig — 36 rows for Arena
Max, 24 for Colosseum (18 also validates: delete the last six rows), 6 for
the Small Arena — and a typed config is checked to have exactly that set.
You still assign each region's treatment; the region names and count are fixed.
(When the design admits only one treatment, the plate is laid out already
assigned to it — see §4.2.)

Rules for a typed experiment:

- The file omits `tracking_type` — it comes from the type; a conflicting value
  is an error. `facet_cutoffs` is an **editable default** (10, 70 for Valence):
  it *is* written to the file and you may change it. The same goes for
  `facet_labels`, the phase names (Acclimation, Experiment, Cooldown for
  Valence): written to the file by default, yours to rename.
- **Low-transition exclusion** (Valence only, `min_transitions`, default 5,
  editable in the Config Editor): a fly with fewer than this many transitions
  during the **primary phase** (the Experiment phase — the second facet window,
  or the only one) is excluded from every result — figures, summary measures,
  statistics, and the summary CSVs. A fly with *no* data in that window counts
  as excluded too. Set `min_transitions: 0` to turn the exclusion off. Excluded
  flies are listed in the report and in `*_Excluded.csv` (written even when
  empty), and still appear in data-quality output. See `docs/adr/0003`.
- **Low-movement flag** (Valence only, `min_movement`, default 140 mm/min,
  editable in the Config Editor): a fly averaging less than this movement
  during the **first** facet window (Acclimation at default cutoffs) is flagged
  as potentially an issue — reported, **never removed**. Flagged flies stay in
  every figure, statistic, and CSV, marked by a `LowMovementFlag` column in the
  saved summary CSVs and listed in the report. When more than half of the
  analysed flies are flagged, the whole experiment is noted as potentially an
  issue on the report cover and in `*_Stats.txt`. `min_movement: 0` turns the
  flagging off.
- **Removed regions** (any experiment type, Valence or Custom): tracking
  regions *you* declare out of the analysis — a fly that died partway through,
  escaped, or a well that was empty. Nothing in the data reveals these, so you
  enter them by hand: in the Hub (**Project → Removed regions…**), for one
  replicate in the Config Editor's regions grid or the QC Viewer, by editing
  `removed_regions.yaml` at the experiment directory's root, or in bulk from a
  `removed_regions.csv` spreadsheet that a Batch Run applies before it starts.
  Every fly in a removed region is excluded exactly as an automatically
  excluded one is, and is listed with your reason in both reports and in
  `*_Excluded.csv`. **§9 covers this in full**; see also `docs/adr/0010`.
- A typed config is validated **at load** and **fails hard** on any violation
  (wrong rig, missing Light/NoLight, a disallowed override), rather than
  crashing mid-analysis.
- Omitting `experiment_type` entirely is a **Custom** experiment: the freeform,
  `tracking_type`-driven behavior described below, unchanged. Existing configs
  keep working as-is.

The fastest way to start is to make the Project first: **Project →
Create/Load → Create project…** in the Analysis Hub, where you choose the
Experiment Type, the design factors and levels, the facets (default 10, 70)
and the quality criteria **once**, for every replicate. Then **Project →
Experiments → Create experiment…** scaffolds each replicate from that design —
its `tracking_config.yaml` plus the `data/`/`analysis/`/`qc/` folders — and
asks only for the directory name, because everything else is the Project's.
The Hub then offers two ways to finish the scaffold: **Edit config…** opens it
in the Config Editor, **Copy config from…** replaces it with the config of a
replicate that already works (checked against the design before it is
written; another recording's `data_folder:`, and the title, purpose, notes
and `run:` of its `about:`, are left behind). For Valence the Config Editor lays out the plate as soon as you pick
the rig — 36 regions for Arena Max (with the first 18 X-flipped) or 24 for
Colosseum, plus the Light/NoLight aliases. You then assign each region's
treatment (already done for you when the design has only one — §4.2) and drop
the DTrack export into `data/`. You can also pick the
Experiment Type from the dropdown on the Config Editor's **Design**
tab. See `docs/adr/0001` and `0002`.

#### 4.1.1 Paired Open Field

Every pairwise-tracker experiment (typed or Custom) measures, for each Pair and
each phase:

- **Social behaviour** — `PercentInteracting_<d>`: the fraction of tracked time
  the two flies spent within `d` mm. Frames where the flies touched and DTrack
  merged them into one blob count as contact (a lost run bracketed on both
  sides by distances under `merge_distance_mm`, default 3 mm); `MergedFraction`
  says how much of the time that was. **Encounters** below each `d` — bouts
  with 0.5 mm hysteresis, gaps under 0.5 s bridged, at least 0.5 s long — as
  `EncounterRate_<d>` (per minute), `MeanEncounterDuration_<d>` (s) and
  `LatencyToFirstEncounter_<d>` (min). Proximity is **not corrected for
  chance**: two flies that both follow the wall meet more often, so read it
  beside the Centrophobism Index.
- **Centrophobism** — `CentrophobismIndex`, −1..+1 over walking frames:
  P(periphery) − P(centre zone), where the centre zone is the scaled copy of
  the ROI holding half its area. 0 = uniform use, positive = avoids the open
  centre. Also `CentrophobismIndexAllFrames`, `WallZoneFraction` (time within
  `wall_zone_mm`, default 2.5 mm, of the wall) and `MeanWallDistance_mm`. The
  **ROI as drawn in DTrack is the wall** — draw it on the arena's edge.
- **Exploration** — the share of the arena the fly's body (an ellipse
  `fly_length_mm` × `fly_width_mm`, default 2.5 × 1.0, swept along its path)
  touched: `ExploredFraction` (plus `…Center`, `…Periphery`), `ExplorationAUC`
  (mean coverage over the phase — higher means explored sooner) and
  `TimeTo50PctExplored`.
- **Walking** — `WalkingSpeed_mm_s` (speed while walking), `WalkingBoutsPerMin`,
  `MeanWalkingBoutDuration_s`, beside the usual distance and activity budget.

A **Paired Open Field** experiment adds:

- **Low-tracking exclusion** (`min_valid_fraction`, default 0.8): a Pair whose
  two flies were both tracked — or merged — for under this fraction of the
  primary phase is excluded, both flies. `0` turns it off.
- **Possibly-dead flag** (advisory): a fly that stayed within one body length
  of one spot over the final 20 minutes. It stays in every result; declare the
  region removed (§9) if it really died. Marked by a `PossiblyDeadFlag` column.
- **ROI check** (advisory): `ReachGap_mm`, how close the flies came to the ROI
  edge; more than 1 mm off either way flags the region (`ROICheckFlag`).
- **Metric tiers**: the primary metrics (`PercentInteracting_<d>`,
  `CentrophobismIndex`, `ExplorationAUC`, `TotalDistancePerMin`) are the
  headline; the secondary ones (Encounters, walking, explored fractions) are
  tested too but labelled exploratory. P-values are uncorrected throughout.
- A report led by the flags and ROI check, the primary metrics in the
  Experiment phase, occupancy heatmaps, proximity over time, exploration
  curves and a thumbnail of every arena.

#### 4.1.2 DDrop

A DDrop recording folder holds the workbook (`<name>.xlsx`, whose ROI sheet
gives each tube's rectangle) and one CSV per drop: `<anything>_Data_<N>.csv`,
where **N is the trial number**. The CSVs need not share the workbook's name.
Trials are expected to run 1, 2, 3, ...: a gap (say trial 1 missing) is
reported in the experiment summary and the log, never refused, because the
design maps trials by these numbers. Two files with one number are refused.

Each tube is a tracking region, but a tube holds different flies in
different trials, so a DDrop design is set **trial by trial** in a `trials:`
section, not in `tracking_regions` (which stays empty; ADR-0025). Each trial
names the **fly** in each tube and its treatment; the same fly id in several
trials is the same fly dropped again, and its trials are averaged:

```yaml
global:
  experiment_type: DDrop
  tracking_rig: ddrop
  observation_seconds: 15     # the seconds of each trial measured (default 15)
  checkpoint_seconds: 3       # Sec3_mm, Sec6_mm, ... (default 3)
tracking_regions: {}
trials:
  1:
    T0: {fly: 1, experimental_factors: Control}
    T1: {fly: 2, experimental_factors: Treated}
  2:
    T0: {fly: 1, experimental_factors: Control}
    T1: {fly: 2, experimental_factors: Treated}
```

A tube a trial does not name is unassigned (left out of the statistics) and a
fly of its own (`trial<N>-<region>`); so is a tube whose entry gives no fly. A
fly must keep one treatment, and sit in one tube per trial; anything else is a
validation error, as is a treatment or a location multiplier written under
`tracking_regions`. Every DDrop tube's multipliers are fixed, X 1 and Y −1:
DTrack's Y grows down the image and a climb goes up it.

You need not write `trials:` by hand. For a DDrop tracker the Config Editor
shows a **Trials** tab in place of **Tracking regions**: one row per tracking
region per trial file in the data folder, with its **Fly** and its treatment.
**Same flies as the trial before** gives the selected trials' tracking regions
the flies (and treatments) of the trial before them, numbering 1, 2, 3, ...
where none were named; **Same treatments as the trial before** copies the
treatments with new flies, so setting the first trial and pressing it with
every row selected gives every trial the same layout. Problems (a fly with two
treatments) are listed under the table as you go. An older config's
`tracking_regions` treatments become each trial's own when it is opened. To
skip the clicking altogether, **Import design CSV…** reads the design from a
spreadsheet: the R code's `ExpDesign.csv` (`Run, TrackingRegion, ObjectID,
Treatment, Fly`) or one column per design factor (`Trial, TrackingRegion,
Fly, Genotype`); for DDrop the trial column is required. You confirm what it
will do first, and nothing is saved until **Save**. **Export design CSV…**
writes the current design in that form as a template.
The same import fills **Tracking regions** for any experiment type from a file
without the trial column. The analysis itself never reads the CSV
(`docs/adr/0024`).

Measured per tube per trial, from the frames DTrack tracked with High quality,
height measured up from the bottom of the tube's ROI:

- `SecFirstSeen`, `FirstSeenY_mm` — when and where the fly was first seen.
- `SecTo25`, `SecTo50`, `SecTo75`, `SecTo90` — seconds until the fly first
  passed that percentage of the tube. A height it never reached counts as the
  whole observation, with `Reached<h>` = 0 (1 when it did), so slow flies stay
  in the averages. A fly first seen above 25% was not knocked down:
  `StartedHigh` is set and its latencies are left blank.
- `MaxY_mm` — the highest climb above where it was first seen; `Sec3_mm`,
  `Sec6_mm`, ... — the climb by each checkpoint (blank past the end of a short
  trial).
- `TotalYDist_mm`, `TotalUpDist_mm`, `AvgTop10Speed`, and the usual movement
  measures: `AvgSpeed` (mm/s), `TotalDistance`, `PercWalking`, `PercResting`.

`_Summary.csv` holds one row per fly, each measure the mean of its trials
(`NTrials`, `NTrialsStartedHigh` say how many); `_Summary_PerTrial.csv` holds
every tube of every trial. The statistics compare flies, on the measures
ticked under **Tested between treatments** in the Hub's Analyze panel, which
saves them as `tested_measures:` in `global:` (in a Project with a design, in
the design and every replicate). Five are ticked to begin with: `AvgSpeed`
(the primary measure), `TotalUpDist_mm`, the climb by the end of the
observation (`Sec15_mm`), `SecFirstSeen` and `SecTo90`; every other ticked
measure is exploratory. **Choose All** and **Choose None** tick or untick
every box at once. The same measures are plotted fly by fly in **Key
measures, per fly** (`docs/adr/0027`).

A dead or lost fly is removed in the QC Viewer's **Removed flies** card
(§5.4): every trial it was in leaves the analysis, whichever tube
(`removed_flies:` in `removed_regions.yaml`, `docs/adr/0026`). A removed
region (§9) still removes its tube from every trial.

After the metrics, `_Stats.txt` and the report carry the DDrop analyses, all
exploratory (`docs/adr/0023`), for one recording and again for a Project's
pooled flies:

- **Latency to each height** as censored times: Kaplan–Meier curves per
  treatment, a Cox model (each treatment against the first; hazard ratio > 1
  passes the height sooner) with standard errors clustered by fly, and a
  log-rank test. In a Project both are stratified by replicate.
- **Reaching 90%**: a logistic GEE clustered by fly (odds ratio).
- **Climbing Index**: each fly's mean signed z-score over `AvgSpeed`,
  `Sec9_mm`, `TotalUpDist_mm` and `SecTo90` (negated), compared between
  treatments. A summary to read the report by, not an extra outcome.
- **How the measures hang together**: Spearman correlations and a PCA.
- **Every measure, every pair of treatments**: Welch's t, Cohen's d and a
  Benjamini–Hochberg q, all in `_DDrop_Effects.csv`.

The Experiment's plots are `plot_ddrop_climbing`, `plot_ddrop_metrics`,
`plot_ddrop_latency` and `plot_ddrop_structure`.

The rest of §4.1 describes the fields a **Custom** experiment sets directly.

#### `tracking_type`

Selects the analysis mode.  Choose the one that matches how DTrack recorded
your data.  The value is upper-cased before matching, so `twochoicetracker`
works too.  If the key is missing entirely, `TRACKER` is assumed; an
unrecognized value is an error that lists the valid choices.

| Value | Description |
|-------|-------------|
| `TRACKER` | Position tracking only — computes distance and speed |
| `TWOCHOICETRACKER` | Two-region choice assay — computes PI, percentage time, transitions |
| `XCHOICETRACKER` | Multi-region assay along a linear axis — computes adjusted X position |
| `PAIRWISEINTERACTIONTRACKER` | Proximity-based interaction scoring between pairs of tracked animals |
| `DDROPTRACKER` | Climbing in tubes, one file per drop (trial) — see §4.1.2 |
| `CENTROPHOBISMTRACKER` | No analysis is built for it yet: an experiment set to it does not load (*Invalid tracking type*), and the Config Editor's **Tracking type** box does not offer it. A config that already names it opens on **Centrophobism Tracker (cannot be analysed yet)** and is saved back as it is. For centrophobism, use a Paired Open Field experiment (§4.1.1) |
| `COUNTER` | Frame-count based occupancy (no continuous position) |
| `TWOCHOICECOUNTER` | Counter-based two-region choice — PI and percentage |
| `PAIRWISEINTERACTIONCOUNTER` | Counter-based pairwise interaction scoring |

#### `tracking_rig`

Selects the hardware calibration preset.  `fps` and `mm_per_pixel` are set
automatically from the preset; all other parameters use the defaults shown
below.  The value is matched case-insensitively with spaces/hyphens treated as
underscores (`Arena Max` → `arena_max`), and the common misspelling
`colloseum` is accepted for `colosseum`.  An unknown rig name is not an
error — the tracking type is still applied but all calibration values stay at
their generic defaults, so double-check the spelling.

| Value | mm per pixel | Notes |
|-------|-------------|-------|
| `small_arena` | 0.056 | |
| `arena_max` | 0.145 | |
| `colosseum` | 0.108 | |
| `obscura` | 0.131 | |
| `movie` | — | You **must** supply `fps` and `mm_per_pixel` manually |
| `ddrop` | 0.079 | DDrop tubes; the older camera was 0.087 — set `mm_per_pixel` for it |

> `fps` for all hardware rigs is read from the timestamps in the DTrack export
> rather than set to a fixed value.  Only the `movie` rig requires an explicit
> `fps`.

> **If a load fails with `ClockRollbackError`**, the tracking PC's clock was set
> back while the recording ran (typically a time sync undoing a time-zone or
> DST mismatch), so `MSec`, `Time` and `Millisec` jump backwards together while
> `Frame` carries on.  Only elapsed time matters to the analysis, so put the
> lost time back:
>
> ```bash
> uv run python -m pytrackinganalysis.clock_repair /path/to/MyExperiment --dry-run   # report only
> uv run python -m pytrackinganalysis.clock_repair /path/to/MyExperiment             # repair in place
> ```
>
> The repair shifts those three columns from each rollback onwards (snapped to
> whole hours when that is what was lost), leaves every other column as it
> was, and keeps the untouched files in `data_original/` beside `data/`.
>
> To leave the originals untouched, write a repaired copy elsewhere instead.
> This is the only way to repair an experiment that reads its recording
> through `data_folder:` (§4.7), which is never rewritten in place:
>
> ```bash
> uv run python -m pytrackinganalysis.clock_repair /path/to/MyExperiment --out /path/to/derived/clock_repaired
> ```
>
> `--out` names a new (or empty) folder. It receives a complete copy of the
> data folder — the export CSVs repaired, every other file copied byte for
> byte — and a `README.txt` describing the repair. Then point the
> experiment's `data_folder:` at it.

---

### 4.2 `global` — experimental design

```yaml
global:
  experimental_design_factors:
    feeding: [Starved, Control]
    sex:     [Male, Female]
```

List every factor and its levels.  These are used for axis labels and plot titles.
The actual assignment of factors to each physical tracking region is made in
`tracking_regions` (see §4.4).

When every factor has exactly **one** level (e.g. `genotype: [Chr]`), the
design admits only one treatment, so **new** tracking regions start assigned
to it — the plate laid out when you choose a typed experiment's rig, **Add
region**, and **Generate N regions** in the Config Editor. Regions already
saved are never changed: a saved blank region may be
a deliberately empty well. With a choice anywhere (e.g. `genotype: [Chr]`
plus `sex: [Male, Female]`) new regions stay blank for you to assign.

---

### 4.3 `global` — optional fields

```yaml
global:
  # Split the recording into time phases for faceted plots and statistics.
  # [10, 70] creates three phases: 0–10 min, 10–70 min, 70+ min.
  # Remove this key entirely to disable faceted analysis.
  facet_cutoffs: [10, 70]

  # Optional names for those phases, one per phase (= one more than the number
  # of cutoffs). Used in faceted figures, the report, and project summaries;
  # omit it to fall back to the Experiment Type's defaults (for Valence:
  # Acclimation / Experiment / Cooldown) or plain minute ranges.
  facet_labels: [Acclimation, Experiment, Cooldown]

  # Only needed for the 'movie' rig, or to override a hardware preset.
  fps: 30
  mm_per_pixel: 0.108

  # Smoothing window for speed calculation (seconds). Default: 1
  speed_window_seconds: 1

  # Speed range [min, max] mm/s that defines micro-movement. Default: [0.2, 2]
  micromove_speed_mm_sec: [0.2, 2]

  # Minimum speed (mm/s) to count as walking. Default: 2
  walking_speed_mm_sec: 2

  # Minimum continuous resting duration (minutes) to count as sleep. Default: 5
  sleep_threshold_min: 5

  # Distance thresholds (mm) for interaction detection.
  # Only used with PAIRWISEINTERACTIONTRACKER / PAIRWISEINTERACTIONCOUNTER.
  # Default: [8], or [4, 8, 10] for a Paired Open Field experiment.
  interaction_distances: [8]

  # Pairwise trackers only (§4.1.1). A lost run bracketed by distances under
  # merge_distance_mm is the two flies touching (0 = never infer a merge).
  merge_distance_mm: 3
  # Encounters: hysteresis above the threshold, gaps bridged, minimum length.
  encounter_hysteresis_mm: 0.5
  encounter_gap_s: 0.5
  encounter_min_s: 0.5
  # Wall-contact ring, and the body ellipse used for exploration.
  wall_zone_mm: 2.5
  fly_length_mm: 2.5
  fly_width_mm: 1.0
```

**How overrides are interpreted:** the rig preset is applied first, then any of
the recognized parameter keys present in `global:` override the preset value.
Exactly these keys are recognized as overrides — `fps`, `mm_per_pixel`,
`speed_window_seconds`, `micromove_speed_mm_sec`, `walking_speed_mm_sec`,
`sleep_threshold_min`, `interaction_distances`, `merge_distance_mm`,
`encounter_hysteresis_mm`, `encounter_gap_s`, `encounter_min_s`,
`wall_zone_mm`, `fly_length_mm`, `fly_width_mm`.  Any other key in `global:` is
carried along but ignored by the parameter system, so a typo like
`walking_speed` will not error — it simply won't take effect.

`facet_cutoffs` is read separately (not a parameter override): it becomes the
default for every faceted plot, summary, and statistics run, and is inherited
by script steps whose own `cutoffs` field is blank (see
[scripts_guide.md](scripts_guide.md)).  `facet_labels` names those phases; it
must list exactly one name per phase (cutoffs + 1) and is validated against
`facet_cutoffs`.

**How time windows are defined.**  Every window — a `facet_cutoffs` phase or an
explicit `range_minutes=(start, end)` — is *half-open*: it contains rows where
`start ≤ Minutes < end`.  `facet_cutoffs: [10, 70]` therefore produces the
phases `[0, 10)`, `[10, 70)`, and `[70, ∞)`, and each frame belongs to exactly
one of them.  `range_minutes=(0, 0)` still means "the whole recording".

Accumulated quantities such as `TotalDistance` are computed *within* the window.
Each per-frame step is credited to the window containing the frame it arrives
at, so a step spanning a cutoff is counted once, in the later phase.  The phase
totals of a faceted summary therefore add up to the flat summary total exactly.

**Which frames count.**  `DataQuality` is reported, not enforced: `TotalDistance`
sums every step in the window, including steps into and out of frames where
tracking was lost.  Those frames carry real coordinate jumps rather than blanks,
so on real recordings they inflate `TotalDistance` by up to ~19 % for the worst
animal, in proportion to how poor the tracking was.  The summary therefore also
reports **`TotalDistanceHighQualityOnly`**, which discards any step with a lost
endpoint, alongside `PercHighQuality`.  Compare the two on your own data before
reporting distances; if tracking quality correlates with treatment, part of a
distance difference between arms is a tracking artifact rather than behaviour.

A frame whose speed is undefined — a duplicate or stalled timestamp, or the
lead-in rows of the rolling speed window — cannot be classified as walking,
micro-moving or resting.  Such frames are counted in **`PercUnmeasurable`** and
excluded from the denominator of the other four fractions, so those four still
sum to 1 over the frames that were actually measurable.  Previously they fell
through to `PercResting`, making "the animal was still" indistinguishable from
"we could not tell".  A window in which *every* frame is unmeasurable reports
`NA` for the activity fractions rather than 100 % resting.

Windows used to include *both* endpoints, so a frame landing exactly on a cutoff
was counted in the phase before it and the phase after it.  How much that
mattered depends on the time base.  With `fps: 0` (the default for every rig
preset) minutes come from the DTrack `MSec` column and essentially never land on
an exact cutoff, so those results were already correct.  With an explicit `fps`,
minutes are `Frame / (fps × 60)` and hit integer cutoffs exactly — one frame per
boundary was double-counted, inflating a faceted total by roughly one sampling
interval of movement per cutoff.  `XChoiceTracker`'s `TotalXDistance_mm` had the
mirror-image problem and lost one step per window.

---

### 4.4 `tracking_regions`

One entry per DTrack tracking region.  Region names must match the naming scheme
used in the CSV files: region `T_0` corresponds to `_Data_1.csv`, `T_1` to
`_Data_2.csv`, and so on.

```yaml
tracking_regions:
  T_0:
    experimental_factors: Starved, Female   # comma-separated, order must match
                                            # experimental_design_factors order
    x_location_multiplier: 1               # set to -1 to flip the X axis
    y_location_multiplier: 1               # set to -1 to flip the Y axis
  T_1:
    experimental_factors: Control, Male
    x_location_multiplier: 1
    y_location_multiplier: 1
  # ... one entry per region
```

**How each field is interpreted:**

- `experimental_factors` — a free-form string that becomes the region's
  *Treatment* label used in grouping, plots, and statistics.  For multi-factor
  designs list the levels comma-separated in the same order as
  `experimental_design_factors` (e.g. `Starved, Female`).  Regions sharing the
  same string are analysed as one group.  A missing key or blank value means
  the region is **unassigned**: it still loads (the experiment summary lists
  it as *(unassigned)*), but its flies are left out of statistics and figures
  — `*_Stats.txt` says how many — rather than grouped as a blank treatment.
  If *every* region is unassigned there is nothing to compare or plot, and
  the Plot Editor says so (§5.5).
- `x_location_multiplier` / `y_location_multiplier` — correct for physical
  differences in camera orientation between regions.  Use `1` for no
  correction and `-1` to mirror an axis.  Only `1` and `-1` are meaningful:
  any other value (or a missing key) is silently treated as `1`.

The experiment summary text file (§7) includes a formatted description of the
loaded design — factors, region assignments, non-unit multipliers, counting
regions, and cutoffs — so you can verify the YAML was interpreted the way you
intended.

---

### 4.5 `counting_regions`

Maps the region labels used inside the DTrack data to canonical choice names.
Required for the counter types (`COUNTER`, `TWOCHOICECOUNTER`,
`PAIRWISEINTERACTIONCOUNTER`) **and** for `TWOCHOICETRACKER` — both two-choice
types are validated to have **exactly two** counting regions and will refuse
to load otherwise.

```yaml
counting_regions:
  Light:
    alias: Light, LL, L      # any of these strings in the data = "Light"
  NoLight:
    alias: NoLight, NL, N
```

**How it is interpreted:** each key (`Light`, `NoLight`) is a canonical
characteristic name; `alias` is a comma-separated list of the raw region
labels that map to it (whitespace around each alias is stripped).  Matching is
exact and case-sensitive after stripping.  Every entry **must** have an
`alias` key — omitting it is a config error that prevents the design from
loading.

---

### 4.6 `scripts` — saved analysis recipes (optional)

Saved, re-runnable step lists that the Hub's **Scripts** card executes.
Normally you author these visually in the Script Editor rather than by hand:

```yaml
scripts:
- name: nightly
  steps:
  - action: load_experiment
    params: {path: '.', force_preprocessing: false}
  - action: run_analysis
    params: {facet: true, cutoffs: ''}
```

Each script is `{name, steps}`; each step is `{action, params}` where `action`
is one of the registered action keys and `params` matches that action's
schema.  Inside a **Project**, experiment-level scripts can instead be held
centrally in `project.yaml`'s `experiment_scripts:` section, and the Project
Script action `run_in_experiments` runs a named experiment script in every
replicate — resolved from the Project's central section first, falling back
to a script of that name in each replicate's own `tracking_config.yaml`
(which is how a legacy `batch` script still runs; see §8.3).  See
**[scripts_guide.md](scripts_guide.md)** for the full action reference,
validation rules, and hand-editing guidance.

---

### 4.7 `data_folder` — reading a recording stored elsewhere (optional)

By default an experiment reads its DTrack export from its own `data/`. A
top-level `data_folder:` names another folder that holds those files instead
— typically a locked run folder that several studies analyse with their own
settings, so nothing has to be copied:

```yaml
data_folder: ../../../../../runs/tracking/2026/R-20261020-asmith-01/data
global:
  tracking_type: TWOCHOICETRACKER
  ...
```

```
managed/
├── runs/tracking/2026/R-20261020-asmith-01/
│   └── data/                                ← the recording (read only)
└── studies/mbon10/analyses/A-20261105-asmith-01/
    ├── project.yaml                         ← the Project
    └── R-20261020-asmith-01/                ← a replicate
        ├── tracking_config.yaml             ← data_folder: ../../../../../runs/…/data
        ├── analysis/  qc/                   ← written here, as always
        └── R-20261020-asmith-01_report.pdf
```

- **Relative to the experiment folder, with forward slashes.** An absolute
  path works, but **Validate YAMLs**, the Config Editor's save and the loader
  note that it is not portable — it breaks when the share is mounted
  somewhere else. Backslashes, as Windows writes them, are read as
  separators on every system, but forward slashes are what every program
  reads.
- **Only ever read.** `analysis/`, `qc/`, the report,
  `analysis/.pytracking_run.json` and `removed_regions.yaml` are written in the
  experiment folder, exactly as without the key. Nothing files, moves or
  repairs anything in the named folder, and Arena's `write_to_csvfile=True`
  exports refuse for such an experiment (they write beside the recording).
- **This config's alone.** Never under `global:`, never in the Project's
  `design:`; a replicate scaffolded from it, or a config copied from it with
  **Copy config from…**, does not get the key.  (Of its `about:`, the new
  replicate gets only the part replicates share — §4.8.)
- **Conflicts block, they are not guessed.** The experiment is blocked —
  and loading it raises an error naming `data_folder`, the value as written
  and the path it resolved to — when the folder is missing, is a file, or
  holds the experiment folder itself, or when the experiment's own `data/`
  (or its root) also holds a recording. An empty `data/` is fine. Such an
  experiment is never an Unfiled Recording and is never filed.
- **One recording, one replicate.** If two replicates of one Project read
  the same folder, the first in name order is analyzed and the other is
  reported as a **duplicate** (a Project note, and a blocked experiment in
  the batch review). Two *Projects* reading the same folder is fine.
- **Where the data came from** is recorded: the run manifest
  (`analysis/.pytracking_run.json`) gets `data_location` with the value as
  written and the resolved path, and the experiment summary and report cover
  give both.

Leave the key out (or empty) and nothing changes. The Config Editor shows it
as **Data folder** on the Global tab. See `docs/adr/0018`.

---

### 4.8 `about` — what the recording is (optional)

Whoever ran a recording knows things no file records: why it was run, who ran
it, the flies' sex, genotype and age, the protocol, and what each design factor and
level means.  A top-level `about:` section says so, in your own words, beside
the design it describes:

```yaml
about:
  title: Light preference, MBON10 silenced, replicate 1
  purpose: Whether silencing MBON10 changes the preference for light.
  experimenter: asmith
  series: valence-mbon10-2026
  organism: Drosophila melanogaster
  sex: [female]
  genotype: mixed
  age_at_start: 5-7 days
  protocol: {name: Valence two-choice, version: "2", link: https://example.org/valence}
  notes: Plate 3 was reloaded before the start.
  factors:
    Genotype:
      kind: genotype
      levels:
        MBON10: R12C11-GAL4 > UAS-GtACR1
        Ctrl: w1118 > UAS-GtACR1
global:
  experimental_design_factors:
    Genotype: [MBON10, Ctrl]
  ...
```

| Field | What it holds |
|-------|---------------|
| `title` | One line.  Up to 60 characters fit a list of recordings; a longer one is saved and warned about. |
| `purpose` | One or two sentences: what was varied, in which flies, and what was measured. |
| `experimenter` | Who ran it, as you write it. |
| `series` | A name shared by replicate recordings of the same question. |
| `organism`, `age_at_start` | Text. |
| `sex` | A list of words (`[female, male]`); one word is read as a list of one.  The About tab writes one of `female`, `male`, `hermaphrodite` or `mixed`. |
| `genotype` | The flies' genotype: one from the lab's list, saved by its ID (`GEN-0012`), a name typed, or `mixed` when the recording holds more than one. |
| `protocol` | `name`, `version`, `link`; plain text is read as the name.  The name may run to several lines (the About's **Protocol:** box); `version` and `link` are one line each. |
| `notes` | Free text. |
| `factors.<factor>.kind` | One of `genotype`, `treatment`, `diet`, `condition`, `sex`, `other`. |
| `factors.<factor>.levels.<level>` | A few words on what the level is — the cross, the dose, the diet. |
| `run` | The recording's id in a catalogue that filed it.  Written by the catalogue, never by you (below). |

- **Every field is optional, and so is the section.**  A config without it
  behaves exactly as before, and every file the pipeline writes for it is
  byte-identical.
- **No analysis reads it.**  No number, summary table or "re-run needed"
  depends on it, none of it is printed on a report, and none of it is sent to
  an AI provider.  Editing it never makes a saved analysis out of date.
  `notes` here are not the **run notes** typed at Run Analysis, which *are*
  printed on the report (§5.2); and a fly that died is still declared as a
  removed region (§9), not noted here.
- **Nothing in it is ever an error.**  A field of the wrong type, an unknown
  `kind`, a title over 60 characters, a factor or level that
  `experimental_design_factors` does not declare: each is a note from the
  loader, the Config Editor's save and **Validate YAMLs**, and nothing more.
- **`genotype: mixed` goes with a Genotype factor.**  A Genotype factor is
  one of kind `genotype`, or one named Genotype with no kind; it says which
  regions hold which flies.  A design with a Genotype factor of two or more
  levels makes the genotype `mixed` (the About fills it in, as a factor of
  kind `sex` makes the sex mixed).  `mixed` with no such factor, one genotype
  beside one, and a Genotype factor of a single level are each noted: for the
  last, give that genotype under **Genotype** and take the factor out of the
  design.  LabData asks for the same before a filed recording is sealed.
- **This recording's alone.**  Never under `global:`, never in a Project's
  `design:`, never inherited.  A Project only **notes** — in the Hub's Project
  panel, in **Validate YAMLs** and in the `validate_design` step — when two
  replicates describe one level differently, or name different genotypes
  while the design has no Genotype factor, because the Combined Analysis
  pools levels by name.  It is never an error and it is not printed on the
  Project Report.
- **A new replicate starts from an earlier one.**  Replicates share most of
  their description: who ran it, the series, the flies, the protocol and what
  the factors and levels mean.  **Create experiment…**, **Experiment
  configs…** and **Copy config from…** carry that shared part into the new
  replicate's config, and the About tab's **Start from another recording…**
  does the same for a config you already have (§5.3).  The title, the
  purpose, the notes and `run` describe one recording and are never carried.
- **Another program may write here.**  A catalogue that files the recording
  can rewrite the section to match its own record: it adds `run:`, and it may
  turn a level's text into a mapping that keeps your words as `definition:`
  beside its own `term:`, `label:` and `role:`.  The apps show `run:`, keep
  every key they do not know, and change only a level's `definition`.  Because
  such a rewrite can happen while the Config Editor has the file open, the
  editor checks the file before it saves (§5.3).
- **A recording can be described before any Project exists.**
  `pytrack-config /path/to/MyRecording` opens the Config Editor on a folder
  that has no `tracking_config.yaml` yet and writes one when you save.  It
  reads no data and creates nothing else in the folder.

The Config Editor's **About** tab edits the section.  A section it writes is
in the order of the example above (`run` first, when there is one), with any
key it does not know after `factors`.  A section you did not edit there keeps
the values and the order the file had, so opening a config never makes it
look changed.  See `docs/adr/0019`.

---

### 4.9 Complete minimal example

```yaml
global:
  tracking_type: TWOCHOICETRACKER
  tracking_rig:  colosseum
  experimental_design_factors:
    genotype: [WT, Mutant]
  facet_cutoffs: [10, 60]

tracking_regions:
  T_0:
    experimental_factors: WT
    x_location_multiplier: 1
    y_location_multiplier: 1
  T_1:
    experimental_factors: Mutant
    x_location_multiplier: 1
    y_location_multiplier: 1
```

---

## 5. The desktop UI

PyTrackingAnalysis ships four independent PyQt6 apps, each launched as its own
window.  They share their shell — the category-colored cards, the PlotDock, the
help reader and the theme — with the lab's other analysis apps, through
the lab's library pyLabKit, so the visual language is consistent across all
of them.

| Command | Window | Purpose |
|---------|--------|---------|
| `pytrack-hub` (or just `pytrack`) | Analysis Hub  | Day-to-day Project driver: manage replicates, load experiments, run analyses, build combined results, render figures in a tabbed dock, launch Config + QC + Plot Editor |
| `pytrack-config` | Config Editor | Structured editor for `tracking_config.yaml` + visual Script Editor for saved recipes |
| `pytrack-qc`     | QC Viewer     | Per-tracker data-quality table + XY / distance / quality-timeline plots |
| `pytrack-plots`  | Plot Editor   | Publication figures (project-level): live-edit pooled plots' style and content, save vector output (SVG/PDF) for Illustrator, with a PNG copy beside it |

### 5.1 Launching the apps

```bash
# With the environment active:
pytrack                                  # Hub (shorthand)
pytrack-hub                              # Hub
pytrack-hub /path/to/MyProject           # Hub, pre-loaded Project

pytrack-config                           # Config Editor (opens ./tracking_config.yaml, if there is one)
pytrack-config /path/to/MyExperiment     # Config Editor, pre-loaded tracking_config.yaml
pytrack-config /path/to/MyRecording      # ...or a folder with no config yet: describe it, save (§4.8)

pytrack-qc /path/to/MyExperiment         # QC Viewer, pre-loaded experiment

pytrack-plots /path/to/MyProject         # Plot Editor (Project directories only)

# Without activating, through uv:
uv run pytrack-hub
uv run pytrack-config /path/to/Trial1

# Dev shortcut (equivalent to the console scripts above):
python -m pytrackinganalysis hub /path/to/Trial1
python -m pytrackinganalysis config /path/to/Trial1
python -m pytrackinganalysis qc /path/to/Trial1
python -m pytrackinganalysis plots /path/to/MyProject
```

**Desktop launcher / taskbar icon (Linux).** The apps set their own window
icon (pyTrack's badge from the Lab Hub: a route in white on a magenta
rounded square), but on Wayland/GNOME the *taskbar* icon
comes from a `.desktop` entry. Install entries for all four desktop apps —
Hub, Config Editor, QC Viewer and Plot Editor — once per environment with:

```bash
uv run pytrack-install-desktop
```

This also adds the apps to your desktop's application launcher. Re-run it if
you move the project or recreate `.venv` (the entries embed absolute paths).
Without the entries each app logs `Could not register app ID: App info not
found for 'pytrack-…'` at startup; that message is harmless, and installing
the entries silences it.

All four apps persist the light/dark theme choice to
`~/.config/pytrackinganalysis/ui.json`.  Recent projects — and the last-used
AI provider/model — are tracked there too.

Every app's top bar (the Hub's: the right end of the row of clear buttons
above the output) and most cards carry a **?** button that opens the in-app
help on that topic — the same ground as this guide, one screen at a time.

**Opened from the Lab Hub.**  The Lab Hub starts the Hub (`pytrack`) and the
Config Editor (`pytrack-config`) on a folder, for the person using it:
`pytrack-config <folder> --person <handle>`, or the variable `LABHUB_PERSON`.
The window's title then names that person (*pyTrack — Config Editor ·
asmith*) for as long as it is open, and a recording whose About names no
experimenter starts with that handle in **Experimenter**.  The Config Editor
the Hub's **Edit config…** opens is for the Hub's own person.  Started without
a person, every window is as it always was.

---

### 5.2 Analysis Hub (`pytrack-hub`)

The Hub's layout (see `docs/adr/0007`, `docs/adr/0009`, and
`docs/adr/0012`) is a **tile ribbon** across the top — three wide live-status
tiles, one per level of the containment hierarchy:
**Batch · Project · Experiment**
— with the **output area at full width** underneath. Batch and Project work
on containers (a Batch or a Project); **Experiment** is the loaded replicate,
and **clicking it expands a second row of five sub-tiles** beneath it —
**QC · Analyze · Plots · Scripts · AI** — the tools that act on that experiment.
Clicking Experiment again folds them away — so does choosing Batch or
Project, or clicking into the output area: the expanded row counts as the
one open thing. The sub-tiles are title-only chips (their status is in the
tooltip); a container tile shows only status (the
project's name and replicate health, the loaded experiment's fly counts,
whether analysis is faceted, …); **clicking a Batch, Project, or sub-tile
drops an anchored panel** holding all of that area's controls, under the
ribbon's last row. One panel is open at a time; **Esc** or clicking anywhere
else closes it, and **running tasks leave panels in place** while the
streaming log and plots remain visible below. Tiles never move or hide: a
tile whose subject is missing is dimmed with a hint — greyed surface, muted
title, greyed icon — and so are the cards inside its panel, so the state
reads the same from the ribbon and from the open panel. The panel still
contains exactly the control that fixes the missing state (the dimmed Analyze
tile opens the panel that tells you to load an experiment first), and a
dimmed tile or card stays clickable throughout. **Batch** and **Project** are
never dimmed — the two entry points are always available, and say their
state in words ("no project - open or create one") rather than by greying.
**Experiment** is the one exception the other way: with nothing loaded it is
dimmed *and* inert, because it holds no fix — its hint says where the fix is
("double-click a replicate in Project"). The five sub-tiles dim together
until a replicate is loaded.

The Hub is **Project-first** (`docs/adr/0008`): an experiment is loaded only
by double-clicking its row in the Project panel's replicates table, so there
is one subject at a time because there is one way to change it.  Loading a
replicate lights the Experiment tile — its name and tracking type on one
line, its fly counts (total, excluded, flagged) on the other, each worded to
fit the tile without an ellipsis — and opens the Analyze panel; the **status readout** filling the strip right of the
Experiment tile spells the same state out in full: project name and type,
path, replicate and analysis counts, and the loaded experiment (design
factors in its tooltip).

The panels:

- **Batch** — lights when the selected folder has Projects anywhere beneath
  it (the selection names a Batch *or* a Project — still exactly one
  working container).  Discovery is **recursive and stops at each Project**,
  so `Sept2026/ProjA` and `Archive/2025/ProjC` are both found and a row's name
  is its path inside the batch folder.  A checkable **projects table** lists
  every Project with its usable replicate count (`3/5`), its report status,
  and any **blocked experiments** in red; all are checked by default except a
  Project with nothing the run can use.  **Double-click a row to select that
  Project** — an ordinary selection change, so there is no "up to batch"
  button; **right-click** it to fix a blocked experiment or edit its removed
  regions, and **Rescan folder** walks the tree again after changes made
  outside the app.  The small **Apply removal sheet…** button at the right
  of the folder row writes a `removed_regions.csv` at the batch folder into
  the checked Projects' experiments now (§9.2.3); it is greyed out until the
  folder holds one.  A **Script** picker names the **designated Project
  Script** (default: each Project's own `batch` script), an opt-in **AI
  narrative of the batch** checkbox (§8.5), and **Run batch** runs the script
  in every checked Project (§8.5) — after a **review window** that states the
  target list, offers to file any recording still sitting loose at an
  experiment root, and previews (or declines) the removal sheet.  **Suppress
  new plot / output tabs**, ticked to begin with, stops a tab opening for
  every figure and saved file while it is ticked, for every run, not only a
  Batch Run: the Output and Errors tabs keep updating and every file is still
  written.  A plot you ask for with a **Plots** button opens either way.
- **Project** — three cards, in the order the work happens: **Create/Load**
  (the Project itself), **Experiments** (its replicates), **Analysis** (what
  you do with them).  None repeats the word Project, because the panel is
  already titled with it.
  - **Create/Load** — the read-only path box shows the selected folder (hover it
    for the full path), and there is one button per state a folder can be in:
    **Open Project** for a directory that already has a `project.yaml` (picking
    the one already open re-reads it from disk — there is no separate Reload
    button, the picker *is* the reload); **Create project…** for a Project that
    does not exist yet (you choose where it goes, name it, and fill in the
    design); **Initialize existing directory…** for a directory that exists but
    has no `project.yaml` (it keeps its name, its subdirectories become the
    replicates, and the design is inferred from the first one that has a
    config).  **Project design…** reopens the Project editor on the loaded
    `project.yaml`, and reads **Create config…** when the selected folder is not
    a Project yet; pointing the Hub at a folder that is *itself* an experiment
    makes it offer the **parent** instead, so the experiment becomes a
    replicate — a `project.yaml` written beside a `tracking_config.yaml` would
    be a Project with nothing to load.  Full width on its own row below them,
    **Validate YAMLs** checks the open Project's `project.yaml` *and* every
    replicate's `tracking_config.yaml` in one pass, their scripts included
    (§4).  A summary line under the
    buttons describes what is loaded.  There is no tracking-config picker here —
    `project.yaml` is fixed at the Project root, and each experiment's
    `tracking_config.yaml` lives one level down (use **Experiment configs…** in
    the Experiments card); QC is experiment-level and runs on the first load.
  - **Experiments** — the replicates themselves: a table with per-replicate
    status (**Experiment, Config, Flies, Excluded, Flagged, Report**;
    **double-click a row to load that replicate** — this is the only way to load
    an experiment. A replicate with no analysis yet runs QC as it loads, opens
    the QC viewer, and lands in the Analyze panel; an already-analyzed one is
    loaded as it is — no QC re-run, no QC viewer — and its Experiment group
    opens, where the **QC** tile opens its QC viewer and **Run QC** and **Run
    Analysis** redo either on request), and
    the same three cases one
    level down — **Create experiment…** (the replicate does not exist; it is
    scaffolded from the project design and only its name is asked for, which
    must be one Windows can make, §2.4),
    **Initialize existing directory…** (the directory is in the Project but has
    no config; any loose recording is filed into `data/`, every other loose file
    into `data/extra_files/`, and the config is scaffolded from the design), and
    **Experiment configs…** (create or edit each replicate's config in bulk).
    All three wait for a Project, because a replicate's design is inherited from
    `project.yaml`.  Subdirectories that hold no `tracking_config.yaml` are
    listed too, in italics with **Config: missing** — they are not replicates
    until they have one.
  - **Analysis** — the project-level actions over every replicate: **Create
    report** or **Update report** (the label follows whether
    `<project>_report.pdf` exists), **Plot editor…**, **AI narrative…**,
    **View reports** (opens the project report and every replicate report in the
    desktop's PDF viewer; enabled only once both kinds exist), and **Removed
    regions…** (§9.2.1).  At the bottom, a **Script** picker with **Run script** /
    **Edit scripts…** (§8.3; the built-in **Report pipeline** and **Standard
    pipeline** are always available).  **Run script** checks the script
    against the Project first (two Project Scripts of one name, an `only:`
    name that is no replicate, an experiment script found nowhere) and stops
    with a message before anything runs; then it unloads the loaded replicate,
    since the script rewrites the replicates' analysis.  A replicate's plot
    steps save their PNGs into its own `analysis/`, and the log names each
    one; no figure tab opens.  **Edit scripts…** brings the Script Editor
    already open on that `project.yaml` forward instead of opening a second.
- **QC** — **Open QC Viewer** opens the QC Viewer (§5.4) on the loaded
  experiment, analyzed or not, for every tracking type; **Run QC** runs the
  quality checks again and rewrites its `qc/` folder: the data-quality table
  and the QC plots, as a load that runs QC and **Run Analysis** write them.
  The tile's tooltip says how many QC plots that folder holds.  (Before 2026-12-08 the viewer
  opened only by itself, after a load that ran QC, and Run QC was **Run QC
  only** on the Analyze card.)
- **Analyze** — a **Faceted** checkbox (its label shows the configured
  cutoffs, and the buttons it applies to gain a `(facet)` suffix while it is
  on; for a DDrop Experiment, the **Tested between treatments** boxes, §4.1.2,
  in its place) over **Run Analysis**, **Create PDF Report**,
  **Summarize** and **Run pairwise comparisons** for the loaded experiment.
  With **Faceted** unticked, **Summarize** writes the flat summary only
  (and removes faceted summaries an earlier run left), and **Run pairwise
  comparisons** compares over the whole recording, to `*_Stats_flat.txt`;
  a DDrop Experiment, which has no phases, gets its full `*_Stats.txt` and
  `*_DDrop_Effects.csv`.  **Run Analysis** always uses the config's phases.
  Run Analysis and Create PDF Report ask for optional run notes.  All tasks run
  on a background thread; stdout/stderr streams to the **Output** tab in real
  time.
- **Plots** — dynamically populated with the faceted plots valid for the loaded
  tracking type (`plot_pi_facet`, `plot_totaldistance_facet`, etc.).  Each click
  adds a new tab to the PlotDock, rendered as a static PNG, whether or not the
  Batch panel's **Suppress new plot / output tabs** is ticked: you asked for
  it, and a Plots button writes no file.
- **Scripts** — lists saved analysis recipes from the active YAML's `scripts:`
  section.  **Run Script** / **Run All** executes them and routes each step's
  log output to the Output tab and each figure to a PlotDock tab (not while
  **Suppress new plot / output tabs** is ticked: the figure is then neither
  shown nor saved).  Author
  scripts from the Config Editor (see 5.3 and
  [the scripts guide](scripts_guide.md)).  The list is read again as each
  replicate loads, and from the recording's own config when a
  `tracking_member.yaml` names one.  Each step's lines reach the Output tab
  as they are written, and a `Saved:` line a step logs opens its file's tab.
  A script is checked before its first step runs (see the scripts guide),
  so a mistyped setting stops it with nothing done.
- **AI** — **AI summary…** opens a dialog to pick a provider (Anthropic or
  OpenAI) and model, then writes a one-page, clearly-labeled **AI Summary**
  of the loaded experiment's analysis to `analysis/<name>_AI_Summary.txt` and
  rebuilds the report PDF to embed it.  The action is offered only when an
  API key is present (`ANTHROPIC_API_KEY` / `OPENAI_API_KEY` in a `.env` file
  or the environment); the model dropdown refreshes itself monthly from the
  providers, with a manual refresh button.  Re-running the analysis deletes
  the saved summary so stale prose never sits beside fresh figures —
  regenerate it afterwards if wanted.  A failed call shows an error and never
  blocks the report.

There is **no Tools tile**: **Validate YAMLs** moved to the bottom of the
**Create/Load** card, opening a folder is the file manager's job, and
matplotlib's cache is now cleared automatically every time the Hub closes.
Closing the Hub with a Script Editor open that holds unsaved scripts asks
about them first (§5.3).

#### The output area (below the strip)

- The first tab is always **Output** — the chronological log of everything the
  Hub does.
- The second tab is **Errors** — a permanent tab that collects only warnings
  and errors (failed tasks with tracebacks, skipped or failed replicates, YAML
  validation problems, dismissed warning pop-ups, …) so they can't get lost in
  the normal output.  When issues arrive while you're on another tab, the tab
  title shows an unseen count, e.g. **Errors (3)**; viewing the tab resets it.
- Every plot or artifact opens as an additional closable tab.  Three buttons
  in the tab-bar corner clear things separately: **Clear Analysis Tabs**
  closes every plot and artifact tab at once and returns to the Output tab
  (Output and Errors are never closed), while **Clear Output** and **Clear
  Errors** empty those two logs.

---

### 5.3 Config Editor (`pytrack-config`)

Structured editor for `tracking_config.yaml` with five tabs wrapped in a Card
(for a DDrop Experiment, **Trials** takes the place of **Tracking regions**,
§4.1.2).  It opens on **About**:

- **About** — what the recording is (`about:`, §4.8), in three cards.
  *About this recording*: title (with a count against the 60 characters that
  fit a list), purpose, experimenter, series, and `run`, which is shown greyed
  when the file has one and cannot be typed; **Start from another
  recording…** asks for another recording's `tracking_config.yaml` and fills
  in what replicates share — experimenter, series, organism, sex, genotype,
  age at start, protocol, and the kinds and meanings of the factors and
  levels this config declares.  Your title, purpose and notes are left as
  they are, and nothing is saved until you save.  *The flies*: organism, sex,
  genotype and age at start.  Sex is one of **female**, **male**,
  **hermaphrodite** (for worms) or **mixed** (click the chosen one again to
  clear it): saved as a one-word list such as
  `sex: [female]`, and a file that lists more than one sex reads as mixed, as
  does a design with a factor of kind `sex`.  **Genotype** drops down the
  lab's genotypes, each as its name and ID (`W1118 (GEN-0002)`), after
  *mixed*, and takes typing; the list comes from LabData through the Lab Hub,
  so opened without the Lab Hub it is empty and you type the name.  A design
  with a Genotype factor of two or more levels fills in *mixed* (§4.8).
  *Protocol and notes*: **Protocol:** is a box of several lines, as tall as
  **Notes:**; **Version:** and **Link:** are one line each.
- **Design** — the *Experiment* card (Experiment type, Tracking type and
  Tracking rig, with the type's summary line); the *Design factors* card, one
  table of Factor, **Kind** and Levels (comma-separated) with **Add factor**,
  **Remove**, **Move up** and **Move down**; and the *What each level means*
  card, a row for each declared level with its meaning.  What you typed is
  kept while the factors change.  Rename a level and its row goes — its
  meaning is no longer written — while the others stay; rename it back and it
  is as it was.  A level the file describes but the design does not declare
  has no row: it is kept as it is, and saving notes that it is undeclared.
- **Global** — the data folder; optional facet cutoffs; the type's quality
  criteria (`min_transitions`, `min_movement`, `min_valid_fraction`); text
  fields for each parameter override; and, for a pairwise tracking type, a
  **Pairwise analysis** section with every setting of §4.1.1 (a counter shows
  only the distances it uses). Blank fields take the default the placeholder
  states.
- **Tracking regions** — one row per region.  **From data** takes the regions
  from the recording's ROI sheet (keeping existing treatments); an empty table
  is filled that way on open when the rig does not fix the plate.
  **Add region** adds a row, **Delete selected** deletes rows from the
  config, and **Generate N regions** bulk-fills `T_0`…`T_(N-1)`.
  **Import design CSV…** fills the treatments from a spreadsheet and
  **Export design CSV…** writes the design as a template (§4.1.2).  X/Y
  multipliers are restricted to `1` / `-1`.  The **Removed** and **Reason**
  columns are not part of the config: they leave a region's flies out of the
  analysis (§9.2.4).  New rows start blank, or already assigned when the
  design admits only one treatment (§4.2).
- **Counting regions** — treatment label → DTrack aliases.
An amber `●` dirty indicator beside the file path surfaces unsaved edits.

**If the file changed on disk.**  Another program can write a config while
the editor has it open — the Hub writing new Directional Hypotheses into a
replicate, or a catalogue rewriting `about:` once the recording is filed.
Before every save the editor compares the file with what it last read or
wrote.  If it differs, the save stops and says so, naming the sections that
differ (or that only comments or layout do), and you choose: **Reload from
disk** shows what the file holds now — your unsaved edits are lost and
nothing is written — **Overwrite** writes what the window shows, and
**Cancel**, the default, does neither.  Saving scripts from the Script Editor
opened in this window is not such a change.

#### Visual Script Editor

Open via the scripts icon in the top bar (its tooltip: *Open the Script
Editor*).  A non-modal window with three panes:

- **Palette** (left) — category-grouped tile list of the registered actions
  (`load_experiment`, `filter_by_quality`, `filter_by_region`, `run_qc`,
  `run_analysis`, `summarize`, `run_pairwise_comparisons`, `create_report`,
  plus one plot action per plot valid for the project's tracking type).
  Double-click to add a step.
- **Canvas** (center) — ordered step cards with the action's icon, a
  parameter-summary chip, and move-up / move-down / delete buttons.
- **Inspector** (right) — dynamic form for the selected step with widgets
  derived from the action's param schema (spinbox, combo, line edit, checkbox,
  browse-for-path, comma-list).  Red banner reports validation errors inline.
- **Preview** (bottom) — live YAML of the current script.

Scripts are stored under the `scripts:` key of the surrounding
`tracking_config.yaml`.  The Hub's **Scripts** card reads the same file, so
saving in the Script Editor makes scripts immediately runnable from the Hub.
**Save** refuses a script with no steps, a script with no name, and two
scripts of one name in a file, naming each.  Closing the editor, or the
Config Editor it was opened from, with scripts changed and not saved asks
**Save**, **Discard** or **Cancel**; **Reload** asks before dropping them.
A folder picked with a path field's browse button is written relative to
the experiment's folder, with `/`.

Opened on a Project's `project.yaml` (Project panel → Analysis card →
**Edit scripts…**), the
same editor gains a **level switcher**: **Project scripts** (the
project-action palette — §8.3) and **Experiment scripts** (the familiar
experiment palette, held centrally for every replicate).

**Full documentation — every action and its parameters, faceting rules, and
the two-level Project scripting model (§8.3) — lives in
[scripts_guide.md](scripts_guide.md).**

---

### 5.4 QC Viewer (`pytrack-qc`)

The Hub opens it after loading a replicate that has not been analyzed, and the
**QC** tile's **Open QC Viewer** opens it on the loaded replicate at any time;
`pytrack-qc /path/to/ExperimentDirectory` opens it outside the Hub.

- Left pane — **Trackers** table with columns `Tracker, HighQuality, NotFound,
  Indiscernible, StartMinutes, EndMinutes`. Rows tint green, yellow, or red
  against the experiment's QC cutoff, with the exact thresholds shown under
  the table; a filter box narrows by tracker name.
- Right pane — `PlotDock` holding a tab for each QC plot the run saved in
  `qc/` (`*_qc_*.png`), and four tabs that update when you select a tracker:
  - **Tracker — XY** — RelX/RelY scatter coloured by time (viridis).
  - **Tracker — Distance** — cumulative `Dist_mm` vs `Minutes`.
  - **Tracker — X/Y(t)** — stacked RelX(t), RelY(t) line plots.
  - **Tracker — Quality** — per-frame `DataQuality` category plotted as a
    time series so bad-tracking regions jump out visually.
- **Export data_quality.csv** writes the full table to disk for external
  review.
- **Removed regions**, under the trackers table, ticks a region out of the
  analysis with a **Reason**; **Save removed regions** writes
  `removed_regions.yaml` and re-filters the loaded experiment (§9.2.4).
- For a DDrop Experiment, **Removed flies** takes the place of Removed
  regions (`docs/adr/0026`): one row per fly, with its treatment and the tube
  it was in in each trial.  Selecting a fly draws its climbs in the **Fly —
  climbs** tab, one line per trial, the 25/50/75/90% heights dashed; selecting
  a tracker selects its fly.  **Save removed flies** writes `removed_flies:`
  in `removed_regions.yaml` and re-filters the loaded experiment.

### 5.5 Plot Editor (`pytrack-plots`)

Publication figures (see `docs/adr/0004`), rendered by **plotnine** — a
separate path from the PDF-report figures that shares the same summarized,
exclusion-filtered data.  The **Plot:** list offers only what the Project's
summaries can draw: preference index, time in region 1, movement and
transitions for Valence; for Paired Open Field, the share of time
interacting at each configured distance, centrophobism, exploration and
movement (`docs/adr/0016`).

- **Project-level tool.** Open a **Project directory** (or launch from the
  Hub's Analysis card): the faceted plots show all flies **pooled across
  replicates** (built from the replicates' filtered summaries), and a
  **Mark experiments** option gives each replicate its own point shape with a
  legend. `plot_specs.yaml` and `figures/` live at the **project root**.
  Opening a replicate directory redirects up to its Project; a standalone
  experiment is refused with guidance to create a Project around it first.
- **Two-layer model.** A named **Plot Style** holds the look shared across
  plots (figure size in mm, theme, font, geometry — jittered dots, boxplots,
  or both — point/mean styling, line weight for axes/ticks/borders, facet
  strip style: plain text or the ggplot-default bordered grey box with a
  choosable fill, an optional panel background color, and treatment colors); a
  per-plot **Plot Spec** holds content (labels, facet and treatment
  inclusion/order/renames, y-limits, reference line, independent per-facet
  y axes (`free_y`, the default for movement and transitions), and optional
  per-facet **p-value brackets** — Welch's t-test for two treatments, Tukey
  HSD beyond, the same policy as Stats.txt. With exactly **one** treatment
  shown there is no pair to bracket: the PI and Percentage plots instead print
  **`p = …`** above the group in each facet, its test against indifference —
  PI against 0, Percentage against 0.5 (§7). This goes by the treatments
  *shown*, so hiding one arm of a two-arm experiment also gives the remaining
  arm this label.) Both persist in `<project>/plot_specs.yaml`, written only
  by this app.
- **Edits save themselves.** `plot_specs.yaml` is rewritten about half a
  second after every change, before another project is opened in the same
  window, and on close — so the Hub's **Update report** and the
  `render_publication_figures` step always see what is on screen, with no
  save button to remember. If the file cannot be written (a read-only share,
  a project folder moved away) the status bar says so.
- **An empty preview says why.** When nothing can be drawn the preview pane
  names the cause instead of a plotting error — most often *"No fly has a
  treatment assigned"* (every region's `experimental_factors` is blank:
  assign treatments in the Config Editor and re-run the analysis), or every
  treatment hidden, no facet ticked, or no fly with a value for the metric.
- **The experiments.** When the Project treats each experiment as a factor
  (§8.6) and the experiments differ for a metric in a phase (p < 0.05), that
  phase's dots and means are corrected to the average experiment before
  pooling.  A line under the preview says **Corrected for the experiment** or
  **Pooled as measured**, with the p and any warning that the treatment's
  effect differs between experiments; the same sentence captions the figure
  in the Project report.  The brackets show each comparison's headline p,
  computed on the values as measured: the permutation p for Valence, the
  **Model p** for every other type.
- **Save style as…** captures the current look under a name so subsequent
  plots come out identical; **Set as project default** makes it the style the
  app auto-loads for this project.
- **Save SVG… / Save PDF…** write vector files (default
  `<project>/figures/<plot>.svg`), each with a PNG of the same figure at
  300 dpi beside it (`<plot>.png`), which LabData files with the Project's
  results and sends to its AI summaries, since no model reads an SVG. SVG text stays *editable text* in Adobe
  Illustrator (`svg.fonttype='none'`); PDF embeds TrueType fonts. The live
  preview is rendered from the same figure object that saving uses, so the
  file always matches the screen.
- **Headless re-render**: `Project(project_dir).render_figures(formats=("svg", "pdf"))`
  regenerates every figure the Project's summaries can draw, from
  `plot_specs.yaml` (defaults for a plot it does not name), without the app.
  Like the Plot Editor, it draws the replicates' phase summaries
  (`_Summary_Facet.csv`); with none, both say which is the case: no replicate
  analysed yet, a D-Drop Project (whose analysis writes none, so neither can
  draw it yet), replicates whose configs set no phases, or replicates whose
  last run was flat.  It is
  also available as the `render_publication_figures` Project Script action,
  whose `format` is `svg`, `pdf`, `both` or `png`.  An SVG or PDF gets its PNG
  beside it there too.

---

## 6. Running the pipeline from a notebook or script

The analysis pipeline is also available as a Python API.  This is the approach
used in `Notebooks/SimpleTracker.ipynb`.

### Setup

```python
import warnings
warnings.filterwarnings("ignore")

# PyTrackingAnalysis is installed as a package by `uv sync`, so import it by its
# full dotted path. This works from any working directory — no os.chdir needed.
from pytrackinganalysis.Experiment import Experiment, batch_analyze
```

### Single experiment

```python
# Pass the experiment directory — the one containing tracking_config.yaml and data/
exp = Experiment("./Data/Trial1/")

# To analyse a project against a second config in the same directory, name it.
# Without this the filename tracking_config.yaml was joined on unconditionally,
# so an alternative config could be validated but never actually used.
exp_alt = Experiment("./Data/Trial1/", config_path="alt_config.yaml")

# Human-readable summary of the loaded experiment
print(exp)

# Detailed per-tracker overview (also saved to analysis/)
exp.experiment_summary()

# Data quality report (also saved to qc/)
exp.qc(cutoff=0.9)       # cutoff = minimum fraction of valid frames per tracker

# Save summary CSVs (flat + faceted) to analysis/
exp.save_summary()
exp.save_summary(faceted=False)   # flat only; removes faceted files an earlier run left

# Run the statistics (pairwise comparisons, or tests against indifference
# with a single treatment) and save results to analysis/
exp.stats()
exp.pairwise_comparisons(faceted=False)   # the Hub's flat Pairwise: the whole recording,
                                          # to *_Stats_flat.txt beside *_Stats.txt
                                          # (no windows, as DDrop: the full *_Stats.txt)

# Save plots to analysis/ as PNG files
exp.save_plots()

# Build a multi-page PDF report at the experiment directory's root
exp.create_report()

# Optionally attach run notes — rendered near the top of the report and saved
# as <Experiment>_Notes.txt in analysis/ (the Hub prompts for these when you
# press Run Analysis / Create PDF Report; blank clears saved notes).
exp.create_report(notes="Pilot run; lights at 50% intensity.")

# Optional AI Summary (needs ANTHROPIC_API_KEY or OPENAI_API_KEY in .env or
# the environment). Writes analysis/<name>_AI_Summary.txt; the report embeds
# it while that file exists, and run_analysis() deletes it (it describes a
# single analysis run).
exp.generate_ai_summary("anthropic")            # or "openai"; model=... to pick one
exp.create_report()                             # now carries the AI Summary section

# ── OR run the complete pipeline in one call: ────────────────────────────────
exp.run_analysis()       # summary → qc → save_summary → stats → save_plots
exp.run_analysis(faceted=False)   # the same over the whole recording, as if
                                  # the config set no windows (statistics to
                                  # *_Stats_flat.txt; faceted files removed)
exp.create_report()      # PDF report (separate call so you can skip it)
```

For a **Valence Experiment** the report opens with type-specific sections
before the generic figures: the **headline result** (per-animal PI during the
Experiment phase — the phase the primary result is read from — with a
pairwise-comparison table), **preference over time** (sliding-window PI,
treatment mean ± SEM, phase boundaries marked), and **emergence &
persistence** (each animal's PI across phases plus the within-animal change
from Acclimation to Experiment). A Custom Experiment gets the generic report
unchanged.

### Accessing individual plots interactively

Inside a Jupyter notebook with `%matplotlib inline`:

```python
# These display the plot inline in the notebook (not saved to disk).
exp.arena.plot_pi()
exp.arena.plot_pi_facet(cutoffs=[10, 70])
exp.arena.plot_percentage_facet(cutoffs=[10, 70])
exp.arena.plot_transitions_facet(cutoffs=[10, 70])
exp.arena.plot_totaldistance_facet(cutoffs=[10, 70])
```

Every `*_facet` method requires `cutoffs`, either explicitly or via
`facet_cutoffs` in the config; calling one without them raises rather than
guessing.  They previously defaulted to a literal `(10, 70)`, so a project with
no cutoffs configured produced plots split at 10 and 70 minutes sitting beside
whole-recording p-values, with nothing marking the discrepancy.

The available plot methods depend on `tracking_type`:

| `tracking_type` | Plot methods |
|-----------------|-------------|
| `TRACKER` | `plot_totaldistance_facet` |
| `TWOCHOICETRACKER` | `plot_pi_facet`, `plot_percentage_facet`, `plot_transitions_facet`, `plot_totaldistance_facet` |
| `TWOCHOICECOUNTER` | `plot_pi_facet`, `plot_percentage_facet` |
| `XCHOICETRACKER` | `plot_adjusted_x_position_facet`, `plot_totaldistance_facet` |
| `PAIRWISEINTERACTIONTRACKER` | `plot_interactions_facet`, `plot_totaldistance_facet` |
| `PAIRWISEINTERACTIONCOUNTER` | `plot_interactions_facet` |
| `DDROPTRACKER` | `plot_ddrop_climbing`, `plot_ddrop_metrics`, `plot_ddrop_latency`, `plot_ddrop_structure` (no phases, so no `cutoffs`) |

### Projects from Python

The `Project` object (§8) mirrors everything the Hub's Project panel does:

```python
from pytrackinganalysis.project import Project, create_project_file

# One-time: turn a directory of replicate experiment directories into a
# Project by writing the project.yaml marker (idempotent; preserves keys).
# The Project is named after its folder; pass name= only to choose another.
create_project_file("./MyStudy/")

prj = Project("./MyStudy/")        # discovers replicates, validates the design
print(prj.experiment_names)        # the replicate directories
print(prj.warnings)                # non-fatal differences (rigs, cutoffs, …)

prj.run_all()                      # run_analysis + report in every replicate
prj.build_combined_analysis()      # pooled CSVs + pooled/mixed stats → <project>/analysis/
prj.render_figures(formats=("svg",))   # publication figures from plot_specs.yaml
prj.generate_ai_summary("anthropic")   # optional AI narrative (embedded below)
prj.create_report()                # <project>/<project>_report.pdf
```

`Project(...)` raises with a per-replicate problem list when a replicate does
not match the design in `project.yaml` (or, without a `design:` section, when
replicates disagree on experiment type or design factors/levels).
`build_combined_analysis()` deletes any saved AI narrative — like
`run_analysis()`, the narrative describes a single build.

### Legacy batch processing from a script

```python
results = batch_analyze("./Data/")

for path, status in results.items():
    tag = "OK  " if status == "ok" else "FAIL"
    print(f"  {tag}  {path}")
    if status != "ok":
        print(f"       {status}")
```

`batch_analyze` — the legacy Python batch helper, experiment-level and
pre-Project — scans every immediate sub-directory of the supplied path,
identifies valid experiment directories, runs `exp.run_analysis()` and
`exp.create_report()` on each, and returns a `{path: "ok" | error_message}`
dictionary.  It is unrelated to the Hub's **Batch Runs** (§8.5), which run a
designated Project Script across many Projects.

---

## 7. Understanding the outputs

All outputs are written relative to the experiment directory (project-level
outputs to the Project root — see the last table below).  Every `.csv` here
is UTF-8 with a byte order mark, so Excel opens it as UTF-8 (§2.4); read it
in R with `fileEncoding = "UTF-8-BOM"`.

### `analysis/` — main results

| File | Contents |
|------|----------|
| `*_experiment_summary.txt` | Rig settings, parameters, a formatted description of the experimental design (factors, region assignments, non-unit multipliers, counting regions, cutoffs), data quality overview, per-tracker table |
| `*_Summary.csv` | Per-tracker summary statistics (one row per tracker) — for a pairwise tracker, **one row per Pair**, each fly's own measures averaged across the Pair (`docs/adr/0013`). For Valence, a `LowMovementFlag` column marks flies flagged by the low-movement check (they remain in the data); for Paired Open Field, `PossiblyDeadFlag` and `ROICheckFlag` |
| `*_Summary_Facet.csv` | Same, split into the time phases defined by `facet_cutoffs`.  A flat run (the **Faceted** box unticked, or a script step with `facet: false`) writes none, and removes one an earlier run left, with `*_Summary_Facet_PerFly.csv` and the faceted plots, so nothing pools or shows them beside the flat results |
| `*_Summary_PerTrial.csv` | DDrop only: every tube of every trial; `*_Summary.csv` holds one row per fly (§4.1.2) |
| `*_Summary_PerFly.csv`, `*_Summary_Facet_PerFly.csv` | Pairwise trackers only: the same summaries one row per fly, for inspection. Nothing statistical reads them — the Pair is the unit |
| `*_Excluded.csv` | Every fly left out of the analysis — name, region, treatment, transition count in the primary phase (Valence) or valid-tracking fraction (Paired Open Field), and a `Reason`: your own removal (`Removed: dead at ~20 min`), the type's criterion (`Low transitions`, `Low tracking`), or both on one row; a fly a script's filter step left out reads `Script filter: …` with its reason, for as long as that script runs. Written even when no fly was excluded, so absence never needs interpreting |
| `*_Stats.txt` | Pairwise statistical comparisons across treatment groups: independent two-sample **Welch's** t-test (unequal variance) when there are exactly two treatment levels, Tukey HSD when there are three or more. Each line carries both groups' N, mean and SD, and any trackers dropped for having no numeric value in the window are counted explicitly. Faceted runs append a note stating how many uncorrected tests were run and the Bonferroni-adjusted threshold. Pass `equal_var=True` to `run_pairwise_comparisons` for the classic Student's test. With a **single treatment level** there is no pair to compare, so `FinalPI` and `FinalPercentage` are each **tested against indifference** — PI against 0, Percentage against 0.5 (50%) — with a two-sided one-sample t-test per phase ("Test against indifference" blocks); other metrics stay *Not applicable*. A phase whose values are all identical has no spread to test, and the file says so. |
| `*_Stats_flat.txt` | The flat pairwise comparisons, over the whole recording, of an experiment whose config sets windows: written by a flat Pairwise or Run Analysis, so the windowed `*_Stats.txt` is never replaced by them |
| `*_DDrop_Effects.csv` | DDrop only: every measure, every pair of treatments — Welch's t, Cohen's d and a Benjamini–Hochberg q (§4.1.2) |
| `*_Notes.txt` | (Optional) The run notes typed at **Run Analysis** / **Create PDF Report**; printed near the top of the report |
| `.pytracking_run.json` | The run manifest: when the last run began, its cutoffs (none for a flat run) and tracking type, and where the recording was read from (§4.7) |
| `made_with.json` | Which version of pyTrack made these results, and from what: the version and its commit, the libraries, the settings, each raw file with its size and SHA-256, and the flies you removed. LabData reads it when the analysis is marked done; nothing compares it, so a newer pyTrack does not make a result old. A part saved again on its own has its own until the next whole run: `made_with_Summary.json` (Summarize), `made_with_Stats.json` and `made_with_Stats_flat.json` (Pairwise). A flat run writes `made_with_flat.json`, since it leaves the windowed `*_Stats.txt` as it was |
| `*_plot_*.png` | One PNG per plot type, named after the plot method |
| `*_AI_Summary.txt` | (Optional) The saved AI Summary; provenance (provider, model, date) on the first line. The report embeds it while this file exists; **every `run_analysis()` deletes it** so it can never describe a stale run |
| `ai_narrative.md` | (Optional) The same AI Summary as Markdown, under a fixed, name-independent filename so `**/ai_narrative.md` finds every narrative in a tree. Written and deleted with its `.txt` sibling |
| `<name>_report.pdf` | **Written to the experiment directory root** (beside `tracking_config.yaml`), named and titled after that directory. Multi-page PDF: cover with status lines → notes and AI Summary (when present) → analysis figures (per-phase when faceted) → statistical-comparisons table (or, with a single treatment, the **Tests against indifference** table) → structured experiment summary → QC figures (data quality plus per-tracker transitions/min and movement bars). A Markdown copy, `<name>_report.md`, with its figures in `<name>_report_figures/`, is written beside it, even when the PDF cannot be, and the Hub shows it as a tab in its output panel |

The experiment directory root also holds two **inputs** you may edit by hand:
`tracking_config.yaml` (the design) and, when you have declared any,
`removed_regions.yaml` (the regions you removed — §9.2.2).  Neither is
regenerated by a run.

### `qc/` — data quality

| File | Contents |
|------|----------|
| `*_data_quality.csv` | Per-tracker fraction of valid (non-missing) frames; trackers below `cutoff` are flagged |
| `*_qc_*.png` | The QC plots the QC Viewer shows as tabs: the per-tracker XY grid (DDrop: `*_qc_ddrop_trials.png`), and movement (and, for two-choice, transitions) per phase |

### Project outputs (Projects only — at the Project root)

`<project>` below is the Project's folder name, unless `project.yaml` sets a
different `name:` (§3).

| File | Contents |
|------|----------|
| `analysis/<project>_Summary.csv` / `_Summary_Facet.csv` | The Combined Analysis: each replicate's *filtered* summaries stacked with an `Experiment` first column |
| `analysis/<project>_Excluded.csv` | All replicates' excluded flies, tagged by replicate |
| `analysis/<project>_Stats.txt` | Pooled per-fly Welch/Tukey tests beside the mixed-model p-values (treatment fixed, experiment random intercept), plus any cross-replicate warnings. When the Project treats each experiment as a factor (the default, §8.6) and has two or more replicates, the headline is the **Model p**, the experiment a fixed effect (Valence: the permutation p, shuffled within replicates), and a section **The experiments** says for each measure whether the experiments differ, whether its figures were corrected, and any treatment-by-experiment warning. A single-treatment Project gets a **Tests against indifference** section instead: PI against 0 and Percentage against 0.5, pooled one-sample t-test beside an intercept-only mixed model (experiment random intercept; needs two or more replicates, else `—`) |
| `analysis/<project>_Experiment_Factor.csv` | With the experiment as a factor and two or more replicates: one row per metric and phase, with `experiment_p` (do the experiments differ), `corrected`, `interaction_p` (does the treatment's effect differ between them), a `note` saying why a measure was analysed without the experiment, and `shifts`, how far each experiment's values were moved |
| `analysis/<project>_Summary_Facet_corrected.csv` (`<project>_Summary_corrected.csv` without phases) | Written when at least one measure was corrected: the table the figures are drawn from, each corrected metric moved to the average experiment in the phases where its experiments differ, every other cell as measured. A rebuild that corrects nothing removes it |
| `analysis/made_with.json` | Which version of pyTrack made the Combined Analysis, and from what. The raw files are the replicates', each named `<replicate>/<file>` and taken from the replicate's own `made_with.json`; a replicate analysed before pyTrack wrote that file gives the names alone |
| `analysis/<project>_AI_Summary.txt` | (Optional) The AI narrative; deleted by every `build_combined_analysis()` and recreated by **AI narrative…** |
| `analysis/ai_narrative.md` | (Optional) The same narrative as Markdown, with front matter naming the level, model, and replicates. A fixed filename, so `**/ai_narrative.md` finds every narrative in a tree; written and deleted with its `.txt` sibling |
| `plot_specs.yaml` | Publication-figure Plot Specs + Plot Styles (written by the Plot Editor, which saves every edit within about half a second) |
| `figures/*.svg` / `*.pdf` | Vector publication figures rendered from the pooled data, corrected to the average experiment where the experiments differ (§8.6) |
| `figures/*.png` | A PNG of each of those figures, the same figure at 300 dpi, for LabData's AI summaries, since no model reads an SVG |
| `<project>_report.pdf` | The Project Report: cover with per-replicate status → AI narrative (when present) → pooled publication figures (each captioned **Corrected for the experiment** or **Pooled as measured** when the Project treats each experiment as a factor) → pooled + mixed statistics table (single treatment: the **Tests against indifference** table) → the table **The experiments** → per-replicate summary table. A Markdown copy, `<project>_report.md`, with its figures in `<project>_report_figures/`, is written beside it and shown as a tab in the Hub's output panel |

---

## 8. Projects: replicates and combined analysis

A **Project** groups replicate experiment directories of one design under a
parent directory marked by a `project.yaml` (layout and design rules in §3;
`docs/adr/0005`).  It replaces the retired batch-over-experiments mode: the
Hub's Project panel runs every replicate, pools their results into a Combined Analysis, renders
project-level publication figures, and builds a Project Report.

### 8.1 Creating a Project

- **New study** — **Project → Create/Load → Create project…**: pick/create the parent
  directory and edit the project **design** (experiment type, design factors
  and levels, facets, quality criteria, counting-region names).  The design
  is seeded from the Experiment Type's defaults.  A new folder, or a
  Project name, that Windows cannot make is refused (§2.4).  An empty
  Project is valid —
  add replicates with **Experiments → Create experiment…**, which scaffolds
  each new `tracking_config.yaml` *from the design* — or, once the Project
  has a replicate, from the first one, without that recording's
  `data_folder:` and with only the shared part of its `about:` (§4.8).
- **Existing replicates / retired batch-over-experiments parent** — run
  **Initialize existing directory…** on the parent: it keeps its own name, its
  subdirectories become the replicates, the dialog infers the design from the
  first replicate that has a config, and `project.yaml` is written there;
  nothing inside the replicate directories changes.
- **Existing folders without configs** — the subdirectories are listed in the
  replicate table as **Config: missing**.  **Experiment configs…** gives each
  one a `tracking_config.yaml` from the project design (**Create all
  missing** does the lot), then opens any of them in the Config Editor to
  assign that recording's regions.  Existing configs are never overwritten.
  For a single folder, **Initialize existing directory…** does the same and
  also files a recording still sitting loose at its root into `data/`.

The same dialog holds **Treat each experiment as a factor**, ticked to
begin with: how the Combined Analysis pools the replicates (§8.6).

Opening a Project **hard-validates** every replicate's resolved config
against the design and refuses to load on a mismatch, naming the offending
replicate and key.  Region→treatment assignments, counting-region aliases,
fly counts, and rigs may differ; differing cutoffs or quality criteria are
surfaced as warnings, not errors.

### 8.2 The Project panel workflow

With a Project selected, the Hub's **Project** panel (§5.2) holds the
replicate table plus the project actions.  For a full refresh, use **Create
report** before `<project>_report.pdf` exists or **Update report** after it
exists; both labels run every replicate, rebuild Combined Analysis, and write
the Project report.

The remaining Project actions build on that refresh:

1. **Plot editor…** — curate the pooled publication figures (§5.5) from the
   Combined Analysis created by the report refresh.  Edits save themselves
   to `plot_specs.yaml`; run **Update report** to rebuild the PDF with them.
   (Only the Project report uses these figures — each replicate's own report
   keeps its standard analysis plots.)
2. **AI narrative…** — optional AI-written narrative for the Project Report
   (same rules as the per-experiment AI Summary: key-gated, clearly labeled,
   deleted by the next combined-analysis build).  It rebuilds the Project
   report immediately so the PDF and saved text agree.

Double-click a replicate row to open it as the current experiment; the
regular Analyze/Plots/Scripts/AI cards then apply to it, while the project
actions above keep applying to the whole set.  The two contexts are
independent, so nothing has to be closed to get back to the Project.  A report
refresh rewrites every replicate's analysis and therefore unloads the current
experiment rather than leave it holding results that no longer exist; so does
**Run script**, for the same reason.

For anything more specific than the Hub's full report refresh, use a Project
Script.  Its steps are the Project card's own: create / update the report
(which analyzes every replicate and pools them), publication figure rendering,
the AI narrative, a design check, and `run_in_experiments`, which runs a named
Experiment Script in every replicate.

### 8.3 Project Scripts (two-level scripting)

Projects have their own saved scripts (`docs/adr/0006`) — same
`{name, steps}` shape and the same visual editor as experiment scripts, but a
separate **project-action** palette: `validate_design`, `run_in_experiments`,
`project_report`, `render_publication_figures`, and
`generate_ai_narrative` (soft-fail).  They live under `scripts:` in
`project.yaml`; the levels cannot mix.  Each action mirrors a Project-card
button, which is why `project_report` is the whole **Create report**
sequence — analyze every replicate, pool, then render the PDF — rather than
three separate steps.  Scripts saved when `run_all_analyses` and
`build_combined_analysis` were their own actions still run: both are
absorbed into `project_report` at load.

The one bridge to experiment level is **`run_in_experiments(script: NAME)`**:
it runs the named *experiment-level* script in every replicate — resolved
first from the Project's central `experiment_scripts:` section (one recipe
for all replicates, never copied into their configs), falling back to a
script of that name in each replicate's own `tracking_config.yaml`.  A legacy
batch parent therefore still works: `run_in_experiments(script: batch)` runs
the old per-folder `batch` scripts unchanged.  Execution is
replicate-by-replicate with per-replicate log prefixes and continue-on-error.

`run_in_experiments` also takes an optional **`only:`** parameter — a list
of replicate directory names; blank means every replicate.  The Script
Editor renders `only:` as a checkable replicate list when editing a
`project.yaml`.  A name matching no replicate is logged and counted in the
failure summary while the run continues; the Hub additionally **pre-checks**
scripts before running, so unknown `only:` names, a script name that
resolves nowhere, two Project Scripts (or two central experiment scripts) of
one name, or a central script whose `load_experiment` step names a folder
other than the replicate it runs in abort with a message before anything
runs.  Every step's settings are checked too before the first step: an
unknown setting, a value of the wrong kind, a choice outside its list or a
required value left blank stops the script with nothing done.

The Analysis card's **Script** picker always includes two built-ins — zero
authoring gets a complete run.  Neither is ever written to `project.yaml`, so
both track the shipped default.

- **Standard pipeline** — `validate_design` → `project_report` →
  `render_publication_figures` (SVG).
- **Report pipeline** — `project_report` → `render_publication_figures`
  (SVG), the latter dropped for a Project with no `plot_specs.yaml`.  This is
  the **Create report** button plus curated figures; it omits the
  `validate_design` gate, which would fail Projects mid-migration.  Every new
  `project.yaml` is seeded with these steps as its own script named `batch`,
  and that script, not the built-in, is what a Batch Run runs by default
  (§8.5).

Both put the figure step *after* the report: `project_report` is what analyzes
the replicates, and `render_publication_figures` reads their saved summaries,
so the other order fails on a Project nobody has analyzed yet.  **Edit
scripts…** opens the Script Editor on `project.yaml` with the level switcher
(§5.3).

### 8.4 Fixed pipeline from Python

```python
from pytrackinganalysis.Experiment import batch_analyze

results = batch_analyze("./ParentFolder/")   # {path: 'ok' | error message}
```

The legacy `batch_analyze` helper runs `run_analysis()` + `create_report()` on every immediate
sub-directory that contains a `tracking_config.yaml` and a `data/` folder with
at least one `.xlsx`; other directories are skipped.  Optional arguments:
`cutoffs` (override every experiment's facet cutoffs), `qc_cutoff` (default
0.9), and `force_preprocessing`.  It needs no `project.yaml` and builds
nothing at the parent level — for the pooled Combined Analysis and Project
Report, use the `Project` API (§6) or the Hub's Project panel; to run many
*Projects* at once, use a Batch Run (§8.5).

**Preparing many folders at once:** the Hub's **Batch tools** dialog (copy
one master YAML into every sub-directory, bulk-rename sub-directories,
convert flat layouts into the `data/` structure, combine summary CSVs) was
removed in favour of the Project workflow: **Experiment configs…** scaffolds
a design-conformant config per replicate (§8.2), **Create experiment…**
creates the `data/` structure for a new one, and Combined Analysis pools the
summary CSVs (§6).

### 8.5 Batch Runs: many Projects at once

A **Batch** is structural: a directory with Projects anywhere beneath it —
found by a recursive walk that stops at each Project (`docs/adr/0009`) — the Project↔experiment rule one level up.
Nothing marks it, and it is a processing convenience only: a Batch never
pools results across Projects (each keeps its own design and outputs), and
its only artifact of its own is an optional `batch.yaml`.

Selecting such a folder in the Hub lights the leftmost **Batch** tile
(§5.2).  Its panel lists the Projects in a checkable table, a **Script**
picker names the **designated Project Script**, and **Run batch** executes
that script in every checked Project — sequentially in name order,
continue-on-error, with per-Project log prefixes and a per-Project summary
at the end (the `run_in_experiments` semantics one level up).  A run in
which a Project failed is marked failed, never as a success and never as a
crash: its last line in the Output tab says how many Projects completed and
names the rest, and the Errors tab names each one with its reason.  The run
unloads the loaded experiment first, because it rewrites every replicate's
analysis.  A folder without a `project.yaml` is just a folder: the walk goes
on into it, which is how a Project at any depth is found.  A Batch Run
**never creates or upgrades** a `project.yaml`.  There is no third script
level: the thing a Batch Run runs *is* a Project Script.

The designation resolves per Project, in order:

1. `batch.yaml`'s `project_scripts:` section — Project Scripts held
   centrally at the Batch root so one recipe serves every Project (the
   `experiment_scripts:` idea one level up);
2. the Project's own `scripts:` section;
3. the built-ins (**Report pipeline**, **Standard pipeline**).

A name that resolves nowhere fails that Project; the run continues and the
summary says so.

With no designation (the default), each Project runs its own script named
`batch`, or its first script if that one was renamed.  Every new
`project.yaml` is seeded with it, holding the **Report pipeline**'s steps
(§8.3): `project_report` → `render_publication_figures`, the figure step
skipped for a Project with no `plot_specs.yaml`.  Zero authoring therefore
makes a Batch Run mean "press **Create report** on every Project", without
rendering uncurated default-spec figures unattended, and you can read and
change what it does per Project in the Script Editor.  A Project with no
Project Script does not run: it is reported and skipped, and the run goes on.
`batch.yaml` is lazy — it is written only when the designation is changed
away from that default (a `script:` key) or a `project_scripts:` section is
authored by hand; leaving the default selected never creates the file.

### The Batch AI narrative

The Batch panel also carries an opt-in **AI narrative of the batch**
checkbox.  With it ticked (the provider is chosen *before* the run starts),
the Batch Run finishes by reading every Project's `analysis/ai_narrative.md`
and asking the provider to synthesize them into **`batch_ai_narrative.md`**
at the Batch root: results across the batch, compromised designs, and
Projects that lost many flies — deliberately skipping the per-Project detail
that lives one level down.  It is a **synthesis, not a pooling**; a Batch
never combines data across Projects.

Because the default `batch` script rebuilds each Combined Analysis, and that
deletes the Project's narrative, most Projects have none left by the time the
batch narrative is written — so a Project without one gets a narrative
generated first (an extra provider call, logged as one).  A Project that
cannot produce one is named and skipped, and the front matter of
`batch_ai_narrative.md` records which Projects the prose actually covers.

### Results

Per-replicate results always land in each experiment's own `analysis/` and
`qc/` folders; the pooled artifacts land at the Project root (§7) — the two
levels never mix outputs.  A Batch Run writes only into each Project the
same way: the Batch folder itself gains at most a `batch.yaml` and, when the
narrative was requested, a `batch_ai_narrative.md`; no batch-level *analysis*
outputs exist.

---

### 8.6 The Experiment as a factor

Replicates are recorded on different days, plates and batches of flies, so
their flies can differ for reasons the treatments do not explain.  A Project
therefore treats each experiment (each replicate) as a factor when it pools
them, unless you turn that off.  The choice is the tick box **Treat each
experiment as a factor**, on the **Combined Analysis:** row of the Project
dialog that **Create project…**, **Initialize existing directory…** and
**Project design…** open.  It is ticked for a new Project, and saved as `experiment_factor:` at the top of
`project.yaml` (`true` when the key is absent), never under `design:`: it is
how the Project pools its replicates, not a setting they share, so no
replicate carries it and none is checked against it.  Turning it on or off
asks only for the Combined Analysis again (**Create report** / **Update
report**), never for a replicate's analysis.

With it on, and two or more replicates:

- **The headline test has the experiment in its model.**  A Valence
  Project's Permutation Test shuffles labels within each replicate, with the
  replicate a fixed effect in its statistic, and a single treatment's
  Sign-Flip Test flips the replicate-adjusted t (see the
  [permutation guide](permutation_guide.md)).  Every other type's headline
  becomes the **Model p**: each pair's contrast in
  `Value ~ experiment + treatment`, the experiment a fixed effect, over a
  robust standard error.  The pooled Welch/Tukey p and the mixed-model p stay
  beside it.
- **Each measure is tested for a difference between the experiments.**  A
  measure is one metric in one phase; the test is the experiment's row in
  `Value ~ treatment + experiment`.
- **Where the experiments differ (p < 0.05), that measure's figures are
  corrected:** each value is moved to the average experiment before pooling,
  in the measure's own units.  The Plot Editor says under its preview, and
  the Project report under each figure, **Corrected for the experiment** or
  **Pooled as measured**, with the p.  The tests themselves are always
  computed on the values as measured.
- **Whether the treatment's effect differs between experiments** is tested
  too, and only ever reported as a warning; no model includes that
  interaction.
- **Where the experiment cannot be told apart from the treatment** (each
  replicate holds treatments no other replicate holds), the measure is
  analysed without it, and the output says why.
- **DDrop** stratifies its Cox model and log-rank test by replicate and gives
  the model of reaching the top each replicate as a fixed effect.

`<project>_Stats.txt` gains a section **The experiments**, and the report a
table of the same name, saying for each measure whether the experiments
differ, whether its figures were corrected, and any warning.  The tables as
measured are written as before; `<project>_Experiment_Factor.csv` and, when a
measure was corrected, a corrected copy of the table the figures are drawn
from go beside them (§7).

With it off, every replicate's flies are pooled as they were measured, as
before this option existed.  A Project of one replicate has no factor and is
not changed.  A value of `experiment_factor:` that is neither true nor false
stops the Project loading, with the reason; **Project design…** shows it
ticked, and saving writes `true` or `false`.

---

## 9. Removed regions: excluding flies you observed

Some flies are lost in ways no automatic criterion can detect.  A fly dies
forty minutes into a seventy-minute recording, escapes while the plate is
loaded, or the well was empty from the start.  The tracker keeps producing
rows regardless — a corpse is still a blob with a position — so the pipeline
has no way to know.  Only the person at the rig knows, which is why a
**Removed Region** is declared by hand.

Two automatic mechanisms already act on the analysis population, and a removal
is a third, deliberately different thing:

| Mechanism | Who decides | Effect |
|-----------|-------------|--------|
| **Low-transition exclusion** (§4.2) | The pipeline, from `min_transitions` | Removes the fly from every result |
| **Low-movement flag** (§4.2) | The pipeline, from `min_movement` | Reports the fly; **never** removes it |
| **Removed region** | You, from what you saw | Removes every fly in the region from every result |

Removals are **not** a Valence feature.  The low-transition exclusion is
Valence policy, but a dead fly is a fact about the recording, so a removal
applies to any experiment type — `TRACKER`, `TWOCHOICECOUNTER`, a Custom
experiment with no type at all.

### 9.1 What a removal means

**The unit is the tracking region, not the fly.**  You tick `T_14`, not
`T_14_0`.  A region is what you actually observe at the rig, it is already the
addressable key in `tracking_regions:`, and it survives a DTrack re-export
that renumbers object IDs.  Every tracker in the region goes: for the usual
one-fly-per-well plate that is exactly one, and for a counter-class experiment
(where a "tracker" is the region itself) it is the counter.  A well holding
two animals loses both — the well is what you declared dead.

Region matching is on the underscore boundary, so `T_1` removes `T_1` and
`T_1_0` but never `T_10_0`, the well next door.

**Removal is all-or-nothing.**  There is no "exclude only after minute 45".  A
dead animal still registers as occupancy wherever it died, so its Preference
Index is dragged toward ±1 and its Transitions count collapses — the numbers
are unreliable for the *whole* recording, not just the tail.  Censoring at a
time of death would also give different flies different observation windows,
which would silently compare sixty-minute flies against thirty-five-minute
ones in the pooled tests and the mixed model.

**Every removal carries a reason.**  Free text, in your words: `dead at ~20
min`, `escaped during transfer`, `well flooded`, `never loaded`.  A removal
entered without a reason is recorded as `Undefined` rather than as nothing,
because the reason is what makes the audit trail readable six months later.

### 9.2 Declaring a removal

Several ways in, one source of truth.  The Hub window, the removal sheet, and
the Config Editor and QC Viewer for one replicate (§9.2.4) all end up writing
the same file: `removed_regions.yaml` inside the experiment directory.

#### 9.2.1 The Hub: Project → Removed regions…

The everyday path.  Select the Project, open the **Project** tile, and press
**Removed regions…** in the Analysis card.  (From a Batch, **right-click** a
row in the projects table and choose *Removed regions in …* — double-click is
already taken: it selects that Project.)

The window lists every tracking region of every replicate in the Project:

| Column | Meaning |
|--------|---------|
| **Remove** | Tick to remove; already-declared regions open ticked |
| **Experiment** | The replicate directory name |
| **Region** | The region key as `tracking_config.yaml` spells it |
| **Treatment** | That region's `experimental_factors`, so you can see what you are dropping |
| **Data** | `no data` when the replicate has been analyzed and that region produced no tracker at all — an empty well.  Blank for a replicate that has not been analyzed (nothing is known yet), and blank for a region that produced a fly, *including one that is currently excluded* |
| **Reason** | Free text, editable.  Ticked and left blank ⇒ `Undefined` |

Use **Filter** to narrow to one replicate (`Rep3`) or one region (`T_14`), and
**Show removed only** to review what is already declared.  Only regions the
config declares are listed — the config's plate is the addressable set, and
reading it costs no raw-data parsing, so a Project of eighty replicates opens
instantly.

**Save** writes one `removed_regions.yaml` per replicate you changed, and logs
each file in the Hub output.  **Cancel** discards everything.  Un-ticking a
region deletes its declaration — that is the only way to un-remove a fly, and
it is deliberately an explicit act.

If the experiment you have loaded in the Hub is one of the ones you changed,
its Arena is re-filtered immediately: press a plot button straight afterwards
and the removed fly is already gone.  Saved results on disk are a separate
matter — see §9.3.4.

#### 9.2.2 The file: `removed_regions.yaml`

The declaration lives at the **experiment directory root**, beside
`tracking_config.yaml`:

```
Rep3/
├── tracking_config.yaml      ← the design specification
├── removed_regions.yaml      ← what happened during the run
├── data/
└── analysis/
```

```yaml
# Tracking regions the experimenter removed from the analysis (ADR-0010).
removed_regions:
  T_14: dead at ~20 min
  T_22: escaped during transfer
  T_31: Undefined
```

Rules:

- The keys must be region names exactly as `tracking_config.yaml` spells them.
  A key matching no region is **warned about and ignored** — never fatal (§9.3.5).
- A value may be omitted (`T_31:`); it reads back as `Undefined`.
- Deleting the file, or removing every entry from it, un-removes everything.
  The Hub deletes the file when you untick the last region, so a sidecar never
  outlives what it declared.
- The file travels with the recording.  Move `Rep3` into another Project, copy
  it to another machine, and its removals come with it.

It is deliberately **not** part of `tracking_config.yaml`.  That file is the
design specification — what the experiment *is* — and is validated against the
Project's shared `design:` section.  How a particular run turned out is a
different kind of fact, and mixing the two would mean every dead fly edits the
design.

Editing this file by hand is fully supported: the window and the file are the
same thing, and nothing caches it between runs.

#### 9.2.3 The removal sheet: many projects at once

When you run ten Projects through a Batch, opening ten windows is not the
workflow.  Keep the notes where lab notes already live — a spreadsheet — and
let the app distribute them.

Put `removed_regions.csv` (or `.xlsx`) at the **batch folder** root, or at a
**Project** root:

| project | experiment | region | reason |
|---------|-----------|--------|--------|
| Starved2026 | Rep3 | T_14 | dead at ~20 min |
| Starved2026 | Rep3 | T_22 | escaped |
| Fed2026 | Rep1 | T_2 | well never loaded |

- `project` is needed only at a batch folder; at a Project root, omit it (a
  present-but-ignored column is fine too).  It is the Project's path
  *relative to the batch folder*, so a Project sitting under grouping folders
  is written the way the Batch itself names it — `Sept2026/ProjA` — and a
  top-level one is just `ProjA`.
- Headers are matched case-insensitively and ignoring spaces and underscores,
  and common synonyms are accepted: `replicate` for `experiment`, `tracking
  region` / `well` / `tube` for `region`, `note` / `comment` for `reason`.
- A blank or missing `reason` becomes `Undefined`.
- A sheet missing the `experiment` or `region` column is rejected outright —
  an unparseable sheet is a mistake worth stopping for.

**The sheet is a writer, not a second source of truth.**  Applying it stamps
its rows into each experiment's `removed_regions.yaml`; nothing reads the
sheet at analysis time.  That is what keeps a Project reproducible: copy it to
another drive without the spreadsheet and it still knows which flies you
removed and why.  (An overlay read at analysis time would silently return
those flies to the results, with nothing in the Project recording that they
were ever out.)

It is applied at exactly three moments, all of them deliberate:

1. **At the start of a Batch Run**, before the first Project script runs, so
   an unattended overnight run honours the notes you left.
2. When you press **Apply removal sheet…** in the Batch panel (the small
   button beside *Choose batch folder…*; it stays greyed out until the chosen
   folder actually holds a sheet).
3. When you open **Removed regions…** on a Project that has a sheet at its
   root — you are asked first.

Selecting a folder never applies anything on its own.  Browsing to a
colleague's batch folder must not rewrite eighty of their experiment
directories.

**Merge rules.**  Applying is additive and safe to repeat:

| Situation | What happens | Reported as |
|-----------|--------------|-------------|
| Region not yet declared | Written with the sheet's reason | `applied` |
| Already declared, same reason | Nothing | `already declared` |
| Already declared, different reason | **The standing reason is kept** | `conflict` |
| Row names a project / experiment / region that does not exist | Nothing | `unknown project` / `unknown experiment` / `unknown region` |
| Row missing an experiment or region | Nothing | `incomplete` |

The standing declaration wins because the sheet is re-applied on *every* Batch
Run: letting the sheet win would keep resetting a wording you refined in the
window.  Conflicts are reported loudly — in the Hub they also raise a warning
dialog — so a disagreement is never silent.  Deleting a row from the sheet
does **not** un-remove anything; untick it in the window instead.

Nothing in this path is ever fatal.  A row that matches nothing is counted and
logged; a sheet that cannot be read at all is reported and the Batch Run
continues.  A row for a run folder of the lab's labdata store (one holding
`run.yaml`), whose `removed_regions.yaml` is the run's own record, is never
written: it is reported, naming the folder, with the other rows applied.  One stale note must not kill ten Projects' worth of overnight work.

#### 9.2.4 One replicate: the Config Editor and the QC Viewer

Two windows that open a single replicate have the same tick and reason, so a
region can be removed where you are already looking at it (ADR-0021):

- **Config Editor → Tracking regions.**  The **Removed** and **Reason** columns
  at the right of each row.  They are not part of the config: **Save** writes
  the config, then the removed regions, and the line under the table names the
  file.  A removed region with no row (deleted, renamed, or never in the
  design) is kept and listed there.  **Delete selected** deletes rows from the
  config; it never removes a fly from the analysis.  This is also the window a
  standalone experiment, which the Hub cannot load, has for its removals.
- **QC Viewer → Removed regions**, under the trackers table.  One row per
  region of the config, with the number of flies the recording has in it
  (`no data` for an empty well).  Selecting a tracker selects its region.
  **Save removed regions** writes the file and re-filters the loaded
  experiment.  Closing or reloading with unsaved ticks asks first.  The
  trackers table keeps showing a removed fly: QC describes the recording.

A Reason can be typed once its region is ticked; blank is saved as
`Undefined`.  Both windows write only the regions you changed in them, over the
file as it is at the moment you save, so a removal declared meanwhile in the
Hub, by a removal sheet, or in the other window is kept.

Both save in the folder they were opened on.  For a replicate whose
`tracking_member.yaml` names its recording's config (ADR-0020), that is still
the replicate's folder, never the recording's.  The columns are greyed out,
with the reason underneath, in a run folder of the lab's labdata store (it
holds `run.yaml`), whose `removed_regions.yaml` is the run's own record, and
when the file cannot be read, so that saving never overwrites it.

These windows run as separate programs, so a Hub with the same replicate loaded
does not re-filter it when they save: its plots show the fly until the
replicate is loaded again.

### 9.3 What a removal does to the analysis

#### 9.3.1 One choke point

Removed flies are merged with whatever the experiment type's own criterion
excluded, and the combined set of tracker names is handed to `Arena` once, at
load.  `summarize()` and `summarize_facet()` drop those rows on the way out,
and every consumer — plots, statistics, CSVs — reads through those two
methods.  There is no second place to forget, and no way for a figure and a
table to disagree about who was in the analysis.

**Filtered** (the removed fly is absent):

- `*_Summary.csv` and `*_Summary_Facet.csv`
- every plot the Hub or the API draws, and the report's analysis figures
- `*_Stats.txt` — the pairwise tests are computed on the kept flies only
- the Project's Combined Analysis, which stacks the replicates' *filtered*
  summaries, and therefore the pooled statistics, the mixed model, and the
  publication figures rendered from them

**Not filtered** (the removed fly is still shown):

- everything under `qc/`, the QC figures in the report, and the QC Viewer.
  Quality control describes the *recording*, not the analysis population — if
  a well tracked badly you still want to see it
- the per-tracker QC bars in the report, which deliberately show every tracker
- the exclusion audit itself (§9.4)

#### 9.3.2 Interaction with the automatic criteria

- The two are independent.  `min_transitions: 0` turns the low-transition
  exclusion off; your removals still apply.  Off means off for the *policy*,
  not for you.
- A fly caught by both appears **once**, with a reason naming both causes,
  the observation first: `Removed: dead at ~20 min; Low transitions`.  Counts
  never double.
- The **low-movement flag** is computed on the analysis population *after*
  exclusions, so removed flies are not flagged and do not count toward the
  ">50 % of flies flagged ⇒ the experiment is potentially an issue" rule.
  Removing three dead wells therefore makes that rule stricter, not laxer.
- A **Custom** experiment has no automatic criterion at all and produced no
  `*_Excluded.csv` before; declare a removal and it gets one, with a narrower
  schema (no `Transitions` column, because nothing computes transitions
  there).  An experiment with no removals declared is untouched.

#### 9.3.3 Fly counts

`Flies` in the replicate table and the reports is the count *after*
exclusions — the analysis population.  The arithmetic is always
`analyzed = tracked − excluded`, and `excluded` is one number covering both
causes (§9.4).

#### 9.3.4 Removals declared after an analysis

Declaring a removal does not rewrite results that are already on disk.  The
pipeline notices:

- A replicate is **stale** when the regions in its `removed_regions.yaml`
  disagree with the removal rows in its saved `*_Excluded.csv`.  This is a
  content comparison, not a timestamp one, so it survives copying a Project
  between drives.
- The Hub's replicate table shows `re-run needed` in the **Excluded** column,
  and the Project report marks the row red.
- A Project Script step told to **skip analyzed replicates** re-runs a stale
  one anyway, and says why in the log.  Without that, an unattended run with
  `skip_analyzed: true` would happily pool data you had already thrown out.
- The Hub's **Create/Update report** and the default `batch` script re-analyze
  every replicate regardless, so in the ordinary batch workflow the removals
  are picked up on the next run with nothing to remember.

The loaded experiment in the Hub is the exception that needs no re-run: saving
the removals window re-filters its Arena in memory immediately.

#### 9.3.5 Declarations that match nothing

A region in `removed_regions.yaml` that is not a region of that experiment —
a typo, or a plate that changed under an old note — removes nothing.  It is
reported everywhere it matters and aborts nothing:

- a warning line when the experiment loads, and in the `*_Stats.txt` preamble
- a footnote in the experiment report: *"T_40 was declared removed but matches
  no tracking region in this experiment — nothing was excluded for it."*
- for sheets, a per-row `unknown region` (or `unknown experiment` / `unknown
  project`) in the application log, with the totals summarised on one line

The report footnote matters more than the log line: after an overnight batch,
the report is the artifact anyone actually reads.

### 9.4 How removals are reported

Nothing is removed quietly.  A removal that no reader can see is
indistinguishable from data going missing, so the audit runs from the console
line at load all the way to the Project report.

**At load, and in the Hub output:**

```
Excluded 4 fly(ies): 3 removed by the experimenter, 1 with fewer than 5 transitions during the Experiment phase.
Warning: removed region T_40 matches no tracker in this experiment (declared in removed_regions.yaml).
```

**`analysis/<name>_Excluded.csv`** — one row per fly, written even when empty
so its absence never needs interpreting:

| Name | TrackingRegion | Treatment | Transitions | Reason |
|------|----------------|-----------|-------------|--------|
| `T_14_0` | `T_14` | Starved | 2 | `Removed: dead at ~20 min; Low transitions` |
| `T_22_0` | `T_22` | Control | 31 | `Removed: escaped during transfer` |
| `T_5_0` | `T_5` | Starved | 1 | `Low transitions` |

The `Reason` grammar is worth knowing:

- `Removed: <your text>` — your declaration.  The `Removed:` prefix is what
  keeps a reason of `Undefined` from being mistaken for a machine verdict.
- `Low transitions` — the automatic Valence criterion; the `Transitions`
  column holds the count that failed, or `no data` when the fly had none in
  the primary phase.
- `Removed: …; Low transitions` — both applied, your observation first,
  because an observation outranks an inferred rule ("I saw it dead" explains
  "few transitions", not the other way round).
- A Custom experiment's file has no `Transitions` column at all.
- Files written before this feature existed have no `Reason` column; they read
  as `(not recorded)` where one is needed, rather than being rewritten.

**`analysis/<name>_Stats.txt`**, in the preamble that orients the reader
before any p-value:

```
Excluded        : 4 fly(ies) — 3 removed by the experimenter; 1 with fewer than 5 transitions during the Experiment phase (see _Excluded.csv)
                  warning: removed region T_40 matches no tracker in this experiment.
```

**The experiment report** (`<name>_report.pdf`):

- the cover's Data overview reads `Excluded flies: 4 (3 removed, 1 low
  transitions)`
- an **Excluded flies** section opens the Analysis part of the report, before
  any result computed from the flies that remained: a sentence giving the
  counts by cause, then a table of `Fly | Region | Treatment | Transitions
  (phase) | Reason`, then a footnote per unmatched declaration
- with the low-transition exclusion off and removals present, the section says
  so explicitly rather than claiming nothing was excluded
- QC figures further down still show every tracker, removed ones included

**The Project report** (`<project>_report.pdf`):

- the **Per-replicate summary** table's `Excluded` cell reads `7 (4 removed)`,
  and `re-run needed` when a replicate's declarations have not reached its
  saved analysis; such rows are marked red
- an **Excluded flies** table lists *every* excluded fly across the Project —
  `Experiment | Fly | Region | Treatment | Reason` — so one page answers "what
  did we lose, where, and why"
- when nothing was excluded anywhere, one sentence says so

**The Hub**: the replicate table's `Excluded` column carries the same
`7 (4 removed)` / `re-run needed` text as the report.

**AI summaries**: `*_Excluded.csv` is part of what an AI Summary is given, so
the reasons reach the experiment narrative, and through each Project's
narrative, the Batch AI Narrative — which is why it can say *why* a Project
lost flies, not just how many.

### 9.5 Worked examples

**One dead fly in one replicate**

1. Project tile → **Removed regions…**
2. Filter to `Rep3`, tick `T_14`, type `dead at ~20 min`, **Save**.
3. Press **Create/Update report** (or run the Project's `batch` script).  The
   replicate is re-analyzed, the fly is gone from every figure and statistic,
   and both reports name it.

**Ten Projects from lab notes**

1. In Excel, list every loss as `project, experiment, region, reason`; save as
   `removed_regions.csv` at the batch folder.
2. Batch tile → **Choose batch folder…**.  The log reports the sheet and its
   row count; nothing is written yet.
3. Either press **Apply removal sheet…** to write the declarations now and
   inspect them, or just press **Run batch** — the sheet is applied first
   automatically.
4. Read the `[removals]` lines: `applied`, `already declared`, `conflict`,
   and any `unknown …` rows that matched nothing.

**Undoing a removal**

Open **Removed regions…**, untick the region, **Save**, then re-run the
analysis.  Deleting the row from the removal sheet does nothing — the sheet
only ever adds.

**Auditing what is currently removed**

Every declaration is a small YAML file at a known path, so the whole batch is
one command away:

```bash
# Every declaration in a batch folder, file by file
grep -r -A20 "^removed_regions:" --include=removed_regions.yaml .

# Or read the audit the last analysis produced
column -s, -t < Starved2026/Rep3/analysis/Rec_Excluded.csv
```

### 9.6 Rules of thumb

- **Removing flies changes published numbers.**  That is the point, and it is
  why every removal is written down with a reason in three places.  Re-run the
  analysis after declaring one; the reports will tell you if you forgot.
- **Do not use removals for problems the pipeline can already see.**  A badly
  tracked well is a quality-control matter (`qc/`, the low-movement flag); a
  fly that simply sat still is what `min_transitions` is for.  Removals are
  for facts only you have: death, escape, an empty well, a mis-loaded plate.
- **Write the reason as you would in a lab notebook.**  `dead at ~20 min,
  tube leaked` is worth far more in a year than `dead`, and it costs nothing.
- **Region names must match the config exactly** — copy them from the window
  or the config, not from memory.
- **A removal is not censoring.**  If you genuinely need "the first forty
  minutes of this fly", that is a facet-window question, not a removal.

---

## 10. Quick reference

### Starting the UI

```bash
# Analysis Hub (the default entry point):
pytrack                       # shorthand for pytrack-hub
pytrack-hub /absolute/path/to/project

# Via uv (works from any directory, no activation needed):
uv run pytrack-hub /absolute/path/to/project

# Standalone Config Editor (with visual Script Editor):
pytrack-config
pytrack-config /path/to/ExperimentDirectory
pytrack-config /path/to/MyRecording        # no config yet: describe it (About), then save

# Standalone QC Viewer:
pytrack-qc /path/to/ExperimentDirectory

# Plot Editor (publication figures; Project directories only):
pytrack-plots /path/to/MyProject

# One-time: install launcher entries + taskbar icon (Linux):
pytrack-install-desktop
```

### Minimal tracking\_config.yaml

```yaml
global:
  tracking_type: TWOCHOICETRACKER
  tracking_rig:  colosseum
  experimental_design_factors:
    treatment: [A, B]

tracking_regions:
  T_0:
    experimental_factors: A
    x_location_multiplier: 1
    y_location_multiplier: 1
  T_1:
    experimental_factors: B
    x_location_multiplier: 1
    y_location_multiplier: 1
```

### One-line pipeline (Python)

```python
from pytrackinganalysis.Experiment import Experiment
exp = Experiment("/path/to/experiment/")
exp.run_analysis()
exp.create_report()
```

### Project pipeline (Python)

```python
from pytrackinganalysis.project import Project
prj = Project("/path/to/MyProject/")
prj.run_all()
prj.build_combined_analysis()
prj.create_report()
```

### AI features

Put `ANTHROPIC_API_KEY` and/or `OPENAI_API_KEY` in a `.env` file (next to
where you launch from, or `~/.config/pytrackinganalysis/.env`).  The Hub's
**AI** card (per-experiment summary) and the Analysis card's **AI narrative…**
then light up; without a key they stay disabled and everything else works
unchanged.

### Rig calibration values

| `tracking_rig` | mm / pixel |
|----------------|-----------|
| `small_arena` | 0.056 |
| `arena_max` | 0.145 |
| `colosseum` | 0.108 |
| `obscura` | 0.131 |
| `movie` | user-supplied |
| `ddrop` | 0.079 |

### Default analysis parameters

| Parameter | Default | YAML key |
|-----------|---------|----------|
| Speed smoothing window | 1 second | `speed_window_seconds` |
| Micro-movement range | 0.2 – 2 mm/s | `micromove_speed_mm_sec` |
| Walking threshold | 2 mm/s | `walking_speed_mm_sec` |
| Sleep threshold | 5 min continuous rest | `sleep_threshold_min` |
| Interaction distance | 8 mm (Paired Open Field: 4, 8, 10 mm) | `interaction_distances` |
| Merge distance (pairwise) | 3 mm | `merge_distance_mm` |
| Encounter hysteresis / gap / minimum | 0.5 mm / 0.5 s / 0.5 s | `encounter_hysteresis_mm`, `encounter_gap_s`, `encounter_min_s` |
| Wall zone | 2.5 mm | `wall_zone_mm` |
| Fly body (exploration footprint) | 2.5 × 1.0 mm | `fly_length_mm`, `fly_width_mm` |
| Low-tracking exclusion (Paired Open Field) | 0.8 of the primary phase | `min_valid_fraction` |

### Environment commands

```bash
uv sync                   # install / update all dependencies
uv add <package>          # add a new dependency
uv run python <script>    # run without activating the environment
uv run python -m pytrackinganalysis.clock_repair <experiment>  # fix a clock set back mid-recording
uv run python -m pytrackinganalysis.clock_repair <experiment> --out <new folder>  # ...as a repaired copy, originals untouched
source .venv/bin/activate # activate on macOS / Linux
.venv\Scripts\Activate.ps1  # activate on Windows PowerShell
```

---

### When you are stuck

**Stuck? Ask Claude.**  Press **Chat with Claude…** at the top of the Lab Hub
and tell Claude what you were doing and the message you saw, word for word.
Claude reads the lab's help and guides, explains what the message means and
what to do next, and does the work with you, asking for your folder when the
work needs one.  It asks before it saves anything, and it never changes
anything already filed or writes in the Lab Data Store.  A Chat needs Claude
Code on the computer, signed in to your own Claude account (see the Lab Hub's
help, Chat with Claude).  If it does not help, ask the person who looks after
the lab's software.
