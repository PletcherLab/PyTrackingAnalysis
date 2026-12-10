"""pyTrack's choices for pyLabKit's UI kit, made once, when this package is imported.

The theme, icons, widgets, settings, zoom views, tile strip and exception hook are
pyLabKit's (``labkit.ui``, in ``../pyLabKit``); pyTrack's windows import them from
there. What is pyTrack's own is said here, and every pyTrack module that builds a
window imports this package first, so the choices are in place before the first
widget:

* its glyphs: the tracking ones and the others only pyTrack names, and its own
  versions of the five the apps draw differently (``ai``, ``batch``, ``csv``,
  ``help``, ``report``);
* its look: the log proportional (tables and tracebacks in a fixed-width span),
  cards not outlined at rest, a card's ``?`` at the right of its title row, the
  plain labels in a card in qdarktheme's own foreground (as they always were), and
  the Script Editor's rules (:func:`script_editor_rules`);
* the plot dock's words (:data:`DOCK_LABELS`), the same in the Hub and the QC Viewer.

The app's identity (its name, badge, ``Ptrack*`` object names and settings folder) is
said in :mod:`pytrackinganalysis` itself.
"""

from __future__ import annotations

from collections.abc import Mapping

from labkit.ui import icons as _icons
from labkit.ui import theme as _theme
from labkit.ui.theme import Category
from labkit.ui.widgets import DockLabels

#: pyTrack's glyphs beyond the 32 every app shares (``labkit.ui.icons.SHARED_GLYPHS``):
#: logical name -> (qtawesome glyph, the category it is tinted with).
GLYPHS: dict[str, tuple[str, Category | None]] = {
    # The five each app draws its own way.
    "ai":         ("fa5s.robot",               Category.AI),
    "batch":      ("fa5s.layer-group",         Category.LOAD),
    "csv":        ("fa5s.file-csv",            Category.ANALYZE),
    "help":       ("fa5s.question-circle",     Category.NEUTRAL),
    "report":     ("fa5s.file-pdf",            Category.ANALYZE),
    # Analyses and plots.
    "basic":      ("fa5s.chart-area",          Category.ANALYZE),
    "binned":     ("fa5s.stream",              Category.ANALYZE),
    "weighted":   ("fa5s.balance-scale",       Category.ANALYZE),
    "tidy":       ("fa5s.table",               Category.ANALYZE),
    "bootstrap":  ("fa5s.dice",                Category.ANALYZE),
    "lightphase": ("fa5s.adjust",              Category.ANALYZE),
    "sensitivity":("fa5s.sliders-h",           Category.ANALYZE),
    "transition": ("fa5s.exchange-alt",        Category.ANALYZE),
    "feeding":    ("fa5s.utensils",            Category.PLOTS),
    "dot":        ("fa5s.braille",             Category.PLOTS),
    "well":       ("fa5s.vials",               Category.PLOTS),
    "compare_cfg":("fa5s.exchange-alt",        Category.TOOLS),
    # Tracking.
    "track":      ("fa5s.route",               Category.ANALYZE),
    "experiment": ("fa5s.flask",               Category.QC),
    "distance":   ("fa5s.ruler-horizontal",    Category.PLOTS),
    "quality":    ("fa5s.check-circle",        Category.QC),
    "xy":         ("fa5s.crosshairs",          Category.PLOTS),
    # Ordering.
    "up":         ("fa5s.chevron-up",          Category.NEUTRAL),
    "down":       ("fa5s.chevron-down",        Category.NEUTRAL),
}  # fmt: skip

#: The plot dock's clear buttons, in pyTrack's words; its tabs are "Output" and "Errors".
DOCK_LABELS = DockLabels(
    "Clear Analysis Tabs",
    "Close all analysis tabs and show the Output tab.",
    "Clear Output",
)

#: The colour of the plain labels in a card: qdarktheme's own foreground, which they
#: wore before the kit gave cards a label colour.
CARD_LABEL_COLORS = {"light": "#4d5157", "dark": "#e4e7eb"}


def script_editor_rules(p: str, c: Mapping[str, str]) -> str:
    """The Script Editor's rules (``script_editor/``), appended after the kit's.

    Its palette tiles, step cards and inspector paint from the surface colours, not
    ``palette(base)`` or ``palette(mid)``, which stay at light values under qdarktheme.
    """
    return f"""
    QFrame#{p}ScriptTile {{
        background: {c["base"]};
    }}
    QFrame#{p}ScriptTile:hover {{
        background: {c["hover"]};
    }}
    QLabel#{p}ScriptTileDesc {{
        color: {c["text"]};
        font-size: 9pt;
    }}
    QFrame#{p}StepCard {{
        background: {c["base"]};
    }}
    QLabel#{p}StepNum {{
        color: {c["muted"]};
    }}
    QLabel#{p}StepChip {{
        color: {c["text"]};
        font-size: 9pt;
    }}
    QWidget#{p}InspectorHeader {{
        background: {c["band"]};
    }}
    QLabel#{p}InspectorDesc {{
        color: {c["text"]};
        font-size: 9pt;
    }}
    QLabel#{p}ScriptHint {{
        color: {c["muted"]};
        font-style: italic;
    }}
    """


_icons.register_glyphs(GLYPHS)
_theme.configure(
    log_font="proportional",
    card_title_widgets="right",
    card_outline=False,
    card_label_colors=CARD_LABEL_COLORS,
    extra_rules=script_editor_rules,
)

__all__ = ["CARD_LABEL_COLORS", "DOCK_LABELS", "GLYPHS", "script_editor_rules"]
