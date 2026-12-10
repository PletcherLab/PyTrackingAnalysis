"""Filesystem helpers shared by every code path that rewrites a user's file.

``tracking_config.yaml`` is the single source of truth for a project, and the
settings file records the user's recent projects. Both were previously written
with a plain ``open(path, "w")``, which truncates the target before the first
byte is written — an exception, a full disk or a power loss mid-write left the
user with a half-serialised file and no copy of the original.

**The umask is never changed.** The temp file is created ``0666`` and the
kernel applies the umask, exactly as for ``open(path, "w")``. This module used
to read the umask by setting it to 0 for a moment, which is process-wide: a
file another thread created in that moment came out world-writable. The
approach is pyEggs's ``io_utils.py`` (carried 2026-12-10; see MIRRORED.md).
"""
from __future__ import annotations

import errno
import os
import secrets
import stat
from pathlib import Path
from typing import Callable, TextIO, Union


def user_config_dir() -> Path:
    """The user's pyTrack settings folder: ``$XDG_CONFIG_HOME/pytrackinganalysis``,
    or ``~/.config/pytrackinganalysis`` when the variable is unset, empty or
    relative (the XDG spec ignores both). An empty or relative value used to
    put the AI keys and settings under whatever folder the app was started
    from. Asked on every call, so ``ui.json``, ``ai_models.json`` and ``.env``
    follow the environment as it is now. (pyFLIC's rule, carried 2026-12-10.)"""
    raw = os.environ.get("XDG_CONFIG_HOME", "")
    base = Path(raw) if raw and os.path.isabs(raw) else Path.home() / ".config"
    return base / "pytrackinganalysis"


def _temp_beside(path: Path) -> tuple[int, Path]:
    """Create and open a new temp file in *path*'s folder.

    In the same folder, never the system temp folder, so the final rename
    stays on one filesystem and is atomic. Created ``0666``: the kernel
    applies the umask, as it would to ``open(path, "w")``."""
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    for _attempt in range(100):
        tmp = path.with_name(f".{path.name}.{secrets.token_hex(6)}.tmp")
        try:
            return os.open(tmp, flags, 0o666), tmp
        except FileExistsError:
            continue
    raise FileExistsError(errno.EEXIST, "no free temp file name", str(path.parent))


def atomic_write_text(path: Union[str, Path], render: Callable[[TextIO], None],
                      *, encoding: str = "utf-8", newline: Union[str, None] = None) -> None:
    """Write ``path`` via a temp file in the same directory plus ``os.replace``.

    ``render`` is called with an open text handle and should write the complete
    contents. The destination is only touched by the final atomic rename, so a
    failure anywhere in ``render`` leaves the existing file untouched.

    The temp file is created in the destination's directory (never the system
    temp dir) so the rename stays within one filesystem and is therefore atomic.

    ``newline`` is passed straight to the file object; the ``csv`` module wants
    ``""`` so the line terminator it writes is not translated on the way out.
    """
    path = Path(path)
    directory = path.parent if str(path.parent) else Path(".")
    directory.mkdir(parents=True, exist_ok=True)
    try:
        ## A rewrite keeps the file's permission bits; a new file gets the
        ## umask's. mkstemp-then-replace used to leave every file 0600, which
        ## the other users of a shared folder could no longer read.
        keep_mode = stat.S_IMODE(os.stat(path).st_mode)
    except OSError:
        keep_mode = None

    fd, tmp_name = _temp_beside(path)
    try:
        with os.fdopen(fd, "w", encoding=encoding, newline=newline) as handle:
            render(handle)
            handle.flush()
            os.fsync(handle.fileno())
        if keep_mode is not None:
            os.chmod(tmp_name, keep_mode)
        os.replace(tmp_name, path)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
