"""The repository behind a project, for the checks that read a forge (CI runs, branch protection, issues).

A thin door onto kernel/project_origin.py, which follows the project's folder to its own origin: an adopted
folder cloned from GitHub says GitHub ``owner/name`` even though Rihmasto's mirror of it points at the folder. When
there is no GitHub repository behind it (an ssh host such as ``build-server:tools``, a folder with no remote), the
answer says why in words a person can act on, and a check is then not measured with that reason, never guessed.
"""

from __future__ import annotations

from typing import Any

from kernel import project_origin


def repo_of(project: Any) -> dict[str, Any]:
    """``{"slug": "owner/name", "url", "source"}``, or ``{"slug": None, "why", ...}`` when there is none."""
    return project_origin.github_repo(project)


__all__ = ["repo_of"]
