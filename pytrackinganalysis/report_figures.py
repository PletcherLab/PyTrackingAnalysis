"""Report-native figures: consolidated multi-panel plots built for the page.

These replace the old approach of re-embedding the interactive ``save_plots``
PNGs (which looked "pasted in" — duplicated titles, mismatched aspect, soft at
print scale). Each function here draws a clean multi-panel matplotlib figure
straight from the arena summary and hands it back as a backend-agnostic
:class:`labkit.report.model.Figure` (image bytes + intrinsic size),
so the reporting engine never touches matplotlib and the analysis core never
touches the reporting engine.

Everything is defensive: a panel that cannot be built (missing column, empty
group) is skipped, and a figure that raises is dropped rather than aborting the
report.
"""

from __future__ import annotations

import io

import matplotlib

matplotlib.use("Agg", force=False)
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from labkit.report import model as m

from . import Parameters, removals

# One place for the report's plot look, so every figure reads as a set.
_TREAT_PALETTE = ["#2563eb", "#dc2626", "#16a34a", "#d97706", "#7c3aed", "#0891b2"]
_MEAN_COLOR = "#dc2626"
_GRID = "#e2e8f0"
_INK = "#0f172a"
_MUTED = "#64748b"
_DPI = 200

# Diverging PI gradient for the per-tracker QC bars: −1 red … 0 amber … +1
# green, built from the same palette as the threshold colors elsewhere.
_PI_CMAP = matplotlib.colors.LinearSegmentedColormap.from_list(
    "pi_red_green", ["#dc2626", "#eab308", "#16a34a"])
_NO_PI_COLOR = "#94a3b8"  # tracker with no PI in the window


def _pi_color(pi_value) -> str:
    """Gradient color for a preference index (−1 red … +1 green); grey for
    missing/NaN."""
    if pi_value is None or pi_value != pi_value:
        return _NO_PI_COLOR
    x = (max(-1.0, min(1.0, float(pi_value))) + 1.0) / 2.0
    return matplotlib.colors.to_hex(_PI_CMAP(x))


def _pi_lookup(experiment, window):
    """Tracker Name → FinalPI over *window* (excluded flies included), or
    ``None`` when the experiment's summary carries no PI at all."""
    arena = getattr(experiment, "arena", None)
    if arena is None:
        return None
    try:
        summary = arena.summarize(range_minutes=window, include_excluded=True)
    except Exception:  # noqa: BLE001
        return None
    if summary is None or "FinalPI" not in getattr(summary, "columns", []) \
            or "Name" not in summary.columns:
        return None
    pi = pd.to_numeric(summary["FinalPI"], errors="coerce")
    return dict(zip(summary["Name"].astype(str), pi))


def _add_pi_colorbar(fig, ax, label):
    sm = matplotlib.cm.ScalarMappable(
        norm=matplotlib.colors.Normalize(-1, 1), cmap=_PI_CMAP)
    cbar = fig.colorbar(sm, ax=ax, fraction=0.03, pad=0.02)
    cbar.set_label(label, fontsize=9, color=_INK)
    cbar.ax.tick_params(labelsize=8, colors=_MUTED)
    cbar.outline.set_visible(False)


# A rig split into sides (Valence on Arena Max: T_0..T_17 left, T_18..T_35
# right) draws each side's flies with its own marker, so a difference between
# the sides shows in every per-fly figure. A fly in no side's regions (none
# on a valid plate) is a square, so it is never mistaken for either side.
_SIDE_MARKERS = ("o", "^")
_SIDE_SHAPES = {"o": "circles", "^": "triangles"}
# A triangle fills less of its box than a circle: scaled up to look the same.
_SIDE_AREA = {"^": 1.4}
_NO_SIDE_MARKER = "s"


class _RigSides:
    """Which side of the rig a fly is on, and the marker it is drawn with."""

    def __init__(self, sides: dict):
        self.regions = {str(side): [str(r) for r in regions]
                        for side, regions in sides.items() if regions}
        self.markers = {side: _SIDE_MARKERS[i % len(_SIDE_MARKERS)]
                        for i, side in enumerate(self.regions)}
        self._cache: dict = {}

    def side_of(self, name):
        """The side tracker (or region) *name* is on, else ``None``."""
        name = str(name)
        if name not in self._cache:
            self._cache[name] = next(
                (side for side, regions in self.regions.items()
                 if any(removals.name_in_region(name, r) for r in regions)),
                None)
        return self._cache[name]

    def marker(self, side) -> str:
        return self.markers.get(side, _NO_SIDE_MARKER)

    def ordered(self, drawn) -> list:
        """The sides in *drawn*, plate order first, ``None`` last."""
        return [s for s in [*self.regions, None] if s in drawn]

    def label(self, side) -> str:
        if side is None:
            return "No side"
        regions = self.regions[side]
        return f"{side} ({regions[0]}–{regions[-1]})"

    def caption(self, drawn) -> str:
        """The sentence a figure's caption gains: what each marker means."""
        parts = [f"{_SIDE_SHAPES.get(self.marker(side), 'markers')} = "
                 f"{side.lower()} side of the rig ({self.regions[side][0]}–"
                 f"{self.regions[side][-1]})"
                 for side in self.ordered(drawn) if side is not None]
        if None in drawn:
            parts.append("squares = a region on neither side")
        if not parts:
            return ""
        text = "; ".join(parts)
        return " " + text[0].upper() + text[1:] + "."


def _rig_sides(experiment):
    """The experiment's rig split into sides, from its Experiment Type (only
    Valence on Arena Max has sides), or ``None``."""
    rig_sides = getattr(getattr(experiment, "experiment_type", None),
                        "rig_sides", None)
    if rig_sides is None:
        return None
    try:
        sides = rig_sides(_global_cfg(experiment).get("tracking_rig"))
    except Exception:  # noqa: BLE001
        return None
    return _RigSides(sides) if isinstance(sides, dict) and sides else None


def _point_names(frame: pd.DataFrame) -> pd.Series:
    """Each row's tracker name (else its region), for finding its side."""
    for col in ("Name", "TrackingRegion"):
        if col in frame.columns:
            return frame[col].astype(str)
    return pd.Series([""] * len(frame), index=frame.index)


def _scatter_by_side(ax, x, vals, names, sides, **style) -> set:
    """Scatter one group's points. With *sides*, each fly takes its side's
    marker; returns the sides drawn (empty without *sides*)."""
    if sides is None:
        ax.scatter(x, vals, **style)
        return set()
    marks = [sides.side_of(n) for n in names]
    drawn = set(marks)
    for side in sides.ordered(drawn):
        sel = np.array([s == side for s in marks])
        marker = sides.marker(side)
        ax.scatter(x[sel], vals[sel], marker=marker,
                   **{**style, "s": style.get("s", 16) * _SIDE_AREA.get(marker, 1)})
    return drawn


def _add_side_legend(fig, sides, drawn):
    """The marker key, one row above the figure's top right — outside every
    panel, so it never covers data or another legend."""
    if sides is None or not drawn:
        return
    from matplotlib.lines import Line2D
    handles = [Line2D([], [], linestyle="none", marker=sides.marker(side),
                      markersize=5.5 * _SIDE_AREA.get(sides.marker(side), 1) ** 0.5,
                      markerfacecolor=_MUTED,
                      markeredgecolor="white", markeredgewidth=0.4,
                      label=sides.label(side))
               for side in sides.ordered(drawn)]
    fig.legend(handles=handles, loc="lower right", bbox_to_anchor=(1.0, 1.0),
               ncol=len(handles), frameon=False, fontsize=8,
               handletextpad=0.3, columnspacing=1.2)


def _side_caption(caption, sides, drawn) -> str:
    return caption + sides.caption(drawn) if sides is not None and drawn \
        else caption


def _style_ax(ax):
    ax.set_facecolor("white")
    ax.grid(True, axis="y", color=_GRID, linewidth=0.7)
    ax.set_axisbelow(True)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    for spine in ("left", "bottom"):
        ax.spines[spine].set_color("#cbd5e1")
    ax.tick_params(colors=_MUTED, labelsize=8)


def _fig_to_block(fig, title=None, caption=None) -> m.Figure:
    """Rasterize *fig* to PNG bytes and wrap it as a model Figure block."""
    from PIL import Image

    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=_DPI, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    data = buf.getvalue()
    w, h = Image.open(io.BytesIO(data)).size
    return m.Figure(data=data, fmt="png", width_in=w / _DPI, height_in=h / _DPI,
                    title=title, caption=caption)


def _treatments(summary: pd.DataFrame) -> list[str]:
    """Ordered, non-blank treatment levels present in the summary — the same
    rule as ``Arena._treatment_arms``, so the report and Stats.txt agree on
    how many arms an experiment has."""
    if "Treatment" not in summary.columns:
        return []
    seen: list[str] = []
    ## fillna: under pandas 3 astype(str) keeps NaN/None as a float NaN.
    for value in summary["Treatment"].fillna("").astype(str):
        v = value.strip()
        if v and v.lower() != "nan" and v not in seen:
            seen.append(v)
    return seen


def _numeric(summary: pd.DataFrame, col: str) -> pd.Series:
    return pd.to_numeric(summary.get(col), errors="coerce")


def _sem(vals) -> float:
    """Standard error of the mean; 0 for a single observation."""
    return float(np.std(vals, ddof=1) / np.sqrt(len(vals))) if len(vals) > 1 else 0.0


def _strip_panel(ax, summary, metric, treatments, ylabel, ylim=None,
                 ref_line=None, sides=None) -> set:
    """One metric-by-treatment panel: jittered points plus a mean bar with SEM
    whiskers per group. With *sides* each fly takes its side's marker; returns
    the sides drawn."""
    _style_ax(ax)
    rng = np.random.default_rng(0)
    drawn: set = set()
    for i, treat in enumerate(treatments):
        mask = summary["Treatment"].astype(str).str.strip() == treat
        values = _numeric(summary[mask], metric)
        vals = values.dropna().values
        color = _TREAT_PALETTE[i % len(_TREAT_PALETTE)]
        if len(vals):
            x = i + (rng.random(len(vals)) - 0.5) * 0.28
            names = (_point_names(summary[mask])[values.notna()].values
                     if sides is not None else None)
            drawn |= _scatter_by_side(
                ax, x, vals, names, sides, s=16, color=color, alpha=0.65,
                edgecolor="white", linewidth=0.4, zorder=3)
            mean = float(np.mean(vals))
            ax.hlines(mean, i - 0.28, i + 0.28, color=_MEAN_COLOR,
                      linewidth=2.2, zorder=4)
            ax.errorbar(i, mean, yerr=_sem(vals), fmt="none",
                        ecolor=_MEAN_COLOR, elinewidth=1.3, capsize=3, zorder=4)
            # Label just above the right end of the mean bar so it never sits on
            # top of the jittered points or the line itself.
            ax.annotate(f"{mean:.3g}", xy=(i + 0.3, mean), fontsize=7,
                        color=_MEAN_COLOR, va="bottom", ha="left", zorder=5)
    if ref_line is not None:
        ax.axhline(ref_line, color="#94a3b8", linewidth=0.8, linestyle="--")
    ax.set_xticks(range(len(treatments)))
    ax.set_xticklabels([f"{t}\n(n={int(_numeric(summary[summary['Treatment'].astype(str).str.strip()==t], metric).notna().sum())})"
                        for t in treatments])
    ax.set_ylabel(ylabel, fontsize=9, color=_INK)
    if ylim is not None:
        ax.set_ylim(*ylim)
    return drawn


def _activity_panel(ax, summary, treatments):
    """Stacked mean activity composition per treatment."""
    _style_ax(ax)
    parts = [("PercWalking", "#2563eb"), ("PercMicro", "#38bdf8"),
             ("PercResting", "#94a3b8"), ("PercSleeping", "#1e293b")]
    present = [(c, col) for c, col in parts if c in summary.columns]
    if not present:
        return False
    bottoms = np.zeros(len(treatments))
    for col, color in present:
        heights = []
        for treat in treatments:
            mask = summary["Treatment"].astype(str).str.strip() == treat
            heights.append(float(_numeric(summary[mask], col).mean()))
        heights = np.nan_to_num(np.array(heights))
        ax.bar(range(len(treatments)), heights, bottom=bottoms, width=0.6,
               color=color, label=col.replace("Perc", ""), edgecolor="white",
               linewidth=0.5)
        bottoms += heights
    ax.set_xticks(range(len(treatments)))
    ax.set_xticklabels(treatments)
    ax.set_ylabel("Mean activity fraction", fontsize=9, color=_INK)
    ax.set_ylim(0, 1)
    # Legend below the panel so it never collides with the panel title above.
    ax.legend(fontsize=7, frameon=False, ncol=4, loc="upper center",
              bbox_to_anchor=(0.5, -0.08), columnspacing=1.0, handlelength=1.2)
    return True


def _phase_label(window) -> str:
    """Human phase label for a ``(start, end)`` facet window, e.g. '10–70', '70+'."""
    start, end = window

    def fmt(v):
        return f"{int(v)}" if float(v) == int(v) else f"{v:g}"

    if end == float("inf"):
        return f"{fmt(start)}+"
    return f"{fmt(start)}–{fmt(end)}"


def _treatment_dot_panel(ax, sub, metric, treatments, ylim=None, ref_line=None,
                         threshold=None, sides=None) -> set:
    """One facet's panel: per-treatment jittered dots with a mean point and SEM
    bars overlaid. *sub* is the summary already restricted to one facet window.

    ``threshold`` draws a dashed criterion line (e.g. the Low-Transition
    Exclusion's ``min_transitions``) so the cut is visually auditable. With
    *sides* each fly takes its side's marker; returns the sides drawn."""
    _style_ax(ax)
    rng = np.random.default_rng(0)
    drawn: set = set()
    for i, treat in enumerate(treatments):
        mask = sub["Treatment"].astype(str).str.strip() == treat
        values = _numeric(sub[mask], metric)
        vals = values.dropna().values
        color = _TREAT_PALETTE[i % len(_TREAT_PALETTE)]
        if len(vals):
            x = i + (rng.random(len(vals)) - 0.5) * 0.32
            names = (_point_names(sub[mask])[values.notna()].values
                     if sides is not None else None)
            drawn |= _scatter_by_side(
                ax, x, vals, names, sides, s=14, color=color, alpha=0.55,
                edgecolor="white", linewidth=0.35, zorder=3)
            ax.errorbar(i, float(np.mean(vals)), yerr=_sem(vals), fmt="D",
                        color=_MEAN_COLOR, markersize=4.5, elinewidth=1.5,
                        capsize=3.5, zorder=5)
    if ref_line is not None:
        ax.axhline(ref_line, color="#94a3b8", linewidth=0.8, linestyle="--")
    if threshold is not None:
        ax.axhline(threshold, color=_MEAN_COLOR, linewidth=0.9, linestyle=":")
        ax.annotate(f"min {threshold:.3g}", xy=(0.02, threshold), fontsize=6.5,
                    color=_MEAN_COLOR, va="bottom", ha="left",
                    xycoords=ax.get_yaxis_transform())
    ax.set_xticks(range(len(treatments)))
    ax.set_xticklabels(
        [f"{t}\n(n={int(_numeric(sub[sub['Treatment'].astype(str).str.strip() == t], metric).notna().sum())})"
         for t in treatments], fontsize=7)
    ax.set_xlim(-0.6, len(treatments) - 0.4)
    if ylim is not None:
        ax.set_ylim(*ylim)
    return drawn


def build_analysis_figures(experiment) -> list[m.Figure]:
    """Consolidated analysis figures appropriate for the experiment's type."""
    tt = experiment.parameters.get_tracking_type()
    T = Parameters.TrackingType
    blocks: list[m.Figure] = []

    remove_partners = tt in (T.PAIRWISEINTERACTIONTRACKER,
                             T.PAIRWISEINTERACTIONCOUNTER)
    try:
        summary = experiment.arena.summarize(remove_partners=remove_partners)
    except Exception:  # noqa: BLE001
        return blocks
    treatments = _treatments(summary)
    if not treatments:
        return blocks
    sides = _rig_sides(experiment)

    # --- Choice / preference (two-choice tracker & counter) ----------------
    if {"FinalPI", "FinalPercentage"} & set(summary.columns):
        try:
            fig, axes = plt.subplots(1, 2, figsize=(9, 4.2))
            drawn = _strip_panel(axes[0], summary, "FinalPI", treatments,
                                 "Final PI", ylim=(-1.05, 1.05), ref_line=0.0,
                                 sides=sides)
            axes[0].set_title("Preference index", fontsize=10, color=_INK)
            drawn |= _strip_panel(axes[1], summary, "FinalPercentage",
                                  treatments, "Final percentage",
                                  ylim=(-0.02, 1.02), ref_line=0.5, sides=sides)
            axes[1].set_title("Percentage in region 1", fontsize=10, color=_INK)
            fig.tight_layout()
            _add_side_legend(fig, sides, drawn)
            blocks.append(_fig_to_block(
                fig, title="Choice",
                caption=_side_caption(
                    "Per-animal final preference index and percentage by "
                    "treatment. Red bar = group mean; dashed line = "
                    "indifference.", sides, drawn)))
        except Exception:  # noqa: BLE001
            plt.close("all")

    # --- Locomotion (any tracker-class type carrying distance) -------------
    if "TotalDistancePerMin" in summary.columns:
        try:
            has_activity = any(c in summary.columns for c in
                               ("PercWalking", "PercResting"))
            ncols = 2 if has_activity else 1
            fig, axes = plt.subplots(1, ncols, figsize=(4.6 * ncols, 4.2),
                                     squeeze=False)
            drawn = _strip_panel(axes[0][0], summary, "TotalDistancePerMin",
                                 treatments, "Distance (mm/min)", sides=sides)
            axes[0][0].set_title("Locomotion", fontsize=10, color=_INK)
            if has_activity:
                ok = _activity_panel(axes[0][1], summary, treatments)
                axes[0][1].set_title("Activity budget", fontsize=10, color=_INK)
                if not ok:
                    axes[0][1].set_visible(False)
            fig.tight_layout()
            _add_side_legend(fig, sides, drawn)
            blocks.append(_fig_to_block(
                fig, title="Locomotion & activity",
                caption=_side_caption(
                    "Distance travelled per minute (red bar = group mean) "
                    "and mean activity composition by treatment.",
                    sides, drawn)))
        except Exception:  # noqa: BLE001
            plt.close("all")

    # --- Adjusted X position (x-choice) ------------------------------------
    if "AvgAdjX_mm" in summary.columns:
        try:
            fig, ax = plt.subplots(figsize=(5.2, 4.2))
            drawn = _strip_panel(ax, summary, "AvgAdjX_mm", treatments,
                                 "Adjusted X (mm)", ref_line=0.0, sides=sides)
            ax.set_title("Position preference", fontsize=10, color=_INK)
            fig.tight_layout()
            _add_side_legend(fig, sides, drawn)
            blocks.append(_fig_to_block(
                fig, title="Adjusted X position",
                caption=_side_caption(
                    "Mean polarity-adjusted X position by treatment.",
                    sides, drawn)))
        except Exception:  # noqa: BLE001
            plt.close("all")

    # --- Interactions (pairwise) -------------------------------------------
    interacting_cols = [c for c in summary.columns
                        if c.startswith("PercentInteracting_")]
    if interacting_cols:
        try:
            ncols = len(interacting_cols)
            fig, axes = plt.subplots(1, ncols, figsize=(4.6 * ncols, 4.2),
                                     squeeze=False)
            drawn = set()
            for j, col in enumerate(interacting_cols):
                dist = col.rsplit("_", 1)[-1]
                drawn |= _strip_panel(axes[0][j], summary, col, treatments,
                                      "Fraction of frames", ylim=(-0.02, 1.02),
                                      sides=sides)
                axes[0][j].set_title(f"Interacting < {dist} mm", fontsize=10,
                                     color=_INK)
            fig.tight_layout()
            _add_side_legend(fig, sides, drawn)
            blocks.append(_fig_to_block(
                fig, title="Social interactions",
                caption=_side_caption(
                    "Fraction of valid frames spent within each interaction "
                    "distance, by treatment.", sides, drawn)))
        except Exception:  # noqa: BLE001
            plt.close("all")

    return blocks


def build_faceted_figures(experiment) -> list[m.Figure]:
    """Per-phase (faceted) figures, restoring the old report's faceted section.

    Returns an empty list when no ``facet_cutoffs`` are configured. Each metric
    is shown across the configured phases, grouped by treatment, mirroring the
    metrics that ``_TRACKING_TYPE_METRICS`` compares statistically.
    """
    blocks: list[m.Figure] = []
    cutoffs = getattr(experiment, "facet_cutoffs", None)
    if cutoffs is None:
        return blocks

    tt = experiment.parameters.get_tracking_type()
    T = Parameters.TrackingType
    remove_partners = tt in (T.PAIRWISEINTERACTIONTRACKER,
                             T.PAIRWISEINTERACTIONCOUNTER)
    try:
        fsummary = experiment.arena.summarize_facet(
            cutoffs, remove_partners=remove_partners)
    except Exception:  # noqa: BLE001
        return blocks
    if fsummary is None or len(fsummary) == 0 or "FacetRange" not in fsummary.columns:
        return blocks

    treatments = _treatments(fsummary)
    if not treatments:
        return blocks
    # Ordered, de-duplicated phases as they appear.
    phases: list = []
    for w in fsummary["FacetRange"]:
        if w not in phases:
            phases.append(w)

    # Named phase labels: the config's facet_labels first, then the Experiment
    # Type's defaults (e.g. Valence: Acclimation/Experiment/Cooldown), then
    # minute ranges.
    exp_type = getattr(experiment, "experiment_type", None)
    if exp_type is not None:
        global_cfg = (getattr(experiment, "config", None) or {}).get("global") or {}
        phase_labels = exp_type.phase_labels_for(phases, global_cfg)
    else:
        phase_labels = [_phase_label(w) for w in phases]

    # The Low-Transition Exclusion threshold, drawn on the Transitions figure's
    # Primary-Phase panel so the criterion's cut is visually auditable. The
    # figure plots a rate (transitions/min), so the count criterion is
    # converted via the primary phase's duration; an unbounded primary window
    # has no defined duration, so no line is drawn.
    threshold_rate, primary_idx = None, None
    if exp_type is not None:
        try:
            threshold = exp_type.resolve_min_transitions(
                (getattr(experiment, "config", None) or {}).get("global") or {})
        except Exception:  # noqa: BLE001
            threshold = None
        if threshold:
            primary_idx = 1 if len(phases) >= 2 else 0
            start, end = phases[primary_idx]
            if end != float("inf") and float(end) > float(start):
                threshold_rate = threshold / (float(end) - float(start))

    sides = _rig_sides(experiment)

    def _facet_figure(metric, ylabel, title, caption, ylim=None, ref=None,
                      threshold_at=None, share_y=True):
        """One figure for *metric*: a panel per facet phase, each with
        per-treatment dots and a mean point with SEM bars. ``share_y=False``
        gives each phase its own y axis — right for unbounded metrics whose
        range shifts across phases (movement, transitions)."""
        if metric not in fsummary.columns:
            return
        try:
            fig, axes = plt.subplots(
                1, len(phases), figsize=(max(3.0, 1.1 * len(treatments)) * len(phases), 4.2),
                sharey=share_y, squeeze=False)
            drawn: set = set()
            for pi, (window, plabel) in enumerate(zip(phases, phase_labels)):
                sub = fsummary[fsummary["FacetRange"] == window]
                drawn |= _treatment_dot_panel(
                    axes[0][pi], sub, metric, treatments, ylim=ylim,
                    ref_line=ref,
                    threshold=threshold_at if pi == primary_idx else None,
                    sides=sides)
                axes[0][pi].set_title(plabel, fontsize=10, color=_INK)
            axes[0][0].set_ylabel(ylabel, fontsize=9, color=_INK)
            # No matplotlib suptitle: the reportlab block title already labels
            # the figure, so a suptitle would duplicate it and waste space.
            fig.tight_layout()
            _add_side_legend(fig, sides, drawn)
            blocks.append(_fig_to_block(
                fig, title=title, caption=_side_caption(caption, sides, drawn)))
        except Exception:  # noqa: BLE001
            plt.close("all")

    region1 = _region1_name(experiment)
    _facet_figure(
        "FinalPI", "PI", "Preference index by phase",
        "Per-animal preference index in each phase, by treatment. Red point = "
        "group mean ± SEM; dashed line = indifference.",
        ylim=(-1.05, 1.05), ref=0.0)
    _facet_figure(
        "FinalPercentage", f"% time in {region1}",
        f"Time in {region1} by phase",
        f"Fraction of time each animal spent in the {region1} region in each "
        "phase, by treatment. Red point = group mean ± SEM; dashed line = "
        "indifference.",
        ylim=(-0.02, 1.02), ref=0.5)
    _facet_figure(
        "TransitionsPerMin", "Transitions/min", "Transitions by phase",
        "Region transitions per minute in each phase, by treatment — a rate, "
        "so phases of different durations compare directly. Red point = group "
        "mean ± SEM. Each phase has its own y axis."
        + (" Dotted line = the exclusion criterion (min_transitions ÷ phase "
           "duration) in the phase it is measured over."
           if threshold_rate else ""),
        threshold_at=threshold_rate, share_y=False)
    _facet_figure(
        "TotalDistancePerMin", "Movement (mm/min)", "Movement by phase",
        "Average movement (distance travelled per minute) in each phase, by "
        "treatment. Red point = group mean ± SEM. Each phase has its own "
        "y axis.",
        share_y=False)
    _facet_figure(
        "AvgAdjX_mm", "Adjusted X (mm)", "Position by phase",
        "Mean polarity-adjusted X position in each phase, by treatment. Red "
        "point = group mean ± SEM.",
        ref=0.0)
    _facet_figure(
        "CentrophobismIndex", "Centrophobism Index", "Centrophobism by phase",
        "Centrophobism Index over walking frames in each phase, by treatment: "
        "P(periphery) − P(centre zone), 0 = uniform use (dashed), positive = "
        "avoids the open centre. Red point = group mean ± SEM.",
        ylim=(-1.05, 1.05), ref=0.0)
    _facet_figure(
        "ExplorationAUC", "Exploration AUC", "Exploration by phase",
        "Mean share of the arena the body footprint had covered across each "
        "phase, by treatment — higher means explored sooner. Red point = group "
        "mean ± SEM.",
        ylim=(-0.02, 1.02))
    for col in fsummary.columns:
        if col.startswith("PercentInteracting_"):
            dist = col.rsplit("_", 1)[-1]
            _facet_figure(
                col, f"Fraction of frames < {dist} mm",
                f"Interactions < {dist} mm by phase",
                "Fraction of valid frames interacting in each phase, by "
                "treatment. Red point = group mean ± SEM.",
                ylim=(-0.02, 1.02))

    return blocks


def _arena_figure(plot):
    """The figure an Arena plot method draws, captured instead of shown."""
    original = plt.show
    plt.show = lambda *a, **k: None
    try:
        plot()
    finally:
        plt.show = original
    return plt.gcf()


def build_ddrop_sections(experiment) -> list:
    """DDrop report blocks (ADR-0022): the climb by treatment, then the
    analyses a Project report shows too, the key measures fly by fly first.
    A block that cannot be drawn is skipped."""
    from . import ddrop

    arena = experiment.arena
    blocks: list = []
    for plot, title, caption in (
            (arena.plot_ddrop_climbing, "Climbing",
             "Left: median height in the tube over every trial in the analysis "
             "(band: the middle half of trials); a fly not yet seen counts as "
             "at the bottom. Right: the share of knock-down trials in which "
             f"the fly had passed {max(ddrop.CLIMB_HEIGHTS)}% of the tube."),):
        try:
            blocks.append(_fig_to_block(_arena_figure(plot), title=title,
                                        caption=caption))
        except Exception:  # noqa: BLE001
            plt.close("all")
    try:
        flies = arena.summarize()
        trials = arena.summarize(per_trial=True)
    except Exception:  # noqa: BLE001
        return blocks
    return blocks + ddrop_analysis_blocks(
        flies, trials, float(experiment.parameters.observation_seconds),
        arena.experiment_name,
        measures=ddrop.parameters_tested(experiment.parameters))


def _fmt_p(value) -> str:
    return "—" if value is None or value != value else f"{value:.3g}"


def ddrop_analysis_blocks(flies, trials, observation, title,
                          max_effects: int = 15, measures=None,
                          block: bool = True, figure_flies=None,
                          figure_caption: str = "") -> list:
    """The DDrop analyses (ADR-0023) as report blocks, for one recording or
    a Project's pooled flies: latency curves and their tests, reaching the
    top, the measures' structure and Climbing Index, and the effect table.
    A block that cannot be built is skipped. *measures* are the ones the
    key-measures figure plots, the tested ones; None means the default.

    In a Project: *block* is its Experiment factor (the replicate stratifies
    and adjusts the models); *figure_flies* are the flies the key-measures
    figure draws, corrected to the average experiment where the experiments
    differ, and *figure_caption* says so."""
    from . import ddrop_analysis as da

    from . import ddrop

    project = "Experiment" in getattr(flies, "columns", []) \
        and flies["Experiment"].nunique() > 1
    blocks: list = []

    try:
        if measures is None:
            measures = ddrop.default_tested(
                observation_seconds=observation,
                checkpoint_seconds=ddrop.DEFAULT_CHECKPOINT_SECONDS)
        measures = [name for name in measures if name in flies.columns]
        blocks.append(_fig_to_block(
            da.metrics_figure(flies if figure_flies is None else figure_flies,
                              measures, title),
            title="Key measures, per fly",
            caption="One dot per fly, its trials averaged"
                    + (", every replicate's flies pooled" if project else "")
                    + "; black bar = treatment mean. "
                    + "; ".join(f"{name}: {ddrop.metric_label(name)}"
                                for name in measures)
                    + ". Latencies count only the trials the fly was knocked "
                      "down in."
                    + (f" {figure_caption}" if figure_caption else "")))
    except Exception:  # noqa: BLE001
        plt.close("all")

    tests = []
    if trials is not None:
        try:
            tests = da.latency_tests(trials, observation, block=block)
            blocks.append(_fig_to_block(
                da.latency_figure(trials, observation, title, tests),
                title="Latency to each height",
                caption="Share of knock-down trials in which the fly had passed "
                        "each height, over the observation (Kaplan–Meier; trials "
                        "are censored only at its end). Trials a fly started "
                        "above 25% of the tube in are left out."))
        except Exception:  # noqa: BLE001
            plt.close("all")
    rows, levels = [], []
    for test in tests:
        for r in test["rows"] or [None]:
            reached = ", ".join(f"{t} {a}/{n}" for t, (a, n) in test["reached"].items())
            if r is None:
                rows.append([f"{test['height']}%", reached, "—", "—",
                             _fmt_p(test["p_logrank"]), test["note"] or "—"])
                levels.append(None)
                continue
            rows.append([f"{test['height']}%", reached,
                         f"{r['level']} vs {r['reference']}: {r['hr']:.2f} "
                         f"[{r['lo']:.2f}, {r['hi']:.2f}]",
                         _fmt_p(r["p"]), _fmt_p(test["p_logrank"]), test["note"] or ""])
            levels.append(m.Level.OK if r["p"] < 0.05 else None)
    if trials is not None:
        try:
            reached = da.reached_tests(trials, block=block)
            gee = "logistic GEE"
            if reached["adjusted"]:
                gee += f"; experiments differ? p = {_fmt_p(reached['p_experiment'])}"
            elif reached["experiment_note"]:
                gee += f"; replicates pooled: {reached['experiment_note']}"
            for r in reached["rows"] or [None]:
                counts = ", ".join(f"{t} {a}/{n}"
                                   for t, (a, n) in reached["reached"].items())
                if r is None:
                    rows.append([f"Reached {reached['height']}%", counts, "—", "—",
                                 "—", reached["note"] or "—"])
                    levels.append(None)
                    continue
                rows.append([f"Reached {reached['height']}%", counts,
                             f"{r['level']} vs {r['reference']}: OR {r['or']:.2f} "
                             f"[{r['lo']:.2f}, {r['hi']:.2f}]",
                             _fmt_p(r["p"]), "—", reached["note"] or gee])
                levels.append(m.Level.OK if r["p"] < 0.05 else None)
        except Exception:  # noqa: BLE001
            pass
    if rows:
        blocks.append(m.Table(
            columns=["Height", "Reached / trials", "Hazard or odds ratio [95% CI]",
                     "p (clustered)", "Log-rank p", "Note"],
            rows=rows, row_levels=levels, title="Latency and reaching the top",
            caption="Cox model (hazard ratio > 1: passes the height sooner) and "
                    "logistic GEE (odds ratio > 1: reaches 90% more often), each "
                    "treatment against the first, standard errors clustered by "
                    "fly so repeated drops of one fly count once"
                    + ("; stratified by (Cox) or adjusted for (GEE) replicate, "
                       "where the replicate can be told apart from the "
                       "treatment" if project and block
                       else "; replicates pooled (the experiment is not "
                            "treated as a factor)" if project else "")
                    + ". Log-rank treats every trial as independent. Exploratory; "
                      "uncorrected."))

    try:
        _index, used = da.climbing_index(flies)
        blocks.append(_fig_to_block(
            da.structure_figure(flies, title),
            title="How the measures hang together",
            caption="Left: Spearman correlations between measures, per fly. "
                    "Middle: the flies on the first two principal components of "
                    "the standardized measures. Right: the Climbing Index, each "
                    "fly's mean signed z-score over " + ", ".join(used)
                    + " (latency negated, so higher = climbs better); black bar "
                      "= treatment mean."))
    except Exception:  # noqa: BLE001
        plt.close("all")
    index_tests = da.climbing_index_tests(flies)
    if len(index_tests):
        blocks.append(m.Table(
            columns=["Group A", "Group B", "Mean A", "Mean B", "Cohen's d", "Welch p"],
            rows=[[f"{r['A']} (n={r['n_A']})", f"{r['B']} (n={r['n_B']})",
                   f"{r['Mean_A']:+.2f}", f"{r['Mean_B']:+.2f}",
                   f"{r['CohenD']:+.2f}", _fmt_p(r["p"])]
                  for _, r in index_tests.iterrows()],
            title="Climbing Index",
            caption="Exploratory; a summary of the measures, not an extra "
                    "outcome."))

    table = da.effects(flies)
    if len(table):
        shown = table.head(max_effects)
        blocks.append(m.Table(
            columns=["Measure", "Group A", "Group B", "Mean A", "Mean B",
                     "Cohen's d", "p", "q (BH)"],
            rows=[[r["Measure"], f"{r['A']} (n={r['n_A']})", f"{r['B']} (n={r['n_B']})",
                   f"{r['Mean_A']:.3g}", f"{r['Mean_B']:.3g}", f"{r['CohenD']:+.2f}",
                   _fmt_p(r["p"]), _fmt_p(r["q"])] for _, r in shown.iterrows()],
            row_levels=[m.Level.OK if r["q"] < 0.05 else None
                        for _, r in shown.iterrows()],
            title="Every measure, every pair of treatments",
            caption=f"Per fly{', pooled across replicates' if project else ''}: "
                    "Welch's t, Cohen's d (B − A over the pooled SD), q = "
                    "Benjamini–Hochberg over all "
                    f"{len(table)} rows; green = q < 0.05."
                    + (f" The {len(shown)} smallest p are shown; all are in "
                       "_DDrop_Effects.csv." if len(table) > len(shown) else "")))
    return blocks


def _ddrop_qc_figures(experiment) -> list:
    """DDrop QC: every trial's height traces. Per-tube bars would run to
    hundreds; each tube's tracking quality is in the QC CSV."""
    try:
        fig = _arena_figure(experiment.arena.plot_ddrop_trials)
    except Exception:  # noqa: BLE001
        plt.close("all")
        return []
    return [_fig_to_block(
        fig, title="Every trial",
        caption="Height in the tube over each trial's observation, one line "
                "per tube, coloured by treatment; dashed lines mark the climb "
                "heights. Straight segments bridge frames the fly was not tracked. "
                "Each tube's tracking quality is in the QC folder's "
                "data-quality CSV.")]


def _mark_rows_by_side(fig, ax, names, sides) -> set:
    """In a per-tracker bar chart, each row's side marker between its
    tracker name and the axis. Returns the sides drawn (empty without
    *sides*)."""
    if sides is None:
        return set()
    from matplotlib import transforms
    ## x: 6 points left of the axis whatever the scale; y: the row. The
    ## marker takes the tick's place.
    where = transforms.offset_copy(ax.get_yaxis_transform(), fig=fig,
                                   x=-6, y=0, units="points")
    ax.tick_params(axis="y", length=0, pad=12)
    marks = [sides.side_of(n) for n in names]
    drawn = set(marks)
    for side in sides.ordered(drawn):
        rows = [i for i, s in enumerate(marks) if s == side]
        marker = sides.marker(side)
        ax.scatter([0.0] * len(rows), rows, transform=where, marker=marker,
                   s=22 * _SIDE_AREA.get(marker, 1), color=_INK,
                   linewidth=0, clip_on=False, zorder=5)
    return drawn


def build_qc_figures(experiment) -> list[m.Figure]:
    """A per-tracker data-quality figure, when the type supports it."""
    blocks: list[m.Figure] = []
    arena = experiment.arena
    from .Arena import summarizes_flies
    if summarizes_flies(getattr(experiment, "parameters", None)):
        return _ddrop_qc_figures(experiment)
    try:
        if not arena.supports_data_quality():
            return blocks
        dq = arena.get_data_quality()
    except Exception:  # noqa: BLE001
        return blocks
    if dq is None or len(dq) == 0 or "HighQuality" not in dq.columns:
        return blocks

    # PI over the Primary (Experiment) phase colors the QC bars: it puts the
    # behavioral outcome next to each tracker's recording quality.
    windows, wlabels = _facet_windows_and_labels(experiment)
    if windows:
        primary_win, primary_label = _primary_phase(windows, wlabels)
    else:
        primary_win, primary_label = (0, 0), "whole recording"
    pi_by_name = _pi_lookup(experiment, primary_win)
    pi_caption = (f" Bar color = preference index during the {primary_label} "
                  "phase (red −1 … green +1; grey = no PI data).")
    sides = _rig_sides(experiment)

    try:
        hq = pd.to_numeric(dq["HighQuality"], errors="coerce")
        order = hq.sort_values(na_position="first").index
        hq_sorted = hq.loc[order]
        label_col = next((c for c in ("Tracker", "Name") if c in dq.columns), None)
        labels = (dq.loc[order, label_col] if label_col is not None
                  else pd.Series(order, index=order)).astype(str)
        if pi_by_name is not None:
            colors = [_pi_color(pi_by_name.get(name)) for name in labels]
        else:
            colors = ["#16a34a" if (v == v and v >= 0.90)
                      else "#d97706" if (v == v and v >= 0.80)
                      else "#dc2626" for v in hq_sorted]
        n = len(hq_sorted)
        # Taller rows and larger type than the analysis figures: this chart is
        # read tracker-by-tracker, so the names and scale must stay legible.
        fig, ax = plt.subplots(figsize=(9, max(3.2, 0.32 * n + 1.2)))
        _style_ax(ax)
        ax.grid(True, axis="x", color=_GRID, linewidth=0.7)
        ax.barh(range(n), hq_sorted.fillna(0).values, color=colors,
                edgecolor="white", linewidth=0.4)
        ax.axvline(0.90, color="#94a3b8", linewidth=0.9, linestyle="--")
        ax.set_yticks(range(n))
        ax.set_yticklabels(labels.values, fontsize=10)
        ax.tick_params(axis="x", labelsize=10)
        ax.set_xlim(0, 1)
        ax.set_xlabel("Fraction high-quality frames", fontsize=13, color=_INK)
        ax.set_title("Per-tracker data quality", fontsize=14, color=_INK)
        drawn = _mark_rows_by_side(fig, ax, labels.values, sides)
        if pi_by_name is not None:
            _add_pi_colorbar(fig, ax, f"PI ({primary_label})")
        fig.tight_layout()
        _add_side_legend(fig, sides, drawn)
        blocks.append(_fig_to_block(
            fig, title="Data quality",
            caption=_side_caption(
                "High-quality frame fraction per tracker. Dashed line = "
                "0.90 threshold."
                + (pi_caption if pi_by_name is not None else
                   " Green ≥ 0.90, amber ≥ 0.80, red below."), sides, drawn)))
    except Exception:  # noqa: BLE001
        plt.close("all")
    blocks += _qc_metric_bars(experiment, pi_by_name, primary_label, sides)
    return blocks


def _tracker_bar_figure(summary, metric, title, xlabel, caption,
                        threshold=None, pi_by_name=None, pi_label=None,
                        sides=None):
    """A QC-style horizontal per-tracker bar chart for one summary metric,
    matching the data-quality figure's look.

    With *pi_by_name* (Name → Experiment-phase PI) the bars take the diverging
    PI gradient (−1 red … +1 green, grey = no PI) with a colorbar. Otherwise a
    *threshold* colors bars red below it and green above; without either, bars
    are neutral. A threshold always draws its dashed criterion line. With
    *sides* each row carries its side's marker beside the tracker name."""
    if summary is None or len(summary) == 0 \
            or metric not in getattr(summary, "columns", []) \
            or "Name" not in summary.columns:
        return None
    try:
        vals = pd.to_numeric(summary[metric], errors="coerce")
        order = vals.sort_values(na_position="first").index
        vals_sorted = vals.loc[order]
        labels = summary.loc[order, "Name"].astype(str)
        if pi_by_name is not None:
            colors = [_pi_color(pi_by_name.get(name)) for name in labels]
        elif threshold is not None:
            colors = ["#dc2626" if (v != v or v < threshold) else "#16a34a"
                      for v in vals_sorted]
        else:
            colors = ["#2563eb"] * len(vals_sorted)
        n = len(vals_sorted)
        fig, ax = plt.subplots(figsize=(9, max(3.2, 0.32 * n + 1.2)))
        _style_ax(ax)
        ax.grid(True, axis="x", color=_GRID, linewidth=0.7)
        ax.barh(range(n), vals_sorted.fillna(0).values, color=colors,
                edgecolor="white", linewidth=0.4)
        if threshold is not None:
            ax.axvline(threshold, color="#94a3b8", linewidth=0.9,
                       linestyle="--")
        ax.set_yticks(range(n))
        ax.set_yticklabels(labels.values, fontsize=10)
        ax.tick_params(axis="x", labelsize=10)
        ax.set_xlabel(xlabel, fontsize=13, color=_INK)
        ax.set_title(title, fontsize=14, color=_INK)
        drawn = _mark_rows_by_side(fig, ax, labels.values, sides)
        if pi_by_name is not None:
            _add_pi_colorbar(fig, ax, pi_label or "PI")
        fig.tight_layout()
        _add_side_legend(fig, sides, drawn)
        return _fig_to_block(fig, title=title,
                             caption=_side_caption(caption, sides, drawn))
    except Exception:  # noqa: BLE001
        plt.close("all")
        return None


def _qc_metric_bars(experiment, pi_by_name=None, pi_phase_label="",
                    sides=None) -> list:
    """Per-tracker QC bars: transitions/min during the Primary (middle) phase
    and movement during the first phase. Every tracker is shown — excluded
    flies included — because, like data quality, these describe the recording
    rather than the analysis population. *pi_by_name* (from the caller's
    Primary-phase summary) colors the bars by preference index."""
    blocks: list = []
    arena = getattr(experiment, "arena", None)
    if arena is None:
        return blocks
    windows, labels = _facet_windows_and_labels(experiment)
    if windows:
        primary_win, primary_label = _primary_phase(windows, labels)
        first_win, first_label = windows[0], labels[0]
    else:
        primary_win = first_win = (0, 0)
        primary_label = first_label = "whole recording"
    pi_caption = (f" Bar color = preference index during the "
                  f"{pi_phase_label or primary_label} phase (red −1 … green "
                  "+1; grey = no PI data)." if pi_by_name is not None else "")
    pi_label = f"PI ({pi_phase_label or primary_label})"

    # The Valence criteria as reference lines: the count criterion converted
    # to a rate over the primary phase, and the movement floor as-is.
    exp_type = getattr(experiment, "experiment_type", None)
    global_cfg = _global_cfg(experiment)
    transition_rate = None
    movement_floor = None
    if exp_type is not None:
        try:
            mt = exp_type.resolve_min_transitions(global_cfg)
        except Exception:  # noqa: BLE001
            mt = None
        start, end = primary_win
        if mt and end != float("inf") and float(end) > float(start):
            transition_rate = mt / (float(end) - float(start))
        try:
            movement_floor = exp_type.resolve_min_movement(global_cfg) or None
        except Exception:  # noqa: BLE001
            movement_floor = None

    def _summary_for(window):
        try:
            return arena.summarize(range_minutes=window, include_excluded=True)
        except Exception:  # noqa: BLE001
            return None

    block = _tracker_bar_figure(
        _summary_for(primary_win), "TransitionsPerMin",
        f"Per-tracker transitions — {primary_label} phase",
        "Transitions per minute", threshold=transition_rate,
        pi_by_name=pi_by_name, pi_label=pi_label, sides=sides,
        caption=f"Region transitions per minute for every tracker during the "
                f"{primary_label} phase, excluded flies included."
                + (" Dashed line = the exclusion criterion (min_transitions ÷ "
                   "phase duration)"
                   + ("." if pi_by_name is not None
                      else "; red = below it, green = above.")
                   if transition_rate else "")
                + pi_caption)
    if block is not None:
        blocks.append(block)

    block = _tracker_bar_figure(
        _summary_for(first_win), "TotalDistancePerMin",
        f"Per-tracker movement — {first_label} phase",
        "Movement (mm/min)", threshold=movement_floor,
        pi_by_name=pi_by_name, pi_label=pi_label, sides=sides,
        caption=f"Average movement for every tracker during the {first_label} "
                f"phase, excluded flies included."
                + (" Dashed line = the low-movement flag threshold "
                   "(min_movement)"
                   + ("." if pi_by_name is not None
                      else "; red = below it, green = above.")
                   if movement_floor else "")
                + pi_caption)
    if block is not None:
        blocks.append(block)
    return blocks


def build_stats_table(experiment) -> list:
    """Every pairwise treatment comparison the stats policy runs, as one
    semantic table: metric × phase × pair with the p-value — the readable form
    of the Stats.txt text (which stays on disk for the full details).

    Mirrors ``Experiment.stats``: Welch's t-test for two treatment levels,
    Tukey HSD for three or more, per facet phase (or the whole recording when
    no facets are configured). With a single treatment level, PI and
    Percentage are tested against indifference instead — a second table.
    """
    from . import indifference

    try:
        metrics = experiment._stats_metrics()
    except Exception:  # noqa: BLE001
        metrics = []
    if not metrics:
        return []
    exp_type = getattr(experiment, "experiment_type", None)
    if getattr(exp_type, "permutation_stats", False):
        from . import comparisons
        return permutation_tables(
            comparisons.experiment_results(experiment, metrics),
            tier_of=_metric_tier_labels(experiment),
            design=comparisons.experiment_design(experiment))
    windows, labels = _facet_windows_and_labels(experiment)
    if not windows:
        windows, labels = [(0, 0)], ["Whole recording"]

    rows, levels = [], []
    one_rows, one_levels = [], []
    for metric in metrics:
        remove_partners = "Interacting" in metric
        for window, label in zip(windows, labels):
            try:
                summary = experiment.arena.summarize(
                    range_minutes=window, remove_partners=remove_partners)
            except Exception:  # noqa: BLE001
                continue
            if summary is None or metric not in getattr(summary, "columns", []):
                continue
            treatments = _treatments(summary)
            if len(treatments) == 1:
                ## Decided on the levels present, not on the groups with
                ## enough data: a two-arm experiment with one thin arm is not
                ## a single-treatment experiment.
                mask = summary["Treatment"].astype(str).str.strip() == treatments[0]
                result = indifference.one_sample(
                    _numeric(summary[mask], metric), metric)
                if result is not None:
                    significant = result["p"] < 0.05
                    one_rows.append([
                        metric, label, f"{treatments[0]} (n={result['n']})",
                        f"{result['mean']:.3f}", indifference.null_label(metric),
                        f"{result['diff']:+.3f}", f"{result['p']:.4g}",
                        "yes" if significant else "no"])
                    one_levels.append(m.Level.OK if significant else None)
                continue
            groups: dict[str, np.ndarray] = {}
            for treat in treatments:
                mask = summary["Treatment"].astype(str).str.strip() == treat
                vals = _numeric(summary[mask], metric).dropna().values
                if len(vals) >= 2:
                    groups[treat] = vals
            if len(groups) < 2:
                continue
            try:
                if len(groups) == 2:
                    from scipy import stats as sstats
                    (name_a, vals_a), (name_b, vals_b) = groups.items()
                    _stat, p = sstats.ttest_ind(vals_a, vals_b, equal_var=False)
                    pairs = [(name_a, name_b,
                              float(np.mean(vals_b) - np.mean(vals_a)),
                              float(p), bool(p < 0.05))]
                else:
                    import itertools

                    from statsmodels.stats.multicomp import pairwise_tukeyhsd
                    endog = np.concatenate(list(groups.values()))
                    group_labels = np.concatenate(
                        [[t] * len(v) for t, v in groups.items()])
                    res = pairwise_tukeyhsd(endog=endog, groups=group_labels,
                                            alpha=0.05)
                    pairs = [(str(ga), str(gb), float(diff), float(p), bool(rej))
                             for (ga, gb), diff, p, rej in zip(
                                 itertools.combinations(res.groupsunique, 2),
                                 res.meandiffs, res.pvalues, res.reject)]
            except Exception:  # noqa: BLE001
                continue
            for ga, gb, diff, p, significant in pairs:
                rows.append([metric, label,
                             f"{ga} (n={len(groups.get(ga, []))})",
                             f"{gb} (n={len(groups.get(gb, []))})",
                             f"{diff:+.3f}", f"{p:.4g}",
                             "yes" if significant else "no"])
                levels.append(m.Level.OK if significant else None)
    blocks = []
    if rows:
        columns = ["Metric", "Phase", "Group A", "Group B", "Mean diff (B − A)",
                   "p-value", "Significant"]
        caption = ("Welch's t-test for two treatment levels, Tukey HSD for three "
                   "or more; α = 0.05. P-values are per test — no multiplicity "
                   "correction across phases or metrics. Full test output is in "
                   "the _Stats.txt file.")
        ## A type with a secondary tier says which results were designed to
        ## carry weight (Metric Tier, ADR-0016); single-tier types read as before.
        tier_of = _metric_tier_labels(experiment)
        if tier_of:
            columns.insert(1, "Tier")
            rows = [[row[0], tier_of.get(row[0], "")] + row[1:] for row in rows]
            caption += (" Primary metrics are the headline; secondary metrics "
                        "are exploratory.")
        blocks.append(m.Table(columns=columns, rows=rows, row_levels=levels,
                              title="Statistical comparisons", caption=caption))
    if one_rows:
        blocks.append(indifference_table(one_rows, one_levels))
    return blocks


def _metric_tier_labels(experiment) -> dict:
    """``{metric: 'primary' | 'secondary'}`` when the experiment's tracking
    type has a secondary tier, else ``{}``."""
    from .Experiment import metric_tiers

    params = getattr(experiment, "parameters", None)
    if params is None:
        return {}
    from . import ddrop
    primary, secondary = metric_tiers(params.get_tracking_type(),
                                      params.interaction_distance_mm,
                                      ddrop.parameters_tested(params))
    if not secondary:
        return {}
    return {**{mt: "primary" for mt in primary},
            **{mt: "secondary" for mt in secondary}}


def permutation_tables(results: dict, tier_of: dict | None = None,
                       project: bool = False, design=None,
                       blocked: bool = True) -> list:
    """The Permutation Test policy's results (``{metric: phase_results}``) as
    report tables — one for treatment comparisons, one for tests against
    indifference — shared by the experiment and Project reports.

    The permutation p is the headline: it alone drives the highlight and the
    Significant column; Welch (and, in a Project, mixed-model) p sit beside
    it as context. A one-sided row's p carries a dagger, and the caption
    names the prediction. *blocked* False: a Project whose Experiment factor
    is off, shuffled among every replicate's flies.
    """
    from . import comparisons, indifference

    blocked = blocked and project

    rows, levels, one_rows, one_levels = [], [], [], []
    hypotheses: list[str] = []
    stratified = any(r["factor"] is not None
                     for res in results.values() for r in res["comparisons"])
    exact_floor = False
    for metric, res in results.items():
        for r in res["comparisons"]:
            mark = " †" if r["hypothesis"] else ""
            if r["hypothesis"] and r["hypothesis"] not in hypotheses:
                hypotheses.append(r["hypothesis"])
            exact_floor |= bool(r["exact"] and r["p_floor"] >= 0.01)
            cells = [metric, r["phase"]]
            if stratified:
                cells.append(r["comparison"])
            cells += [f"{r['a']} (n={r['n_a']})", f"{r['b']} (n={r['n_b']})",
                      f"{r['diff']:+.3f}",
                      comparisons.p_text(r) + mark,
                      comparisons.p_text(r, "p_param")]
            if project:
                cells.append(comparisons.p_text(r, "p_mixed"))
            else:
                cells.append("yes" if r["significant"] else "no")
            rows.append(cells)
            levels.append(m.Level.OK if r["significant"] else None)
        for r in res["indifference"]:
            mark = " †" if r["hypothesis"] else ""
            if r["hypothesis"] and r["hypothesis"] not in hypotheses:
                hypotheses.append(r["hypothesis"])
            exact_floor |= bool(r["exact"] and r["p_floor"] >= 0.01)
            cells = [metric, r["phase"], f"{r['treatment']} (n={r['n']})",
                     f"{r['mean']:.3f}", indifference.null_label(metric),
                     f"{r['diff']:+.3f}", comparisons.p_text(r) + mark,
                     comparisons.p_text(r, "p")]
            cells.append(comparisons.p_text(r, "p_mixed") if project
                         else ("yes" if r["significant"] else "no"))
            one_rows.append(cells)
            one_levels.append(m.Level.OK if r["significant"] else None)

    tail = ""
    if hypotheses:
        tail += (" † One-sided, in the direction a Directional Hypothesis "
                 "predicted: " + "; ".join(hypotheses) + ".")
    if exact_floor:
        tail += (" '(min …)': an exact test with few possible relabellings — "
                 "no smaller p was achievable with these group sizes.")
    blocks = []
    if design is not None and (rows or one_rows):
        ## The predictions are stated before the numbers they turn one-sided.
        blocks.append(m.Paragraph(comparisons.hypotheses_sentence(design)))
    if rows:
        columns = ["Metric", "Phase"]
        if stratified:
            columns.append("Comparison")
        columns += ["Group A", "Group B", "Mean diff (B − A)",
                    "Permutation p", "Model p" if project else "Welch p"]
        columns.append("Mixed p" if project else "Significant")
        if tier_of:
            columns.insert(1, "Tier")
            rows = [[row[0], tier_of.get(row[0], "")] + row[1:] for row in rows]
        caption = (
            "Permutation p: the headline — each pair's "
            + ("replicate-adjusted Welch t (its contrast in Value ~ replicate "
               "+ treatment, over a heteroscedasticity-robust standard error) "
               if blocked else "Welch t ")
            + f"located among {_shuffles_text()} relabellings of the flies"
            + (", shuffled within each replicate" if blocked
               else ", every replicate's flies pooled (the experiment is not "
                    "treated as a factor)" if project else "")
            + (" and within each stratum of the other factors (each factor is "
               "compared within every level of the others)" if stratified else "")
            + "; max-T across the pairs of a comparison with three or more "
            "levels. It alone decides significance (α = 0.05, highlighted). "
            + ("Model p: the same t on a t distribution (Satterthwaite df"
               + ("" if blocked else "; Welch's t-test") + "); "
               "Mixed p: linear mixed model with a per-replicate random "
               "intercept — both context, Holm-adjusted with three or more "
               "levels" if project else
               "Welch p: Welch's t-test, Holm-adjusted with three or more "
               "levels — context")
            + ". No correction across phases, strata or metrics; full output "
            "in the _Stats.txt file." + tail)
        blocks.append(m.Table(columns=columns, rows=rows, row_levels=levels,
                              title="Statistical comparisons", caption=caption))
    if one_rows:
        caption = (
            "One treatment level, so no between-treatment comparison: each "
            "phase's PI is tested against 0 and Percentage against 0.5 (50%). "
            "Sign-flip p: the headline — the "
            + ("replicate-adjusted t (the mean of the replicates' means over "
               "its robust standard error) " if blocked else "one-sample t ")
            + f"located among {_shuffles_text()} random sign flips of each "
            "fly's distance from "
            "the null (assumes values symmetric about it under no "
            "preference); it alone decides significance (α = 0.05, "
            "highlighted). t-test p: one-sample t-test"
            + (" of the pooled flies" if blocked else "")
            + ("; Mixed p: intercept-only mixed model with a per-replicate "
               "random intercept" if project else "")
            + " — context. No correction across phases or metrics." + tail)
        blocks.append(m.Table(
            columns=["Metric", "Phase", "Treatment", "Mean", "Indifference",
                     "Mean − indifference", "Sign-flip p", "t-test p",
                     "Mixed p" if project else "Significant"],
            rows=one_rows, row_levels=one_levels,
            title="Tests against indifference", caption=caption))
    return blocks


def _shuffles_text() -> str:
    from . import permutation
    return f"{permutation.SHUFFLES:,} (or, when fewer exist, all)"


def indifference_table(rows, row_levels, mixed: bool = False,
                       model: bool = False):
    """The single-treatment tests against indifference as a report table —
    shared by the experiment and Project reports so they read alike. With
    *mixed*, rows carry a pooled and a mixed-model p and no Significant
    column (Project) — like the Project's pairwise table, the row highlight
    says it, and the width goes to the second p. With *model* too (a Project
    treating each experiment as a factor), a Model p comes first: the
    headline."""
    p_columns = (["Pooled p", "Mixed p"] if mixed else ["p-value", "Significant"])
    if mixed and model:
        p_columns = ["Model p", *p_columns]
    caption = ("One treatment level, so no between-treatment comparison: each "
               "phase's PI is tested against 0 and Percentage against 0.5 "
               "(50%) — indifference between the counting regions — with a "
               "two-sided one-sample t-test; α = 0.05, no multiplicity "
               "correction across phases or metrics.")
    if mixed and model:
        caption += (" Model p, the headline: the mean of the experiments' "
                    "means against the same value, each experiment a fixed "
                    "effect (robust standard error); it decides the "
                    "highlight.")
    if mixed:
        caption += (" Pooled p: all flies pooled across replicates. Mixed p: "
                    "linear mixed model (per-experiment random intercept) "
                    "testing the mean against the same value.")
    else:
        caption += " Full test output is in the _Stats.txt file."
    return m.Table(
        columns=["Metric", "Phase", "Treatment", "Mean", "Indifference",
                 "Mean − indifference", *p_columns],
        rows=rows, row_levels=row_levels,
        title="Tests against indifference",
        caption=caption)


# --------------------------------------------------------------------------
# Valence-specific sections (served through ExperimentType.report_sections)
# --------------------------------------------------------------------------

# Sliding-window PI, matching the old notebooks' plot_trackers_pis defaults.
_PI_WINDOW_MIN = 10
_PI_STEP_MIN = 5


def _global_cfg(experiment) -> dict:
    return (getattr(experiment, "config", None) or {}).get("global") or {}


def _region1_name(experiment) -> str:
    """The first counting region's name — the region PI is scored toward
    ('Light' for Valence) — else a generic label."""
    regions = (getattr(experiment, "config", None) or {}).get("counting_regions") or {}
    for name in regions:
        return str(name)
    return "region 1"


def _facet_windows_and_labels(experiment):
    """The experiment's facet windows with display labels, or ``([], [])``."""
    cutoffs = getattr(experiment, "facet_cutoffs", None)
    if not cutoffs:
        return [], []
    from . import windowing
    windows = list(windowing.facet_windows(cutoffs))
    exp_type = getattr(experiment, "experiment_type", None)
    if exp_type is not None:
        labels = exp_type.phase_labels_for(windows, _global_cfg(experiment))
    else:
        labels = [_phase_label(w) for w in windows]
    return windows, labels


def build_valence_sections(experiment) -> list:
    """Valence-first report blocks, in reading order: the headline
    Experiment-phase result (figure, sentence, pairwise-stats table), the
    treatment-level PI-over-time trace, and per-animal phase persistence.

    Defensive like the generic builders: each section is skipped when its data
    cannot be built, so a thin dataset degrades to a shorter report rather than
    no report.
    """
    blocks: list = []
    blocks += _valence_movement_flags(experiment)
    blocks += _valence_headline(experiment)
    blocks += _valence_pi_over_time(experiment)
    blocks += _valence_persistence(experiment)
    return blocks


def build_paired_open_field_sections(experiment) -> list:
    """Paired Open Field report blocks (ADR-0016), in reading order: the
    advisory flags and ROI Check, the Experiment-phase headline across the
    primary metrics, then where the flies went (occupancy), how proximity
    evolved, how fast they explored, and a thumbnail of every arena.

    Defensive like the Valence builders: a section whose data cannot be
    built is skipped, so thin data shortens the report instead of ending it.
    """
    blocks: list = []
    for builder in (_pof_flags, _pof_headline, _pof_occupancy,
                    _pof_interaction_over_time, _pof_coverage_curves,
                    _pof_thumbnails):
        try:
            blocks += builder(experiment)
        except Exception:  # noqa: BLE001
            plt.close("all")
    return blocks


def _pof_pairs(experiment, include_excluded=False):
    """``{region: [trackers]}`` for the Pairs in the analysis population (or
    every Pair). Builders that read trackers directly must honour exclusions
    themselves (ADR-0003)."""
    arena = experiment.arena
    excluded = set() if include_excluded else (getattr(arena, "excluded_names", set()) or set())
    pairs: dict = {}
    for name, tracker in arena.trackers.items():
        if name not in excluded:
            pairs.setdefault(tracker.get_tracking_region_id(), []).append(tracker)
    return pairs


def _pof_primary(experiment):
    windows, labels = _facet_windows_and_labels(experiment)
    if windows:
        window, label = _primary_phase(windows, labels)
        return window, label, f"{label} phase ({_phase_label(window)} min)"
    return (0, 0), "whole recording", "whole recording"


def _pof_flags(experiment) -> list:
    """The advisory flags (Possibly-Dead, ROI Check) and the ROI Check table."""
    flags = getattr(experiment, "advisory_flags", None)
    if flags is None:
        return []
    blocks: list = []
    descriptions = flags.attrs.get("descriptions", {})
    if len(flags):
        rows = [[str(r["Name"]), str(r["TrackingRegion"]), str(r["Treatment"]),
                 str(r["Flag"]), str(r["Detail"])] for _, r in flags.iterrows()]
        blocks.append(m.Table(
            columns=["Fly / region", "Region", "Treatment", "Flag", "Detail"],
            rows=rows, row_levels=[m.Level.WARN] * len(rows),
            title="Advisory flags",
            caption="Flagged flies and regions stay in every result. "
                    + " ".join(f"{k}: {v}." for k, v in descriptions.items())))
    else:
        blocks.append(m.Paragraph(
            "No advisory flags: no fly stayed in one spot through the end of the "
            "recording, and every region's ROI matches where its flies went."))
    roi = flags.attrs.get("roi_check")
    if roi is not None and len(roi):
        rows, levels = [], []
        for _, r in roi.iterrows():
            gap = r["ReachGap_mm"]
            rows.append([str(r["TrackingRegion"]), str(r["Treatment"]),
                         "no data" if pd.isna(gap) else f"{gap:+.2f}", str(r["Status"])])
            levels.append(None if r["Status"] == "ok" else m.Level.WARN)
        blocks.append(m.Table(
            columns=["Region", "Treatment", "Reach gap (mm)", "ROI check"],
            rows=rows, row_levels=levels, title="ROI check",
            caption="How close the flies came to the ROI edge (0.5th percentile "
                    "of distance to the wall). About +0.5 mm — half a fly's "
                    "width — is a well-drawn ROI; centrophobism and exploration "
                    "take the ROI as the wall."))
    return blocks


def _pof_primary_metrics(summary, distances):
    """The primary metrics present, with their axis label, limits and reference."""
    specs = [(f"PercentInteracting_{d}", f"Fraction of time < {d} mm", (-0.02, 1.02), None)
             for d in distances]
    specs += [("CentrophobismIndex", "Centrophobism Index", (-1.05, 1.05), 0.0),
              ("ExplorationAUC", "Exploration AUC", (-0.02, 1.02), None),
              ("TotalDistancePerMin", "Movement (mm/min)", None, None)]
    return [s for s in specs if s[0] in summary.columns]


def _pof_headline(experiment) -> list:
    """The primary metrics in the Primary Phase: one panel each, per Pair."""
    window, _label, where = _pof_primary(experiment)
    summary = experiment.arena.summarize(range_minutes=window)
    treatments = _treatments(summary)
    if not treatments:
        return []
    specs = _pof_primary_metrics(summary, experiment.parameters.interaction_distance_mm)
    if not specs:
        return []
    ncols = min(3, len(specs))
    nrows = int(np.ceil(len(specs) / ncols))
    fig, axes = plt.subplots(nrows, ncols, figsize=(3.4 * ncols, 3.6 * nrows),
                             squeeze=False)
    for ax, (metric, ylabel, ylim, ref) in zip(axes.flat, specs):
        _strip_panel(ax, summary, metric, treatments, ylabel, ylim=ylim, ref_line=ref)
        ax.set_title(metric, fontsize=9, color=_INK)
    for ax in list(axes.flat)[len(specs):]:
        ax.set_visible(False)
    fig.tight_layout()
    blocks = [_fig_to_block(
        fig, title="Headline results",
        caption=f"Primary metrics during the {where}, one point per Pair "
                "(per-fly measures averaged across the Pair). Red bar = group "
                "mean ± SEM. Centrophobism Index: dashed line = uniform use of "
                "the arena; positive = avoids the centre. Proximity is not "
                "corrected for chance — read it beside centrophobism.")]
    for metric, *_ in specs:
        table = _pairwise_table(summary, metric, treatments, where)
        if table is not None:
            blocks.append(table)
    return blocks


def _pof_occupancy(experiment) -> list:
    """Pooled position density per treatment, in normalised arena coordinates
    (location multipliers applied) with the centre-zone boundary drawn."""
    from . import openfield

    window, _label, where = _pof_primary(experiment)
    bins = 40
    density: dict = {}
    shape = None
    for _region, trackers in _pof_pairs(experiment).items():
        for tracker in trackers:
            geometry = tracker.arena_geometry()
            treat = str(tracker.get_treatment() or "").strip()
            if geometry is None or not treat:
                continue
            shape = shape or geometry.shape
            data = tracker.get_data_subset(window)
            data = data[data["DataQuality"] == "High"]
            design = tracker.tracking_region_design
            xm = int(design["XLocationMultiplier"].iloc[0]) if design is not None else 1
            ym = int(design["YLocationMultiplier"].iloc[0]) if design is not None else 1
            u = data["Xpos_mm"].to_numpy() * xm / geometry.half_width
            v = data["Ypos_mm"].to_numpy() * ym / geometry.half_height
            h, _, _ = np.histogram2d(u, v, bins=bins, range=[[-1, 1], [-1, 1]])
            density[treat] = density.get(treat, 0) + h
    if not density:
        return []
    treatments = list(density)
    fig, axes = plt.subplots(1, len(treatments), figsize=(3.2 * len(treatments), 3.4),
                             squeeze=False)
    import matplotlib.patches as mpatches
    for ax, treat in zip(axes[0], treatments):
        h = density[treat]
        ax.imshow((h / h.sum()).T if h.sum() else h.T, origin="lower",
                  extent=(-1, 1, -1, 1), cmap="magma", interpolation="nearest")
        r = openfield.CENTER_ZONE_RHO
        patch = (mpatches.Circle((0, 0), r, fill=False) if shape == "Ellipse"
                 else mpatches.Rectangle((-r, -r), 2 * r, 2 * r, fill=False))
        patch.set_edgecolor("#e2e8f0")
        patch.set_linestyle("--")
        patch.set_linewidth(0.9)
        ax.add_patch(patch)
        ax.set_title(treat, fontsize=9, color=_INK)
        ax.set_xticks([])
        ax.set_yticks([])
    fig.tight_layout()
    return [_fig_to_block(
        fig, title="Where the flies spent their time",
        caption=f"Position density pooled over each treatment's flies during the "
                f"{where}, in arena coordinates scaled to the ROI (mirrored "
                "wells flipped). Dashed line: the centre zone, which holds half "
                "the arena's area.")]


def _pof_interaction_over_time(experiment) -> list:
    """Sliding-window proximity per treatment, one panel per threshold."""
    distances = list(experiment.parameters.interaction_distance_mm)
    # treatment -> distance -> window end -> per-Pair values
    series: dict = {}
    for _region, trackers in _pof_pairs(experiment).items():
        tracker = trackers[0]          # pair measures are the Pair's, not the fly's
        treat = str(tracker.get_treatment() or "").strip()
        if not treat:
            continue
        td = tracker.get_time_dependent_interactions(_PI_WINDOW_MIN, _PI_STEP_MIN)
        for d in distances:
            col = f"PercentInteractions_{d}"
            if col not in td.columns:
                continue
            for end, value in zip(td["EndMin"], td[col]):
                if pd.notna(value):     # a window with no valid frame says nothing
                    series.setdefault(treat, {}).setdefault(d, {}).setdefault(
                        float(end), []).append(float(value))
    if not series:
        return []
    fig, axes = plt.subplots(1, len(distances), figsize=(3.6 * len(distances), 3.4),
                             squeeze=False, sharey=True)
    for ax, d in zip(axes[0], distances):
        _style_ax(ax)
        for i, (treat, per_d) in enumerate(series.items()):
            per_end = per_d.get(d, {})
            if not per_end:
                continue
            ends = sorted(per_end)
            means = np.array([np.mean(per_end[e]) for e in ends])
            sems = np.array([_sem(per_end[e]) for e in ends])
            color = _TREAT_PALETTE[i % len(_TREAT_PALETTE)]
            ax.plot(ends, means, color=color, linewidth=1.6, label=treat)
            ax.fill_between(ends, means - sems, means + sems, color=color,
                            alpha=0.15, linewidth=0)
        for cutoff in (getattr(experiment, "facet_cutoffs", None) or []):
            ax.axvline(float(cutoff), color="#cbd5e1", linewidth=0.9)
        ax.set_ylim(-0.02, 1.02)
        ax.set_title(f"< {d} mm", fontsize=9, color=_INK)
        ax.set_xlabel("Minutes", fontsize=8, color=_INK)
    axes[0][0].set_ylabel("Fraction of time", fontsize=9, color=_INK)
    axes[0][-1].legend(fontsize=7, frameon=False, loc="upper right")
    fig.tight_layout()
    return [_fig_to_block(
        fig, title="Proximity over time",
        caption=f"Sliding-window fraction of tracked time within each interaction "
                f"distance (window {_PI_WINDOW_MIN} min, step {_PI_STEP_MIN} min), "
                "mean ± SEM over Pairs. Vertical lines mark phase boundaries.")]


def _pof_coverage_curves(experiment) -> list:
    """Coverage against time within each phase, mean ± SEM over Pairs."""
    windows, labels = _facet_windows_and_labels(experiment)
    if not windows:
        windows, labels = [(0, 0)], ["Whole recording"]
    pairs = _pof_pairs(experiment)
    fig, axes = plt.subplots(1, len(windows), figsize=(3.6 * len(windows), 3.4),
                             squeeze=False, sharey=True)
    drew = False
    for ax, window, label in zip(axes[0], windows, labels):
        _style_ax(ax)
        curves: dict = {}
        for _region, trackers in pairs.items():
            per_fly = [t.get_coverage_curve(window) for t in trackers]
            per_fly = [c for c in per_fly if c is not None]
            if not per_fly:
                continue
            treat = str(trackers[0].get_treatment() or "").strip()
            elapsed = per_fly[0][0]
            pair_curve = np.nanmean([c[1] for c in per_fly], axis=0)
            curves.setdefault(treat, []).append((elapsed, pair_curve))
        for i, (treat, items) in enumerate(curves.items()):
            if not treat:
                continue
            ## Pairs share the window, so their elapsed grids agree to within
            ## a frame; resample onto the shortest for a common axis.
            span = min(e[-1] for e, _ in items)
            grid = np.linspace(0, span, 60)
            stack = np.array([np.interp(grid, e, c) for e, c in items])
            mean = stack.mean(axis=0)
            sem = (stack.std(axis=0, ddof=1) / np.sqrt(len(stack))
                   if len(stack) > 1 else np.zeros_like(mean))
            color = _TREAT_PALETTE[i % len(_TREAT_PALETTE)]
            ax.plot(grid, mean, color=color, linewidth=1.6,
                    label=f"{treat} (n={len(stack)})")
            ax.fill_between(grid, mean - sem, mean + sem, color=color,
                            alpha=0.15, linewidth=0)
            drew = True
        ax.set_ylim(-0.02, 1.02)
        ax.set_title(label, fontsize=9, color=_INK)
        ax.set_xlabel("Minutes into phase", fontsize=8, color=_INK)
        if curves:
            ax.legend(fontsize=7, frameon=False, loc="lower right")
        else:
            ax.text(0.5, 0.5, "no data in this phase", ha="center", va="center",
                    fontsize=8, color=_MUTED, transform=ax.transAxes)
    axes[0][0].set_ylabel("Share of arena explored", fontsize=9, color=_INK)
    if not drew:
        plt.close(fig)
        return []
    fig.tight_layout()
    return [_fig_to_block(
        fig, title="Exploration",
        caption="Share of the arena the flies' bodies had touched, against time "
                "within each phase (each Pair's two flies averaged), mean ± SEM "
                "over Pairs. ExplorationAUC is the mean height of each curve.")]


def _pof_thumbnails(experiment) -> list:
    """Every arena's two paths over its ROI outline — a QC view for dead or
    stuck flies and mis-drawn ROIs. Excluded and flagged regions are marked."""
    import matplotlib.patches as mpatches

    pairs = _pof_pairs(experiment, include_excluded=True)
    if not pairs:
        return []
    excluded = getattr(experiment.arena, "excluded_names", set()) or set()
    flags = getattr(experiment, "advisory_flags", None)
    flagged_regions = set(flags["TrackingRegion"].astype(str)) \
        if flags is not None and len(flags) else set()
    regions = list(pairs)
    ncols = min(6, len(regions))
    nrows = int(np.ceil(len(regions) / ncols))
    fig, axes = plt.subplots(nrows, ncols, figsize=(1.7 * ncols, 1.85 * nrows),
                             squeeze=False)
    for ax, region in zip(axes.flat, regions):
        trackers = pairs[region]
        geometry = trackers[0].arena_geometry()
        for j, tracker in enumerate(trackers):
            data = tracker.rawdata[tracker.rawdata["DataQuality"] == "High"]
            step = max(1, len(data) // 3000)
            ax.plot(data["Xpos_mm"].to_numpy()[::step], data["Ypos_mm"].to_numpy()[::step],
                    linewidth=0.3, alpha=0.7,
                    color=_TREAT_PALETTE[j % len(_TREAT_PALETTE)])
        if geometry is not None:
            a, b = geometry.half_width, geometry.half_height
            outline = (mpatches.Ellipse((0, 0), 2 * a, 2 * b, fill=False)
                       if geometry.shape == "Ellipse"
                       else mpatches.Rectangle((-a, -b), 2 * a, 2 * b, fill=False))
            outline.set_edgecolor("#94a3b8")
            outline.set_linewidth(0.6)
            ax.add_patch(outline)
            ax.set_xlim(-a * 1.05, a * 1.05)
            ax.set_ylim(b * 1.05, -b * 1.05)   # image coordinates: y down
        ax.set_aspect("equal")
        ax.set_xticks([])
        ax.set_yticks([])
        is_excluded = all(t.name in excluded for t in trackers)
        note = " · excluded" if is_excluded else (" · flagged" if region in flagged_regions else "")
        treat = str(trackers[0].get_treatment() or "").strip()
        ax.set_title(f"{region} {treat}{note}", fontsize=6,
                     color=_MEAN_COLOR if note else _INK)
    for ax in list(axes.flat)[len(regions):]:
        ax.set_visible(False)
    fig.tight_layout()
    return [_fig_to_block(
        fig, title="Every arena",
        caption="Both flies' tracked paths over the whole recording (one colour "
                "per fly) inside the ROI outline. Red titles mark regions "
                "excluded from the analysis or carrying an advisory flag.")]


def _valence_movement_flags(experiment) -> list:
    """Accounting for the Low-Movement Flag: flies below the movement
    threshold during the first phase are listed as potentially an issue —
    they stay in every result. When more than half of the analysed flies are
    flagged, the section leads with the experiment-level warning."""
    flagged = getattr(experiment, "flagged_flies", None)
    if flagged is None:
        return []
    attrs = flagged.attrs
    threshold = attrs.get("min_movement")
    phase = attrs.get("phase_label", "first")
    if not threshold:
        return [m.Paragraph(
            "Low-movement flagging is off (min_movement = 0): no fly was "
            "checked against a movement floor.")]
    total = attrs.get("n_total", 0)
    if len(flagged) == 0:
        return [m.Paragraph(
            f"No flies were flagged for low movement: all {total} moved at "
            f"least {threshold:g} mm/min on average during the {phase} phase "
            f"(min_movement = {threshold:g}).")]

    blocks: list = []
    if attrs.get("experiment_flagged"):
        blocks.append(m.Paragraph(
            f"POTENTIAL ISSUE — {len(flagged)} of {total} flies "
            f"({attrs.get('fraction', 0):.0%}) moved less than {threshold:g} "
            f"mm/min on average during the {phase} phase. More than half of "
            "the analysed flies are flagged, so the experiment as a whole "
            "should be treated as potentially an issue."))
    else:
        blocks.append(m.Paragraph(
            f"{len(flagged)} of {total} flies were flagged as potentially an "
            f"issue: average movement below {threshold:g} mm/min during the "
            f"{phase} phase (min_movement = {threshold:g}). Flagged flies "
            "remain in all figures, statistics, and data files, marked by the "
            "LowMovementFlag column in the summary CSVs."))
    rows = []
    for _, row in flagged.iterrows():
        v = pd.to_numeric(pd.Series([row.get("TotalDistancePerMin")]),
                          errors="coerce").iloc[0]
        rows.append([str(row.get("Name", "")),
                     str(row.get("TrackingRegion", "")),
                     str(row.get("Treatment", "")),
                     "no data" if pd.isna(v) else f"{v:.1f}"])
    blocks.append(m.Table(
        columns=["Fly", "Region", "Treatment", f"Movement ({phase}, mm/min)"],
        rows=rows, row_levels=[m.Level.WARN] * len(rows),
        title="Flagged flies (low movement)",
        caption="Flies below the movement floor in the first phase; 'no data' "
                "means the fly had no occupancy data there. Flagged flies are "
                "kept in every result."))
    return blocks


def build_exclusion_blocks(experiment) -> list:
    """Accounting for the Excluded Flies (ADR-0003, ADR-0010): a sentence, a
    table naming every excluded fly with its reason, and a footnote per
    declared region that matched no tracker.

    Rendered for every Experiment Type, not just the ones with an automatic
    criterion: an experimenter can remove a region in a Custom Experiment, and
    a removal no reader can see is indistinguishable from data quietly going
    missing. Placed before any result so the reader knows the population first.
    """
    excluded = getattr(experiment, "excluded_flies", None)
    if excluded is None:
        return []
    attrs = excluded.attrs
    threshold = attrs.get("min_transitions")
    phase = attrs.get("phase_label", "Primary")
    n_removed = attrs.get("n_removed", 0)
    n_low = removals.policy_count(attrs)
    unmatched = list(attrs.get("unmatched_regions", []))

    def footnotes() -> list:
        return [m.Paragraph(
            f"{region} was declared removed but matches no tracking region in "
            f"this experiment — nothing was excluded for it.")
            for region in unmatched]

    if len(excluded) == 0:
        if attrs.get("policy_none"):
            text = (f"No flies were excluded: {attrs['policy_none']}. Every "
                    f"fly is included in the results below.")
        elif threshold:
            text = (f"No flies were excluded: every fly made at least "
                    f"{threshold} transitions during the {phase} phase "
                    f"(min_transitions = {threshold}), and no regions were "
                    f"removed by the experimenter.")
        elif threshold is not None:
            text = ("Low-transition exclusion is off (min_transitions = 0) and "
                    "no regions were removed: every fly is included in the "
                    "results below.")
        else:
            text = ("No regions were removed: every fly is included in the "
                    "results below.")
        return [m.Paragraph(text)] + footnotes()

    causes = []
    if n_removed:
        causes.append(f"{n_removed} removed by the experimenter")
    if n_low:
        causes.append(f"{n_low} {removals.policy_cause(attrs)}")
    lead = (f"{len(excluded)} fly(ies) were excluded from all figures, summary "
            f"measures, statistics, and data files: {'; '.join(causes)}. "
            f"See the _Excluded.csv output.")

    has_transitions = "Transitions" in excluded.columns
    has_valid = "ValidFraction" in excluded.columns
    columns = ["Fly", "Region", "Treatment"]
    if has_transitions:
        columns.append(f"Transitions ({phase})")
    if has_valid:
        columns.append(f"Valid tracking ({phase})")
    columns.append("Reason")
    rows = []
    for _, row in excluded.iterrows():
        cells = [str(row.get("Name", "")),
                 str(row.get("TrackingRegion", "")),
                 str(row.get("Treatment", ""))]
        if has_transitions:
            t = pd.to_numeric(pd.Series([row.get("Transitions")]),
                              errors="coerce").iloc[0]
            cells.append("no data" if pd.isna(t) else f"{t:g}")
        if has_valid:
            v = pd.to_numeric(pd.Series([row.get("ValidFraction")]),
                              errors="coerce").iloc[0]
            cells.append("no data" if pd.isna(v) else f"{v:.0%}")
        cells.append(str(row.get("Reason", "")))
        rows.append(cells)
    caption = ("Why each fly left the analysis population; a reason naming "
               "both causes means the experimenter removed a fly that also "
               "failed the automatic criterion.")
    if has_transitions:
        caption += " 'no data' means the fly had no occupancy data in the phase."
    return [
        m.Paragraph(lead),
        m.Table(columns=columns, rows=rows, title="Excluded flies",
                caption=caption),
    ] + footnotes()


def _primary_phase(windows, labels):
    """The phase the primary result is read from: the second window of the
    Valence structure (Experiment), else the only window there is."""
    idx = 1 if len(windows) >= 2 else 0
    return windows[idx], labels[idx]


def _valence_headline(experiment) -> list:
    """Experiment-phase PI: the report's first, headline answer."""
    windows, labels = _facet_windows_and_labels(experiment)
    if windows:
        window, label = _primary_phase(windows, labels)
        where = f"{label} phase ({_phase_label(window)} min)"
    else:
        window, where = None, "whole recording"
    try:
        summary = (experiment.arena.summarize(range_minutes=window)
                   if window is not None else experiment.arena.summarize())
    except Exception:  # noqa: BLE001
        return []
    if summary is None or "FinalPI" not in getattr(summary, "columns", []):
        return []
    treatments = _treatments(summary)
    if not treatments:
        return []

    blocks: list = []
    sides = _rig_sides(experiment)
    try:
        fig, ax = plt.subplots(figsize=(5.2, 4.2))
        drawn = _strip_panel(ax, summary, "FinalPI", treatments, "Final PI",
                             ylim=(-1.05, 1.05), ref_line=0.0, sides=sides)
        ax.set_title(f"Preference index — {where}", fontsize=10, color=_INK)
        fig.tight_layout()
        _add_side_legend(fig, sides, drawn)
        blocks.append(_fig_to_block(
            fig, title="Headline result",
            caption=_side_caption(
                f"Per-animal preference index during the {where} — the "
                "phase the primary result is read from. Positive PI = "
                "preference for Light. Red bar = group mean; dashed line "
                "= indifference.", sides, drawn)))
    except Exception:  # noqa: BLE001
        plt.close("all")
        return []

    parts = []
    for treat in treatments:
        mask = summary["Treatment"].astype(str).str.strip() == treat
        vals = _numeric(summary[mask], "FinalPI").dropna()
        if len(vals):
            parts.append(f"{treat} {float(vals.mean()):+.2f} (n={len(vals)})")
    if parts:
        blocks.append(m.Paragraph(
            f"Mean preference index during the {where}: {'; '.join(parts)}. "
            "Positive PI indicates preference for Light over NoLight."))

    if getattr(getattr(experiment, "experiment_type", None),
               "permutation_stats", False):
        ## The headline phase's PI comparisons, looked up from the same
        ## results Stats.txt prints — never a second, different test.
        from . import comparisons
        results = comparisons.experiment_results(
            experiment, ["FinalPI"]).get("FinalPI")
        if results is not None:
            phase = label if windows else "Whole recording"
            only = {"comparisons": [r for r in results["comparisons"]
                                    if r["phase"] == phase],
                    "indifference": [r for r in results["indifference"]
                                     if r["phase"] == phase],
                    "notes": []}
            blocks += permutation_tables({"FinalPI": only})
        return blocks
    table = _pairwise_table(summary, "FinalPI", treatments, where)
    if table is not None:
        blocks.append(table)
    return blocks


def _pairwise_table(summary, metric, treatments, where):
    """Pairwise treatment comparisons as a semantic Table — Welch's t-test for
    two groups, Tukey HSD beyond, the same policy as ``Experiment.stats``.
    Returns ``None`` when fewer than two groups have enough data."""
    groups: dict[str, np.ndarray] = {}
    for treat in treatments:
        mask = summary["Treatment"].astype(str).str.strip() == treat
        vals = _numeric(summary[mask], metric).dropna().values
        if len(vals) >= 2:
            groups[treat] = vals
    if len(groups) < 2:
        return None
    rows, levels = [], []
    try:
        if len(groups) == 2:
            from scipy import stats as sstats
            (name_a, vals_a), (name_b, vals_b) = groups.items()
            _stat, p = sstats.ttest_ind(vals_a, vals_b, equal_var=False)
            significant = bool(p < 0.05)
            rows.append([name_a, name_b,
                         f"{float(np.mean(vals_b) - np.mean(vals_a)):+.3f}",
                         f"{float(p):.4g}", "yes" if significant else "no"])
            levels.append(m.Level.OK if significant else None)
            method = "Welch's t-test"
        else:
            import itertools

            from statsmodels.stats.multicomp import pairwise_tukeyhsd
            endog = np.concatenate(list(groups.values()))
            group_labels = np.concatenate(
                [[t] * len(v) for t, v in groups.items()])
            res = pairwise_tukeyhsd(endog=endog, groups=group_labels, alpha=0.05)
            pairs = list(itertools.combinations(res.groupsunique, 2))
            for (ga, gb), diff, p, rej in zip(pairs, res.meandiffs,
                                             res.pvalues, res.reject):
                rows.append([str(ga), str(gb), f"{float(diff):+.3f}",
                             f"{float(p):.4g}", "yes" if rej else "no"])
                levels.append(m.Level.OK if rej else None)
            method = "Tukey HSD"
    except Exception:  # noqa: BLE001
        return None
    return m.Table(
        columns=["Group A", "Group B", "Mean diff (B − A)", "p-value",
                 "Significant"],
        rows=rows, row_levels=levels,
        title=f"{metric} — pairwise comparisons",
        caption=f"{method} on per-animal {metric} during the {where}; "
                f"α = 0.05.")


def _valence_pi_over_time(experiment) -> list:
    """Treatment-mean sliding-window PI across the recording, phases marked."""
    arena = getattr(experiment, "arena", None)
    trackers = getattr(arena, "trackers", None)
    if not trackers:
        return []
    ## This builder reads trackers directly rather than through summarize(),
    ## so it must honour the Low-Transition Exclusion itself (ADR-0003).
    excluded = getattr(arena, "excluded_names", set()) or set()
    # treatment -> window end minute -> per-animal PIs in that window.
    series: dict[str, dict[float, list[float]]] = {}
    for tracker in trackers.values():
        if str(getattr(tracker, "name", "")) in excluded:
            continue
        try:
            treat = str(tracker.get_treatment() or "").strip()
            td = tracker.get_time_dependent_pi(_PI_WINDOW_MIN, _PI_STEP_MIN)
        except Exception:  # noqa: BLE001
            continue
        if not treat or td is None or len(td) == 0:
            continue
        for end, pi in zip(td["EndMin"], td["PI"]):
            if pi == pi:  # drop NaN (no occupancy data in the window)
                series.setdefault(treat, {}).setdefault(
                    float(end), []).append(float(pi))
    if not series:
        return []

    windows, labels = _facet_windows_and_labels(experiment)
    try:
        fig, ax = plt.subplots(figsize=(9, 4.2))
        _style_ax(ax)
        for i, (treat, per_end) in enumerate(series.items()):
            ends = sorted(per_end)
            means = np.array([np.mean(per_end[e]) for e in ends])
            sems = np.array([
                np.std(per_end[e], ddof=1) / np.sqrt(len(per_end[e]))
                if len(per_end[e]) > 1 else 0.0
                for e in ends])
            color = _TREAT_PALETTE[i % len(_TREAT_PALETTE)]
            n = max(len(v) for v in per_end.values())
            ax.plot(ends, means, color=color, linewidth=1.8,
                    label=f"{treat} (n={n})")
            ax.fill_between(ends, means - sems, means + sems,
                            color=color, alpha=0.15, linewidth=0)
        ax.axhline(0.0, color="#94a3b8", linewidth=0.8, linestyle="--")
        for cutoff in (getattr(experiment, "facet_cutoffs", None) or []):
            ax.axvline(float(cutoff), color="#cbd5e1", linewidth=0.9)
        if windows:
            x_right = ax.get_xlim()[1]
            for win, label in zip(windows, labels):
                lo = float(win[0])
                hi = x_right if win[1] == float("inf") else float(win[1])
                if min(hi, x_right) > lo:
                    ax.text((lo + min(hi, x_right)) / 2, 1.02, label,
                            fontsize=8, color=_MUTED, ha="center",
                            transform=ax.get_xaxis_transform())
        ax.set_ylim(-1.05, 1.05)
        ax.set_xlabel("Minutes", fontsize=9, color=_INK)
        ax.set_ylabel("PI", fontsize=9, color=_INK)
        ax.legend(fontsize=8, frameon=False, loc="lower right")
        fig.tight_layout()
        return [_fig_to_block(
            fig, title="Preference over time",
            caption=f"Sliding-window preference index (window "
                    f"{_PI_WINDOW_MIN} min, step {_PI_STEP_MIN} min), mean ± "
                    "SEM per treatment. Vertical lines mark phase boundaries; "
                    "positive PI = toward Light.")]
    except Exception:  # noqa: BLE001
        plt.close("all")
        return []


def _valence_persistence(experiment) -> list:
    """Per-animal PI across phases: emergence of the light response and its
    persistence, plus the within-animal change from baseline."""
    windows, labels = _facet_windows_and_labels(experiment)
    if len(windows) < 2:
        return []
    try:
        fsummary = experiment.arena.summarize_facet(
            getattr(experiment, "facet_cutoffs", None))
    except Exception:  # noqa: BLE001
        return []
    needed = {"FinalPI", "Treatment", "FacetRange"}
    if fsummary is None or len(fsummary) == 0 \
            or not needed <= set(fsummary.columns):
        return []

    # One column per phase, one row per animal. Every phase's rows come from
    # the same per-tracker summarize, so identity is the Name column when
    # present, else the row's position within its phase.
    per_phase = []
    for win in windows:
        sub = fsummary[fsummary["FacetRange"] == win].reset_index(drop=True)
        if len(sub) == 0:
            return []
        animal = (sub["Name"].astype(str) if "Name" in sub.columns
                  else sub.index.astype(str))
        per_phase.append(pd.DataFrame({
            "animal": animal,
            "Treatment": sub["Treatment"].astype(str).str.strip(),
            "pi": _numeric(sub, "FinalPI"),
        }))
    treatments = [t for t in _treatments(per_phase[0]) if t]
    if not treatments:
        return []
    wide = per_phase[0][["animal", "Treatment"]].copy()
    for j, frame in enumerate(per_phase):
        wide = wide.merge(frame[["animal", "pi"]].rename(columns={"pi": f"p{j}"}),
                          on="animal", how="left")

    _primary_win, primary_label = _primary_phase(windows, labels)
    primary_col = f"p{1 if len(windows) >= 2 else 0}"
    sides = _rig_sides(experiment)
    drawn: set = set()
    try:
        fig, axes = plt.subplots(1, 2, figsize=(9.4, 4.2))
        # Left: per-animal slope lines with treatment means.
        ax = axes[0]
        _style_ax(ax)
        xs = range(len(windows))
        for i, treat in enumerate(treatments):
            color = _TREAT_PALETTE[i % len(_TREAT_PALETTE)]
            rows = wide[wide["Treatment"] == treat]
            for _, row in rows.iterrows():
                if sides is None:
                    ax.plot(xs, [row[f"p{j}"] for j in xs], color=color,
                            alpha=0.3, linewidth=0.9, zorder=2)
                    continue
                side = sides.side_of(row["animal"])
                drawn.add(side)
                ax.plot(xs, [row[f"p{j}"] for j in xs], color=color,
                        alpha=0.35, linewidth=0.9, marker=sides.marker(side),
                        markersize=3.5, markeredgewidth=0, zorder=2)
            means = [float(_numeric(rows, f"p{j}").mean()) for j in xs]
            ## With side markers on the animals, a circle on the mean would
            ## read as "left side": the mean takes the report's mean diamond.
            ax.plot(xs, means, color=color, linewidth=2.4,
                    marker="o" if sides is None else "D",
                    markersize=4, zorder=4, label=treat)
        ax.axhline(0.0, color="#94a3b8", linewidth=0.8, linestyle="--")
        ax.set_xticks(list(xs))
        ax.set_xticklabels(labels, fontsize=8)
        ax.set_ylim(-1.05, 1.05)
        ax.set_ylabel("Final PI", fontsize=9, color=_INK)
        ax.set_title("PI across phases", fontsize=10, color=_INK)
        ax.legend(fontsize=7, frameon=False, ncol=len(treatments),
                  loc="upper center", bbox_to_anchor=(0.5, -0.08))

        # Right: within-animal change from baseline to the primary phase.
        delta = pd.DataFrame({
            "Name": wide["animal"],
            "Treatment": wide["Treatment"],
            "DeltaPI": _numeric(wide, primary_col) - _numeric(wide, "p0"),
        })
        drawn |= _strip_panel(axes[1], delta, "DeltaPI", treatments,
                              f"Δ PI ({primary_label} − {labels[0]})",
                              ref_line=0.0, sides=sides)
        axes[1].set_title("Change from baseline", fontsize=10, color=_INK)
        fig.tight_layout()
        _add_side_legend(fig, sides, drawn)
        return [_fig_to_block(
            fig, title="Emergence & persistence",
            caption=_side_caption(
                f"Left: each animal's PI across phases (thin lines) with "
                f"treatment means (bold"
                + (", diamonds" if sides is not None else "") + "). Right: "
                f"within-animal change from {labels[0]} to {primary_label}; "
                "positive = toward Light.", sides, drawn))]
    except Exception:  # noqa: BLE001
        plt.close("all")
        return []
