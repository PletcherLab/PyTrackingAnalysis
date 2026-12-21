"""The steps of an Experiment Script, for the visual Script Editor and its runner.

Each action is a :class:`Action` with:

* a ``key`` (how it's referenced in the saved YAML),
* a ``title`` / ``description`` / ``category`` / ``icon_name`` for the UI,
* a ``params`` list of :class:`ParamSpec` describing the inspector form,
* a ``validate`` callable returning a list of error strings, and
* an ``execute`` callable that runs the action against a :class:`RunContext`.

A new step is registered in :func:`_build_actions`, and lands in :data:`ACTIONS`.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any, Callable

import pandas as pd

from labkit.ui.theme import Category
from labkit.worker import capture_figures


# ---------------------------------------------------------------------------
# Parameter specs
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ParamSpec:
    """Describes one parameter of an action.

    ``kind`` picks the inspector widget, and the kind of value the check
    before a run accepts:

    * ``"string"`` → QLineEdit; text
    * ``"int"``    → QSpinBox; a whole number
    * ``"float"``  → QDoubleSpinBox; a number, within ``min`` and ``max``
    * ``"bool"``   → QCheckBox; true or false
    * ``"choice"`` → QComboBox (requires ``choices``); one of the choices
    * ``"path"``   → QLineEdit + browse button; text
    * ``"list"``   → QLineEdit (comma-separated); a list, or text with commas
    * ``"multilist"`` → a checkable list; a list, or text with commas
    """

    name: str
    kind: str
    label: str
    default: Any = None
    help: str = ""
    choices: tuple[str, ...] | None = None
    min: float | None = None
    max: float | None = None
    # Name of a sibling bool param that must be True for this widget to be
    # enabled in the inspector. When the controller is False the widget is
    # greyed out; the saved value is still preserved so toggling the
    # controller back on restores it.
    enabled_when: str | None = None
    #: A step cannot run without it: blank (no value, empty text, an empty
    #: list) is refused by the check before a run.
    required: bool = False


#: The kinds whose value is text, or a list of it. A null value (``path:``
#: with nothing after it) is blank for these; for the others it is a value of
#: the wrong kind.
_TEXT_KINDS = ("string", "path", "list", "multilist")


def _is_blank(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, (list, tuple)):
        return not any(item is not None and str(item).strip() for item in value)
    return False


def _range_problem(spec: ParamSpec, value: float) -> str:
    """A number outside its range, in the words the quality filter's own
    check used before every setting was checked ("min_high_quality must be
    between 0 and 1"), which the Hub's Validate YAMLs shows."""
    low, high = spec.min, spec.max
    if (low is None or value >= low) and (high is None or value <= high):
        return ""
    if low is not None and high is not None:
        return f"{spec.label} must be between {low:g} and {high:g}"
    if low is not None:
        return f"{spec.label} must be at least {low:g}"
    return f"{spec.label} must be at most {high:g}"


def _value_problem(spec: ParamSpec, params: dict) -> str:
    """What is wrong with *spec*'s value in *params*, or ``""``: a value of
    the wrong kind, a choice not among the choices, a number out of range, or
    a required value left blank (decision 3 of the Lab Hub's batch plan)."""
    label = f"'{spec.label}'"
    given = spec.name in params
    value = params.get(spec.name)
    if not given or (value is None and spec.kind in _TEXT_KINDS):
        blank = _is_blank(value if given else spec.default)
        return f"{label} is required" if spec.required and blank else ""
    kind = spec.kind
    if kind == "bool":
        if not isinstance(value, bool):
            return f"{label} must be true or false, not {value!r}"
    elif kind in ("int", "float"):
        whole = kind == "int"
        number = int if whole else (int, float)
        if isinstance(value, bool) or not isinstance(value, number):
            what = "a whole number" if whole else "a number"
            return f"{label} must be {what}, not {value!r}"
        problem = _range_problem(spec, value)
        if problem:
            return problem
    elif kind == "choice":
        choices = tuple(spec.choices or ())
        if not isinstance(value, str) or value not in choices:
            return f"{label} must be one of {', '.join(choices)}, not {value!r}"
    elif kind in ("string", "path"):
        if not isinstance(value, str):
            return f"{label} must be text, not {value!r}"
    elif kind in ("list", "multilist"):
        items = value if isinstance(value, (list, tuple)) else [value]
        if any(isinstance(item, (bool, dict, list, tuple)) for item in items):
            return (f"{label} must be a list, or items separated by commas, "
                    f"not {value!r}")
    if spec.required and _is_blank(value):
        return f"{label} is required"
    return ""


# ---------------------------------------------------------------------------
# RunContext and Action
# ---------------------------------------------------------------------------

@dataclass
class RunContext:
    """State threaded through a script run.

    ``exp`` is set by :func:`load_experiment` and reused by subsequent
    actions. ``log`` receives plain text so the caller (the Hub) can route it
    to the :class:`OutputLog`.
    """

    project_dir: Any = None  # Path-ish
    exp: Any = None  # pytrackinganalysis.Experiment.Experiment | None
    log: Callable[[str], None] = lambda _msg: None
    #: Takes each figure a plot step draws (the Hub's :class:`PlotDock`), or
    #: ``None`` when nobody is watching: a Project Script's replicates, a
    #: Batch Run. Then the step saves the figure into the experiment's
    #: ``analysis/``, as :meth:`Experiment.save_plots` does, and closes it.
    figure: Callable[[str, Any], None] | None = None
    #: The experiments a filter step left trackers out of in this run. The
    #: runner lifts their filters when the script ends.
    filtered: list = field(default_factory=list)


@dataclass
class Action:
    key: str
    title: str
    description: str
    category: Category
    icon_name: str
    params: tuple[ParamSpec, ...]
    validate_fn: Callable[[dict, str | None], list[str]] | None = None
    execute_fn: Callable[[dict, RunContext], None] | None = None
    # Tracking types this action is relevant for. ``None`` means "any" — used
    # by Palette.set_experiment_type to hide actions that don't apply to the
    # currently-loaded tracking type, and by the runner to skip such a step.
    applicable_types: tuple[str, ...] | None = None
    #: Settings this step once had and reads no longer. A script saved with
    #: one still passes the check, and the run ignores the value.
    retired_params: tuple[str, ...] = ()

    def validate(self, params: dict | None, experiment_type: str | None = None) -> list[str]:
        """Every problem with *params* (a step's ``params:``, ``None`` when
        left empty): a setting the step does not know, a value of the wrong
        kind or outside its choices, a required value left blank, and the
        step's own check."""
        if params is None:
            params = {}
        if not isinstance(params, dict):
            return [f"its settings must be written as 'name: value' under "
                    f"'params:', not as {type(params).__name__} {params!r}"]
        own = self.validate_fn(params, experiment_type) if self.validate_fn else []
        known = [spec.name for spec in self.params]
        errs = [f"unknown setting {str(name)!r}"
                + (f" (its settings: {', '.join(known)})" if known
                   else " (it has no settings)")
                for name in params
                if name not in known and name not in self.retired_params]
        for spec in self.params:
            problem = _value_problem(spec, params)
            ## The step's own check speaks for a setting it checks itself.
            if problem and not any(e.startswith(f"'{spec.label}'") for e in own):
                errs.append(problem)
        return errs + list(own)

    def applies_to(self, experiment_type: str | None) -> bool:
        """Return True if this action should appear in the palette for *experiment_type*."""
        if self.applicable_types is None or experiment_type is None:
            return True
        return experiment_type in self.applicable_types

    def execute(self, params: dict | None, ctx: RunContext) -> None:
        if self.execute_fn is None:
            raise NotImplementedError(f"Action {self.key!r} has no execute function")
        params = params or {}
        # Merge defaults so downstream code can rely on every spec'd key existing.
        merged: dict[str, Any] = {}
        for spec in self.params:
            if spec.name in params:
                merged[spec.name] = params[spec.name]
            elif spec.default is not None:
                merged[spec.name] = spec.default
        self.execute_fn(merged, ctx)


# ---------------------------------------------------------------------------
# Reading a step as written
# ---------------------------------------------------------------------------

def step_shape_problem(step: Any) -> str:
    """Why *step* cannot be read as a step at all, or ``""``. A step is a
    mapping, ``{action: <id>, params: {...}}``; a bare ``- run_qc`` is not."""
    if isinstance(step, dict):
        return ""
    return (f"it is not a mapping: {step!r}. Write it as 'action: <step>', "
            "with its settings under 'params:'")


def step_params(step: dict) -> Any:
    """A step's settings as written: its ``params:``, or ``{}`` when the key
    is missing or left empty (YAML null). Every reader of a step takes its
    settings through here, so the editor, the check and the run agree."""
    params = step.get("params")
    return {} if params is None else params


# ---------------------------------------------------------------------------
# Helpers reused by actions
# ---------------------------------------------------------------------------

#: The label of every step's ``cutoffs`` setting.
_CUTOFFS_LABEL = "cutoffs (minutes, comma-sep)"


def _parse_cutoffs(s: Any) -> tuple[int, ...] | None:
    """A step's ``cutoffs`` as minutes, or ``None`` when blank: no value, an
    empty text, or an empty list (what the Inspector writes for a blank
    field). Blank means the experiment's own windows."""
    if s is None:
        return None
    if isinstance(s, (list, tuple)):
        values = tuple(int(x) for x in s
                       if not (x is None or (isinstance(x, str) and not x.strip())))
    else:
        values = tuple(int(x.strip()) for x in str(s).split(",") if x.strip())
    return values or None


def _require_exp(ctx: RunContext, action: str) -> None:
    if ctx.exp is None:
        raise RuntimeError(
            f"{action}: no experiment loaded — add a 'Load experiment' step first."
        )


def _step_cutoffs_refusal(exp: Any) -> str:
    """Why a step's own ``cutoffs`` must not be used on *exp*, or ``""``
    (decision 12 of the Lab Hub's batch plan): they are used only for a lone
    experiment whose type has time windows."""
    experiment_type = getattr(exp, "experiment_type", None)
    if experiment_type is not None and not getattr(experiment_type, "has_phases", True):
        name = getattr(experiment_type, "display_name", "this type of")
        return f"a {name} has no time windows"
    folder = getattr(exp, "project_directory", None)
    if folder:
        from .. import project as prj

        if prj.is_project_dir(os.path.dirname(os.path.abspath(str(folder)))):
            return ("this replicate is in a Project, which analyses every "
                    "replicate in the windows its config states")
    return ""


def _resolve_facet_cutoffs(params: dict, ctx: RunContext,
                           step: str = "step") -> tuple[int, ...] | None:
    """Return cutoffs to pass to a faceted method, or ``None`` for flat.

    ``params['facet']`` controls whether facets are used at all. When facet is
    on, the experiment's own windows are used, unless the step states
    ``cutoffs`` for a lone experiment whose type has windows; anywhere else
    the step's cutoffs are ignored, with a line in the log (decision 12).
    Returns ``None`` when facet is off, or when facet is on but no cutoffs
    are available anywhere — caller is responsible for falling back to flat
    behaviour.
    """
    if not bool(params.get("facet", False)):
        return None
    configured = getattr(ctx.exp, "facet_cutoffs", None)
    configured = tuple(configured) if configured is not None else None
    cutoffs = _parse_cutoffs(params.get("cutoffs"))
    if cutoffs is None:
        return configured
    refusal = _step_cutoffs_refusal(ctx.exp)
    if refusal:
        ctx.log(f"[{step}] the step's cutoffs {list(cutoffs)} are ignored: "
                f"{refusal}.")
        return configured
    return cutoffs


def load_experiment_path(value: Any, folder: Any) -> str:
    """Where a Load experiment step whose ``path`` is *value* loads from, for
    a script run in *folder*.

    Blank or ``.`` is *folder* itself. A relative path is read from *folder*,
    with ``/`` or ``\\`` (a path written on another computer); an absolute
    path is taken as it is. A script's paths are relative to the experiment's
    folder, never to the folder the program was started in.
    """
    from .. import layout

    raw = str(value or "").strip()
    base = str(folder) if folder else "."
    if raw in ("", "."):
        return base
    return layout.resolve_data_folder(base, raw)


# ---------------------------------------------------------------------------
# Script filters (decision 13 of the Lab Hub's batch plan)
# ---------------------------------------------------------------------------

def _filter_candidates(ctx: RunContext) -> dict:
    """The experiment's trackers that no filter step of this run has left
    out yet."""
    left_out = getattr(ctx.exp, "script_filters", None) or {}
    return {key: tracker for key, tracker in ctx.exp.arena.trackers.items()
            if key not in left_out}


def _leave_out(ctx: RunContext, keep: dict, dropped: dict, nothing_left: str) -> None:
    """Leave *dropped* (``{tracker: why}``) out of the rest of the script.

    They are excluded the way a removed region is, so every summary, figure,
    statistic and ``_Excluded.csv`` says so ("Script filter: why"), and the
    report counts them. A filter that would keep nothing stops the script
    with *nothing_left*. The runner lifts the filter when the script ends.
    """
    if not keep:
        raise ValueError(nothing_left)
    exp = ctx.exp
    exclude = getattr(exp, "exclude_for_script", None)
    if exclude is None:
        ## An experiment object with no exclusion list of its own: its
        ## tracker collection is all there is to narrow.
        exp.arena.set_trackers(keep)
        return
    exclude(dropped)
    if not any(seen is exp for seen in ctx.filtered):
        ctx.filtered.append(exp)


# ---------------------------------------------------------------------------
# Executors
# ---------------------------------------------------------------------------

def _exec_load_experiment(params: dict, ctx: RunContext) -> None:
    from .. import Experiment as ExperimentMod

    path = load_experiment_path(params.get("path"), ctx.project_dir)
    force = bool(params.get("force_preprocessing", False))
    ctx.log(f"[load_experiment] {path} (force={force})")
    ctx.exp = ExperimentMod.Experiment(path, force_preprocessing=force)
    ctx.log(str(ctx.exp))


def _exec_filter_by_quality(params: dict, ctx: RunContext) -> None:
    _require_exp(ctx, "filter_by_quality")
    threshold = float(params.get("min_high_quality", 0.8))
    arena = ctx.exp.arena
    if not arena.supports_data_quality():
        ctx.log(
            "[filter_by_quality] per-frame data quality is not available for "
            f"{arena.parameters.get_tracking_type().name}; no trackers were filtered."
        )
        return

    candidates = _filter_candidates(ctx)
    keep: dict = {}
    dropped: dict = {}
    for key, tracker in candidates.items():
        # get_data_quality returns a one-row DataFrame; pull the scalar out of it.
        dq = tracker.get_data_quality()
        hq = dq["HighQuality"].iloc[0]
        if pd.isna(hq):
            ctx.log(f"[filter_by_quality] {key}: no quality data; dropped")
            dropped[key] = "no data-quality values"
            continue
        if float(hq) >= threshold:
            keep[key] = tracker
        else:
            dropped[key] = (f"{float(hq):.0%} high-quality frames, below "
                            f"{threshold:.0%}")
    _leave_out(ctx, keep, dropped,
               f"filter_by_quality: no tracker has {threshold:.0%} or more "
               "high-quality frames, so nothing would be left to analyse. "
               "Lower min_high_quality, or take the step out.")
    ctx.log(
        f"[filter_by_quality] threshold={threshold:.2f} kept "
        f"{len(keep)}/{len(candidates)} trackers"
    )


def _region_prefix(name: Any) -> str:
    """``'T_0_3'`` → ``'T_0'``; anything with fewer than two ``_`` parts is returned as-is.

    Region ids are conventionally ``<letter>_<index>[_<object>]``, but nothing
    enforces it: a rig configured with a plain region name like ``Chamber``
    used to raise ``IndexError`` here and kill the whole script run.
    """
    parts = str(name).split("_")
    if len(parts) < 2:
        return str(name)
    return f"{parts[0]}_{parts[1]}"


def _region_names(value: Any) -> set[str]:
    """``regions`` as written: a list (the Inspector's form), or text with
    commas (a hand-written script)."""
    items = value if isinstance(value, (list, tuple)) else str(value or "").split(",")
    return {str(item).strip() for item in items
            if item is not None and str(item).strip()}


def _exec_filter_by_region(params: dict, ctx: RunContext) -> None:
    _require_exp(ctx, "filter_by_region")
    regions = _region_names(params.get("regions"))
    if not regions:
        raise ValueError("filter_by_region: please list at least one region")
    candidates = _filter_candidates(ctx)

    def region_of(key, tracker):
        return getattr(tracker, "tracking_region_id", None) or key

    keep = {
        key: t for key, t in candidates.items()
        if _region_prefix(region_of(key, t)) in regions
        or getattr(t, "tracking_region_id", None) in regions
    }
    wanted = ", ".join(sorted(regions))
    dropped = {key: f"not in the regions kept ({wanted})"
               for key in candidates if key not in keep}
    present = ", ".join(sorted({_region_prefix(region_of(k, t))
                                for k, t in candidates.items()}))
    _leave_out(ctx, keep, dropped,
               f"filter_by_region: no tracker is in {wanted}; this "
               f"experiment's regions are {present}. Nothing would be left "
               "to analyse.")
    ctx.log(f"[filter_by_region] kept {len(keep)}/{len(candidates)} trackers "
            f"matching {wanted}")


def _exec_run_qc(_params: dict, ctx: RunContext) -> None:
    _require_exp(ctx, "run_qc")
    ctx.log("[run_qc]")
    ## The whole QC suite, as the Hub's Run QC button runs it: the
    ## data-quality table and the QC plots (the Lab Hub's APP_FAULTS_PLAN,
    ## decision 3). exp.qc() wrote the table alone.
    ctx.exp.run_qc()


def _exec_run_analysis(params: dict, ctx: RunContext) -> None:
    _require_exp(ctx, "run_analysis")
    if not bool(params.get("facet", False)):
        ctx.log("[run_full_analysis] facet=False — a flat run, without windows")
        ctx.exp.run_analysis(faceted=False)
        return
    cutoffs = _resolve_facet_cutoffs(params, ctx, "run_full_analysis")
    if cutoffs is None:
        ctx.log(
            "[run_full_analysis] facet=True but no cutoffs provided or configured — "
            "running flat."
        )
    ctx.log(f"[run_full_analysis] cutoffs={cutoffs}")
    ctx.exp.run_analysis(cutoffs=cutoffs)


def _exec_summarize(params: dict, ctx: RunContext) -> None:
    """Mirrors the Hub's Summarize button (with the Faceted checkbox)."""
    _require_exp(ctx, "summarize")
    if not bool(params.get("facet", False)):
        ctx.log("[summarize] facet=False — the flat summary only")
        ctx.exp.save_summary(faceted=False)
        return
    cutoffs = _resolve_facet_cutoffs(params, ctx, "summarize")
    if cutoffs is None:
        ctx.log(
            "[summarize] facet=True but no cutoffs provided or configured — "
            "running flat only."
        )
    ctx.log(f"[summarize] cutoffs={cutoffs}")
    ctx.exp.save_summary(cutoffs=cutoffs)


def _exec_run_pairwise_comparisons(params: dict, ctx: RunContext) -> None:
    """Mirrors the Hub's Run pairwise comparisons button:
    :meth:`Experiment.pairwise_comparisons` runs the full statistics when the
    experiment has no windows (a DDrop Experiment always), and the flat
    comparisons into ``_Stats_flat.txt`` when the step turns windows off."""
    _require_exp(ctx, "run_pairwise_comparisons")
    faceted = bool(params.get("facet", False))
    cutoffs = _resolve_facet_cutoffs(params, ctx, "run_pairwise_comparisons") \
        if faceted else None
    ctx.log(f"[run_pairwise_comparisons] facet={faceted} cutoffs={cutoffs}")
    ctx.exp.pairwise_comparisons(cutoffs=cutoffs, faceted=faceted)


def _save_unwatched(ctx: RunContext, figures: list, method_name: str) -> None:
    """Save the figures a plot step drew with nobody watching into the
    experiment's ``analysis/``, named as :meth:`Experiment.save_plots` names
    them, and close them: pyplot would otherwise hold every one for the life
    of the process."""
    import matplotlib.pyplot as plt

    exp = ctx.exp
    for number, fig in enumerate(figures, 1):
        suffix = f"_{number}" if number > 1 else ""
        path = os.path.join(exp.analysis_path,
                            f"{exp.arena.experiment_name}_{method_name}{suffix}.png")
        try:
            fig.savefig(path, dpi=150, bbox_inches="tight")
        finally:
            plt.close(fig)
        ctx.log(f"Saved: {path}")


def _make_plot_executor(base_method: str):
    """Build an executor for a per-type plot action with a ``facet`` boolean."""

    def _exec(params: dict, ctx: RunContext) -> None:
        _require_exp(ctx, base_method)
        facet = bool(params.get("facet", True))
        cutoffs = _resolve_facet_cutoffs(params, ctx, base_method) if facet else None
        kwargs: dict[str, Any] = {}
        if facet and cutoffs is not None:
            method_name = f"{base_method}_facet"
            kwargs["cutoffs"] = cutoffs
        else:
            if facet and cutoffs is None:
                ctx.log(
                    f"[{base_method}] facet=True but no cutoffs provided or "
                    f"configured — falling back to flat ``{base_method}``."
                )
            method_name = base_method

        arena = ctx.exp.arena
        fn = getattr(arena, method_name, None)
        if fn is None:
            raise ValueError(f"Arena has no method {method_name!r}")

        ctx.log(f"[{base_method}] arena.{method_name}({kwargs})")
        with capture_figures() as figures:
            try:
                fn(**kwargs)
            except BaseException:
                import matplotlib.pyplot as plt

                for fig in figures:
                    plt.close(fig)
                raise

        if ctx.figure is None:
            _save_unwatched(ctx, figures, method_name)
            return
        title = _PLOT_TITLES.get(base_method, base_method.replace("_", " ").title())
        if facet and method_name.endswith("_facet"):
            title = f"{title} (facet)"
        for i, fig in enumerate(figures):
            tab_title = title if len(figures) == 1 else f"{title} ({i+1})"
            ctx.figure(tab_title, fig)

    return _exec


def _exec_create_report(_params: dict, ctx: RunContext) -> None:
    _require_exp(ctx, "create_report")
    ctx.log("[create_report]")
    path = ctx.exp.create_report()
    ctx.log(f"[create_report] wrote {path}")


# ---------------------------------------------------------------------------
# Validators
# ---------------------------------------------------------------------------

def _validate_cutoffs(params: dict, _exp_type: str | None) -> list[str]:
    raw = params.get("cutoffs")
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return []
    try:
        _parse_cutoffs(raw)
    except (TypeError, ValueError):
        return [f"'{_CUTOFFS_LABEL}' must be whole minutes separated by commas"]
    return []

# Per-tracking-type plot button mapping. Each entry is (base_method, label,
# applicable_types). The executor uses ``base_method`` for flat and
# ``base_method + "_facet"`` for the faceted variant. ``label`` is the user-facing
# title in the palette and the resulting PlotDock tab.
_PLOT_BUTTON_DEFS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    (
        "plot_pi", "PI",
        ("TWOCHOICETRACKER", "TWOCHOICECOUNTER"),
    ),
    (
        "plot_percentage", "Percentage",
        ("TWOCHOICETRACKER", "TWOCHOICECOUNTER"),
    ),
    (
        "plot_transitions", "Transitions",
        ("TWOCHOICETRACKER",),
    ),
    (
        "plot_totaldistance", "Total distance",
        (
            "TRACKER", "TWOCHOICETRACKER", "XCHOICETRACKER",
            "PAIRWISEINTERACTIONTRACKER",
        ),
    ),
    (
        "plot_adjusted_x_position", "Adjusted X position",
        ("XCHOICETRACKER",),
    ),
    (
        "plot_interactions", "Interactions",
        ("PAIRWISEINTERACTIONTRACKER", "PAIRWISEINTERACTIONCOUNTER"),
    ),
)

_PLOT_TITLES: dict[str, str] = {base: label for base, label, _ in _PLOT_BUTTON_DEFS}

_PLOT_ICON_BY_LABEL: dict[str, str] = {
    "Total distance": "distance",
    "PI": "plot",
    "Percentage": "plot",
    "Transitions": "transition",
    "Adjusted X position": "xy",
    "Interactions": "plot",
}


def _facet_param_pair() -> tuple[ParamSpec, ParamSpec]:
    """The standard (facet, cutoffs) pair used by every analysis/plot action."""
    return (
        ParamSpec(
            "facet", "bool", "Faceted", default=True,
            help="When checked, runs the faceted variant, in the experiment's "
                 "windows; unchecked, the whole recording, flat.",
        ),
        ParamSpec(
            "cutoffs", "list", _CUTOFFS_LABEL, default="",
            enabled_when="facet",
            help="Optional, and used only for an experiment on its own whose "
                 "type has windows. When blank, in a Project, or for a type "
                 "without windows (DDrop), the experiment's own windows are "
                 "used.",
        ),
    )


# ---------------------------------------------------------------------------
# Registered actions
# ---------------------------------------------------------------------------

def _build_actions() -> dict[str, Action]:
    actions: dict[str, Action] = {
        "load_experiment": Action(
            key="load_experiment",
            title="Load experiment",
            description=(
                "Load an Experiment from a project directory "
                "(data/*.xlsx + tracking_config.yaml)."
            ),
            category=Category.LOAD,
            icon_name="load",
            params=(
                ParamSpec(
                    "path", "path", "Project dir",
                    default=".", help="Blank or '.' loads the experiment the "
                    "script runs in. A relative path is read from that "
                    "experiment's folder.",
                ),
                ParamSpec("force_preprocessing", "bool", "Force preprocessing", default=False),
            ),
            execute_fn=_exec_load_experiment,
        ),
        "filter_by_quality": Action(
            key="filter_by_quality",
            title="Filter trackers by quality",
            description="Leave out trackers whose %HighQuality is below the "
                        "threshold, for the rest of the script. They are "
                        "listed in _Excluded.csv as a script filter.",
            category=Category.QC,
            icon_name="quality",
            params=(
                ParamSpec(
                    "min_high_quality", "float", "min_high_quality",
                    default=0.8, min=0.0, max=1.0,
                ),
            ),
            execute_fn=_exec_filter_by_quality,
        ),
        "filter_by_region": Action(
            key="filter_by_region",
            title="Filter trackers by region",
            description="Keep only trackers whose tracking_region matches the "
                        "list, for the rest of the script. The others are "
                        "listed in _Excluded.csv as a script filter.",
            category=Category.QC,
            icon_name="quality",
            params=(
                ParamSpec("regions", "list", "regions (comma-separated)",
                          default="", required=True,
                          help="The tracking regions to keep, by name."),
            ),
            execute_fn=_exec_filter_by_region,
        ),
        "run_qc": Action(
            key="run_qc",
            title="Run QC",
            description=(
                "Run the quality checks and rewrite qc/: the data-quality "
                "report and {exp}_data_quality.csv, and the QC plots. "
                "Mirrors the Hub's Run QC button."
            ),
            category=Category.ANALYZE,
            icon_name="quality",
            params=(),
            execute_fn=_exec_run_qc,
            retired_params=("qc_cutoff",),
        ),
        "run_analysis": Action(
            key="run_analysis",
            title="Run Full Analysis",
            description=(
                "Run the multi-step pipeline: experiment summary → QC → "
                "summary CSVs → statistics → plots. Mirrors the Hub's "
                "Run Analysis button."
            ),
            category=Category.ANALYZE,
            icon_name="basic",
            params=_facet_param_pair(),
            validate_fn=_validate_cutoffs,
            execute_fn=_exec_run_analysis,
            retired_params=("qc_cutoff",),
        ),
        "summarize": Action(
            key="summarize",
            title="Summarize",
            description=(
                "Write {exp}_Summary.csv (and, when faceted, {exp}_Summary_Facet.csv). "
                "Mirrors the Hub's Summarize button."
            ),
            category=Category.ANALYZE,
            icon_name="csv",
            params=_facet_param_pair(),
            validate_fn=_validate_cutoffs,
            execute_fn=_exec_summarize,
        ),
        "run_pairwise_comparisons": Action(
            key="run_pairwise_comparisons",
            title="Run pairwise comparisons",
            description=(
                "Run treatment-vs-treatment comparisons for every metric appropriate "
                "to the tracking type. Mirrors the Hub's Run pairwise comparisons button."
            ),
            category=Category.ANALYZE,
            icon_name="compare",
            params=_facet_param_pair(),
            validate_fn=_validate_cutoffs,
            execute_fn=_exec_run_pairwise_comparisons,
        ),
        "create_report": Action(
            key="create_report",
            title="Create PDF Report",
            description="Write <project>_report.pdf (in the project root) with figures, stats, and QC.",
            category=Category.ANALYZE,
            icon_name="report",
            params=(),
            execute_fn=_exec_create_report,
            ## Its settings until 2026-04-25 (410290c): a script saved then
            ## still runs, with a note that they are ignored.
            retired_params=("qc_cutoff", "cutoffs"),
        ),
    }

    # Per-tracking-type plot actions. One palette tile per Hub Plots-card button,
    # filtered by the current experiment's tracking type.
    for base_method, label, applies in _PLOT_BUTTON_DEFS:
        actions[base_method] = Action(
            key=base_method,
            title=label,
            description=(
                f"Render the {label} plot. When ``Faceted`` is checked, calls the "
                f"_facet variant, in the experiment's windows. With nobody "
                f"watching, the figure is saved into analysis/."
            ),
            category=Category.PLOTS,
            icon_name=_PLOT_ICON_BY_LABEL.get(label, "plot"),
            params=_facet_param_pair(),
            validate_fn=_validate_cutoffs,
            execute_fn=_make_plot_executor(base_method),
            applicable_types=applies,
        )

    return actions


ACTIONS: dict[str, Action] = _build_actions()


def validation_issues(steps: list, experiment_type: str | None) -> list[tuple[int, str]]:
    """Return ``[(step_index, error), …]`` for an entire script.

    What it refuses (decision 3 of the Lab Hub's batch plan): a step that is
    not a mapping, a step it does not know, a setting a step does not know
    (except the step's retired ones), a value of the wrong kind or outside
    its choices, and a required value left blank. A step that does not apply
    to the experiment's tracking type is not refused here: the runner skips
    it with a line in the log. *experiment_type* is passed on to each step's
    own check.
    """
    issues: list[tuple[int, str]] = []
    for i, step in enumerate(steps):
        problem = step_shape_problem(step)
        if problem:
            issues.append((i, problem))
            continue
        key = step.get("action", "")
        action = ACTIONS.get(key)
        if action is None:
            issues.append((i, f"unknown action {key!r}"))
            continue
        for err in action.validate(step_params(step), experiment_type=experiment_type):
            issues.append((i, err))
    return issues
