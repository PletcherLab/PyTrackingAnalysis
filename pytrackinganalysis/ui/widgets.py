"""Reusable themed widgets shared across the PyTrackingAnalysis Qt apps.

Vendored from pyflic's ``base/ui/widgets.py`` with ``Pyflic*`` objectNames
renamed to ``Ptrack*`` so the vendored QSS rules are namespaced.

* :class:`SidebarNav`  — vertical navigation rail with category-tinted items
* :class:`TopBar`      — app title + arbitrary right-aligned controls
* :class:`Card`        — rounded panel with title, optional subtitle, and a body layout
* :class:`ActionButton`— QPushButton with category-coloured left border + icon
* :class:`PlotDock`    — tabbed interactive plot dock (matplotlib + nav toolbar)
* :class:`OutputLog`   — monospaced log panel that grows scrollback
"""

from __future__ import annotations

from typing import Any

from PyQt6.QtCore import QSize, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QIcon, QPalette, QPixmap, QTextCursor
from PyQt6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QTabWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .icons import icon
from .theme import Category, category_color, resolved_mode


# ---------------------------------------------------------------------------
# Sidebar navigation rail
# ---------------------------------------------------------------------------

class SidebarNav(QWidget):
    """Vertical navigation rail.

    Items emit :pyattr:`itemSelected` with the item's *key*.  Use
    :meth:`add_item` to register entries; the first added item is selected
    by default.
    """

    itemSelected = pyqtSignal(str)

    def __init__(self, parent: QWidget | None = None, *, width: int = 180) -> None:
        super().__init__(parent)
        self.setObjectName("PtrackSidebar")
        self.setFixedWidth(width)
        self.setAutoFillBackground(True)
        pal = self.palette()
        bg = pal.color(QPalette.ColorRole.Window).darker(105) \
            if resolved_mode() == "light" \
            else pal.color(QPalette.ColorRole.Window).lighter(110)
        pal.setColor(QPalette.ColorRole.Window, bg)
        self.setPalette(pal)

        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(8, 12, 8, 12)
        self._lay.setSpacing(2)
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._buttons: dict[str, QPushButton] = {}

    def add_item(
        self,
        key: str,
        label: str,
        icon_name: str,
        *,
        category: Category | None = None,
        tooltip: str | None = None,
    ) -> QPushButton:
        btn = QPushButton(label, self)
        btn.setObjectName("PtrackSidebarItem")
        btn.setCheckable(True)
        btn.setIcon(icon(icon_name, category=category))
        btn.setIconSize(QSize(16, 16))
        if tooltip:
            btn.setToolTip(tooltip)
        btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        btn.clicked.connect(lambda _checked, k=key: self.itemSelected.emit(k))
        self._lay.addWidget(btn)
        self._group.addButton(btn)
        self._buttons[key] = btn
        if len(self._buttons) == 1:
            btn.setChecked(True)
        return btn

    def add_action(
        self,
        label: str,
        icon_name: str,
        *,
        category: Category | None = None,
        tooltip: str | None = None,
    ) -> QPushButton:
        """Add a plain action button to the rail (not a checkable nav anchor).

        Unlike :meth:`add_item`, this is not part of the exclusive selection
        group and does not scroll to a card — the caller connects ``clicked`` to
        whatever it should do. Useful for a rail entry that acts like a button.
        """
        btn = QPushButton(label, self)
        btn.setObjectName("PtrackSidebarItem")
        btn.setIcon(icon(icon_name, category=category))
        btn.setIconSize(QSize(16, 16))
        if tooltip:
            btn.setToolTip(tooltip)
        btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._lay.addWidget(btn)
        return btn

    def add_separator(self) -> None:
        line = QFrame(self)
        line.setFrameShape(QFrame.Shape.HLine)
        line.setFrameShadow(QFrame.Shadow.Sunken)
        self._lay.addWidget(line)

    def add_stretch(self) -> None:
        self._lay.addStretch(1)

    def select(self, key: str) -> None:
        btn = self._buttons.get(key)
        if btn is not None:
            btn.setChecked(True)
            self.itemSelected.emit(key)


# ---------------------------------------------------------------------------
# Top bar
# ---------------------------------------------------------------------------

class TopBar(QFrame):
    """Slim top bar with an app title on the left and slots on the right."""

    def __init__(self, title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("PtrackTopBar")
        self.setFixedHeight(56)
        self.setFrameShape(QFrame.Shape.NoFrame)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 6, 12, 6)
        lay.setSpacing(10)

        self._title = QLabel(title, self)
        self._title.setObjectName("PtrackAppTitle")
        lay.addWidget(self._title)

        lay.addStretch(1)

        self._right_lay = QHBoxLayout()
        self._right_lay.setContentsMargins(0, 0, 0, 0)
        self._right_lay.setSpacing(8)
        right_host = QWidget(self)
        right_host.setLayout(self._right_lay)
        lay.addWidget(right_host)

    def add_right(self, widget: QWidget) -> None:
        self._right_lay.addWidget(widget)

    def set_title(self, title: str) -> None:
        self._title.setText(title)


# ---------------------------------------------------------------------------
# Card
# ---------------------------------------------------------------------------

class Card(QFrame):
    """Rounded panel with a category-tinted left border + title row."""

    def __init__(
        self,
        title: str,
        category: Category = Category.NEUTRAL,
        subtitle: str | None = None,
        icon_name: str | None = None,
        parent: QWidget | None = None,
        *,
        tinted_title: bool = False,
    ) -> None:
        """*tinted_title* paints the title text in the category color (as
        the Hub's tiles paint theirs) instead of the theme's text color, so
        a card can match the tile it opens under."""
        super().__init__(parent)
        self.setObjectName("PtrackCard")
        self.setFrameShape(QFrame.Shape.NoFrame)
        self._category = category
        self._tinted_title = tinted_title

        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 12, 14, 12)
        outer.setSpacing(8)

        title_row = QHBoxLayout()
        title_row.setSpacing(8)

        self._icon = icon(icon_name, category=category) if icon_name else None
        self._icon_lbl: QLabel | None = None
        if self._icon is not None:
            self._icon_lbl = QLabel(self)
            title_row.addWidget(self._icon_lbl)

        self._title_lbl = QLabel(title, self)
        self._title_lbl.setObjectName("PtrackCardTitle")
        title_row.addWidget(self._title_lbl, 1)
        self._title_row = title_row

        outer.addLayout(title_row)

        self._subtitle_lbl: QLabel | None = None
        if subtitle:
            sub = QLabel(subtitle, self)
            sub.setObjectName("PtrackCardSubtitle")
            sub.setWordWrap(True)
            outer.addWidget(sub)
            self._subtitle_lbl = sub

        self._body = QVBoxLayout()
        self._body.setSpacing(8)
        outer.addLayout(self._body)

        self._dimmed = False
        self.setAutoFillBackground(True)
        self.restyle()

    def set_dimmed(self, dimmed: bool) -> None:
        """Grey the card's surface to show its actions have no subject yet.

        Dimming is presentation only — the card stays live so the control
        that fixes the missing state (a Reload, a checkbox) keeps working;
        the actions themselves are gated with ``setEnabled`` as before.
        """
        if dimmed != self._dimmed:
            self._dimmed = dimmed
            self.restyle()

    def is_dimmed(self) -> bool:
        return self._dimmed

    def restyle(self) -> None:
        """Repaint the card for the CURRENT theme and dim state.

        The colors come from ``surface_colors`` rather than palette roles,
        which qdarktheme leaves at the platform's light values, and are
        applied as this widget's own stylesheet — the app stylesheet's
        ``QFrame#PtrackCard`` background rule wins over a palette color.

        Every visible piece is repainted rather than fading the whole card
        with a ``QGraphicsOpacityEffect``: an effect composites the card over
        whatever is behind it, and behind it is a scroll viewport still
        painting the platform's LIGHT base, so on the dark theme the "dim"
        came out brighter than the live card.
        """
        from .theme import surface_colors

        c = surface_colors()
        base = QColor(c["base"])
        if self._dimmed:
            ## Away from the live surface in the direction the theme reads as
            ## recessed, and far enough to survive a glance: on the dark
            ## theme a few points of lightness is invisible.
            bg = base.darker(112) if resolved_mode() == "light" else base.darker(150)
            accent = text = c["muted"]
            border = f"1px solid {c['border']}"
        else:
            bg, accent, text = base, category_color(self._category), c["text"]
            border = "none"
        self.setStyleSheet(
            f"QFrame#PtrackCard {{ border-radius: 10px; "
            f"background: {bg.name()}; border: {border}; }}"
        )
        title = accent if self._tinted_title else text
        self._title_lbl.setStyleSheet(
            f"QLabel#PtrackCardTitle {{"
            f"  border-left: 4px solid {accent};"
            f"  padding-left: 8px;"
            f"  color: {title};"
            f"}}"
        )
        if self._subtitle_lbl is not None:
            self._subtitle_lbl.setStyleSheet(
                f"QLabel#PtrackCardSubtitle {{ color: {c['muted']}; }}"
            )
        if self._icon_lbl is not None and self._icon is not None:
            ## Qt's own greyed rendering — the category tint at full strength
            ## was the loudest thing left on a dimmed card.
            mode = QIcon.Mode.Disabled if self._dimmed else QIcon.Mode.Normal
            self._icon_lbl.setPixmap(self._icon.pixmap(QSize(20, 20), mode))

    def body_layout(self) -> QVBoxLayout:
        return self._body

    def add_body(self, widget_or_layout: QWidget | Any) -> None:
        if isinstance(widget_or_layout, QWidget):
            self._body.addWidget(widget_or_layout)
        else:
            self._body.addLayout(widget_or_layout)

    def set_title(self, title: str) -> None:
        self._title_lbl.setText(title)

    def add_title_widget(self, widget: QWidget) -> None:
        """Add a widget to the title row (e.g. a contextual help button)."""
        self._title_row.addWidget(widget)

    def add_section_label(self, text: str) -> None:
        lbl = QLabel(text, self)
        lbl.setObjectName("PtrackSectionDivider")
        self._body.addWidget(lbl)


# ---------------------------------------------------------------------------
# Action button
# ---------------------------------------------------------------------------

class ActionButton(QPushButton):
    """QPushButton with a category-coloured left accent and themed icon."""

    def __init__(
        self,
        text: str,
        category: Category = Category.NEUTRAL,
        icon_name: str | None = None,
        *,
        primary: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(text, parent)
        self._category = category
        if not self.toolTip():
            self.setToolTip(text)
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        if icon_name is not None:
            self.setIcon(icon(icon_name, category=category))
            self.setIconSize(QSize(16, 16))
        col = category_color(category)
        weight = "600" if primary else "500"
        bg = "palette(highlight)" if primary else "palette(button)"
        fg = "palette(highlighted-text)" if primary else "palette(button-text)"
        self.setStyleSheet(
            f"QPushButton {{"
            f"  border-left: 3px solid {col};"
            f"  border-radius: 6px;"
            f"  padding: 6px 12px;"
            f"  font-weight: {weight};"
            f"  background: {bg};"
            f"  color: {fg};"
            f"}}"
            f"QPushButton:hover {{ background: {col}; color: white; }}"
            f"QPushButton:disabled {{ color: palette(mid); border-left-color: palette(mid); background: palette(window); }}"
        )


# ---------------------------------------------------------------------------
# Output log
# ---------------------------------------------------------------------------

class OutputLog(QPlainTextEdit):
    """Read-only log panel with a capped scrollback.

    Lines render as rich text — proportional prose with muted ``[prefix]``
    tags, accents for failures/warnings, and the monospace font only when a
    line's spacing is tabular (see :mod:`..ui.textformat`)."""

    line_appended = pyqtSignal(str)

    def __init__(self, parent: QWidget | None = None, *, max_lines: int = 5000) -> None:
        super().__init__(parent)
        self.setObjectName("PtrackLog")
        self.setReadOnly(True)
        self.setMaximumBlockCount(max_lines)
        #: Text written without a closing newline, waiting for the rest of
        #: its line. It is displayed immediately (as its own block) and that
        #: block is rewritten when the remainder arrives.
        self._pending = ""
        self._pending_shown = False

    def append_line(self, text: str) -> None:
        """Append *text* as one or more COMPLETE lines.

        For callers that hand over a finished message — most of the app.
        A trailing newline is optional and never treated as "more to come",
        so two consecutive messages cannot run together. Embedded newlines
        still split into separate blocks: ``appendHtml`` renders its argument
        as a single HTML fragment, where a newline is mere whitespace, which
        is what ran whole tables together on one line.
        """
        if not text:
            return
        self._flush_pending()
        lines = text.split("\n")
        if lines and lines[-1] == "":
            lines.pop()          # a trailing newline closes, it does not add
        for line in lines:
            self._append_one(line)
        self._after_append(text)

    def append_stream(self, chunk: str) -> None:
        """Append a raw chunk from a redirected ``stdout``.

        Unlike :meth:`append_line` a chunk has no line discipline: ``print``
        writes its text and its terminator separately, so one call can carry
        several lines, a bare newline, or the front half of a line. The
        trailing fragment is shown immediately and rewritten in place when
        the rest of it arrives, so nothing appears twice.
        """
        if not chunk:
            return
        lines = (self._pending + chunk).split("\n")
        self._pending = lines.pop()
        if self._pending_shown:
            self._drop_last_block()
            self._pending_shown = False
        for line in lines:
            self._append_one(line)
        if self._pending:
            self._append_one(self._pending)
            self._pending_shown = True
        self._after_append(chunk)

    def clear_log(self) -> None:
        """Erase the scrollback, including any partially-streamed line."""
        self.clear()
        self._flush_pending()

    def _flush_pending(self) -> None:
        """Close off a partial streamed line so a complete message from
        somewhere else cannot be glued onto its end."""
        self._pending = ""
        self._pending_shown = False

    def _after_append(self, text: str) -> None:
        self.moveCursor(QTextCursor.MoveOperation.End)
        self.ensureCursorVisible()
        self.line_appended.emit(text)

    def _append_one(self, line: str) -> None:
        from .textformat import log_line_to_html

        stripped = line.rstrip()
        if stripped:
            self.appendHtml(log_line_to_html(stripped))
        else:
            self.appendPlainText("")

    def _drop_last_block(self) -> None:
        """Remove the block holding the partial line, so the completed line
        replaces it rather than appearing twice."""
        cursor = self.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.select(QTextCursor.SelectionType.BlockUnderCursor)
        cursor.removeSelectedText()


# ---------------------------------------------------------------------------
# Plot dock
# ---------------------------------------------------------------------------

def _close_figure(figure: Any) -> None:
    """Unregister *figure* from pyplot, ignoring anything that goes wrong."""
    try:
        import matplotlib.pyplot as _plt

        _plt.close(figure)
    except Exception:  # noqa: BLE001
        pass


def _close_figure_when_destroyed(widget: QWidget, figure: Any) -> None:
    """Close *figure* once *widget*'s C++ object goes away.

    ``destroyed`` fires after ``deleteLater`` has run, which is exactly when
    the embedded canvas stops needing the figure. The slot touches no Qt
    state, so it is safe at that point in the object's life.
    """
    # Bind both the figure and the helper as default arguments: the signal can
    # fire from the garbage collector or at interpreter shutdown, when free
    # variables and module globals are no longer reachable, and an exception
    # raised inside a Qt slot takes the process down.
    widget.destroyed.connect(
        lambda *_args, fig=figure, close=_close_figure: close(fig)
    )


class PlotDock(QTabWidget):
    """Tabbed dock for matplotlib figures.

    The first tab is always *Output* (the supplied :class:`OutputLog`); an
    optional second permanent *Errors* tab (``error_log``) collects warnings
    and errors so they aren't lost in the normal output. Subsequent tabs are
    added by :meth:`add_figure` and are individually closable.
    """

    def __init__(
        self,
        output_log: OutputLog,
        error_log: OutputLog | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setTabsClosable(True)
        self.setMovable(True)
        self.setDocumentMode(True)
        self.tabCloseRequested.connect(self._on_close)

        no_btn = self.tabBar().ButtonPosition.RightSide
        self._output_log = output_log
        self._error_log = error_log
        self._unseen_issues = 0
        self.addTab(output_log, icon("info"), "Output")
        self.tabBar().setTabButton(0, no_btn, None)
        if error_log is not None:
            idx = self.addTab(error_log, icon("warning"), "Errors")
            self.tabBar().setTabButton(idx, no_btn, None)
            # Badge the Errors tab when lines arrive while it isn't visible.
            error_log.line_appended.connect(self._on_issue_logged)
            self.currentChanged.connect(self._on_tab_changed)

        self.setCornerWidget(self._build_clear_bar(), Qt.Corner.TopRightCorner)

    def _build_clear_bar(self) -> QWidget:
        """Row of clear buttons shown in the dock's top-right corner.

        One per thing that accumulates: the analysis tabs, the Output log,
        and (when present) the Errors log.
        """
        buttons: list[tuple[str, str, Any]] = [
            (
                "Clear Analysis Tabs",
                "Close all analysis tabs and show the Output tab.",
                self.clear_figures,
            ),
            ("Clear Output", "Erase the contents of the Output tab.", self.clear_output),
        ]
        if self._error_log is not None:
            buttons.append(
                ("Clear Errors", "Erase the contents of the Errors tab.", self.clear_errors)
            )

        bar = QWidget(self)
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(0, 0, 4, 0)
        lay.setSpacing(2)
        for text, tip, slot in buttons:
            btn = QToolButton(bar)
            btn.setText(text)
            btn.setIcon(icon("clear"))
            btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            btn.setAutoRaise(True)
            btn.setToolTip(tip)
            btn.clicked.connect(slot)
            lay.addWidget(btn)
        self._corner_layout = lay
        return bar

    def add_corner_widget(self, widget: QWidget) -> None:
        """Append *widget* to the corner row, after the clear buttons.

        The Hub puts its help button and its theme toggle here. The dock
        knows nothing about either — it only gives them a place, added the
        way the clear buttons are, so the widget's own size policy says
        whether it fills the row's height.
        """
        self._corner_layout.addWidget(widget)

    def _on_issue_logged(self, _text: str) -> None:
        idx = self.indexOf(self._error_log)
        if idx < 0 or self.currentWidget() is self._error_log:
            return
        self._unseen_issues += 1
        self.setTabText(idx, f"Errors ({self._unseen_issues})")

    def _on_tab_changed(self, _idx: int) -> None:
        if self.currentWidget() is self._error_log:
            self._unseen_issues = 0
            self.setTabText(self.indexOf(self._error_log), "Errors")

    def clear_figures(self) -> None:
        """Close every figure tab (everything but Output/Errors), show Output."""
        fixed = (self._output_log, self._error_log)
        for idx in range(self.count() - 1, -1, -1):
            w = self.widget(idx)
            if w in fixed:
                continue
            self.removeTab(idx)
            if w is not None:
                w.deleteLater()
        self.setCurrentWidget(self._output_log)

    def clear_output(self) -> None:
        """Erase everything in the Output log."""
        self._output_log.clear_log()

    def clear_errors(self) -> None:
        """Erase everything in the Errors log and drop its unseen badge."""
        if self._error_log is None:
            return
        self._error_log.clear_log()
        self._unseen_issues = 0
        idx = self.indexOf(self._error_log)
        if idx >= 0:
            self.setTabText(idx, "Errors")

    def _on_close(self, idx: int) -> None:
        if self.widget(idx) in (self._output_log, self._error_log):
            return
        w = self.widget(idx)
        self.removeTab(idx)
        if w is not None:
            w.deleteLater()

    def add_figure(
        self,
        title: str,
        figure: Any,
        *,
        interactive: bool = False,
        replace_existing: bool = False,
    ) -> None:
        """Embed *figure* (a matplotlib ``Figure``) as a tab.

        ``interactive=True`` uses matplotlib's native Qt canvas + navigation
        toolbar; ``interactive=False`` (default) renders the figure to a PNG
        and shows it inside :class:`ZoomableImageView` so the user can pan,
        wheel-zoom, and use the +/−/Fit buttons just like the saved-artifact
        tabs in the QC viewer.

        ``replace_existing=True`` reuses the tab that already carries *title*
        instead of opening another one — for views that re-render the same
        panel as the user clicks around, so tabs don't pile up unboundedly.
        """
        if not hasattr(figure, "savefig") and hasattr(figure, "draw"):
            figure = figure.draw()

        if interactive:
            host = QWidget(self)
            lay = QVBoxLayout(host)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setSpacing(0)
            from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT

            canvas = FigureCanvasQTAgg(figure)
            toolbar = NavigationToolbar2QT(canvas, host)
            lay.addWidget(toolbar)
            lay.addWidget(canvas, 1)
            try:
                import mplcursors

                cursor = mplcursors.cursor(figure, hover=True)
                host._mpl_cursor = cursor  # type: ignore[attr-defined]
            except Exception:  # noqa: BLE001
                pass
            # The tab owns the figure from here on. Without this, an
            # interactive figure stayed registered with pyplot forever —
            # closing the tab (or "Clear Analysis Tabs") freed the widget but left the
            # full RGBA buffer and the source dataframes alive.
            _close_figure_when_destroyed(host, figure)
            widget: QWidget = host
        else:
            import io as _io

            from .zoom import ZoomableImageView

            buf = _io.BytesIO()
            try:
                figure.savefig(buf, format="png", dpi=150, bbox_inches="tight")
            finally:
                # Also close on a savefig failure, which used to leak the figure.
                _close_figure(figure)
            buf.seek(0)
            pix = QPixmap()
            pix.loadFromData(buf.getvalue())
            widget = ZoomableImageView(pix)

        self.add_widget(title, widget, replace_existing=replace_existing)

    def add_widget(
        self,
        title: str,
        widget: QWidget,
        tab_icon: Any = None,
        *,
        replace_existing: bool = False,
    ) -> int:
        """Add *widget* as a tab titled *title* and make it current.

        ``replace_existing=True`` reuses the tab that already carries *title*
        (deleting the widget it held) instead of opening a second one, so
        re-rendering the same panel doesn't grow the tab bar without bound.
        Returns the tab index.
        """
        if tab_icon is None:
            tab_icon = icon("plots", category=Category.PLOTS)
        if replace_existing:
            for existing in range(self.count()):
                if self.tabText(existing) != title:
                    continue
                old = self.widget(existing)
                if old in (self._output_log, self._error_log):
                    break
                self.removeTab(existing)
                if old is not None:
                    old.deleteLater()
                idx = self.insertTab(existing, widget, tab_icon, title)
                self.setCurrentIndex(idx)
                return idx

        idx = self.addTab(widget, tab_icon, title)
        self.setCurrentIndex(idx)
        return idx
