"""The person a launcher hands PyTrackingAnalysis, and the version it states.

``pytrackinganalysis/handover.py`` is pyflic's module, copied whole
(``test_handover_mirror.py``); the first two sections below are pyflic's tests of it.
The third is this package's own use of it: the Hub's title and
``python -m pytrackinganalysis version``.  The last two are the Config Editor
opened for a person (``pytrack-config``) and the App Manifest's Window for it.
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
        assert opened.windowTitle() == "pyTrack — Analysis Hub · scott"
        assert opened.person == "scott"
    finally:
        opened.close()


def test_the_hub_opened_for_nobody_is_titled_as_it_always_was(qapp):  # noqa: F811
    from pytrackinganalysis.apps.hub import HubWindow

    opened = HubWindow()
    try:
        assert opened.windowTitle() == "pyTrack — Analysis Hub"
        assert opened.person is None
    finally:
        opened.close()


@pytest.mark.parametrize(("person", "environ", "handed"), [
    ("scott", {}, "--person=scott"),
    ("scott", {"LABHUB_PERSON": "alex"}, "--person=scott"),
    ## Opened for nobody (--person=) with the variable set: the child is too.
    (None, {"LABHUB_PERSON": "alex"}, "--person="),
    ## Nothing handed over: launched exactly as it always was.
    (None, {}, None),
])
def test_the_hub_opens_the_config_editor_for_its_own_person(
        qapp, monkeypatch, tmp_path, person, environ, handed):  # noqa: F811
    """The Config Editor a Hub opens is the Hub's person's, as the Hub keeps
    its person while it is open: not whoever the variable it inherited names,
    and nobody when the Hub is nobody's."""
    from pytrackinganalysis.apps import hub as hub_mod

    launched = []

    class _Proc:
        pid = 1

        def poll(self):
            return 0

    monkeypatch.setattr(hub_mod.subprocess, "Popen",
                        lambda args, **kwargs: launched.append(args) or _Proc())
    monkeypatch.delenv("LABHUB_PERSON", raising=False)
    for key, value in environ.items():
        monkeypatch.setenv(key, value)
    opened = hub_mod.HubWindow(person=person)
    try:
        opened._launch_subapp("config", tmp_path)
        opened._launch_subapp("qc", tmp_path)
    finally:
        opened.close()

    config, qc = launched
    assert config[-1] == qc[-1] == str(tmp_path)
    assert [arg for arg in config if arg.startswith("--person")] == \
        ([handed] if handed is not None else [])
    ## The QC Viewer takes no person: its first argument is its folder.
    assert not [arg for arg in qc if arg.startswith("--person")]


def test_the_version_is_not_typed():
    assert pytrackinganalysis.__version__ not in ("", "unknown")


def test_version_json_prints_one_json_object(capsys, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["python -m pytrackinganalysis", "version", "--json"])
    assert module_cli.main() == 0
    answer = json.loads(capsys.readouterr().out)
    assert set(answer) == {"name", "version", "commit"}
    assert answer["name"] == "pyTrack"
    assert answer["version"] == pytrackinganalysis.__version__


def test_version_alone_prints_the_version(capsys, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["python -m pytrackinganalysis", "version"])
    assert module_cli.main() == 0
    assert capsys.readouterr().out.strip() == pytrackinganalysis.__version__


# --------------------------------------------------------------------------- the Config Editor
#
# The Lab Hub's wizards open the Config Editor on a recording's folder for the
# Current Person (2026-11-28).  ``pytrack-config`` and ``python -m
# pytrackinganalysis config`` take the person as the Hub does; the window's
# title names them, and a recording that names no experimenter starts with
# their handle (the starting value itself is tested in test_about_section.py).


@pytest.fixture
def folder(tmp_path):
    """A recording's folder holding a config whose about: names no experimenter."""
    from test_about_section import recording

    return recording(tmp_path / "R-1", about={"title": "Replicate 1"})


@pytest.fixture
def started(qapp, monkeypatch):  # noqa: F811
    """Start ``pytrack-config`` (or ``python -m pytrackinganalysis config``) with an
    argv and an environment, as a launcher would, and return the Config Editor it
    opened, never shown."""
    from PyQt6.QtWidgets import QApplication, QMessageBox

    from pytrackinganalysis.apps import config_editor as module

    opened: list = []

    class Recorded(module.ConfigEditorWindow):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            opened.append(self)

        def show(self):  # the test looks at the window; nobody else has to
            pass

    monkeypatch.setattr(module, "ConfigEditorWindow", Recorded)
    monkeypatch.setattr(module, "apply_theme", lambda *args, **kwargs: None)
    monkeypatch.setattr(QApplication, "exec", staticmethod(lambda: 0))
    for kind in ("information", "warning", "critical"):
        monkeypatch.setattr(QMessageBox, kind, staticmethod(lambda *args, **kwargs: None))
    icon_before, desktop_file_before = qapp.windowIcon(), qapp.desktopFileName()

    def start(argv: list[str], environ: dict[str, str] | None = None):
        monkeypatch.delenv("LABHUB_PERSON", raising=False)
        for key, value in (environ or {}).items():
            monkeypatch.setenv(key, value)
        monkeypatch.setattr(sys, "argv", list(argv))
        before = len(opened)
        if argv[0] == "python -m pytrackinganalysis":
            assert module_cli.main() == 0
        else:
            assert module.main() == 0
        assert len(opened) == before + 1
        return opened[-1]

    yield start
    for window in opened:
        window.close()
    qapp.setWindowIcon(icon_before)
    qapp.setDesktopFileName(desktop_file_before)


def _config(folder: Path) -> Path:
    return (folder / "tracking_config.yaml").resolve()


@pytest.mark.parametrize(
    "argv",
    [
        ["pytrack-config", "{folder}", "--person=scott"],
        ["pytrack-config", "--person=scott", "{folder}"],
        ["pytrack-config", "{folder}", "--person", "scott"],
        ["pytrack-config", "--person", "scott", "{config}"],
        ["python -m pytrackinganalysis", "config", "{folder}", "--person=scott"],
        ["python -m pytrackinganalysis", "config", "--person", "scott", "{config}"],
    ],
)
def test_the_config_editor_takes_the_person_wherever_the_folder_or_file_stands(
        started, folder, argv):
    argv = [arg.format(folder=folder, config=folder / "tracking_config.yaml") for arg in argv]
    window = started(argv)
    assert window.person == "scott"
    assert window._current_path.resolve() == _config(folder)
    assert window.windowTitle() == "pyTrack — Config Editor · scott — tracking_config.yaml"
    assert window._about_tab.experimenter.text() == "scott"


def test_the_config_editors_option_beats_the_environment_variable(started, folder):
    window = started(["pytrack-config", str(folder), "--person=scott"],
                     {"LABHUB_PERSON": "ada"})
    assert window.person == "scott"
    assert window._about_tab.experimenter.text() == "scott"


def test_without_the_option_the_config_editor_takes_the_environment_variable(
        started, folder):
    window = started(["pytrack-config", str(folder)], {"LABHUB_PERSON": "ada"})
    assert window.person == "ada"
    assert window.windowTitle() == "pyTrack — Config Editor · ada — tracking_config.yaml"
    assert window._about_tab.experimenter.text() == "ada"


def test_the_config_editor_opened_for_nobody_is_as_it_always_was(
        started, folder, monkeypatch):
    import yaml

    window = started(["pytrack-config", str(folder)])
    assert window.person is None
    assert window.windowTitle() == "pyTrack — Config Editor — tracking_config.yaml"
    assert window._about_tab.experimenter.text() == ""
    window._about_tab.title.setText("Replicate 1, edited")
    assert window._write(window._current_path)
    ## No experimenter; the organism's default, as before.
    assert yaml.safe_load(_config(folder).read_text(encoding="utf-8"))["about"] == {
        "title": "Replicate 1, edited", "organism": "Drosophila melanogaster"}

    ## With no folder either, the current folder's config, as before.
    monkeypatch.chdir(folder)
    window = started(["pytrack-config"])
    assert window._current_path.resolve() == _config(folder)
    assert window.person is None


def test_the_config_editors_title_names_the_person_and_keeps_them(
        qapp, tmp_path, folder, monkeypatch):  # noqa: F811
    from PyQt6.QtWidgets import QMessageBox

    from pytrackinganalysis.apps.config_editor import WINDOW_TITLE, ConfigEditorWindow
    from test_about_section import recording

    assert WINDOW_TITLE == "pyTrack — Config Editor"
    editor = ConfigEditorWindow(str(folder), person="scott")
    try:
        assert editor.windowTitle() == "pyTrack — Config Editor · scott — tracking_config.yaml"
        ## Another recording opened in the same window is still opened for scott.
        other = recording(tmp_path / "R-2")
        editor._load_path(other / "tracking_config.yaml")
        assert editor.person == "scott"
        assert editor._about_tab.experimenter.text() == "scott"
        assert editor.windowTitle() == "pyTrack — Config Editor · scott — tracking_config.yaml"
    finally:
        editor.close()

    ## With no file open, as when a replicate's tracking_member.yaml names no config.
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *args, **kwargs: None))
    broken = tmp_path / "Broken"
    broken.mkdir()
    (broken / "tracking_member.yaml").write_text("other: 1\n", encoding="utf-8")
    editor = ConfigEditorWindow(str(broken), person="scott")
    try:
        assert editor._current_path is None
        assert editor.windowTitle() == "pyTrack — Config Editor · scott"
    finally:
        editor.close()


# --------------------------------------------------------------------------- the App Manifest


def _toml(name: str) -> dict:
    import tomllib

    return tomllib.loads(
        (Path(__file__).resolve().parent.parent / name).read_text(encoding="utf-8"))


def _filled(start: list[str], **values: str | None) -> list[str]:
    """*start* as the Lab Hub fills it in: each ``{name}`` replaced by its value, and
    an argument whose placeholder has no value left out whole."""
    out = []
    for arg in start:
        names = [name for name in values if "{" + name + "}" in arg]
        if any(values[name] is None for name in names):
            continue
        out.append(arg.format(**{name: values[name] for name in names}))
    return out


def test_the_manifest_has_the_config_editor_titled_as_its_window_is():
    from pytrackinganalysis.apps.config_editor import WINDOW_TITLE

    window = _toml("labapp.toml")["windows"]["config"]
    assert window["title"] == WINDOW_TITLE == "pyTrack — Config Editor"
    assert window["start"] == ["pytrack-config", "{folder}", "--person={person}"]
    ## Opened only on a folder: started bare it would open pyTrack's own config.
    assert window["needs_folder"] is True
    assert set(window) == {"title", "start", "needs_folder"}
    ## The command is the Config Editor's own entry point.
    assert _toml("pyproject.toml")["project"]["scripts"]["pytrack-config"] == \
        "pytrackinganalysis.apps.config_editor:main"


def test_the_manifests_config_window_opens_the_folder_for_the_person(started, folder):
    start = _toml("labapp.toml")["windows"]["config"]["start"]
    window = started(_filled(start, folder=str(folder), person="scott"))
    assert window.person == "scott"
    assert window._current_path.resolve() == _config(folder)
    assert window.windowTitle() == "pyTrack — Config Editor · scott — tracking_config.yaml"

    ## With no Current Person the Lab Hub leaves the option out: for nobody.
    assert _filled(start, folder=str(folder), person=None) == ["pytrack-config", str(folder)]
    window = started(_filled(start, folder=str(folder), person=None))
    assert window.person is None
    assert window.windowTitle() == "pyTrack — Config Editor — tracking_config.yaml"
