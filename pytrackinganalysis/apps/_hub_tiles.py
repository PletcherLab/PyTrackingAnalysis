"""The Analysis Hub's tile strip, at pyTrack's own sizes (ADR-0007, ADR-0012).

The strip's widgets are pyLabKit's (:mod:`labkit.ui.tiles`): the tiles, the
right-hand readout, the panels that drop down under a tile, and the click-away
filter. The Hub gives every title, summary and icon, and implements
``_handle_click_away(receiver, event)``. What stays here is pyTrack's geometry:

* the three container tiles (Batch · Project · Experiment) are 1.75x a regular
  tile, reduced by a quarter (user feedback 2026-08-29), so the status readout
  keeps most of the strip; their summary cap scales with them;
* the experiment-level sub-strip's tiles are title-only chips at the regular
  tile's margins and title font, 96 to 150 px wide.
"""

from __future__ import annotations

from labkit.ui import tiles as _tiles

from .. import ui as _pytrack_ui  # noqa: F401 - pyTrack's choices for the kit

__all__ = ["StatusTile"]


class StatusTile(_tiles.StatusTile):
    """A strip tile at pyTrack's sizes (see the module's docstring)."""

    #: The container tiles' width relative to a regular tile (ADR-0012).
    WIDE_SCALE = 1.75 * 0.75
    #: A wide tile's summary cap: the regular cap at the same scale.
    WIDE_LINE_CHARS = round(_tiles.StatusTile._MAX_LINE_CHARS * WIDE_SCALE)
    #: Title-only tiles: a narrower width range, the regular margins and title font.
    COMPACT_MIN_WIDTH = 96
    COMPACT_MAX_WIDTH = 150
    COMPACT_MARGINS = _tiles.StatusTile.MARGINS
    COMPACT_TITLE_FONT = _tiles.StatusTile.TITLE_FONT
