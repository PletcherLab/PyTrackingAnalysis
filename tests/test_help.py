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
