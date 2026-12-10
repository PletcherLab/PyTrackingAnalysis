"""``pytrackinganalysis/handover.py`` is pyflic's module, copied whole.

pyflic is the origin. The copy may differ from it in one way only: the note above
its docstring. These tests hold the copy to that without pyflic being installed: the
text is pinned by the digest of the origin file. Its behaviour is tested by
``test_handover.py``.

When the origin changes, copy the file again, then update its note and
``ORIGIN_SHA256`` below.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from pytrackinganalysis import handover

#: The SHA-256 of ``pyflic/handover.py`` at pyflic's commit e4921bc (copied on
#: 2026-11-27, before that commit, which holds the same text).
ORIGIN_SHA256 = "4f3811bfa2394fbd3c873e63784f65ebefd8959627e7e925f617000e7d317625"


def _note_and_body() -> tuple[str, str]:
    """The note above the module docstring, and everything from the docstring on."""
    source = Path(handover.__file__).read_text(encoding="utf-8")
    note, quotes, rest = source.partition('"""')
    return note, quotes + rest


def test_the_note_names_the_origin():
    note, _body = _note_and_body()
    assert note.strip(), "the copy must say where it came from, above its docstring"
    assert all(line.startswith("#") for line in note.splitlines() if line.strip())
    assert "pyflic/handover.py" in note


def test_the_copy_is_the_origin_apart_from_its_note():
    """Edit pyflic first, then copy: a change made only here fails this."""
    _note, body = _note_and_body()
    assert hashlib.sha256(body.encode("utf-8")).hexdigest() == ORIGIN_SHA256
