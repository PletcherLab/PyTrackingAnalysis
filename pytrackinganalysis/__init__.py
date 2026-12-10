"""PyTrackingAnalysis package.

Submodules (Arena, Tracker, Experiment, …) are loaded **lazily** on first
attribute access so that the GUI apps can call ``matplotlib.use("Agg")``
*before* pyplot is imported through these submodules. Eagerly importing them
here forced a Qt-based pyplot backend onto worker threads and aborted the
process during ``Run Analysis``.

``from pytrackinganalysis import Experiment`` still works for notebooks and
scripts — Python's PEP-562 ``__getattr__`` turns the access into a normal
``import pytrackinganalysis.Experiment``.
"""
from __future__ import annotations

import importlib
import os
from importlib.metadata import PackageNotFoundError, version as _pkg_version

# The version comes from git (hatch-vcs, pyproject.toml) and is never typed.
try:
    __version__: str = _pkg_version("pytrackinganalysis")
except PackageNotFoundError:
    __version__ = "unknown"

# The app's signature, as the Lab Hub shows it on this app's card: the name
# people read, and a badge of one Font Awesome glyph in white on a rounded
# square of the app's colour (drawn by labkit.ui.icons). labapp.toml states the
# same three, and tests/test_hub_and_widgets.py holds the two together.
# APP_NAME is only ever *shown*: the package, the commands, the settings
# folder and the desktop entries keep the names they have.
APP_NAME = "pyTrack"
APP_GLYPH = "fa5s.route"
APP_COLOR = "#c026d3"

# pyLabKit (../pyLabKit) is the shell pyTrack shares with the lab's other analysis
# apps. It asks who the running app is here, and nowhere else: the badge, the widgets'
# object names (Ptrack*), the settings folder (~/.config/pytrackinganalysis) and the
# Windows taskbar identity. labkit.appinfo imports only the standard library, so this
# keeps the import light.
from labkit import appinfo as _appinfo  # noqa: E402

_appinfo.configure(
    _appinfo.AppInfo(
        name=APP_NAME,
        package="pytrackinganalysis",
        glyph=APP_GLYPH,
        color=APP_COLOR,
        object_prefix="Ptrack",
        config_folder="pytrackinganalysis",
        windows_app_id="PletcherLab.pyTrack",
    )
)

# qtawesome (icons) and pyqtdarktheme both depend on qtpy, which by default
# probes for PyQt5 first and only falls through to PyQt6 if no earlier binding
# is found. This codebase is PyQt6-only — pin qtpy to it so users don't need
# PyQt5 installed and so the error path that *mentions* PyQt5 never triggers.
os.environ.setdefault("QT_API", "pyqt6")

__all__ = [
    "Arena",
    "Counter",
    "Experiment",
    "ExperimentalDesign",
    "PairwiseInteractionCounter",
    "PairwiseInteractionTracker",
    "Parameters",
    "SpecialFunctions",
    "Tracker",
    "TwoChoiceCounter",
    "TwoChoiceTracker",
    "XChoiceTracker",
]


def __getattr__(name):
    if name in __all__:
        module = importlib.import_module(f".{name}", __name__)
        globals()[name] = module
        return module
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__():
    return sorted(list(globals().keys()) + __all__)
