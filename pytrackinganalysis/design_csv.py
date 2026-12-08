"""An experiment's design from a CSV, so nobody clicks through every tube.

The Config Editor imports it into its tables, and the config stays the only
thing an analysis reads: the CSV is a way to fill the tables, not a file the
loader looks for. Two layouts are read, one row per tube (or, for a DDrop
experiment, per tube and trial):

* the lab's R code's ``ExpDesign.csv``: ``TrackingRegion`` and ``Treatment``,
  with ``Run`` (the trial) and ``Fly`` for a DDrop experiment. ``ObjectID``,
  ``CountingRegion`` and ``PIMult`` are not read;
* one column per design factor, named as the factor (``Genotype``, ``Diet``),
  each cell a level. This is what :func:`design_csv_text` writes.

Headers are matched ignoring case, spaces and underscores. A level the design
does not declare yet is added to it, and the import says so.
"""

from __future__ import annotations

import csv
import io
import re
from collections import Counter
from dataclasses import dataclass, field

REGION_HEADERS = ("trackingregion", "region", "tube", "roi")
TRIAL_HEADERS = ("trial", "run")
FLY_HEADERS = ("fly", "flyid")
TREATMENT_HEADERS = ("treatment", "treatments", "experimentalfactors")
#: Columns of the R code's design files that the config has no place for.
IGNORED_HEADERS = ("objectid", "countingregion", "pimult", "note", "notes",
                   "comment", "comments")
#: The factor a design that declares none gets for a Treatment column.
DEFAULT_FACTOR = "Treatment"


def _key(header: str) -> str:
    return re.sub(r"[\s_\-]+", "", str(header)).lower()


@dataclass
class Design:
    """A design read from a CSV.

    ``regions`` maps each tube to its levels (factor → level; empty =
    unassigned), in the CSV's order. ``trials`` maps ``(trial, tube)`` to
    ``{"fly": id or None, "levels": the trial's own levels, or None where
    they are the tube's}`` for every row of a CSV with a trial column; a
    tube's levels are the ones it has in most of its trials. ``factors`` is
    the design with what the CSV added; ``added`` lists those levels.
    """
    regions: dict = field(default_factory=dict)
    trials: dict = field(default_factory=dict)
    factors: dict = field(default_factory=dict)
    added: dict = field(default_factory=dict)
    ignored: list = field(default_factory=list)
    rows: int = 0

    def treatment(self, levels) -> str:
        """*levels* as the config writes a treatment."""
        return ", ".join(levels[f] for f in self.factors if levels.get(f))


def _trial(text: str, line: int) -> int:
    try:
        number = float(text)
    except ValueError:
        number = None
    if number is None or number != int(number) or number < 0:
        raise ValueError(f"Row {line}: '{text}' is not a trial number (the N "
                         "of _Data_<N>.csv).")
    return int(number)


def _read_rows(text: str) -> tuple[list[str], list[list[str]]]:
    lines = text.splitlines()
    if not lines or not lines[0].strip():
        raise ValueError("The file is empty: its first line must name the columns.")
    try:
        dialect = csv.Sniffer().sniff(lines[0], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    rows = [row for row in csv.reader(io.StringIO(text), dialect)
            if any(cell.strip() for cell in row)]
    header = [cell.strip() for cell in rows[0]]
    return header, [[cell.strip() for cell in row] for row in rows[1:]]


def read_design_csv(path, factors: dict) -> Design:
    """The design in the CSV at *path*, read against the declared *factors*
    (factor → levels). Raises ``ValueError`` with a sentence a person can
    act on, ``OSError`` when the file cannot be read."""
    with open(path, encoding="utf-8-sig", newline="") as handle:
        text = handle.read()
    return parse_design_csv(text, factors)


def parse_design_csv(text: str, factors: dict) -> Design:
    """:func:`read_design_csv` on the CSV's *text*."""
    header, body = _read_rows(text)
    declared = {name: [str(level) for level in levels]
                for name, levels in (factors or {}).items()}
    by_key = {_key(name): name for name in declared}

    region_col = trial_col = fly_col = treatment_col = None
    factor_cols: dict[int, str] = {}
    ignored = []
    for i, name in enumerate(header):
        key = _key(name)
        if not key:
            continue
        if key in REGION_HEADERS and region_col is None:
            region_col = i
        elif key in TRIAL_HEADERS and trial_col is None:
            trial_col = i
        elif key in FLY_HEADERS and fly_col is None:
            fly_col = i
        elif key in TREATMENT_HEADERS and treatment_col is None and key not in by_key:
            treatment_col = i
        elif key in by_key:
            factor_cols[i] = by_key[key]
        elif key in IGNORED_HEADERS:
            ignored.append(name)
        else:
            factor_cols[i] = name
    if region_col is None:
        raise ValueError("No TrackingRegion column: one column must name each "
                         "tube or well as the config does (T_0, T_1, ...).")
    if treatment_col is not None and factor_cols:
        raise ValueError(
            f"Both a {header[treatment_col]} column and factor columns "
            f"({', '.join(factor_cols.values())}): name the treatment one way, "
            "as a Treatment column or as one column per design factor.")
    if treatment_col is None and not factor_cols:
        raise ValueError("No treatment: add a Treatment column, or one column "
                         "per design factor named as the factor.")

    design = Design(factors={name: list(levels) for name, levels in declared.items()},
                    ignored=ignored)

    def _add(factor: str, level: str) -> None:
        levels = design.factors.setdefault(factor, [])
        if level not in levels:
            levels.append(level)
            design.added.setdefault(factor, []).append(level)

    def _levels(row: list[str], line: int) -> dict:
        cell = (lambda i: row[i] if i < len(row) else "")
        if factor_cols:
            out = {}
            for i, factor in factor_cols.items():
                if cell(i):
                    _add(factor, cell(i))
                    out[factor] = cell(i)
            return out
        tokens = [t.strip() for t in cell(treatment_col).split(",") if t.strip()]
        out, unknown = {}, []
        for token in tokens:
            for factor, levels in design.factors.items():
                if factor not in out and token in levels:
                    out[factor] = token
                    break
            else:
                unknown.append(token)
        if unknown:
            if len(tokens) == 1 and len(declared) <= 1:
                factor = next(iter(declared), DEFAULT_FACTOR)
                _add(factor, unknown[0])
                out[factor] = unknown[0]
            else:
                raise ValueError(
                    f"Row {line}: '{', '.join(unknown)}' is not a level of any "
                    "design factor. Declare it on the Design tab first, or give "
                    "one column per factor.")
        return out

    rows = []
    for line, row in enumerate(body, start=2):
        tube = row[region_col] if region_col < len(row) else ""
        if not tube:
            raise ValueError(f"Row {line} names no tube in {header[region_col]}.")
        trial = None
        if trial_col is not None:
            trial = _trial(row[trial_col] if trial_col < len(row) else "", line)
        fly = (row[fly_col] if fly_col is not None and fly_col < len(row) else "") or None
        rows.append((line, trial, tube, fly, _levels(row, line)))
    if not rows:
        raise ValueError("The file names its columns but has no rows.")
    design.rows = len(rows)

    def _same(seen: dict, key, value, line: int, what: str) -> None:
        if key in seen and seen[key][0] != value:
            raise ValueError(f"Rows {seen[key][1]} and {line} give {what} two "
                             "different assignments; keep one.")
        seen.setdefault(key, (value, line))

    if trial_col is None:
        seen: dict = {}
        for line, _trial_n, tube, _fly, levels in rows:
            _same(seen, tube, levels, line, tube)
            design.regions.setdefault(tube, levels)
        return design

    seen = {}
    by_tube: dict[str, list] = {}
    for line, trial, tube, fly, levels in rows:
        _same(seen, (trial, tube), (fly, levels), line, f"{tube} in trial {trial}")
        if (trial, tube) not in design.trials:
            by_tube.setdefault(tube, []).append((trial, levels))
            design.trials[(trial, tube)] = {"fly": fly, "levels": levels}
    for tube, assigned in by_tube.items():
        ## The tube's own treatment is the one it has in most of its trials
        ## (the earliest on a tie); a trial that differs keeps its own.
        counts = Counter(tuple(sorted(levels.items())) for _, levels in assigned)
        top = max(counts.values())
        tube_levels = next(levels for _, levels in sorted(assigned, key=lambda a: a[0])
                           if counts[tuple(sorted(levels.items()))] == top)
        design.regions[tube] = tube_levels
    for (trial, tube), entry in design.trials.items():
        if entry["levels"] == design.regions[tube]:
            entry["levels"] = None
    return design


def design_csv_text(factors: dict, regions: dict, trials: dict | None = None) -> str:
    """A design as CSV, one column per factor: *regions* maps each tube to
    its levels; *trials*, for a DDrop experiment, maps ``(trial, tube)`` to
    ``{"fly": id or "", "levels": its levels}`` and gives one row each."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    names = list(factors)
    if trials is None:
        writer.writerow(["TrackingRegion", *names])
        for tube, levels in regions.items():
            writer.writerow([tube, *(levels.get(f, "") for f in names)])
    else:
        writer.writerow(["Trial", "TrackingRegion", "Fly", *names])
        for (trial, tube), entry in trials.items():
            levels = entry.get("levels") or {}
            writer.writerow([trial, tube, entry.get("fly") or "",
                             *(levels.get(f, "") for f in names)])
    return out.getvalue()
