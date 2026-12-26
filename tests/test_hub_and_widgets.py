"""Regressions for the Hub, the QC viewer, and the shared UI widgets.

These are the code paths the existing suite never touched, which is how a
tab-closing crash, three flavours of leak, and a silently-ignored config
selector all survived it. Everything runs headless (offscreen Qt, Agg
matplotlib) against tmp_path, with no real Experiment anywhere.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
import yaml

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("MPLBACKEND", "Agg")

pytest.importorskip("PyQt6.QtWidgets")

import matplotlib  # noqa: E402

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
from PyQt6.QtCore import QCoreApplication, QEvent  # noqa: E402
from PyQt6.QtGui import QPixmap  # noqa: E402
from PyQt6.QtWidgets import QApplication, QMessageBox  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        try:
            app = QApplication([])
        except Exception as err:  # noqa: BLE001
            pytest.skip(f"Qt is unavailable: {err}")
    return app


def flush_deletions() -> None:
    """Run the deferred deletions that ``deleteLater`` queued."""
    QCoreApplication.processEvents()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    QCoreApplication.processEvents()


@pytest.fixture
def no_dialogs(monkeypatch):
    """Swallow modal dialogs — they would block a headless run."""
    seen: dict[str, list] = {"warning": [], "critical": [], "information": [], "question": []}
    for kind in seen:
        monkeypatch.setattr(
            QMessageBox, kind,
            staticmethod(
                lambda *args, _kind=kind, **kwargs: (
                    seen[_kind].append(args) or QMessageBox.StandardButton.Cancel
                )
            ),
        )
    return seen


@pytest.fixture
def png(tmp_path):
    """A real (tiny) PNG on disk — ZoomableImageView rejects unloadable files."""
    path = tmp_path / "artifact.png"
    pix = QPixmap(8, 8)
    pix.fill()
    assert pix.save(str(path), "PNG")
    return path


@pytest.fixture
def hub(qapp, no_dialogs, tmp_path, monkeypatch):
    from pytrackinganalysis.apps.hub import HubWindow

    # Keep the real ui.json out of the way: HubWindow touches recent projects.
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    window = HubWindow()
    ## These tests exercise the artifact/plot tab machinery itself, and the
    ## Batch card's "Suppress new plot / output tabs" switch — on by default —
    ## short-circuits every one of them before a tab is ever made.
    window._chk_suppress_tabs.setChecked(False)
    yield window
    window.close()


# --------------------------------------------------------------------------
# C7 — closing a plot tab then re-running the same task aborted the Hub
# --------------------------------------------------------------------------

def test_reopening_a_closed_artifact_tab_does_not_crash(hub, png):
    """The second 'Saved:' line used to hit a deleted C++ object and SIGABRT."""
    hub._add_artifact_tab(png)
    before = hub._plot_dock.count()

    hub._plot_dock._on_close(hub._plot_dock.count() - 1)
    flush_deletions()

    hub._add_artifact_tab(png)  # must not raise RuntimeError
    assert hub._plot_dock.count() == before


def test_closing_an_artifact_tab_prunes_the_mapping(hub, png):
    key = str(png.resolve())
    hub._add_artifact_tab(png)
    assert key in hub._artifact_tabs

    hub._plot_dock._on_close(hub._plot_dock.count() - 1)
    flush_deletions()

    assert key not in hub._artifact_tabs, "the dead wrapper was left in the map"


def test_clear_plots_prunes_the_artifact_mapping(hub, png):
    hub._add_artifact_tab(png)
    hub._plot_dock.clear_figures()
    flush_deletions()

    assert hub._artifact_tabs == {}
    hub._add_artifact_tab(png)  # must not raise
    assert hub._plot_dock.count() >= 3


def test_add_artifact_tab_tolerates_a_stale_wrapper(hub, png):
    """Defence in depth: a dead entry must not raise out of a queued slot."""
    from labkit.ui.zoom import ZoomableTextView

    dead = ZoomableTextView(png)
    dead.deleteLater()
    flush_deletions()
    hub._artifact_tabs[str(png.resolve())] = dead

    hub._add_artifact_tab(png)  # the RuntimeError path

    assert hub._artifact_tabs[str(png.resolve())] is not dead


def test_an_existing_artifact_tab_is_reused_not_duplicated(hub, png):
    hub._add_artifact_tab(png)
    count = hub._plot_dock.count()
    hub._add_artifact_tab(png)
    assert hub._plot_dock.count() == count


# --------------------------------------------------------------------------
# The dock speaks pyTrack's words (its machinery is pyLabKit's, tested there)
# --------------------------------------------------------------------------

@pytest.fixture
def dock(qapp):
    from labkit.ui.widgets import OutputLog, PlotDock

    from pytrackinganalysis.ui import DOCK_LABELS

    plt.close("all")
    widget = PlotDock(OutputLog(), OutputLog(), labels=DOCK_LABELS)
    yield widget
    widget.deleteLater()
    flush_deletions()
    plt.close("all")


def test_the_dock_has_a_clear_button_per_thing_that_accumulates(dock):
    """Analysis tabs, Output, and Errors each fill up on their own, so each
    gets its own clear — "Clear plots" only ever emptied the first."""
    from PyQt6.QtWidgets import QToolButton

    labels = [b.text() for b in dock.cornerWidget().findChildren(QToolButton)]
    assert labels == ["Clear Analysis Tabs", "Clear Output", "Clear Errors"]


# --------------------------------------------------------------------------
# U4 — QC viewer reloads duplicated every artifact tab
# --------------------------------------------------------------------------

@pytest.fixture
def qc_window(qapp, no_dialogs, tmp_path, monkeypatch):
    from pytrackinganalysis.apps.qc_viewer import QcViewerWindow

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    window = QcViewerWindow()
    yield window
    window.close()


def test_qc_reload_replaces_png_tabs_instead_of_duplicating(qc_window, png):
    qc_window._add_png_tab(png)
    after_first = qc_window._plot_dock.count()

    for _ in range(9):
        qc_window._add_png_tab(png)

    assert qc_window._plot_dock.count() == after_first, (
        "ten reloads used to leave ten copies of every artifact tab"
    )


def test_qc_png_tabs_for_different_files_still_coexist(qc_window, png, tmp_path):
    other = tmp_path / "second.png"
    pix = QPixmap(8, 8)
    pix.fill()
    pix.save(str(other), "PNG")

    qc_window._add_png_tab(png)
    qc_window._add_png_tab(other)

    titles = {qc_window._plot_dock.tabText(i) for i in range(qc_window._plot_dock.count())}
    assert {"artifact", "second"} <= titles


# --------------------------------------------------------------------------
# U5 — closing a window mid-load destroyed a running QThread
# --------------------------------------------------------------------------

def test_closing_the_qc_viewer_waits_for_the_loader(qc_window):
    import time

    from labkit.worker import TaskWorker

    worker = TaskWorker("Load experiment", lambda: time.sleep(0.2) or "ok")
    qc_window._loader = worker
    worker.start()

    qc_window.close()

    assert not worker.isRunning()
    assert qc_window._loader is None


def test_closing_the_hub_waits_for_a_running_task(hub, no_dialogs, monkeypatch):
    import time

    from labkit.worker import TaskWorker

    monkeypatch.setattr(
        QMessageBox, "question",
        staticmethod(lambda *a, **k: QMessageBox.StandardButton.Ok),
    )
    worker = TaskWorker("Run analysis", lambda: time.sleep(0.2) or "ok")
    hub._worker = worker
    worker.start()

    hub.close()

    assert not worker.isRunning()


# --------------------------------------------------------------------------
# U1 — Load / Scripts always use the canonical tracking_config.yaml
# --------------------------------------------------------------------------

def _write_config(path, script_name):
    path.write_text(yaml.safe_dump({
        "global": {"tracking_type": "TRACKER", "tracking_rig": "small_arena"},
        "tracking_regions": {"T_1": {"experimental_factors": "Ctrl"}},
        "scripts": [{
            "name": script_name,
            "steps": [{"action": "load_experiment", "params": {"path": "."}}],
        }],
    }, sort_keys=False))


def test_scripts_follow_the_canonical_config(hub, tmp_path):
    """Scripts read tracking_config.yaml — alternate YAMLs are ignored."""
    _write_config(tmp_path / "tracking_config.yaml", "canonical")
    _write_config(tmp_path / "alt_config.yaml", "alternative")
    hub._set_project_dir(tmp_path)
    assert hub._scripts_combo.currentText() == "canonical"
    assert hub._config_path() == tmp_path / "tracking_config.yaml"


def test_loading_uses_the_canonical_config(hub, tmp_path, monkeypatch):
    """Load always opens tracking_config.yaml (no Project-card picker)."""
    _write_config(tmp_path / "tracking_config.yaml", "canonical")
    _write_config(tmp_path / "alt_config.yaml", "alternative")
    hub._set_project_dir(tmp_path)

    from pytrackinganalysis.apps import hub as hub_mod

    seen: dict = {}

    class _FakeExperiment:
        def __init__(self, project_directory, config_path=None, **kwargs):
            seen["project_directory"] = project_directory
            seen["config_path"] = config_path

        def run_qc(self):
            pass

        def __str__(self):
            return "fake"

    monkeypatch.setattr(hub_mod.ExperimentMod, "Experiment", _FakeExperiment)
    monkeypatch.setattr(
        hub, "_spawn_task_with_callbacks",
        lambda label, task, on_ok, on_fail, **kwargs: task(),
    )

    hub._load_experiment()

    assert seen.get("config_path") == "tracking_config.yaml"


def test_experiment_honours_an_alternative_config_path(tmp_path):
    """The parameter the Hub relies on, pinned at the Experiment level."""
    from pytrackinganalysis import Experiment as ExperimentMod
    from test_experiment_integration import write_project

    root = write_project(tmp_path / "proj")
    alt = root / "alt_config.yaml"
    canonical = yaml.safe_load((root / "tracking_config.yaml").read_text())
    canonical["global"]["facet_cutoffs"] = [3]
    alt.write_text(yaml.safe_dump(canonical, sort_keys=False))

    exp = ExperimentMod.Experiment(str(root), config_path="alt_config.yaml")

    assert exp.config_path == str(alt)
    assert exp.facet_cutoffs == (3,), "the alternative config was not the one loaded"


# --------------------------------------------------------------------------
# U2 — plot rendering raced the worker over the global plt.show
# --------------------------------------------------------------------------

def test_busy_disables_the_plots_card(hub):
    hub._set_busy(True)
    assert not hub._cards["plots"].isEnabled(), (
        "a plot click during an analysis corrupted plt.show for both"
    )
    hub._set_busy(False)
    assert hub._cards["plots"].isEnabled()


def test_plot_rendering_is_dispatched_to_the_worker(hub, qapp):
    """The only workload the Hub ran inline, straight into the worker's plt.show."""
    import threading
    import time
    from types import SimpleNamespace

    ran_on: list[int] = []

    def _plot():
        ran_on.append(threading.get_ident())
        plt.figure()
        plt.show()

    hub._exp = SimpleNamespace(
        arena=SimpleNamespace(plot_thing=_plot), facet_cutoffs=None
    )
    tabs_before = hub._plot_dock.count()

    hub._render_plot("plot_thing", {}, "Thing")
    assert hub._worker is not None, "the plot ran inline on the GUI thread"

    deadline = time.monotonic() + 10
    while hub._worker is not None and time.monotonic() < deadline:
        QCoreApplication.processEvents()

    assert ran_on and ran_on[0] != threading.get_ident()
    assert hub._plot_dock.count() == tabs_before + 1
    assert plt.get_fignums() == []


# --------------------------------------------------------------------------
# U9 — pyTrack's settings live in its own folder, wherever the config home is
# --------------------------------------------------------------------------

def test_settings_follow_the_config_home_whenever_it_is_set(tmp_path, monkeypatch):
    """The location was fixed when the module was first imported, so a test
    that pointed XDG_CONFIG_HOME elsewhere afterwards still wrote its
    temporary folders into the user's real recent-project list."""
    from labkit.ui import settings as ui_settings

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "late"))
    ui_settings.add_recent_project(tmp_path / "proj")
    written = tmp_path / "late" / "pytrackinganalysis" / "ui.json"
    assert written.is_file()
    assert json.loads(written.read_text())["recent_projects"] == [
        str((tmp_path / "proj").resolve())]


def test_an_empty_config_home_counts_as_unset(monkeypatch):
    from pathlib import Path

    from labkit.ui import settings as ui_settings

    monkeypatch.setenv("XDG_CONFIG_HOME", "")
    for name in ("HOME", "USERPROFILE"):    # Windows reads the second
        monkeypatch.setenv(name, "/nonexistent-home")
    assert ui_settings.config_file() == Path(
        "/nonexistent-home/.config/pytrackinganalysis/ui.json")


@pytest.mark.parametrize("config_home", ["", "relative/cfg"])
def test_an_empty_or_relative_config_home_is_ignored_everywhere(
        tmp_path, monkeypatch, config_home):
    """The XDG spec ignores an empty or relative XDG_CONFIG_HOME. The AI
    model cache and the AI keys' .env read it raw, so they landed under
    whatever folder the app was started from. (pyFLIC's rule, carried
    2026-12-10; the folder is now pyLabKit's ``appinfo.config_dir``, and
    pyTrack's is ``pytrackinganalysis``.)"""
    from labkit.ai import base as ai_base
    from labkit.ai import model_catalog
    from labkit.ui import settings as ui_settings

    home = tmp_path / "home"
    start = tmp_path / "start"
    for root, value in ((home / ".config", "home"), (start, "start"),
                        (start / "relative" / "cfg", "start")):
        (root / "pytrackinganalysis").mkdir(parents=True)
        (root / "pytrackinganalysis" / ".env").write_text(f"PYTRACK_XDG_PROBE={value}\n")
    for name in ("HOME", "USERPROFILE"):    # Windows reads the second
        monkeypatch.setenv(name, str(home))
    monkeypatch.setenv("XDG_CONFIG_HOME", config_home)
    monkeypatch.chdir(start)

    folder = home / ".config" / "pytrackinganalysis"
    assert ui_settings.config_file() == folder / "ui.json"
    assert model_catalog.cache_file() == folder / "ai_models.json"

    monkeypatch.setattr(ai_base, "_loaded", set())
    try:
        ai_base.load_api_env()
        assert os.environ.get("PYTRACK_XDG_PROBE") == "home"
    finally:
        os.environ.pop("PYTRACK_XDG_PROBE", None)


def test_the_suite_never_writes_the_real_settings():
    """conftest points every test at a folder of its own."""
    from pathlib import Path

    from labkit.ui import settings as ui_settings

    real = Path.home() / ".config" / "pytrackinganalysis"
    assert real not in ui_settings.config_file().parents


# --------------------------------------------------------------------------
# U9 — assorted smaller items
# --------------------------------------------------------------------------

def test_every_app_id_gets_a_desktop_entry():
    """Each app registers its ID with the desktop portal; an ID with no
    installed .desktop entry logs "App info not found" on every launch (the
    Plot Editor was missing from the installer)."""
    import re
    from pathlib import Path

    from pytrackinganalysis import install_desktop

    apps = Path(install_desktop.__file__).parent / "apps"
    ids = {m for path in apps.glob("*.py")
           for m in re.findall(r'setDesktopFileName\("([^"]+)"\)',
                               path.read_text(encoding="utf-8"))}
    assert ids >= {"pytrack-hub", "pytrack-plots"}
    assert ids <= {entry.command for entry in install_desktop.ENTRIES}


def test_desktop_entries_show_the_apps_name_and_keep_their_identifiers():
    """A launcher shows the name people read. The entry's file name and its
    icon's file name are what the desktop matches a window by, so they stay."""
    from pytrackinganalysis import install_desktop

    assert install_desktop.ENTRIES and all(
        entry.name.startswith("pyTrack ") for entry in install_desktop.ENTRIES)
    assert [entry.command for entry in install_desktop.ENTRIES] == [
        "pytrack-hub", "pytrack-config", "pytrack-qc", "pytrack-plots"]
    assert install_desktop.ICON_NAME == "pytrackinganalysis"


def test_a_failed_task_shows_a_dialog(hub, no_dialogs):
    hub._on_task_failed("Run analysis failed: no data/ folder\nTraceback…")
    assert no_dialogs["warning"], "a failed analysis looked exactly like a finished one"
    ## Why, not only that: pyLabKit's worker puts the reason on the first line.
    assert no_dialogs["warning"][-1][2] == (
        "Run analysis failed: no data/ folder\n\n"
        "See the Errors tab for the full traceback.")
    assert "Traceback…" in hub._err_log.toPlainText()


def test_a_table_held_open_in_excel_is_named_with_what_to_do(hub, no_dialogs,
                                                              monkeypatch):
    """On Windows a results file open in Excel cannot be replaced: the pop-up names
    it and says to close it, as pyLabKit's worker words it."""
    from labkit import worker as kit_worker

    monkeypatch.setattr(kit_worker, "_OPEN_FILES_ARE_LOCKED", True)

    def _task():
        raise PermissionError(13, "Permission denied",
                              r"C:\Lab\Study\analysis\Study_Summary.csv")

    worker = kit_worker.TaskWorker("Run analysis", _task)
    worker.failed.connect(hub._on_task_failed)
    worker.run()                                      # here, not on a thread
    said = no_dialogs["warning"][-1][2]
    assert said.startswith("Run analysis failed: Study_Summary.csv could not be "
                           "written: it may be open in another program, such as Excel. "
                           "Close it and run again.")
    assert "PermissionError" in hub._err_log.toPlainText()


# --------------------------------------------------------------------------
# Run-notes dialog on the analysis / report buttons
# --------------------------------------------------------------------------

class _NotesExp:
    def __init__(self, existing="old note"):
        self.existing = existing
        self.saved = None

    def read_run_notes(self):
        return self.existing

    def write_run_notes(self, text):
        self.saved = text

    def run_analysis(self):
        pass

    def create_report(self):
        return "done"


def test_run_notes_dialog_saves_before_the_report_task(hub, monkeypatch):
    from pytrackinganalysis.apps import hub as hub_mod

    exp = _NotesExp()
    hub._exp = exp
    spawned = []
    monkeypatch.setattr(hub, "_spawn_task",
                        lambda title, fn: spawned.append(title))
    seen = {}

    def _fake_dialog(parent, title, label, text=""):
        seen["prefill"] = text
        return "fresh notes", True

    monkeypatch.setattr(hub_mod.QInputDialog, "getMultiLineText",
                        staticmethod(_fake_dialog))
    hub._run_create_report()
    assert seen["prefill"] == "old note", "existing notes were not offered for editing"
    assert exp.saved == "fresh notes"
    assert spawned == ["PDF report"]


def test_run_notes_dialog_cancel_keeps_existing_notes(hub, monkeypatch):
    from pytrackinganalysis.apps import hub as hub_mod

    exp = _NotesExp()
    hub._exp = exp
    spawned = []
    monkeypatch.setattr(hub, "_spawn_task",
                        lambda title, fn: spawned.append(title))
    monkeypatch.setattr(hub_mod.QInputDialog, "getMultiLineText",
                        staticmethod(lambda *a, **k: ("ignored", False)))
    hub._run_full_analysis()
    assert exp.saved is None, "cancel must not touch the saved notes"
    assert spawned == ["Run analysis"], "cancelling notes must not cancel the run"


def test_finished_child_apps_are_reaped(hub):
    class _FakeProcess:
        def __init__(self, code):
            self.pid = 4242
            self._code = code
            self.polled = 0

        def poll(self):
            self.polled += 1
            return self._code

    done, running = _FakeProcess(0), _FakeProcess(None)
    hub._subapps = [("qc", done), ("config", running)]

    hub._reap_subapps()

    assert [entry[1] for entry in hub._subapps] == [running]
    assert done.polled == 1


def test_qc_threshold_comes_from_the_config(qc_window):
    """0.90/0.80 were hardcoded while the core's cutoff is configurable."""
    from types import SimpleNamespace

    from pytrackinganalysis.apps.qc_viewer import _core_qc_cutoff

    exp = SimpleNamespace(config={"global": {"qc_cutoff": 0.75}})
    qc_window._apply_qc_cutoff(exp)
    assert qc_window._THR_GREEN == pytest.approx(0.75)
    assert qc_window._THR_YELLOW < qc_window._THR_GREEN

    qc_window._apply_qc_cutoff(SimpleNamespace(config={"global": {}}))
    assert qc_window._THR_GREEN == pytest.approx(_core_qc_cutoff())


def test_the_qc_default_matches_the_analysis_core(qapp):
    import inspect

    from pytrackinganalysis import Experiment as ExperimentMod
    from pytrackinganalysis.apps.qc_viewer import _core_qc_cutoff

    core = inspect.signature(ExperimentMod.Experiment.qc).parameters["cutoff"].default
    assert _core_qc_cutoff() == pytest.approx(core)


# --------------------------------------------------------------------------
# The app's signature — its name and its badge, as the Lab Hub shows them
# --------------------------------------------------------------------------

def _rgb(image, x, y):
    color = image.pixelColor(x, y)
    return color.red(), color.green(), color.blue()


@pytest.mark.parametrize("size", [16, 256])
def test_the_badge_is_the_glyph_in_white_on_a_rounded_square_of_the_apps_colour(
        qapp, size):
    from PyQt6.QtGui import QColor

    from pytrackinganalysis import APP_COLOR
    from labkit.ui.icons import render_app_badge

    badge = render_app_badge(size)
    assert (badge.width(), badge.height()) == (size, size)
    image = badge.toImage()

    # Rounded: the very corner is left clear, on all four sides.
    last = size - 1
    for x, y in ((0, 0), (last, 0), (0, last), (last, last)):
        assert image.pixelColor(x, y).alpha() == 0

    # Just inside the top edge at mid-width is the square, in the app's colour.
    colour = QColor(APP_COLOR)
    assert image.pixelColor(size // 2, 1).alpha() == 255
    assert _rgb(image, size // 2, 1) == (colour.red(), colour.green(), colour.blue())

    # The glyph is white and sits in the middle: white pixels inside the
    # central box it is drawn in, and none in the band around that box.
    def is_white(x, y):
        return min(_rgb(image, x, y)) >= 200

    edge = round(size * 0.21)
    inside = range(edge, size - edge)
    white = [(x, y) for x in range(size) for y in range(size) if is_white(x, y)]
    assert white, "the badge has no glyph"
    assert all(x in inside and y in inside for x, y in white)
    if size >= 64:
        assert _rgb(image, size // 2, size // 2) == (255, 255, 255)


def test_the_hub_opens_under_the_badge(qapp, no_dialogs, monkeypatch):
    """``main()`` gives the application the badge, so the Hub's window — and
    every dialog it opens — carries it in its title bar and the taskbar."""
    import sys

    from PyQt6.QtCore import QSize
    from PyQt6.QtGui import QIcon

    from pytrackinganalysis.apps import hub as hub_module
    from labkit.ui.icons import render_app_badge

    opened = []
    monkeypatch.setattr(hub_module.HubWindow, "show", lambda self: opened.append(self))
    monkeypatch.setattr(hub_module, "apply_theme", lambda *args, **kwargs: None)
    # No event loop, and the window is not deleted as run_event_loop would once the
    # loop returned: the test looks at it after main() (EXIT_CRASH_PLAN).
    monkeypatch.setattr(hub_module, "run_event_loop", lambda app: 0)
    monkeypatch.setattr(sys, "argv", ["pytrack"])
    monkeypatch.delenv("LABHUB_PERSON", raising=False)
    icon_before, desktop_file_before = qapp.windowIcon(), qapp.desktopFileName()
    qapp.setWindowIcon(QIcon())
    try:
        assert hub_module.main() == 0
        (window,) = opened
        try:
            assert not window.windowIcon().isNull()
            assert (window.windowIcon().pixmap(QSize(32, 32), 1.0).toImage()
                    == render_app_badge(32).toImage())
            assert window.windowTitle() == "pyTrack — Analysis Hub"
        finally:
            window.close()
    finally:
        qapp.setWindowIcon(icon_before)
        qapp.setDesktopFileName(desktop_file_before)


@pytest.mark.parametrize("module_name, window_class, sink", [
    ("hub", "HubWindow", "errors tab"),
    ("qc_viewer", "QcViewerWindow", "errors tab"),
    ("config_editor", "ConfigEditorWindow", "status bar"),
    ("plot_editor", "PlotEditorWindow", "status bar"),
])
def test_every_window_logs_an_uncaught_error_instead_of_aborting(
        qapp, no_dialogs, monkeypatch, tmp_path, module_name, window_class, sink):
    """PyQt6 aborts the process when an exception escapes a slot under the
    default ``sys.excepthook``, so one unexpected error in a button handler
    took every open window down. Each window's ``main()`` installs a hook
    that logs it instead. (pySurv's and pyEggs's ``install_excepthook``,
    carried 2026-12-10.)"""
    import importlib
    import sys

    module = importlib.import_module(f"pytrackinganalysis.apps.{module_name}")
    opened = []
    monkeypatch.setattr(getattr(module, window_class), "show",
                        lambda self: opened.append(self))
    monkeypatch.setattr(module, "apply_theme", lambda *args, **kwargs: None)
    # No event loop, and the window is not deleted as run_event_loop would once the
    # loop returned: the test looks at it after main() (EXIT_CRASH_PLAN).
    monkeypatch.setattr(module, "run_event_loop", lambda app: 0)
    monkeypatch.setattr(sys, "argv", [f"pytrack-{module_name}"])
    monkeypatch.delenv("LABHUB_PERSON", raising=False)
    monkeypatch.chdir(tmp_path)               # no tracking_config.yaml here
    icon_before, desktop_file_before = qapp.windowIcon(), qapp.desktopFileName()
    default = sys.excepthook
    try:
        assert module.main() == 0
        (window,) = opened
        try:
            assert sys.excepthook is not default
            try:
                raise RuntimeError("boom in a slot")
            except RuntimeError:
                sys.excepthook(*sys.exc_info())
            qapp.processEvents()
            if sink == "errors tab":
                assert "boom in a slot" in window._err_log.toPlainText()
                assert "boom in a slot" in window._log.toPlainText()
            else:
                assert ("RuntimeError: boom in a slot"
                        in window.statusBar().currentMessage())
        finally:
            window.close()
    finally:
        qapp.setWindowIcon(icon_before)
        qapp.setDesktopFileName(desktop_file_before)


def test_the_hub_has_no_bar_of_its_own_and_keeps_help_and_theme_in_the_clear_row(
        hub, qapp):
    """The window's own title bar carries the name and the badge, so nothing
    sits above the tiles: the ribbon is the top of the window, and help and
    the theme toggle close the row of clear buttons, as pyflic's Hub has it."""
    from PyQt6.QtCore import Qt
    from PyQt6.QtWidgets import QLabel

    from labkit.ui.widgets import TopBar

    hub.resize(1350, 860)
    hub.show()
    qapp.processEvents()

    assert hub.findChildren(TopBar) == []
    assert not hasattr(hub, "_top_bar")
    assert hub.windowTitle() == "pyTrack — Analysis Hub"
    assert hub._ribbon.mapTo(hub, hub._ribbon.rect().topLeft()).y() == 0
    # The name is the title bar's to show, and the badge is the window's icon.
    assert not [label for label in hub.findChildren(QLabel)
                if label.text() == hub.windowTitle()]

    row = hub._plot_dock.cornerWidget().layout()
    buttons = [row.itemAt(i).widget() for i in range(row.count())]
    assert [button.text() for button in buttons] == [
        "Clear Analysis Tabs", "Clear Output", "Clear Errors", "", ""]
    assert buttons[3] is hub._btn_help
    assert buttons[4] is hub._btn_theme
    clear_errors = buttons[2]
    assert (clear_errors.geometry().right() < hub._btn_help.x()
            < hub._btn_help.geometry().right() < hub._btn_theme.x())
    for button in (hub._btn_help, hub._btn_theme):
        # Icon-only and flat, and the size of the clear buttons beside it.
        assert button.isVisible()
        assert not button.icon().isNull()
        assert button.toolButtonStyle() == Qt.ToolButtonStyle.ToolButtonIconOnly
        assert button.autoRaise()
        assert button.iconSize() == clear_errors.iconSize()
        assert (button.y(), button.height()) == (clear_errors.y(), clear_errors.height())
    assert hub._btn_help.toolTip() == "Help"
    assert hub._btn_theme.toolTip() == "Toggle light / dark theme"


def test_help_and_the_theme_toggle_do_in_the_clear_row_what_they_did_in_the_bar(
        hub, monkeypatch):
    from pytrackinganalysis.apps import hub as hub_module
    from labkit.ui import settings as ui_settings

    def shown(button):
        return button.icon().pixmap(button.iconSize(), 1.0).toImage()

    # Help: the help browser, on the first topic, with the Hub as its parent.
    opened = []
    monkeypatch.setattr(hub_module, "open_help", opened.append)
    hub._btn_help.click()
    assert opened == ["getting_started"]

    # The theme toggle: the other theme is applied and remembered, and the
    # button turns from the moon into the sun. The application's real theme
    # is left alone — every later test shares it. (The toggle's body is
    # labkit.ui.theme.toggle_theme.)
    from labkit.ui import theme as kit_theme

    applied = []

    def fake_apply(app, mode):
        applied.append(mode)
        monkeypatch.setattr(kit_theme, "_resolved_mode", mode)

    monkeypatch.setattr(kit_theme, "_resolved_mode", "light")
    monkeypatch.setattr(kit_theme, "apply_theme", fake_apply)
    hub._retint_corner_buttons()
    moon = shown(hub._btn_theme)
    hub._btn_theme.click()
    assert applied == ["dark"]
    assert ui_settings.get("theme") == "dark"
    assert shown(hub._btn_theme) != moon
    assert not hub._btn_help.icon().isNull()


def test_every_program_takes_the_badge_and_the_windows_app_id():
    """Every program that opens a window of its own gives the application the
    badge and tells Windows whose window it is (``configure_identity``), once
    the application exists and before any window does."""
    from pathlib import Path

    from pytrackinganalysis import apps

    programs = {}
    for path in Path(apps.__file__).parent.glob("*.py"):
        source = path.read_text(encoding="utf-8")
        if "QApplication(sys.argv)" in source:
            programs[path.stem] = source
    assert set(programs) == {"hub", "config_editor", "qc_viewer", "plot_editor"}
    for name, source in programs.items():
        main = source[source.index("def main() -> int:"):]
        assert "configure_identity(app)" in main, name
        assert (main.index("QApplication(") < main.index("configure_identity(app)")
                < main.index("win = ")), name


def test_every_program_deletes_its_windows_before_python_ends():
    """Every program that runs an event loop runs it through pyLabKit's
    ``run_event_loop``, which deletes the windows left behind once the loop
    returns. With ``app.exec()`` alone they went in Qt's teardown, and now and
    then the process ended in a segmentation fault (exit 139) after the loop had
    returned 0 (the Lab Hub's ``docs/EXIT_CRASH_PLAN.md``)."""
    import re
    from pathlib import Path

    import pytrackinganalysis
    from pytrackinganalysis import apps

    package = Path(pytrackinganalysis.__file__).parent
    loops = {}
    for path in package.rglob("*.py"):
        source = path.read_text(encoding="utf-8")
        if re.search(r"\bapp\.exec(_)?\(\)", source) or "run_event_loop(" in source:
            loops[path.relative_to(package).as_posix()] = source
    assert set(loops) == {
        "apps/hub.py", "apps/config_editor.py", "apps/qc_viewer.py", "apps/plot_editor.py"}
    for name, source in loops.items():
        assert not re.search(r"\bapp\.exec(_)?\(\)", source), name
        assert "from labkit.gui_env import" in source and "run_event_loop" in source, name
        main = source[source.index("def main() -> int:"):]
        assert "return run_event_loop(app)" in main, name
    assert Path(apps.__file__).parent == package / "apps"


def test_a_program_returns_the_loops_code_and_deletes_its_window(monkeypatch, tmp_path):
    """Behaviourally, for the Config Editor: ``main()`` returns what the event loop
    returned, and its window is deleted before ``main()`` comes back."""
    import sys

    from PyQt6 import sip
    from PyQt6.QtWidgets import QApplication

    from pytrackinganalysis.apps import config_editor

    app = QApplication.instance()
    made = []
    real = config_editor.ConfigEditorWindow

    def window(*args, **kwargs):
        win = real(*args, **kwargs)
        made.append(win)
        return win

    def exec_():
        for win in made:
            win.close()
        return 7

    monkeypatch.setattr(config_editor, "ConfigEditorWindow", window)
    monkeypatch.setattr(config_editor, "apply_theme", lambda *a, **k: None)
    monkeypatch.setattr(config_editor, "install_excepthook", lambda *a, **k: None)
    monkeypatch.setattr(app, "exec", exec_)
    monkeypatch.setattr(sys, "argv", ["pytrack-config", str(tmp_path), "--person="])
    monkeypatch.setattr(app, "setDesktopFileName", lambda name: None)
    # Only this test's window is offered for deletion, not the windows other
    # tests in the session still hold.
    monkeypatch.setattr(QApplication, "topLevelWidgets", staticmethod(lambda: list(made)))
    assert config_editor.main() == 7
    assert len(made) == 1
    assert sip.isdeleted(made[0])


def test_the_windows_app_id_is_set_on_windows_only_and_never_raises(monkeypatch):
    """What can be checked away from Windows: the call that is made there,
    that nothing is called anywhere else, and that a failure stays quiet."""
    import ctypes
    import sys
    from types import SimpleNamespace

    from labkit.ui import icons

    asked = []
    shell32 = SimpleNamespace(SetCurrentProcessExplicitAppUserModelID=asked.append)
    monkeypatch.setattr(ctypes, "windll", SimpleNamespace(shell32=shell32), raising=False)

    monkeypatch.setattr(sys, "platform", "linux")
    icons.set_windows_app_id()
    assert asked == []

    monkeypatch.setattr(sys, "platform", "win32")
    icons.set_windows_app_id()
    assert asked == ["PletcherLab.pyTrack"]

    def refuse(_app_id):
        raise OSError("no shell")

    shell32.SetCurrentProcessExplicitAppUserModelID = refuse
    icons.set_windows_app_id()

    monkeypatch.delattr(ctypes, "windll")
    icons.set_windows_app_id()


def test_the_manifest_states_the_same_signature():
    """``labapp.toml`` is what the Lab Hub reads to draw this app's card; the
    app draws its own badge from the package's constants. One signature."""
    import tomllib
    from pathlib import Path

    from pytrackinganalysis import APP_COLOR, APP_GLYPH, APP_NAME

    manifest = tomllib.loads(
        (Path(__file__).resolve().parents[1] / "labapp.toml").read_text(encoding="utf-8"))
    assert APP_NAME == "pyTrack"
    assert manifest["app"]["name"] == APP_NAME
    assert manifest["app"]["icon"] == APP_GLYPH
    assert manifest["app"]["colour"].lower() == APP_COLOR.lower()
    assert manifest["windows"]["main"]["title"] == APP_NAME


def test_a_pdf_report_names_the_app_by_its_official_name(tmp_path):
    """The PDF's Author is the shown name, pyTrack, not the package's name."""
    from labkit import report
    from pytrackinganalysis import APP_NAME

    path = tmp_path / "report.pdf"
    report.render(report.Report("A report").add(report.Paragraph("text")), str(path))
    data = path.read_bytes()
    assert APP_NAME == "pyTrack"
    assert b"/Author (pyTrack)" in data
    assert b"PyTrackingAnalysis" not in data


# --------------------------------------------------------------------------
# A report opens as a Markdown tab in the dock
# --------------------------------------------------------------------------

def _report_files(folder, stem="Exp"):
    """A PDF stand-in and a real Markdown report with one linked figure."""
    from labkit import report
    from labkit.report import model as m

    pix = QPixmap(8, 8)
    pix.fill()
    png = folder / "fig.png"
    assert pix.save(str(png), "PNG")
    rep = report.Report(stem)
    rep.add(m.Cover(stem, "Tracking Analysis Report"))
    rep.add(m.Table(["A", "B"], [["1", "2"]], title="T"))
    rep.add(m.Figure(png.read_bytes(), title="Plot"))
    pdf = folder / f"{stem}_report.pdf"
    pdf.write_bytes(b"%PDF-")
    md = Path(report.render(rep, str(folder / f"{stem}_report.md"), backend="markdown"))
    return pdf, md


def _tab_titles(hub):
    dock = hub._plot_dock
    return [dock.tabText(i) for i in range(dock.count())]


def test_open_report_tab_shows_the_markdown_and_resolves_images(hub, tmp_path):
    from labkit.ui.zoom import ZoomableMarkdownView

    _pdf, md = _report_files(tmp_path)
    hub._open_report_tab(md)
    assert "Exp_report.md" in _tab_titles(hub)
    view = hub._plot_dock.currentWidget()
    assert isinstance(view, ZoomableMarkdownView)
    html = view._browser.toHtml()
    assert "Tracking Analysis Report" in html and "Exp_report_figures" in html
    ## The figure resolves relative to the .md, not the working directory.
    from PyQt6.QtCore import QUrl
    from PyQt6.QtGui import QTextDocument

    image = view._browser.loadResource(
        QTextDocument.ResourceType.ImageResource.value,
        QUrl("Exp_report_figures/figure_01.png"))
    assert image is not None and not image.isNull()


def test_opening_a_report_again_replaces_its_tab(hub, tmp_path):
    _pdf, md = _report_files(tmp_path)
    hub._open_report_tab(md)
    count = hub._plot_dock.count()
    hub._open_report_tab(md)
    assert hub._plot_dock.count() == count
    assert _tab_titles(hub).count("Exp_report.md") == 1


def test_a_missing_markdown_logs_a_line_and_opens_nothing(hub, tmp_path):
    before = hub._plot_dock.count()
    hub._open_report_tab(tmp_path / "Old_report.md")
    assert hub._plot_dock.count() == before
    assert "Old_report.md is missing" in hub._log.toPlainText()


def test_report_tab_opens_even_with_tab_suppression_on(hub, tmp_path):
    hub._chk_suppress_tabs.setChecked(True)
    _pdf, md = _report_files(tmp_path)
    hub._open_report_tab(md)
    assert "Exp_report.md" in _tab_titles(hub)


def test_experiment_report_job_opens_a_tab(hub, tmp_path, monkeypatch):
    pdf, _md = _report_files(tmp_path)

    class _Exp:
        def create_report(self):
            return str(pdf)

    hub._exp = _Exp()
    monkeypatch.setattr(hub, "_prompt_run_notes", lambda exp: None)
    monkeypatch.setattr(hub, "_spawn_task", lambda name, fn: fn())
    hub._run_create_report()
    assert "Exp_report.md" in _tab_titles(hub)


def test_run_analysis_job_opens_a_tab(hub, tmp_path, monkeypatch):
    pdf, _md = _report_files(tmp_path)

    class _Exp:
        def run_analysis(self):
            pass

        def create_report(self):
            return str(pdf)

    hub._exp = _Exp()
    monkeypatch.setattr(hub, "_prompt_run_notes", lambda exp: None)
    monkeypatch.setattr(hub, "_spawn_task", lambda name, fn: fn())
    hub._run_full_analysis()
    assert "Exp_report.md" in _tab_titles(hub)


def test_project_report_job_opens_a_tab(hub, tmp_path, monkeypatch):
    pdf, _md = _report_files(tmp_path, stem="Proj")

    class _Project:
        name = "Proj"
        project_directory = str(tmp_path)
        experiment_names = ["Rep1"]

        def run_all(self):
            return []

        def build_combined_analysis(self):
            return {"written": [], "missing": []}

        def create_report(self):
            return str(pdf)

    monkeypatch.setattr(hub, "_current_project", lambda: _Project())
    monkeypatch.setattr(hub, "_spawn_task", lambda name, fn: fn())
    hub._project_report()
    assert "Proj_report.md" in _tab_titles(hub)


def test_view_reports_opens_a_markdown_tab_for_each_report(hub, tmp_path, monkeypatch):
    proj_pdf, _ = _report_files(tmp_path, stem="Proj")
    rep_dir = tmp_path / "Rep1"
    rep_dir.mkdir()
    rep_pdf, _ = _report_files(rep_dir, stem="Rep1")

    class _Project:
        name = "Proj"
        project_directory = str(tmp_path)
        experiment_names = ["Rep1"]

        def experiment_dir(self, name):
            return str(rep_dir)

    opened = []
    monkeypatch.setattr(hub, "_current_project", lambda: _Project())
    monkeypatch.setattr(hub, "_open_pdf", lambda p: opened.append(p) or True)
    hub._project_view_reports()
    assert opened == [proj_pdf, rep_pdf]               # the PDFs still open
    titles = _tab_titles(hub)
    assert "Proj_report.md" in titles and "Rep1_report.md" in titles
