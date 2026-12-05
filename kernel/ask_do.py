"""Ask Rihma does what the cockpit does by a click, by rule and with no model (FR-ASK1, UI and chat parity).

A request to act that the cockpit can do is read here into the same signed write its button makes (kernel/
assistant_ops.py), for the asking persona to confirm, or into the answer that does the reading part itself: never a
view described, never "no model is set up". The words are read narrowly; anything else is left to the other answerers.

- checks: "run all checks" (one run per enabled check, as Health's Run all checks now), "run the secret scan again",
  "turn on the tests check", "fix the CI check" or "use the project's own test runner" (Health's own fixes);
- automations: "set up tests on every commit" (the suggestion), "add an automation that runs the tests every night"
  (a draft, kernel/automation_compose.py), "set up a watch" (or which automations already watch it);
- the assessment: "run the assessment"; "file the top finding as a change" names the finding and opens it;
- decisions: "retry C-0061", "approve the upstream change" (the one open card the words name), "show me open
  decisions" (each by id and whose it is);
- code and machines: "sync from upstream", "connect it to the GPU machine", "add the machine this comes from", "add
  <name> as a machine" (from the project's origin, kernel/connect_chat.py ``register``);
- the rest: "show me the knowledge graph", "collect end-user feedback", "create a task to ...", "close the
  incidents for the checks", "install the packages".

Who may confirm each write is checked as the route checks it (kernel/ask_gate.py); a refused one says whose it is.
"""

from __future__ import annotations

import re
from typing import Any

from kernel import ask_do_more as more

_CID = re.compile(r"\bC-\d{1,9}\b", re.I)
RUN = r"\b(?:run|re-?run|start|redo|re-?scan|re-?check|aja|ajaa)\b"
RUN_ALL = re.compile(RUN + r"[^?.!]{0,25}\b(?:(?:the )?health checks?|all (?:the |its |my )?checks|(?:the|its|my) "
                     r"checks|every check|checks again|kaikki tarkistukset)\b", re.I)
ENABLE = re.compile(r"\b(?:turn on|enable|switch on|activate)\b|\badd\b[^?.!]{0,25}\bchecks?\b", re.I)
SUGGESTED = re.compile(r"\b(?:suggested|recommended|missing) checks\b", re.I)
FIX = re.compile(r"\bfix\b[^?.!]{0,30}\b(?:check|scan|ci|tests?|health)\b|\b(?:use|run with)\b[^?.!]{0,30}\bown "
                 r"test runner\b", re.I)
ON_COMMIT = re.compile(r"\b(?:tests?|checks?)\b[^?.!]{0,40}\b(?:on|every|each|after)\s+(?:every\s+)?(?:commit|push)",
                       re.I)
SCHEDULE = re.compile(r"\b(?:automation|automate|automaatio\w*|every (?:night|day|morning|hour|week)|nightly|daily|"
                      r"hourly|weekly|on a schedule|öisin|joka (?:yö|päivä|aamu))\b", re.I)
ASSESS = re.compile(r"\b(?:run|start|redo|do)\b[^?.!]{0,15}\b(?:the|an?|a new) assessment\b(?![^?.!]*\bof\b)", re.I)
WATCH = re.compile(r"\b(?:set up|add|create|start|turn on)\b[^?.!]{0,15}\bwatch\b|^\W*(?:please\s+)?watch\s+(?:it|this|"
                   r"the (?:project|repo\w*|code))\b", re.I)
# A question about how things stand, not a request: "how do I run all checks?" is answered elsewhere.
ASKING = re.compile(r"^\W*(?:(?:please|rihma|hey|ok),?\s+)*(?:how|where|what|why|which|who|when|is|are|does|did|"
                    r"should|mikä|mitä|missä|miksi|miten|onko|kuka)\b", re.I)
# A request put to someone else ("ask the agent on laptop to run the tests"), and one whose words a form takes.
ELSEWHERE = re.compile(r"^[^a-z]*(?:ask|tell|have|let|nudge|instruct|ping|message)[ ](?!me\b|us\b)", re.I)
GENERATE = re.compile(r"^[^a-z]*(?:generate|describe|write)[ ]", re.I)
CONSOLE = re.compile(r"\b(?:console|terminal|shell)\b", re.I)
# Aliases a person says for a check, beside its catalogue label and key.
ALIASES = {"secret scan": "secrets", "secrets": "secrets", "tests": "tests", "test suite": "tests", "test check":
           "tests", "the tests": "tests", "ci": "ci", "pipeline": "ci", "dependency": "dependencies",
           "dependencies": "dependencies", "licence": "licences", "license": "licences", "sbom": "sbom",
           "probe": "probe", "testit": "tests", "testejä": "tests", "testi": "tests", "salaisuudet": "secrets",
           "salaisuusskannaus": "secrets", "salaisuusskannauksen": "secrets", "riippuvuudet": "dependencies",
           "lisenssit": "licences"}


def named_checks(question: str) -> list[str]:
    """The checks a request names, by label, key or a word people use for it, in the order of the catalogue."""
    from kernel.checks import catalogue

    low = f" {question.lower()} "
    found = [k for word, k in ALIASES.items() if re.search(rf"\b{re.escape(word)}\b", low)]
    for key, c in catalogue().items():
        if c.label.lower() in low or f" {key.replace('_', ' ')} check" in low:   # "the agent check", not "agents"
            found.append(key)
    return list(dict.fromkeys(found))


def out(text: str, route: str | None, control: str | None = None, propose: list[Any] | None = None,
        matches: list[str] | None = None) -> dict[str, Any]:
    return {"answer": text, "navigate": {"route": route, "control": control} if route else None,
            "propose": [p for p in propose or [] if p], "dropped": [], "sources": [], "by": "rule",
            "matches": matches or ([control] if control else [])}


def op(factory: Any, name: str, args: dict[str, Any], persona: str, project: Any, summary: str
       ) -> tuple[dict[str, Any] | None, str | None]:
    """One operation, checked as Confirm will send it: (the proposal, None) or (None, why it is not offered)."""
    from kernel import assistant_ops

    full = {"op": name, **args, "summary": summary}
    why = assistant_ops.check(factory, project, persona, dict(full))
    if why:
        return None, why
    return assistant_ops.proposal(factory, name, args, persona=persona, project=project, summary=summary), None


def offer(text: str, made: list[tuple[dict[str, Any] | None, str | None]], route: str, control: str) -> dict[str, Any]:
    """The answer with what is proposed, or why nothing could be: whose act it is."""
    props = [p for p, _ in made if p]
    whys = [w for p, w in made if not p and w]
    if props:
        names = "; ".join(str(p["args"].get("summary")) for p in props)
        return out(f"{text} I propose, by rule: {names}. Nothing is done yet: it runs only when you confirm it below, "
                   "signed with your name.".lstrip(), route, control, props)
    return out(f"{text} I cannot propose it here: {whys[0] if whys else 'nothing to do'}.".lstrip(), route, control)


def _health(pid: str) -> str:
    return f"#/p/{pid}/checks"


def run_all(factory: Any, project: Any, persona: str) -> dict[str, Any]:
    """Health's Run all checks now: one run per enabled check; none enabled, the suggested ones to turn on."""
    from kernel.checks import health as chealth

    h = chealth.project_health(project)
    rows = h["checks"]
    title = project.meta.get("title") or project.pid
    if not rows:
        rec = h["recommended"]
        made = [op(factory, "enable_check", enable_args(k), persona, project, f"Enable {k}") for k in rec["kinds"][:4]]
        return offer(f"{title}: no check is enabled yet, so there is nothing to run. Its kind ({rec['label']}) "
                     "should have: " + ", ".join(rec["kinds"]) + ".", made, _health(project.pid), "health_enable")
    made = [op(factory, "run_check", {"check": r["check"]}, persona, project, f"Run {r['label']} now")
            for r in rows]
    gap = _gap(project, ["tests"])
    return offer(f"{title} has {len(rows)} check(s) enabled: " + ", ".join(r["label"] for r in rows)
                 + ". Each run is recorded on Health, as Run all checks now does."
                 + (f" The Test suite would end not measured again: {_gap_said(gap)}" if gap else ""), made,
                 _health(project.pid), "health_run")


def run_named(factory: Any, project: Any, persona: str, keys: list[str]) -> dict[str, Any]:
    """Run the checks the words name; one that is not enabled is proposed to be turned on first."""
    from kernel.checks import catalogue
    from kernel.checks.store import enabled

    on, cat = set(enabled(project)), catalogue()
    said = {k: cat[k].label if k in cat else k for k in keys}
    first = _own_way(project, keys)
    if first:                      # a run would fail the same way: Health's fix that runs them its own way (SWO1)
        fix, lead = first
        return offer(lead, [op(factory, "apply_fixes", {"fixes": [fix["id"]], "projects": [project.pid]}, persona,
                               project, fix["title"])], _health(project.pid), "fixes_apply")
    gap = _gap(project, keys)          # no test can run here and Rihma has no fix: the person's step first (FR-NXT1)
    later = ", once that is done" if gap else ""
    made = [op(factory, "run_check", {"check": k}, persona, project, f"Run {said[k]} now{later}") if k in on else
            op(factory, "enable_check", enable_args(k), persona, project, f"Enable {said[k]} (it is not on yet)")
            for k in keys]
    if gap is not None:
        return offer(_gap_said(gap), made, gap["route"], gap["control"] or "health_run")
    return offer(" ".join(_stated_way(project, keys) + ["Its last result and evidence are on Health."]), made,
                 _health(project.pid), "health_run")


def _gap(project: Any, keys: list[str]) -> dict[str, Any] | None:
    from kernel.test_gap import gap

    return gap(project) if "tests" in keys else None


def _gap_said(gap: dict[str, Any]) -> str:
    return f"{gap['title']} first. {gap['why'][:1].upper()}{gap['why'][1:]}."


def _own_way(project: Any, keys: list[str]) -> tuple[dict[str, Any], str] | None:
    """Health's ready fix for a named check that cannot measure it now (tests run from the wrong folder), with the
    project's own way said; None when there is none."""
    from kernel.assistant_work import _tests_lines
    from kernel.start_here_facts import health_fix

    fix = next((f for f in (health_fix(project, k) for k in keys) if f), None)
    if fix is None:
        return None
    lines = _tests_lines(project) if "tests" in keys else []
    return fix, " ".join(lines or [f"{fix['title']} first: a run now would not measure it."])


def _stated_way(project: Any, keys: list[str]) -> list[str]:
    """The project's own test commands, said beside the proposal to run or enable its Test suite (FR-AGC1)."""
    from kernel.assistant_work import _tests_lines

    return _tests_lines(project) if "tests" in keys else []


def enable_args(key: str) -> dict[str, Any]:
    """Health's Enable: the check with the schedule it suggests, else every day as Health sends (SW-ask-do-5)."""
    from kernel.checks import catalogue

    c = catalogue().get(key.split(":")[0])
    return {"check": key, "every": (c.every if c is not None else None) or "1d"}


def enable_named(factory: Any, project: Any, persona: str, keys: list[str]) -> dict[str, Any]:
    """Turn on the checks named, each on its schedule; one already on keeps its schedule and is offered a run."""
    from kernel.checks.store import enabled

    kept = enabled(project)
    made = [op(factory, "run_check", {"check": k}, persona, project, f"Run the {k} check now") if k in kept else
            op(factory, "enable_check", enable_args(k), persona, project,
               f"Enable the {k} check, every {enable_args(k)['every']}") for k in keys]
    on = [f"The {k} check is already on" + (f", every {kept[k]['every']}" if kept[k].get("every") else
                                             ", with no schedule: it runs when someone runs it") + "."
          for k in keys if k in kept]
    tail = "It then runs on its schedule, and Run now runs it at once." if len(on) < len(keys) else ""
    return offer(" ".join([*on, tail]).strip(), made, _health(project.pid), "health_enable")


def enable_suggested(factory: Any, project: Any, persona: str) -> dict[str, Any]:
    """Health's suggested checks for its kind that are not on yet, each proposed as Health's Enable does."""
    from kernel.checks import health as chealth

    h = chealth.project_health(project)
    on = {r["check"] for r in h["checks"]}
    keys = [k for k in h["recommended"]["kinds"] if k not in on]
    if not keys:
        return out(f"Every check Health suggests for {project.meta.get('title') or project.pid} "
                   f"({h['recommended']['label']}) is on already.", _health(project.pid), "health_run")
    return enable_named(factory, project, persona, keys[:4])


def fix_named(factory: Any, project: Any, persona: str, keys: list[str], question: str) -> dict[str, Any]:
    """Health's own fixes for the checks named (or the test runner), proposed as its Fix button applies them."""
    from kernel import health_fixes

    keys = keys or (["tests"] if re.search(r"runner", question, re.I) else [])
    fixes = [f for f in health_fixes.provide(factory, project)
             if not keys or (f.args.get(project.pid) or {}).get("check") in keys
             or any(f.id.startswith(f"health.{k}.") for k in keys)]
    if not fixes:
        return _no_fix(project, keys)
    made = [op(factory, "apply_fixes", {"fixes": [f.id], "projects": [project.pid]}, persona, project, f.title)
            for f in fixes[:2]]
    return offer(" ".join(f"{f.title}: {f.evidence.get('said', '')}." for f in fixes[:2]), made,
                 _health(project.pid), "fixes_apply")


def _no_fix(project: Any, keys: list[str]) -> dict[str, Any]:
    """No Health fix to apply: what the check's cause says to do, from its state; missing packages are installed the
    project's own way in the Console (SW-ask-do-3); when no test can run here, the person's step first (FR-NXT1)."""
    from kernel import health_causes

    gap = _gap(project, keys or ["tests"])
    if gap is not None:
        return out(_gap_said(gap), gap["route"], gap["control"] or "health_run")
    row = next((r for r in health_causes.project_rows(project) if r["check"] in keys and r["state"] != "ok"), None)
    cause = (row or {}).get("cause") or {}
    if cause.get("id") == "tests_missing_deps":
        return more.install(project)
    said = f" {cause['title']}: {cause.get('fix')}" if cause.get("title") else ""
    return out(f"Health has no fix of its own for {', '.join(keys) or 'that'} on "
               f"{project.meta.get('title') or project.pid} now.{said} Its Explain shows the evidence.",
               _health(project.pid) + (f"?explain={keys[0]}" if keys else ""), "health_run")


def _checks(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    from kernel import itops_chat

    if itops_chat.RUN_FAMILY.search(question) or itops_chat.RUN_SET.search(question):
        return None          # "run the TLS checks", "run the IT checks": what IT checks answers (FR-ITO1)
    if RUN_ALL.search(question):
        return run_all(factory, project, persona)
    keys = named_checks(question)
    if FIX.search(question):
        return fix_named(factory, project, persona, keys, question)
    if ENABLE.search(question) and SUGGESTED.search(question):   # Health's suggested checks, the ones not on yet
        return enable_suggested(factory, project, persona)
    if not keys or CONSOLE.search(question):     # "run the tests in the console": the Console's (assistant_work)
        return None
    if ENABLE.search(question):
        return enable_named(factory, project, persona, keys)
    if re.search(RUN, question, re.I) and not SCHEDULE.search(question):
        return run_named(factory, project, persona, keys)
    return None


def on_commit(factory: Any, project: Any, persona: str, lead: str = "") -> dict[str, Any]:
    """Tests on every commit: the suggestion Automations offers, accepted; or that it is set up already."""
    from kernel.automation_suggest import scan

    found = next((x for x in scan(factory, project.pid)["suggestions"] if x["id"] == "tests_on_commit"), None)
    route = f"#/p/{project.pid}/automations"
    if found is None:
        return out("Tests on every commit is not offered for this project: it has no test command Rihmasto knows. "
                   "Name one as a Health Test suite check first.", _health(project.pid), "health_enable")
    if found["state"] != "offered":
        return out(f"Tests on every commit is {found['state'].replace('_', ' ')} here already ({found['reason']}).",
                   route, "automations_suggest")
    made = [op(factory, "accept_suggestion", {"suggestion": "tests_on_commit"}, persona, project,
               f"{found['label']}: {found['reason']}")]
    return offer(f"{lead}Automations suggests running its tests on every new commit, from the project's shape.", made,
                 route, "automations_suggest_accept")


def _automating(question: str) -> bool:
    """An automation asked for: named ("make an automation that ..."), or a schedule with something to run."""
    if GENERATE.match(question):     # "generate an automation ...": its words go to Describe it (FR-CPL1)
        return False
    named = re.search(r"\bautoma(?:t|atio)", question, re.I) is not None     # "automation", "automaatio"
    return named or (SCHEDULE.search(question) is not None and re.search(RUN, question, re.I) is not None)


def automation(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """A described automation (when and what), drafted by rule for the person to confirm."""
    from kernel import setup_chat

    # "an automation that runs the tests": the rules read "to run the tests", which also names it well
    said = re.sub(r"\b(?:that|which) (?:runs|run)\b", "to run", question, flags=re.I)
    said = " ".join("run" if w.lower() in ("runs", "running") else w for w in said.split())
    drafted = setup_chat.describe_answer(factory, project, said, persona, None)
    if drafted is None and project is not None and "tests" in named_checks(question):
        return on_commit(factory, project, persona, "Say when it should run (\"every night\") for a schedule; ")
    return drafted


def assessment(factory: Any, project: Any, persona: str) -> dict[str, Any]:
    made = [op(factory, "run_assessment", {}, persona, project, "Assess the project now")]
    return offer("The assessment reads its code from five perspectives; its progress shows live.", made,
                 f"#/p/{project.pid}/assessment", "run_assessment")


def watch(factory: Any, project: Any, persona: str) -> dict[str, Any]:
    from kernel import adopt, adopt_watch

    if not adopt.is_adopted(project):
        return out(f"A watch follows a project adopted from its repository; {project.meta.get('title') or project.pid} "
                   "is not, so its checks on Health and its automations do the watching.",
                   f"#/p/{project.pid}/automations", "automations_all")
    v = adopt_watch.view(project)
    route = f"#/p/{project.pid}/overview"
    if v["watching"]:
        return out(f"Already watching it: {v['line'].removeprefix('Watching: ')}. Each is an automation you can "
                   "pause or change on Automations.", f"#/p/{project.pid}/automations", "automations_all")
    made = [op(factory, "set_watch", {"parts": ["commits", "weekly", "failures"]}, persona, project,
               "Watch new commits, weekly activity by area and failed checks")]
    return offer("A watch sends new commits to Review, a weekly summary by area and failed checks to Incidents.", made,
                 route, "watch_setup")


RULES: tuple[tuple[re.Pattern[str] | None, Any], ...] = (
    (ON_COMMIT, lambda f, q, p, who: on_commit(f, p, who)),
    (None, lambda f, q, p, who: automation(f, q, p, who) if _automating(q) else None),
    (None, _checks),
    (ASSESS, lambda f, q, p, who: assessment(f, p, who)),
    (WATCH, lambda f, q, p, who: watch(f, p, who)),
)


def _across(factory: Any, q: str, project: Any, persona: str, asked: bool) -> dict[str, Any] | None:
    """Across projects: an automation is drafted "for every project", to confirm; a request to act with no project
    open is answered for the project it is about (kernel/ask_do_across.py, SW-ask-5); else Rihmasto's own cards, or
    a project the words name."""
    from kernel import ask_do_across

    if not asked and _automating(q):
        drafted = automation(factory, q, None, persona)
        if drafted is not None:      # "the automatic checks from GitHub" names no automation: a request, read on
            return drafted
    got = ask_do_across.answer(factory, q, persona) if not asked and project is None else None
    return got if got is not None else more.answer(factory, q, project, persona)


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """The do-request's answer by rule, or None when the words are not one of these."""
    from kernel.learn import FACTORY_PID

    q = " ".join(str(question or "").rsplit("\n\nNow: ", 1)[-1].split())
    here = None if project is None or project.pid == FACTORY_PID else project
    asked = not q or q.startswith("[UI focus") or ASKING.match(q) is not None or ELSEWHERE.match(q) is not None
    if here is None:
        return _across(factory, q, project, persona, asked)
    if not asked:
        for pattern, handle in RULES:
            got = handle(factory, q, project, persona) if pattern is None or pattern.search(q) else None
            if got is not None:
                return got
    return more.answer(factory, q, project, persona)
