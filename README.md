# PyTrackingAnalysis

A Python pipeline and desktop UI for analysing insect-tracking data exported
from DTrack. Describe each recording in `tracking_config.yaml`, group
replicate recordings with a Project-level `project.yaml`, and the pipeline
produces summary CSVs, statistics (pairwise between treatments, or tests
against indifference for a single treatment — for Valence, a non-parametric
Permutation Test with optional Directional Hypotheses), publication-quality
plots, and PDF reports.

## What's included

Four PyQt6 desktop apps sharing a common theme, plus a full Python API:

| Interface | Purpose |
|-----------|---------|
| **Analysis Hub** (`pytrack`) | Project-first driver — manage replicates, load experiments, run analyses, build combined results, view plots in a tabbed dock |
| **Config Editor** (`pytrack-config`) | Structured editor for `tracking_config.yaml` — its settings and regions, and what the recording is — with a visual Script Editor for saved analysis recipes |
| **QC Viewer** (`pytrack-qc`) | Per-tracker data-quality tables with XY, distance, and quality-timeline plots |
| **Plot Editor** (`pytrack-plots`) | Project-level publication figures from pooled replicate data |
| **Python API** | Everything scriptable from a notebook or script (`Experiment`, `batch_analyze`, …) |

Supported assay types: plain position tracking, two-choice (tracker or
counter), X-choice, and pairwise-interaction (tracker or counter), with
built-in calibration presets for the small arena, arena max, colosseum, and
obscura rigs.

**Experiment Types** bundle an assay end to end: choosing one (e.g. `Valence`,
a two-choice light-preference assay) fixes the tracking type and phases,
constrains the rig, requires the right counting regions, runs a fixed analysis
set, and produces a report tailored to that assay. Set `experiment_type:` in
`tracking_config.yaml`, or pick it in the Config Editor or Project editor.
Omitting it is a *Custom* experiment — the
freeform, `tracking_type`-driven behavior, unchanged. See the
[user guide](doc/guide.md) §4.1 and `docs/adr/`.

**Removed regions** cover the losses no automatic check can see — a fly that
died partway through, escaped, or a well that was never loaded. Declare them
per experiment in `removed_regions.yaml` (from the Hub's **Removed regions…**
checklist, or by hand), or in bulk from a `removed_regions.csv` spreadsheet
that a Batch Run applies before it starts. Every fly in a removed region
leaves the analysis population with your reason recorded beside it in
`*_Excluded.csv` and in both reports. See the [user guide](doc/guide.md) §9
and `docs/adr/0010`.

## Installation

In the lab, the **Lab Hub** builds pyTrack's environment and starts it: its
user guide, chapter 2, "Setting up a computer"
(`PletcherLabHub/docs/user-guide/2-running-the-lab-hub.md`), gives the whole
setup. By hand, on Windows, macOS or Linux, you need:

- **git** and **[uv](https://docs.astral.sh/uv/)** (uv brings Python 3.13
  itself);
- a **GitHub account with access to the lab's private repositories**: pyTrack
  needs **pyLabKit**, the lab's shared library, which is private, as are the
  Lab Hub, pyEggs, pyConEx and LabData;
- one folder, the **Software Folder**, holding this clone beside pyLabKit's,
  which must be named exactly `pyLabKit`. Keep it out of any online, synced
  folder (OneDrive, iCloud Drive, including a Mac's synced Desktop and
  Documents, Dropbox, Google Drive): syncing makes building and running the
  apps slow, and can lock or half-sync files. `C:\LabSoftware` on Windows and
  a `LabSoftware` folder in your home folder on a Mac are good places.

```bash
cd LabSoftware                      # the Software Folder
git clone https://github.com/spletcher1/pyLabKit.git
git clone https://github.com/spletcher1/PyTrackingAnalysis.git
cd PyTrackingAnalysis
uv sync
uv run pytrack
```

The same commands work in PowerShell on Windows. `uv sync` creates the
virtual environment in `.venv` and installs everything, pyLabKit included,
with the `pytrack*` commands below.

On Linux, optionally install launcher/taskbar entries for all four apps
(Hub, Config Editor, QC Viewer, Plot Editor); this is for Linux only:

```bash
uv run pytrack-install-desktop
```

**On Windows**, close a results file (a `*_Summary.csv` in Excel, a report
PDF in a viewer) before you run the analysis again: Windows will not let
pyTrack replace a file another program has open, and the run fails with a
message that names the file and says to close it. Give Projects and
experiment folders names without `< > : " / \ | ? *`, so that they open on
every computer the lab uses: pyTrack refuses such a name for anything new,
on every system. Every CSV pyTrack writes is UTF-8 with a byte order mark,
so Excel shows `µM` and `°C` as written; read one in R with
`read.csv(path, fileEncoding = "UTF-8-BOM")`. See the
[user guide](doc/guide.md) §2.4.

## Quick start

### Desktop UI

```bash
uv run pytrack                        # Analysis Hub
uv run pytrack /path/to/MyProject     # Hub with a Project pre-loaded
uv run pytrack-config                 # Config Editor
uv run pytrack-config /path/to/MyRecording   # describe a recording, with or without a config yet
uv run pytrack-qc /path/to/MyExperiment
uv run pytrack-plots /path/to/MyProject   # Plot Editor (publication figures)
```

An *experiment directory* holds a `tracking_config.yaml` plus a `data/`
sub-folder with the DTrack export; a *Project* holds a `project.yaml` and one
such directory per replicate. In the Hub: pick the Project folder, then
**double-click a replicate row** to load it — output streams to the dock, and
every plot opens as a tab.

A replicate can also read its export from a folder stored elsewhere — say, a
locked run folder that several studies share — instead of copying it in. Name
the folder with a top-level `data_folder:` key in its `tracking_config.yaml`,
relative to the replicate folder and with forward slashes:

```yaml
data_folder: ../../../../../runs/tracking/2026/R-20261020-asmith-01/data
global:
  ...
```

That folder is only ever read; `analysis/`, `qc/` and the report are still
written in the replicate folder. Leave the key out and nothing changes. See the
[user guide](doc/guide.md) §4.7 and `docs/adr/0018`.

A recording can also say what it is. An optional top-level `about:` section
holds, in your own words, a title, the purpose, who ran it, the flies, the
protocol, and what each design factor and level means:

```yaml
about:
  title: Light preference, MBON10 silenced, replicate 1
  purpose: Whether silencing MBON10 changes the preference for light.
  experimenter: asmith
  sex: [female]
  genotype: mixed
  factors:
    Genotype:
      kind: genotype
      levels:
        MBON10: R12C11-GAL4 > UAS-GtACR1
        Ctrl: w1118 > UAS-GtACR1
global:
  ...
```

Every field is optional and no analysis reads any of it: no number, report or
AI summary depends on it, and anything odd in it is a note, never an error.
**Genotype** is one genotype from the lab's list (offered when the Lab Hub
opened pyTrack; otherwise type it), or `mixed` when the design has a Genotype
factor of two or more levels, as above.
Fill it in on the Config Editor's **About** tab (the tab it opens on; the factor kinds and what each level means are on **Design**) — `pytrack-config
/path/to/MyRecording` works on a folder that has no config yet, so a recording
can be described before any Project exists. A new replicate starts from an
earlier one's shared part (who ran it, the flies, the protocol, the factors),
and every writer of the file keeps what it does not edit, including keys a
catalogue adds. Leave the section out and nothing changes. See the
[user guide](doc/guide.md) §4.8 and `docs/adr/0019`.

A Project pools its replicates in a **Combined Analysis**, and by default
treats each experiment (replicate) as a factor: the headline tests have the
experiment in their model, each measure is tested for a difference between
the experiments, and where they differ the publication figures are corrected
to the average experiment and say so. Clear **Treat each experiment as a
factor** in **Project design…** to pool the flies as measured (it is saved as
`experiment_factor: false` in `project.yaml`). See the
[user guide](doc/guide.md) §8.6.

### Python

```python
from pytrackinganalysis.Experiment import Experiment

exp = Experiment("/path/to/MyExperiment/")
exp.run_analysis()      # summary → QC → CSVs → statistics → plots
exp.create_report()     # multi-page PDF beside tracking_config.yaml,
                        # with a Markdown copy (<name>_report.md) next to it

# Or the same fixed pipeline over every experiment under a parent folder:
from pytrackinganalysis.Experiment import batch_analyze
results = batch_analyze("/path/to/AllExperiments/")
```

Experiment results are written into each replicate's own `analysis/` and
`qc/` folders; Project combined outputs are written at the Project root.

## Documentation

- **[User guide](doc/guide.md)** — environment setup per OS, project
  directory layout, the complete `tracking_config.yaml` reference, the
  desktop apps, the Python API, Project workflows, and a quick reference.
- **[Scripts & the Script Editor](doc/scripts_guide.md)** — saved analysis
  recipes: authoring them visually, every available action and its
  parameters, faceting rules, Project Scripts, and legacy batch migration.
- In-app help (the **?** buttons) covers the same ground topic by topic —
  including **Removed regions**, which documents declaring a removal, what it
  does to the analysis, and everywhere it is reported.

**Stuck? Ask Claude.** Press **Chat with Claude…** at the top of the Lab Hub,
choose the folder you are working in, and tell Claude what you were doing and
the message you saw, word for word. Claude can read your folder and the lab's
help and guides, explain what the message means and what to do next, and do
the work with you. It asks before it saves anything, and it never changes
anything already filed or writes in the Lab Data Store. A Chat needs Claude
Code on the computer, signed in to your own Claude account (see the Lab Hub's
help, Chat with Claude). If it does not help, ask the person who looks after
the lab's software.

## Tests

The suite is hermetic — it synthesises complete projects in a temp directory and
depends on nothing in `Testing/`:

```bash
uv run pytest -q                                    # run everything
uv run pytest -q --cov=pytrackinganalysis           # with coverage
```

Qt runs headless, so no display is needed. CI runs the same command on every
push and pull request (`.github/workflows/tests.yml`).

## Repository layout

```
pytrackinganalysis/    the package: analysis pipeline, PyQt6 apps, script engine
doc/                   user guides (start with doc/guide.md)
doc/archive/           superseded review documents, kept for history only
tests/                 the pytest suite
Testing/               sample projects and test data (gitignored)
```
