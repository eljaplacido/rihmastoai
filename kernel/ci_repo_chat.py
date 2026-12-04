"""Ask Rihma which GitHub repository a project's CI is read from (FR-HLT2), by rule.

- "why is CI not measured?", "which GitHub repo is this?", "read CI from acme/shop": the repository followed from
  the project's folder; else the repositories the signed-in GitHub account sees that have the project's name
  (kernel/checks/ci_repo_match.py), the one exact match proposed (``set_ci_repo``, run once after), several listed to
  choose from, none said with why (gh not installed, not signed in, no repository with that name) and what to do;
- "CI of all projects", "which projects have no CI repo?": each project's CI check and its repository, or the match
  found for it, with the first one proposed.

kernel/ask_do_verbs.py ``ci_read`` ("read the CI checks from GitHub") comes here when no repository is followed.
"""

from __future__ import annotations

import re
from typing import Any

WHY_CI = re.compile(r"\bwhy\b[^?.!]{0,30}\b(?:ci|pipeline|automatic checks)\b[^?.!]{0,30}\bnot\s+measured\b|"
                    r"\b(?:which|what)\s+(?:github\s+)?repo(?:sitory)?\b[^?.!]{0,40}\b(?:is|for|of|does)\b|"
                    r"\bci\s+repo(?:sitory)?\b", re.I)
SET = re.compile(r"\b(?:read|use|take)\s+(?:the\s+)?(?:ci|automatic checks|checks)\s+from\s+(?:github\s+)?"
                 r"(?P<repo>[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100})\b", re.I)
ALL = re.compile(r"\bci\b[^?.!]{0,20}\b(?:of\s+)?(?:all|every)\s+projects?\b|\b(?:which|what)\s+projects?\b[^?.!]{0,30}"
                 r"\bno\s+(?:ci|github)\s+repo", re.I)
CONTROL = "ci_repo_set"


def _ci_key(project: Any) -> str:
    from kernel.checks import store as cstore

    return next((k for k, e in sorted(cstore.enabled(project).items()) if e.get("kind") == "ci"), "ci")


def _route(project: Any) -> str:
    return f"#/p/{project.pid}/checks?explain={_ci_key(project)}"


def for_project(factory: Any, project: Any, persona: str, repo: str | None = None) -> dict[str, Any]:
    """The repository the project's CI is read from, or the one to name (proposed when one fits)."""
    from kernel.checks import ci_repo_match
    from kernel.health_ops import offered, out, propose, title

    key = _ci_key(project)
    if repo:
        made = [propose(factory, "set_ci_repo", {"check": key, "repo": repo, "how": "named in Ask Rihma",
                                                 "project": project.pid}, persona=persona, project=project,
                        summary=f"Read {title(project)}'s automatic checks from {repo}")]
        return offered(f"The CI check reads {repo} from now on and runs once.", made, _route(project), CONTROL)
    m = ci_repo_match.matches(project)
    if m["followed"]:
        return out(f"{title(project)}'s CI is read from GitHub {m['followed']}. "
                   "Run it again on Health to read its latest runs.", _route(project), CONTROL)
    if m["proposed"]:
        made = [propose(factory, "set_ci_repo", {"check": key, "repo": m["proposed"], "how": "matched by name",
                                                 "project": project.pid}, persona=persona, project=project,
                        summary=f"Read {title(project)}'s automatic checks from {m['proposed']}")]
        return offered(f"No repository is followed from {title(project)}'s folder, so its CI is not measured. "
                       f"GitHub has one repository with its name: {m['proposed']}.", made, _route(project), CONTROL)
    if m["matches"]:
        names = ", ".join(f"{x['repo']} ({'same name' if x['how'] == 'name' else 'similar name'})"
                          for x in m["matches"][:6])
        return out(f"No repository is followed from {title(project)}'s folder, so its CI is not measured. Several "
                   f"could be it: {names}. Say \"read CI from <owner/name>\", or choose one on Explain.",
                   _route(project), CONTROL)
    return out(f"No repository is followed from {title(project)}'s folder, so its CI is not measured, and none "
               f"was found by its name ({m['why'] or 'none matched'}). Name it: say \"read CI from <owner/name>\", "
               "or type it on Explain.", _route(project), CONTROL)


def every(factory: Any, persona: str) -> dict[str, Any]:
    """Each project's CI repository, or what is missing, worst first."""
    from kernel.checks import ci_repo_match
    from kernel.health_ops import offered, out, propose, title

    lines: list[str] = []
    made: list[tuple[dict[str, Any] | None, str | None]] = []
    for p in factory.projects():
        if p.pid.startswith("_") or p.meta.get("archived"):
            continue
        m = ci_repo_match.matches(p)
        if m["followed"]:
            lines.append(f"- {title(p)}: {m['followed']}")
            continue
        reason = m["why"] or ("several match" if m["matches"] else "none matched")
        lines.append(f"- {title(p)}: none followed" + (f"; GitHub has {m['proposed']}" if m["proposed"] else
                                                       f" ({reason})"))
        if m["proposed"] and len(made) < 8:      # one proposal per project matched by its name, confirmed together
            made.append(propose(factory, "set_ci_repo", {"check": _ci_key(p), "repo": m["proposed"],
                                                         "how": "matched by name", "project": p.pid},
                                persona=persona, project=p,
                                summary=f"Read {title(p)}'s automatic checks from {m['proposed']}"))
    if not lines:
        return out("No project is live, so no CI is read.", "#/health", "health_map")
    text = "Where each project's CI is read from:\n" + "\n".join(lines)
    return offered(text, made, "#/health", CONTROL) if made else out(text, "#/health", CONTROL)


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    q = " ".join(str(question or "").split())
    if not q:
        return None
    if ALL.search(q):
        return every(factory, persona)
    if project is None or project.pid.startswith("_"):
        return None
    if (m := SET.search(q)) is not None:
        return for_project(factory, project, persona, m.group("repo"))
    return for_project(factory, project, persona) if WHY_CI.search(q) else None


__all__ = ["answer", "every", "for_project"]
