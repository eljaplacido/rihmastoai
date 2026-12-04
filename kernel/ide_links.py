"""A link that opens a file at its line in the person's own editor (FR-HLT2): ``vscode://file/<abs>:<line>``.

Health's Explain listed each hit's file as plain text. Here ``link(project, file, line)`` gives the address VS Code or
Cursor opens. The base folder is the person's own (kernel/ide_connect.py ``folder_of``: the project's upstream or
its attached repository), else the console's workspace; a file Health names ``label: rel`` is in that part's folder
(kernel/project_parts.py). The path is resolved and must stay inside its base, and the file must be on this machine:
otherwise the answer is None and the drawer says the file is not here. Reading only; nothing is opened from here.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any
from urllib.parse import quote

SCHEMES = ("vscode", "cursor")


def _base(project: Any) -> Path | None:
    from kernel.ide_connect import folder_of

    own = folder_of(project)
    if own is not None:
        return own
    try:
        from kernel.console import workspace

        ws = workspace(project)
    except (OSError, ValueError, KeyError):
        return None
    path = Path(str(ws.get("path") or "")) if ws.get("path") else None
    return path if path is not None and path.is_dir() else None


def _part(project: Any, label: str) -> Path | None:
    from kernel import project_parts

    for part in project_parts.parts(project):
        path = Path(str(part["path"]))
        if str(part.get("label") or path.name) == label and path.is_dir():
            return path
    return None


def where(project: Any, file: str) -> Path | None:
    """The file's absolute path on this machine, inside its base folder; None when it is not here."""
    rel = str(file or "").strip().replace("\\", "/")
    base: Path | None
    if ": " in rel:
        label, rel = rel.split(": ", 1)
        base = _part(project, label.strip())
    else:
        base = _base(project)
    if base is None or not rel or rel.startswith("/") or ".." in rel.split("/"):
        return None
    try:
        root = base.resolve()
        path = (root / rel).resolve()
    except OSError:
        return None
    if root != path and root not in path.parents:
        return None
    return path if path.is_file() else None


def link(project: Any, file: str, line: Any = None, scheme: str = "vscode") -> str | None:
    """``vscode://file/<abs>:<line>`` (or ``cursor://``); None when the file is not on this machine."""
    if scheme not in SCHEMES:
        raise ValueError(f"scheme is one of {', '.join(SCHEMES)}")
    path = where(project, file)
    if path is None:
        return None
    at = f":{int(line)}" if str(line or "").isdigit() and int(line) > 0 else ""
    return f"{scheme}://file/{quote(path.as_posix().lstrip('/'), safe='/:')}{at}"


__all__ = ["SCHEMES", "link", "where"]
