"""Ask Rihma does what was only Take me there (FR-SET1-AC-11): plain requests read into signed operations, by rule.

The owner (2026-11-24): "make sure that when you know how it happens I can also do it on a UIX level or by agent
request on chat." Each request names a control the cockpit has (kernel/parity_chat_ops.py ``OPS``); the words fill
the call from the table and from the project's real state, never from a model:

- "set autonomy to 2 because ...", "start autopilot for 2 hours", "revoke DL-3", "I looked at the checkpoint at
  stage 3", "set the budget to 500", "rewind to the spec because ...", "build without waiting for me";
- "choose the proposed outputs", "turn on the insights module", "turn on agent sessions", "use the local road",
  "hide Start here", "file findings F-2 and F-3 as changes", "cancel the assessment", "accept all open alignment
  items", "mark T-001 reviewed", "send me the morning digest at 07:30", "confirm M-12", "got it", "opt out of the
  harness enforcement because ...";
- the rest (runners, automations, the agent hub, embeds, clean-ups, self-healing and People) in
  kernel/parity_chat_more.py.

Each is checked as Confirm will send it (kernel/assistant_ops.py check, with the setters of kernel/parity_chat_ops.py
``who``) and runs only when the person confirms it, signed with their name. A question (ending in "?") is a read and
goes on to the answerers that read; an act on what is not there says what is.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from kernel.ask_do import offer, op, out

Made = tuple[str, dict[str, Any], str] | str      # (op, args, summary), or why nothing is proposed
Builder = Callable[[Any, Any, str, re.Match[str], str], Made]
_LEAD = r"^\W*(?:please\s+|rihma,?\s+|can you\s+|could you\s+)?"
BECAUSE = re.compile(r"\b(?:because|since|reason:?)\s+(?P<r>.{3,300})$", re.I)
EVERYWHERE = re.compile(r"\b(?:every project|all projects|rihmasto[- ]wide|platform[- ]wide|for the platform)\b", re.I)


def reason_of(question: str, default: str = "") -> str:
    m = BECAUSE.search(question)
    return m.group("r").strip().rstrip(".") if m else default


def _asked(question: str) -> str:
    return f"asked Rihma: {question.strip()[:200]}"


def _autonomy(factory: Any, project: Any, persona: str, m: re.Match[str], q: str) -> Made:
    if EVERYWHERE.search(q):
        return ("The Rihmasto-wide autonomy cap (every project) is set on the Compliance lens, beside what it caps: "
                "Take me there. For this project alone, ask \"set autonomy to N\" inside it.")
    level = int(m.group("n"))
    return "set_autonomy", {"level": level, "reason": reason_of(q, _asked(q))}, f"Set the autonomy cap to {level}"


def _tracking(factory: Any, project: Any, persona: str, m: re.Match[str], q: str) -> Made:
    args: dict[str, Any] = {}
    if m.group("b"):
        args["budget"] = float(m.group("b")) if "." in m.group("b") else int(m.group("b"))
        if m.group("cur"):
            args["currency"] = m.group("cur").upper()
    if m.group("st"):
        args["checkpoints"] = sorted({int(s) for s in re.findall(r"[2-7]", m.group("st"))})
    if re.search(r"\bhold the run\b", q, re.I):
        args["hold"] = True
    said = ", ".join(f"{k} {v}" for k, v in args.items())
    return "set_tracking", args, f"Set {said}"


def _look(factory: Any, project: Any, persona: str, m: re.Match[str], q: str) -> Made:
    stage = m.group("s") or m.group("s2")
    return ("look_checkpoint", {"stage": stage, "note": reason_of(q)},
            f"Record your look at the stage {stage} checkpoint")


def _autopilot(factory: Any, project: Any, persona: str, m: re.Match[str], q: str) -> Made:
    from kernel.delegation import RULES, refusal

    kinds = [k for k in RULES if refusal(k, persona) is None]
    if not kinds:
        return (f"An autopilot decides cards in your name, and a {persona.replace('_', ' ')} decides none of the kinds "
                "it takes: a product owner or a business owner starts one.")
    until = f"{m.group('n')}{m.group('u')[0].lower()}" if m.group("n") else "8h"
    return ("start_autopilot", {"until": until, "kinds": kinds, "reason": reason_of(q, _asked(q))},
            f"Start the autopilot until +{until}, delegating {', '.join(kinds)}")


def _revoke_delegation(factory: Any, project: Any, persona: str, m: re.Match[str], q: str) -> Made:
    from kernel.delegation import delegations

    did = m.group("id").upper()
    if not any(d.get("id") == did for d in delegations(project)):
        return f"{project.pid} has no delegation {did}: its delegations are on the Track view."
    return "revoke_delegation", {"delegation": did, "reason": reason_of(q)}, f"Revoke {did}"


def _rewind(factory: Any, project: Any, persona: str, m: re.Match[str], q: str) -> Made:
    from kernel.rewind import UNDOES, refusal

    to = m.group("to").lower()
    why = refusal(project, to)
    if why:
        return f"I cannot propose going back: {why}."
    reason = reason_of(q)
    if not reason:
        return f"Going back to the {to} undoes {UNDOES[to]}. Say it again with \"because ...\": the reason is recorded."
    return "rewind_project", {"to": to, "reason": reason}, f"Go back to the {to} step: it undoes {UNDOES[to]}"


def _no_wait(factory: Any, project: Any, persona: str, m: re.Match[str], q: str) -> Made:
    on = not m.group("wait")
    return ("change_settings", {"build_without_waiting": on, "reason": reason_of(q, _asked(q))},
            "Build without waiting for you" if on else "Wait for you before the first build")


def _outputs(factory: Any, project: Any, persona: str, m: re.Match[str], q: str) -> Made:
    from kernel import outputs

    named = [t for t in outputs.TARGETS if t in re.findall(r"[\w-]+", (m.group("list") or "").lower())]
    targets = named or outputs.proposed_targets(project)
    if not targets:
        return "No output is proposed for its audiences yet; the Outputs view lists what each audience may receive."
    return "choose_outputs", {"targets": targets, "reason": reason_of(q, _asked(q))}, f"Choose {', '.join(targets)}"


def _module_id(words: str) -> str | None:
    from kernel.modules import MODULES

    said = words.lower().strip()
    for mid, spec in MODULES.items():
        if said in (mid, str(spec.get("label") or "").lower()) or said.replace(" ", "") == mid:
            return mid
    return None


def _modules(factory: Any, project: Any, persona: str, m: re.Match[str], q: str) -> Made:
    from kernel.modules import enabled

    mid = _module_id(m.group("m"))
    if mid is None:
        from kernel.modules import MODULES

        return f"I know no module called {m.group('m')!r}; the modules are: {', '.join(MODULES)}."
    if EVERYWHERE.search(q):
        return ("Rihmasto-wide modules (every project that has no set of its own) are chosen in Settings > Modules: "
                "Take me there. For this project alone, ask inside it.")
    on = m.group("how").lower().split()[-1] in ("on", "enable")
    now = enabled(project)
    after = sorted(set(now) | {mid}) if on else [x for x in now if x != mid]
    if after == sorted(now) or after == now:
        return f"The {mid} module is already {'on' if on else 'off'} for this project."
    return ("set_modules", {"modules": after, "reason": reason_of(q, _asked(q))},
            f"Turn the {mid} module {'on' if on else 'off'} for this project only")


def _agent_sessions(factory: Any, project: Any, persona: str, m: re.Match[str], q: str) -> Made:
    from kernel.modules import enabled

    now = enabled(project)
    if "agentobs" in now:
        return "Agent sessions are already on for this project: its Agent sessions view shows them."
    return ("enable_agent_sessions", {"modules": [*now, "agentobs"], "reason": "turn on Agent observability"},
            "Turn on Agent sessions for this project only")


def _road(factory: Any, project: Any, persona: str, m: re.Match[str], q: str) -> Made:
    from kernel.roads import PavedRoads

    roads = sorted(PavedRoads.load(factory).roads)
    name = m.group("r").lower()
    if name not in roads:
        return f"There is no road {name!r}; the roads are: {', '.join(roads) or 'none yet (IT configures them)'}."
    return "choose_road", {"road": name}, f"Deploy on the {name} road"


def _start_here(factory: Any, project: Any, persona: str, m: re.Match[str], q: str) -> Made:
    hide = m.group("h").lower() == "hide"
    return "hide_start_here", {"hide": hide}, ("Hide" if hide else "Show") + " Start here for you on this project"


def _findings(factory: Any, project: Any, persona: str, m: re.Match[str], q: str) -> Made:
    from kernel.assistant_live import open_findings

    ids = list(dict.fromkeys(x.upper() for x in re.findall(r"\b[FP]-\d{1,4}\b", m.group("ids"), re.I)))
    rows = {str(r["id"]).upper(): r for r in open_findings(project)}
    if not rows:
        return f"{project.meta.get('title') or project.pid} has no open assessment finding: run the assessment first."
    gone = [i for i in ids if i not in rows]
    if gone:
        return f"{', '.join(gone)} is not an open finding of the latest assessment; open ones: {', '.join(rows)}."
    said = "; ".join(f"{i} ({rows[i]['severity']}, {rows[i]['perspective']}) {rows[i]['said']}" for i in ids)
    if len(ids) == 1:       # the finding the words name, said first (ASK1-AC-16)
        return "file_assessment_changes", {"findings": ids}, f"That finding is {said}: file it as a change card"[:300]
    return "file_assessment_changes", {"findings": ids}, f"File as change cards: {said}"[:300]


def _cancel(factory: Any, project: Any, persona: str, m: re.Match[str], q: str) -> Made:
    return "cancel_assessment", {}, f"Cancel the running assessment of {project.pid}"


def _align(factory: Any, project: Any, persona: str, m: re.Match[str], q: str) -> Made:
    from kernel.alignment_records import view

    v = view(project)
    if not v.get("scanned"):
        return "Its repository has not been read for alignment yet: ask \"read the repository for alignment\" first."
    items = [i for g in v["groups"] for i in g["items"]]
    named = [i["id"] for i in items if re.search(rf"(?<![\w-]){re.escape(i['id'])}(?![\w-])", q)]
    if not named and m.group("all"):
        named = [i["id"] for i in items if i["status"] in ("open", "changed")][:200]
    if not named:
        return "Name the alignment items (their ids are on Alignment), or say \"all open alignment items\"."
    verdict = m.group("v").lower()
    return ("decide_alignment", {"items": named, "verdict": verdict, "reason": reason_of(q)},
            f"{verdict.capitalize()} {len(named)} alignment item(s)")


def _reviewed(factory: Any, project: Any, persona: str, m: re.Match[str], q: str) -> Made:
    full = re.findall(r"\b[a-z0-9][a-z0-9-]{0,80}/(?:task|release|ledger|gate|assumption)/[\w.-]+", q)
    tasks = [f"{project.pid}/task/{t.upper()}" for t in re.findall(r"\bT-\d{3,6}\b", q, re.I)] if project else []
    items = list(dict.fromkeys(full + tasks))
    if not items:
        return "Name what you looked at, such as T-001; \"mark all reviewed\" marks the whole review."
    return "mark_reviewed", {"items": items}, f"Mark {', '.join(i.rsplit('/', 1)[-1] for i in items)} as seen"


def _digest(factory: Any, project: Any, persona: str, m: re.Match[str], q: str) -> Made:
    if m.group("off"):
        return "set_review_digest", {"off": True}, "Stop your morning digest"
    at = m.group("at") or "07:30"
    return "set_review_digest", {"at": at}, f"Send you the morning digest at {at} on weekdays"


def _settle(factory: Any, project: Any, persona: str, m: re.Match[str], q: str) -> Made:
    from kernel import agent_channel as ch

    mid = m.group("id").upper()
    try:
        msg = ch.get(project, mid)
    except ch.ChannelRefused as exc:
        return str(exc)
    if msg.get("kind") != "proposal" or msg.get("state") != "open":
        return f"{mid} is not an open proposal in the agent channel."
    verdict = "confirm" if m.group("v").lower() == "confirm" else "reject"
    return ("settle_channel_proposal", {"message": mid, "verdict": verdict, "note": reason_of(q)},
            f"{verdict.capitalize()} {mid}: {str(msg.get('text') or '')[:120]}")


def _dev_seen(factory: Any, project: Any, persona: str, m: re.Match[str], q: str) -> Made:
    return "mark_dev_seen", {}, "Mark the development briefing read"


def _enforce(factory: Any, project: Any, persona: str, m: re.Match[str], q: str) -> Made:
    on = not m.group("off")
    reason = reason_of(q)
    if not on and not reason:
        return ("An opt-out of the harness enforcement is a judgement with its reason: say it again with "
                "\"because ...\".")
    return ("set_enforcement", {"on": on, "reason": reason or _asked(q)},
            "Gnomon enforces on this project" if on else "Opt this project out of the harness enforcement")


def _repo(factory: Any, project: Any, persona: str, m: re.Match[str], q: str) -> Made:
    repo = (m.group("r") or m.group("r2")).strip().rstrip(".")
    return "set_enforcement_repo", {"repo": repo}, f"Read {repo} for its enforcement"


RULES: list[tuple[re.Pattern[str], Builder]] = [
    (re.compile(r"\b(?:set|change|lower|raise|put)\s+(?:the\s+)?(?:project'?s\s+)?autonomy(?:\s+cap)?\s+(?:to\s+|at\s+"
                r")?"
                r"(?P<n>[1-4])\b", re.I), _autonomy),
    (re.compile(r"\b(?:i\s+(?:have\s+)?looked\s+at|record\s+(?:my|a)\s+look\s+at)\s+(?:the\s+)?(?:checkpoint\s+(?:at\s"
                r"+|of"
                r"\s+)?(?:stage\s+)?(?P<s>[2-7])|stage\s+(?P<s2>[2-7])(?:'s)?\s+checkpoint)", re.I), _look),
    (re.compile(r"\bset\s+(?:a\s+|the\s+)?budget\s+(?:to\s+|of\s+)?(?P<b>\d+(?:\.\d+)?)\s*(?P<cur>[A-Za-z]{3}\b)?|"
                r"\bset\s+(?:the\s+)?checkpoints?\s+(?:at\s+|to\s+)?stages?\s+(?P<st>[2-7](?:\s*(?:,|and)\s*[2-7])*"
                r")", re.I),
     _tracking),
    (re.compile(_LEAD + r"(?:start|arm)\s+(?:the\s+)?autopilot\b(?:\s+for\s+(?P<n>\d{1,3})\s*(?P<u>hours?|h|days?|d|"
                r"minutes?|mins?|m)\b)?", re.I), _autopilot),
    (re.compile(r"\brevoke\s+(?:the\s+)?(?:delegation\s+)?(?P<id>DL-\d{1,9})\b", re.I), _revoke_delegation),
    (re.compile(r"\b(?:rewind|go\s+back)\s+(?:it\s+|the\s+project\s+)?to\s+(?:the\s+)?(?P<to>material|questions|spec|"
                r"plan)\b", re.I), _rewind),
    (re.compile(_LEAD + r"(?:build\s+without\s+waiting(?:\s+for\s+me)?|(?P<wait>wait\s+for\s+me\s+before\s+(?:the\s+)?"
                r"(?:first\s+)?build))\b", re.I), _no_wait),
    (re.compile(_LEAD + r"(?:choose|use|pick)\s+(?:the\s+)?(?:proposed\s+)?outputs?\b(?:\s*(?::|as)\s*(?P<list>[\w ,-]"
                        r"+)"
                r")?", re.I), _outputs),
    (re.compile(_LEAD + r"(?:turn\s+on|enable)\s+agent\s+(?:sessions|observability)\b", re.I), _agent_sessions),
    (re.compile(_LEAD + r"(?P<how>turn\s+on|enable|switch\s+on|turn\s+off|disable|switch\s+off)\s+(?:the\s+)?"
                r"(?P<m>[\w -]{2,40}?)\s+module\b", re.I), _modules),
    (re.compile(_LEAD + r"(?:use|choose)\s+(?:the\s+)?(?P<r>[a-z0-9][a-z0-9-]{1,40})\s+(?:paved\s+)?road\b", re.I),
     _road),
    (re.compile(_LEAD + r"(?P<h>hide|show)\s+start\s+here\b", re.I), _start_here),
    (re.compile(r"\bfile\s+(?:the\s+)?(?:assessment\s+)?(?:findings?\s+)?(?P<ids>[FP]-\d{1,4}(?:\s*(?:,|and)\s*[FP]-\d"
                r"{1,4})*)"
                r"\s+as\s+(?:a\s+)?changes?\b", re.I), _findings),
    (re.compile(_LEAD + r"(?:cancel|stop|abort)\s+(?:the\s+)?(?:running\s+)?assessment\b", re.I), _cancel),
    (re.compile(_LEAD + r"(?P<v>accept|reject)\s+(?:(?P<all>all(?:\s+the)?\s+open)\s+)?(?:the\s+)?alignment\s+items?\b",
                re.I), _align),
    (re.compile(_LEAD + r"mark\s+(?=[^?]*\b(?:T-\d{3,6}|/task/|/release/))[^?]{2,200}?\s+(?:as\s+)?(?:reviewed|seen)\b",
                re.I), _reviewed),
    (re.compile(_LEAD + r"(?:(?:send\s+me|set\s+up|turn\s+on)\s+(?:the\s+|a\s+|my\s+)?morning\s+digest(?:\s+at\s+"
                r"(?P<at>\d{1,2}:\d{2}))?|(?P<off>turn\s+off|stop)\s+(?:the\s+|my\s+)?morning\s+digest)", re.I),
     _digest),
    (re.compile(_LEAD + r"(?P<v>confirm|reject)\s+(?:the\s+)?(?:agent'?s\s+)?(?:proposed\s+answer\s+|proposal\s+)?"
                r"(?P<id>M-\d{1,9})\b", re.I), _settle),
    (re.compile(r"\b(?:mark\s+(?:the\s+)?(?:development|dev)\s+briefing\s+(?:as\s+)?read|i(?:'ve|\s+have)\s+read\s+th"
                r"e\s+"
                r"(?:development|dev)\s+briefing)\b", re.I), _dev_seen),
    (re.compile(_LEAD + r"(?:(?P<off>opt\s+(?:it\s+|this\s+project\s+)?out\s+of|turn\s+off)\s+(?:the\s+)?(?:gnomon'?s"
                        r"?\s+)?"
                r"(?:harness\s+)?enforcement|turn\s+(?:the\s+)?(?:harness\s+)?enforcement\s+(?:back\s+)?on)\b", re.I),
     _enforce),
    (re.compile(r"\b(?:read|use)\s+(?:the\s+)?repository\s+(?P<r>\S+)\s+for\s+(?:its\s+)?enforcement\b|"
                r"\bthe\s+repository\s+to\s+read\s+is\s+(?P<r2>\S+)", re.I), _repo),
]

NO_PROJECT: tuple[Builder, ...] = (_digest, _reviewed)     # Rihmasto-wide, or naming the project in the words


def _route(project: Any) -> str:
    return f"#/p/{project.pid}/overview" if project is not None and not project.pid.startswith("_") else "#/settings"


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """The operation the words ask for, proposed and checked; None when the words ask for none of these."""
    from kernel.parity_chat_more import NO_PROJECT as MORE_NO_PROJECT
    from kernel.parity_chat_more import RULES as MORE

    q = str(question or "").strip()
    if not q or q.endswith("?"):
        return None
    for pattern, build in [*RULES, *MORE]:
        m = pattern.search(q)
        if not m:
            continue
        if build not in (*NO_PROJECT, *MORE_NO_PROJECT) and (project is None or project.pid.startswith("_")):
            return out("That acts on one project: open the project first, or name it.", "#/projects", None)
        made = build(factory, project, persona, m, q)
        if isinstance(made, str):
            return out(made, _route(project), None)
        name, args, summary = made
        from kernel.assistant_ops import control

        return offer("", [op(factory, name, args, persona, project, summary)], _route(project), control(name))
    return None
