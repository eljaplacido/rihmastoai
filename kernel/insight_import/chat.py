"""Ask Rihma about insights from elsewhere (FR-INS3, FR-INS4), by rule from the records: guide, don't describe.

It sits in kernel/assistant_chain.py before Insights' lenses and the Square (whose "read … notes again" and "stop
reading" would otherwise take a feed's questions). It answers only questions that name insights or ideas with
"from elsewhere", a feed, a source, an import or a push, or an ``IN-``/``IF-`` id:

- **what came in**: per project, how many wait to be vetted, from which feeds, the oldest wait, the likely
  duplicates; a feed not read now says why; Rihma's next step (vet the oldest batch, dismiss the duplicates);
- **where do they come from**: each feed, how it was read, its scope (this project or all projects);
- **add a feed**: a folder (``import insights from <folder>``), a folder on a machine (``… from <path> on
  <machine>``), a git repository (``follow <address> for insights``), a push feed (``how can a tool push
  insights?``), for this project or for all projects; refused paths and personas said with the reason;
- **read**, **stop**, **accept** (as changes or questions), **dismiss** (with a reason, or the duplicates), **send**
  an unrouted item to a project, **revoke** a push token, and **import this insight: …** (a paste).

Every act is one proposal of ``OPS`` that the person confirms; Ask Rihma never writes. A push token is never shown
in chat: Take me there opens it beside its feed, where it is shown once.
"""

from __future__ import annotations

import re
from typing import Any

from kernel.insight_import import PLATFORM, holder, view
from kernel.insight_import import feeds as kfeeds

# op -> (label, method, path template, the arguments it needs, the arguments it sends, the map's control)
OPS: dict[str, tuple[str, str, str, tuple[str, ...], tuple[str, ...], str]] = {
    "add_insight_feed": ("Add a source of insights from elsewhere", "POST", "/api/insight-feeds", ("kind",),
                         ("project", "kind", "label", "path", "machine", "address", "ref", "url", "token_env",
                          "schedule"), "insights_in_feed_add"),
    "read_insight_feed": ("Read a source of insights now", "POST", "/api/insight-feeds/{feed}/read", ("feed",),
                          ("project",), "insights_in_feed_read"),
    "stop_insight_feed": ("Stop a source of insights", "POST", "/api/insight-feeds/{feed}/stop", ("feed",),
                          ("project",), "insights_in_feed_stop"),
    "revoke_insight_token": ("Revoke a push token", "POST", "/api/insight-feeds/{feed}/token/revoke",
                             ("feed", "token"), ("project", "token"), "insights_in_token_revoke"),
    "accept_insights": ("Accept insights as changes", "POST", "/api/projects/{pid}/insights-in/accept", ("ids",),
                        ("ids", "as"), "insights_in_accept"),
    "dismiss_insights": ("Dismiss insights", "POST", "/api/insights-in/dismiss", ("ids", "reason"),
                         ("project", "ids", "reason", "note"), "insights_in_dismiss"),
    "paste_insights": ("Import an insight you pasted", "POST", "/api/projects/{pid}/insights-in/paste", ("text",),
                       ("text", "format"), "insights_in_paste"),
    "route_insights": ("Send insights to a project", "POST", "/api/insights-in/route", ("ids", "project"),
                       ("ids", "project"), "insights_in_route"),
}
_ABOUT = r"(insights?|ideas?|improvement ideas?|analys[ie]s)"
_WHERE = r"(from elsewhere|feeds?|sources?|imports?|imported|push(ed|es|ing)?|offer(ed|s)?)"
TOPIC = re.compile(rf"\b{_ABOUT}\b.{{0,60}}\b({_WHERE}|come from|duplicates?)\b|\b({_WHERE}|duplicates?)\b.{{0,40}}"
                   rf"\b{_ABOUT}\b|\bfrom elsewhere\b|"
                   r"\b(IN-\d{4,6}|IF-\d{1,5})\b|\binsight feed|\b(notes|research|monitoring|analysis) feed\b|"
                   r"\bwaiting to be vetted\b|\bto vet\b", re.I)
IIDS = re.compile(r"\bIN-\d{4,6}\b")
FID = re.compile(r"\bIF-\d{1,5}\b")
TOKEN_ID = re.compile(r"\bXI-[0-9a-f]{6}\b", re.I)
ACCEPT = re.compile(r"\b(accept|take|file)\b", re.I)
DISMISS = re.compile(r"\b(dismiss|drop|reject|ignore)\b", re.I)
ROUTE = re.compile(r"\b(send|route|move)\b.{0,80}\bto\b", re.I)
STOP = re.compile(r"\b(stop|pause|disconnect)\b", re.I)
REVOKE = re.compile(r"\brevoke\b", re.I)
READ = re.compile(r"\b(read|fetch|pull|refresh|check)\b.{0,40}\b(now|again|feeds?|IF-\d+)\b", re.I)
PUSH = re.compile(r"\bpush(ing)?\b|\btoken\b", re.I)
ADD = re.compile(r"\b(import|connect|follow|add|point|read|watch)\b.{0,80}\b(from|folder|repo(sitory)?|feed|"
                 r"source|address|endpoint)\b", re.I)
WHERE_FROM = re.compile(r"\b(where do|where does|which|what|list)\b.{0,40}\b(come from|feeds?|sources?)\b", re.I)
PASTE = re.compile(r"\bimport this (insight|idea)\s*:?\s*(?P<text>.+)", re.I | re.S)
ALL = re.compile(r"\b(all|every) (my |the |of my )?projects\b|\bplatform[- ]wide\b", re.I)
PATH = re.compile(r"\"(?P<q>[^\"]{2,300})\"|(?P<p>(?:[A-Za-z]:[\\/]|~/|/)[^\s\"']{1,300})")
GIT = re.compile(r"(?P<a>https://\S+?\.git|ssh://\S+|[\w.-]+@[\w.-]+:[\w./~-]+)\b")
HTTPS = re.compile(r"https://[^\s\"']+")
REASONS = (("duplicate", r"duplicate|same as|twice"), ("not_now", r"not now|later|not yet"),
           ("wrong_project", r"wrong project|another project|not this project"),
           ("not_true", r"not true|wrong|false|incorrect"))


def _out(text: str, pid: str | None, propose: list[Any]) -> dict[str, Any]:
    route = f"#/p/{pid}/insights" if pid and pid != PLATFORM else "#/insights"
    take = {"action": "open", "args": {"route": route, "control": "insights_in"}, "why": "Take me there",
            "project": None if not pid or pid == PLATFORM else pid}
    return {"answer": text, "navigate": {"route": route, "control": "insights_in"},
            "propose": [p for p in propose if p] + [take], "dropped": [], "sources": [], "by": "rule",
            "matches": ["insights_in"]}


def _propose(factory: Any, op: str, args: dict[str, Any], persona: str, project: Any, summary: str = "") -> Any:
    from kernel.assistant_ops import proposal

    return proposal(factory, op, args, persona=persona, project=project, summary=summary or None)


def _where(factory: Any, question: str, project: Any) -> str:
    """The holder a question is about: all projects when it says so (or none is open), else the open project."""
    from kernel.assistant_howto import named_project

    named = named_project(factory, question, None if project is None else project.pid)
    if named is not None:
        return named.pid
    if ALL.search(question) or project is None or project.pid.startswith("_"):
        return PLATFORM
    return project.pid


def _args(pid: str, **kw: Any) -> dict[str, Any]:
    return {**kw, **({} if pid == PLATFORM else {"project": pid})}


def _feed_named(factory: Any, pid: str, question: str) -> dict[str, Any] | None:
    fs = kfeeds.feeds(holder(factory, pid, create=False)) if pid else []
    fid = FID.search(question)
    if fid:
        return next((f for f in fs if f["id"] == fid.group(0)), None)
    words = {w for w in re.findall(r"[a-z0-9]{4,}", question.lower())} - {"feed", "feeds", "insights", "read",
                                                                         "stop", "reading", "source", "from"}
    hits = [f for f in fs if words & set(re.findall(r"[a-z0-9]{4,}", str(f.get("label") or "").lower()))]
    return hits[0] if len(hits) == 1 else None


# -- answers ------------------------------------------------------------------------------------------------------

def _across_answer(factory: Any) -> dict[str, Any]:
    got = view.across(factory)
    rows = [r for r in got["projects"] if r["unvetted"]]
    if not rows:
        return _out("Nothing from elsewhere waits to be vetted in any project.", None, [])
    said = "; ".join(f"{r['title'] or r['project']}: {r['unvetted']} to vet" + (
        f", {r['unreachable']} feed not read now" if r["unreachable"] else "") for r in rows[:6])
    return _out(f"{got['unvetted']} insights from elsewhere wait to be vetted. {said}.", None, [])


def _by_feed(v: dict[str, Any]) -> list[str]:
    """Each feed's label with how many of its items wait to be vetted."""
    labels = v.get("feed_labels") or {f["id"]: f.get("label") or f["id"] for f in v["feeds"]}
    by: dict[str, int] = {}
    for i in v["items"]:
        if i["state"] == "unvetted":
            by[i["feed"]] = by.get(i["feed"], 0) + 1
    return [f"{labels.get(k, k)} ({n})" for k, n in by.items()]


def came_in(factory: Any, pid: str, persona: str, project: Any) -> dict[str, Any]:
    if pid == PLATFORM and project is None:
        return _across_answer(factory)
    v = view.project_view(factory, pid)
    c = v["counts"]
    names = _by_feed(v)
    parts = [f"{c['unvetted']} to vet" + (f" from {', '.join(names)}" if names else "")]
    if c["likely_duplicates"]:
        parts.append(f"{c['likely_duplicates']} likely duplicates")
    if v["oldest_wait_h"]:
        parts.append(f"the oldest waits {v['oldest_wait_h']:.0f} h")
    parts += [f"{f['label']} is {f['read']['said'][0].lower()}{f['read']['said'][1:]}" for f in v["feeds"]
              if f["read"]["state"] == "not_read_now"]
    propose = [_propose(factory, p["op"], p["args"], persona, project, p["said"]) for p in v["proposals"] if p["op"]]
    return _out("; ".join(parts) + ".", pid, propose)


def where_from(factory: Any, pid: str, persona: str, project: Any) -> dict[str, Any]:
    v = view.project_view(factory, pid)
    if not v["feeds"]:
        return _out("No feed brings insights here yet. Point Rihmasto at a folder of notes, a repository or another "
                    "tool's endpoint, or let a tool push with a token.", pid, [])
    scope = "for all projects" if pid == PLATFORM else "this project's own"
    said = "; ".join(f"{f['id']} {f['label']} ({f['kind']}, {scope}{', ' + f['sends'] if f.get('sends') else ''}): "
                     f"{f['read']['said']}" for f in v["feeds"])
    propose = [_propose(factory, p["op"], p["args"], persona, project, p["said"]) for p in v["proposals"]
               if p["op"] == "read_insight_feed"]
    return _out(said + ".", pid, propose)


def _add_args(factory: Any, q: str) -> dict[str, Any] | None:
    from kernel import machines

    git = GIT.search(q)
    if git and re.search(r"\b(follow|repo|repository|git)\b", q, re.I):
        return {"kind": "git", "address": git.group("a").rstrip(".,"), "label": "Repository of insights"}
    url = HTTPS.search(q)
    if url and re.search(r"\b(endpoint|pull|url|address)\b", q, re.I):
        return {"kind": "https", "url": url.group(0).rstrip(".,"), "label": "Insights endpoint"}
    p = PATH.search(q)
    if not p:
        return None
    path = (p.group("q") or p.group("p")).rstrip(".,")
    on = re.search(r"\bon (?:the )?([a-z0-9][a-z0-9._-]{0,40})\b", q[p.end():], re.I)
    m = machines.get(factory, on.group(1)) if on else None
    if m is not None:
        return {"kind": "machine", "machine": m["name"], "path": path, "label": f"Folder on {m['name']}"}
    return {"kind": "folder", "path": path, "label": "Notes folder"}


def add_answer(factory: Any, q: str, pid: str, persona: str, project: Any) -> dict[str, Any] | None:
    args = {"kind": "push", "label": "Pushed insights"} if PUSH.search(q) else _add_args(factory, q)
    if args is None:
        return None
    why = kfeeds.may_add(factory, args["kind"], persona, args.get("address", ""), pid)
    if why:
        return _whose(pid, persona, why)
    if args["kind"] == "folder":
        from kernel import source_guard

        try:
            source_guard.check_folder(args["path"], persona, factory.home)
        except (PermissionError, ValueError) as exc:
            return _out(f"Rihmasto cannot read that folder: {exc}.", pid, [])
    scope = "for all projects (each item routed by its project:)" if pid == PLATFORM else "for this project"
    how = {"push": "A tool POSTs JSON or Markdown to /i/v1/insights with a token made for this feed; the token is "
                   "shown once beside the feed (Take me there), never in chat.",
           "machine": "It is read over sftp with your own ssh configuration, every morning and when you press Read "
                      "now."}.get(args["kind"], "It is read now, then every morning at 06:00.")
    p = _propose(factory, "add_insight_feed", _args(pid, **args), persona, project)
    return _out(f"A {args['kind']} feed {scope}. {how} What arrives waits unvetted until you accept it.", pid, [p])


def _ids_answer(factory: Any, q: str, pid: str, persona: str, project: Any) -> dict[str, Any] | None:
    ids = IIDS.findall(q)
    if ROUTE.search(q) and ids:
        from kernel.assistant_howto import named_project

        to = named_project(factory, q, None)
        if to is None:
            return _out("Name the project to send them to.", PLATFORM, [])
        p = _propose(factory, "route_insights", {"ids": ids, "project": to.pid}, persona, project)
        return _out(f"Send {', '.join(ids)} to {to.meta.get('title') or to.pid}, de-duplicated there.", to.pid, [p])
    if DISMISS.search(q):
        reason = next((r for r, w in REASONS if re.search(w, q, re.I)), "other")
        p = _propose(factory, "dismiss_insights", _args(pid, ids=ids, reason=reason), persona, project)
        return _out(f"Dismiss {', '.join(ids)} ({reason.replace('_', ' ')}): the same content arriving again stays "
                    "out.", pid, [p])
    if ACCEPT.search(q) and pid != PLATFORM:
        as_ = "question" if re.search(r"\bquestions?\b", q, re.I) else "change"
        p = _propose(factory, "accept_insights", {"ids": ids, "as": as_}, persona, holder(factory, pid))
        return _out(f"Accept {', '.join(ids)} as {as_}s: each is filed and triaged by rule, a change request "
                    "waits on a business decision.", pid, [p])
    return None


def _names(personas: Any) -> str:
    return ", ".join(p.replace("_", " ") for p in personas)


def _whose(pid: str, persona: str, why: str) -> dict[str, Any]:
    return _out(f"I cannot propose that as {persona.replace('_', ' ')}: {why}. Ask them, or switch persona.", pid, [])


def _dups_answer(factory: Any, pid: str, persona: str, project: Any) -> dict[str, Any]:
    v = view.project_view(factory, pid)
    p = next((x for x in v["proposals"] if x["op"] == "dismiss_insights"), None)
    if p is None:
        return _out("No unvetted insight looks like a duplicate here.", pid, [])
    return _out(f"{p['said']}: {', '.join(p['args']['ids'][:10])}.", pid,
                [_propose(factory, p["op"], p["args"], persona, project, p["said"])])


def _revoke_answer(factory: Any, token: str, feed: dict[str, Any], pid: str, persona: str,
                   project: Any) -> dict[str, Any]:
    from kernel import machines

    if persona not in machines.editors(factory):
        return _whose(pid, persona, "revoking a push token is " + _names(machines.editors(factory)) + "'s act")
    args = _args(pid, feed=feed["id"], token="XI-" + token[3:].lower())
    return _out(f"Revoke {args['token']} of {feed['id']} at once.", pid,
                [_propose(factory, "revoke_insight_token", args, persona, project)])


def _stop_answer(factory: Any, feed: dict[str, Any] | None, pid: str, persona: str, project: Any) -> dict[str, Any]:
    if feed is None:
        return where_from(factory, pid, persona, project)
    why = kfeeds.may_add(factory, feed["kind"], persona, str((feed.get("where") or {}).get("address") or ""), pid)
    if why:
        return _whose(pid, persona, "stopping it is the same act as adding it: " + why)
    return _out(f"Stop {feed['id']} {feed['label']}: its items stay, its automation pauses"
                + (", its tokens are revoked." if feed["kind"] == "push" else "."), pid,
                [_propose(factory, "stop_insight_feed", _args(pid, feed=feed["id"]), persona, project)])


def _read_answer(factory: Any, feed: dict[str, Any] | None, pid: str, persona: str, project: Any) -> dict[str, Any]:
    targets = [feed] if feed else [f for f in kfeeds.feeds(holder(factory, pid, create=False))
                                   if f.get("state") == "active" and f["kind"] in kfeeds.READ_KINDS]
    if not targets:
        return where_from(factory, pid, persona, project)
    return _out("Read now: " + ", ".join(f"{f['id']} {f['label']}" for f in targets) + ".", pid,
                [_propose(factory, "read_insight_feed", _args(pid, feed=f["id"]), persona, project)
                 for f in targets[:5]])


def _feed_answer(factory: Any, q: str, pid: str, persona: str, project: Any) -> dict[str, Any] | None:
    feed = _feed_named(factory, pid, q)
    token = TOKEN_ID.search(q)
    if REVOKE.search(q) and token and feed is not None:
        return _revoke_answer(factory, token.group(0), feed, pid, persona, project)
    if STOP.search(q):
        return _stop_answer(factory, feed, pid, persona, project)
    if READ.search(q) or (feed is not None and re.search(r"\bread\b", q, re.I)):
        return _read_answer(factory, feed, pid, persona, project)
    return None


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """The answer about insights from elsewhere, or None when the question is not this area's."""
    q = str(question or "")
    pasted = PASTE.search(q)
    if pasted and project is not None and not project.pid.startswith("_"):
        p = _propose(factory, "paste_insights", {"text": pasted.group("text").strip()[:8000]}, persona, project)
        return _out("Import it as an unvetted insight of this project, attributed to you.", project.pid, [p])
    if not TOPIC.search(q):
        return None
    pid = _where(factory, q, project)
    here = holder(factory, pid, create=False) if pid != PLATFORM else project
    got = _acts(factory, q, pid, persona, here)
    if got:
        return got
    return came_in(factory, pid if project is not None or ALL.search(q) else PLATFORM, persona,
                   project if pid != PLATFORM else None)


def _acts(factory: Any, q: str, pid: str, persona: str, here: Any) -> dict[str, Any] | None:
    """The answer to a question that names an act (on items, duplicates, a feed, where from, adding), else None."""
    got = _ids_answer(factory, q, pid, persona, here) if IIDS.search(q) else None
    if got:
        return got
    if DISMISS.search(q) and re.search(r"\bduplicates?\b", q, re.I):
        return _dups_answer(factory, pid, persona, here)
    got = _feed_answer(factory, q, pid, persona, here)
    if got:
        return got
    if WHERE_FROM.search(q):
        return where_from(factory, pid, persona, here)
    if ADD.search(q) or (PUSH.search(q) and re.search(r"\bhow\b|\bmake\b|\btoken\b", q, re.I)):
        return add_answer(factory, q, pid, persona, here)
    return None


__all__ = ["OPS", "answer"]
