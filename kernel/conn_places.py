"""Where a connection is typed in the cockpit, and the connections typed for a project (FR-RCH2, FR-RCH3).

``PLACES`` is the one table of every field where a person types a connection: its kinds, its scope (platform-wide or
this project only), where it is in the cockpit, who may save there, and whether a private or loopback address may
be saved there. kernel/conn_test.py's policy reads it (a private address is tested only where it may be saved, and
only by who may save it); cockpit/static/conntest.js's ``testControl("<place>"`` calls are exactly its keys (a test
holds the two sets equal).

``project_connections`` lists what is typed for one project that Connections' own inventory
(kernel/connect_actions.py) does not already list and test: a non-GitHub upstream, where it runs, the addresses its
enabled checks name, its data endpoints and its part folders. GitHub and the machines its code is on keep the
inventory's own signed Test. Each row's address is shown with no user, password, query or fragment; the value tested
is read here, server-side, never taken from a request. Reading writes nothing.
"""

from __future__ import annotations

import collections
import time
import urllib.parse
from collections.abc import Callable
from typing import Any

from kernel import machines, source_guard
from kernel.people import PERSONAS


def _editors(factory: Any) -> tuple[str, ...]:
    return machines.editors(factory)


def _roots(factory: Any) -> tuple[str, ...]:
    from kernel import access

    return ("it",) if access.load(factory).enforced else source_guard.READERS


def _readers(factory: Any) -> tuple[str, ...]:
    return source_guard.READERS


def _anyone(factory: Any) -> tuple[str, ...]:
    return tuple(PERSONAS)


def _checkers(factory: Any) -> tuple[str, ...]:
    from kernel.checks import ENABLERS

    return tuple(ENABLERS)


def _it(factory: Any) -> tuple[str, ...]:
    return ("it",)


Savers = Callable[[Any], tuple[str, ...]]


def _place(label: str, kinds: tuple[str, ...], scope: str, where: tuple[str, str], savers: Savers,
           private: bool) -> dict[str, Any]:
    return {"label": label, "kinds": kinds, "scope": scope, "where": where, "savers": savers, "private": private}


PLACES: dict[str, dict[str, Any]] = {
    "machine.address": _place("A machine's address (Settings, Machines)", ("ssh", "https"), "platform",
                              ("#/settings", "machines_page"), _editors, True),
    "adopt.source": _place("Folder or git address (New project, An existing project)", ("folder", "git"), "platform",
                           ("#/projects", "adopt_project"), _readers, True),
    "adopt.base_url": _place("Where it runs today (New project, An existing project)", ("https",), "project",
                             ("#/projects", "adopt_project"), _readers, True),
    "watch.upstream": _place("Its upstream, before Set up the watch (an adopted project's Watching)", ("origin",),
                             "project", ("#/p/{pid}/overview", "watch_setup"), _anyone, True),
    "sources.upstream": _place("Its upstream, before Read again (the project's own sources)", ("origin",), "project",
                               ("#/p/{pid}/overview", "sources_read"), _anyone, True),
    "parts.folder": _place("A folder this project is made of (AI tools, parts)", ("folder",), "project",
                           ("#/p/{pid}/overview", "parts"), _readers, True),
    "roots.folder": _place("A folder the cockpit may read (Settings, Folders)", ("folder",), "platform",
                           ("#/settings", "allow_folder"), _roots, True),
    "check.url": _place("A check's URL (Health, the check builder: probe and app)", ("https",), "project",
                        ("#/p/{pid}/checks", "health_enable"), _checkers, True),
    "check.api": _place("The CI check's API address (Health, the check builder)", ("https",), "project",
                        ("#/p/{pid}/checks", "health_enable"), _checkers, True),
    "check.targets": _place("TLS targets (Health, the check builder)", ("tcp",), "project",
                            ("#/p/{pid}/checks", "health_enable"), _checkers, True),
    "check.hosts": _place("DNS hosts (Health, the check builder)", ("tcp",), "project",
                          ("#/p/{pid}/checks", "health_enable"), _checkers, True),
    "check.endpoint": _place("A database endpoint (Health, the check builder)", ("tcp",), "project",
                             ("#/p/{pid}/checks", "health_enable"), _checkers, True),
    "hitl.webhook": _place("WhatsApp provider URL (People in the loop, channels)", ("https",), "platform",
                           ("#/p/{pid}/loop", "hitl_channels"), _it, False),
    "hitl.link_base": _place("Where outside links point (People in the loop, channels)", ("https",), "platform",
                             ("#/p/{pid}/loop", "hitl_channels"), _it, False),
}
# The place each kind is saved at when a test names none (Ask Rihma, the command line, MCP): its policy applies.
DEFAULT_PLACE = {"ssh": "machine.address", "machine": "machine.address", "github": "adopt.source",
                 "git": "adopt.source", "folder": "adopt.source", "https": "adopt.base_url", "tcp": "check.endpoint",
                 "origin": "sources.upstream"}
API_PLACES = ("check.api", "hitl.webhook")          # an API or a webhook answers 401/403/405 when it is up
HTTP_PLACES = ("adopt.base_url", "check.url", "hitl.link_base")   # plain http may be saved there (with a note)
LIST_PLACES = ("check.targets", "check.hosts")      # a comma-separated list, at most five tested per press
MAX_LIST = 5


def savers(factory: Any, place: str) -> tuple[str, ...]:
    """Who may save at ``place`` (so who may test a private address or lend this computer's keys there)."""
    return tuple(PLACES[place]["savers"](factory))


def describe(factory: Any) -> dict[str, Any]:
    """The places for ``GET /api/connections/places``, Ask Rihma and the guide."""
    rows = [{"place": k, "label": v["label"], "kinds": list(v["kinds"]), "scope": v["scope"], "route": v["where"][0],
             "control": v["where"][1], "savers": list(savers(factory, k)), "private": v["private"]}
            for k, v in PLACES.items()]
    return {"places": rows, "said": f"Test connection is beside {len(rows)} fields where a connection is typed: "
                                    + "; ".join(r["label"] for r in rows) + "."}


# -- a project's typed connections --------------------------------------------------------------------------------

def shown(value: str) -> tuple[str, bool]:
    """(the address with no user, password, query or fragment; whether it carried a credential)."""
    v = str(value or "").strip()
    if "://" in v:
        try:
            p = urllib.parse.urlsplit(v)
            port = f":{p.port}" if p.port else ""
        except ValueError:
            return "an address that cannot be read", True
        host = p.hostname or ""
        host = f"[{host}]" if ":" in host else host
        return f"{p.scheme}://{host}{port}{p.path}", bool(p.password or (p.username and p.scheme != "ssh"))
    head, sep, rest = v.partition(":")
    if sep and "@" in head:
        return f"{head.rsplit('@', 1)[1]}:{rest}", False
    return v, False


def _row(rid: str, label: str, kind: str, place: str, value: str, project: Any) -> dict[str, Any]:
    show, credential = shown(value)
    clean = value if "://" not in value else _without_query(value)
    return {"id": rid, "label": label, "kind": kind, "place": place, "scope": PLACES[place]["scope"], "shown": show,
            "credential": credential, "value": clean, "project": project.pid}


def _without_query(url: str) -> str:
    p = urllib.parse.urlsplit(url)
    return urllib.parse.urlunsplit((p.scheme, p.netloc, p.path, "", ""))


def _upstream(project: Any) -> list[dict[str, Any]]:
    from kernel import project_origin

    try:
        org = project_origin.origin(project)
    except (OSError, ValueError, KeyError):
        return []
    if org.get("kind") in ("none", "github", "local", "machine") or not org.get("url"):   # Connections tests these
        return []
    return [_row("upstream", f"Its upstream ({org['kind'].replace('_', ' ')})", "origin", "sources.upstream",
                 str(org["url"]), project)]


def _runs_at(project: Any) -> list[dict[str, Any]]:
    from kernel.checks import infra_targets

    out = []
    base = str((project.read("adopted.json", {}) or {}).get("base_url") or "")
    if base:
        out.append(_row("runs:today", "Where it runs today", "https", "adopt.base_url", base, project))
    for u in infra_targets.urls(project):
        env = u.get("environment") or "where it runs"
        out.append(_row(f"runs:{env}", f"Where it runs ({env})", "https", "adopt.base_url", u["url"], project))
    return out


_OPTIONS = (("url", "check.url", "https"), ("api", "check.api", "https"), ("targets", "check.targets", "tcp"),
            ("hosts", "check.hosts", "tcp"), ("endpoint", "check.endpoint", "tcp"))


def _checks(project: Any) -> list[dict[str, Any]]:
    from kernel.checks import infra_targets, store

    out = []
    for key, entry in sorted(store.enabled(project).items()):
        config = (entry or {}).get("config") or {}
        for option, place, kind in _OPTIONS:
            for i, value in enumerate(infra_targets.as_list(config.get(option))[:MAX_LIST]):
                out.append(_row(f"check:{key}:{option}:{i}", f"The {key} check's {option}", kind, place, value,
                                project))
    return out


def _endpoints(project: Any) -> list[dict[str, Any]]:
    from kernel.checks import infra_targets

    out = []
    for b in infra_targets.bindings(project):
        for r in b.get("environments") or []:
            if r.get("endpoint") and "://" in r["endpoint"] and not r["endpoint"].startswith("sqlite:"):
                out.append(_row(f"endpoint:{b['name']}:{r['environment']}", f"{b['name']} ({r['environment']})",
                                "tcp", "check.endpoint", r["endpoint"], project))
    return out


def _parts(project: Any) -> list[dict[str, Any]]:
    from kernel import project_parts

    return [_row(f"part:{i}", f"Part {p.get('label') or p['path']}", "folder", "parts.folder", str(p["path"]),
                 project)
            for i, p in enumerate(project_parts.parts(project)) if not p.get("machine")]


def project_connections(project: Any) -> list[dict[str, Any]]:
    """The project's typed connections the inventory does not test, each with its last kept result (or None)."""
    from kernel import itdata

    rows: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for read in (_upstream, _runs_at, _checks, _endpoints, _parts):
        try:
            found = read(project)
        except (OSError, ValueError, KeyError, LookupError, RuntimeError):
            found = []
        for r in found:
            if (r["kind"], r["shown"]) not in seen:
                seen.add((r["kind"], r["shown"]))
                rows.append(r)
    kept = itdata.kept(project.factory, "health.json")
    return [r | {"last": kept.get(f"conn:{project.pid}|{r['id']}")} for r in rows]


def public(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The rows as a client sees them: never the value tested."""
    return [{k: v for k, v in r.items() if k != "value"}
            | {"where": PLACES[r["place"]]["where"][0].replace("{pid}", str(r.get("project") or ""))} for r in rows]


def tested_part(factory: Any, machine: dict[str, Any]) -> list[dict[str, Any]]:
    """The machine's kept test for the machines list (kernel/machine_parts.py): when, and works / needs a fix / not
    measured; "not tested yet" when nothing is kept (a test before Add, or Connections' Test, keeps one)."""
    from kernel import itdata

    if factory is None:
        return []
    if machine.get("reach") == "hand":
        return [{"key": "tested", "label": "Tested", "value": "not measured: reached by hand", "tone": "neutral"}]
    row = itdata.kept(factory, "health.json").get(f"machine:{machine.get('name')}")
    if not isinstance(row, dict) or not row.get("at"):
        return [{"key": "tested", "label": "Tested", "value": "not tested yet", "tone": "neutral",
                 "href": "#/settings"}]
    words: dict[Any, tuple[str, str]] = {True: ("works", "good"), False: ("needs a fix", "warning")}
    word, tone = words.get(row.get("ok"), ("not measured", "neutral"))
    return [{"key": "tested", "label": "Tested", "value": f"{str(row['at'])[:16].replace('T', ' ')}: {word}",
             "tone": tone, "href": "#/settings"}]


# -- testing them: each by its id, its value read here ---------------------------------------------------------------

MAX_AT_ONCE, ROUND_S = 4, 30.0


def test_saved(factory: Any, project: Any, row: dict[str, Any], *, persona: str, key: str | None = None,
               probes: Any = None) -> dict[str, Any]:
    """A saved connection of ``project`` (``project_connections``), its value read from the records, never from a
    request. Not counted toward a person's typed tests; each row at most once per 30 s per person."""
    from kernel import conn_policy
    from kernel import conn_test as ct

    p = probes or ct.PROBES
    if key is not None:
        conn_policy.saved_row(key, project.pid, row["id"], p.clock)
    base = {"id": row["id"], "label": row["label"]}
    if row.get("credential"):
        c = ct._Ctx(factory, row["kind"], "", row["place"], project, persona, p, None, False, row["shown"])
        return base | ct._result(c, {"verdict": "credential"})
    try:
        return base | ct.test(factory, row["value"], kind=row["kind"], place=row["place"], project=project,
                              persona=persona, probes=p)
    except conn_policy.ConnRefused as exc:
        c = ct._Ctx(factory, row["kind"], "", row["place"], project, persona, p, None, False, row["shown"])
        return base | ct._result(c, {"verdict": "unknown", "detail": str(exc)})


def test_all(factory: Any, project: Any, *, persona: str, key: str | None = None, only: str | None = None,
             probes: Any = None) -> dict[str, Any]:
    """Every typed connection of ``project`` (or the one ``only`` names), at most 4 at a time and 30 s overall: a
    row not finished by then is not measured, never failed."""
    from concurrent.futures import ThreadPoolExecutor
    from concurrent.futures import TimeoutError as RoundTimeout

    from kernel.conn_policy import ConnRefused

    rows = project_connections(project)
    if only is not None:
        rows = [r for r in rows if r["id"] == only]
        if not rows:
            raise KeyError(f"no saved connection {only!r} here: the list gives each one's id")
    out: list[dict[str, Any]] = []
    pool = ThreadPoolExecutor(max_workers=MAX_AT_ONCE)
    try:
        futures = [pool.submit(test_saved, factory, project, r, persona=persona, key=key, probes=probes)
                   for r in rows]
        start = time.monotonic()
        for r, fut in zip(rows, futures, strict=True):
            try:
                out.append(fut.result(timeout=max(0.1, ROUND_S - (time.monotonic() - start))))
            except RoundTimeout:
                out.append(_unmeasured(r, f"not finished in {int(ROUND_S)} s, so not measured"))
            except ConnRefused as exc:
                out.append(_unmeasured(r, str(exc)))
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    return {"project": project.pid, "rows": out, "said": _all_said(out)}


def _unmeasured(r: dict[str, Any], why: str) -> dict[str, Any]:
    return {"id": r["id"], "label": r["label"], "target": r["shown"], "kind": r["kind"], "place": r["place"],
            "scope": r["scope"], "verdict": "not_tried", "state": "not_measured", "state_word": "Not measured",
            "ok": None, "said": f"{r['shown']}: {why}.", "fix": [], "notes": [], "steps": []}


def _all_said(rows: list[dict[str, Any]]) -> str:
    from kernel.conn_test import STATE_WORDS, STATES

    if not rows:
        return "No typed connection is saved for this project yet."
    counts = collections.Counter(r["state"] for r in rows)
    return ", ".join(f"{counts[s]} {STATE_WORDS[s].lower()}" for s in STATES if counts[s]) + "."


__all__ = ["API_PLACES", "DEFAULT_PLACE", "HTTP_PLACES", "LIST_PLACES", "MAX_LIST", "PLACES", "describe",
           "project_connections", "public", "savers", "shown", "test_all", "test_saved", "tested_part"]
