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
                    r"mikä epäonnistui)", re.I)
CHECKS = re.compile(r"\b(?:what|which) checks\b|\bchecks? should\b|\brecommended checks\b|\bmitä tarkistuksia\b", re.I)
AUTOMATION = re.compile(r"\b(AU-\d{3,6})\b", re.I)
# op -> (label, method, path template, the arguments it needs, the arguments it sends, the map's control)
OPS: dict[str, tuple[str, str, str, tuple[str, ...], tuple[str, ...], str]] = {
    "mark_check_secret": ("Mark secret-scan hits a fixture, or confirm them real", "POST",
                          "/api/projects/{pid}/checks/secrets/marks", ("files", "verdict"), ("files", "verdict", "reason"),
                          "health_secret_mark"),
}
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


def _state(factory: Any, project: Any) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    """(failing checks, open incidents, the project's health)."""
    from kernel import immune
    from kernel import incidents as inc
    from kernel.checks import health as chealth

    health = chealth.project_health(project)
    failing = [r for r in health["checks"] if r["standing"] in ("failed", chealth.LOOK)]   # a setup gap is not
    open_ = [i for i in inc.incidents(factory, pid=project.pid) if i["state"] not in inc.DONE]
    for i in open_:
        i["first_remedy"] = next((r.get("label") for r in immune.offered(factory, i)["remedies"]
                                  if r.get("kind") != "investigate"), None)
    return failing, open_, health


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
    return _out(f"Nothing on {title} is known to fail, and no incident is open. Not measured yet (setup gaps, not "
                f"failures): " + "; ".join([head, *lines[1:3]]) + f". Next step: {fix}.",   # its fix said once
                f"#/p/{pid}/checks?explain={gaps[0]['check']}", "health_run", "Explain it", pid, ["checks"])


def _apply(factory: Any, fix: Any, persona: str, project: Any) -> dict[str, Any] | None:
    """Ask Rihma's proposal to apply one of Health's fixes (a Fix, or the hub's row of one) where it fits."""
    from kernel import assistant_ops

    pids = list(fix["projects"] if isinstance(fix, dict) else fix.projects)
    fid = fix["id"] if isinstance(fix, dict) else fix.id
    n = len(pids)
    return assistant_ops.proposal(factory, "apply_fixes", {"fixes": [fid], "projects": pids}, persona=persona,
                                  project=project, summary=f"{fid}: {n} project{'s' if n != 1 else ''}")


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
            "lines found now, the Assessment reads it too, and Health's secret scan moves at once. Confirm to sign it.")
    out = _out(said, route, "health_secret_mark", "Open the secret scan", project.pid, ["checks"])
    return out | ({"propose": [prop, *out["propose"]]} if prop else {})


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


def _project_causes(factory: Any, project: Any, persona: str, question: str = "") -> dict[str, Any]:
    """One project's checks by cause: each problem's meaning, whether it is real and its fix, the first proposed;
    the check the question names first."""
    from kernel import health_causes, health_fixes

    pid, title = project.pid, project.meta.get("title") or project.pid
    rows = [r for r in health_causes.project_rows(project) if r["state"] != "ok"]
    rows.sort(key=lambda r: not _names_check(question, r["check"]))
    if not rows:
        return _out(f"Nothing on {title} is red or grey: every enabled check measured and passing.",
                    f"#/p/{pid}/checks", "health_run", "Open its Health", pid, ["checks"])
    lines = [ln for r in rows[:5] for ln in _row_lines(project, r)]
    fixes = health_fixes.provide(factory, project)
    first = rows[0]
    step = f"confirm \"{fixes[0].title}\"" if fixes else f"open {first['check']}'s Explain on Health"
    text = f"On {title}:\n" + "\n".join(lines) + f"\nNext step: {step}."
    route = f"#/p/{pid}/checks?explain={first['check']}"
    out = _out(text, route, "fixes_apply" if fixes else "health_run", "Explain it", pid, ["checks"])
    proposed = [p for p in (_apply(factory, f, persona, project) for f in fixes[:2]) if p]
    return out | ({"propose": proposed + out["propose"]} if proposed else {})


def _calm(title: str, pid: str, health: dict[str, Any]) -> dict[str, Any]:
    """Nothing fails and no incident is open: no check on yet, setup gaps with their fix, or healthy."""
    if not health["checks"]:
        rec = health["recommended"]
        return _out(f"{title} has no check enabled, so its health is not measured. Start with the checks "
                    f"suggested for {rec['label']}: {', '.join(rec['kinds'])}. Next step: enable them on its "
                    "Health tab.", f"#/p/{pid}/checks", "health_enable", "Enable the suggested checks", pid,
                    ["checks"])
    return _gaps(title, pid, health) or _out(f"{title} looks healthy: {health['line']}, and no incident is open. "
                                             "Nothing needs you now.", f"#/p/{pid}/checks", "health_run",
                                             "See its checks", pid, ["checks"])


def _health(factory: Any, project: Any, failures_only: bool) -> dict[str, Any]:
    failing, open_, health = _state(factory, project)
    pid, title = project.pid, project.meta.get("title") or project.pid
    if not failing and not open_:
        return _calm(title, pid, health)
    parts = [f"{title} is not healthy." if not failures_only else f"On {title}:"]
    if failing:
        parts.append("Failing: " + "; ".join(_check_line(r) for r in failing[:4]) + ".")
    gaps = [r for r in health["checks"] if r["standing"] == "not measured"]
    if gaps:
        parts.append("Not measured (setup gaps, not failures): " + "; ".join(_gap_lines(gaps)[:3]) + ".")
    if open_:
        parts.append("Open incidents: " + "; ".join(f"{i['id']} {i['summary'][:120]}" for i in open_[:3]) + ".")
    first = open_[0] if open_ else None
    if first is not None:
        step = (f"open {first['id']} on Incidents and press \"{first['first_remedy']}\"" if first.get("first_remedy")
                else f"open {first['id']} on Incidents and press Investigate: it reads the trace and proposes a fix")
        parts.append(f"Next step: {step}; when the cause is fixed, run the failing check again on Health before "
                     "you mark it fixed.")
        return _out(" ".join(parts), f"#/p/{pid}/incidents", "incidents_open", f"Open {first['id']}", pid,
                    ["incidents", "checks"])
    parts.append(f"Next step: open Health, read the {failing[0]['label']} evidence, fix what it names and press "
                 "Run now.")
    return _out(" ".join(parts), f"#/p/{pid}/checks", "health_run", "Open its failing check", pid, ["checks"])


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
    marked = MARK.search(question)
    if marked and _has_hits(project):
        return _mark(factory, project, persona, marked)
    if WHY.search(question) and (CHECKED.search(question) or not WHY_FAIL.search(question)):
        return _project_causes(factory, project, persona, question)
    if CHECKS.search(question):
        return _checks(project)
    if FAILED.search(question):
        return _health(factory, project, True)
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
UNNAMED = re.compile(r"why (?:is|are|did|does|do) (?:it|this|that|everything|anything|things|something|the project|"
                     r"my project)|what went wrong|mikä meni vikaan", re.I)


def failure_first(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """"Why are the tests failing?": Health's causes and fixes, today's state, before the newest failed job's log
    (SW-ask-3); None when the question names a job or something other than a check, or names none while none fails."""
    checked = CHECKED.search(question) is not None
    if AUTOMATION.search(question) or NAMES_JOB.search(question) or (re.search(r"runs?", question, re.I)
                                                                      and not checked):
        return None
    if project is None or str(project.pid).startswith("_"):
        return _factory_causes(factory, persona) if checked else None
    from kernel.checks import health as chealth

    unnamed = UNNAMED.search(question) is not None or FAILED.search(question) is not None
    if checked or (unnamed and chealth.project_health(project)["failing"]):
        return _project_causes(factory, project, persona, question)
    return None
