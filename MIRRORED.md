# Mirrored files

**2026-12-10: pyTrack's shell is pyLabKit.** The shell pyTrack shared with pyFLIC (`../pyflic`), pySurv (`../pySurvAnalysis`) and pyEggs (`../pyEggAnalysis`) by copying is now one library, pyLabKit (`../pyLabKit`, package `labkit`), moved in Phase 3 of the Lab Hub's plan (`../PletcherLabHub/docs/SHARED_SHELL_PLAN.md`). Where each part of the library came from, pyTrack's included, is in **`../pyLabKit/ORIGINS.md`**. Don't copy shell code into pyTrack: change the library, following its `CLAUDE.md`.

This file lists only what pyTrack still holds that came from a sibling, or that the library holds a version of and pyTrack has not yet moved onto.

**Origins:**

| | Repository | Commits named below |
|---|---|---|
| **F** | `../pyflic` (pyFLIC) | `0436b56` |
| **E** | `../pyEggAnalysis` (pyEggs) | |

**Renames applied to every copy:** `pyflic` / `pyegganalysis` became `pytrackinganalysis`; the objectNames `Pyflic*` became `Ptrack*`; a Member is a replicate here, and `flic_config.yaml` / `flic_member.yaml` are `tracking_config.yaml` / `tracking_member.yaml`.

## Ledger

| File here | Upstream | Taken in | Relationship |
|---|---|---|---|
| `pytrackinganalysis/layout.py` (`ConfigLocation`, `config_location`, `config_path`, `MEMBER_FILENAME`) | F `pyflic/base/layout.py@0436b56` (F's ADR-0031) | `2277100`, 2026-11-27 (ADR-0020 here) | **structure ported**: the member file (`tracking_member.yaml`) whose `config:` names the recording's own config, and its optional `data_folder:`; the same checks in the same order. Names and docstrings are pyTrack's. Not shell, and pyLabKit's `labkit/project/layout.py` is not used here. **Same fixes 2026-12-12** (the Windows and macOS review), as F's copy and pyLabKit's `labkit/project/layout.py` made that day: `resolve_data_folder` reads a backslash as a separator on macOS and Linux too, for a member file's `config:` and `data_folder:` and a config's `data_folder:`; and `plan_filing` leaves `SYSTEM_FILES` (`Thumbs.db`, `ehthumbs.db`, `desktop.ini`, `Icon\r`) where they are |
| `pytrackinganalysis/apps/hub.py` | F `pyflic/base/analysis_hub.py`, commit *not recorded* | `d47c54e`, 2026-04-24 | **modelled on it**, long since rewritten; the tile strip (ADR-0007) and the ribbon (ADR-0012) are pyTrack's own. The tiles, panels, dock, worker and theme it uses are pyLabKit's |
| `pytrackinganalysis/apps/_config_tabs.py`: `AboutTab` | E `pyegganalysis/apps/config_tabs.py`; F `base/experiment_editor.py`; commits *not recorded* | `a588094`, 2026-12-01 | **reimplemented after them; not yet moved.** pyLabKit's `labkit.description.about_form.AboutForm` holds the shared form (to take with `start_place="below"`, `sex_factor_by_name=False`, and `run_value` greyed). It stays here for now because it owns the meanings table and each factor's Kind that `DesignTab` (below) lays out: the library's form expects its notes (`FactorNotes`) to be shown either in the form or by the library's `DesignTables`. Move it together with `DesignTab`. **Same change 2026-12-17** (the Lab Hub's `docs/PROTOCOL_BOX_PLAN.md`, PB3), as pyLabKit's `AboutForm` (PB1) and F's `base/experiment_editor.py` (PB2) were changed for it: the **Protocol:** row is a box of several lines as tall as **Notes:**, that Tab leaves, saved in `about.protocol.name` with its lines and only the ends trimmed; **Version:** and **Link:** stay one line |
| `pytrackinganalysis/apps/_config_tabs.py`: `DesignTab`, and the factors table of `GlobalTab` it lays out | as above | `a588094`, 2026-12-01 | **reimplemented after them; kept.** pyTrack adds a factor as an empty row typed in place and removes one with no question, and its factors table is `GlobalTab`'s own model, which the tracking-regions table, the DDrop Trials tab and `AboutTab` follow through `factorsChanged`. pyLabKit's `DesignTables` asks for a new factor's name and levels in dialogs, confirms a removal, and edits a `DesignModel` whose edits the window carries to its units through `designEdited`. Moving needs an additive option in `labkit/description/design_tables.py` (an inline add, a removal without the question, which `DesignModel` would have to hold as a nameless factor) and the regions and Trials tabs rewritten to follow `designEdited` |

`fit_rows` and `ColumnShares`, once copied into `_config_tabs.py` after pyEggs and pyFLIC, are pyLabKit's (`labkit.description.design_tables`) since 2026-12-10.
