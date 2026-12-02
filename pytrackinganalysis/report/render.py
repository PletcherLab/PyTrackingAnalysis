"""Backend dispatcher for rendering a :class:`~pytrackinganalysis.report.model.Report`.

The analysis core calls :func:`render` and names a backend by string; it never
imports a rendering library directly. Add a new engine by writing a module with
a ``render(report, path)`` function and registering it in ``_BACKENDS``.
"""

from __future__ import annotations

from pathlib import Path

from . import model as m

# name -> "module:function" (imported lazily so an unused backend's heavy
# dependency is never imported).
_BACKENDS = {
    "reportlab": "pytrackinganalysis.report.backends.reportlab_backend:render",
    "markdown": "pytrackinganalysis.report.backends.markdown_backend:render",
    # Future engines slot in here over the same document model, e.g.:
    #   "latex":    "pytrackinganalysis.report.backends.latex_backend:render",
}


def available_backends() -> list[str]:
    """Names of the registered rendering backends."""
    return sorted(_BACKENDS)


def render(report: m.Report, path: str, backend: str = "reportlab") -> str:
    """Render *report* to *path* using the named *backend*; returns *path*."""
    import importlib

    try:
        target = _BACKENDS[backend]
    except KeyError:
        raise ValueError(
            f"Unknown report backend {backend!r}. "
            f"Available: {', '.join(available_backends())}"
        ) from None
    module_name, func_name = target.split(":")
    module = importlib.import_module(module_name)
    return getattr(module, func_name)(report, path)


def render_with_markdown(report: m.Report, pdf_path: str, backend: str = "reportlab") -> str:
    """Write the PDF and a Markdown copy of the same *report* beside it.

    The Markdown is ``<stem>.md`` next to ``<stem>.pdf``, with its figures in
    ``<stem>_figures/`` beside it, so the two cannot drift. If the PDF fails the
    Markdown is still written, the failure is printed as a plain line, and the
    Markdown path is returned; otherwise the PDF path is returned.
    """
    md_path = str(Path(pdf_path).with_suffix(".md"))
    pdf_error = None
    try:
        render(report, pdf_path, backend=backend)
    except Exception as err:  # noqa: BLE001 - the Markdown must still be written
        pdf_error = err
    render(report, md_path, backend="markdown")
    if pdf_error is not None:
        print(f"PDF report failed ({pdf_error}); wrote the Markdown report only.")
        print(f"Saved: {md_path}")
        return md_path
    print(f"Saved: {pdf_path}")
    print(f"Saved: {md_path}")
    return pdf_path
