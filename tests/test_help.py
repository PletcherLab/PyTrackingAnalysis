"""pyTrack's help: its topics, its pages, and its words in the reader.

The reader, the ``?`` button and their machinery are pyLabKit's ``labkit.help``, tested in
``../pyLabKit/tests/test_help_*.py``; these tests pin what is pyTrack's own.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from PyQt6.QtWidgets import QApplication

from labkit.help import close_help, help_window, open_help

from pytrackinganalysis.help import (
    MANUAL,
    TOPICS,
    HelpButton,
    get_topic,
    topbar_help_button,
    topic_ids,
)


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


@pytest.fixture
def reader(qapp):
    yield
    close_help()


def test_registry_ids_unique_and_ordered():
    ids = topic_ids()
    assert ids[0] == "getting_started"
    assert len(ids) == len(set(ids))
    assert set(ids) == {t.id for t in TOPICS}


def test_every_topic_has_markdown_file():
    root = Path(__file__).resolve().parents[1] / "pytrackinganalysis" / "help" / "content"
    for topic in TOPICS:
        path = root / topic.filename
        assert path.is_file(), f"missing {path}"
        text = path.read_text(encoding="utf-8").strip()
        assert text, f"empty {path}"
        assert MANUAL.pages.has(topic.id)
        assert MANUAL.pages.page_text(topic.id).strip() == text


def test_every_page_opens_with_its_title_and_every_link_lands():
    assert MANUAL.pages.check() == []


def test_get_topic_unknown_raises():
    with pytest.raises(KeyError, match="Unknown help topic"):
        get_topic("not_a_real_topic")


def test_the_reader_speaks_pytracks_words(reader):
    window = open_help("getting_started")
    assert window.windowTitle() == "Help — Getting started"
    assert window._act_back.text() == "Back"
    assert window._act_fwd.text() == "Forward"
    assert window._search.placeholderText() == "Search help…"
    assert window._btn_next.text() == f"{TOPICS[1].title} ›"
    assert window._btn_prev.text() == "‹ —"
    assert window._lbl_where.text() == "Topics"


def test_the_reader_lists_every_topic_in_order(reader):
    window = open_help("batch_experiments")
    tree = window._tree
    assert tree.topLevelItemCount() == 1
    chapter = tree.topLevelItem(0)
    assert chapter.text(0) == "Topics"
    assert [chapter.child(i).text(0) for i in range(chapter.childCount())] == [
        t.title for t in TOPICS]
    assert window.current == "batch_experiments"


def test_a_help_button_opens_the_reader_at_its_topic(reader):
    btn = HelpButton("outputs", tooltip="Outputs help")
    assert btn.toolTip() == "Outputs help"
    # 27 px: half as large again as the 18 it was (the Lab Hub's HELP_REFRESH_PLAN).
    assert btn.size().width() == 27
    assert btn.size().height() == 27
    btn.click()
    assert help_window().current == "outputs"


def test_the_top_bars_help_opens_its_topic(reader):
    btn = topbar_help_button("qc_overview")
    assert btn.text() == "Help"
    assert btn.toolTip() == "Getting started and in-app documentation"
    btn.click()
    assert help_window().current == "qc_overview"
    assert "QC" in help_window().windowTitle()


# ==========================================================================
# The pages name what the windows show (the Lab Hub's HR-track, 2026-12-20)
# ==========================================================================

_ROOT = Path(__file__).resolve().parents[1]
_CONTENT = _ROOT / "pytrackinganalysis" / "help" / "content"


def _page(name: str) -> str:
    """A help page with its line breaks folded, as a reader sees the words."""
    return " ".join((_CONTENT / name).read_text(encoding="utf-8").split())


def test_the_output_area_is_described_by_the_docks_own_buttons():
    from pytrackinganalysis.ui import DOCK_LABELS

    page = _page("hub_workflow.md")
    assert "**Clear plots**" not in page
    for label in (DOCK_LABELS.clear_tabs, DOCK_LABELS.clear_output,
                  DOCK_LABELS.clear_errors):
        assert f"**{label}**" in page, label


def test_the_qc_help_names_the_viewers_tracker_tabs():
    from pytrackinganalysis.apps import qc_viewer

    page = _page("qc_overview.md")
    for tab in (qc_viewer._TAB_XY, qc_viewer._TAB_DISTANCE,
                qc_viewer._TAB_XY_TIME, qc_viewer._TAB_QUALITY,
                qc_viewer._TAB_FLY):
        assert f"**{tab}**" in page, tab


def test_the_batch_help_quotes_the_default_script_as_the_picker_shows_it():
    source = (_ROOT / "pytrackinganalysis" / "apps" / "hub.py").read_text(
        encoding="utf-8")
    label = "Each project's own 'batch' script (default)"
    assert f'"{label}"' in source
    page = _page("batch_run.md")
    assert f"**{label}**" in page
    assert "**Each project's own script (default)**" not in page


def test_loose_files_are_filed_into_data_extra_files_on_every_page():
    from pytrackinganalysis import layout

    for path in sorted(_CONTENT.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        assert f"`{layout.EXTRA_DIRNAME}/`" not in text, (
            f"{path.name} names a bare `{layout.EXTRA_DIRNAME}/`; filing puts "
            f"them in `data/{layout.EXTRA_DIRNAME}/`")


def test_the_pages_say_run_qc_writes_the_qc_plots():
    """The Hub's Run QC runs the whole QC suite since the Lab Hub's
    APP_FAULTS_PLAN (decision 3): the data-quality table and the QC plots,
    as a load that runs QC and Run Analysis do. Before, it wrote the table
    alone, and these pages said so."""
    for name in ("hub_workflow.md", "qc_overview.md"):
        page = _page(name)
        assert "not by **Run QC**" not in page, name
        assert "and the QC plots" in page, name


def test_the_scripts_guide_matches_regions_by_name():
    guide = " ".join((_ROOT / "doc" / "scripts_guide.md").read_text(
        encoding="utf-8").split())
    assert "prefix matching" not in guide
    assert "parameters not in the action's schema are ignored" not in guide
    assert "Filters permanently modify" not in guide
