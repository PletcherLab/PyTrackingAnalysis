"""pyTrack's Output log: proportional prose, monospace kept for tabular lines, numbers
shortened on screen. That is pyTrack's choice for the shared shell
(``log_font="proportional"`` in ``pytrackinganalysis/ui/__init__.py``); the rendering itself
is pyLabKit's ``labkit.ui.textformat``, tested in ``../pyLabKit/tests/test_textformat.py``."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from labkit.ui import textformat as tf

from test_project import qapp  # noqa: F401  (fixture reuse)


# ---- log lines -------------------------------------------------------------

def test_log_line_prose_is_proportional_with_muted_prefix():
    html = tf.log_line_to_html("[Rep1] running 'QC' (from project)…")
    assert tf.MONO_FAMILY not in html
    assert "[Rep1]" in html and tf._MUTED in html


def test_log_line_tabular_and_traceback_are_monospace():
    assert tf.MONO_FAMILY in tf.log_line_to_html("T_0    0.98    0.01")
    assert tf.MONO_FAMILY in tf.log_line_to_html('  File "x.py", line 3')


def test_output_log_uses_mono_only_for_tabular_lines(qapp):  # noqa: F811
    from labkit.ui.widgets import OutputLog

    log = OutputLog()
    emitted: list[str] = []
    log.line_appended.connect(emitted.append)
    log.append_line("Project: /tmp/somewhere")
    log.append_line("T_0    0.987654    0.000123")
    html = log.document().toHtml()
    assert "JetBrains Mono" in html          # the tabular line
    assert "0.9877" in html and "0.987654" not in html
    # The signal still carries the raw line for tests and mirrors.
    assert emitted == ["Project: /tmp/somewhere",
                       "T_0    0.987654    0.000123"]


def test_output_log_keeps_blank_lines(qapp):  # noqa: F811
    from labkit.ui.widgets import OutputLog

    log = OutputLog()
    log.append_stream("a\n\nb\n")
    assert log.toPlainText() == "a\n\nb"


def test_output_log_formats_each_line_of_a_chunk_on_its_own(qapp):  # noqa: F811
    """Per-line classification survives chunking: the tabular row gets the
    monospace span, the prose line does not."""
    from labkit.ui.widgets import OutputLog

    log = OutputLog()
    log.append_stream("Project: /tmp/somewhere\nT_0    0.987654    0.000123\n")
    html = log.document().toHtml()
    assert "JetBrains Mono" in html
    assert "0.9877" in html and "0.987654" not in html


