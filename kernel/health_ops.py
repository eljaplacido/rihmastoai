"""Health's acts that Ask Rihma proposes (FR-HLT2): each the same signed request its Health control sends.

op -> (label, method, path template, the arguments it needs, the arguments it sends, the map's control), merged into
kernel/assistant_ops.py in its ``healthacts`` block; kernel/ask_gate.py offers them to the personas that set checks.
``propose`` and ``out`` are the answerers' shared helpers (kernel/secret_chat.py, kernel/ci_repo_chat.py,
kernel/checks_batch_chat.py, kernel/health_acts_chat.py).
"""

from __future__ import annotations

from typing import Any

OPS: dict[str, tuple[str, str, str, tuple[str, ...], tuple[str, ...], str]] = {
    "exclude_secret_path": ("Leave a path out of the secret scan, with why", "POST",
                            "/api/projects/{pid}/checks/secrets/excludes", ("path", "why"), ("path", "why"),
                            "secret_exclude"),
    "revoke_secret_exclusion": ("Read a path in the secret scan again", "POST",
                                "/api/projects/{pid}/checks/secrets/excludes/revoke", ("path", "why"), ("path", "why"),
                                "secret_exclude_revoke"),
    "set_ci_repo": ("Read the automatic checks from a GitHub repository", "POST",
                    "/api/projects/{pid}/checks/{check}/repo", ("check", "repo"), ("repo", "how"), "ci_repo_set"),
    "exclude_check_folder": ("Leave a folder out of a check, with why", "POST",
                             "/api/projects/{pid}/checks/{check}/exclude", ("check", "folder", "reason"),
                             ("folder", "reason", "remove"), "health_exclude_folder"),
    "run_checks": ("Run checks again as one job (followed on Jobs)", "POST", "/api/checks/run", (),
                   ("cause", "failing", "project", "projects", "checks", "pairs", "enable_recommended", "wait"),
                   "health_run_all"),
}


def out(text: str, route: str | None, control: str | None, propose: list[Any] | None = None) -> dict[str, Any]:
    """A rule's answer: its words, where Take me there goes, what it proposes."""
    return {"answer": text, "navigate": {"route": route, "control": control} if route else None,
            "propose": [p for p in propose or [] if p], "dropped": [], "sources": [], "by": "rule",
            "matches": ["health"]}


def propose(factory: Any, op: str, args: dict[str, Any], *, persona: str, project: Any,
            summary: str) -> tuple[dict[str, Any] | None, str | None]:
    """The proposal as Confirm will send it, or (None, why it is not offered to this persona)."""
    from kernel import assistant_ops

    full = {"op": op, **args, "summary": summary}
    why = assistant_ops.check(factory, project, persona, dict(full))
    if why:
        return None, why
    return assistant_ops.proposal(factory, op, args, persona=persona, project=project, summary=summary), None


def offered(text: str, made: list[tuple[dict[str, Any] | None, str | None]], route: str, control: str
            ) -> dict[str, Any]:
    """The answer with what is proposed, or why nothing is: whose act it is."""
    props = [p for p, _ in made if p]
    whys = [w for p, w in made if not p and w]
    if props:
        names = "; ".join(str(p["args"].get("summary")) for p in props)
        return out(f"{text} I propose, by rule: {names}. Nothing is done yet: it runs when you confirm it below, "
                   "signed with your name.", route, control, props)
    if whys:
        return out(f"{text} I cannot propose it here: {whys[0]}.", route, control)
    return out(text, route, control)


def title(project: Any) -> str:
    """The project's title, else its id."""
    from kernel.ask_records import _title

    return _title(project)


__all__ = ["OPS", "offered", "out", "propose", "title"]
