"""The person a launcher hands PyTrackingAnalysis, and the version it states.

``pytrackinganalysis/handover.py`` is pyflic's module, copied whole
(``test_handover_mirror.py``); the first two sections below are pyflic's tests of it.
The last is this package's own use of it: the Hub's title and
``python -m pytrackinganalysis version``.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

import pytrackinganalysis
import pytrackinganalysis.__main__ as module_cli
from pytrackinganalysis.handover import clone_commit, take_person, titled, version_answer

from test_project import qapp  # noqa: F401  (fixture reuse)


# --------------------------------------------------------------------------- the person


@pytest.mark.parametrize(
    ("argv", "person", "rest"),
    [
        (["--person", "scott"], "scott", []),
        (["--person=scott"], "scott", []),
        (["/data/A-1", "--person=scott"], "scott", ["/data/A-1"]),
        (["--person", "scott", "/data/A-1"], "scott", ["/data/A-1"]),
        (["/data/A-1"], None, ["/data/A-1"]),
        ([], None, []),
    ],
)
def test_the_option_names_the_person_wherever_it_stands(argv, person, rest):
    assert take_person(argv, environ={}) == (person, rest)


def test_without_the_option_the_person_is_the_environment_variable():
    assert take_person(["/data/A-1"], environ={"LABHUB_PERSON": "ada"}) == ("ada", ["/data/A-1"])


def test_the_option_beats_the_environment_variable():
    assert take_person(["--person=scott"], environ={"LABHUB_PERSON": "ada"})[0] == "scott"


@pytest.mark.parametrize("argv", [["--person="], ["--person", ""], ["--person"]])
def test_an_empty_handle_is_no_person_whatever_the_environment_says(argv):
    assert take_person(argv, environ={"LABHUB_PERSON": "ada"}) == (None, [])


def test_a_title_names_the_person_only_when_there_is_one():
    assert titled("Analysis Hub", "scott") == "Analysis Hub · scott"
    assert titled("Analysis Hub", None) == "Analysis Hub"


# --------------------------------------------------------------------------- the commit


def _git(folder: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(folder), "-c", "user.name=t", "-c", "user.email=t@example.org", *args],
        capture_output=True, text=True, check=True,
    )
    return done.stdout.strip()


@pytest.fixture
def clone(tmp_path):
    """A clone with a package folder at its top and one commit."""
    root = tmp_path / "clone"
    (root / "package").mkdir(parents=True)
    (root / "package" / "__init__.py").write_text("")
    try:
        _git(root, "init", "-q")
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("git is not available")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "one")
    return root


def test_the_commit_is_the_one_checked_out_in_the_clone(clone):
    assert clone_commit(clone / "package") == _git(clone, "rev-parse", "--short", "HEAD")


def test_a_copy_installed_inside_another_repository_reports_no_commit(clone):
    installed = clone / ".venv" / "site-packages" / "package"
    installed.mkdir(parents=True)
    assert clone_commit(installed) is None


def test_outside_a_clone_there_is_no_commit(tmp_path):
    (tmp_path / "package").mkdir()
    assert clone_commit(tmp_path / "package") is None


def test_the_version_answer_carries_the_name_the_version_and_the_commit(clone):
    answer = version_answer("package", "1.2.3", clone / "package")
    assert answer == {
        "name": "package",
        "version": "1.2.3",
        "commit": _git(clone, "rev-parse", "--short", "HEAD"),
    }


# --------------------------------------------------------------------------- this package


def test_the_hub_says_whose_it_is_and_keeps_the_person(qapp):  # noqa: F811
    from pytrackinganalysis.apps.hub import HubWindow

    opened = HubWindow(person="scott")
    try:
        assert opened.windowTitle() == "PyTrackingAnalysis — Analysis Hub · scott"
        assert opened.person == "scott"
    finally:
        opened.close()


def test_the_hub_opened_for_nobody_is_titled_as_it_always_was(qapp):  # noqa: F811
    from pytrackinganalysis.apps.hub import HubWindow

    opened = HubWindow()
    try:
        assert opened.windowTitle() == "PyTrackingAnalysis — Analysis Hub"
        assert opened.person is None
    finally:
        opened.close()


def test_the_version_is_not_typed():
    assert pytrackinganalysis.__version__ not in ("", "unknown")


def test_version_json_prints_one_json_object(capsys, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["python -m pytrackinganalysis", "version", "--json"])
    assert module_cli.main() == 0
    answer = json.loads(capsys.readouterr().out)
    assert set(answer) == {"name", "version", "commit"}
    assert answer["name"] == "PyTrackingAnalysis"
    assert answer["version"] == pytrackinganalysis.__version__


def test_version_alone_prints_the_version(capsys, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["python -m pytrackinganalysis", "version"])
    assert module_cli.main() == 0
    assert capsys.readouterr().out.strip() == pytrackinganalysis.__version__
