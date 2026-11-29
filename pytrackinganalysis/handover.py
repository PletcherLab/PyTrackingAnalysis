# Mirrored from pyflic: pyflic/handover.py, as it stood on 2026-11-27.  It was
# copied before it was committed there: name the commit here once it exists.
#
# pyflic is the origin of this module, and this file is the verbatim copy its
# docstring mentions.  Change the module there, then copy it over this one
# whole and update this note and tests/test_handover_mirror.py, which pins the
# copy to the origin's text.  The copy differs from the origin only in this
# note.
#
# This package's use of it: the Hub's title (apps/hub.py), which hands its
# person on to the Config Editor it opens; the Config Editor's title and its
# Experimenter (apps/config_editor.py); and
# ``python -m pytrackinganalysis version`` (__main__.py).

"""What a launcher hands this app as it starts it, and how the app states its version.

The Pletcher Lab's Lab Hub is one window from which a lab member opens every lab
app.  This module is the app's side of three clauses of that lab's Lab App Standard.
The app does not depend on the Lab Hub: started by hand, with nothing handed over, it
behaves exactly as it always has.

**The person.**  The Lab Hub knows who is using it by a short handle, such as
``scott``.  The handle arrives as the option ``--person HANDLE`` first and as the
environment variable ``LABHUB_PERSON`` second (:func:`take_person`).  A window opened
for a person says so in its title (:func:`titled`) and keeps that person for as long
as it is open.  The handle is shown and never checked: who is in the lab is another
program's to know.

**The version.**  ``<app> version --json`` prints :func:`version_answer`: the app's
name, the version it states everywhere, and the commit checked out in the clone it is
running from.  The version is fixed when the app's environment is built and the commit
is read when asked.  The two differ when a clone has moved on and its environment has
not been built again, which is what the Lab Hub looks for.

This module imports nothing heavy, so that the version can be asked quickly.

pyflic is the origin of this module.  PyTrackingAnalysis and pySurvAnalysis keep a
verbatim copy: change it in pyflic first, then copy it.
"""

from __future__ import annotations

import os
import subprocess
from collections.abc import Mapping, Sequence
from pathlib import Path

#: The environment variable the person arrives in when no option names one.
ENV_PERSON = "LABHUB_PERSON"
#: The option the person arrives in.
PERSON_OPTION = "--person"


def take_person(
    argv: Sequence[str], environ: Mapping[str, str] | None = None
) -> tuple[str | None, list[str]]:
    """Take the person out of *argv*: the person, and the arguments left.

    ``--person HANDLE`` and ``--person=HANDLE`` are both read, wherever they stand
    among the arguments.  Without the option the person is ``LABHUB_PERSON``.  With
    neither there is no person, and *argv* comes back as it was.  An option given
    with an empty handle means no person, whatever the environment says.
    """
    environ = os.environ if environ is None else environ
    person: str | None = None
    rest: list[str] = []
    args = iter(argv)
    for arg in args:
        if arg == PERSON_OPTION:
            person = next(args, "")
        elif arg.startswith(PERSON_OPTION + "="):
            person = arg[len(PERSON_OPTION) + 1:]
        else:
            rest.append(arg)
    if person is None:
        person = environ.get(ENV_PERSON)
    person = (person or "").strip()
    return (person or None), rest


def titled(title: str, person: str | None) -> str:
    """*title*, naming the person the window was opened for: ``Analysis Hub · scott``."""
    return f"{title} · {person}" if person else title


def clone_commit(package_dir: str | os.PathLike[str]) -> str | None:
    """The short hash of the commit checked out in the clone holding *package_dir*.

    ``None`` when the app is not running from a clone, or when git cannot be run.  The
    package folder must sit at the top of the clone.  A copy installed inside another
    project's environment therefore never reports that project's commit.
    """
    root = Path(package_dir).resolve().parent
    if not (root / ".git").exists():
        return None
    try:
        done = subprocess.run(
            ["git", "--no-optional-locks", "-C", str(root), "rev-parse", "--short", "HEAD"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=10,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError):
        return None
    commit = done.stdout.strip()
    return commit if done.returncode == 0 and commit else None


def version_answer(
    name: str, version: str, package_dir: str | os.PathLike[str]
) -> dict[str, str | None]:
    """What ``<app> version --json`` prints: the app's name, version and commit."""
    return {"name": name, "version": version, "commit": clone_commit(package_dir)}
