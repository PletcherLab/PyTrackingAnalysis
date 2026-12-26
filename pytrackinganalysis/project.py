"""Project: a marker-file parent of replicate Experiments (ADR-0005).

A directory with a ``project.yaml`` is a Project; its immediate subdirectories
containing a ``tracking_config.yaml`` are its Experiments — replicates of one
design, hard-validated to share the Experiment Type and the experimental
design factors and levels exactly. The Project owns the Combined Analysis
(stacked *filtered* per-replicate summaries with an ``Experiment`` column,
pooled + mixed-model statistics), the project-level publication figures
(``plot_specs.yaml`` / ``figures/``), and the Project Report
(``<project>/<name>_report.pdf``), with an opt-in AI narrative through the
same ``ai/`` stack the per-experiment report uses.

``experiment_factor:`` at the top of ``project.yaml`` (on unless it says
``false``) treats each replicate as a factor in every pooled statistic and
corrects the figures when the replicates differ (:mod:`.experiment_factor`).
It is an analysis choice for the Project's pooled analysis, never part of
the design its replicates must match.
"""

from __future__ import annotations

import glob
import os

import pandas as pd
import yaml

from labkit.io_utils import atomic_write_text
from labkit.project import experiment as xf

from . import experiment_types, portable, removals, stamps, windowing
from .comparisons import canonical_hypotheses

PROJECT_FILENAME = "project.yaml"
#: The per-Experiment config. A Project never has one of its own: the shared
#: design lives in ``project.yaml`` and each replicate carries this file.
CONFIG_FILENAME = "tracking_config.yaml"

def format_excluded_cell(status) -> str:
    """The per-replicate Excluded cell: one number, the removals in brackets.

    One number, because the analysis population is ``flies - excluded`` and
    that arithmetic must have exactly one input (ADR-0010).
    """
    if status["excluded"] is None:
        return "0"
    text = str(status["excluded"])
    if status.get("removed"):
        text += f" ({status['removed']} removed)"
    if status.get("stale"):
        text += " — re-run needed"
    return text


def _removal_rows(excluded_df) -> int:
    """How many rows of a saved ``_Excluded.csv`` are experimenter removals."""
    if "Reason" not in excluded_df.columns:
        return 0
    prefix = removals.REMOVAL_PREFIX
    return int(excluded_df["Reason"].astype(str)
               .str.startswith(prefix).sum())


def _removals_disagree(excluded_df, regions, flies) -> bool | None:
    """Does a saved ``_Excluded.csv`` disagree with the declared removed
    *regions* and *flies* (a DDrop Experiment's, ADR-0026)? ``None`` when
    the file predates the Reason column and cannot answer.

    Every removal row must be one a declaration explains (its region, or
    its fly), and every declaration must have rows."""
    if "Reason" not in excluded_df.columns \
            or "TrackingRegion" not in excluded_df.columns:
        return None
    prefix = removals.REMOVAL_PREFIX
    rows = excluded_df[excluded_df["Reason"].astype(str).str.startswith(prefix)]
    row_regions = rows["TrackingRegion"].astype(str)
    row_flies = (rows["Fly"].astype(str) if "Fly" in rows.columns
                 else pd.Series("", index=rows.index))
    by_region = row_regions.isin({str(r) for r in regions})
    by_fly = row_flies.isin({str(f) for f in flies})
    if not (by_region | by_fly).all():
        return True
    return (set(map(str, regions)) != set(row_regions[by_region])
            or set(map(str, flies)) != set(row_flies[by_fly]))


def is_project_dir(path) -> bool:
    return os.path.isfile(os.path.join(str(path), PROJECT_FILENAME))


def is_experiment_dir(path) -> bool:
    """A replicate: its own ``tracking_config.yaml``, or a
    ``tracking_member.yaml`` naming its recording's config (ADR-0020)."""
    from . import layout
    return layout.has_config(path)


#: The ``global:`` keys that describe a recording rather than how it is
#: analysed (ADR-0020): what was recorded and how. A replicate reading its
#: recording's config takes these from that config, and they must agree with
#: the Project's design as any replicate's must. Every other ``global:`` key
#: is an analysis setting, which inside a Project with a design is the
#: design's alone, so two Projects may analyse one recording differently.
#: ``tracking_regions``, ``counting_regions`` and ``about:`` are outside
#: ``global:`` and always the recording's.
DESCRIPTION_KEYS = ("experiment_type", "tracking_type", "tracking_rig", "fps",
                    "mm_per_pixel", "experimental_design_factors")
_ABSENT = object()


def settings_from_design(config: dict, design_global: dict) -> tuple[dict, list[str]]:
    """*config*, a recording's own, as a replicate reading it analyses it
    inside a Project whose design is *design_global* (ADR-0020): its
    description of the recording kept, every analysis setting the design's
    (or the Experiment Type's default where the design states none). Returns
    the config and the settings the recording's config states that are not
    used, by name."""
    stated = config.get("global")
    stated = dict(stated) if isinstance(stated, dict) else {}
    used = {key: value for key, value in stated.items() if key in DESCRIPTION_KEYS}
    used.update({key: value for key, value in (design_global or {}).items()
                 if key not in DESCRIPTION_KEYS})
    ignored = sorted(key for key, value in stated.items()
                     if key not in DESCRIPTION_KEYS
                     and used.get(key, _ABSENT) != value)
    resolved = dict(config)
    resolved["global"] = used
    return resolved, ignored


def _design_global_of(project_dir) -> dict:
    """``design.global`` of the Project at *project_dir*, or ``{}``."""
    if not is_project_dir(project_dir):
        return {}
    try:
        with open(os.path.join(str(project_dir), PROJECT_FILENAME),
                  encoding="utf-8") as handle:
            meta = yaml.safe_load(handle) or {}
    except (OSError, yaml.YAMLError):
        return {}
    design = meta.get("design") if isinstance(meta, dict) else None
    found = design.get("global") if isinstance(design, dict) else None
    return dict(found) if isinstance(found, dict) else {}


def apply_design_settings(directory, config: dict, config_path=None,
                          design_global=None) -> tuple[dict, list[str]]:
    """The config the replicate in *directory* is analysed with, given
    *config* as read from *config_path*, and the settings that config states
    that are not used (ADR-0020).

    Only a replicate reading its recording's config through
    ``tracking_member.yaml``, inside a Project with a design, is changed: the
    design's settings replace the config's. A replicate holding its own
    config, one opened on another config file, and any replicate of a
    Project without a design read the config whole, exactly as before.
    *design_global* is the Project's ``design.global`` when the caller has
    it; otherwise it is read from the folder above *directory*.
    """
    from . import layout
    named = layout.config_location(directory)
    if not named.referenced or named.problem:
        return config, []
    if config_path is not None and os.path.normcase(os.path.realpath(
            str(config_path))) != os.path.normcase(os.path.realpath(named.path)):
        return config, []
    if design_global is None:
        design_global = _design_global_of(
            os.path.dirname(os.path.abspath(str(directory))))
    if not design_global:
        return config, []
    return settings_from_design(config, design_global)


def has_experiment_data(path) -> bool:
    """True when *path* holds a recording: a ``data/`` subdirectory with at
    least one ``.xlsx`` workbook (the DTrack export that defines an
    experiment). This is the experiment-shape test for listing candidate
    replicates in the Project view; any other subdirectory is ignored.

    Deliberately tolerant: this asks "is this folder experiment-SHAPED", the
    question behind offering to scaffold a config, so a ``Data/`` folder and a
    ``.XLSX`` extension both count. Whether the loader can actually read it is
    a different question, and a stricter one — :func:`layout.classify` answers
    that, and reports the difference as a Blocked Experiment (ADR-0011).

    What does not count is an Excel ``~$`` lock file: it is not a recording,
    and treating one as data offered to scaffold a config for a folder whose
    workbook had been moved away with Excel still open.

    A replicate whose config names ``data_folder:`` is asked about that
    folder instead (ADR-0018); one the loader would refuse holds nothing.
    """
    from . import layout

    location = layout.data_location(str(path))
    if location.problem:
        return False
    data = location.path
    try:
        entries = os.listdir(data)
    except OSError:
        return False
    return any(entry.lower().endswith(".xlsx")
               and not entry.startswith(("~$", "."))
               for entry in entries)


def trial_files_in_data(path):
    """The DDrop trial files (``<name>_Data_<N>.csv``) of the recording the
    replicate in *path* reads — its own ``data/`` or the folder its
    ``data_folder:`` names (ADR-0018) — as :class:`ddrop.TrialFiles`.
    Raises ``ValueError`` or ``FileNotFoundError`` saying why there are none."""
    from . import ddrop, layout

    location = layout.data_location(str(path))
    if location.problem:
        raise ValueError(location.problem)
    if not os.path.isdir(location.path):
        raise FileNotFoundError(f"there is no data folder at {location.path}.")
    return ddrop.find_trial_files(location.path)


def tracking_regions_in_data(path) -> list[str]:
    """The tracking-region names in an experiment's DTrack export (the ROI
    sheet's ``Tracking`` rows), in natural order — the plate as recorded, for
    a type that takes its plate from the data (Paired Open Field, ADR-0016).
    Read from wherever the replicate's recording is — its own ``data/`` or
    the folder its ``data_folder:`` names (ADR-0018). Empty when there is no
    readable export, or when the loader would refuse the data location."""
    import pandas as pd
    from natsort import natsorted

    from . import layout

    location = layout.data_location(str(path))
    if location.problem:
        return []
    data = location.path
    try:
        workbooks = sorted(entry for entry in os.listdir(data)
                           if entry.lower().endswith(".xlsx")
                           and not entry.startswith(("~$", ".")))
    except OSError:
        return []
    for workbook in workbooks:
        try:
            roi = pd.read_excel(os.path.join(data, workbook), sheet_name="ROI")
        except Exception:  # noqa: BLE001 — not a DTrack export; try the next
            continue
        if {"Name", "Type"} <= set(roi.columns):
            names = roi.loc[roi["Type"] == "Tracking", "Name"].dropna().astype(str)
            return natsorted(dict.fromkeys(names))
    return []


def create_project_file(project_dir, name: str | None = None,
                        notes: str = "", design: dict | None = None,
                        experiment_factor: bool | None = None) -> str:
    """Write (or update) ``project.yaml`` — upgrading e.g. an old batch
    parent. An existing file's unknown keys are preserved; notes are
    (re)written, ``name`` is written only when it differs from the directory's
    own name, and *design* (when given) replaces the ``design:`` section —
    the authoritative shared parameters every replicate must match.
    *experiment_factor* (when given) is written at the top level as
    ``experiment_factor:``; absent, the Project treats each experiment as a
    factor.

    A file with no ``scripts:`` key at all is seeded with the default Project
    Script (ADR-0009 amendment) so every Project ships a visible, editable
    default run. An existing block is never touched — an empty list is a
    deliberate deletion, and re-seeding it would undo the user's edit.
    """
    from .script_editor.project_actions import default_project_script

    path = os.path.join(str(project_dir), PROJECT_FILENAME)
    payload: dict = {}
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            payload = yaml.safe_load(handle) or {}
    ## Store a name only when it differs from the directory's: a stored
    ## default pins the name at creation, so a project.yaml copied to a
    ## sibling (or a renamed folder) kept writing reports and summaries under
    ## the old Project's name. Absent, Project falls back to the directory.
    ## abspath, as Project's own fallback uses: "." or "../x" must compare
    ## against the real folder name, not "." / "..".
    folder = os.path.basename(os.path.abspath(str(project_dir)))
    chosen = name or payload.get("name") or folder
    payload.pop("name", None)
    if chosen != folder:
        payload = {"name": chosen, **payload}       # first, as it always was
    if notes:
        payload["notes"] = notes
    elif "notes" in payload and not notes:
        payload.pop("notes")
    if experiment_factor is not None:
        payload[xf.OPTION] = bool(experiment_factor)
    if design is not None:
        payload["design"] = design
    if "scripts" not in payload:
        payload["scripts"] = [default_project_script()]
    ## Atomically, as every other writer of project.yaml: a plain open(path,
    ## "w") truncates first, and a failure mid-write lost the design.
    atomic_write_text(
        path, lambda handle: yaml.safe_dump(payload, handle, sort_keys=False,
                                            allow_unicode=True))
    return path


def replicate_config_paths(project_dir) -> list[str]:
    """Every immediate subdirectory's own ``tracking_config.yaml`` — the
    replicates, found without loading (and so validating) the Project. A
    replicate reading its recording's config (ADR-0020) is not listed: what
    is written here is the design's, and nothing writes it into a recording's
    own config."""
    out = []
    for entry in sorted(os.listdir(str(project_dir))):
        path = os.path.join(str(project_dir), entry, CONFIG_FILENAME)
        if os.path.isfile(path):
            out.append(path)
    return out


def write_replicate_hypotheses(project_dir, hypotheses) -> list[str]:
    """Write *hypotheses* (the design's Directional Hypotheses) into every
    replicate's ``global:`` — or remove them when empty — and return the
    configs changed. A prediction depends on no replicate's data, so the
    design can carry a new one to its replicates instead of leaving the
    Project unloadable until each is edited by hand (ADR-0017)."""
    changed = []
    for path in replicate_config_paths(project_dir):
        with open(path, encoding="utf-8") as handle:
            config = yaml.safe_load(handle) or {}
        g = config.get("global")
        if not isinstance(g, dict):
            continue
        if canonical_hypotheses(g.get("hypotheses")) \
                == canonical_hypotheses(hypotheses):
            continue
        if hypotheses:
            g["hypotheses"] = [dict(h) if isinstance(h, dict) else h
                               for h in hypotheses]
        else:
            g.pop("hypotheses", None)
        atomic_write_text(
            path, lambda h, c=config: yaml.safe_dump(c, h, sort_keys=False,
                                                     allow_unicode=True))
        changed.append(path)
    return changed


def _yaml_mapping(path) -> dict:
    with open(path, encoding="utf-8") as handle:
        loaded = yaml.safe_load(handle) or {}
    return loaded if isinstance(loaded, dict) else {}


def _set_global(config: dict, key: str, value) -> bool:
    """Set (or, for None, remove) ``global.<key>`` of *config*; True when
    that changed it. A config without a ``global:`` mapping is left alone."""
    g = config.get("global")
    if not isinstance(g, dict):
        return False
    if value is None:
        return g.pop(key, _ABSENT) is not _ABSENT
    if g.get(key, _ABSENT) == value:
        return False
    g[key] = value
    return True


def _dump_yaml(path, payload) -> None:
    atomic_write_text(
        path, lambda h, c=payload: yaml.safe_dump(c, h, sort_keys=False,
                                                  allow_unicode=True))


def designed_project_file(directory) -> str | None:
    """The ``project.yaml`` of the Project with a design that *directory*
    is a replicate of, or None: where its analysis settings are saved."""
    parent = os.path.dirname(os.path.abspath(str(directory)))
    if not is_project_dir(parent):
        return None
    path = os.path.join(parent, PROJECT_FILENAME)
    try:
        design = _yaml_mapping(path).get("design")
    except (OSError, yaml.YAMLError):
        return None
    return path if isinstance(design, dict) and design else None


def save_tested_measures(directory, tested) -> list[str]:
    """Save the measures a DDrop Experiment tests, *tested* (None: the
    default, which removes the key), and return the files changed.

    A replicate of a Project with a design saves them where every analysis
    setting lives, in the design, and in every replicate's own config, so
    the Project still matches its replicates (as Directional Hypotheses
    are, ADR-0017); a replicate reading its recording's config takes them
    from the design (ADR-0020). Anything else saves them in its own config.
    """
    from . import ddrop, layout
    directory = os.path.abspath(str(directory))
    value = None if tested is None else ddrop.in_reading_order(tested)
    parent = os.path.dirname(directory)
    changed: list[str] = []
    project_file = designed_project_file(directory)
    if project_file is not None:
        payload = _yaml_mapping(project_file)
        design = payload["design"]
        if not isinstance(design.get("global"), dict):
            design["global"] = {}
        if _set_global(design, ddrop.TESTED_KEY, value):
            _dump_yaml(project_file, payload)
            changed.append(project_file)
        for path in replicate_config_paths(parent):
            config = _yaml_mapping(path)
            if _set_global(config, ddrop.TESTED_KEY, value):
                _dump_yaml(path, config)
                changed.append(path)
        return changed
    path = layout.config_path(directory)
    config = _yaml_mapping(path)
    if _set_global(config, ddrop.TESTED_KEY, value):
        _dump_yaml(path, config)
        changed.append(path)
    return changed


def new_replicate_config(config: dict) -> dict:
    """*config* — another replicate's — as a new replicate takes it: a copy
    without what belongs to that one recording.

    ``data_folder:`` names *its* recording, and a copy would make the new
    replicate a duplicate of it (ADR-0018), so the key stays behind. Of
    ``about:`` only the part replicates share comes along — who ran it, the
    series, the flies, the protocol, and what each factor and level the
    config declares means, a level's whole entry included. The title, the
    purpose, the notes and ``run:`` describe that recording alone
    (ADR-0019); a section with nothing to share leaves no key.

    A config with neither key comes back equal to what it was.
    """
    import copy

    from labkit import about as about_mod
    from . import config_validation, layout

    config = copy.deepcopy(config)
    config.pop(layout.DATA_FOLDER_KEY, None)
    if about_mod.ABOUT_KEY in config:
        shared = about_mod.shared_about(
            config[about_mod.ABOUT_KEY], config_validation.declared_factors(config))
        if shared:
            config[about_mod.ABOUT_KEY] = shared
        else:
            del config[about_mod.ABOUT_KEY]
    return config


def _normalize(value):
    """Comparison form for design values: numbers as floats, sequences as
    lists of normalized items, everything else as-is."""
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, (list, tuple)):
        return [_normalize(v) for v in value]
    return value


class _NameShim:
    """Duck-typed ``arena`` so the AI payload builder (which reads
    ``experiment.arena.experiment_name``) works on a Project unchanged."""

    def __init__(self, name: str):
        self.experiment_name = name


class Project:
    """The loaded Project: replicate discovery, design-match validation, the
    Combined Analysis, and the Project Report."""

    def __init__(self, project_dir: str):
        self.project_directory = os.path.abspath(str(project_dir))
        marker = os.path.join(self.project_directory, PROJECT_FILENAME)
        if not os.path.isfile(marker):
            raise FileNotFoundError(
                f"Not a Project: no {PROJECT_FILENAME} in "
                f"{self.project_directory}")
        with open(marker, encoding="utf-8") as handle:
            meta = yaml.safe_load(handle) or {}
        self.name = str(meta.get("name") or os.path.basename(
            self.project_directory))
        self.notes = str(meta.get("notes") or "")
        #: Treat each experiment as a factor in the pooled analysis
        #: (:mod:`.experiment_factor`): ``experiment_factor:`` at the top of
        #: project.yaml, on unless it says false. Never part of the design,
        #: so turning it on or off asks only for the Combined Analysis again.
        try:
            self.experiment_factor: bool = xf.is_on(meta)
        except ValueError as err:
            raise ValueError(
                f"Project '{self.name}': {err} in {PROJECT_FILENAME}. Write "
                f"true or false there, or tick or clear '{xf.LABEL}' in "
                "Project design…") from None
        #: The authoritative shared design (ADR-0005 amendment): keys under
        #: ``design.global`` are enforced on every replicate's resolved
        #: config; ``design.counting_regions`` fixes the counting-region
        #: NAMES (aliases stay per-experiment). Absent -> legacy
        #: agreement-based validation.
        self.design: dict = dict(meta.get("design") or {})

        self.analysis_path = os.path.join(self.project_directory, "analysis") + os.sep
        self.arena = _NameShim(self.name)  # AI-payload compatibility

        # ---- discover replicates -------------------------------------
        from . import layout

        self.experiment_names: list[str] = []
        self.configs: dict[str, dict] = {}
        #: Where each replicate reads its recording (ADR-0018).
        self.data_locations: dict = {}
        #: Replicates skipped because an earlier one (in sorted order)
        #: already reads their recording: ``{skipped: kept}``.
        self.duplicates: dict[str, str] = {}
        #: Real paths already taken, so a symlinked copy of a replicate is not
        #: analyzed twice and stacked into the Combined Analysis under two
        #: labels — the same "no recording twice in one run" rule the Batch
        #: walk enforces (ADR-0011), one level down.
        seen: set[str] = set()
        #: ...and the same rule for two replicates whose data_folder: names
        #: one recording — the rule layout.experiments_in applies, so the
        #: Project and Batch discovery agree on who is a duplicate.
        reads = layout.DataLocations()
        #: Replicates reading their recording's config whose config cannot
        #: be read (ADR-0020): ``{name: why}``, said as warnings, never loaded.
        self.unreadable: dict[str, str] = {}
        #: Settings a recording's own config states that the design replaces
        #: (ADR-0020): ``{name: [key, ...]}``, said as warnings.
        self.unused_settings: dict[str, list[str]] = {}
        design_global = dict(self.design.get("global") or {})
        for entry in sorted(os.listdir(self.project_directory)):
            sub = os.path.join(self.project_directory, entry)
            if os.path.isdir(sub) and is_experiment_dir(sub):
                real = os.path.realpath(sub)
                if real in seen:
                    continue
                seen.add(real)
                named = layout.config_location(sub)
                if named.problem:
                    self.unreadable[entry] = named.problem
                    continue
                with open(named.path, encoding="utf-8") as handle:
                    config = yaml.safe_load(handle) or {}
                location = layout.data_location(sub, config=config)
                config, ignored = apply_design_settings(
                    sub, config, design_global=design_global)
                if ignored:
                    self.unused_settings[entry] = ignored
                first = reads.claim(entry, location)
                if first is not None:
                    self.duplicates[entry] = first
                    continue
                self.experiment_names.append(entry)
                self.configs[entry] = config
                self.data_locations[entry] = location
        if not self.experiment_names and not self.design:
            ## With a design in project.yaml an empty Project is legal — it
            ## was just created; replicates get scaffolded from the design.
            raise ValueError(
                f"Project '{self.name}' has no experiments: no subdirectory "
                f"of {self.project_directory} contains a {CONFIG_FILENAME}")

        #: Project Scripts and centrally-held Experiment Scripts (ADR-0006).
        ## Lenient here: a malformed block must not block loading the Project
        ## (the Script Editor and runner surface the specifics).
        def _script_list(key):
            raw = meta.get(key) or []
            return [dict(item) for item in raw
                    if isinstance(item, dict) and item.get("name")]
        self.scripts: list[dict] = _script_list("scripts")
        self.experiment_scripts: list[dict] = _script_list("experiment_scripts")

        self.warnings: list[str] = []
        ## Named, never dropped silently: a duplicate is reported the way a
        ## Blocked Experiment is, and a reference the loader will refuse is
        ## said here, before a run fails on it (ADR-0018).
        for name, first in self.duplicates.items():
            self.warnings.append(
                f"{name} is a duplicate: it "
                + layout.duplicate_detail(
                    first, self.data_locations[first]))
        for name, location in self.data_locations.items():
            if location.problem:
                self.warnings.append(f"{name}: {location.problem}")
        for name, problem in self.unreadable.items():
            self.warnings.append(f"{name} is not loaded: {problem}")
        for name, keys in self.unused_settings.items():
            self.warnings.append(
                f"{name} reads its recording's config, which states "
                f"{', '.join(keys)}; the Project's design sets the analysis "
                "settings, so those are not used (ADR-0020)")
        self._validate_design_match()
        #: Where replicates describe one factor level, or one factor's kind,
        #: differently in ``about:`` — worth knowing, because the Combined
        #: Analysis pools levels by name (ADR-0019). Never an error, and
        #: kept apart from :attr:`warnings`: those are printed in the
        #: Combined Analysis statistics and on the Project Report, and
        #: nothing of ``about:`` goes on a report, nor from there to an AI
        #: provider. The Hub, Validate YAMLs and ``validate_design`` show both.
        self.about_warnings: list[str] = self._about_spread()

    def _about_spread(self) -> list[str]:
        from labkit import about as about_mod

        try:
            lines = about_mod.meaning_spread(
                {name: about_mod.read_about(self.configs[name])
                 for name in self.experiment_names},
                getattr(self, "design_factors", None))
        except Exception as err:  # noqa: BLE001 — nothing in about: may stop a load
            return [f"{about_mod.ABOUT_KEY}: the replicates' descriptions could "
                    f"not be compared ({type(err).__name__}: {err})"]
        ## The mirrored module speaks pyflic's language, where a replicate is
        ## a Member; here a Member is a Project of a Batch (CONTEXT.md).
        return [line.replace("about: members ", "about: replicates ", 1)
                for line in lines]

    def find_script(self, name: str) -> dict | None:
        for script in self.scripts:
            if script.get("name") == name:
                return script
        return None

    def find_experiment_script(self, name: str) -> dict | None:
        """The centrally-held Experiment Script *name*, or None (the
        run_in_experiments bridge then falls back to each replicate's own)."""
        for script in self.experiment_scripts:
            if script.get("name") == name:
                return script
        return None

    # ------------------------------------------------------------------
    # Design-match validation (ADR-0005: hard-fail on factors/levels)
    # ------------------------------------------------------------------

    def _global(self, name: str) -> dict:
        return (self.configs[name].get("global") or {})

    def _validate_design_match(self) -> None:
        """Two modes (ADR-0005 + amendment): with a ``design:`` section the
        project.yaml is the AUTHORITY — every replicate's resolved values must
        match it (and counting-region names must match in order; aliases stay
        free). Without one (legacy), replicates must agree with each other on
        type, tracking type, and factors/levels."""
        design_global = dict(self.design.get("global") or {})

        def type_of(name):
            return experiment_types.get_experiment_type(
                self._global(name).get("experiment_type"))

        if self.design:
            self.experiment_type = experiment_types.get_experiment_type(
                design_global.get("experiment_type"))
            ref_factors = dict(design_global.get(
                "experimental_design_factors") or {})
        else:
            first = self.experiment_names[0]
            self.experiment_type = type_of(first)
            ref_factors = dict(self._global(first).get(
                "experimental_design_factors") or {})
        self.design_factors = {str(k): [str(l) for l in (v or [])]
                               for k, v in ref_factors.items()}
        ## A design that names no tracking_type for a type that does not fix
        ## one (Custom) leaves the replicates to say it, as a legacy Project
        ## does — they must then agree with the first. Resolving the design
        ## alone defaulted to TRACKER, so a two-choice Project made in the
        ## Create Project dialog was tested on TotalDistancePerMin only.
        self._tracking_type_from_replicates = bool(
            self.design and self.experiment_type.tracking_type is None
            and "tracking_type" not in design_global
            and self.experiment_names)
        if self.design and not self._tracking_type_from_replicates:
            reference = design_global
        else:
            reference = (self._global(self.experiment_names[0])
                         if self.experiment_names else {})
        self.tracking_type_name = self.experiment_type.resolve_tracking_type(
            reference).name

        problems: list[str] = []
        if self.design:
            problems += self._validate_against_design(design_global)
        else:
            problems += self._validate_agreement(ref_factors)
        if problems:
            raise ValueError(
                f"Project '{self.name}': replicates do not match the "
                f"project design ({len(problems)} problem(s)):\n  - "
                + "\n  - ".join(problems))

        # Non-fatal differences worth surfacing (keys the design leaves free).
        def spread(getter, label):
            values = {}
            for name in self.experiment_names:
                values.setdefault(repr(getter(name)), []).append(name)
            if len(values) > 1:
                detail = "; ".join(f"{v}: {', '.join(ns)}"
                                   for v, ns in values.items())
                self.warnings.append(f"{label} differs across replicates "
                                     f"({detail})")

        t = self.experiment_type
        unused = [key for key, default in (
            ("min_transitions", t.default_min_transitions),
            ("min_movement", t.default_min_movement))
            if key in design_global and default is None and not t.is_custom]
        if unused:
            self.warnings.append(
                f"{' and '.join(unused)} in project.yaml's design "
                f"{'is' if len(unused) == 1 else 'are'} not used by a "
                f"{t.display_name} and {'is' if len(unused) == 1 else 'are'} "
                "ignored. Edit the Project and save to drop "
                f"{'it' if len(unused) == 1 else 'them'}.")
        if self.experiment_names:
            for key, getter in (
                ("facet_cutoffs",
                 lambda n: t.resolve_facet_cutoffs(self._global(n))),
                ("min_transitions",
                 lambda n: t.resolve_min_transitions(self._global(n))),
                ("min_movement",
                 lambda n: t.resolve_min_movement(self._global(n))),
            ):
                if key not in design_global:
                    spread(getter, key)
            spread(lambda n: self._global(n).get("tracking_rig"),
                   "tracking_rig")

    #: How a replicate's value for an enforced design key is resolved before
    #: comparison — type-aware, so a config that *omits* a key the type
    #: defaults (e.g. min_transitions) still matches a design stating the
    #: default.
    #: The thresholds only some types have a criterion for (Valence).
    _THRESHOLDS = ("min_transitions", "min_movement")

    _RESOLVERS = {
        "experiment_type": lambda t, g: t.name,
        "tracking_type": lambda t, g: t.resolve_tracking_type(g).name,
        "facet_cutoffs": lambda t, g: list(t.resolve_facet_cutoffs(g) or []),
        "min_transitions": lambda t, g: t.resolve_min_transitions(g),
        "min_movement": lambda t, g: t.resolve_min_movement(g),
        "facet_labels": lambda t, g: list(g.get("facet_labels")
                                          or t.phase_labels or []),
    }

    def _validate_against_design(self, design_global: dict) -> list[str]:
        problems: list[str] = []
        for name in self.experiment_names:
            problems += self._design_problems(name, self.configs[name],
                                              design_global)
        return problems

    def _design_problems(self, label: str, config: dict,
                         design_global: dict) -> list[str]:
        """Design-mode check for ONE config, named *label* in the messages.

        Split out from the load-time loop so the same test can be run on a
        config that is not a replicate yet (:meth:`design_problems_for`)."""
        problems: list[str] = []
        expected_type = self.experiment_type
        counting_names = [str(n) for n in
                          (self.design.get("counting_regions") or [])]
        g = dict(config.get("global") or {})
        t = experiment_types.get_experiment_type(g.get("experiment_type"))
        for key, expected in design_global.items():
            resolver = self._RESOLVERS.get(key)
            if key == "tested_measures":
                continue                    # _tested_problems, below
            if key == xf.OPTION:
                ## The Project's own analysis choice, never a replicate's
                ## setting: turning it on or off re-runs only the pooling.
                continue
            if key == "experiment_type":
                actual = t.name
                expected_cmp = expected_type.name
            elif key == "experimental_design_factors":
                factors = g.get("experimental_design_factors") or {}
                for factor, levels in (expected or {}).items():
                    theirs = sorted(str(l) for l in
                                    (factors.get(factor) or []))
                    ours = sorted(str(l) for l in (levels or []))
                    if theirs != ours:
                        problems.append(
                            f"{label}: factor '{factor}' has levels "
                            f"{theirs} but the project design requires "
                            f"{ours}")
                extra = set(factors) - set(expected or {})
                if extra:
                    problems.append(
                        f"{label}: factors {sorted(extra)} are not in the "
                        f"project design")
                continue
            elif key == "hypotheses":
                ## Compared as predictions, not text: order, spacing and
                ## which way round the inequality is written do not matter.
                actual = canonical_hypotheses(g.get(key))
                expected_cmp = canonical_hypotheses(expected)
            elif key in self._THRESHOLDS:
                ## Resolved on both sides: for a type without the criterion
                ## (DDrop, Custom) both are None, whatever the design or the
                ## replicate states, so a value nothing reads cannot make
                ## them differ (ADR-0025).
                actual = resolver(t, g)
                try:
                    expected_cmp = resolver(expected_type, {key: expected})
                except (TypeError, ValueError):
                    expected_cmp = expected
            elif resolver is not None:
                actual = resolver(t, g)
                expected_cmp = expected
            else:
                actual = g.get(key)
                expected_cmp = expected
            if _normalize(actual) != _normalize(expected_cmp):
                problems.append(
                    f"{label}: {key} is {actual!r} but the project design "
                    f"requires {expected_cmp!r}")
        if self._tracking_type_from_replicates:
            tt = t.resolve_tracking_type(g).name
            if tt != self.tracking_type_name:
                problems.append(
                    f"{label}: tracking_type is '{tt}' but the project uses "
                    f"'{self.tracking_type_name}'")
        try:
            ddrop_replicate = t.resolve_tracking_type(g).name == "DDROPTRACKER"
        except Exception:  # noqa: BLE001 - reported by the type checks above
            ddrop_replicate = False
        if ddrop_replicate:
            problems += self._tested_problems(label, g, design_global)
        if "hypotheses" not in design_global \
                and canonical_hypotheses(g.get("hypotheses")):
            ## A prediction the design does not make is still a design
            ## difference: it would turn this replicate's tests one-sided.
            problems.append(
                f"{label}: hypotheses {g.get('hypotheses')!r} are not in the "
                "project design (Directional Hypotheses belong to the design)")
        if counting_names:
            have = [str(k) for k in (config.get("counting_regions") or {})]
            if have != counting_names:
                problems.append(
                    f"{label}: counting_regions are {have} but the project "
                    f"design requires {counting_names} (in that order; "
                    f"aliases are experiment-specific)")
        return problems

    def _tested_problems(self, label: str, g: dict,
                         design_global: dict) -> list[str]:
        """A DDrop replicate must test what the design tests, each resolved
        with the replicate's own checkpoints, so a config that leaves the
        key out matches a design stating the default (and the other way
        round). The Hub's Analyze panel saves both together."""
        from . import ddrop
        key = ddrop.TESTED_KEY
        if key not in design_global and key not in g:
            return []
        theirs = ddrop.config_tested(g)
        design_side = {k: v for k, v in g.items() if k != key}
        if key in design_global:
            design_side[key] = design_global[key]
        ours = ddrop.config_tested(design_side)
        if theirs == ours:
            return []
        return [f"{label}: tested_measures are {theirs} but the project design "
                f"tests {ours}. Ticking them in the Hub's Analyze panel saves "
                "both; to load the Project now, make them the same in "
                "project.yaml and this replicate's tracking_config.yaml, or "
                "delete the key from both."]

    def design_problems_for(self, config: dict,
                            label: str = "this config") -> list[str]:
        """Why *config* would not be a conforming replicate of this Project.

        The same test every replicate passes at load, run against a config
        that is not in the Project yet — so one copied in from elsewhere can
        be refused BEFORE it is written, rather than after it has made the
        whole Project unloadable. Empty list = it would be accepted.
        """
        if not isinstance(config, dict) or not isinstance(
                config.get("global"), dict):
            return [f"{label}: no 'global:' section — this is not a "
                    f"{CONFIG_FILENAME}."]
        if self.design:
            return self._design_problems(
                label, config, dict(self.design.get("global") or {}))
        ## Legacy Project (no design section): the replicates are the
        ## authority, so a newcomer has to agree with them.
        return self._agreement_problems(label, config,
                                        dict(self.design_factors))

    def _validate_agreement(self, ref_factors: dict) -> list[str]:
        """Legacy mode (no design section): replicates must agree with the
        first replicate."""
        problems: list[str] = []
        for name in self.experiment_names[1:]:
            problems += self._agreement_problems(
                name, self.configs[name], ref_factors)
        return problems

    def _agreement_problems(self, label: str, config: dict,
                            ref_factors: dict) -> list[str]:
        """Legacy-mode check for ONE config against the Project's reference."""
        problems: list[str] = []
        ref_tt = self.tracking_type_name
        g = dict(config.get("global") or {})
        t = experiment_types.get_experiment_type(g.get("experiment_type"))
        if t.name != self.experiment_type.name:
            return [f"{label}: experiment_type is '{t.name}' but the project "
                    f"uses '{self.experiment_type.name}'"]
        tt = t.resolve_tracking_type(g).name
        if tt != ref_tt:
            problems.append(
                f"{label}: tracking_type is '{tt}' but the project uses "
                f"'{ref_tt}'")
        factors = g.get("experimental_design_factors") or {}
        if set(factors) != set(ref_factors):
            problems.append(
                f"{label}: design factors {sorted(factors)} do not match "
                f"the project's {sorted(ref_factors)}")
            return problems
        for factor, levels in ref_factors.items():
            theirs = [str(l) for l in (factors.get(factor) or [])]
            ours = [str(l) for l in (levels or [])]
            if sorted(theirs) != sorted(ours):
                problems.append(
                    f"{label}: factor '{factor}' has levels {theirs} but "
                    f"the project uses {ours}")
        if self.experiment_names:
            ref = self._global(self.experiment_names[0]).get("hypotheses")
            if canonical_hypotheses(g.get("hypotheses")) \
                    != canonical_hypotheses(ref):
                problems.append(
                    f"{label}: hypotheses {g.get('hypotheses')!r} differ from "
                    f"the project's {ref!r} (Directional Hypotheses must be "
                    "the same in every replicate)")
        return problems

    def scaffold_replicate_config(self) -> dict:
        """A tracking_config.yaml for a new replicate: a copy of the first
        replicate's config when one exists (design-conformant by validation),
        else built from the project design (rig and region assignments left
        for the user).

        Never with the first replicate's ``data_folder:``: that names *its*
        recording, and a copy would make the new replicate a duplicate of it
        (ADR-0018). The new replicate gets its own ``data/``. And of the
        first replicate's ``about:``, only the part replicates share
        (:func:`new_replicate_config`, ADR-0019)."""
        if self.experiment_names:
            return new_replicate_config(self.configs[self.experiment_names[0]])
        g = dict(self.design.get("global") or {})
        cfg = self.experiment_type.build_config(
            facet_cutoffs=g.get("facet_cutoffs"),
            facet_labels=g.get("facet_labels"),
            factors=g.get("experimental_design_factors"),
            min_transitions=g.get("min_transitions"),
            min_movement=g.get("min_movement"),
            hypotheses=g.get("hypotheses"),
        )
        counting_names = [str(n) for n in
                          (self.design.get("counting_regions") or [])]
        if counting_names:
            existing = cfg.get("counting_regions") or {}
            cfg["counting_regions"] = {
                n: dict(existing.get(n) or {"alias": ""})
                for n in counting_names}
        return cfg

    def unconfigured_dirs(self) -> list[str]:
        """Immediate subdirectories that hold a recording but are not
        Experiments yet — experiment-shaped folders (a ``data/`` directory
        with at least one ``.xlsx``, see :func:`has_experiment_data`) with no
        ``tracking_config.yaml``.

        Membership is by config file, so such a directory is invisible to
        :attr:`experiment_names` until it has one; these are the candidates
        :meth:`scaffold_replicate` gives a config to. Every other
        subdirectory (project outputs, caches, unrelated folders) is ignored
        — the data criterion is the whole test, no denylist.
        """
        pending: list[str] = []
        for entry in sorted(os.listdir(self.project_directory)):
            sub = os.path.join(self.project_directory, entry)
            if not os.path.isdir(sub) or is_experiment_dir(sub):
                continue
            if has_experiment_data(sub):
                pending.append(entry)
        return pending

    def scaffold_replicate(self, name: str) -> str:
        """Give replicate *name* a design-conformant ``tracking_config.yaml``
        and return its path.

        Creates the directory and its ``data/`` folder when missing, so this
        serves both "add a new replicate" and "adopt a folder that was already
        sitting in the Project". Never overwrites an existing config — a
        replicate's region assignments are hand-made. A folder it makes must
        have a name Windows can make, on every system (:mod:`.portable`).
        """
        if not name or name != os.path.basename(name) or name in (".", ".."):
            ## The name is joined onto the Project directory, so a separator
            ## in it writes a config (and a data/ folder) outside the Project.
            raise ValueError(
                f"'{name}' is not a replicate name — it must be a single "
                "folder name inside the project")
        directory = self.experiment_dir(name)
        config_path = os.path.join(directory, CONFIG_FILENAME)
        if os.path.isfile(config_path):
            raise FileExistsError(f"'{name}' already has a {CONFIG_FILENAME}")
        ## A new folder must be one every computer can make; one already in
        ## the Project is adopted as it is.
        refusal = "" if os.path.isdir(directory) else \
            portable.new_name_refusal(name, "an experiment's name")
        if refusal:
            raise ValueError(refusal)
        os.makedirs(os.path.join(directory, "data"), exist_ok=True)
        config = self.scaffold_replicate_config()
        atomic_write_text(
            config_path,
            lambda handle: yaml.safe_dump(config, handle, sort_keys=False,
                                          allow_unicode=True))
        return config_path

    # ------------------------------------------------------------------
    # Replicate access / status
    # ------------------------------------------------------------------

    def experiment_dir(self, name: str) -> str:
        return os.path.join(self.project_directory, name)

    def load_experiment(self, name: str):
        from .Experiment import Experiment
        return Experiment(self.experiment_dir(name))

    def _summary_csv(self, name: str, suffix: str = "_Summary.csv") -> str | None:
        """Path of a replicate's saved summary artifact, or None. The
        recording name (xlsx basename) need not match the directory name, so
        the file is found by suffix."""
        ## glob.escape: an ancestor named 'Sept2026 [pilot]' turns the path
        ## into a character class, the pattern matches nothing, and every
        ## replicate under it reads "not analyzed" forever — which then makes
        ## combined_frames drop them all as missing. Recursive discovery puts
        ## arbitrary ancestor names into this pattern.
        pattern = os.path.join(glob.escape(self.experiment_dir(name)),
                               "analysis", f"*{suffix}")
        matches = glob.glob(pattern)
        if suffix == "_Summary.csv":
            matches = [p for p in matches
                       if not p.endswith("_Summary_Facet.csv")]
        return sorted(matches)[0] if matches else None

    def experiment_status(self, name: str) -> dict:
        """Cheap per-replicate status from saved artifacts (no data load)."""
        status = {"analyzed": False, "report": False, "flies": None,
                  "excluded": None, "removed": None, "stale": False,
                  "declared": len(removals.read_removals(self.experiment_dir(name)))
                  + len(removals.read_removed_flies(self.experiment_dir(name))),
                  "flagged": None,
                  "has_data": has_experiment_data(self.experiment_dir(name))}
        path = self._summary_csv(name)
        if path:
            status["analyzed"] = True
            ## A pairwise summary is one row per Pair (ADR-0013); flies — the
            ## unit the excluded count is in — are in its per-fly companion.
            per_fly = self._summary_csv(name, "_Summary_PerFly.csv")
            try:
                df = portable.read_table(per_fly or path)
                status["flies"] = len(df)
                flag_columns = [c for c in ("LowMovementFlag", "PossiblyDeadFlag")
                                if c in df.columns]
                if flag_columns:
                    status["flagged"] = int(
                        df[flag_columns].fillna(False).astype(bool).any(axis=1).sum())
            except Exception:  # noqa: BLE001
                pass
        excl = self._summary_csv(name, "_Excluded.csv")
        directory = self.experiment_dir(name)
        regions = set(removals.read_removals(directory))
        flies = set(removals.read_removed_flies(directory))
        disagree = None
        if excl:
            try:
                edf = portable.read_table(excl)
                status["excluded"] = len(edf)
                status["removed"] = _removal_rows(edf)
                disagree = _removals_disagree(edf, regions, flies)
            except Exception:  # noqa: BLE001
                pass
        ## Stale = the declaration disagrees with what the saved analysis
        ## recorded (ADR-0010). Compared by content, not mtime: copying a
        ## Project between drives reorders mtimes but never the content.
        if status["analyzed"]:
            status["stale"] = bool(regions or flies) if disagree is None \
                else disagree
        report = os.path.join(self.experiment_dir(name),
                              f"{name}_report.pdf")
        status["report"] = os.path.isfile(report)
        return status

    def apply_removal_sheet(self, log=print) -> dict:
        """Apply this Project's Removal Sheet, if it has one (ADR-0010)."""
        return removals.apply_sheet(self.project_directory, log=log)

    def run_all(self, qc_cutoff: float = 0.9, make_reports: bool = True,
                skip_analyzed: bool = False, log=print) -> list[str]:
        """Run each replicate's full analysis (and report); returns failures."""
        failures: list[str] = []
        for name in self.experiment_names:
            if skip_analyzed:
                status = self.experiment_status(name)
                ## A replicate whose declared removals are not in its saved
                ## analysis is NOT analyzed for this purpose (ADR-0010) —
                ## otherwise an unattended run would pool data the
                ## experimenter has already thrown out.
                if status["stale"]:
                    log(f"[{name}] removals declared since the last run — "
                        f"re-analyzing")
                elif status["analyzed"]:
                    log(f"[{name}] already analyzed — skipped")
                    continue
            log(f"[{name}] running analysis…")
            try:
                exp = self.load_experiment(name)
                exp.run_analysis(qc_cutoff=qc_cutoff)
                if make_reports:
                    exp.create_report(qc_cutoff=qc_cutoff)
            except Exception as err:  # noqa: BLE001
                failures.append(f"{name}: {err}")
                log(f"[{name}] FAILED: {err}")
        return failures

    # ------------------------------------------------------------------
    # Combined Analysis
    # ------------------------------------------------------------------

    def combined_frames(self):
        """The stacked, filtered replicate summaries.

        Returns ``(summary, facet, excluded, missing)`` — each frame carries an
        ``Experiment`` first column; ``missing`` lists replicates without a
        saved summary (they are omitted, never silently analyzed).

        When any replicate has a phase summary, one without is missing too:
        every phase statistic is computed on the pooled phase frame, so it
        would otherwise be left out of them without a word while still
        counted among the pooled flies.
        """
        found: list[tuple[str, pd.DataFrame, pd.DataFrame | None, str | None]] = []
        missing: list[str] = []
        for name in self.experiment_names:
            path = self._summary_csv(name)
            if path is None:
                missing.append(name)
                continue
            fpath = self._summary_csv(name, "_Summary_Facet.csv")
            found.append((name, portable.read_table(path),
                          portable.read_table(fpath) if fpath else None,
                          self._summary_csv(name, "_Excluded.csv")))
        if any(fdf is not None for _n, _df, fdf, _e in found):
            missing += [name for name, _df, fdf, _e in found if fdf is None]
            found = [entry for entry in found if entry[2] is not None]
        missing = [name for name in self.experiment_names if name in missing]

        summaries, facets, excludeds = [], [], []
        for name, df, fdf, epath in found:
            df.insert(0, "Experiment", name)
            summaries.append(df)
            if fdf is not None:
                fdf.insert(0, "Experiment", name)
                facets.append(fdf)
            if epath:
                try:
                    edf = portable.read_table(epath)
                    if len(edf):
                        edf.insert(0, "Experiment", name)
                        excludeds.append(edf)
                except Exception:  # noqa: BLE001
                    pass
        summary = pd.concat(summaries, ignore_index=True) if summaries else None
        facet = pd.concat(facets, ignore_index=True) if facets else None
        excluded = (pd.concat(excludeds, ignore_index=True) if excludeds
                    else pd.DataFrame())
        return summary, facet, excluded, missing

    def no_phase_summaries_message(self, summary, missing) -> str:
        """Why the Plot Editor and :meth:`render_figures`, which draw the
        replicates' phase summaries, have none to draw from: *summary* and
        *missing* as :meth:`combined_frames` returns them.

        "No replicate has a saved analysis yet" was said of every case, an
        analysed DDrop Project and flat replicates included (the Lab Hub's
        APP_FAULTS_PLAN, decision 5). It is kept for the one case it fits:
        no replicate analysed at all."""
        unanalysed = f" Not analysed yet: {', '.join(missing)}." if missing else ""
        if summary is None:
            return ("No replicate has a saved analysis yet — run the "
                    "experiments first"
                    + (f" (missing: {', '.join(missing)})" if missing else "")
                    + ".")
        where = "phase summaries (analysis/<replicate>_Summary_Facet.csv)"
        if self.tracking_type_name == "DDROPTRACKER":
            return (f"A D-Drop Project has no {where}: a D-Drop analysis "
                    "summarises each fly over its trials, not by phase. The "
                    "Plot Editor and Render publication figures draw only "
                    "from phase summaries, so they cannot draw a D-Drop "
                    "Project yet."
                    + unanalysed)
        if not any(self.experiment_type.resolve_facet_cutoffs(self._global(n))
                   for n in self.experiment_names):
            return (f"No replicate has {where} to draw from: the replicates' "
                    "configs set no phases (facet_cutoffs), so each analysis "
                    "was over the whole recording. Give the design phases, "
                    "then run the experiments again." + unanalysed)
        return (f"No replicate has {where} to draw from: each analysed "
                "replicate's last analysis was flat, over the whole "
                "recording. Run the experiments again with their phases."
                + unanalysed)

    def replicate_frames(self, suffix: str, names=None) -> pd.DataFrame | None:
        """Every replicate's ``analysis/*<suffix>`` stacked, with an
        ``Experiment`` first column; replicates without one are left out.
        None when no replicate has it."""
        frames = []
        for name in names if names is not None else self.experiment_names:
            path = self._summary_csv(name, suffix)
            if path is None:
                continue
            frame = portable.read_table(path)
            frame.insert(0, "Experiment", name)
            frames.append(frame)
        return pd.concat(frames, ignore_index=True) if frames else None

    def build_combined_analysis(self) -> dict:
        """Write the Combined Analysis into ``<project>/analysis/`` and return
        ``{written: [...], missing: [...]}``. Raises when nothing is built."""
        summary, facet, excluded, missing = self.combined_frames()
        if summary is None:
            raise ValueError(
                f"No replicate has a saved analysis yet "
                f"(missing: {', '.join(missing)}). Run the experiments first.")
        os.makedirs(self.analysis_path, exist_ok=True)
        stamps.clear(self.analysis_path, stamps.COMBINED)
        written = []
        path = os.path.join(self.analysis_path, f"{self.name}_Summary.csv")
        portable.write_table(summary, path, na_rep="NA")
        written.append(path)
        if facet is not None:
            path = os.path.join(self.analysis_path,
                                f"{self.name}_Summary_Facet.csv")
            portable.write_table(facet, path, na_rep="NA")
            written.append(path)
        path = os.path.join(self.analysis_path, f"{self.name}_Excluded.csv")
        portable.write_table(excluded, path, na_rep="NA")
        written.append(path)
        stats_text = self.stats_text(summary, facet)
        path = os.path.join(self.analysis_path, f"{self.name}_Stats.txt")
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(stats_text)
        written.append(path)
        for suffix, table in self._appendix(summary)[1].items():
            path = os.path.join(self.analysis_path, f"{self.name}{suffix}")
            portable.write_table(table, path, na_rep="NA")
            written.append(path)
        written += self._write_experiment_tables(summary, facet)
        ## The AI narrative is a derivative of one Combined Analysis; a stale
        ## one must not sit beside fresh numbers (mirrors run_analysis).
        self.delete_ai_summary()
        stamps.save(self.analysis_path, stamps.COMBINED,
                    lambda: self._stamp(summary, facet, excluded, missing))
        return {"written": written, "missing": missing}

    def _stamp(self, summary, facet, excluded, missing) -> dict:
        """What the Combined Analysis's stamp says (:mod:`.stamps`): the
        design and the choices it was pooled with, the replicates' raw files
        as their own stamps give them, and whom the person took out of them."""
        pooled = [name for name in self.experiment_names if name not in missing]
        columns = [*summary.columns, *(facet.columns if facet is not None else ())]
        return {
            "settings": {
                "experiment_type": self.experiment_type.name,
                "tracking_type": self.tracking_type_name,
                xf.OPTION: self.experiment_factor,
                "tested": self._metrics(columns),
                "experiments": pooled,
                "design": {"global": self._design_global(),
                           "counting_regions": self.design.get("counting_regions")},
            },
            "inputs": [entry for name in pooled for entry in stamps.member_inputs(
                name, self.experiment_dir(name), self.data_locations[name].path)],
            "left_out": stamps.left_out(excluded),
        }

    #: The table of each measure's verdict on the experiments, beside the
    #: Combined Analysis when the Experiment factor is on.
    EXPERIMENT_TABLE_SUFFIX = "_Experiment_Factor.csv"

    def _write_experiment_tables(self, summary, facet) -> list[str]:
        """Write the verdict table and the corrected tables, and remove any
        an earlier build left that this one does not write — a corrected
        table beside numbers that are no longer corrected would mislead."""
        from . import experiment_factor as xfac
        assessments = self.experiment_assessments(summary, facet)
        tables: dict = {}
        if assessments:
            tables[f"{self.name}{self.EXPERIMENT_TABLE_SUFFIX}"] = \
                xfac.verdict_table(assessments)
            tables.update(self.corrected_tables(summary, facet, assessments))
        written = []
        for name, table in tables.items():
            path = os.path.join(self.analysis_path, name)
            portable.write_table(table, path, na_rep="NA")
            written.append(path)
        for name in (f"{self.name}{self.EXPERIMENT_TABLE_SUFFIX}",
                     xf.corrected_name(f"{self.name}_Summary.csv"),
                     xf.corrected_name(f"{self.name}_Summary_Facet.csv")):
            if name not in tables:
                try:
                    os.remove(os.path.join(self.analysis_path, name))
                except FileNotFoundError:
                    pass
        return written

    # ------------------------------------------------------------------
    # Phases / windows shared across replicates
    # ------------------------------------------------------------------

    def shared_windows(self):
        """``(windows, labels)`` when every replicate resolves the same facet
        cutoffs, else ``(None, None)``."""
        cutoffs = {tuple(self.experiment_type.resolve_facet_cutoffs(
            self._global(n)) or ()) for n in self.experiment_names}
        if len(cutoffs) != 1:
            return None, None
        only = next(iter(cutoffs))
        if not only:
            return None, None
        windows = list(windowing.facet_windows(only))
        labels = self.experiment_type.phase_labels_for(
            windows, self._global(self.experiment_names[0]))
        return windows, labels

    @staticmethod
    def parse_window(value) -> tuple:
        """A FacetRange CSV cell ("(10, 70)" / "(70, inf)") back to a tuple."""
        if isinstance(value, tuple):
            return value
        inner = str(value).strip().strip("()")
        lo, _, hi = inner.partition(",")
        return (float(lo), float(hi))

    def window_labels(self, facet: pd.DataFrame) -> tuple[list, dict]:
        """Ordered windows present in *facet* and their display labels."""
        windows: list[tuple] = []
        for raw in facet["FacetRange"]:
            w = self.parse_window(raw)
            if w not in windows:
                windows.append(w)
        shared, labels = self.shared_windows()
        if shared is not None and [tuple(w) for w in shared] == windows:
            label_of = dict(zip(windows, labels))
        else:
            label_of = {w: self.experiment_type._minute_label(w)
                        for w in windows}
        return windows, label_of

    # ------------------------------------------------------------------
    # Statistics: pooled per-fly tests + mixed-model companion
    # ------------------------------------------------------------------

    def _metrics(self, columns=()) -> list[str]:
        """The metrics the experiments compare, resolved by the same policy.

        Interaction distances are per replicate config, so they are read off
        the pooled *columns* (``PercentInteracting_<d>``) rather than guessed.
        """
        from .Experiment import stats_metrics
        from . import Parameters
        tt = Parameters.TrackingType[self.tracking_type_name]
        prefix = "PercentInteracting_"
        distances = [str(c)[len(prefix):] for c in columns
                     if str(c).startswith(prefix)]
        if tt == Parameters.TrackingType.DDROPTRACKER:
            return stats_metrics(tt, distances, self.tested_measures())
        return stats_metrics(tt, distances) or ["FinalPI"]

    def tested_measures(self) -> list:
        """The measures a DDrop Project tests: the design's, or the first
        replicate's without a design (the replicates match either way), with
        the first replicate's checkpoints for the default's last one."""
        from . import ddrop
        first = (dict(self._global(self.experiment_names[0]))
                 if self.experiment_names else {})
        design_global = dict(self.design.get("global") or {}) \
            if self.design else {}
        if ddrop.TESTED_KEY in design_global:
            first[ddrop.TESTED_KEY] = design_global[ddrop.TESTED_KEY]
        return ddrop.config_tested(first)

    def _metric_frames(self, summary: pd.DataFrame,
                       facet: pd.DataFrame | None):
        """Yield ``(metric, phase label, data, levels)`` for every metric ×
        phase: *data* is the tidy Treatment/Experiment/Value frame of flies
        with a value and an assigned treatment; *levels* counts the assigned
        treatment levels present before the value filter."""
        frames: list[tuple[str, pd.DataFrame]] = []
        if facet is not None and "FacetRange" in facet.columns:
            windows, label_of = self.window_labels(facet)
            for w in windows:
                mask = facet["FacetRange"].map(self.parse_window) == w
                frames.append((label_of[w], facet[mask]))
        else:
            frames.append(("Whole recording", summary))

        columns = list(summary.columns) if summary is not None else []
        if facet is not None:
            columns += [c for c in facet.columns if c not in columns]
        for metric in self._metrics(columns):
            for label, frame in frames:
                if metric not in frame.columns:
                    continue
                ## fillna: under pandas 3 astype(str) keeps NaN, and a blank
                ## Treatment cell read back from CSV is NaN.
                treatment = frame["Treatment"].fillna("").astype(str).str.strip()
                levels = treatment[treatment != ""].nunique()
                data = pd.DataFrame({
                    "Treatment": treatment,
                    "Experiment": frame.get("Experiment", "one"),
                    "Value": pd.to_numeric(frame[metric], errors="coerce"),
                }).dropna(subset=["Value"])
                yield metric, label, data[data["Treatment"] != ""], levels

    def _design_global(self) -> dict:
        """The design's ``global:`` — project.yaml's when it has a design,
        else the first replicate's (legacy Projects agree on it anyway)."""
        if self.design:
            return dict(self.design.get("global") or {})
        if self.experiment_names:
            return self._global(self.experiment_names[0])
        return {}

    def metric_by_phase(self, summary: pd.DataFrame | None,
                        facet: pd.DataFrame | None, metric: str):
        """The pooled tidy frame of *metric* (Treatment, Phase, Value,
        Experiment) — the same frame the Project's figures are drawn from."""
        from . import comparisons
        if facet is not None and "FacetRange" in facet.columns:
            windows, label_of = self.window_labels(facet)
            return comparisons.tidy_frame(
                facet, metric,
                facet["FacetRange"].map(lambda v: label_of[self.parse_window(v)]),
                [label_of[w] for w in windows])
        if summary is None:
            return None
        return comparisons.tidy_frame(summary, metric, "Whole recording",
                                      ["Whole recording"])

    def headline_results(self, summary: pd.DataFrame | None,
                         facet: pd.DataFrame | None) -> dict:
        """``{metric: results}`` of the Permutation Test policy on the pooled
        flies — shuffled within each replicate, with the mixed model beside
        it — for a type that runs it; else empty (ADR-0017)."""
        from . import comparisons
        if not self.experiment_type.permutation_stats:
            return {}
        columns = list(summary.columns) if summary is not None else []
        if facet is not None:
            columns += [c for c in facet.columns if c not in columns]
        out = {}
        for metric in self._metrics(columns):
            tidy = self.metric_by_phase(summary, facet, metric)
            if tidy is None:
                continue
            res = comparisons.headline_for(
                tidy, metric, self.experiment_type, self._design_global(),
                pooled=self._pooled_phases(tidy, metric))
            if res is not None:
                out[metric] = res
        return out

    # ------------------------------------------------------------------
    # The Experiment factor (experiment_factor.py)
    # ------------------------------------------------------------------

    def metric_assessments(self, tidy: pd.DataFrame | None, metric: str) -> dict:
        """``{phase: Assessment}`` of *metric* on its tidy frame
        (:meth:`metric_by_phase`): whether the experiments differ, and the
        correction. Empty for a Project of one experiment."""
        from . import experiment_factor as xfac
        if tidy is None:
            return {}
        return xfac.assess_tidy(tidy, metric, self.experiment_factor)

    def _pooled_phases(self, tidy, metric) -> frozenset:
        """The phases of *metric* whose statistics leave the replicates out
        of the model: every phase with the option off, and any where the
        experiment cannot be told apart from the treatment."""
        from . import experiment_factor as xfac
        return xfac.pooled_phases(self.metric_assessments(tidy, metric))

    def experiment_assessments(self, summary: pd.DataFrame | None,
                               facet: pd.DataFrame | None) -> list:
        """Every tested metric's :class:`~.experiment_factor.Assessment`, one
        per phase, in the order the statistics list them. Empty when the
        option is off or the Project pools fewer than two experiments: the
        Combined Analysis then reads as it did before the option existed."""
        if not self.experiment_factor:
            return []
        columns = list(summary.columns) if summary is not None else []
        if facet is not None:
            columns += [c for c in facet.columns if c not in columns]
        out = []
        for metric in self._metrics(columns):
            tidy = self.metric_by_phase(summary, facet, metric)
            out += list(self.metric_assessments(tidy, metric).values())
        return out

    def _assessment(self, summary, facet, metric, phase):
        """The Assessment of *metric* in *phase*, or None (option off, or one
        experiment)."""
        if not self.experiment_factor:
            return None
        return self.metric_assessments(
            self.metric_by_phase(summary, facet, metric), metric).get(str(phase))

    def corrected_tables(self, summary: pd.DataFrame | None,
                         facet: pd.DataFrame | None, assessments=None) -> dict:
        """``{file name: frame}`` of the corrected tables: the table the
        statistics and figures are computed on (``_Summary_Facet.csv`` with
        phases, else ``_Summary.csv``), with each measure whose experiments
        differ moved to the average experiment. Empty when none differ."""
        from . import experiment_factor as xfac
        if assessments is None:
            assessments = self.experiment_assessments(summary, facet)
        if not any(a.correction is not None for a in assessments):
            return {}
        name = self._corrected_table_name(facet)
        if facet is not None and "FacetRange" in facet.columns:
            _windows, label_of = self.window_labels(facet)
            phase = facet["FacetRange"].map(lambda v: label_of[self.parse_window(v)])
            return {name: xfac.correct_frame(facet, assessments, phase)}
        phase = pd.Series(xfac.WHOLE, index=summary.index)
        return {name: xfac.correct_frame(summary, assessments, phase)}

    def _corrected_table_name(self, facet) -> str:
        """The corrected table's file name: of the table the statistics and
        figures read, the phases' one when there are phases."""
        phased = facet is not None and "FacetRange" in facet.columns
        return xf.corrected_name(
            f"{self.name}_Summary_Facet.csv" if phased else f"{self.name}_Summary.csv")

    def experiment_lines(self, summary, facet, assessments=None) -> list[str]:
        """The Stats.txt section on the experiments: each measure's test,
        and the warnings. Empty when the option is off or the Project pools
        one experiment."""
        import textwrap
        if assessments is None:
            assessments = self.experiment_assessments(summary, facet)
        if not assessments:
            return []
        corrected = any(a.correction is not None for a in assessments)
        lines = ["", "The experiments (experiment_factor: on)", "-" * 40]
        lines += textwrap.wrap(
            "Each measure's experiment p is the joint F test of the experiment "
            "terms in Value ~ treatment + experiment (the experiment's ANOVA "
            "row). Below 0.05 the experiments differ, and the figures move "
            "each value to the average experiment before pooling (the "
            "experiment's estimated effect, less the average one, taken "
            "away). Whether the treatment's effect differs between "
            "experiments is tested too, and only ever reported as a warning: "
            "the models keep no treatment-by-experiment term.", 72)
        if corrected:
            lines += textwrap.wrap(
                f"The corrected values are in {self._corrected_table_name(facet)}; "
                "the tables as measured are unchanged.", 72)
        lines.append("")
        for a in assessments:
            lines += a.verdict.sentences()
        return lines

    def _headline_stats_lines(self, summary, facet) -> list[str]:
        """Stats.txt body for a type that runs the Permutation Test."""
        from . import comparisons
        results = self.headline_results(summary, facet)
        labels = (list(self.window_labels(facet)[1].values())
                  if facet is not None and "FacetRange" in facet.columns
                  else ["Whole recording"])
        design = comparisons.Design.from_global(self._design_global(), labels)
        lines = comparisons.method_lines(design, project=True,
                                         blocked=self.experiment_factor)
        lines += ["=" * 72, ""]
        for warning in self.warnings:
            lines.append(f"Note: {warning}")
        rows = [(m, r) for m, res in results.items() for r in res["comparisons"]]
        stratified = any(r["factor"] is not None for _m, r in rows)
        if rows:
            ## Columns as wide as their longest cell: genotype names such as
            ## 'Nanchung>Chrimson' run past any fixed width.
            def width(cells, header, least):
                return max([least, len(header)] + [len(c) for c in cells])
            a_cells = [f"{r['a']} (n={r['n_a']})" for _m, r in rows]
            b_cells = [f"{r['b']} (n={r['n_b']})" for _m, r in rows]
            wa, wb = width(a_cells, "A", 18), width(b_cells, "B", 18)
            wp = width([r["phase"] for _m, r in rows], "Phase", 14)
            wc = width([r["comparison"] for _m, r in rows], "Comparison", 24)
            comp = f"{'Comparison':<{wc}} " if stratified else ""
            header = (f"{'Metric':<20} {'Phase':<{wp}} {comp}{'A':<{wa}} "
                      f"{'B':<{wb}} {'diff':>8} {'perm p':>16} {'model p':>10} "
                      f"{'mixed p':>10}")
            lines += [header, "-" * len(header)]
            for (metric, r), a, b in zip(rows, a_cells, b_cells):
                comp = f"{r['comparison']:<{wc}} " if stratified else ""
                perm = comparisons.p_text(r) + ("*" if r["hypothesis"] else "")
                lines.append(
                    f"{metric:<20} {r['phase']:<{wp}} {comp}{a:<{wa}} {b:<{wb}} "
                    f"{r['diff']:>+8.3f} {perm:>16} "
                    f"{comparisons.p_text(r, 'p_param'):>10} "
                    f"{comparisons.p_text(r, 'p_mixed'):>10}")
        one = [(m, r) for m, res in results.items() for r in res["indifference"]]
        if one:
            lines += ["", "Tests against indifference (single treatment level)",
                      "Sign-flip p (headline) beside the one-sample t-test p and",
                      "an intercept-only mixed model (replicate random intercept).",
                      ""]
            treats = [f"{r['treatment']} (n={r['n']})" for _m, r in one]
            wt = max([18] + [len(t) for t in treats])
            wp = max([14] + [len(r["phase"]) for _m, r in one])
            header = (f"{'Metric':<20} {'Phase':<{wp}} {'Treatment':<{wt}} "
                      f"{'mean':>8} {'null':>6} {'sign-flip p':>16} "
                      f"{'t-test p':>10} {'mixed p':>10}")
            lines += [header, "-" * len(header)]
            for (metric, r), treat in zip(one, treats):
                perm = comparisons.p_text(r) + ("*" if r["hypothesis"] else "")
                lines.append(
                    f"{metric:<20} {r['phase']:<{wp}} {treat:<{wt}} "
                    f"{r['mean']:>8.3f} {r['null']:>6g} {perm:>16} "
                    f"{comparisons.p_text(r, 'p'):>10} "
                    f"{comparisons.p_text(r, 'p_mixed'):>10}")
        if any(r["hypothesis"] for _m, r in rows + one):
            lines += ["", "* one-sided, in the direction a Directional "
                          "Hypothesis predicted."]
        fixed = sorted({f"{r['phase']}, {r['comparison']}: "
                        f"{', '.join(r['fixed_replicates'])}"
                        for _m, r in rows if r["fixed_replicates"]})
        if fixed:
            lines += ["", "Replicates holding a single level of a comparison "
                          "(fixed in every shuffle):"]
            lines += [f"  {f}" for f in fixed]
        notes = [n for res in results.values() for n in res["notes"]]
        if notes:
            lines += [""] + [f"Note: {n}" for n in dict.fromkeys(notes)]
        if not rows and not one:
            lines.append("No comparison could be run: no metric had two groups "
                         "of at least two flies, or one treatment with a value "
                         "to test against indifference.")
        lines += self.experiment_lines(summary, facet)
        return lines

    def comparison_rows(self, summary: pd.DataFrame,
                        facet: pd.DataFrame | None) -> list[dict]:
        """One row per metric × phase × treatment pair: pooled Welch/Tukey p
        beside the mixed-model (experiment random intercept) p.

        With the Experiment factor on and two or more experiments, the
        headline is ``p_model``: each pair's contrast in Value ~ experiment +
        treatment (the experiment a fixed effect), robust standard error,
        Holm-adjusted for three or more treatments; it decides
        ``significant``. Where the experiment cannot be told apart from the
        treatment, ``p_model`` is None and the pooled p decides, as it does
        with the option off. ``headline`` names which."""
        from . import experiment_factor as xfac

        n_experiments = summary["Experiment"].nunique() \
            if "Experiment" in summary.columns else 1
        rows: list[dict] = []
        for metric, label, data, _levels in self._metric_frames(summary, facet):
            groups = xfac.test_groups(data)
            if len(groups) < 2:
                continue
            try:
                pairs = xfac.pooled_pairs(groups)
            except Exception:  # noqa: BLE001
                continue
            assessment = self._assessment(summary, facet, metric, label)
            blocked = assessment is not None and assessment.blocked
            model = {}
            if blocked:
                sub = data[data["Treatment"].isin(list(groups))]
                try:
                    model = xfac.model_pairs(sub, list(groups))
                except Exception:  # noqa: BLE001 — reported as "—"
                    model = {}
            for a, b, diff, p_pooled in pairs:
                p_mixed = self._mixed_p(data, a, b) \
                    if n_experiments > 1 else None
                p_model = model.get((a, b)) if blocked else None
                headline = p_model if blocked else p_pooled
                rows.append({
                    "metric": metric, "phase": label,
                    "a": a, "n_a": len(groups[a]),
                    "b": b, "n_b": len(groups[b]),
                    "diff": diff, "p_pooled": p_pooled,
                    "p_model": p_model,
                    "headline": "model" if blocked else "pooled",
                    "significant": bool(headline is not None and headline < 0.05),
                    "p_mixed": p_mixed,
                })
        return rows

    def indifference_rows(self, summary: pd.DataFrame,
                          facet: pd.DataFrame | None) -> list[dict]:
        """With a single treatment level: one row per metric × phase testing
        PI against 0 and Percentage against 0.5 — pooled one-sample t-test
        beside the mixed-model (experiment random intercept) p."""
        from . import experiment_factor as xfac
        from . import indifference

        n_experiments = summary["Experiment"].nunique() \
            if "Experiment" in summary.columns else 1
        rows: list[dict] = []
        for metric, label, data, levels in self._metric_frames(summary, facet):
            if levels != 1:
                continue
            result = indifference.one_sample(data["Value"], metric)
            if result is None:
                continue
            ## With the Experiment factor on, the headline is the average
            ## experiment's mean against the null (experiment a fixed effect).
            assessment = self._assessment(summary, facet, metric, label)
            blocked = assessment is not None and assessment.blocked
            p_model = xfac.model_vs_null(data, result["null"]) if blocked else None
            headline = p_model if blocked else result["p"]
            rows.append({
                "metric": metric, "phase": label,
                "treatment": str(data["Treatment"].iloc[0]), **result,
                "p_model": p_model,
                "headline": "model" if blocked else "pooled",
                "significant": bool(headline is not None and headline < 0.05),
                "p_mixed": (self._mixed_p_vs(data, result["null"])
                            if n_experiments > 1 else None),
            })
        return rows

    @staticmethod
    def _mixed_p(data: pd.DataFrame, a: str, b: str) -> float | None:
        """Treatment p-value from a linear mixed model on the (a, b) subset:
        Value ~ Treatment with a per-Experiment random intercept."""
        from .comparisons import mixed_p_value
        return mixed_p_value(data, a, b)

    @staticmethod
    def _mixed_p_vs(data: pd.DataFrame, null: float) -> float | None:
        """p-value that the mean differs from *null*, from an intercept-only
        linear mixed model on (Value − null) with a per-Experiment random
        intercept — the single-treatment companion of :meth:`_mixed_p`."""
        from .comparisons import mixed_p_vs_null
        return mixed_p_vs_null(data, null)

    def stats_text(self, summary: pd.DataFrame,
                   facet: pd.DataFrame | None) -> str:
        from . import indifference

        bar = "=" * 72
        head = [bar, f"Project statistics — {self.name}",
                f"Experiment type : {self.experiment_type.display_name}",
                f"Replicates      : {len(self.experiment_names)} "
                f"({', '.join(self.experiment_names)})",
                f"Flies (pooled)  : {len(summary)}",
                ""]
        if self.experiment_type.permutation_stats:
            return "\n".join(head + self._headline_stats_lines(summary, facet)) + "\n"
        rows = self.comparison_rows(summary, facet)
        assessments = self.experiment_assessments(summary, facet)
        modelled = bool(assessments)
        if modelled:
            import textwrap
            method = [line for para in (
                "Model p (the headline): each pair's contrast in Value ~ "
                "experiment + treatment, the experiment a fixed effect with no "
                "treatment-by-experiment term, over a heteroscedasticity-robust "
                "HC2 standard error, on a t distribution (Satterthwaite df); "
                "Holm-adjusted for three or more treatments. It alone decides "
                "significance (alpha = 0.05). Where the experiment cannot be "
                "told apart from the treatment it is '—' and the pooled p "
                "decides (see The experiments, below).",
                "Beside it: pooled p, Welch's t-test (two levels) / Tukey HSD "
                "(more) on all flies pooled across replicates; mixed p, a "
                "linear mixed model per pair (treatment fixed, experiment "
                "random intercept).") for line in textwrap.wrap(para, 72)]
            lines = head + method + [bar, ""]
        else:
            lines = head + [
                 "Pooled p: Welch's t-test (two levels) / Tukey HSD (more) on",
                 "all flies pooled across replicates — matches the plots.",
                 "Mixed p: linear mixed model per pair (treatment fixed,",
                 "experiment random intercept) — accounts for between-",
                 "replicate variation. Disagreement between the two indicates",
                 "a batch effect; consult the per-replicate panels.",
                 bar, ""]
        for warning in self.warnings:
            lines.append(f"Note: {warning}")
        if self.warnings:
            lines.append("")

        def p_cell(value):
            return f"{value:.4g}" if value is not None else "—"
        model_head = f"{'model p':>10} " if modelled else ""
        header = (f"{'Metric':<20} {'Phase':<14} {'A':<18} {'B':<18} "
                  f"{'diff':>8} {model_head}{'pooled p':>10} {'mixed p':>10}")
        lines += [header, "-" * len(header)]
        for r in rows:
            mixed = p_cell(r["p_mixed"])
            a = f"{r['a']} (n={r['n_a']})"
            b = f"{r['b']} (n={r['n_b']})"
            model = f"{p_cell(r['p_model']):>10} " if modelled else ""
            lines.append(
                f"{r['metric']:<20} {r['phase']:<14} {a:<18} {b:<18} "
                f"{r['diff']:>+8.3f} {model}{r['p_pooled']:>10.4g} {mixed:>10}")

        one_rows = self.indifference_rows(summary, facet)
        if one_rows:
            lines += ["", "Tests against indifference (single treatment level)"]
            if modelled:
                lines += ["Model p (the headline): the mean of the experiments'",
                          "means against the same value (experiment a fixed",
                          "effect, HC2 standard error, Satterthwaite df)."]
            lines += [f"Pooled p: {indifference.TEST_NAME} of PI against 0 and",
                      "Percentage against 0.5 (50%). Mixed p: intercept-only",
                      "mixed model (experiment random intercept) against the",
                      "same value.", ""]
            header = (f"{'Metric':<20} {'Phase':<14} {'Treatment':<18} "
                      f"{'mean':>8} {'null':>6} {model_head}{'pooled p':>10} "
                      f"{'mixed p':>10}")
            lines += [header, "-" * len(header)]
            for r in one_rows:
                mixed = p_cell(r["p_mixed"])
                treat = f"{r['treatment']} (n={r['n']})"
                model = f"{p_cell(r['p_model']):>10} " if modelled else ""
                lines.append(
                    f"{r['metric']:<20} {r['phase']:<14} {treat:<18} "
                    f"{r['mean']:>8.3f} {r['null']:>6g} {model}{r['p']:>10.4g} "
                    f"{mixed:>10}")
        lines += self.experiment_lines(summary, facet, assessments)
        lines += self._appendix(summary)[0]
        return "\n".join(lines) + "\n"

    def _appendix(self, summary) -> tuple[list, dict]:
        """The type's analyses beyond the per-metric tests (DDrop,
        ADR-0023); a failure is reported in the text, never raised."""
        try:
            return self.experiment_type.project_analysis_appendix(self, summary)
        except Exception as err:  # noqa: BLE001
            return [f"Warning: could not run the {self.experiment_type.display_name} "
                    f"analyses: {err}"], {}

    # ------------------------------------------------------------------
    # AI narrative (same contract as the per-experiment AI Summary)
    # ------------------------------------------------------------------

    _AI_SUMMARY_MARKER = "[AI Summary] "

    def _ai_summary_path(self) -> str:
        return os.path.join(self.analysis_path, f"{self.name}_AI_Summary.txt")

    def read_ai_summary(self):
        try:
            with open(self._ai_summary_path(), encoding="utf-8") as handle:
                text = handle.read().strip()
        except OSError:
            return None
        if not text:
            return None
        first, _, rest = text.partition("\n")
        if first.startswith(self._AI_SUMMARY_MARKER):
            return first[len(self._AI_SUMMARY_MARKER):].strip(), rest.strip()
        return None, text

    def write_ai_summary(self, text: str, provider: str, model: str) -> str:
        """Persist *text* with a provenance first line; returns the path.

        Also writes the fixed-name ``ai_narrative.md`` companion beside it,
        so the prose is greppable across a tree of projects without knowing
        any of their names."""
        from datetime import datetime as _dt

        from .ai.narrative import write_narrative_md

        stamp = _dt.now().strftime("%Y-%m-%d %H:%M")
        path = self._ai_summary_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(f"{self._AI_SUMMARY_MARKER}{provider} {model}, "
                         f"{stamp}\n\n{text.strip()}\n")
        write_narrative_md(
            self.analysis_path, title=self.name,
            level=f"Project ({len(self.experiment_names)} replicates pooled)",
            provider=provider, model=model, stamp=stamp, text=text,
            context=[("Experiment type",
                      getattr(self.experiment_type, "display_name", "")),
                     ("Replicates", ", ".join(self.experiment_names)),
                     ("Directory", str(self.project_directory))],
        )
        return path

    def delete_ai_summary(self) -> None:
        from .ai.narrative import delete_narrative_md

        try:
            os.remove(self._ai_summary_path())
        except FileNotFoundError:
            pass
        delete_narrative_md(self.analysis_path)

    def ai_prompt(self) -> str:
        if self.experiment_type.permutation_stats and self.experiment_factor:
            stats = (
                "The statistics table's headline is the permutation p, with "
                "labels shuffled within each replicate so a replicate effect "
                "cannot pose as a treatment effect; the Welch and linear "
                "mixed-model p-values beside it are context — say whether "
                "they agree, and comment on consistency across the "
                "replicates table.")
        elif self.experiment_type.permutation_stats:
            stats = (
                "The statistics table's headline is the permutation p, with "
                "labels shuffled among every replicate's flies (the "
                "experiment is not treated as a factor); the Welch and linear "
                "mixed-model p-values beside it are context — say whether "
                "they agree, and comment on consistency across the "
                "replicates table.")
        elif self.experiment_factor and len(self.experiment_names) > 1:
            stats = (
                "The statistics table's headline is the model p, with each "
                "experiment a fixed effect so a replicate effect cannot pose "
                "as a treatment effect; the pooled per-fly p and the linear "
                "mixed-model p beside it are context — say whether they "
                "agree, and comment on consistency across the replicates "
                "table.")
        else:
            stats = (
                "The statistics table shows both pooled per-fly tests and a "
                "linear mixed model whose p-values account for between-"
                "replicate variation — comment on their agreement or "
                "disagreement, and on consistency across the replicates "
                "table.")
        if self.experiment_factor and len(self.experiment_names) > 1:
            stats += (
                " The table 'The experiments' says, for each measure, whether "
                "the experiments differ; where they do, the figures were "
                "corrected to the average experiment before pooling. Report "
                "any warning that the treatment's effect differs between "
                "experiments.")
        return self.experiment_type.ai_summary_prompt() + (
            "\n\nProject context: this is a PROJECT-level report combining "
            f"{len(self.experiment_names)} replicate experiments of the same "
            "design; flies are pooled by treatment across replicates. " + stats)

    def generate_ai_summary(self, provider: str, model: str | None = None) -> str:
        from .ai import build_payload, get_summarizer
        summarizer = get_summarizer(provider, model=model)
        payload = build_payload(self)
        text = summarizer.summarize(payload, self.ai_prompt())
        self.write_ai_summary(text, summarizer.display_name, summarizer.model)
        return text

    def render_figures(self, formats=("svg",)) -> list[str]:
        """Write the pooled publication figures to ``figures/`` straight from
        ``plot_specs.yaml`` — the headless equivalent of the Plot Editor's
        save buttons. Returns the written paths. With the Experiment factor
        on, a figure whose experiments differ is drawn corrected, as the
        Plot Editor and the Project Report draw it."""
        from . import pubfigures as pf

        summary, facet, _excluded, missing = self.combined_frames()
        if facet is None:
            raise ValueError(self.no_phase_summaries_message(summary, missing))
        windows, label_of = self.window_labels(facet)
        specs = pf.load_project_specs(self.project_directory)
        region1 = next(iter((self.design.get("counting_regions") or [])), None) \
            or (next(iter(self.configs[self.experiment_names[0]]
                          .get("counting_regions") or {}), "region 1")
                if self.experiment_names else "region 1")
        out_dir = os.path.join(self.project_directory, pf.FIGURES_DIRNAME)
        written: list[str] = []
        for plot_id, info in pf.plot_types_for(facet.columns).items():
            spec = specs.plots.get(plot_id) or pf.default_spec(plot_id, region1)
            style = specs.style_for(spec)
            df = pf.faceted_data_from_combined(
                facet, info["metric"], [label_of[w] for w in windows],
                lambda v: label_of[self.parse_window(v)],
                self.experiment_type, self._design_global(),
                experiment_factor=self.experiment_factor)
            g = pf.build_ggplot(df, spec, style)
            for fmt in formats:
                path = os.path.join(out_dir, f"{plot_id}.{fmt}")
                pf.save_ggplot(g, path, style)
                written.append(path)
        return written

    # ------------------------------------------------------------------
    # Project Report
    # ------------------------------------------------------------------

    def _pub_figure_blocks(self, facet: pd.DataFrame | None, _m) -> list:
        """The pooled publication figures as report blocks, rendered by the
        same Spec/Style system the Plot Editor saves (ADR-0005)."""
        import io

        from PIL import Image

        from . import pubfigures as pf

        if facet is None:
            return []
        windows, label_of = self.window_labels(facet)
        specs = pf.load_project_specs(self.project_directory)
        region1 = next(iter(self.configs[self.experiment_names[0]]
                            .get("counting_regions") or {}), "region 1")
        blocks = []
        for plot_id, info in pf.plot_types_for(facet.columns).items():
            spec = specs.plots.get(plot_id) or pf.default_spec(plot_id, region1)
            style = specs.style_for(spec)
            try:
                df = pf.faceted_data_from_combined(
                    facet, info["metric"],
                    [label_of[w] for w in windows],
                    lambda v: label_of[self.parse_window(v)],
                    self.experiment_type, self._design_global(),
                    experiment_factor=self.experiment_factor)
                g = pf.build_ggplot(df, spec, style)
                png = pf.render_png_bytes(g, style, dpi=200)
                w, h = Image.open(io.BytesIO(png)).size
                caption = (f"All flies pooled across "
                           f"{len(self.experiment_names)} replicates; "
                           "styled by the project's plot_specs.yaml.")
                verdict = pf.experiment_caption(df, spec)
                if verdict:
                    caption += " " + verdict
                blocks.append(_m.Figure(
                    data=png, fmt="png", width_in=w / 200, height_in=h / 200,
                    title=info["display"], caption=caption))
            except Exception:  # noqa: BLE001
                continue
        return blocks

    def build_report_model(self, qc_cutoff: float = 0.9,
                           include_ai_summary: bool = True):
        from labkit.report import Report
        from labkit.report import model as _m

        summary, facet, excluded, missing = self.combined_frames()
        if summary is None:
            raise ValueError(
                "No replicate has a saved analysis yet — run the experiments "
                f"first (missing: {', '.join(missing)}).")

        report = Report(self.name)
        factors = ";  ".join(f"{k}: {', '.join(v)}"
                             for k, v in self.design_factors.items()) or "—"
        metadata = [
            ("Experiment type", self.experiment_type.display_name),
            ("Design factors", factors),
            ("Replicates", f"{summary['Experiment'].nunique()} "
                           f"({', '.join(sorted(summary['Experiment'].unique()))})"),
            ("Flies (pooled)", str(len(summary))),
            ("Project", self.project_directory),
        ]
        status: list = []
        if missing:
            status.append(_m.StatusLine(
                f"{len(missing)} replicate(s) not analyzed: "
                f"{', '.join(missing)}", _m.Level.ERROR))
        if "LowMovementFlag" in summary.columns:
            per_exp = summary.groupby("Experiment")["LowMovementFlag"].agg(
                ["sum", "count"])
            bad = [str(n) for n, row in per_exp.iterrows()
                   if row["count"] and row["sum"] / row["count"] > 0.5]
            if bad:
                status.append(_m.StatusLine(
                    f"Potential issue: >50% low-movement flies in "
                    f"{', '.join(bad)}", _m.Level.ERROR))
            else:
                status.append(_m.StatusLine(
                    f"Low movement: {int(per_exp['sum'].sum())}/"
                    f"{int(per_exp['count'].sum())} pooled flies flagged",
                    _m.Level.WARN if per_exp["sum"].sum() else _m.Level.OK))
        report.add(_m.Cover(self.name, "Project Report", metadata=metadata,
                            status=status or None))

        if self.notes:
            report.add(_m.Heading("Notes", level=2))
            report.add(_m.Paragraph(self.notes))

        if include_ai_summary:
            saved = self.read_ai_summary()
            if saved:
                provenance, body = saved
                report.add(_m.SectionDivider("AI Narrative"))
                if provenance:
                    report.add(_m.Paragraph(f"Generated by {provenance}. The "
                                            "narrative summarizes the "
                                            "pipeline's numbers; it performs "
                                            "no analysis of its own."))
                for para in body.split("\n\n"):
                    if para.strip():
                        report.add(_m.Paragraph(para.strip()))

        report.add(_m.SectionDivider("Combined Analysis"))
        intro = self.experiment_type.report_intro()
        if intro:
            report.add(_m.Paragraph(intro))
        report.add(_m.Paragraph(
            f"Flies from {summary['Experiment'].nunique()} replicate "
            "experiments are pooled by treatment. Every replicate shares the "
            "design factors exactly (validated at load); each replicate's "
            "exclusions and flags were applied before pooling."))
        assessments = self.experiment_assessments(summary, facet)
        if assessments:
            report.add(_m.Paragraph(
                "Each experiment is a factor (project.yaml's experiment_factor "
                "is on): every statistic below has the experiment in its model "
                "as a fixed effect, and each measure is tested for a "
                "difference between the experiments. Where they differ "
                "(p < 0.05), the figures move each value to the average "
                "experiment before pooling; each figure's caption says which."))
        for warning in self.warnings:
            report.add(_m.Paragraph(f"Note: {warning}"))

        for block in self._pub_figure_blocks(facet, _m):
            report.add(block)

        if self.experiment_type.permutation_stats:
            from . import comparisons
            from .report_figures import permutation_tables
            labels = (list(self.window_labels(facet)[1].values())
                      if facet is not None and "FacetRange" in facet.columns
                      else ["Whole recording"])
            for block in permutation_tables(
                    self.headline_results(summary, facet), project=True,
                    design=comparisons.Design.from_global(
                        self._design_global(), labels),
                    blocked=self.experiment_factor):
                report.add(block)
        def p_cell(value):
            return f"{value:.4g}" if value is not None else "—"
        modelled = bool(assessments)
        rows, levels = [], []
        for r in ([] if self.experiment_type.permutation_stats
                  else self.comparison_rows(summary, facet)):
            cells = [r["metric"], r["phase"],
                     f"{r['a']} (n={r['n_a']})",
                     f"{r['b']} (n={r['n_b']})",
                     f"{r['diff']:+.3f}"]
            if modelled:
                cells.append(p_cell(r["p_model"]))
            rows.append(cells + [f"{r['p_pooled']:.4g}", p_cell(r["p_mixed"])])
            levels.append(_m.Level.OK if r["significant"] else None)
        if rows and modelled:
            report.add(_m.Table(
                columns=["Metric", "Phase", "Group A", "Group B",
                         "Mean diff (B − A)", "Model p", "Pooled p", "Mixed p"],
                rows=rows, row_levels=levels,
                title="Statistical comparisons (experiment as a factor)",
                caption="Model p: the headline — each pair's contrast in "
                        "Value ~ experiment + treatment (the experiment a "
                        "fixed effect), over a heteroscedasticity-robust "
                        "standard error, Holm-adjusted for three or more "
                        "treatments; it alone decides significance (α = 0.05, "
                        "highlighted). '—': the experiment cannot be told "
                        "apart from the treatment there, and the pooled p "
                        "decides. Pooled p: Welch/Tukey on all flies. Mixed "
                        "p: linear mixed model per pair with a per-experiment "
                        "random intercept. No correction across phases or "
                        "metrics. Full text in the _Stats.txt output."))
        elif rows:
            report.add(_m.Table(
                columns=["Metric", "Phase", "Group A", "Group B",
                         "Mean diff (B − A)", "Pooled p", "Mixed p"],
                rows=rows, row_levels=levels,
                title="Statistical comparisons (pooled + mixed model)",
                caption="Pooled p: Welch/Tukey on all flies (matches the "
                        "figures). Mixed p: linear mixed model per pair with "
                        "a per-experiment random intercept. α = 0.05 on the "
                        "pooled test; no multiplicity correction. Full text "
                        "in the _Stats.txt output."))

        try:
            for block in self.experiment_type.project_report_sections(self, summary):
                report.add(block)
        except Exception:  # noqa: BLE001 — the rest of the report stands
            import matplotlib.pyplot as _plt
            _plt.close("all")

        from . import indifference
        from .report_figures import indifference_table

        one_rows, one_levels = [], []
        for r in ([] if self.experiment_type.permutation_stats
                  else self.indifference_rows(summary, facet)):
            cells = [r["metric"], r["phase"],
                     f"{r['treatment']} (n={r['n']})",
                     f"{r['mean']:.3f}", indifference.null_label(r["metric"]),
                     f"{r['diff']:+.3f}"]
            if modelled:
                cells.append(p_cell(r["p_model"]))
            one_rows.append(cells + [f"{r['p']:.4g}", p_cell(r["p_mixed"])])
            one_levels.append(_m.Level.OK if r["significant"] else None)
        if one_rows:
            report.add(indifference_table(one_rows, one_levels, mixed=True,
                                          model=modelled))
        for block in self._experiment_blocks(assessments, _m):
            report.add(block)

        report.add(_m.SectionDivider("Replicates"))
        rep_rows, rep_levels = [], []
        windows, label_of = (self.window_labels(facet) if facet is not None
                             else ([], {}))
        primary = windows[1] if len(windows) >= 2 else \
            (windows[0] if windows else None)
        for name in self.experiment_names:
            st = self.experiment_status(name)
            headline = ""
            if facet is not None and primary is not None \
                    and "FinalPI" in facet.columns:
                sub = facet[(facet["Experiment"] == name)
                            & (facet["FacetRange"].map(self.parse_window)
                               == primary)]
                parts = []
                for treat, g in sub.groupby(
                        sub["Treatment"].astype(str).str.strip(), sort=False):
                    vals = pd.to_numeric(g["FinalPI"], errors="coerce").dropna()
                    if len(vals):
                        parts.append(f"{treat} {vals.mean():+.2f}")
                headline = ";  ".join(parts)
            flagged = st["flagged"]
            flies = st["flies"] or 0
            rep_rows.append([
                name,
                str(flies) if st["analyzed"] else "not analyzed",
                format_excluded_cell(st),
                str(flagged) if flagged is not None else "—",
                headline or "—",
                "yes" if st["report"] else "no",
            ])
            level = None
            if not st["analyzed"] or st["stale"]:
                level = _m.Level.ERROR
            elif flagged is not None and flies and flagged / flies > 0.5:
                level = _m.Level.WARN
            rep_levels.append(level)
        report.add(_m.Table(
            columns=["Experiment", "Flies", "Excluded", "Low-movement",
                     f"PI ({label_of.get(primary, 'primary')})" if primary
                     else "PI", "Report"],
            rows=rep_rows, row_levels=rep_levels,
            title="Per-replicate summary",
            caption="Flies counted after each replicate's own exclusion "
                    "(removals by the experimenter shown in brackets); amber "
                    "rows have >50% low-movement flies; red rows are not "
                    "analyzed, or were analyzed before their removals were "
                    "declared; each replicate has its own full report in its "
                    "directory."))

        ## Every Excluded Fly in the Project, named with its reason (ADR-0010).
        ## A removal no reader can see is indistinguishable from data quietly
        ## going missing.
        for block in self._exclusion_blocks(excluded, _m):
            report.add(block)
        return report

    def _experiment_blocks(self, assessments, _m) -> list:
        """The report's table of each measure's verdict on the experiments,
        and the warnings where the treatment's effect differs between them.
        Nothing when the option is off or the Project pools one experiment."""
        if not assessments:
            return []
        rows, levels = [], []
        for a in assessments:
            v = a.verdict
            rows.append([a.metric, a.phase,
                         f"{v.p:.4g}" if v.p is not None else "—",
                         "yes" if v.differ else "no",
                         f"{v.interaction_p:.4g}" if v.interaction_p is not None else "—",
                         v.why_not or ("figures corrected" if v.differ
                                       else "pooled as measured")])
            levels.append(_m.Level.WARN if v.interaction else None)
        blocks = [_m.Table(
            columns=["Metric", "Phase", "Experiment p", "Corrected",
                     "Treatment × experiment p", "Note"],
            rows=rows, row_levels=levels, title="The experiments",
            caption="Experiment p: whether the experiments differ, the joint "
                    "test of the experiment in Value ~ treatment + experiment. "
                    "Below 0.05 the figures move each value to the average "
                    "experiment before pooling, and the corrected values are "
                    "written beside the Combined Analysis tables. Treatment × "
                    "experiment p: whether the treatment's effect differs "
                    "between experiments — a warning only (amber), never part "
                    "of the model.")]
        for a in assessments:
            if a.verdict.warning():
                blocks.append(_m.Paragraph(
                    f"Warning — {a.verdict.measure}: {a.verdict.warning()}"))
        return blocks

    def _exclusion_blocks(self, excluded, _m) -> list:
        """The Project-level exclusion audit: one table naming every fly the
        replicates excluded, with the reason each left the analysis. A
        sentence when there were none — absence never needs interpreting, the
        same rule that writes ``_Excluded.csv`` even when empty."""
        if excluded is None or not len(excluded):
            return [_m.Paragraph(
                "No flies were excluded in any replicate: no regions were "
                "removed by the experimenter, and no fly failed an automatic "
                "criterion.")]
        columns = ["Experiment", "Fly", "Region", "Treatment", "Reason"]
        rows = []
        for _, row in excluded.iterrows():
            reason = row.get("Reason")
            if reason is None or (isinstance(reason, float) and pd.isna(reason)):
                ## Written before the Reason column existed (ADR-0010): say so
                ## rather than migrating the file or implying a cause.
                reason = "(not recorded)"
            rows.append([str(row.get("Experiment", "")),
                         str(row.get("Name", "")),
                         str(row.get("TrackingRegion", "")),
                         str(row.get("Treatment", "")),
                         str(reason)])
        n_removed = _removal_rows(excluded)
        lead = f"{len(rows)} fly(ies) were excluded across the Project"
        if n_removed:
            lead += (f", {n_removed} of them removed by the experimenter "
                     f"(death, escape, an empty well)")
        lead += (". Excluded flies are absent from every figure, statistic and "
                 "summary CSV above.")
        return [
            _m.Paragraph(lead),
            _m.Table(columns=columns, rows=rows, title="Excluded flies",
                     caption="Every fly excluded in any replicate, with the "
                             "reason it left the analysis population."),
        ]

    def create_report(self, backend: str = "reportlab",
                      qc_cutoff: float = 0.9) -> str:
        from labkit.report import render_with_markdown
        model = self.build_report_model(qc_cutoff=qc_cutoff)
        ext = {"reportlab": "pdf"}.get(backend, "pdf")
        out_path = os.path.join(self.project_directory,
                                f"{self.name}_report.{ext}")
        ## A Markdown copy of the same model goes beside the PDF.
        return render_with_markdown(model, out_path, backend=backend)
