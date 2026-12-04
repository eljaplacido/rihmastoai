"""Every place a project's users talk, found and joined with what is connected (FR-SIG1, FB-0015).

``detect(factory, project)`` is what Rihma offers on the Square and in Ask Rihma ("where do my users tell me
things?"): the finds in the project's committed tree (kernel/signal_detect.py), and the places Rihmasto itself
holds: the repository's GitHub issues (its origin, kernel/project_origin.py), the reports testers filed on Try it,
a feedback chat on its website (kernel/embeds.py), its real incidents, and, on Rihmasto's own project, Rihmasto's
feedback loop. Each find carries what is connected now (kernel/signal_sources.py): the source's id and state.

``applies`` says which families a project should hear from, by its kind (kernel/profiles.py) and what it runs: a
game or a web service should hear from the people using it and from testers; anything with a repository can have
an issue tracker; what runs should report its errors. A family that applies and has nothing is a gap the Square
says, with how to start listening; one that does not apply is said as such, never as missing.

A person may say a find is not where users talk (``Not here``, kernel/signal_find_dismiss.py): it reads
``dismissed``, never proposed again until someone connects it. ``detect(..., fresh=True)`` (Look again) forgets what
is kept about the project's revision and finds first, so a place added since is found at once (FR-SIG1-AC-12). The
project's own Telegram feedback chat and doorbells are finds too (kernel/signal_inbox.py), and a detected Telegram
group or website form reads collected once one of those is (kernel/signal_held.py, FR-SIG1-AC-11).

Reading only.
"""

from __future__ import annotations

import threading
import time
from typing import Any

from kernel import signal_detect as sd

USERS = ("web_service", "mobile_prototype", "game", "agentic_workflow", "integration")
TESTED = ("web_service", "mobile_prototype", "game", "agentic_workflow")
RUNS = ("web_service", "agentic_workflow", "ops_agent", "integration", "data_pipeline", "ml_pipeline",
        "mobile_prototype")
KEEP_S = 5.0   # one page asks for the same project's finds several times (its scorecard columns, then cells)
_kept: dict[tuple[str, str], tuple[float, dict[str, Any]]] = {}
_lock = threading.Lock()
OWN_FILES = ("kernel/canon.py", "kernel/signals.py", "cockpit/server.py")


def own(project: Any, t: sd.Tree | None = None) -> bool:
    """Whether the project is Rihmasto's own code: its tree holds Rihmasto's kernel and cockpit."""
    t = t if t is not None else sd.tree(project)
    return t is not None and all(f in t.blobs for f in OWN_FILES)


def _github(project: Any) -> tuple[list[dict[str, Any]], str]:
    """The repository's GitHub issues as a find; else none, and why there is no GitHub repository to read."""
    from kernel import project_origin

    try:
        gh = project_origin.github_repo(project)
    except (OSError, ValueError, KeyError):
        return [], "Rihma could not tell where its code comes from"
    if not gh.get("slug"):
        return [], str(gh.get("why") or "it has no GitHub repository Rihma knows of")
    return [sd.proposal(f"github:{gh['slug']}", "issues", "github_issues", f"the GitHub issues of {gh['slug']}",
                        gh["slug"], why="read with the GitHub command line's own sign-in once connected; how many "
                        "issues there are is known after the first read")], ""


def _incidents(factory: Any, project: Any, is_own: bool) -> list[dict[str, Any]]:
    from kernel import signal_adapters as sa

    real, left = sa.incidents(factory, project, {"own": is_own})
    if not real:
        return []
    return [sd.proposal("incidents", "errors", "incidents", "Rihmasto's incidents that are real failures",
                        "heal/incidents", count=len(real), own=is_own,
                        said=f"{len(real)} real ({sum(1 for r in real if r['status'] == 'open')} open); "
                             f"{left} set-up gaps left out (Health keeps those)",
                        samples=[r["text"][:140] for r in real[:3]])]


def _kept_here(factory: Any, project: Any) -> list[dict[str, Any]]:
    """The reports testers filed on Try it and a feedback chat on its website: kept by Rihmasto already."""
    from kernel import embeds
    from kernel import signal_adapters as sa

    out = []
    tried = sa.tryit(project)
    if tried:
        out.append(sd.proposal("tryit", "testers", "tryit", "the reports testers filed on Try it", "Try it",
                               how="built_in", count=len(tried), said=f"{len(tried)} reports kept by Rihmasto",
                               samples=[r["text"][:140] for r in tried[:3]]))
    chats = [e for e in embeds.embeds(factory) if e.get("project") == project.pid and e.get("kind") == "feedback"
             and e.get("state", "active") == "active"]
    if chats:
        out.append(sd.proposal("embed", "people", "embed", "the Rihmasto feedback chat on its website",
                               chats[0]["id"], how="built_in", said=f"{len(chats)} feedback chat(s); what people say "
                               "in it arrives as a change"))
    return out


def _own_loop(factory: Any) -> list[dict[str, Any]]:
    from kernel import feedback_loop

    items = feedback_loop.items(factory)
    waiting = sum(1 for i in items if i["state"] in ("received", "being fixed"))
    return [sd.proposal("rihmasto", "rihmasto", "rihmasto_feedback", "Rihmasto's feedback loop", "heal/feedback.json",
                        count=len(items), said=f"{len(items)} reports about Rihmasto ({waiting} open)",
                        samples=[str(i.get("words") or "")[:140] for i in items[:3]])]


def _held(factory: Any, project: Any, is_own: bool) -> list[dict[str, Any]]:
    """What Rihmasto holds about the project already: its incidents, testers' reports and feedback chats."""
    return [*_incidents(factory, project, is_own), *_kept_here(factory, project),
            *(_own_loop(factory) if is_own else [])]


def applies(project: Any, finds: list[dict[str, Any]], has_code: bool, is_own: bool) -> dict[str, bool]:
    """Which families the project should hear from (a find always makes its family apply)."""
    from kernel.deliver import in_production

    profile = project.meta.get("profile") or ""
    adopted = project.read("adopted.json", {}) or {}
    live = bool(adopted.get("base_url")) or in_production(project)
    have = {f["family"] for f in finds}
    return {"people": profile in USERS or live or "people" in have,
            "testers": profile in TESTED or "testers" in have,
            "issues": has_code or "issues" in have,
            "chat": "chat" in have,
            "errors": profile in RUNS or live or "errors" in have,
            "rihmasto": is_own}


def forget(project: Any = None) -> None:
    """Forget the finds kept (after a connect, a read or a stop, so the next page reads them anew)."""
    with _lock:
        for k in [k for k in _kept if project is None or k[1] == project.pid]:
            _kept.pop(k, None)


def detect(factory: Any, project: Any, fresh: bool = False) -> dict[str, Any]:
    """The project's finds, joined with its connected sources, and the families it should hear from (kept for a
    few seconds, so one page's several reads of them read once); ``fresh``: looked at again, nothing kept used."""
    key = (str(factory.home), project.pid)
    if fresh:
        sd.forget(project)
        forget(project)
    with _lock:
        got = _kept.get(key)
        if got and time.monotonic() - got[0] < KEEP_S:
            return got[1]
    out = _detect(factory, project)
    with _lock:
        _kept[key] = (time.monotonic(), out)
    return out


def _pushed(factory: Any, project: Any) -> list[dict[str, Any]]:
    """The project's feedback chat and doorbells (kernel/signal_inbox.py): finds a push fills."""
    from kernel import signal_inbox

    return signal_inbox.finds(factory, project)


def _covered(project: Any, f: dict[str, Any]) -> dict[str, Any] | None:
    """The push-fed source that answers a detected Telegram group or website form (kernel/signal_held.py)."""
    from kernel import signal_held

    return signal_held.covers(project, f["key"]) if f["key"] in signal_held.COVERS else None


def _mark(project: Any, finds: list[dict[str, Any]], connected: dict[str, dict[str, Any]],
          dismissed: dict[str, Any]) -> None:
    """Each find's source and state: collected (or the push-fed source that answers it), kept by Rihmasto, said Not
    here (with who and why), else found."""
    for f in finds:
        s = connected.get(f["key"]) or _covered(project, f)
        f["source"] = s["id"] if s else None
        if s:
            f["state"] = s["state"]
        elif f["how"] == "built_in":
            f["state"] = "built_in"
        elif f["key"] in dismissed:
            f["state"], f["dismissed"] = "dismissed", dismissed[f["key"]]
        else:
            f["state"] = "found"


def _detect(factory: Any, project: Any) -> dict[str, Any]:
    from kernel import signal_sources as ss

    t, tree_found = sd.tree_finds(project)
    is_own = own(project, t)
    finds = [dict(f) for f in tree_found]
    gh, no_github = _github(project) if t is not None else ([], "")
    finds += gh + _held(factory, project, is_own) + _pushed(factory, project)
    connected = {s["key"]: s for s in ss.sources(project)}
    _mark(project, finds, connected, ss._book(project).get("dismissed") or {})
    # a source connected earlier whose find is gone (the file moved) is still listed, said as such
    seen = {f["key"] for f in finds}
    for s in connected.values():
        if s["key"] not in seen:
            finds.append({**{k: s.get(k) for k in ("key", "family", "adapter", "label", "where")}, "how": "connectable",
                          "count": None, "said": "no longer found where it was connected", "samples": [], "why": "",
                          "steps": [], "source": s["id"], "state": s["state"], "gone": True})
    return {"project": project.pid, "title": project.meta.get("title") or project.pid,
            "profile": project.meta.get("profile"), "revision": t.sha if t is not None else None, "own": is_own,
            "has_code": t is not None, "finds": finds, "applies": applies(project, finds, t is not None, is_own),
            "no_github": no_github}


def find(factory: Any, project: Any, key: str) -> dict[str, Any] | None:
    return next((f for f in detect(factory, project)["finds"] if f["key"] == key), None)


__all__ = ["applies", "detect", "find", "forget", "own"]
