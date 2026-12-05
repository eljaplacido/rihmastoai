"""Feeds of insights from elsewhere (FR-INS3, FR-INS4): who may add which, adding one, stopping one, and the
daily automation that reads it.

A feed (``IF-<n>``) is kept in its holder's records (``insight_feeds.json``: a project's, or Rihmasto's own for a
feed of all projects). Kinds with a reader (``folder``, ``machine``, ``git``, ``https``) are read at once when
added and then by an automation (action ``collect_insights``, daily at 06:00 or hourly, with the person's rights;
it shows in Automations as what runs where). ``push``, ``agent`` and ``paste`` arrive: they have no reader.

Who may add (proportional governance, C14 of the build plan):

- a folder on this machine, or a git repository over https: whoever may have the cockpit read a folder
  (kernel/source_guard.py ``READERS``);
- a folder on a listed machine, or a git repository over ssh on a listed machine: a developer or IT
  (kernel/machine_ssh.py ``may_use``: a per-project use of a machine already registered);
- an https pull, a git repository over ssh to a host not on the list, and push tokens: the machines list's editors
  (``machines.editors``: a developer or IT working alone, IT in a team), being connections of the whole home;
- a feed for all projects: the machines list's editors, whatever its kind.

Stopping a feed takes the same rights as adding it; it pauses its automation, keeps its items and revokes its
push tokens. Adding the same source again resumes the stopped feed and its own automation. The ledger names ids,
kinds and counts only, never a path, an address or a token.
"""

from __future__ import annotations

import contextlib
from typing import Any

from kernel.insight_import import FEEDS, PLATFORM, FeedRefused, holder, signer
from kernel.store import updating_json

READ_KINDS = ("folder", "machine", "git", "https")
KINDS = (*READ_KINDS, "push", "agent", "paste")
ADDED = ("folder", "machine", "git", "https", "push")
SCHEDULES = {"daily": {"kind": "schedule", "daily": "06:00"}, "hourly": {"kind": "schedule", "every": "1h"}}
LABEL_MAX = 80
ACTION = {"collect_insights": {"label": "read a feed of insights from elsewhere (Insights)",
                               "personas": ("business_owner", "product_owner", "developer", "it"),
                               "per_project": False}}


def _empty() -> dict[str, Any]:
    return {"n": 0, "feeds": []}


def feeds(project: Any) -> list[dict[str, Any]]:
    if project is None:
        return []
    book = project.read(FEEDS, None) or _empty()
    return [f for f in book.get("feeds", []) if isinstance(f, dict)]


def get(project: Any, fid: str) -> dict[str, Any]:
    found = next((f for f in feeds(project) if f.get("id") == fid), None)
    if found is None:
        raise KeyError(f"no insight feed {fid} on {getattr(project, 'pid', '?')}")
    return found


# -- who may ------------------------------------------------------------------------------------------------------

def _git_transport(factory: Any, address: str) -> tuple[str, str | None]:
    from kernel.insight_import import transport_git

    try:
        got = transport_git.checked(factory, address)
    except (ValueError, Exception):  # noqa: BLE001 - an address it cannot read is the editors', as the safer rule
        return "ssh", None
    return got["transport"], got["machine"]


def who_may_add(factory: Any, kind: str, address: str = "", pid: str | None = None) -> tuple[str, ...]:
    """The personas who may add (and stop) a feed of ``kind`` (``address``: a git feed's) on ``pid``."""
    from kernel import machine_ssh, machines, source_guard
    from kernel.people import PERSONAS

    if kind in ("paste", "agent"):
        return tuple(PERSONAS)
    if not pid or pid == PLATFORM:
        return machines.editors(factory)
    if kind == "folder":
        return tuple(source_guard.READERS)
    if kind == "machine":
        return machine_ssh.USERS
    if kind == "git":
        transport, machine = _git_transport(factory, address)
        if transport == "https":
            return tuple(source_guard.READERS)
        return machine_ssh.USERS if machine else machines.editors(factory)
    return machines.editors(factory)


def may_add(factory: Any, kind: str, persona: str, address: str = "", pid: str | None = None) -> str | None:
    """None when ``persona`` may add a feed of ``kind``; else whose act it is, in words."""
    allowed = who_may_add(factory, kind, address, pid)
    if persona in allowed:
        return None
    whose = ", ".join(p.replace("_", " ") for p in allowed)
    return f"adding {'a feed for all projects' if not pid or pid == PLATFORM else f'a {kind} feed'} is {whose}'s act"


# -- the source a feed reads, checked ------------------------------------------------------------------------------

def _text(fields: dict[str, Any], key: str, limit: int) -> str:
    value = fields.get(key)
    if value is None:
        return ""
    if not isinstance(value, str) or len(value) > limit:
        raise ValueError(f"{key} is text of at most {limit} characters")
    return value.strip()


def _folder(factory: Any, fields: dict[str, Any], persona: str) -> dict[str, Any]:
    from kernel import source_guard

    try:
        top = source_guard.check_folder(_text(fields, "path", 500), persona, factory.home)
    except PermissionError as exc:
        raise FeedRefused(str(exc)) from exc
    return {"path": str(top)}


def _machine(factory: Any, fields: dict[str, Any]) -> dict[str, Any]:
    from kernel import machine_ssh

    try:
        m = machine_ssh.machine_for_read(factory, _text(fields, "machine", 41))
        return {"machine": m["name"], "path": machine_ssh.sftp_path(_text(fields, "path", 240))}
    except machine_ssh.RemoteRefused as exc:
        raise ValueError(str(exc)) from exc


def _git(factory: Any, fields: dict[str, Any]) -> dict[str, Any]:
    from kernel.insight_import import transport_git
    from kernel.insight_import.transport import FeedUnread

    try:
        got = transport_git.checked(factory, _text(fields, "address", 300))
    except FeedUnread as exc:
        raise ValueError(exc.why) from exc
    ref, path = _text(fields, "ref", 100) or "HEAD", _text(fields, "path", 200).strip("/")
    if not transport_git.REF.match(ref) or ref.startswith("-") or not transport_git.SUBDIR.match(path) \
            or path.startswith("-"):
        raise ValueError("a ref and a folder are letters, digits and . _ / -, not starting with '-'")
    return {"address": got["address"], "ref": ref, "path": path, "transport": got["transport"],
            "machine": got["machine"]}


def _https(factory: Any, fields: dict[str, Any]) -> dict[str, Any]:
    from urllib.parse import urlsplit

    from kernel import machines
    from kernel.insight_import.transport import TOKEN_ENV, TOKEN_FIX, FeedUnread, outward

    url, env = _text(fields, "url", 400), _text(fields, "token_env", 64)
    if not machines.HTTPS_ADDRESS.match(url):
        raise ValueError("an https feed's address is https://host/path, with no user, query or fragment")
    if env and not TOKEN_ENV.match(env):     # never another secret of the cockpit's environment (a proxy's, a key)
        raise ValueError("a feed's token is named by a variable of the feeds' own, RIHMA_FEED_ then capital letters, "
                         f"digits and _ (RIHMA_FEED_NOTES): {TOKEN_FIX}")
    try:
        outward(factory, url)
    except FeedUnread as exc:
        raise FeedRefused(f"{exc.why}") from exc
    host = (urlsplit(url).hostname or "").lower()
    return {"url": url, "token_env": env or None, **({"token_host": host} if env else {})}   # sent there only


def where_of(factory: Any, kind: str, fields: dict[str, Any], persona: str) -> dict[str, Any]:
    """The checked source of a new feed (FeedRefused or ValueError with why)."""
    if kind == "folder":
        return _folder(factory, fields, persona)
    if kind == "machine":
        return _machine(factory, fields)
    if kind == "git":
        return _git(factory, fields)
    if kind == "https":
        return _https(factory, fields)
    return {}


def _same(a: dict[str, Any], b: dict[str, Any]) -> bool:
    keys = ("path", "machine", "address", "ref", "url")
    return all(a.get(k) == b.get(k) for k in keys)


# -- add, stop ----------------------------------------------------------------------------------------------------

def _automation(factory: Any, pid: str, feed: dict[str, Any], person: str, persona: str) -> tuple[str | None, str]:
    """The automation that reads the feed (daily or hourly), with the person's rights: (its id, or None and why)."""
    from kernel import automations
    from kernel.canon import DecisionRefused

    trigger = SCHEDULES.get(feed.get("schedule") or "")
    if trigger is None or feed["kind"] not in READ_KINDS:
        return None, "read when asked: no schedule"
    if feed.get("automation"):
        try:
            a = automations.get(factory, feed["automation"])
            if a["state"] == "paused":
                automations.resume(factory, a["id"], person=person, persona=persona)
            if a["state"] in ("paused", "active"):
                return a["id"], ""
        except (DecisionRefused, ValueError, KeyError, PermissionError):
            pass   # removed, or not this person's to resume: a new one is set below
    scope = {"kind": "factory"} if pid == PLATFORM else {"kind": "project", "projects": [pid]}
    raw = {"name": f"Read {feed['label']}"[:80], "trigger": trigger, "scope": scope,
           "action": {"kind": "collect_insights", "holder": pid, "feed": feed["id"]}}
    try:
        return automations.add(factory, raw, person=person, persona=persona)["id"], ""
    except (DecisionRefused, ValueError, KeyError, PermissionError) as exc:
        return None, str(exc)[:200]


def _fields(kind: str, fields: dict[str, Any]) -> tuple[str, str]:
    if kind not in ADDED:
        raise ValueError(f"a feed is one of {', '.join(ADDED)}")
    label = _text(fields, "label", LABEL_MAX) or {"folder": "Notes folder", "machine": "Folder on a machine",
                                                    "git": "Repository of insights", "https": "Insights endpoint",
                                                    "push": "Pushed insights"}[kind]
    schedule = _text(fields, "schedule", 16) or ("manual" if kind == "push" else "daily")
    if schedule not in ("daily", "hourly", "manual"):
        raise ValueError("a schedule is daily, hourly or manual")
    return label, schedule


def _kept(project: Any, kind: str, where: dict[str, Any], label: str, schedule: str, by: dict[str, Any],
          now: str) -> tuple[dict[str, Any], bool]:
    """The feed written (a new one, or the stopped one of the same source resumed) and whether it was new."""
    with updating_json(project.path(FEEDS), _empty()) as book:
        feed = next((f for f in book["feeds"] if f["kind"] == kind and kind != "push" and _same(f["where"], where)),
                    None)
        if feed is not None and feed.get("state") == "active":
            raise FeedRefused(f"this source is a feed already: {feed['id']} ({feed['label']})")
        fresh = feed is None
        if feed is None:
            book["n"] += 1
            feed = {"id": f"IF-{book['n']}", "kind": kind, "where": where, "formats": ["md", "jsonl", "json"],
                    "last": None}
            book["feeds"].append(feed)
        feed.update(label=label, schedule=schedule, state="active", by=by, at=now, stopped=None)
        return dict(feed), fresh


def _set(project: Any, fid: str, **fields: Any) -> dict[str, Any]:
    with updating_json(project.path(FEEDS), _empty()) as book:
        feed = next(f for f in book["feeds"] if f["id"] == fid)
        feed.update(fields)
        return dict(feed)


def add(factory: Any, pid: str | None, fields: dict[str, Any], *, person: str, persona: str) -> dict[str, Any]:
    """Add a feed, signed: its source checked, its automation set, and (a feed with a reader) read once at once."""
    signer(person, persona)
    kind = _text(fields, "kind", 16)
    label, schedule = _fields(kind, fields)
    pid = pid or PLATFORM
    why = may_add(factory, kind, persona, _text(fields, "address", 300), pid)
    if why:
        raise FeedRefused(f"refused: {why}")
    where = where_of(factory, kind, fields, persona)
    project = holder(factory, pid)
    by = {"person": person.strip(), "persona": persona}
    feed, _ = _kept(project, kind, {k: v for k, v in where.items() if k not in ("transport",)}, label, schedule,
                    by, factory.clock.stamp())
    aid, aid_why = _automation(factory, pid, feed, person, persona)
    feed = _set(project, feed["id"], automation=aid, automation_why=aid_why or None)
    project.log("insight_feed_added", {"feed": feed["id"], "kind": kind, "automation": aid, **by})
    out: dict[str, Any] = {"feed": feed, "project": pid, "scope": "platform" if pid == PLATFORM else "project"}
    if kind in READ_KINDS:
        from kernel.insight_import import collect

        out["read"] = collect.read(factory, pid, feed["id"], person=person, persona=persona, via="added")
        out["feed"] = get(project, feed["id"])
    return out


def implicit(factory: Any, pid: str, kind: str, label: str) -> dict[str, Any]:
    """The feed through which pasted or offered insights arrive (made the first time, with no automation)."""
    project = holder(factory, pid)
    have = next((f for f in feeds(project) if f["kind"] == kind), None)
    if have is not None:
        return have
    with updating_json(project.path(FEEDS), _empty()) as book:
        have = next((f for f in book["feeds"] if f["kind"] == kind), None)
        if have is None:
            book["n"] += 1
            have = {"id": f"IF-{book['n']}", "kind": kind, "label": label, "where": {}, "formats": ["md", "jsonl",
                                                                                                    "json"],
                    "schedule": "manual", "state": "active", "by": None, "at": factory.clock.stamp(), "last": None}
            book["feeds"].append(have)
        return dict(have)


def stop(factory: Any, pid: str | None, fid: str, *, person: str, persona: str) -> dict[str, Any]:
    """Stop a feed: its automation paused, its push tokens revoked, its items kept."""
    from kernel import automations
    from kernel.canon import DecisionRefused

    signer(person, persona)
    pid = pid or PLATFORM
    project = holder(factory, pid)
    feed = get(project, fid)
    if feed.get("state") == "stopped":
        raise FeedRefused(f"{fid} is stopped already")
    why = may_add(factory, feed["kind"], persona, str((feed.get("where") or {}).get("address") or ""), pid)
    if why:
        raise FeedRefused(f"refused: stopping it is the same act as adding it: {why}")
    revoked = _revoke_all(factory, pid, fid, person, persona)
    feed = _set(project, fid, state="stopped", stopped={"by": person.strip(), "persona": persona,
                                                        "at": factory.clock.stamp()})
    if feed.get("automation"):
        with contextlib.suppress(DecisionRefused, KeyError, ValueError):   # removed or paused already: stopped
            automations.pause(factory, feed["automation"], person=person, persona=persona, reason=f"{fid} stopped")
    project.log("insight_feed_stopped", {"feed": fid, "tokens_revoked": len(revoked), "person": person.strip(),
                                         "persona": persona})
    return {"feed": feed, "revoked": revoked, "project": pid}


def _revoke_all(factory: Any, pid: str, fid: str, person: str, persona: str) -> list[str]:
    from kernel import scoped_tokens
    from kernel.insight_import import push

    live = [t["id"] for t in push.tokens(factory, pid, fid) if t["state"] == "live"]
    for tid in live:
        scoped_tokens.revoke(factory, push.KIND, tid, person=person, persona=persona, why=f"{fid} stopped")
    return live


# -- the automation's action --------------------------------------------------------------------------------------

def _action_fields(factory: Any, a: dict[str, Any]) -> dict[str, Any]:
    fid, pid = str(a.get("feed") or ""), str(a.get("holder") or "")
    if not fid.startswith("IF-") or not pid:
        raise ValueError("collect_insights names the feed it reads (IF-<n>) and where it is kept")
    return {"holder": pid, "feed": fid}


def handle(factory: Any, a: dict[str, Any], f: dict[str, Any], tools: Any) -> dict[str, Any]:
    """The automation's run: read its feed with its owner's rights. A feed that cannot be read now is not measured
    (never failed); a stopped feed or one its owner may no longer read is refused."""
    from kernel.insight_import import collect

    action, owner = a["action"], a["owner"]
    refs = {"feed": action["feed"], "holder": action["holder"]}
    try:
        out = collect.read(factory, action["holder"], action["feed"], person=owner["person"],
                           persona=owner["persona"], via=f"automation {a['id']}")
    except (FeedRefused, KeyError, PermissionError) as exc:
        return {"outcome": "refused", "detail": str(exc)[:300], "refs": refs}
    if out["state"] != "read":
        return {"outcome": "not_measured", "detail": f"not read now: {out['said']}"[:300], "refs": refs}
    c = out["counts"]
    return {"outcome": "done", "refs": refs,
            "detail": f"{c['new']} new, {c['updated']} updated, {c['duplicates']} duplicates"}


def register(automations: Any, actions: Any) -> None:
    """Add collect_insights to the automations' allow-list, its fields and its handler (idempotent)."""
    automations.ACTIONS.update(ACTION)
    automations._ACTION_FIELDS["collect_insights"] = _action_fields
    if hasattr(actions, "HANDLERS"):
        actions.HANDLERS["collect_insights"] = handle


__all__ = ["ACTION", "KINDS", "READ_KINDS", "add", "feeds", "get", "handle", "implicit", "may_add", "register",
           "stop", "who_may_add"]
