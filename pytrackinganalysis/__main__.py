"""Dev shortcut: ``python -m pytrackinganalysis {hub,config,qc} [args...]``.

Mirrors the ``pytrack-hub`` / ``pytrack-config`` / ``pytrack-qc`` console
scripts registered in ``pyproject.toml``; useful when the package is
installed in editable mode without the scripts on PATH.

``python -m pytrackinganalysis version`` prints the installed version, and with
``--json`` the name, the version and the commit checked out in the clone the
package is running from (``pytrackinganalysis.handover``). It opens no window
and imports neither Qt nor the analysis stack.
"""

from __future__ import annotations

import sys


def main() -> int:
    if len(sys.argv) < 2:
        print(
            "usage: python -m pytrackinganalysis {hub,config,qc,plots,version} [args...]",
            file=sys.stderr,
        )
        return 2

    app_name = sys.argv[1]
    if app_name == "version":
        from . import __version__

        if "--json" in sys.argv[2:]:
            import json
            from pathlib import Path

            from .handover import version_answer

            print(json.dumps(version_answer(
                "PyTrackingAnalysis", __version__, Path(__file__).parent)))
        else:
            print(__version__)
        return 0

    # Rewrite argv so the chosen app sees a normal argv[0], argv[1:] passthrough.
    sys.argv = [f"python -m pytrackinganalysis {app_name}", *sys.argv[2:]]

    if app_name == "hub":
        from .apps.hub import main as app_main
    elif app_name == "config":
        from .apps.config_editor import main as app_main
    elif app_name == "qc":
        from .apps.qc_viewer import main as app_main
    elif app_name == "plots":
        from .apps.plot_editor import main as app_main
    else:
        print(f"unknown app: {app_name!r} (expected hub|config|qc|plots|version)", file=sys.stderr)
        return 2

    return int(app_main() or 0)


if __name__ == "__main__":
    raise SystemExit(main())
