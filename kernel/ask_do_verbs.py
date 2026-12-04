"""More of what the cockpit does by a click, asked in Ask Rihma's own words, by rule (FR-ASK1, SW-ask-do-3, SW-ask-do-8).

A request whose control the cockpit has is read into that control's signed write, for the asking persona to confirm;
where the act stays in its own place (a download, a run of model jobs), the answer says why from the state and takes
the person there. Never "no model is set up" for a click the cockpit does:

- checks: "turn on the recommended checks" (Health's Enable recommended, each on its schedule), "turn the CI check
  off", "read the automatic checks from GitHub" (Health's own fix);
- notices and agents: "tell me when a check fails" (the automation Automations suggests), "hand the CI failure to
  Claude Code" (a nudge carrying the failing check's evidence);
- connections and parts: "test the connections", "remove the <name> part";
- the project: "file a change: <text>", "export the evidence", "advance it", "what kind of project is this?" (the
  kind, guessed or chosen, and its basis), "it's a python library, not a mobile app" (the signed kind change).
"""

from __future__ import annotations

import re
from typing import Any

from kernel.ask_do_more import _out
from kernel.govern_reads import title as _title

OPS: dict[str, tuple[str, str, str, tuple[str, ...], tuple[str, ...], str]] = {
    "remove_part": ("Take a part out of the project (its folder is untouched)", "POST", "/api/projects/{pid}/parts",
                    ("remove",), ("remove",), "parts_remove"),
    "set_kind": ("Set the project's kind of work", "PUT", "/api/projects/{pid}/settings", ("kind",), ("kind", "reason"),
                 "project_settings"),
}
_LEAD = r"^\W*(?:please\s+|rihma,?\s+)?"
RECOMMENDED = re.compile(_LEAD + r"(?:turn on|enable|switch on|set up)\s+(?:the\s+|all\s+(?:the\s+)?)?(?:recommended|"
                         r"suggested)\s+checks\b", re.I)
DISABLE = re.compile(_LEAD + r"(?:turn off|disable|switch off|deactivate)\b|" + _LEAD + r"(?:turn|switch)\b[^?.!]{1,40}"
                     r"\boff\s*[.!]?\s*$", re.I)
TELL_FAIL = re.compile(_LEAD + r"(?:(?:tell|notify|alert|ping|warn)\s+(?:me|us)|let\s+(?:me|us)\s+know)\b[^?.!]{0,25}"
                       r"\b(?:when|if|whenever)\b"
                       r"[^?.!]{0,40}\bfail", re.I)
HAND = re.compile(_LEAD + r"(?:hand|give|pass|send)\s+(?:the\s+|this\s+|that\s+)?(?P<what>[^?.!]{2,60}?)\s+(?:over\s+)?"
                  r"to\s+(?P<tool>claude(?:[ -]?code)?|cursor|codex|(?:the|a|an) (?:coding )?agent)\b", re.I)
TEST_ALL = re.compile(_LEAD + r"(?:test|check)\s+(?:the\s+|all\s+(?:the\s+)?|its\s+|every\s+|this\s+project'?s\s+)?"
                      r"connections\b", re.I)   # "this project's" too (FR-RCH3)
FILE_CHANGE = re.compile(_LEAD + r"(?:file|report|log|raise)\s+(?:a\s+|an\s+)?(?:change|change request|issue|bug)\s*"
                         r"[:—-]\s*(?P<text>.{3,300})$", re.I)
REMOVE_PART = re.compile(_LEAD + r"(?:remove|drop|detach|take out)\s+(?:the\s+)?(?P<name>[^?.!]{2,80}?)\s+part\b", re.I)
# "read the CI checks from GitHub", "import the GitHub checks", "pull the CI results from GitHub" (SW-ask-do-3)
_CI_VERB = r"\b(?:read|import|pull|fetch|get|load|sync)\b"
_CI_WORDS = r"\b(?:automatic checks|checks|ci|ci results|pipeline|workflows?|actions)\b"
CI_READ = re.compile(_CI_VERB + r"[^?.!]{0,30}" + _CI_WORDS + r"[^?.!]{0,20}\bgithub\b|" + _CI_VERB + r"[^?.!]{0,20}"
                     r"\bgithub\b[^?.!]{0,10}?" + _CI_WORDS, re.I)
EXPORT = re.compile(r"\b(?:export|download)\b[^?.!]{0,20}\bevidence\b", re.I)
ADVANCE = re.compile(_LEAD + r"(?:advance|continue|go on with)\s+(?:it|this|the project|the work)\s*[.!]?\s*$", re.I)
KIND_Q = re.compile(r"\bwhat (?:kind|type|sort) (?:of (?:work|project|thing)|is (?:it|this))\b|\bmikä\s+tyyppi\b", re.I)
KIND_SET = re.compile(r"^\W*(?:it'?s|it is|this is)\s+(?:an?\s+)?(?P<k>[^,.!?]{3,40}?)(?:,|\s+not\b|[.!]|$)|"
                      r"\bset\s+(?:the|its)\s+kind(?:\s+of\s+work)?\s+to\s+(?:an?\s+)?(?P<k2>[^,.!?]{3,40})", re.I)
# Words people say for a kind of work, beside each kind's own label (kernel/profiles.py PROFILES).
KIND_WORDS = {"library": "library_cli", "cli": "library_cli", "package": "library_cli", "sdk": "library_cli",
              "website": "web_service", "api": "web_service", "backend": "web_service", "mobile": "mobile_prototype",
              "android": "mobile_prototype", "ios": "mobile_prototype", "assistant": "agentic_workflow",
              "chatbot": "agentic_workflow", "connector": "integration", "etl": "data_pipeline", "game": "game"}
# Words that may stand beside a kind in "it's a small python library": the language, the size, the noun for it.
QUALIFIERS = frozenset({"python", "rust", "go", "node", "javascript", "typescript", "java", "kotlin", "swift", "small",
                        "simple", "tiny", "plain", "tool", "app", "application", "service", "site", "server", "project",
                        "prototype", "just", "really", "actually"})


def _only_a_kind(words: str) -> bool:
    """Whether "it's <words>" says only what kind of work it is: "it's a CLI tool", never "it is not a game", "it
    is failing on the api" or "this is the data I need" (each word a kind's own or one standing beside it)."""
    from kernel.profiles import PROFILES

    said = re.findall(r"[a-z]+", words.lower())
    own = {w for v in PROFILES.values() for w in re.findall(r"[a-z]+", str(v.get("label") or "").lower())}
    own = (own - {"or", "and", "a", "of"}) | set(KIND_WORDS) | QUALIFIERS
    return bool(said) and said[0] != "not" and all(w in own or w in ("a", "an") for w in said)



def recommended(factory: Any, project: Any, persona: str) -> dict[str, Any]:
    """Health's Enable recommended: each suggested check not on yet that can run as it is, on its schedule."""
    from kernel.ask_do import _health, enable_args, offer, op
    from kernel.checks import health as chealth

    rec = chealth.project_health(project)["recommended"]
    waiting = "; ".join(f"{w['label']} waits: {w['why']}" for w in rec.get("waiting") or [])
    if not rec.get("ready"):
        on = "every check suggested for it is on already" if not rec.get("missing") else "none can run as it is yet"
        return _out(f"For {rec['label']} I suggest {', '.join(rec['kinds'])}: {on}." + (f" {waiting}." if waiting
                                                                                       else ""),
                    _health(project.pid), "health_enable")
    made = [op(factory, "enable_check", enable_args(k), persona, project, f"Enable {k}, every "
               f"{enable_args(k)['every']}") for k in rec["ready"]]
    return offer(f"Suggested for {rec['label']} and not on yet: {', '.join(rec['ready'])}." + (f" {waiting}." if waiting
                                                                                              else ""),
                 made, _health(project.pid), "health_enable")


def disable(factory: Any, project: Any, persona: str, keys: list[str]) -> dict[str, Any]:
    """Health's Disable for each check named that is on; one that is not on is said so."""
    from kernel.ask_do import _health, offer, op
    from kernel.checks.store import enabled

    on = enabled(project)
    made = [op(factory, "disable_check", {"check": k}, persona, project, f"Disable the {k} check") for k in keys
            if k in on]
    off = [k for k in keys if k not in on]
    said = f"The {', '.join(off)} check {'is' if len(off) == 1 else 'are'} not on here, so there is nothing to turn " \
           "off." if off else "Its results are kept; Enable turns it on again."
    return offer(said, made, _health(project.pid), "health_disable") if made else _out(said, _health(project.pid),
                                                                                      "health_disable")


def tell_on_failure(factory: Any, project: Any, persona: str) -> dict[str, Any] | None:
    """"Tell me when a check fails": the automation Automations offers for it, accepted as its Set it up does."""
    from kernel.ask_do import offer, op
    from kernel.automation_suggest import scan

    found = next((x for x in scan(factory, project.pid)["suggestions"] if x["id"] == "check_failed"), None)
    if found is None:
        return None
    route = f"#/p/{project.pid}/automations"
    if found["state"] != "offered":
        return _out(f"{found['label']} is {found['state'].replace('_', ' ')} here already ({found['reason']}).", route,
                    "automations_suggest")
    made = [op(factory, "accept_suggestion", {"suggestion": "check_failed"}, persona, project,
               f"{found['label']}: {found['reason']}")]
    return offer("Automations suggests it for this project, as its Set it up does.", made, route,
                 "automations_suggest_accept")


def _failing(project: Any, keys: list[str]) -> dict[str, Any] | None:
    from kernel import health_causes

    rows = [r for r in health_causes.project_rows(project) if r["state"] not in ("ok", "gap")]
    return next((r for r in rows if r["check"] in keys or r.get("kind") in keys), None) if keys else \
        next(iter(rows), None)


def hand_over(factory: Any, project: Any, persona: str, m: re.Match[str]) -> dict[str, Any] | None:
    """"Hand the CI failure to Claude Code": a nudge to the agent, carrying the failing check's own evidence."""
    from kernel import assistant_ops, swarm
    from kernel.ask_do import named_checks, offer
    from kernel.swarm_chat import _tool

    keys = named_checks(m.group("what"))
    if not keys and not re.search(r"\bfail", m.group("what"), re.I):
        return None          # "hand T-002 to Claude Code": a task's own hand-off (kernel/start_here_chat.py)
    row = _failing(project, keys)
    if row is None:
        head = "Nothing named there is failing" if keys else "No check is failing"
        return _out(f"{head} on {_title(project)} now, so there is nothing to hand over: "
                    "Health shows each check's state.", f"#/p/{project.pid}/checks", "health_run")
    cause = row.get("cause") or {}
    to = _tool(m.group("tool"))
    text = (f"Fix the failing {row['check']} check on {_title(project)}: {cause.get('title') or 'it failed'}. "
            f"{cause.get('means') or ''} Its evidence is on Health ({row['check']}, Explain); its full brief (cause, "
            f"files, fix, how to verify): `rihmasto handoff {project.pid} --check {row['check']}`. Run the check again "
            "once it is fixed, and report back in the agent channel.").replace("  ", " ")
    reach = swarm.reach_for(project, to)
    p = assistant_ops.proposal(factory, "nudge_agent", {"project": project.pid, "to": to, "text": text,
                                                        "kind": "instruct"},
                               persona=persona, project=project, summary=f"Hand the {row['check']} failure to "
                                                                         f"{reach['target']}")
    # Take me there opens the check's Explain, whose Hand to a coding agent gives the check's own brief; the plan's
    # step opens that hand-off at once, the check chosen (FR-HLT2)
    why = f"{row['check']} ({cause['title']}). " if cause.get("title") else ""
    got = offer(f"{why}{reach['word']}: {reach['said']} Or press Hand to a coding agent on its Explain: the brief "
                "carries the cause, the files, the fix and how to verify.",
                [(p, None if p else "a nudge is not yours to send here")],
                f"#/p/{project.pid}/checks?explain={row['check']}", "health_handoff")
    step = {"id": "S-1", "title": f"Hand the {row['check']} failure to a coding agent", "available": True,
            "detail": "Opens Hand off to an agent with the check's own section: its cause, files and lines, the fix "
                      "and how to verify; copy, download or run it live. The hand-off is recorded naming the check.",
            "action": {"kind": "handoff", "to": to if to in ("claude-code", "codex", "cursor") else "generic",
                       "check": row["check"]}}
    return got | {"plan": {"goal": f"hand the {row['check']} failure to a coding agent", "steps": [step], "gaps": [],
                           "dropped": []}}


def test_all(factory: Any, project: Any, persona: str) -> dict[str, Any]:
    """Test on each connection the project has, one signed test each (the first four)."""
    from kernel.ask_do import offer, op
    from kernel.connect_chat import _items

    items = [x for x in _items(factory, project) if x.get("test")]
    route = f"#/p/{project.pid}/itdata"
    typed = __import__("kernel.conn_test_chat", fromlist=["typed"]).typed(factory, project, persona)   # FR-RCH3
    if not items:
        return _out(f"{_title(project)} has no connection with a Test of its own yet: Integrations and data lists "
                    f"what it connects to.{typed}", route, "conn_test_all" if typed else "itdata_map")
    made = [op(factory, "test_connection", {"item": x["id"], "project": project.pid}, persona, project,
               f"Test {x['label']}") for x in items[:4]]
    more = f" {len(items) - 4} more are on Integrations and data." if len(items) > 4 else ""
    return offer(f"Each test is kept and recorded.{more}{typed}", made, route, "connect_test")


def file_change(factory: Any, project: Any, persona: str, text: str) -> dict[str, Any] | None:
    """"File a change: ..." proposed as Report a change; not by rule where the module that shows Report is off, so
    the answer says that module is not enabled, as for any proposal (FR-MOD5)."""
    from kernel import modules
    from kernel.ask_do_more import task

    if "report" in modules.hidden_ids(project):
        return None
    return task(factory, project, persona, text)


def remove_part(factory: Any, project: Any, persona: str, name: str) -> dict[str, Any] | None:
    """Take out the part the words name, by its label, folder name or path; its folder is untouched."""
    from kernel import project_parts
    from kernel.ask_do import offer, op

    said = {w for w in re.findall(r"[a-z0-9]+", name.lower()) if w not in ("the", "a", "an")}
    rows = project_parts.parts(project)

    def fits(r: dict[str, Any]) -> bool:
        return bool(said) and said <= set(re.findall(r"[a-z0-9]+", f"{r.get('label') or ''} {r['path']}".lower()))

    hits = [r for r in rows if fits(r)]
    route = f"#/p/{project.pid}/overview"
    if len(hits) != 1:
        listed = "; ".join(str(r.get("label") or r["path"]) for r in rows[:6]) or "none"
        return _out(f"Say which part: {'several fit' if hits else 'none fits'}. Its parts: {listed}.", route, "parts")
    r = hits[0]
    made = [op(factory, "remove_part", {"remove": r["path"]}, persona, project,
               f"Take {r.get('label') or r['path']} out of {_title(project)}")]
    return offer("Its folder is untouched; only the project stops counting it as a part.", made, route, "parts")


def ci_read(factory: Any, project: Any, persona: str) -> dict[str, Any]:
    """Health's own fix that reads the automatic checks from GitHub, where it fits; else its CI/CD status check: turned
    on when it is off, run when it is on, with why GitHub cannot be read yet when no GitHub repository is known."""
    from kernel import health_fixes
    from kernel.ask_do import _health, offer, op, run_named

    fix = next((f for f in health_fixes.provide(factory, project) if f.id == "health.ci.read"), None)
    if fix is not None:
        made = [op(factory, "apply_fixes", {"fixes": [fix.id], "projects": [project.pid]}, persona, project,
                   fix.title)]
        return offer(f"{fix.evidence.get('said', '')}.".lstrip("."), made, _health(project.pid), "fixes_apply")
    got = run_named(factory, project, persona, ["ci"])
    repo = health_fixes._repo_said(project, "ci") or {}
    if repo.get("slug"):
        return got
    named = __import__("kernel.ci_repo_chat", fromlist=["for_project"]).for_project(factory, project, persona)
    if named.get("propose"):        # GitHub has a repository with its name: read from it (FR-HLT2)
        return named
    why = f" ({repo['why']})" if repo.get("why") else ""
    return {**got, "answer": f"There is no GitHub repository known for {_title(project)} yet{why}, so its automatic "
                             "checks cannot be read from GitHub until one is named. " + got["answer"]
                             + " " + named["answer"]}


def export(project: Any) -> dict[str, Any]:
    return _out(f"The evidence pack of {_title(project)} is a zip you download, so it is not a write for me to "
                "confirm: Take me there opens Evidence, then press Export evidence pack.",
                f"#/p/{project.pid}/evidence",
                "export_evidence")


def advance(project: Any) -> dict[str, Any]:
    """Advance when it may; else what holds it (a refused run first) and its first step, with Take me there to that
    step's own place (Models setup for a refused run), never the Overview with nothing to press (FR-NXT1)."""
    from kernel import next_step
    from kernel.ask_records_read import lead_route
    from kernel.run_refusal import standing

    nxt = next_step.next_step(project)
    if not any(a.get("id") == "advance" for a in nxt.get("actions") or []):
        lead = next((a for a in nxt.get("actions") or [] if a.get("label")), None)
        refused = standing(project)
        held = refused["said"] if refused else f"it waits for {nxt.get('waits_for')}"
        route, control = lead_route(project, lead) if lead else (f"#/p/{project.pid}/overview", None)
        return _out(f"{_title(project)} cannot advance now: {held}." + (f" Next: {lead['label']}." if lead else ""),
                    route, control)
    return _out(f"{_title(project)} is ready for {nxt.get('waits_for')}. Advance runs it as model jobs (the agents' "
                "cells and the gate's tests), so it is pressed on its Overview, where its progress shows live: Take me "
                "there.", f"#/p/{project.pid}/overview", None)


def _kind_said(words: str) -> str | None:
    """The kind of work the words name: a kind's own label words, or a word people use for it."""
    from kernel.profiles import PROFILES

    said = set(re.findall(r"[a-z]+", words.lower()))
    for word, kind in KIND_WORDS.items():
        if word in said:
            return kind
    scored = [(len(said & set(re.findall(r"[a-z]+", str(v.get("label") or "").lower())) - {"or", "a", "and"}), k)
              for k, v in PROFILES.items()]
    best = max(scored, default=(0, None))
    return best[1] if best[0] else None


def kind_now(project: Any) -> dict[str, Any]:
    """What kind of work it is taken to be, guessed or chosen, and on what basis; how to change it."""
    from kernel.profiles import PROFILES
    from kernel.start_here import _kind_of_work, understood

    kind, guessed = _kind_of_work(project)
    label = (PROFILES.get(str(kind or "").replace(" ", "_")) or {}).get("label") or kind
    u = understood(project)
    state = (f"{label}, a guess Rihma made from {u['basis']}: confirm it" if kind and guessed else
             f"{label}, chosen" if kind else "not chosen yet")
    return _out(f"{_title(project)}'s kind of work: {state}. To change it, say \"it's a <kind>\" (for example a "
                "library or command-line tool, a web app or service), or choose it in Project settings.",
                f"#/p/{project.pid}/overview", "kind_not_chosen")


def set_kind(factory: Any, project: Any, persona: str, words: str, question: str) -> dict[str, Any] | None:
    from kernel.ask_do import offer, op
    from kernel.profiles import PROFILES

    kind = _kind_said(words)
    if kind is None:
        return None
    label = PROFILES[kind]["label"]
    if project.meta.get("profile") == kind:
        return _out(f"{_title(project)} is a {label} already.", f"#/p/{project.pid}/overview", "kind_not_chosen")
    made = [op(factory, "set_kind", {"kind": kind, "reason": f"said in Ask Rihma: {question.strip()[:200]}"}, persona,
               project, f"Set {_title(project)}'s kind of work to {label}")]
    return offer("A new kind of work asks again what this kind needs; what was done is kept.", made,
                 f"#/p/{project.pid}/overview", "kind_not_chosen")


def _kind(factory: Any, q: str, project: Any, persona: str) -> dict[str, Any] | None:
    if KIND_Q.search(q):
        return kind_now(project)
    m = KIND_SET.search(q)
    if m is None or (m.group("k") and not _only_a_kind(m.group("k"))):
        return None
    return set_kind(factory, project, persona, m.group("k") or m.group("k2"), q)


def _checks(factory: Any, q: str, project: Any, persona: str) -> dict[str, Any] | None:
    from kernel.ask_do import named_checks

    if RECOMMENDED.search(q):
        return recommended(factory, project, persona)
    keys = named_checks(q)
    return disable(factory, project, persona, keys) if keys and DISABLE.search(q) else None


# In this order: the first pattern that matches and gets an answer wins.
RULES: tuple[tuple[re.Pattern[str] | None, Any], ...] = (
    (None, _checks),
    (TELL_FAIL, lambda f, q, p, who: tell_on_failure(f, p, who)),
    (HAND, lambda f, q, p, who: hand_over(f, p, who, HAND.search(q))),   # type: ignore[arg-type]
    (TEST_ALL, lambda f, q, p, who: test_all(f, p, who)),
    (FILE_CHANGE, lambda f, q, p, who: file_change(f, p, who, FILE_CHANGE.search(q).group("text"))),  # type: ignore
    (REMOVE_PART, lambda f, q, p, who: remove_part(f, p, who, REMOVE_PART.search(q).group("name"))),  # type: ignore
    (CI_READ, lambda f, q, p, who: ci_read(f, p, who)),
    (EXPORT, lambda f, q, p, who: export(p)),
    (ADVANCE, lambda f, q, p, who: advance(p)),
    (None, _kind),
)


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """The request's answer by rule inside a project, or None when the words are none of these."""
    from kernel.learn import FACTORY_PID

    q = " ".join(str(question or "").rsplit("\n\nNow: ", 1)[-1].split())
    if not q or project is None or project.pid == FACTORY_PID or q.startswith("[UI focus"):
        return None
    for pattern, handle in RULES:
        got = handle(factory, q, project, persona) if pattern is None or pattern.search(q) else None
        if got is not None:
            return got
    return None


__all__ = ["OPS", "answer", "kind_now", "recommended", "set_kind"]
