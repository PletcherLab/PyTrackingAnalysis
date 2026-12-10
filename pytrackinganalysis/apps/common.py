"""pyTrack's words for an uncaught exception, which pyLabKit's hook shows.

The background-task worker, the output routing and figure capture are pyLabKit's
(:mod:`labkit.worker`), and so is the exception hook
(:func:`labkit.ui.excepthook.install_excepthook`). Every window's ``main()``
installs the hook, so an error escaping a slot is shown and the window carries on,
where PyQt6 would abort the process:

* the Hub and the QC Viewer log it to their Output and Errors tabs (``_log_issue``),
  under :data:`ERROR_HEADING`;
* the Config Editor and the Plot Editor, which have no log, put one line on their
  status bar (:func:`status_bar` and :func:`status_bar_message`).

The traceback goes to the terminal as well, in every window.
"""

from __future__ import annotations

from collections.abc import Callable

__all__ = ["ERROR_HEADING", "STATUS_BAR_MS", "status_bar", "status_bar_message"]

#: The line above the traceback in a window's log.
ERROR_HEADING = "Unexpected error — the action was abandoned, and the window carries on:"

#: How long the status-bar line stays, in milliseconds.
STATUS_BAR_MS = 30_000


def status_bar_message(exc_type: type[BaseException], exc: BaseException, _text: str) -> str:
    """The one line an editor's status bar shows for an uncaught exception."""
    return f"Unexpected error: {exc_type.__name__}: {exc} (details on the terminal)"


def status_bar(window) -> Callable[[str], None]:
    """Show a message on *window*'s status bar for :data:`STATUS_BAR_MS`."""
    return lambda message: window.statusBar().showMessage(message, STATUS_BAR_MS)
