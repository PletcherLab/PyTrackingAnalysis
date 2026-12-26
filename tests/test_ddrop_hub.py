"""A DDrop Experiment in the Hub and the QC Viewer: the Analyze panel's
tested-measure boxes (Scott, 2026-12-08) and the QC Viewer's Removed flies.

Qt runs under the offscreen platform plugin; the module is skipped when a
QApplication cannot be created.
"""

from __future__ import annotations

import os

import pytest
import yaml

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PyQt6.QtWidgets")

from PyQt6.QtWidgets import QApplication  # noqa: E402

from test_ddrop import _REPEATED, write_ddrop_recording  # noqa: E402

from pytrackinganalysis import ddrop  # noqa: E402
from pytrackinganalysis import Experiment as ExperimentMod  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        try:
            app = QApplication([])
        except Exception as err:  # noqa: BLE001
            pytest.skip(f"Qt is unavailable: {err}")
    return app


@pytest.fixture
def hub(qapp):
    from pytrackinganalysis.apps.hub import HubWindow

    win = HubWindow()
    win.resize(1400, 900)
    win.show()
    qapp.processEvents()
    yield win
    win.close()


def _load(hub, qapp, root):
    hub._exp = ExperimentMod.Experiment(str(root))
    hub._on_experiment_ready()
    qapp.processEvents()
    return hub._exp


def test_the_analyze_panel_ticks_the_measures_a_ddrop_experiment_tests(
        hub, qapp, tmp_path):
    root = write_ddrop_recording(tmp_path / "Run1", _REPEATED)
    exp = _load(hub, qapp, root)

    boxes = hub._tested_boxes
    assert list(boxes) == ddrop.measure_names()
    assert [n for n, b in boxes.items() if b.isChecked()] == ddrop.default_tested()
    assert boxes["Sec15_mm"].text() == "15 s"
    assert "SecTo90: seconds to 90% of the tube" in boxes["SecTo90"].toolTip()
    assert hub._tested_host.isVisibleTo(hub._cards["analyze"])
    assert not hub._facet_checkbox.isVisibleTo(hub._cards["analyze"])

    hub._open_panel("analyze")
    qapp.processEvents()
    assert hub._panels["analyze"].width() <= 500
    for box in boxes.values():
        assert box.width() >= box.minimumSizeHint().width(), box.text()
    ## One grid: like boxes line up down the card, Reached's percentages
    ## under Latency's (user feedback 2026-12-08).
    x = {name: box.x() for name, box in boxes.items()}
    assert x["AvgSpeed"] == x["TotalDistance"] == x["Sec3_mm"] == x["SecFirstSeen"] \
        == x["PercWalking"]
    for h in (25, 50, 75, 90):
        assert x[f"SecTo{h}"] == x[f"Reached{h}"]
    assert x["Sec15_mm"] == x["SecTo90"]

    ## A tick is saved in the config and used by the next run.
    boxes["PercResting"].setChecked(True)
    config_file = root / "tracking_config.yaml"
    saved = yaml.safe_load(config_file.read_text())["global"]["tested_measures"]
    assert saved == ddrop.default_tested() + ["PercResting"]
    assert exp._stats_metrics()[-1] == "PercResting"
    ## The default again: no key at all.
    boxes["PercResting"].setChecked(False)
    assert "tested_measures" not in yaml.safe_load(config_file.read_text())["global"]

    ## Choose All and Choose None tick every box, saved once each.
    saves = []
    real = hub._on_tested_toggled
    hub._on_tested_toggled = lambda *a: (saves.append(1), real())
    hub._btn_tested_all.click()
    assert all(b.isChecked() for b in boxes.values())
    saved = yaml.safe_load(config_file.read_text())["global"]["tested_measures"]
    assert saved == ddrop.measure_names()
    hub._btn_tested_none.click()
    assert not any(b.isChecked() for b in boxes.values())
    assert yaml.safe_load(config_file.read_text())["global"]["tested_measures"] == []
    assert exp._stats_metrics() == []
    assert saves == [1, 1]
    del hub._on_tested_toggled

    hub._set_busy(True)
    assert not hub._tested_host.isEnabled()
    hub._set_busy(False)
    hub._unload_experiment()
    assert hub._tested_boxes == {}
    assert not hub._tested_host.isVisibleTo(hub._cards["analyze"])
    assert hub._panels["analyze"].panel_width() == hub._ANALYZE_PANEL_WIDTH


def test_the_analyze_panel_fits_with_windows_own_check_boxes(
        hub, qapp, tmp_path, monkeypatch):
    """The unseen display draws Qt's Fusion style. A window on Windows has
    Windows's own, whose check boxes are 8 pixels wider: five columns of them
    took the panel past the 500 pixels the test above allows."""
    from PyQt6.QtWidgets import QCheckBox, QStyleFactory

    from pytrackinganalysis.apps import hub as hub_module

    windows = QStyleFactory.create("windows11")
    if windows is None:
        pytest.skip("this Qt has no Windows 11 widget style (only Windows's has)")
    windows.setParent(qapp)     # outlives the boxes: a widget does not keep its style

    class WindowsCheckBox(QCheckBox):
        def __init__(self, *args):
            super().__init__(*args)
            self.setStyle(windows)

    monkeypatch.setattr(hub_module, "QCheckBox", WindowsCheckBox)
    _load(hub, qapp, write_ddrop_recording(tmp_path / "Run1", _REPEATED))
    hub._open_panel("analyze")
    qapp.processEvents()

    ## 10 below the limit: a real display adds up to 5 pixels to the unseen one.
    assert hub._panels["analyze"].width() <= 490
    for box in hub._tested_boxes.values():
        assert box.width() >= box.minimumSizeHint().width(), box.text()


def test_a_reloaded_experiment_shows_its_saved_ticks(hub, qapp, tmp_path):
    root = write_ddrop_recording(tmp_path / "Run1", _REPEATED,
                                 {"tested_measures": ["SecTo50"]})
    _load(hub, qapp, root)
    assert [n for n, b in hub._tested_boxes.items() if b.isChecked()] == ["SecTo50"]


def test_more_checkpoints_than_a_row_wrap_under_the_first_column(hub, qapp, tmp_path):
    root = write_ddrop_recording(tmp_path / "Run1", _REPEATED,
                                 {"checkpoint_seconds": 2})
    _load(hub, qapp, root)
    hub._open_panel("analyze")
    qapp.processEvents()
    boxes = hub._tested_boxes
    ## Sec2..Sec14: five on the first row, Sec12 and Sec14 on the next.
    assert boxes["Sec12_mm"].x() == boxes["Sec2_mm"].x() == boxes["AvgSpeed"].x()
    assert boxes["Sec12_mm"].y() > boxes["Sec2_mm"].y()
    assert boxes["SecFirstSeen"].y() > boxes["Sec14_mm"].y()
    assert boxes["SecTo50"].x() == boxes["Reached50"].x()
