"""What keeps pyTrack's files alike on Windows, macOS and Linux (Scott, 2026-12-12).

The lab's computers run all three, and share the Lab Data Store and Projects between
them.

* **New names.** A name typed for a new folder or file (**Create project…**,
  **Create experiment…**, a file saved under a new name) must be one Windows can make,
  on every system: a name a Mac or Linux takes but Windows cannot make breaks the
  folder for whoever opens it on Windows. A folder or file already on disk is taken as
  it is. The rule is :func:`labkit.names.name_problem`'s; :func:`new_name_refusal`
  and :func:`new_path_refusal` put it in pyTrack's words.
* **Result tables.** Every CSV an analysis writes for people (results, summaries,
  statistics, the Project's corrected and Experiment-factor tables, the QC table, the
  exported design) is UTF-8 with a Byte Order Mark, its lines ending in ``\\n``
  (:func:`write_table`). Excel opens a CSV without the mark in the computer's own code
  page, so ``5 µM`` showed as ``5 ÂµM``. pandas, R's ``fileEncoding = "UTF-8-BOM"``
  and LabData read past the mark, and pyTrack's own readers of these tables name it
  (:func:`read_table`). What pyTrack reads as input (removal files, member files,
  configs, and DTrack's exports, which :mod:`clock_repair` rewrites as they were) is
  not written this way.
"""

from __future__ import annotations

from pathlib import Path

__all__ = ["EVERY_COMPUTER", "TABLE_ENCODING", "new_name_refusal", "new_path_refusal",
           "read_table", "write_table"]

#: The encoding of every result table: UTF-8 with a Byte Order Mark.
TABLE_ENCODING = "utf-8-sig"

#: Said after a refused name: why a name this computer would take is refused.
EVERY_COMPUTER = ("The lab's folders are opened on Windows, macOS and Linux, so a new "
                  "name must be one every computer can make.")


def new_name_refusal(name: str, what: str, *, note: str = "") -> str:
    """Why *name* cannot be *what* (``"an experiment's name"``), for a message box,
    when Windows cannot make it; ``""`` when every computer can. *note*, a sentence,
    follows the reason. *name* is taken as given: strip it first, as the window strips
    what is typed."""
    from labkit.names import name_problem

    why = name_problem(name)
    if not why:
        return ""
    said = f"'{name}' cannot be {what}: {why}." + (f" {note}" if note else "")
    return f"{said}\n\n{EVERY_COMPUTER}"


def new_path_refusal(path, what: str = "a folder's name") -> str:
    """:func:`new_name_refusal` for the first folder of *path* not on disk yet whose
    name cannot be made; ``""`` when each can. A folder already on disk is taken as it
    is, whatever its name."""
    here, new = Path(path), []
    while here.name and not here.exists():
        new.append(here.name)
        here = here.parent
    for name in reversed(new):
        refusal = new_name_refusal(name, what)
        if refusal:
            return refusal
    return ""


def write_table(frame, path, **options) -> None:
    """Write *frame* to *path* as a result table people open: no index, UTF-8 with a
    Byte Order Mark, and ``\\n`` line endings on every system. *options* go to
    :meth:`pandas.DataFrame.to_csv` (``na_rep``)."""
    frame.to_csv(path, index=False, encoding=TABLE_ENCODING, lineterminator="\n",
                 **options)


def read_table(path, **options):
    """Read a result table :func:`write_table` wrote, or an older one without the
    mark. *options* go to :func:`pandas.read_csv`."""
    import pandas as pd

    return pd.read_csv(path, encoding=TABLE_ENCODING, **options)
