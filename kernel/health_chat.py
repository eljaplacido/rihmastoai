"""Ask Rihma on a project's health, by rule from the records (FR-CHK1 with FR-HEAL1): guide, don't describe.

"Is this project healthy?", "What failed and what should I do?", "What checks should this project have?" and
"Why did AU-001 fail?" are answered from what is recorded (and, FR-HLT1, "why is the secret scan failing?", "is it
real?", "fix my health": each problem's cause, what it means, whether it is real and Health's fix, proposed for a
person to confirm, on one project or across every project): the failing checks with their last result, the open
incidents with the remedy Rihmasto offers first, the checks suggested for the solution type and which are not on
yet, an automation's last runs. Each answer ends with the next step and opens the view where it is taken. Nothing
is changed here; a person acts on the view it opens.
"""

from __future__ import annotations

import re
from typing import Any

HEALTH = re.compile(r"\b(?:healthy|health of|how is (?:it|this|the project) doing|is (?:it|this|everything) (?:ok|fine|"
                    r"alright)|terve|kunnossa)\b", re.I)
FAILED = re.compile(r"\b(?:what (?:failed|fails|is failing|broke|went wrong)|what'?s (?:failing|broken|wrong)|"
                    r"what should i do (?:about|with) (?:it|that|this|the (?:failure|failures|error))|anything failing|"
                    r"(?:what|which) checks? (?:are |is )?(?:failing|failed|red|broken)|mikä epäonnistui)", re.I)
# "Which checks fail?" names the failing checks (FR-PST1), never only the suggested ones
FAILING_CHECKS = re.compile(r"\b(?:what|which|any) (?:checks?|tests?)\b.{0,20}\b(?:fail\w*|red|broken)\b|"
                            r"\bmitkä (?:tarkistukset|testit)\b.{0,20}\bepäonnistu", re.I)
CHECKS = re.compile(r"\b(?:what|which) checks\b|\bchecks? should\b|\brecommended checks\b|\bmitä tarkistuksia\b", re.I)
AUTOMATION = re.compile(r"\b(AU-\d{3,6})\b", re.I)
# op -> (label, method, path template, the arguments it needs, the arguments it sends, the map's control)
OPS: dict[str, tuple[str, str, str, tuple[str, ...], tuple[str, ...], str]] = {
    "mark_check_secret": ("Mark secret-scan hits a fixture, or confirm them real", "POST",
                          "/api/projects/{pid}/checks/secrets/marks", ("files", "verdict"),
                          ("files", "verdict", "reason"), "health_secret_mark"),
    # a check paused keeps its settings, schedule and what a failure does; Disable is what removes them (FR-CHK1)
    "pause_check": ("Pause a check (its settings kept)", "POST", "/api/projects/{pid}/checks/{check}/pause",
                    ("check",), ("reason",), "checks_pause"),
    "resume_check": ("Resume a paused check", "POST", "/api/projects/{pid}/checks/{check}/resume", ("check",), (),
                     "checks_resume"),
}
# "pause the secrets check", "resume the tests check", "pause all checks": a do-request, said first in the words
PAUSE = re.compile(r"^\W*(?:please\s+|(?:can|could) you\s+)?(?P<verb>pause|resume|unpause|un-pause)\b(?P<rest>.*)",
                   re.I | re.S)
# Words that make a pause about a check: "the pipeline" or "the health page" alone is the project's or a view's
CHECK_WORD = re.compile(r"\b(?:checks?|scans?|audits?|tarkistu\w*)\b", re.I)
PLAIN = {"ci": r"\bci\b"}           # a check named without the word check: never "pipeline" for the ci check
MARK = re.compile(r"\bmark\s+(?P<files>[\w./\\-]+(?:\s*(?:,|and)\s*[\w./\\-]+)*)\s+(?:as\s+)?(?:an?\s+)?"
                  r"(?P<verdict>fixtures?|real)\b(?:\s*(?:because|:|-)\s*(?P<reason>.+))?", re.I)
# FR-HLT1: what a failure means, whether it is real, and Health's fixes; across the factory too
WHY = re.compile(r"\b(?:why (?:is|are|did|does) .{0,60}(?:fail|red|grey|gray|not measured)\w*|is (?:it|this|that|"
                 r"anything) (?:real|actually \w+|dangerous)|real (?:failure|problem|secret|leak)s?\b|just noise|"
                 r"what does (?:it|this|that|the (?:failure|secret scan|health)\w*) mean|fix (?:my|the) health|"
                 r"health (?:causes|map)|are (?:the|these|my) secret (?:scan )?hits real|onko (?:se|tämä) oikea)", re.I)


def _out(answer: str, route: str, control: str, why: str, pid: str | None, matches: list[str]) -> dict[str, Any]:
    return {"answer": answer, "navigate": {"route": route, "control": control},
            "propose": [{"action": "open", "args": {"route": route}, "why": why, "project": pid}],
            "dropped": [], "sources": [], "by": "rule", "matches": matches}


def _check_line(r: dict[str, Any]) -> str:
    summary = str((r.get("last") or {}).get("summary") or "").strip()
    cause = r.get("cause") or {}
    said = f": {cause['title']}, {cause['realness_said']}" if cause else ""
    return f"{r['label']} {r['standing']}" + (f" ({summary[:160]})" if summary else "") + said


def _gap_lines(rows: list[dict[str, Any]]) -> list[str]:
    """Checks that could not be measured, one line per cause (what is missing and its fix), never as failures."""
    by: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        by.setdefault(str((r.get("cause") or {}).get("id")), []).append(r)
    out = []
    for group in by.values():
        cause = group[0].get("cause") or {}
        out.append(f"{', '.join(r['label'] for r in group)}: {cause.get('title') or 'not measured'}. Fix: "
                   f"{str(cause.get('fix') or 'run it again').rstrip('.')}")
    return out


def _gaps(title: str, pid: str, health: dict[str, Any]) -> dict[str, Any] | None:
    """Nothing fails and no incident is open, but checks could not measure: said as setup gaps with the first fix."""
    gaps = [r for r in health["checks"] if r["standing"] == "not measured"]
    if not gaps:
        return None
    lines = _gap_lines(gaps)
    head, fix = lines[0].split(". Fix: ", 1) if ". Fix: " in lines[0] else (lines[0], "run it again")
    return _out(f"Nothing on {title} is known to fail or to be at risk. Not measured yet (setup gaps, not "
                f"failures): " + "; ".join([head, *lines[1:3]]) + f". Next step: {fix}.",   # its fix said once
                f"#/p/{pid}/checks?explain={gaps[0]['check']}", "health_run", "Explain it", pid, ["checks"])


def _apply(factory: Any, fix: Any, persona: str, project: Any) -> dict[str, Any] | None:
    """Ask Rihma's proposal to apply one of Health's fixes (a Fix, or the hub's row of one) where it fits."""
    from kernel import assistant_ops

    pids = list(fix["projects"] if isinstance(fix, dict) else fix.projects)
    fid, title = (fix["id"], fix["title"]) if isinstance(fix, dict) else (fix.id, fix.title)
    n = len(pids)                         # said by what it does, never by its id (SW-status-5)
    return assistant_ops.proposal(factory, "apply_fixes", {"fixes": [fid], "projects": pids}, persona=persona,
                                  project=project, summary=title + (f" in {n} projects" if n != 1 else ""))


def _cause_line(g: dict[str, Any]) -> str:
    n = g["count"]
    return f"{g['title']} ({g['realness_said']}, {n} project{'s' if n != 1 else ''}): {g['means']} Fix: {g['fix']}"


def _has_hits(project: Any) -> bool:
    from kernel.checks import secret_hits

    return bool(secret_hits.read(project)["hits"])


def _named(said: str, have: set[str]) -> tuple[list[str], list[str]]:
    """The files a person named, and those of them with hits (a bare name matches a path that ends with it)."""
    named = [f.strip() for f in re.split(r"\s*(?:,|\band\b)\s*", said) if f.strip()]
    return named, [f for f in named if f in have] or [h for h in have if any(h.endswith("/" + f) for f in named)]


def _mark(factory: Any, project: Any, persona: str, m: Any) -> dict[str, Any]:
    """"Mark settings.py as a fixture because ...": the mark proposed for the files named that have hits."""
    from kernel import assistant_ops
    from kernel.checks import secret_hits

    have = {f["file"] for f in secret_hits.read(project)["files"]}
    named, files = _named(m.group("files"), have)
    verdict = "real" if m.group("verdict").lower() == "real" else "fixture"
    reason = (m.group("reason") or "").strip()
    route = f"#/p/{project.pid}/checks?explain=secrets"
    if not files:
        return _out(f"No secret-scan hit is in {', '.join(named)} on this project. The files with hits are: "
                    f"{', '.join(sorted(have)[:6])}.", route, "health_secret_mark", "Open the secret scan", project.pid,
                    ["checks"])
    if verdict == "fixture" and len(reason) < 3:
        return _out(f"Say why {', '.join(files)} {'is a fixture' if len(files) == 1 else 'are fixtures'}: \"mark "
                    f"{files[0]} as a fixture because ...\". The reason is kept with the mark.", route,
                    "health_secret_mark", "Open the secret scan", project.pid, ["checks"])
    prop = assistant_ops.proposal(factory, "mark_check_secret", {"files": files, "verdict": verdict,
                                                                  "reason": reason}, persona=persona, project=project)
    said = (f"Marking {', '.join(files)} {'a fixture' if verdict == 'fixture' else 'real'}: the mark covers only the "
            "lines found now, the Assessment reads it too, and Health's secret scan moves at once."
            + (" Confirmed real, it starts a rotation: a change card to replace the key at its provider and take it "
               "out of the file and its history." if verdict == "real" else "") + " Confirm to sign it.")
    out = _out(said, route, "health_secret_mark", "Open the secret scan", project.pid, ["checks"])
    return out | ({"propose": [prop, *out["propose"]]} if prop else {})


def _pause(factory: Any, project: Any, persona: str, m: Any) -> dict[str, Any] | None:
    """"Pause the secrets check": Pause (or Resume) proposed for each enabled check the words name, or for every
    one on "all checks"; a check already in that state is said so. None when the words name no check."""
    from kernel import assistant_ops
    from kernel.checks import store as cstore

    rest, resume = m.group("rest"), m.group("verb").lower() != "pause"
    on = cstore.enabled(project)
    named = _checks_named(rest, on, CHECK_WORD.search(rest) is not None)
    if not named:
        return _none_named(project, on, rest)
    op, word = ("resume_check", "Resume") if resume else ("pause_check", "Pause")
    todo = [k for k in named if bool(on[k].get("paused")) == resume][:4]
    why = {} if resume else {"reason": "paused from Ask Rihma"}
    props = [p for p in (assistant_ops.proposal(factory, op, {"check": k} | why, persona=persona, project=project,
                                                summary=f"{word} the {k} check") for k in todo) if p]
    out = _out(_pause_said(todo, [k for k in named if k not in todo], resume), f"#/p/{project.pid}/checks",
               "checks_resume" if resume else "checks_pause", "Open its Health", project.pid, ["checks"])
    return out | ({"propose": [*props, *out["propose"]]} if props else {})


def _do(factory: Any, project: Any, persona: str, question: str) -> dict[str, Any] | None:
    """A do-request on a project's checks: secret-scan hits marked, or a check paused or resumed; None otherwise."""
    marked = MARK.search(question)
    if marked and _has_hits(project):
        return _mark(factory, project, persona, marked)
    paused = PAUSE.search(question)
    return _pause(factory, project, persona, paused) if paused else None


def _none_named(project: Any, on: dict[str, Any], words: str) -> dict[str, Any] | None:
    """Words about a check that name no enabled one: the enabled checks said; None when they do not say check."""
    if not re.search(r"\b(?:checks?|tarkistu\w*)\b", words, re.I):
        return None
    return _out(f"No enabled check on {project.meta.get('title') or project.pid} is named in those words. Enabled: "
                f"{', '.join(sorted(on)) or 'none'}.", f"#/p/{project.pid}/checks", "health_run", "Open its Health",
                project.pid, ["checks"])


def _checks_named(words: str, on: dict[str, Any], said_check: bool) -> list[str]:
    """The enabled checks the words name (by kind or key), or every one on "all checks". Without a word such as
    check or scan, a kind counts only by its own name ("pause the pipeline" is the project's, not the ci check)."""
    def names(w: str) -> bool:
        if said_check:
            return _names_check(words, w)
        return re.search(PLAIN.get(w, KINDS.get(w, rf"\b{re.escape(w)}")), words, re.I) is not None

    named = [k for k in sorted(on) if names(k) or names(k.split(":")[0])]
    return named or (sorted(on) if re.search(r"\b(?:all|every|the)\s+checks\b", words, re.I) else [])


def _pause_said(todo: list[str], already: list[str], resume: bool) -> str:
    """What pausing (or resuming) the checks does, and which are in that state already."""
    said = ([f"{', '.join(already)} {'is' if len(already) == 1 else 'are'} already "
             f"{'running on its schedule' if resume else 'paused'}."] if already else [])
    if todo:
        said.insert(0, (f"Resuming {', '.join(todo)} runs it on its schedule again with the settings it kept."
                        if resume else f"Pausing {', '.join(todo)} stops its schedule; its settings, schedule and what "
                        "a failure does are kept, and Resume turns it back on (Disable is what removes them). Run now "
                        "still runs it.") + " Confirm to sign it.")
    return " ".join(said)


def _factory_causes(factory: Any, persona: str) -> dict[str, Any]:
    """The factory's health by cause: the headline, the top causes in words, the first fixes proposed."""
    from kernel import fixes_hub, health_causes

    groups = health_causes.board(factory)
    head = health_causes.headline(groups)
    shown = [g for g in groups if g["realness"] != "noise"][:4]
    text = [f"Across your projects: {head['line']}."] + [f"- {_cause_line(g)}" for g in shown]
    fixes = [f for f in fixes_hub.suggest(factory) if f["area"] == "health"][:2]
    if fixes:
        text.append("Next step: confirm " + " and ".join(f"\"{f['title']}\" ({f['impact']})" for f in fixes)
                    + "; one signature applies each to every project it fits.")
    elif shown:
        text.append("Next step: open Health and press a cause to see its projects and what each needs.")
    propose = [p for p in (_apply(factory, f, persona, None) for f in fixes) if p]
    out = _out("\n".join(text), "#/health", "fixes_apply", "Open Health", None, ["health"])
    return out | ({"propose": propose + out["propose"]} if propose else {})


def _row_lines(project: Any, r: dict[str, Any]) -> list[str]:
    """One check's cause in words; for values to look at, the files and how to mark them."""
    c = r["cause"] or {}
    out = [f"- {r['check']}: {c.get('title')} ({c.get('realness_said')}). {c.get('means')} Fix: {c.get('fix')}"]
    if c.get("id") == "secrets_look":
        from kernel.checks import secret_hits

        look = [f["file"] for f in secret_hits.read(project)["files"] if f["realness"] == "look"][:3]
        if look:
            out.append(f"  To look at: {', '.join(look)}. Say \"mark {look[0]} as a fixture because ...\" or "
                       f"\"mark {look[0]} real\".")
    return out


def _fixes_for(factory: Any, project: Any, check: str) -> list[Any]:
    """Health's fixes for one check of the project, only that check's own (SW-status-5)."""
    from kernel import health_fixes

    return [f for f in health_fixes.provide(factory, project) if project.pid in f.projects
            and health_fixes.fits(f, project.pid, check)]


# Worst first: a real failure, then a value to look at, then setup gaps (SW-status-5, SW-ask-3)
_RANK = {"failing": 0, "failed": 0, "look": 1}


def _explain_step(row: dict[str, Any]) -> str:
    """The next step for a check with no fix Rihma applies: its Explain, and the cause's own fix in words."""
    fix = str((row.get("cause") or {}).get("fix") or "").strip().rstrip(".")
    return f"open {row['check']}'s Explain on Health" + (f", then {fix[:1].lower()}{fix[1:]}" if fix else "")


def _project_causes(factory: Any, project: Any, persona: str, question: str = "") -> dict[str, Any]:
    """One project's checks by cause: each problem's meaning, whether it is real and its fix; the check the question
    names first, else a real failure before a value to look at before a setup gap. Only the leading check's own fix
    is proposed: another row's setup gap stays in words, never a write offered for a failure it does not touch."""
    from kernel import health_causes

    pid, title = project.pid, project.meta.get("title") or project.pid
    rows = [r for r in health_causes.project_rows(project) if r["state"] != "ok"]
    rows.sort(key=lambda r: (not _names_check(question, r["check"]), _RANK.get(r["state"], 2)))
    if not rows:
        return _out(f"Nothing on {title} is red or grey: every enabled check measured and passing.",
                    f"#/p/{pid}/checks", "health_run", "Open its Health", pid, ["checks"])
    lines = [ln for r in rows[:5] for ln in _row_lines(project, r)]
    first = rows[0]
    fixes = _fixes_for(factory, project, first["check"])
    step = f"confirm \"{fixes[0].title}\"" if fixes else _explain_step(first)
    text = f"On {title}:\n" + "\n".join(lines) + f"\nNext step: {step}."
    route = f"#/p/{pid}/checks?explain={first['check']}"
    out = _out(text, route, "fixes_apply" if fixes else "health_run", "Explain it", pid, ["checks"])
    proposed = [p for p in (_apply(factory, f, persona, project) for f in fixes[:2]) if p]
    return out | ({"propose": proposed + out["propose"]} if proposed else {})


def _look(title: str, pid: str, health: dict[str, Any], notices: list[dict[str, str]],
          project: Any = None) -> dict[str, Any] | None:
    """Nothing is at risk, but values need a person's look: said as a look, never as a failure; its incident closes
    once no value is left to look at (SW-health-1)."""
    from kernel.checks.health import LOOK

    look = [r for r in health["checks"] if r["standing"] == LOOK]
    if not look:
        return None
    said = "; ".join(f"{r['label']}: {(r.get('cause') or {}).get('title') or LOOK}" for r in look[:3])
    notes = "".join(f" Notice: {n['why']}." for n in notices if n["figure"] == "incidents")
    opened = _look_incident(project, look[0]["check"])
    closes = f": {opened}, the incident closes once none is left to look at" if opened else ""
    return _out(f"Nothing on {title} is at risk, but it needs a person's look. To look at (not a failure): {said}."
                f"{notes} Next step: open {look[0]['label']}'s Explain on Health and mark each value a fixture (with "
                f"why) or confirm it real{closes}.",
                f"#/p/{pid}/checks?explain={look[0]['check']}", "health_run", "Explain it", pid, ["checks"])


def _look_incident(project: Any, check: str) -> str | None:
    """The open incident of a check (one per project and check), if any."""
    from kernel import incidents as inc

    if project is None:
        return None
    try:
        rows = inc.incidents(project.factory, pid=project.pid, limit=1000)
    except (OSError, ValueError, KeyError):
        return None
    return next((i["id"] for i in rows if i["state"] not in inc.DONE and i.get("where") == f"check:{check}"), None)


def _calm(title: str, pid: str, health: dict[str, Any], notices: list[dict[str, str]],
          project: Any = None) -> dict[str, Any]:
    """Nothing is at risk (the one state, kernel/project_state.py): no check on yet, values to look at, setup gaps
    with their fix, or healthy."""
    if not health["checks"]:
        rec = health["recommended"]
        return _out(f"{title} has no check enabled, so its health is not measured. Start with the checks "
                    f"suggested for {rec['label']}: {', '.join(rec['kinds'])}. Next step: enable them on its "
                    "Health tab.", f"#/p/{pid}/checks", "health_enable", "Enable the suggested checks", pid,
                    ["checks"])
    notes = "".join(f" Notice: {n['why']}." for n in notices if n["figure"] == "incidents")
    return _look(title, pid, health, notices, project) or _gaps(title, pid, health) or _out(
        f"{title} looks healthy: {health['line']}, and nothing is at risk.{notes} Nothing needs you now.",
        f"#/p/{pid}/checks", "health_run", "See its checks", pid, ["checks"])


def _archived(project: Any) -> dict[str, Any]:
    """An archived project is read-only: its checks' last results as they were, and Restore, never Run now or
    Investigate (SW-health-2)."""
    from kernel.archived_state import state
    from kernel.checks.health import project_health

    st = state(project)        # None when "archived" is not a record (an old or hand-edited project.json): say it plainly
    line = st["line"] if st else f"{project.meta.get('title') or project.pid} is archived and read-only."
    said = f"{line} Its checks' last results: {project_health(project)['line']}."
    return _out(said, "#/projects", "restore_project", "Open Projects, Archived", project.pid, ["restore_project"])


def _health(factory: Any, project: Any, failures_only: bool) -> dict[str, Any]:
    """"Is it healthy?" and "what fails?" from the project's one state (kernel/health_state_chat.py)."""
    from kernel import health_state_chat, project_state

    if project.meta.get("archived"):
        return _archived(project)
    said = health_state_chat.answer(factory, project, failures_only)
    if said is not None:
        return said
    st = project_state.state(project)
    return _calm(project.meta.get("title") or project.pid, project.pid, project_state.checks(project)["health"],
                 st["notices"], project)


def _checks(project: Any) -> dict[str, Any]:
    from kernel.checks import catalogue
    from kernel.checks import health as chealth

    health = chealth.project_health(project)
    rec, cat = health["recommended"], catalogue()
    name = {k: cat[k].label for k in rec["kinds"] if k in cat}
    ready, waiting = rec.get("ready", rec["missing"]), rec.get("waiting") or []   # as the Health tab offers them
    said = (f"For {rec['label']} I suggest: " + ", ".join(name.get(k, k) for k in rec["kinds"]) + ". "
            + ("Not on yet: " + ", ".join(name.get(k, k) for k in ready) + ". " if ready else "")
            + ("Waiting: " + "; ".join(f"{w['label']} ({w['why']})" for w in waiting) + ". " if waiting else "")
            + (f"Next step: enable {name.get(ready[0], ready[0])} on the Health tab (it is chosen first there)."
               if ready else f"Next step: {waiting[0]['why'].split(': ')[-1]}." if waiting else "All of them are on."))
    return _out(said, f"#/p/{project.pid}/checks", "health_enable", "Enable the suggested checks", project.pid,
                ["checks"])


def _automation(factory: Any, project: Any, aid: str) -> dict[str, Any] | None:
    from kernel import automations_run as run

    rows = [r for r in run.history(factory, aid) if r.get("kind") == "automation_ran"]
    route = f"#/p/{project.pid}/automations" if project is not None else "#/automations"
    pid = project.pid if project is not None else None
    if not rows:
        return _out(f"{aid} has not run yet, so nothing of it failed. Its Dry run says what its next tick would do.",
                    route, "automations_dry_run", f"Open {aid}", pid, ["automations"])
    last = rows[-1]
    bad = [r for r in rows if r.get("outcome") in ("failed", "refused", "error")]
    if not bad:
        return _out(f"{aid}'s runs did not fail: its last run was {last.get('outcome')}"
                    f" ({str(last.get('detail') or '')[:200]}).", route, "automations_run", f"Open {aid}", pid,
                    ["automations"])
    b = bad[-1]
    said = (f"{aid} ({b.get('action')}) {b.get('outcome')} at {str(b.get('at') or '')[:16]}: "
            f"{str(b.get('detail') or 'no detail recorded')[:240]}.")
    step = ("Next step: " + ("do what it names, then press Run now on it." if b.get("outcome") == "refused" else
                             "open its incident on Incidents (it was opened for this run), then press Run now."))
    return _out(f"{said} {step}", route, "automations_run", f"Open {aid}", pid, ["automations", "incidents"])

# "why did it fail?" or "why is cost not measured?" is the never-lost rules' (FR-NVL2) unless it names a check
WHY_FAIL = re.compile(r"\bwhy (?:is|are|did|does)\b", re.I)
CHECKED = re.compile(r"\b(?:checks?|health|tests?|ci|pipeline|secrets?|secret scan|dependenc\w*|deps|probe|"
                     r"tarkistu\w*)\b", re.I)


def _across(question: str) -> bool:
    """Outside any project: why something fails, whether it is healthy, or what fails, across every project."""
    return any(rx.search(question) for rx in (WHY, HEALTH, FAILED))


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """The answer by rule, or None when the question is not about health, failures, checks or an automation."""
    au = AUTOMATION.search(question)
    if au and re.search(r"\b(?:fail\w*|why|wrong|broke|epäonnistu\w*|miksi)\b", question, re.I):
        return _automation(factory, project, au.group(1).upper())
    if project is None or str(project.pid).startswith("_"):
        return _factory_causes(factory, persona) if _across(question) else None
    done = _do(factory, project, persona, question)
    if done:
        return done
    if WHY.search(question) and (CHECKED.search(question) or not WHY_FAIL.search(question)):
        return _project_causes(factory, project, persona, question)
    if FAILING_CHECKS.search(question):
        from kernel.health_state_chat import failing_checks

        return failing_checks(project)
    if FAILED.search(question):
        return _health(factory, project, True)
    if CHECKS.search(question):          # which checks it should have; "which checks are failing?" is FAILED's
        return _checks(project)
    if HEALTH.search(question):
        return _health(factory, project, False)
    return None


# A failure question that names a job or an adoption is the job's (kernel/job_words.py); one about checks is Health's
NAMES_JOB = re.compile(r"\b(?:jobs?|adopt\w*|console|[JC]-\d{4})\b", re.I)
KINDS = {"tests": r"\btest|\btesti", "secrets": r"\bsecret|\bsalaisuu", "ci": r"\bci\b|\bpipeline",
         "dependencies": r"\bdependenc|\bdeps\b|\briippuvuu"}


def _names_check(question: str, check: str) -> bool:
    return bool(question) and re.search(KINDS.get(check, rf"\b{re.escape(check)}"), question, re.I) is not None


# A failure question with no subject of its own ("why is it failing?", "what went wrong?"): while a check fails,
# Health's causes answer it; one naming something else ("why did the deploy fail?") is that thing's.
UNNAMED = re.compile(r"\bwhy (?:is|are|did|does|do) (?:it|this|that|everything|anything|things|something|the project|"
                     r"my project)\b|\bwhat went wrong\b|\bmikä meni vikaan\b", re.I)


def failure_first(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """"Why are the tests failing?": Health's causes and fixes, today's state, before the newest failed job's log
    (SW-ask-3); None when the question names a job or something other than a check, or names none while none fails."""
    checked = CHECKED.search(question) is not None
    if AUTOMATION.search(question) or NAMES_JOB.search(question) or (re.search(r"\bruns?\b", question, re.I)
                                                                      and not checked):
        return None
    if project is None or str(project.pid).startswith("_"):
        return _factory_causes(factory, persona) if checked else None
    from kernel.checks import health as chealth

    unnamed = UNNAMED.search(question) is not None or FAILED.search(question) is not None
    if checked or (unnamed and chealth.project_health(project)["failing"]):
        return _project_causes(factory, project, persona, question)
    return None
