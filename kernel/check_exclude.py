"""Leave one folder out of a check, from Health's Explain drawer (FR-HLT2), and what the drawer shows for each file.

A folder could be left out only through the secret scan's raw ``exclude`` setting, by enabling the whole check again
under Advanced (IT). Here ``add(project, key, folder, reason=..., person=..., persona=...)`` leaves one folder out:

- the folder is relative, with no ``..`` and no absolute or drive path, and resolves inside the project's workspace
  (or the part a ``label: rel`` folder names); it is kept as the POSIX glob ``dir/**``;
- the check is enabled and takes the ``exclude`` option; the person may set it (kernel/checks/store.py ``may``,
  the checks' enablers); a reason is required;
- it is kept with who and why beside every other path left out (kernel/checks/secret_exclude.py), so the schedule,
  what a failure does and the check's own settings stay as they were, and it can be taken back (``remove``);
- one ledger record: ``check_folder_excluded`` or ``check_folder_included`` ``{check, path, why, person, persona}``.

``enrich(project, d)`` adds to Explain's read model each file's ``open`` link (kernel/ide_links.py) and its first
``folder``, and the check's ``excluded`` list.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from kernel.checks import secret_exclude as sx

ADDED, REMOVED = "check_folder_excluded", "check_folder_included"


def _base(project: Any, folder: str) -> tuple[Path | None, str]:
    """The folder a ``folder`` is inside (the workspace, or the part its label names) and its path there."""
    from kernel import ide_links

    if ": " in folder:
        label, rel = folder.split(": ", 1)
        return ide_links._part(project, label.strip()), rel.strip()
    return ide_links._base(project), folder


def glob_of(project: Any, folder: Any) -> str:
    """``dir/**`` for a folder inside the project; ValueError saying why for any other."""
    text = str(folder or "").strip().replace("\\", "/").rstrip("/")
    if text.endswith("/**"):
        text = text[:-3]
    base, rel = _base(project, text)
    rel = sx.normalise(rel)                   # refuses '..', absolute and drive paths, the whole tree
    if base is not None:
        try:
            root = base.resolve()
            inside = (root / rel).resolve()
        except OSError:
            inside, root = None, None
        if root is None or inside is None or (inside != root and root not in inside.parents):
            raise ValueError(f"{rel} is not inside the project's folder")
    return f"{rel}/**"


def _checkable(project: Any, key: str, person: str, persona: str) -> None:
    from kernel.checks import store as cstore

    check, key = cstore.check_of(key)
    if key not in cstore.enabled(project):
        raise ValueError(f"{key} is not enabled on {project.pid}: enable it first")
    if "exclude" not in check.options:
        raise ValueError(f"the {check.label} reads no folders a person can leave out")
    cstore.may(project, key, person, persona)


def add(project: Any, key: str, folder: Any, *, reason: Any, person: str, persona: str) -> dict[str, Any]:
    """Leave ``folder`` out of check ``key``, signed with why; the next run no longer reads it."""
    _checkable(project, key, person, persona)
    return sx.exclude(project, glob_of(project, folder), person=person, persona=persona, why=reason, check=key,
                      kind=ADDED)


def remove(project: Any, key: str, folder: Any, *, reason: Any, person: str, persona: str) -> dict[str, Any]:
    """Read ``folder`` again from the next run of ``key`` on, signed with why."""
    _checkable(project, key, person, persona)
    text = str(folder or "").strip().replace("\\", "/")
    path = text if text.endswith("/**") or "*" in text else glob_of(project, text)
    return sx.revoke(project, path, person=person, persona=persona, why=reason, kind=REMOVED)


def listed(project: Any, key: str) -> list[dict[str, Any]]:
    """What is left out of check ``key`` now and what was taken back, for the drawer."""
    return sx.listed(project, key.split(":")[0])


def _folder(rel: str) -> str | None:
    path = rel.split(": ", 1)[1] if ": " in rel else rel
    head = path.split("/", 1)[0] if "/" in path else None
    return (rel.split(": ", 1)[0] + ": " + head) if head and ": " in rel else head


def enrich(project: Any, d: dict[str, Any]) -> dict[str, Any]:
    """Explain's read model with each file's IDE link and folder, the groups' too, and the check's exclusions."""
    from kernel import ide_links

    for row in [*(d.get("files") or []), *(d.get("groups") or [])]:
        rel = str(row.get("file") or "")
        line = row.get("line") or ((row.get("lines") or [None])[0])
        row["open"] = ide_links.link(project, rel, line)
        row["folder"] = _folder(rel)
    if d.get("kind") == "secrets":
        d["excluded"] = listed(project, d.get("check") or "secrets")
    return d


__all__ = ["ADDED", "REMOVED", "add", "enrich", "glob_of", "listed", "remove"]
