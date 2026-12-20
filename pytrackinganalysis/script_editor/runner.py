"""Execute a saved script against an Experiment.

Called from the Hub's Scripts card.  Each step is dispatched through the
action registry in :mod:`.actions`.  Validation errors are raised before
any side-effects; runtime errors propagate up so the Hub's worker can
surface them in the OutputLog.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any, Callable

from .actions import ACTIONS, RunContext, step_params, validation_issues

logger = logging.getLogger(__name__)


class ScriptError(RuntimeError):
    """Raised when a script cannot execute (unknown action or bad params)."""


def _tracking_type(exp: Any) -> str | None:
    """The tracking type's name of *exp*, or ``None`` when it is not known."""
    if exp is None:
        return None
    try:
        return exp.parameters.get_tracking_type().name
    except Exception:  # noqa: BLE001
        return None


def run_script(
    script: dict,
    *,
    project_dir: str | Path,
    log_cb: Callable[[str], None],
    figure_cb: Callable[[str, Any], None] | None = None,
    exp: Any = None,
) -> RunContext:
    """Execute *script* and return the updated :class:`RunContext`.

    Parameters
    ----------
    script
        ``{"name": str, "steps": [{"action": str, "params": {...}}, ...]}``.
    project_dir
        The experiment's folder: where a ``load_experiment`` step with
        ``path: "."`` loads from, and what a relative path is read from.
    log_cb, figure_cb
        Callbacks for text output and matplotlib figures, typically
        ``OutputLog.append_line`` and ``PlotDock.add_figure``. With no
        *figure_cb* nobody is watching, and a plot step saves its figure into
        the experiment's ``analysis/`` and closes it.
    exp
        Optional pre-loaded Experiment (avoids re-reading data when the
        script doesn't start with ``load_experiment``).

    Every step is checked before any runs. A step that does not apply to the
    experiment's tracking type (a two-choice plot on a single-arena
    recording) is skipped with a line in the log (decision 3 of the Lab
    Hub's batch plan). What a filter step leaves out lasts until the script
    ends: the experiment handed in is whole again afterwards.
    """
    steps = script.get("steps", [])
    if not steps:
        raise ScriptError("Script has no steps")
    if not isinstance(steps, list):
        raise ScriptError(f"'steps:' must be a list of steps, not "
                          f"{type(steps).__name__}")

    # Pre-flight validation against the currently-loaded experiment type if any.
    issues = validation_issues(steps, experiment_type=_tracking_type(exp))
    if issues:
        lines = [f"Step {i+1}: {err}" for i, err in issues]
        raise ScriptError("Script validation failed:\n" + "\n".join(lines))

    ctx = RunContext(project_dir=Path(project_dir), exp=exp, log=log_cb, figure=figure_cb)
    try:
        for i, step in enumerate(steps):
            action = ACTIONS[step.get("action", "")]
            header = f"── Step {i+1}/{len(steps)}: {action.title}"
            tracking_type = _tracking_type(ctx.exp)
            if not action.applies_to(tracking_type):
                ctx.log(f"{header} — skipped: it does not apply to a "
                        f"{tracking_type} experiment.")
                continue
            ctx.log(header)
            params = step_params(step)
            for name in action.retired_params:
                if name in params:
                    ctx.log(f"Note: '{name}' is no longer a setting of "
                            f"{action.title}; it is ignored.")
            action.execute(params, ctx)
    finally:
        _lift_filters(ctx)
    ctx.log("✓ Script complete.")
    return ctx


def _lift_filters(ctx: RunContext) -> None:
    """Undo what this run's filter steps left out: a filter lasts for its
    script, not for every button pressed after it (decision 13)."""
    for exp in ctx.filtered:
        exp.clear_script_filters()
    if ctx.filtered:
        ctx.log("The script's filters are lifted: the experiment is whole again.")
    ctx.filtered.clear()


def script_list_issues(scripts: list) -> list[str]:
    """What must not be saved in one ``scripts:`` block (decision 3 of the
    Lab Hub's batch plan): a script with no name, two scripts with one name
    (a run finds a script by its name, so it could never tell them apart),
    and a script with no steps. The Script Editor checks every block with
    this before it saves; each step's own problems are the validators'.
    """
    issues: list[str] = []
    seen: dict[str, int] = {}
    for script in scripts:
        name = str(script.get("name") or "").strip() if isinstance(script, dict) else ""
        if not name:
            issues.append("A script has no name: give it one.")
        else:
            seen[name] = seen.get(name, 0) + 1
        steps = script.get("steps") if isinstance(script, dict) else None
        if not steps:
            issues.append(f"Script {name or '(no name)'!r} has no steps: add a "
                          "step, or delete the script.")
    for name, count in seen.items():
        if count > 1:
            issues.append(f"{count} scripts are named {name!r}: rename all but "
                          "one, since a run finds a script by its name.")
    return issues


def _sanitise_scripts(raw: Any) -> list[dict]:
    """Validate the shape of a ``scripts:`` block, or raise :class:`ScriptError`.

    A hand-edited, merged or older-version config can carry a ``scripts:``
    block that is a mapping instead of a list, or whose ``steps:`` are bare
    strings instead of ``{action, params}`` mappings.  The widgets downstream
    call ``.setdefault()`` and ``dict()`` on those entries, and because they
    are built inside a Qt slot PyQt6 escalates the resulting ``TypeError`` to
    ``qFatal()`` — the whole application dies.  Fail here instead, naming the
    offending value, so the caller can show a dialog and stay alive.
    """
    if isinstance(raw, dict):
        raise ScriptError(
            "'scripts:' is a mapping but must be a list of {name, steps} entries. "
            f"Found keys: {', '.join(str(k) for k in raw)}"
        )
    if not isinstance(raw, list):
        raise ScriptError(
            f"'scripts:' must be a list of {{name, steps}} entries, not {type(raw).__name__}"
        )

    clean: list[dict] = []
    for i, entry in enumerate(raw):
        if not isinstance(entry, dict):
            raise ScriptError(
                f"'scripts:' entry {i + 1} is not a mapping: {entry!r}. "
                "Each entry needs a 'name:' and a 'steps:' list."
            )
        name = entry.get("name", "Untitled")
        steps_raw = entry.get("steps") or []
        if isinstance(steps_raw, dict) or not isinstance(steps_raw, list):
            raise ScriptError(
                f"script {str(name)!r}: 'steps:' must be a list of "
                f"{{action, params}} mappings, not {type(steps_raw).__name__}"
            )
        steps: list[dict] = []
        for j, step in enumerate(steps_raw):
            if not isinstance(step, dict):
                raise ScriptError(
                    f"script {str(name)!r} step {j + 1} is not a mapping: {step!r}. "
                    "Each step needs an 'action:' key (and optionally 'params:')."
                )
            params = step.get("params") or {}
            if not isinstance(params, dict):
                raise ScriptError(
                    f"script {str(name)!r} step {j + 1}: 'params:' must be a "
                    f"mapping, not {type(params).__name__}"
                )
            steps.append({**step, "params": dict(params)})
        clean.append({**entry, "name": str(name), "steps": steps})
    return clean


def load_scripts(yaml_path: str | Path, key: str = "scripts") -> list[dict]:
    """Return the script list under *key* from a yaml file (empty if absent).

    *key* is ``scripts`` (experiment scripts in a tracking_config.yaml, or
    Project Scripts in a project.yaml) or ``experiment_scripts`` (the
    Project's centrally-held experiment-level scripts, ADR-0006).
    Raises :class:`ScriptError` if the block is present but malformed.
    """
    import yaml

    p = Path(yaml_path)
    if not p.exists():
        return []
    with open(p, encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    if not isinstance(data, dict):
        raise ScriptError(f"{p.name} is not a YAML mapping — cannot read '{key}:'")
    return _sanitise_scripts(data.get(key) or [])


# ---------------------------------------------------------------------------
# Saving
# ---------------------------------------------------------------------------

def _key_re(key: str) -> "re.Pattern[str]":
    # A top-level key, i.e. one with no leading indentation.
    return re.compile(rf"^{re.escape(key)}\s*:")


def _dump_scripts_block(scripts: list[dict], key: str = "scripts") -> str:
    import yaml

    return yaml.safe_dump(
        {key: scripts}, default_flow_style=False, sort_keys=False,
        allow_unicode=True,
    )


def _splice_scripts_block(text: str, scripts: list[dict],
                          key: str = "scripts") -> str:
    """Return *text* with only its top-level ``scripts:`` block replaced.

    Rewriting the whole document through ``yaml.safe_dump`` would discard every
    comment in the user's tracking_config.yaml — 45 lines of inline
    documentation in the shipped config — as a side-effect of editing scripts,
    which the user has no reason to expect.  So the block is spliced textually
    and everything around it is left byte-for-byte intact.

    The caller must verify the result round-trips (see :func:`save_scripts`);
    this function makes no attempt to be a general YAML editor.
    """
    lines = text.splitlines()
    key_re = _key_re(key)
    start = next(
        (i for i, ln in enumerate(lines) if key_re.match(ln)), None
    )

    if start is None:
        block = _dump_scripts_block(scripts, key) if scripts else ""
        if not block:
            return text
        prefix = text if text.endswith("\n") or not text else text + "\n"
        return prefix + block

    # The block runs until the next line that starts a new top-level construct.
    # PyYAML writes sequence items under a mapping key without indentation, so
    # a leading "-" continues the block. A column-0 comment belongs to what
    # follows it: to the block when the block goes on after it (a comment
    # between two scripts), and otherwise to the next section, which it then
    # starts. Ending the block at every such comment left the scripts after
    # it behind, the round-trip check failed, and the whole file was dumped
    # again without a comment.
    def continues(ln: str) -> bool:
        return not ln.strip() or ln[0].isspace() or ln.startswith("-")

    end = start + 1
    while end < len(lines):
        ln = lines[end]
        if ln.startswith("#"):
            after = next((later for later in lines[end + 1:]
                          if later.strip() and not later.startswith("#")), "")
            if not (after and continues(after)):
                break
        elif not continues(ln):
            break
        end += 1
    block_lines = _dump_scripts_block(scripts, key).splitlines() if scripts else []
    if block_lines:
        # Blank lines at the tail separate this block from the next section;
        # keep them. When the block is being deleted outright they go with it.
        while end > start + 1 and not lines[end - 1].strip():
            end -= 1

    return "\n".join(lines[:start] + block_lines + lines[end:]) + "\n"


def save_scripts(yaml_path: str | Path, scripts: list[dict],
                 key: str = "scripts") -> str | None:
    """Overwrite the script list under *key* in a yaml file.

    The write is atomic (temp file + ``os.replace``) so an interruption can
    never leave the user with a truncated config, and only the ``scripts:``
    block is touched so surrounding comments survive.  If the surgical splice
    does not reproduce exactly the document we intend, we fall back to a full
    ``yaml.safe_dump`` — correct content beats preserved comments.

    Returns ``None``, or, when the whole file had to be written again, a
    sentence saying so for the person who saved, since the file's comments
    and layout are then gone.
    """
    import yaml

    from labkit.io_utils import atomic_write_text

    p = Path(yaml_path)
    original = p.read_text(encoding="utf-8") if p.exists() else ""
    data = yaml.safe_load(original) if original.strip() else {}
    data = data or {}
    if not isinstance(data, dict):
        raise ScriptError(f"{p.name} is not a YAML mapping — refusing to overwrite it")

    expected = dict(data)
    if scripts:
        expected[key] = scripts
    else:
        expected.pop(key, None)

    text = _splice_scripts_block(original, scripts, key)
    try:
        spliced_ok = (yaml.safe_load(text) or {}) == expected
    except yaml.YAMLError:
        spliced_ok = False
    note = None
    if not spliced_ok:
        text = yaml.safe_dump(
            expected, default_flow_style=False, sort_keys=False, allow_unicode=True,
        )
        if original.strip():
            note = (f"{p.name} had to be written again as a whole: its "
                    f"'{key}:' block could not be replaced on its own, so the "
                    "file's comments and layout were not kept.")
            logger.warning(note)

    atomic_write_text(p, lambda f: f.write(text))
    return note
