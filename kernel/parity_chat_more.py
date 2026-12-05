"""More of what was only Take me there, read from plain words by rule (FR-SET1-AC-11): kernel/parity_chat.py's second
half, for runners, automations, the agent hub, evals, embeds, clean-ups, self-healing and People and access.

- "use codex as the builder" (this project, or "for every project");
- "edit AU-001: every night at 2", "rename AU-001 to Nightly tests";
- "map this project to hub project shop-web", "record what the hub shows";
- "make finding F-0123456789 a change", "compare models for the builder role";
- "revoke embed E-3" (EMB-3 is read as E-3), "apply clean-up CU-2", "retire the leftover demo marker" (only on a home
  that holds projects of its own);
- self-healing (FR-HEAL1), each with the evidence it judges: "approve FP-0001", "approve remedy RM-0001", "retire
  remedy RM-0002 because ...", "resolve incident I-0001 because ...", "prepare a fix for I-0001", "open the pull
  request for F-0001";
- People and access, IT's (FR-PPL1): "give U-2 the developer persona on shop-web", "deactivate U-3", "hide the
  insights page from stakeholder", "fetch the provider's keys".

Each builder reads the real record it acts on and says what is not there; nothing here writes.
"""

from __future__ import annotations

import re
from typing import Any

from kernel.parity_chat import EVERYWHERE, Builder, Made, reason_of

_LEAD = r"^\W*(?:please\s+|rihma,?\s+|can you\s+|could you\s+)?"


def _runner(factory: Any, project: Any, persona: str, m: re.Match[str], q: str) -> Made:
    from kernel.runners import RUNNERS

    name = m.group("r").lower().replace(" ", "-")
    if name not in RUNNERS:
        return f"I know no runner {name!r}: the runners are {', '.join(RUNNERS)}."
    role = m.group("role").lower()
    wide = EVERYWHERE.search(q) or project is None or project.pid.startswith("_")
    args = {"role": role, "runner": name, "reason": reason_of(q, "asked Rihma"),
            **({} if wide else {"project": project.pid})}
    return "set_runner", args, f"Use {name} as the {role}" + (" for every project" if wide else f" on {project.pid}")


def _automation(factory: Any, project: Any, persona: str, m: re.Match[str], q: str) -> Made:
    from kernel import automations as kau
    from kernel.automation_compose import by_rules

    aid = (m.group("id") or m.group("id2")).upper()
    try:
        current = kau.get(factory, aid)
    except KeyError:
        return f"There is no automation {aid}: Automations lists them."
    if m.group("name"):
        name = m.group("name").strip().strip("\"'").rstrip(".")[:120]
        return "edit_automation", {"automation_id": aid, "automation": {"name": name}}, f"Rename {aid} to {name}"
    read = by_rules(factory, m.group("what"), project=project)
    changes = {k: read["draft"][k] for k in ("trigger", "guard", "action") if read["draft"].get(k)}
    if not changes:
        return (f"I could not read a new trigger or action for {aid} ({current.get('name')}) from those words: say "
                "when it runs (\"every night at 2\") or what it does.")
    return "edit_automation", {"automation_id": aid, "automation": changes}, f"Change {aid}: {', '.join(changes)}"


def _hub_map(factory: Any, project: Any, persona: str, m: re.Match[str], q: str) -> Made:
    hub = m.group("h").strip().rstrip(".")
    return ("map_agent_sessions", {"hub_project": hub, "how": "chosen", "reason": reason_of(q)},
            f"Map {project.pid} to the hub's project {hub}")


def _hub_snapshot(factory: Any, project: Any, persona: str, m: re.Match[str], q: str) -> Made:
    return "snapshot_agent_sessions", {}, "Record what the agent hub shows for this project"


def _eval_change(factory: Any, project: Any, persona: str, m: re.Match[str], q: str) -> Made:
    from kernel.gnomon_evals_run import findings

    fid = m.group("id")
    found = next((f for f in findings(project) if str(f.get("id")).lower() == fid.lower()), None)
    if found is None:
        return f"{project.pid} has no eval finding {fid} in its latest runs: its Gnomon audits list them."
    if found.get("card"):
        return f"{fid} is a change already: {found['card']}."
    return "eval_finding_change", {"eval_finding": found["id"]}, f"Make the eval finding {found['id']} a change card"


def _demo_marker(factory: Any, project: Any, persona: str, m: re.Match[str], q: str) -> Made:
    from pathlib import Path

    from kernel import demo_home

    if not (Path(factory.home) / demo_home.MARKER).is_file():
        return "This home carries no demo marker: there is nothing to retire."
    if demo_home.of(factory):
        return ("This home is still a demo (it holds only what the demo built): its marker keeps it apart from this "
                "machine's lanes and models, so it stays.")
    return ("retire_demo_marker", {},
            f"Retire the leftover demo marker ({demo_home.MARKER} is kept as {demo_home.RETIRED}, signed)")


def _role_evals(factory: Any, project: Any, persona: str, m: re.Match[str], q: str) -> Made:
    role = (m.group("role") or "").lower()
    return "run_role_evals", ({"role": role} if role else {}), "Compare models" + (f" for the {role}" if role else "")


def _embed(factory: Any, project: Any, persona: str, m: re.Match[str], q: str) -> Made:
    from kernel.embeds import embeds

    n = int(re.sub(r"\D", "", m.group("id")))
    found = next((e for e in embeds(factory) if int(re.sub(r"\D", "", str(e.get("id")))) == n), None)
    if found is None:
        return f"There is no embed E-{n}: the embeds are listed on the Delivery square."
    if found.get("state") == "revoked":
        return f"{found['id']} is already revoked."
    return "revoke_embed", {"embed": found["id"]}, f"Revoke {found['id']} ({found.get('label') or 'its website chat'})"


def _cleanup(factory: Any, project: Any, persona: str, m: re.Match[str], q: str) -> Made:
    from kernel.data_stores import proposals

    cid = m.group("id").upper()
    found = next((p for p in proposals(factory) if p.get("id") == cid), None)
    if found is None:
        return f"There is no clean-up {cid}: ask \"what takes the disk?\" for one."
    return "apply_cleanup", {"cleanup": cid}, f"Apply {cid}: {found.get('summary') or found.get('title') or ''!s}"


def _evidence(doc: dict[str, Any]) -> str:
    """An incident's evidence summary, as the incident card shows it."""
    bits = [str(doc.get(k)) for k in ("kind", "message", "summary") if doc.get(k)]
    where = doc.get("where") or {}
    if isinstance(where, dict) and where:
        bits.append("where: " + ", ".join(f"{k} {v}" for k, v in list(where.items())[:3]))
    return "; ".join(bits)[:300] or "no evidence recorded"


def _incident(factory: Any, iid: str) -> dict[str, Any] | str:
    from kernel import incidents

    try:
        return incidents.get(factory, iid)
    except KeyError:
        return f"There is no incident {iid}: Incidents lists them."


def _feedback(factory: Any, project: Any, persona: str, m: re.Match[str], q: str) -> Made:
    from kernel.feedback import groups

    fpid = m.group("id").upper()
    group = next((g for g in groups(factory) if (g.get("proposal") or {}).get("id") == fpid), None)
    if group is None:
        return f"There is no feedback proposal {fpid}: the feedback groups are on Incidents."
    verdict = m.group("v").lower()
    words = "; ".join(group.get("words") or [])[:200]
    return ("settle_feedback", {"feedback_proposal": fpid, "verdict": verdict, "text": reason_of(q)},
            f"{verdict.capitalize()} {fpid} ({group['count']} report(s): {words})")


def _remedy(factory: Any, project: Any, persona: str, m: re.Match[str], q: str) -> Made:
    from kernel.immune import remedies

    rid = m.group("id").upper()
    found = next((r for r in remedies(factory) if r.get("id") == rid), None)
    if found is None:
        return f"There is no remedy {rid}: Incidents lists the remedies Rihma learned."
    said = (found.get("action") or {}).get("label") or (found.get("action") or {}).get("kind") or "its action"
    if m.group("v").lower() == "approve":
        return "approve_remedy", {"remedy": rid}, f"Approve {rid}: {said}, offered first from now on"
    return "retire_remedy", {"remedy": rid, "reason": reason_of(q)}, f"Retire {rid}: {said}"


def _resolve(factory: Any, project: Any, persona: str, m: re.Match[str], q: str) -> Made:
    iid = (m.group("id") or m.group("id2")).upper()
    doc = _incident(factory, iid)
    if isinstance(doc, str):
        return doc
    how = reason_of(q, "fixed by hand")
    return ("resolve_incident", {"incident": iid, "how": {"kind": "explain", "text": how, "label": how[:80]},
                                 "note": how}, f"Mark {iid} fixed ({_evidence(doc)})")


def _prepare(factory: Any, project: Any, persona: str, m: re.Match[str], q: str) -> Made:
    iid = m.group("id").upper()
    doc = _incident(factory, iid)
    if isinstance(doc, str):
        return doc
    return "prepare_fix", {"incident": iid}, f"Prepare the fix for {iid} through the gate ({_evidence(doc)})"


def _pull_request(factory: Any, project: Any, persona: str, m: re.Match[str], q: str) -> Made:
    from kernel import heal_fix

    fid = m.group("id").upper()
    try:
        fix = heal_fix.get(factory, fid)
    except KeyError:
        return f"There is no fix {fid}: a fix is prepared from its incident first."
    verdict = (fix.get("gate") or {}).get("verdict")
    if verdict != "passed":
        return f"{fid}'s gate says {verdict or 'nothing yet'}: a pull request opens only for a fix the gate passed."
    return "open_fix_pr", {"fix": fid, "approve": True}, f"Approve {fid} and open its pull request (the gate passed)"


def _personas(words: str) -> list[str]:
    from kernel.people import PERSONAS

    low = words.lower().replace(" ", "_")
    return [p for p in PERSONAS if re.search(rf"(?<![a-z]){p}(?![a-z])", low)] or (["it"] if re.search(r"\bIT\b",
                                                                                                         words) else [])


def _user_there(factory: Any, uid: str) -> bool:
    from kernel import team

    return any(u.get("id") == uid for u in team.read(factory).get("users") or [])


def _role(factory: Any, project: Any, persona: str, m: re.Match[str], q: str) -> Made:
    names = _personas(m.group("p"))
    where = m.group("pid").lower()
    pid = project.pid if where == "this project" and project is not None else where
    if not names:
        return "Name the personas, such as developer or product owner."
    if not _user_there(factory, m.group("u").upper()):
        return f"There is no user {m.group('u').upper()} in People: Settings, People lists them."
    return ("set_people_role", {"project": pid, "user": m.group("u").upper(), "personas": names},
            f"On {pid}, {m.group('u').upper()} holds exactly: {', '.join(names)}")


def _active(factory: Any, project: Any, persona: str, m: re.Match[str], q: str) -> Made:
    on = m.group("v").lower() != "deactivate"
    uid = m.group("u").upper()
    if not _user_there(factory, uid):
        return f"There is no user {uid} in People: Settings, People lists them."
    return "set_user_active", {"user": uid, "active": on}, ("Activate " if on else "Deactivate ") + uid


def _views(factory: Any, project: Any, persona: str, m: re.Match[str], q: str) -> Made:
    from kernel.team import PAGES

    page = m.group("page").strip().lower().replace(" ", "_")
    page = page if page in PAGES else next((p for p in PAGES if p.startswith(page)), page)
    who = _personas(m.group("p"))
    if page not in PAGES or not who:
        return f"Name a page ({', '.join(PAGES)}) and a persona."
    return "set_people_views", {"to": who[0], "hidden": [page]}, f"Keep the {page} page from {who[0]}"


def _console(factory: Any, project: Any, persona: str, m: re.Match[str], q: str) -> Made:
    from kernel.console import settings

    if m.group("k"):
        kind, command = m.group("k").lower(), m.group("c").strip().strip("`\"'").rstrip(".")
        commands = {**(settings(project).get("commands") or {}), kind: command}
        return "set_console_settings", {"commands": commands}, f"State the {kind} command: {command}"
    names = _personas(m.group("p"))
    if not names:
        return "Name the personas who may use the console, such as developer and IT."
    return "set_console_settings", {"personas": names}, f"Let {', '.join(names)} use the console"


def _keys(factory: Any, project: Any, persona: str, m: re.Match[str], q: str) -> Made:
    return "fetch_idp_keys", {"fetch": True}, "Fetch the identity provider's public signing keys once"


RULES: list[tuple[re.Pattern[str], Builder]] = [
    (re.compile(_LEAD + r"use\s+(?P<r>gnomon|claude[- ]code|codex|opencode|[a-z][\w-]{1,30})\s+as\s+(?:the\s+)?"
                r"(?P<role>builder|verifier)\b", re.I), _runner),
    (re.compile(r"\b(?:edit|change)\s+(?:the\s+)?(?:automation\s+)?(?P<id>AU-\d{3,6})\s*(?::|so\s+(?:that\s+)?it|to\s+"
                r"run)"
                r"\s*(?P<what>.+)$|\brename\s+(?:the\s+)?(?:automation\s+)?(?P<id2>AU-\d{3,6})\s+to\s+(?P<name>.+)"
                r"$", re.I),
     _automation),
    (re.compile(r"\bmap\s+(?:this\s+project|it|the\s+project)\s+to\s+(?:the\s+)?(?:agent\s+)?hub(?:'s)?\s+project\s+"
                r"(?P<h>[\w.-]{1,200})", re.I), _hub_map),
    (re.compile(r"\b(?:record\s+what\s+the\s+(?:agent\s+)?hub\s+shows|(?:take\s+a\s+)?snapshot\s+(?:of\s+)?(?:the\s+)?"
                r"agent\s+sessions)\b", re.I), _hub_snapshot),
    (re.compile(r"\bmake\s+(?:the\s+)?(?:eval\s+)?finding\s+(?P<id>F-[0-9a-f]{10})\s+(?:into\s+)?a\s+change\b", re.I),
     _eval_change),
    (re.compile(_LEAD + r"compare\s+(?:the\s+)?models\b(?:\s+for\s+(?:the\s+)?(?P<role>[a-z_]+?)(?:\s+role)?\b)"
                        r"?", re.I),
     _role_evals),
    (re.compile(r"\brevoke\s+(?:the\s+)?embed\s+(?P<id>(?:EMB|E)-\d{1,9})\b", re.I), _embed),
    (re.compile(r"\bapply\s+(?:the\s+)?clean-?up\s+(?P<id>CU-\d{1,6})\b", re.I), _cleanup),
    (re.compile(_LEAD + r"retire\s+(?:the\s+)?(?:leftover\s+|stray\s+|old\s+)?demo\s+marker\b", re.I), _demo_marker),
    (re.compile(_LEAD + r"(?P<v>approve|reject)\s+(?:the\s+)?(?:feedback\s+)?(?:proposal\s+)?(?P<id>FP-\d{4,9}"
                        r")\b", re.I),
     _feedback),
    (re.compile(_LEAD + r"(?P<v>approve|retire)\s+(?:the\s+)?remedy\s+(?P<id>RM-\d{4,9})\b", re.I), _remedy),
    (re.compile(r"\b(?:resolve|close)\s+(?:the\s+)?incident\s+(?P<id>I-\d{4,9})\b|\b(?P<id2>I-\d{4,9})\s+is\s+(?:fixed|"
                r"resolved)\b", re.I), _resolve),
    (re.compile(r"\bprepare\s+(?:a\s+|the\s+)?fix\s+for\s+(?:incident\s+)?(?P<id>I-\d{4,9})\b", re.I), _prepare),
    (re.compile(r"\bopen\s+(?:the\s+|a\s+)?pull\s+request\s+for\s+(?:fix\s+)?(?P<id>F-\d{4,9})\b", re.I),
     _pull_request),
    (re.compile(r"\bgive\s+(?P<u>U-\d{1,6})\s+(?:only\s+)?(?:the\s+)?(?P<p>[\w ,]+?)\s+personas?\s+on\s+(?:project\s+)?"
                r"(?P<pid>this project|[a-z0-9][a-z0-9-]{0,80})\b", re.I), _role),
    (re.compile(_LEAD + r"(?P<v>deactivate|activate|reactivate)\s+(?:the\s+)?(?:user\s+)?(?P<u>U-\d{1,6})\b", re.I),
     _active),
    (re.compile(_LEAD + r"hide\s+(?:the\s+)?(?P<page>[\w ]+?)\s+page\s+from\s+(?:the\s+)?(?P<p>[\w ]+?)(?:\s+persona)"
                        r"?\s*[.!]?$",
                re.I), _views),
    (re.compile(r"\b(?:the\s+)?(?P<k>test|build|lint)\s+command\s+is\s+(?P<c>.{2,300})$|\blet\s+(?P<p>[\w ,]+?)\s+us"
                r"e\s+"
                r"the\s+console\b", re.I), _console),
    (re.compile(_LEAD + r"fetch\s+(?:the\s+)?(?:identity\s+)?(?:provider'?s\s+)?(?:public\s+)?(?:signing\s+)?(?:keys|j"
                        r"wks)\b",
                re.I), _keys),
]
NO_PROJECT: tuple[Builder, ...] = (_runner, _automation, _role_evals, _embed, _cleanup, _demo_marker, _feedback,
                                   _remedy, _resolve, _prepare, _pull_request, _role, _active, _views, _keys)
