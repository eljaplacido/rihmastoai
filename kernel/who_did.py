"""Who did what on a project: the people and the agents, each with what they did and every record behind it
(FR-AGR1, FB-0014; the Who acted view).

Read from the project's ledger, by rule. Who acted is kernel/devtrace.py ``actor``'s answer (a person with their
persona, Rihma in a role, the builder cell, an automation, the system), with one more case it reads here: a coding
agent that posted to the project's channel or reported progress (``author``, ``agent`` or ``harness`` naming
Claude Code, Cursor, Codex, OpenCode or another coding agent) is that agent, not the system; a Rihma role's run through
a coding agent's harness stays Rihma's. A name that is no person is not counted as one: a coding agent signing for its
operator ("Claude Code for Aino") is that agent, Rihmasto's own processes that sign with a name (the upstream sync,
the ledger sweep) are Rihmasto itself, and an automation is named by its name rather than its id.

- ``actors(project, window)``: every person and agent who acted in the window (``WINDOWS``: a day, a week, a month
  or everything), the busiest first, each with how many records, what kinds (in words), the first and last time,
  and their latest ledger sequence numbers, so a row opens its records;
- ``records(project, key, window)``: one actor's records in the window, newest first, each with its ledger id
  (``L-<seq>``, which the drill drawer opens with its trail: GET /api/projects/<pid>/trail?ref=L-<seq>).

Nothing here writes. A confidential project's records are named by kind only.
"""

from __future__ import annotations

import datetime as dt
import re
from collections import Counter
from typing import Any

from kernel.devtrace import actor, line
from kernel.insights.lines import count as plural

WINDOWS = {"24h": 1, "7d": 7, "30d": 30, "all": None}
KIND_WORDS = {"person": "person", "agent": "coding agent", "rihma": "Rihma", "automation": "automation",
              "system": "Rihmasto itself"}
CODING = {"claude-code": "Claude Code", "cursor": "Cursor", "codex": "Codex", "opencode": "OpenCode",
          "agy": "Antigravity CLI", "copilot": "GitHub Copilot", "gemini": "Gemini CLI"}
MAX_RECORDS = 200
# What a coding agent itself does in a project's records. A Rihma role's run through a coding agent's harness
# (``model_run`` with harness claude-code) stays Rihma's.
AGENT_KINDS = ("channel_posted", "agent_progress", "agent_handoff", "dev_session_recorded", "mcp_write")
# Rihmasto's own processes that sign their records with a name: the upstream sync's change cards (kernel/adopt.py,
# kernel/start_here.py UPSTREAM), the ledger sweep's incidents (kernel/heal_wiring.py) and the cockpit's own
# (kernel/incidents.py ``open_incident``'s default).
OWN_PROCESSES = frozenset({"upstream sync", "the ledger sweep", "the cockpit"})
SIGNED_FOR = re.compile(r"^(" + "|".join(re.escape(w) for w in (*CODING.values(), *CODING)) + r") for (.+)$", re.I)
AUTOMATION_ID = re.compile(r"AU-\d+\Z")


def _since(project: Any, window: str) -> str | None:
    days = WINDOWS.get(window)
    if days is None:
        return None
    now = dt.datetime.fromisoformat(str(project.factory.clock.stamp()).replace("Z", "+00:00"))
    return (now - dt.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")


def _not_a_person(w: dict[str, Any]) -> dict[str, Any]:
    """A "person" that is not one: Rihmasto's own processes that sign with a name (the upstream sync, the ledger
    sweep) are Rihmasto itself, and a coding agent signing for its operator ("Claude Code for Aino", as
    kernel/agent_channel.py ``who`` writes it) is that agent."""
    name = str(w.get("name") or "")
    if name.strip().lower() in OWN_PROCESSES:
        return {"kind": "system", "name": name}
    found = SIGNED_FOR.match(name)
    if found:     # by its name ("Claude Code for Aino") or its harness id ("claude-code for Aino")
        said = found.group(1).lower()
        harness = next(k for k, v in CODING.items() if said in (k, v.lower()))
        return {"kind": "agent", "name": CODING[harness], "harness": harness, "operator": found.group(2)}
    return w


def who(kind: str, pl: dict[str, Any]) -> dict[str, Any]:
    """Who acted in one record, with the key that groups it, the name and the word for what it is."""
    coding = next((str(pl[k]) for k in ("author", "agent", "harness") if str(pl.get(k) or "") in CODING),
                  None) if kind in AGENT_KINDS else None
    w = {"kind": "agent", "name": CODING[coding], "harness": coding} if coding else actor(kind, pl)
    if w["kind"] in ("person", "automation"):     # an incident's process (kernel/devtrace.py PROCESS_SIGNED) too
        w = _not_a_person(w)
    if w["kind"] == "rihma":
        key, name = f"rihma:{w.get('role') or 'assistant'}", f"Rihma, the {w.get('role') or 'assistant'}"
    elif w["kind"] == "person":
        key, name = f"person:{w['name']}", str(w["name"])
    else:
        key, name = f"{w['kind']}:{w.get('name')}", str(w.get("name") or KIND_WORDS[w["kind"]])
    return {"key": key, "name": name, "kind": w["kind"], "word": KIND_WORDS.get(w["kind"], w["kind"]),
            "persona": w.get("persona"), "harness": w.get("harness"), "role": w.get("role")}


def events(project: Any, since: str | None = None,
           until: str | None = None) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    """The project's ledger records from ``since`` (inclusive) to ``until`` (exclusive), oldest first, each as
    ``({"seq", "kind", "at"}, payload)``; a bound left out is open. Ask Rihma's ledger answers read these
    (kernel/data_ledger_chat.py)."""
    out = []
    for record in project.ledger().records():
        ev = (record.get("event") if isinstance(record, dict) else None) or {}
        pl = said if isinstance(said := ev.get("payload"), dict) else {}
        at = str(ev.get("at") or "")
        if not ev.get("kind") or (since and at < since) or (until and at >= until):
            continue
        out.append(({"seq": record.get("seq"), "kind": ev["kind"], "at": ev.get("at")}, pl))
    return out


def _events(project: Any, window: str) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    return events(project, _since(project, window))


def _kind_word(kind: str) -> str:
    return kind.replace("_", " ")


def _named(factory: Any, row: dict[str, Any]) -> dict[str, Any]:
    """An automation named by its own name, not its id (AU-003), with the id kept beside it."""
    if row["kind"] != "automation" or not AUTOMATION_ID.match(str(row.get("name") or "")):
        return row
    from kernel import automations

    try:
        name = automations.get(factory, row["name"]).get("name")
    except (KeyError, OSError, ValueError):
        return row
    return row | ({"name": str(name), "automation": row["name"]} if name else {})


def actors(project: Any, window: str = "7d") -> dict[str, Any]:
    """Every person and agent who acted in the window, the busiest first (see the module's docstring)."""
    if window not in WINDOWS:
        raise ValueError(f"the window is one of {', '.join(WINDOWS)}")
    rows: dict[str, dict[str, Any]] = {}
    total = 0
    for rec, pl in _events(project, window):
        w = who(rec["kind"], pl)
        row = rows.setdefault(w["key"], w | {"count": 0, "kinds": Counter(), "first_at": rec["at"], "last_at": None,
                                             "seqs": []})
        row["count"] += 1
        row["kinds"][rec["kind"]] += 1
        row["last_at"] = rec["at"]
        row["seqs"].append(rec["seq"])
        total += 1
    out = []
    for row in sorted(rows.values(), key=lambda r: (-r["count"], r["name"])):
        kinds = row.pop("kinds")
        row["seqs"] = row["seqs"][-20:][::-1]
        row["by_kind"] = [{"kind": k, "word": _kind_word(k), "count": n} for k, n in kinds.most_common(6)]
        row["top"] = _kind_word(kinds.most_common(1)[0][0])
        out.append(_named(project.factory, row))
    people = sum(1 for r in out if r["kind"] == "person")
    title = project.meta.get("title") or project.pid
    others = plural(len(out) - people, "agent or automation", "agents and automations")
    said = (f"{plural(people, 'person', 'people')} and {others} acted on {title}, {plural(total, 'record')} in all"
            if out else f"Nobody acted on {title} in this window")
    return {"project": project.pid, "title": title, "window": window, "total": total, "actors": out, "said": said,
            "windows": list(WINDOWS)}


def records(project: Any, key: str, window: str = "7d", limit: int = MAX_RECORDS) -> dict[str, Any]:
    """One actor's records in the window, newest first, each with its ledger id and what it says."""
    if window not in WINDOWS:
        raise ValueError(f"the window is one of {', '.join(WINDOWS)}")
    hide = bool(project.meta.get("confidential"))
    mine = [(rec, pl) for rec, pl in _events(project, window) if who(rec["kind"], pl)["key"] == key]
    if not mine:
        raise KeyError(f"no record by {key} in this window")
    first = _named(project.factory, who(mine[0][0]["kind"], mine[0][1]))
    rows = [{"ref": f"L-{rec['seq']}", "seq": rec["seq"], "kind": rec["kind"], "at": rec["at"],
             "what": _kind_word(rec["kind"]) if hide else line(rec["kind"], pl)} for rec, pl in reversed(mine)]
    return {"project": project.pid, "key": key, "name": first["name"], "word": first["word"], "window": window,
            "count": len(rows), "records": rows[:limit], "file": "ledger.jsonl"}


__all__ = ["WINDOWS", "actors", "events", "records", "who"]
