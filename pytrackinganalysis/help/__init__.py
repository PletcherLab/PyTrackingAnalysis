"""In-app help: pyTrack's pages, their contents, and its words for pyLabKit's reader.

The pages are the Markdown files in ``content/``; the contents, in reading order, are
:data:`~.topics.TOPICS`. The reader, the ``?`` buttons and the top bar's Help come from
:mod:`labkit.help`, which this package configures with pyTrack's manual on import, as
every window imports it.

Isolated from analysis code: apps import only this package.
"""

from __future__ import annotations

from labkit import help as _labhelp
from labkit.help import Contents, HelpLabels, Manual, help_text_button, open_help
from labkit.help import button as _button

from .topics import TOPICS, HelpTopic, get_topic, topic_ids

#: Every word pyTrack's help reader shows.
LABELS = HelpLabels(
    window_title="{app} — Help",
    window_title_topic="Help — {title}",
    back="Back",
    forward="Forward",
    search_placeholder="Search help…",
    no_matches="No matches for “{query}”",
    previous="‹ {title}",
    next="{title} ›",
    no_neighbour="—",
    missing_page=(
        "# {title}\n\n"
        "This help page is missing from this copy of {app}. "
        "Pick another topic on the left, or search."
    ),
    button_tooltip="Help: {title}",
    contents_tip="",
)

#: pyTrack's manual: one chapter, "Topics", in the order of :data:`TOPICS`.
MANUAL = Manual.from_package(
    "pytrackinganalysis.help",
    "content",
    contents=Contents.from_topics(TOPICS, chapter="Topics"),
    labels=LABELS,
    default_size=(860, 600),
)

_labhelp.configure(MANUAL)

#: The tooltip of the top bar's Help.
TOPBAR_HELP_TIP = "Getting started and in-app documentation"


class HelpButton(_button.HelpButton):
    """The ``?`` beside a card, a tab or a form: pyLabKit's, at pyTrack's 18 px."""

    def __init__(self, ref: str, parent=None, *, tooltip: str | None = None) -> None:
        super().__init__(ref, parent, tooltip=tooltip, size=18)


def topbar_help_button(topic_id: str = "getting_started", parent=None):
    """The top bar's Help, opening the reader at *topic_id*."""
    return help_text_button("Help", topic_id, tooltip=TOPBAR_HELP_TIP, parent=parent)


__all__ = [
    "LABELS",
    "MANUAL",
    "TOPBAR_HELP_TIP",
    "TOPICS",
    "HelpButton",
    "HelpTopic",
    "get_topic",
    "open_help",
    "topbar_help_button",
    "topic_ids",
]
