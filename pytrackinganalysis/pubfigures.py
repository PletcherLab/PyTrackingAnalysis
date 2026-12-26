"""Publication Figures: plotnine-rendered, journal-ready vector figures.

Per ADR-0004 this is a *separate* rendering path from the matplotlib report
figures: the two share the same summarized, exclusion-filtered data — never
rendering code. A figure is defined by a per-plot :class:`PlotSpec` (content:
labels, facet/treatment inclusion and order, limits, reference line) plus a
named, reusable :class:`PlotStyle` (look: size, theme, fonts, point/mean
styling, treatment colors). Both persist in ``<project>/plot_specs.yaml``,
written only by the Plot Editor; saved figures land in ``<project>/figures/``.

The core is pyLabKit's :mod:`labkit.figures`: reading and writing
``plot_specs.yaml`` (named styles that figures share, ``SHARED_STYLES``), the
plot-kind registry, fonts, and drawing to SVG/PDF/PNG with live text (SVG
``svg.fonttype='none'``, PDF TrueType). What is pyTrack's own stays here: its
plot types, its style and spec fields, its data, its builders and statistics.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import ClassVar

import pandas as pd

from labkit import figures
from labkit.figures import FIGURES_DIRNAME, SPECS_FILENAME, NoPlotData  # noqa: F401

#: Ordered fallback palette for treatments a style does not name explicitly.
DEFAULT_PALETTE = ["#2563eb", "#dc2626", "#16a34a", "#d97706",
                   "#7c3aed", "#0891b2", "#64748b", "#be185d"]

#: The jitter's seed, so a figure is the same every time it is drawn. Not 0:
#: plotnine takes a falsy ``random_state`` for "no seed".
_JITTER_SEED = 1

_THEMES = ("classic", "bw", "minimal")
_MEAN_STYLES = ("point+sem", "bar+sem", "point+95ci", "bar+95ci")
_GEOMS = ("dots", "box", "box+dots")

#: Generated plot type: one per interaction distance a summary carries.
_INTERACTING_PREFIX = "faceted_interacting_"
_INTERACTING_METRIC = "PercentInteracting_"


def _interacting_type(plot_id: str) -> dict | None:
    """The generated ``faceted_interacting_<d>`` type, or ``None``."""
    if plot_id.startswith(_INTERACTING_PREFIX) and len(plot_id) > len(_INTERACTING_PREFIX):
        d = plot_id[len(_INTERACTING_PREFIX):]
        return {"metric": f"{_INTERACTING_METRIC}{d}",
                "y_label": f"Fraction of time within {d} mm",
                "y_limits": (0.0, 1.0), "ref_line": None,
                "display": f"Interaction < {d} mm (faceted)"}
    return None


#: The faceted metric plots. ``ref_line`` / ``y_limits`` are per-type spec
#: defaults; ``y_label`` may carry ``{region1}`` (resolved per experiment).
#: Iterating gives the static types; a lookup also answers for the generated
#: ``faceted_interacting_<d>`` ones (:func:`_interacting_type`).
PLOT_TYPES: figures.PlotKinds[dict] = figures.PlotKinds({
    "faceted_pi": {
        "metric": "FinalPI", "y_label": "Preference index",
        "y_limits": (-1.0, 1.0), "ref_line": 0.0,
        "display": "Preference index (faceted)",
    },
    "faceted_percentage": {
        "metric": "FinalPercentage", "y_label": "Fraction of time in {region1}",
        "y_limits": (0.0, 1.0), "ref_line": 0.5,
        "display": "Time in region 1 (faceted)",
    },
    "faceted_movement": {
        "metric": "TotalDistancePerMin", "y_label": "Movement (mm/min)",
        "y_limits": None, "ref_line": None, "free_y": True,
        "display": "Movement (faceted)",
    },
    "faceted_transitions": {
        "metric": "TransitionsPerMin", "y_label": "Transitions per minute",
        "y_limits": None, "ref_line": None, "free_y": True,
        "display": "Transitions (faceted)",
    },
    ## Paired Open Field primary metrics (ADR-0016). Interaction plots are per
    ## configured distance, so they are generated: see _interacting_type().
    "faceted_centrophobism": {
        "metric": "CentrophobismIndex", "y_label": "Centrophobism Index",
        "y_limits": (-1.0, 1.0), "ref_line": 0.0,
        "display": "Centrophobism (faceted)",
    },
    "faceted_exploration": {
        "metric": "ExplorationAUC", "y_label": "Exploration AUC",
        "y_limits": (0.0, 1.0), "ref_line": None,
        "display": "Exploration (faceted)",
    },
}, resolver=_interacting_type)


def plot_type(plot_id) -> dict | None:
    """The plot type for *plot_id*, including the generated
    ``faceted_interacting_<d>`` ones; ``None`` for an unknown id."""
    return PLOT_TYPES.get(str(plot_id))


def plot_types_for(columns) -> dict:
    """``{plot_id: info}`` for every plot type whose metric is in *columns* —
    what a given summary can actually draw, in a stable order: interaction
    plots (per distance) first, then the static types."""
    columns = [str(c) for c in columns]
    out: dict = {}
    for col in columns:
        if col.startswith(_INTERACTING_METRIC):
            plot_id = f"{_INTERACTING_PREFIX}{col[len(_INTERACTING_METRIC):]}"
            out[plot_id] = plot_type(plot_id)
    for plot_id, info in PLOT_TYPES.items():
        if info["metric"] in columns:
            out[plot_id] = info
    return out


# --------------------------------------------------------------------------
# Model
# --------------------------------------------------------------------------

@dataclass
class PlotStyle(figures.PlotStyle):
    """A named, reusable look shared by every figure that references it.

    pyLabKit's shared fields (size, theme, font, text colour, points, strips,
    panel, line weight, palette) plus pyTrack's own, written in pyTrack's key
    order (``KEY_ORDER``)."""

    #: Per-facet panel width (mm). 0 = off (the figure is ``width_mm`` wide
    #: and panels share it). >0 = the figure width is derived as
    #: ``axis margin + facet_width_mm × shown facets`` so each panel keeps the
    #: same width when facets are added or removed.
    facet_width_mm: float = 0.0
    #: Panel height (mm). 0 = off (the figure is ``height_mm`` tall). >0 = the
    #: figure height is derived as panel height + margins that grow with the
    #: title / x label, so adding a label never squashes the panels.
    facet_height_mm: float = 0.0
    base_pt: float = 8.0
    #: Font size (pt) for the p-value bracket labels — independent of
    #: ``base_pt`` so brackets stay discreet at large base sizes.
    p_value_pt: float = 7.0
    jitter_width: float = 0.18
    mean_style: str = "point+sem"     # point+sem | bar+sem | point+95ci | bar+95ci
    mean_color: str = "#111111"
    #: Data geometry: jittered dots, boxplots, or boxplots with dots overlaid.
    geom: str = "dots"                # dots | box | box+dots
    #: treatment name -> hex color; unmapped treatments cycle the palette.
    colors: dict = field(default_factory=dict)
    palette: list = field(default_factory=lambda: list(DEFAULT_PALETTE))

    CHOICES: ClassVar = {**figures.PlotStyle.CHOICES, "theme": _THEMES,
                         "mean_style": _MEAN_STYLES, "geom": _GEOMS}
    KEY_ORDER: ClassVar = (
        "width_mm", "height_mm", "facet_width_mm", "facet_height_mm", "theme",
        "font_family", "base_pt", "text_color", "p_value_pt", "point_size",
        "point_alpha", "jitter_width", "mean_style", "mean_color", "point_stroke",
        "geom", "strip_style", "strip_bg", "panel_bg", "line_pt", "colors", "palette",
    )
    #: pyTrack's figures keep the look they had: the style's font, then these
    #: faces, forced onto every text (pyLabKit's defaults, said here).
    FONT_FALLBACKS: ClassVar = figures.FALLBACK_FAMILIES
    ONE_FONT: ClassVar = True

    def color_for(self, treatment: str, index: int) -> str:
        explicit = (self.colors or {}).get(str(treatment))
        if explicit:
            return str(explicit)
        palette = self.palette or DEFAULT_PALETTE
        return palette[index % len(palette)]


@dataclass
class PlotSpec(figures.PlotSpec):
    """One figure's content decisions, plus the name of its style."""

    title: str = ""
    x_label: str = ""
    y_label: str = ""
    #: Phase labels to include, in order; None/empty = all phases.
    facets: list | None = None
    #: Original phase label -> display override for this figure.
    facet_labels: dict = field(default_factory=dict)
    #: treatment name -> {"label": display, "show": bool}; dict order = plot
    #: order. Treatments present in the data but absent here are appended.
    treatments: dict = field(default_factory=dict)
    y_limits: list | None = None
    ref_line: float | None = None
    #: Draw per-facet pairwise p-value brackets (Welch for two shown
    #: treatments, Tukey HSD beyond — the same policy as Stats.txt); with one
    #: shown treatment, PI/Percentage's p-value against indifference. For a
    #: type that runs the Permutation Test, the headline permutation p of
    #: each comparison whose groups are all shown, looked up (ADR-0017).
    p_values: bool = False
    #: Independent y axis per facet (ggplot's scales='free_y') — the default
    #: for unbounded metrics (movement, transitions). When on, ``y_limits``
    #: is ignored: one shared limit would re-couple the panels.
    free_y: bool = False
    #: Project-level figures only: give each replicate experiment its own
    #: point shape (with a legend), so batch structure is visible in the
    #: pooled plot. Ignored when the data has no Experiment column.
    mark_experiments: bool = False

    def _settle(self) -> None:
        self.facet_labels = dict(self.facet_labels or {})
        self.treatments = {
            str(name): {"label": str((entry or {}).get("label", name)),
                        "show": bool((entry or {}).get("show", True))}
            for name, entry in (self.treatments or {}).items()
        }
        if self.y_limits is not None:
            self.y_limits = [float(v) for v in self.y_limits]


def default_spec(plot_id: str, region1: str = "region 1") -> PlotSpec:
    info = plot_type(plot_id)
    if info is None:
        raise KeyError(plot_id)
    y_limits = info["y_limits"]
    return PlotSpec(
        y_label=str(info["y_label"]).format(region1=region1),
        y_limits=list(y_limits) if y_limits is not None else None,
        ref_line=info["ref_line"],
        free_y=bool(info.get("free_y", False)),
    )


# --------------------------------------------------------------------------
# plot_specs.yaml
# --------------------------------------------------------------------------

@dataclass
class ProjectSpecs(figures.ProjectSpecs):
    """The parsed ``plot_specs.yaml``: named styles, the project default
    style, and the per-plot specs. Named styles are shared: a change to one
    restyles every figure that names it (``SHARED_STYLES``)."""

    style_class: ClassVar = PlotStyle
    spec_class: ClassVar = PlotSpec
    kinds: ClassVar = PLOT_TYPES
    rule: ClassVar = figures.SHARED_STYLES


def specs_path(project_dir: str) -> str:
    return os.path.join(project_dir, SPECS_FILENAME)


def load_project_specs(project_dir: str) -> ProjectSpecs:
    """Read ``<project_dir>/plot_specs.yaml``; an absent file is an empty one.
    A file that cannot be read raises :class:`labkit.figures.PlotSpecsError`
    and is left as it is."""
    return ProjectSpecs.load(project_dir)


def save_project_specs(project_dir: str, specs: ProjectSpecs) -> str:
    """Write ``<project_dir>/plot_specs.yaml`` atomically (the Plot Editor
    autosaves while the Hub's report may be reading it) and return its path."""
    ## Never recreate a project folder that was moved or deleted while the
    ## editor had it open.
    if not os.path.isdir(project_dir):
        raise FileNotFoundError(f"project folder no longer exists: {project_dir}")
    return str(specs.save(project_dir))


# --------------------------------------------------------------------------
# Data
# --------------------------------------------------------------------------

def region1_name(experiment) -> str:
    regions = (getattr(experiment, "config", None) or {}).get("counting_regions") or {}
    for name in regions:
        return str(name)
    return "region 1"


def faceted_data(experiment, metric: str) -> pd.DataFrame:
    """Tidy per-fly data for one metric: Treatment, Phase (ordered), Value.

    Reads the exclusion-filtered summaries; without facet cutoffs the whole
    recording becomes a single phase. For a type that runs the Permutation
    Test the headline results ride along (``attrs['headline']``) so the
    brackets are looked up, not recomputed (ADR-0017).
    """
    from . import comparisons

    df = comparisons.experiment_tidy(experiment, metric)
    global_cfg = (getattr(experiment, "config", None) or {}).get("global") or {}
    headline = (comparisons.headline_for(
        df, metric, getattr(experiment, "experiment_type", None), global_cfg)
        if len(df) else None)
    return _drop_unplottable(df, metric, headline)


def faceted_data_from_combined(facet_df: pd.DataFrame, metric: str,
                               phase_labels: list[str],
                               label_for, experiment_type=None,
                               global_cfg: dict | None = None,
                               experiment_factor: bool | None = None) -> pd.DataFrame:
    """Tidy per-fly data from a Project's combined facet frame.

    *label_for* maps a raw ``FacetRange`` cell to its display label;
    *phase_labels* fixes the phase order. The ``Experiment`` column (when
    present) rides along so ``mark_experiments`` can encode it — and, with
    an *experiment_type* that runs the Permutation Test, so the headline
    results (shuffled within replicates) can be attached for the brackets.

    *experiment_factor* is the Project's option (None: no Project, nothing
    of it). On, with two or more experiments: in each phase where the
    experiments differ the values are moved to the average experiment
    (:mod:`.experiment_factor`); the brackets look up the headline, the
    Model p for a type without the Permutation Test; and ``attrs`` carry the
    figure's caption (``experiment_caption``) and the phases corrected
    (``corrected_phases``). The statistics are always those of the values
    as measured.
    """
    from . import comparisons
    from . import experiment_factor as xfac

    if metric not in facet_df.columns:
        return pd.DataFrame(columns=["Treatment", "Phase", "Value"])
    df = comparisons.tidy_frame(facet_df, metric,
                                facet_df["FacetRange"].map(label_for),
                                list(phase_labels))
    assessments = (xfac.assess_tidy(df, metric, bool(experiment_factor))
                   if experiment_factor is not None and len(df) else {})
    brackets = None
    if getattr(experiment_type, "permutation_stats", False):
        headline = (comparisons.headline_for(
            df, metric, experiment_type, global_cfg,
            pooled=xfac.pooled_phases(assessments)) if len(df) else None)
        brackets = None if headline is None else _headline_brackets(headline)
    elif experiment_factor and assessments:
        brackets = xfac.headline_brackets(df, metric, assessments)
    if experiment_factor and assessments:
        df = xfac.correct_tidy(df, assessments)
    kept = _drop_unplottable(df, metric, brackets=brackets)
    if experiment_factor and assessments:
        ## Plain strings: attrs are compared and deep-copied by pandas.
        kept.attrs["experiment_verdicts"] = xfac.verdict_texts(assessments)
        kept.attrs["corrected_phases"] = [p for p, a in assessments.items()
                                          if a.correction is not None]
    return kept


def experiment_caption(df: pd.DataFrame, spec: "PlotSpec | None" = None) -> str:
    """The sentence a pooled figure carries about its experiments: corrected
    or pooled as measured, with the p value — empty outside a Project with
    the Experiment factor on. Phases the spec hides are left out of it."""
    from . import experiment_factor as xfac

    texts = df.attrs.get("experiment_verdicts") or {}
    phases = [p for p in (spec.facets or []) if p in texts] if spec is not None else []
    return xfac.caption(texts, phases or None)


def _drop_unplottable(df: pd.DataFrame, metric: str,
                      headline: dict | None = None,
                      brackets: list | None = None) -> pd.DataFrame:
    """Drop rows with no treatment (an unassigned region) or no value.

    How many rows went for want of a treatment rides along in ``attrs``, so a
    figure left with nothing to draw can say so (:class:`NoPlotData`) instead
    of failing deep inside plotnine. So does the metric: a single shown
    treatment's p-value is a test against the metric's indifference value.
    """
    unassigned = df["Treatment"] == ""
    kept = df[~unassigned & df["Value"].notna()].reset_index(drop=True)
    kept.attrs["n_rows"] = len(df)
    kept.attrs["n_unassigned"] = int(unassigned.sum())
    kept.attrs["metric"] = metric
    if headline is not None:
        brackets = _headline_brackets(headline)
    if brackets is not None:
        ## Plain tuples, not frames: attrs are compared and deep-copied by
        ## pandas, and a DataFrame there breaks both.
        kept.attrs["headline"] = brackets
    return kept


def _headline_brackets(results: dict) -> list[tuple]:
    """``(phase, a_treatment, b_treatment, p, one_sided)`` per headline
    result; ``b`` is None for a test against indifference."""
    rows = [(r["phase"], r["a_treatment"], r["b_treatment"], r["p_perm"],
             bool(r["hypothesis"])) for r in results["comparisons"]]
    rows += [(r["phase"], r["treatment"], None, r["p_perm"],
              bool(r["hypothesis"])) for r in results["indifference"]]
    return rows


def data_treatments(df: pd.DataFrame) -> list[str]:
    seen: list[str] = []
    for value in df["Treatment"]:
        if value not in seen:
            seen.append(value)
    return seen


def merged_treatments(spec: PlotSpec, df: pd.DataFrame) -> dict:
    """The spec's treatment table, completed with any treatments present in
    the data but not yet in the spec (appended, shown, own name as label)."""
    merged = {name: dict(entry) for name, entry in spec.treatments.items()}
    for name in data_treatments(df):
        merged.setdefault(name, {"label": name, "show": True})
    return merged


# --------------------------------------------------------------------------
# Rendering
# --------------------------------------------------------------------------

#: Width allowance (mm) for the y-axis title, tick labels, and outer padding
#: when the figure width is derived from a per-facet width. Keeping it
#: constant is what makes each panel come out the same width regardless of
#: how many facets are shown.
_AXIS_MARGIN_MM = 16.0


def effective_width_mm(style: PlotStyle, n_facets: int | None) -> float:
    """The figure width to render at: ``width_mm``, unless a per-facet width
    is set — then margin + facet_width_mm × facets."""
    return figures.effective_width_mm(style, n_facets, _AXIS_MARGIN_MM)


_PT_TO_MM = 25.4 / 72.0


def effective_height_mm(style: PlotStyle, spec: "PlotSpec | None" = None) -> float:
    """The figure height to render at: ``height_mm``, unless a per-facet
    (panel) height is set — then panel height plus margins that account for
    the strip, tick labels, and any title / x label the spec adds, so panels
    keep their size instead of being squashed by new text."""
    if not (style.facet_height_mm and style.facet_height_mm > 0):
        return float(style.height_mm)
    line_mm = float(style.base_pt) * _PT_TO_MM
    margin = 10.0 + 2.5 * line_mm            # strip + x ticks + padding
    if spec is not None:
        if (spec.x_label or "").strip():
            margin += 1.8 * line_mm
        if (spec.title or "").strip():
            margin += 1.8 * (line_mm + 2 * _PT_TO_MM)
    return float(style.facet_height_mm) + margin


def _theme_for(style: PlotStyle, n_facets: int | None = None,
               height_mm: float | None = None, show_legend: bool = False):
    import plotnine as p9

    base = {"classic": p9.theme_classic,
            "bw": p9.theme_bw,
            "minimal": p9.theme_minimal}.get(style.theme, p9.theme_classic)
    families = figures.font_families(style)
    lw = float(style.line_pt)
    ink = style.text_color or "#000000"
    overrides = dict(
        text=p9.element_text(family=families, color=ink),
        figure_size=(effective_width_mm(style, n_facets) / 25.4,
                     (height_mm if height_mm is not None
                      else style.height_mm) / 25.4),
        legend_position="bottom" if show_legend else "none",
        legend_title=p9.element_text(size=style.base_pt, color=ink),
        strip_text=p9.element_text(size=style.base_pt + 1, color=ink),
        plot_title=p9.element_text(size=style.base_pt + 2, color=ink),
        axis_text=p9.element_text(color=ink),
        axis_line=p9.element_line(size=lw),
        axis_ticks=p9.element_line(size=lw),
    )
    # ggplot-default facet look: a bordered, filled title box per panel.
    if style.strip_style == "boxed":
        overrides["strip_background"] = p9.element_rect(
            fill=style.strip_bg or "#d9d9d9", color="black", size=lw)
        # A boxed strip reads best sitting on a bordered panel.
        overrides["panel_border"] = p9.element_rect(color="black", size=lw,
                                                    fill=None)
    else:
        overrides["strip_background"] = p9.element_blank()
    if style.panel_bg:
        overrides["panel_background"] = p9.element_rect(fill=style.panel_bg)
    ## base_family pins the theme's own defaults to the SAME resolved face
    ## the text themeable uses — without it, individual elements (e.g. some
    ## tick labels) fell back to rcParams' DejaVu while others got the
    ## requested family, which reads as a "condensed" font appearing at some
    ## sizes. Text is never shrunk to fit; overflow clips.
    return base(base_size=style.base_pt,
                base_family=families[0]) + p9.theme(**overrides)


class NoPlotData(ValueError):
    """A figure has nothing to draw. The message says why and what to change —
    plotnine's own word for it is "Faceted variables must have at least one
    value", which names neither."""


def _no_data_reason(df: pd.DataFrame, order: list, include: list) -> str:
    if df.empty:
        total = df.attrs.get("n_rows", 0)
        if total and df.attrs.get("n_unassigned", 0) == total:
            return ("No fly has a treatment assigned: every tracking region's "
                    "experimental_factors is blank. Assign treatments on the "
                    "Config Editor's Tracking regions tab, then re-run the "
                    "analysis.")
        return ("No data to plot: no fly has a value for this metric (every "
                "fly was excluded, or the metric was not measured).")
    if not order:
        return "Every treatment is hidden — tick at least one under Treatments."
    if not include:
        return ("None of this plot's facets are in the data — tick at least "
                "one under Facets.")
    return "No fly in the shown treatments has data in the selected facets."


def build_ggplot(df: pd.DataFrame, spec: PlotSpec, style: PlotStyle):
    """The plotnine figure for a faceted metric plot: per-treatment jittered
    points, a mean with SEM overlay, one panel per phase.

    Raises :class:`NoPlotData` when nothing is left to draw."""
    import numpy as np
    import plotnine as p9

    treatments = merged_treatments(spec, df)
    order = [name for name, entry in treatments.items() if entry.get("show", True)]
    if df.empty:
        ## Before .cat: the metric-missing frame has no categorical Phase.
        raise NoPlotData(_no_data_reason(df, order, []))
    data = df[df["Treatment"].isin(order)].copy()

    # Facet inclusion and per-figure renaming.
    all_phases = list(data["Phase"].cat.categories)
    include = [p for p in (spec.facets or all_phases) if p in all_phases]
    data = data[data["Phase"].isin(include)].copy()
    if data.empty:
        raise NoPlotData(_no_data_reason(df, order, include))
    shown = [str(spec.facet_labels.get(p, p)) for p in include]
    data["Phase"] = pd.Categorical(
        data["Phase"].astype(str).map(lambda p: str(spec.facet_labels.get(p, p))),
        categories=shown, ordered=True)

    # Treatment display order, labels, and colors (keyed by original name).
    labels = [str(treatments[name].get("label", name)) for name in order]
    colors = [style.color_for(name, i) for i, name in enumerate(order)]
    data["Treatment"] = pd.Categorical(
        data["Treatment"].astype(str).map(
            {n: str(treatments[n].get("label", n)) for n in order}),
        categories=labels, ordered=True)

    g = (p9.ggplot(data, p9.aes("Treatment", "Value", color="Treatment"))
         + p9.facet_wrap("~Phase", nrow=1,
                         scales="free_y" if spec.free_y else "fixed")
         + p9.scale_color_manual(values=colors)
         + p9.labs(title=spec.title or "",
                   x=spec.x_label or "",
                   y=spec.y_label or ""))
    if spec.ref_line is not None:
        g = g + p9.geom_hline(yintercept=float(spec.ref_line),
                              linetype="dashed", color="#888888", size=0.3)

    # ---- data geometry ----------------------------------------------------
    boxed = style.geom in ("box", "box+dots")
    if boxed:
        g = g + p9.geom_boxplot(
            fill="white", width=0.6, size=style.line_pt * 0.9,
            outlier_size=(0 if style.geom == "box+dots"
                          else max(style.point_size * 0.8, 0.5)),
            outlier_alpha=style.point_alpha)
    mark = bool(getattr(spec, "mark_experiments", False)) \
        and "Experiment" in data.columns
    if style.geom in ("dots", "box+dots"):
        stroke = max(0.0, float(style.point_stroke))
        point_aes = {}
        if mark:
            point_aes["shape"] = "Experiment"
        if stroke > 0:
            # Outlined points: black edge, treatment color as the fill.
            g = (g
                 + p9.geom_jitter(p9.aes(fill="Treatment", **point_aes),
                                  color="black", stroke=stroke,
                                  width=style.jitter_width, height=0,
                                  size=style.point_size,
                                  alpha=style.point_alpha, random_state=_JITTER_SEED)
                 + p9.scale_fill_manual(values=colors))
        else:
            g = g + p9.geom_jitter(p9.aes(**point_aes) if point_aes else None,
                                   width=style.jitter_width, height=0,
                                   size=style.point_size,
                                   alpha=style.point_alpha, random_state=_JITTER_SEED)
    if mark:
        # Show only the shape (replicate) legend; treatments are named on the
        # x axis already.
        g = g + p9.guides(color="none", fill="none")
    if not boxed:
        # Mean overlay (± SEM, or ± 1.96×SEM for the 95% CI variants) belongs
        # to the dot plot; a boxplot already carries its own centre and spread.
        stats = mean_overlay(data, style.mean_style)
        if style.mean_style.startswith("bar"):
            g = (g
                 + p9.geom_errorbar(p9.aes(x="Treatment", ymin="lo", ymax="hi"),
                                    data=stats, inherit_aes=False, width=0.18,
                                    color=style.mean_color, size=0.5)
                 + p9.geom_errorbar(p9.aes(x="Treatment", ymin="mean",
                                           ymax="mean"),
                                    data=stats, inherit_aes=False, width=0.45,
                                    color=style.mean_color, size=0.9))
        else:
            g = g + p9.geom_pointrange(
                p9.aes(x="Treatment", y="mean", ymin="lo", ymax="hi"),
                data=stats, inherit_aes=False, color=style.mean_color,
                size=0.5, fatten=2.5)

    # ---- p-value brackets -------------------------------------------------
    ## With free_y a shared coord limit would re-couple the panels, so
    ## y_limits only applies to fixed scales; brackets train each panel's own
    ## scale instead of extending a limit.
    y_limits = (list(spec.y_limits)
                if spec.y_limits is not None and not spec.free_y else None)
    if spec.p_values:
        headline = df.attrs.get("headline")
        pvals = None
        if headline is not None:
            pvals = shown_headline_pvalues(
                headline, order, include,
                {n: str(treatments[n].get("label", n)) for n in order},
                {p: str(spec.facet_labels.get(p, p)) for p in include})
        layers, y_limits = _pvalue_layers(data, style, y_limits,
                                          metric=df.attrs.get("metric"),
                                          pvals=pvals)
        for layer in layers:
            g = g + layer

    if y_limits is not None:
        g = g + p9.coord_cartesian(ylim=tuple(y_limits))
    return g + _theme_for(style, n_facets=len(shown),
                          height_mm=effective_height_mm(style, spec),
                          show_legend=mark)


def mean_overlay(data: pd.DataFrame, mean_style: str) -> pd.DataFrame:
    """Per-group mean with its interval: ``lo``/``hi`` are mean ± SEM, or
    mean ± 1.96×SEM for the 95% CI variants."""
    import numpy as np

    stats = (data.groupby(["Phase", "Treatment"], observed=True)["Value"]
             .agg(mean="mean", sd="std", n="count").reset_index())
    stats["sem"] = (stats["sd"] / np.sqrt(stats["n"].clip(lower=1))).fillna(0.0)
    k = 1.96 if str(mean_style).endswith("95ci") else 1.0
    stats["lo"] = stats["mean"] - k * stats["sem"]
    stats["hi"] = stats["mean"] + k * stats["sem"]
    return stats


def facet_pvalues(data: pd.DataFrame, metric: str | None = None) -> pd.DataFrame:
    """Per-facet p-values on the displayed groups — the same policy as
    Stats.txt: Welch's t-test for two treatments, Tukey HSD beyond, and for
    a single shown treatment of a *metric* with an indifference value (PI,
    Percentage) a one-sample test against it.
    Columns: ``Phase, a, b, p`` (a/b are display labels; ``b`` is None for a
    test against indifference)."""
    from . import indifference

    def _levels(series: pd.Series):
        if isinstance(series.dtype, pd.CategoricalDtype):
            return list(series.cat.categories)
        return list(dict.fromkeys(series))

    rows: list = []
    for phase in _levels(data["Phase"]):
        sub = data[data["Phase"] == phase]
        ## Levels with flies in this phase — not every category: a spec can
        ## keep a shown treatment the data no longer has (a renamed level),
        ## and counting it hid the single-treatment test.
        levels = [t for t in _levels(sub["Treatment"])
                  if (sub["Treatment"] == t).any()]
        if len(levels) == 1:
            result = (indifference.one_sample(sub["Value"], metric)
                      if metric else None)
            if result is not None:
                rows.append((phase, str(levels[0]), None, result["p"]))
            continue
        groups = {}
        for treat in levels:
            vals = sub.loc[sub["Treatment"] == treat, "Value"].values
            if len(vals) >= 2:
                groups[str(treat)] = vals
        if len(groups) < 2:
            continue
        try:
            if len(groups) == 2:
                from scipy import stats as sstats
                (name_a, vals_a), (name_b, vals_b) = groups.items()
                _stat, p = sstats.ttest_ind(vals_a, vals_b, equal_var=False)
                rows.append((phase, name_a, name_b, float(p)))
            else:
                import itertools

                import numpy as np
                from statsmodels.stats.multicomp import pairwise_tukeyhsd
                endog = np.concatenate(list(groups.values()))
                labels = np.concatenate([[t] * len(v)
                                         for t, v in groups.items()])
                res = pairwise_tukeyhsd(endog=endog, groups=labels, alpha=0.05)
                for (ga, gb), p in zip(
                        itertools.combinations(res.groupsunique, 2),
                        res.pvalues):
                    rows.append((phase, str(ga), str(gb), float(p)))
        except Exception:  # noqa: BLE001
            continue
    return pd.DataFrame(rows, columns=["Phase", "a", "b", "p"])


def shown_headline_pvalues(headline: list, order: list, include: list,
                           treat_label: dict, phase_label: dict) -> pd.DataFrame:
    """The headline p-values a figure may bracket: only results whose groups
    are all shown, in shown phases — looked up, never recomputed, so hiding a
    level cannot change a family and a diagonal pair never gets a bracket.
    Columns as :func:`facet_pvalues` plus ``one_sided``, in display labels."""
    shown = set(order)
    rows = []
    for phase, a, b, p, one_sided in headline:
        if phase not in include or a not in shown \
                or (b is not None and b not in shown):
            continue
        rows.append((phase_label.get(phase, phase), treat_label.get(a, a),
                     None if b is None else treat_label.get(b, b), p, one_sided))
    return pd.DataFrame(rows, columns=["Phase", "a", "b", "p", "one_sided"])


def _pvalue_layers(data: pd.DataFrame, style: PlotStyle, y_limits,
                   metric: str | None = None, pvals: pd.DataFrame | None = None):
    """Bracket + label layers for per-facet pairwise p-values, ggpubr-style.

    Brackets stack above each facet's data; when explicit y-limits would clip
    them the upper limit is extended, so the annotation is never cut off. A
    test against indifference (one shown treatment) has no pair to bracket:
    its p-value sits alone above the group, at the height a bracket would.
    Returns ``(layers, effective_y_limits)``.
    """
    import plotnine as p9

    if pvals is None:
        pvals = facet_pvalues(data, metric)
    if pvals.empty:
        return [], y_limits
    levels = (list(data["Treatment"].cat.categories)
              if isinstance(data["Treatment"].dtype, pd.CategoricalDtype)
              else list(dict.fromkeys(data["Treatment"])))
    xpos = {t: i + 1 for i, t in enumerate(levels)}

    lo = float(min(data["Value"].min(),
                   y_limits[0] if y_limits is not None else data["Value"].min()))
    hi = float(max(data["Value"].max(),
                   y_limits[1] if y_limits is not None else data["Value"].max()))
    span = (hi - lo) or 1.0
    step, tick = 0.09 * span, 0.02 * span

    seg_rows, label_rows = [], []
    top = hi
    for phase in pvals["Phase"].unique():
        base = float(data.loc[data["Phase"] == phase, "Value"].max())
        for k, (_, row) in enumerate(pvals[pvals["Phase"] == phase].iterrows()):
            y = base + step * (k + 0.7)
            ## A one-sided headline p says so on the figure (ADR-0017).
            sided = " (one-sided)" if bool(row.get("one_sided", False)) else ""
            if pd.isna(row["b"]):
                ## vs indifference: no bracket to say what the number is,
                ## so the label names itself.
                x1 = x2 = xpos[row["a"]]
                label = f"p = {row['p']:.2g}{sided}"
            else:
                x1, x2 = xpos[row["a"]], xpos[row["b"]]
                seg_rows += [
                    (phase, x1, x2, y, y),           # bracket bar
                    (phase, x1, x1, y, y - tick),    # left tick
                    (phase, x2, x2, y, y - tick),    # right tick
                ]
                label = f"{row['p']:.2g}{sided}"
            label_rows.append((phase, (x1 + x2) / 2, y + tick * 0.6, label))
            top = max(top, y + step * 0.6)
    segments = pd.DataFrame(seg_rows,
                            columns=["Phase", "x", "xend", "y", "yend"])
    labels = pd.DataFrame(label_rows, columns=["Phase", "x", "y", "label"])
    ## Layer data participates in facet layout: plain strings here would union
    ## alphabetically and scramble the phase order, so mirror the categorical.
    if isinstance(data["Phase"].dtype, pd.CategoricalDtype):
        cats = data["Phase"].cat.categories
        segments["Phase"] = pd.Categorical(segments["Phase"], categories=cats,
                                           ordered=True)
        labels["Phase"] = pd.Categorical(labels["Phase"], categories=cats,
                                         ordered=True)

    layers = [
        p9.geom_text(p9.aes(x="x", y="y", label="label"), data=labels,
                     inherit_aes=False, color="#111111",
                     size=style.p_value_pt, va="bottom"),
    ]
    if not segments.empty:          # tests against indifference draw none
        layers.insert(0, p9.geom_segment(
            p9.aes(x="x", xend="xend", y="y", yend="yend"),
            data=segments, inherit_aes=False, color="#111111",
            size=max(style.line_pt * 0.6, 0.3)))
    if y_limits is not None and top > y_limits[1]:
        y_limits = [y_limits[0], top]
    return layers, y_limits


def figure_for(experiment, plot_id: str, spec: PlotSpec, style: PlotStyle):
    metric = plot_type(plot_id)["metric"]
    return build_ggplot(faceted_data(experiment, metric), spec, style)


def save_ggplot(g, path: str, style: PlotStyle, dpi: int = 300) -> str:
    """Write *g* to *path* (format from the suffix), atomically.

    The size comes from the figure's own theme (set by :func:`build_ggplot`),
    which is facet-aware when the style uses a per-facet width. One font is
    forced onto every text, and text stays live (:mod:`labkit.figures`). An
    SVG or PDF gets a PNG of the same figure beside it, at the same dpi, so
    that LabData's AI summaries, which read no SVG, see it."""
    return str(figures.save_figure(g, path, style, dpi, png_copy=True))


def render_png_bytes(g, style: PlotStyle, dpi: int = 120) -> bytes:
    """Raster preview from the SAME figure object the vector save uses."""
    return figures.render_png_bytes(g, style, dpi)


# --------------------------------------------------------------------------
# Headless batch render
# --------------------------------------------------------------------------

def render_all(experiment, fmt: str = "svg", out_dir: str | None = None,
               plot_ids: list[str] | None = None) -> list[str]:
    """Re-render figures straight from ``plot_specs.yaml`` (no editor).

    Renders *plot_ids*, else every plot the file defines, else every plot
    type the experiment's summary can draw, with its defaults. Returns the
    written paths.
    """
    project_dir = getattr(experiment, "project_directory", None) or "."
    specs = load_project_specs(project_dir)
    ids = list(plot_ids or specs.plots.keys()
               or plot_types_for(experiment.arena.summarize().columns).keys())
    out_dir = out_dir or os.path.join(project_dir, FIGURES_DIRNAME)
    region1 = region1_name(experiment)

    written: list[str] = []
    for plot_id in ids:
        if plot_type(plot_id) is None:
            continue
        spec = specs.plots.get(plot_id) or default_spec(plot_id, region1)
        style = specs.style_for(spec)
        g = figure_for(experiment, plot_id, spec, style)
        path = os.path.join(out_dir, f"{plot_id}.{fmt}")
        save_ggplot(g, path, style)
        written.append(path)
    return written
