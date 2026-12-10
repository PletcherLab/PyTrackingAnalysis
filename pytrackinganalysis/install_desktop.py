"""Install freedesktop launcher entries + icons for the PyTrackingAnalysis apps.

On Linux (especially Wayland/GNOME) the taskbar icon comes from a matching
``.desktop`` file rather than the Qt window icon, so without this step the
apps show a generic placeholder. Run once per environment:

    pytrack-install-desktop

Writes the badge PNGs to ``$XDG_DATA_HOME/icons/hicolor`` and one ``.desktop``
entry per app to ``$XDG_DATA_HOME/applications`` (``XDG_DATA_HOME`` defaults to
``~/.local/share``). Re-run after moving the project or recreating the
virtualenv (the entries embed absolute paths). The writing is pyLabKit's
(:mod:`labkit.install_desktop`); the entries are pyTrack's.
"""

from __future__ import annotations

from labkit.install_desktop import DesktopEntry, install

from . import APP_NAME

#: One launcher per program pyTrack installs.
ENTRIES = [
    DesktopEntry("pytrack-hub", f"{APP_NAME} Hub",
                 "Load experiments, run analyses, view plots"),
    DesktopEntry("pytrack-config", f"{APP_NAME} Config Editor",
                 "Edit tracking_config.yaml and saved script recipes"),
    DesktopEntry("pytrack-qc", f"{APP_NAME} QC Viewer",
                 "Per-tracker data-quality tables and plots"),
    DesktopEntry("pytrack-plots", f"{APP_NAME} Plot Editor",
                 "Style and export publication figures"),
]

#: The icon's file name and every entry's ``Icon=``: the package's name.
ICON_NAME = "pytrackinganalysis"


def main() -> int:
    """``pytrack-install-desktop``."""
    return install(ENTRIES, icon_name=ICON_NAME)


if __name__ == "__main__":
    raise SystemExit(main())
