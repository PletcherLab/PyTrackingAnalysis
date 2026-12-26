"""The stamp beside every set of results: which pyTrack made it, and from what.

``made_with.json`` is pyLabKit's (:mod:`labkit.project.made_with`): the version and the
commit, the libraries, the settings, the raw files with their SHA-256, and whom the
person took out. LabData reads every ``made_with*.json`` when an analysis is marked done.
This module says which sets of results pyTrack stamps, and what goes in from its side.

``analysis/`` holds several sets, which can be made at different times:

* a whole analysis (**Run Analysis**, **Create report**, a Batch Run) saves all of them
  and writes one stamp, ``made_with.json``. A flat one leaves the windowed
  ``_Stats.txt`` of an earlier run where it is, so its stamp has a name of its own and
  the earlier run's stays, for that file;
* **Summarize** and **Pairwise** save the summaries or the statistics alone, and stamp
  them alone, until the next whole analysis replaces them.

A Project's Combined Analysis has one stamp in the Project's own ``analysis/``.

Nothing here stops a run, and nothing here is ever compared: a newer pyTrack does not by
itself make a result old.
"""

from __future__ import annotations

import datetime as _dt
import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from labkit.project import made_with

from . import removals

__all__ = ["COMBINED", "FLAT", "STATS", "STATS_FLAT", "SUMMARY", "WHOLE", "Made",
           "RawFiles", "clear", "left_out", "member_inputs", "save", "version_text"]


@dataclass(frozen=True)
class Made:
    """A set of results saved together: what its stamp calls it, the stamp's file, and
    the stamps of the parts it saves again."""

    what: str
    file: str = made_with.FILE_NAME
    replaces: tuple[str, ...] = ()


SUMMARY = Made("Summary tables", "made_with_Summary.json")
STATS = Made("Statistics", "made_with_Stats.json")
STATS_FLAT = Made("Statistics, flat (the whole recording)", "made_with_Stats_flat.json")
WHOLE = Made("Experiment analysis", replaces=(SUMMARY.file, STATS.file))
FLAT = Made("Experiment analysis, flat (the whole recording)", "made_with_flat.json",
            replaces=(SUMMARY.file, STATS_FLAT.file))
COMBINED = Made("Combined Analysis")


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------

def clear(folder: str | Path, made: Made) -> None:
    """Take away the stamps *made* is about to replace, before its first file is
    written: a run that stops part way leaves no stamp that speaks for a mixture."""
    for name in (made.file, *made.replaces):
        try:
            os.remove(os.path.join(folder, name))
        except OSError:
            pass  # none there; one that cannot be removed is said when it is written


def save(folder: str | Path, made: Made, about: Callable[[], Mapping]) -> None:
    """Write *made*'s stamp in *folder*, after its results. *about* gives the settings,
    the inputs and who was left out; it is called here so that what goes wrong in it is
    said, like a stamp that cannot be written, and the run goes on."""
    path = Path(folder) / made.file
    try:
        problem = made_with.save(path, what=made.what, **about())
    except Exception as error:  # noqa: BLE001 - the results are what matters
        clear(folder, made)
        problem = (f"{made.file}, which says what version made these results, was not "
                   f"written: {error or type(error).__name__}.")
    if problem:
        print(f"Warning: {problem}")


def version_text() -> str:
    """The pyTrack that is running, as a report says it: its version and commit."""
    return made_with.version_text(made_with.stamp(what=""))


# ---------------------------------------------------------------------------
# What goes in
# ---------------------------------------------------------------------------

def _state(path: str) -> tuple[int, int] | None:
    try:
        found = os.stat(path)
    except OSError:
        return None
    return found.st_size, found.st_mtime_ns


class RawFiles:
    """The raw files a recording was read from, each as it stood when it was read.

    A digest is worked out once, when results are first saved: a load that saves nothing
    does without, and a session that saves several sets reads the files again only once.
    A file changed since it was read has no digest, since the one it has now is not of
    what the results came from."""

    def __init__(self) -> None:
        self._read: dict[str, tuple[int, int] | None] = {}
        self._inputs: dict[str, dict] = {}

    def reading(self, path: str | Path) -> None:
        """Say that *path* is about to be read."""
        self._read[str(path)] = _state(str(path))
        self._inputs.pop(str(path), None)

    def inputs(self) -> list[dict]:
        """Every file read, in the order it was, as the stamp names it."""
        for path, state in self._read.items():
            if path in self._inputs:
                continue
            entry = made_with.file_input(path)
            if _state(path) != state:
                entry.update(bytes=state[0] if state else None, sha256=None)
            self._inputs[path] = entry
        return [dict(self._inputs[path]) for path in self._read]


def left_out(excluded) -> list[str]:
    """Whom the person took out, declared or by a script's filter, by the names the
    reports list them under. *excluded* is an exclusion table, an Experiment's or the
    pooled one, whose names say their replicate. The type's own criterion is not the
    person's: its threshold is among the settings."""
    if excluded is None or not len(excluded) or "Reason" not in excluded.columns:
        return []
    theirs = excluded["Reason"].astype(str).str.startswith(
        (removals.REMOVAL_PREFIX, removals.SCRIPT_FILTER_PREFIX))
    rows = excluded[theirs]
    if "Experiment" not in rows.columns:
        return [str(name) for name in rows["Name"]]
    return [f"{name} ({replicate})"
            for name, replicate in zip(rows["Name"], rows["Experiment"])]


def _made_at(content: Mapping) -> float:
    try:
        return _dt.datetime.fromisoformat(str(content.get("made"))).timestamp()
    except ValueError:
        return 0.0


def _summary_stamp(analysis: Path) -> dict | None:
    """The stamp that speaks for the summaries in *analysis*: their own when they were
    saved alone, since a whole analysis takes that away, else the later whole one's."""
    alone = made_with.read(analysis / SUMMARY.file)
    if alone is not None:
        return alone
    whole = [found for made in (WHOLE, FLAT)
             if (found := made_with.read(analysis / made.file)) is not None]
    return max(whole, key=_made_at, default=None)


def member_inputs(name: str, directory: str | Path, data_folder: str | Path) -> list[dict]:
    """The raw files behind the saved summaries of the replicate *name*, each named
    ``<replicate>/<file>``: its own stamp's, so no file is read again. A replicate
    analysed before pyTrack wrote stamps gives its files' names alone, since nothing
    says they are what its summaries came from."""
    found = _summary_stamp(Path(directory) / "analysis")
    entries = found["inputs"] if found is not None else [
        {"file": file, "bytes": None, "sha256": None} for file in _recording(data_folder)]
    return [{**entry, "file": f"{name}/{entry['file']}"} for entry in entries]


def _recording(data_folder: str | Path) -> list[str]:
    """The names of the DTrack export in *data_folder*."""
    from natsort import natsorted

    from . import layout

    try:
        data = [file for file in os.listdir(data_folder)
                if "_Data_" in file and file.endswith(".csv") and not file.startswith(".")]
    except OSError:
        return []
    return [*layout.workbooks(data_folder)[:1], *natsorted(data)]
