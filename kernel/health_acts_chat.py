"""Ask Rihma about Health over time, imported results, a folder left out and a file opened in the IDE (FR-HLT2).

By rule, from the project's real state:

- "how has health changed this month?", "is it getting better?", "health over the last 30 days": real failures now
  and 30 days ago (kernel/health_timeline.py), the worst day, the events that moved it and the target met; the next
  step is the top real problem's fix on its Explain, else Run the failing checks again; across projects with none open;
- "is Health using my imported results?", "where do the test results come from?": the tests check's last result,
  imported or run here, with the machine and when it was produced, stale said, and the next step;
- "leave vendor out of the dependencies check because ...": the folder left out of that check
  (``exclude_check_folder``), signed with the why said;
- "open settings.py in my IDE": the link that opens the file in VS Code or Cursor on this machine (it is not a write).
"""

from __future__ import annotations

import re
from typing import Any

TREND = re.compile(r"\bhow\s+(?:has|did)\s+(?:the\s+)?health\b[^?.!]{0,30}\bchang|"
                   r"\bhealth\b[^?.!]{0,20}\b(?:over|in)\s+(?:the\s+)?(?:last|past)\s+(?:30|thirty)\s+days\b|"
                   r"\bhealth\s+(?:trend|timeline|this\s+month)\b|\bis\s+(?:health|it)\s+getting\s+(?:better|worse)\b",
                   re.I)
IMPORTED = re.compile(r"\b(?:is|does)\s+health\b[^?.!]{0,20}\b(?:use|using|read|reading|see|take)\w*\b[^?.!]{0,15}"
                      r"\bimported\b|\bwhere\s+do\s+(?:the\s+)?test\s+results\s+come\s+from\b|\bimported\s+(?:test\s+)?"
                      r"results\b[^?.!]{0,20}\bhealth\b", re.I)
FOLDER = re.compile(r"^\W*(?:please\s+)?(?:leave|keep|take|exclude|skip)\s+(?:the\s+folder\s+)?"
                    r"(?P<folder>[\w./\\-]{1,200})\s+(?:out\s+of|from)\s+(?:the\s+)?(?P<check>[a-z][\w -]{1,40}?)\s+"
                    r"(?:check|scan|audit)\b"
                    r"(?:\s*(?:,\s*)?(?:because|since|:|-)\s+(?P<why>.{3,300}))?\s*$", re.I)
IDE = re.compile(r"\bopen\s+(?P<file>[\w./\\-]{2,200}\.\w{1,8})(?::(?P<line>\d{1,6}))?\s+in\s+(?:my\s+|the\s+)?"
                 r"(?P<ide>ide|editor|vs\s*code|vscode|cursor)\b", re.I)


def _across(factory: Any) -> dict[str, Any]:
    from kernel import health_timeline
    from kernel.health_ops import out

    rows = health_timeline.factory_series(factory, 30)["projects"]
    lines = [f"- {r['title']}: {r['days'][0]['real'] if r['days'] else 0} real then, {r['real_now']} now "
             f"({r['runs']} runs)" for r in rows if r["runs"]]
    return out("Health over the last 30 days, project by project:\n" + ("\n".join(lines) or "- no check ran")
               + "\nOpen a project's Health for its days and what moved them.", "#/health", "health_timeline")


def _next(project: Any) -> str:
    from kernel import health_causes

    real = [r for r in health_causes.project_rows(project) if (r.get("cause") or {}).get("realness") == "real"]
    if real:
        return f"Next: {real[0]['cause'].get('fix')} ({real[0]['check']}, Explain)."
    return "Next: nothing real fails now; run the checks again to keep it measured."


def trend(factory: Any, project: Any) -> dict[str, Any]:
    from kernel import health_timeline
    from kernel.health_ops import out, title

    if project is None or project.pid.startswith("_"):
        return _across(factory)
    s = health_timeline.series(project, 30)
    route = f"#/p/{project.pid}/checks"
    if s["empty"]:
        return out(f"{title(project)}: {s['empty']}", route, "health_timeline")
    first, last = s["days"][0], s["days"][-1]
    worst = max(s["days"], key=lambda d: (d["real"], d["day"]))
    moved = "; ".join(f"{e['day']} {e['said']}" for e in s["events"][-4:]) or "no event recorded"
    way = ("better" if last["real"] < first["real"] else "worse" if last["real"] > first["real"] else "the same")
    return out(f"{title(project)} over 30 days: {first['real']} real failure(s) on {first['day']}, {last['real']} now "
               f"({way}). The worst day: {worst['day']} ({worst['real']}). What moved it: {moved}. Target met: "
               f"{s['target']['met']} of {s['target']['of']}. {_next(project)}", route, "health_timeline")


def imported(project: Any) -> dict[str, Any]:
    from kernel.checks import imported_tests
    from kernel.checks import store as cstore
    from kernel.health_ops import out, title

    key = next((k for k, e in sorted(cstore.enabled(project).items()) if e.get("kind") == "tests"), None)
    last = (cstore.results(project, key, 1) or [{}])[-1] if key else {}
    run = imported_tests.latest(project)
    route = f"#/p/{project.pid}/checks?explain={key or 'tests'}"
    if (last.get("imported") or {}).get("run"):
        i = last["imported"]
        return out(f"Yes: {title(project)}'s tests check reads the results imported from {i.get('machine')}, produced "
                   f"{i.get('produced_at') or 'at a time not said'} ({last.get('verdict')}: {last.get('summary')}). "
                   "Import a newer file when the tests run again there.", route, "sources_import")
    if run is not None:
        return out(f"Not yet: results were imported from {run.get('machine') or 'another machine'} ({run.get('id')}), "
                   "but Health's tests check has not read them: import them again (its own sources, Import results), "
                   "or set its source to imported results on Health.", route, "sources_import")
    return out(f"No test results were imported for {title(project)}: Health's tests check runs its command here"
               + (f" ({last.get('verdict')})" if last else " (not run yet)") + ". Where its tests run elsewhere, "
               "import the results file they produce on its own sources (Import results).", route, "sources_import")


def folder(factory: Any, project: Any, persona: str, m: re.Match[str]) -> dict[str, Any] | None:
    from kernel.ask_do import named_checks
    from kernel.health_ops import offered, out, propose, title

    keys = named_checks(m.group("check") + " check")
    if not keys:
        return None
    from kernel.checks import catalogue

    key = keys[0]
    route = f"#/p/{project.pid}/checks?explain={key}"
    known = catalogue().get(key.split(":")[0])
    if known is None or "exclude" not in known.options:
        return out(f"The {known.label if known else key} check reads no folders a person can leave out; the secret "
                   "scan does ('leave <folder> out of the secret scan because ...').", route, "health_exclude_folder")
    if not m.group("why"):
        return out(f"Say why {m.group('folder')} is left out of the {key} check (\"... because it is vendored code\"): "
                   "the why is kept with your name, and Explain reads it back.", route, "health_exclude_folder")
    made = [propose(factory, "exclude_check_folder", {"check": key, "folder": m.group("folder"),
                                                      "reason": m.group("why"), "project": project.pid},
                    persona=persona, project=project, summary=f"Leave {m.group('folder')} out of {key} on "
                                                              f"{title(project)}")]
    return offered("It is left out from the check's next run; Explain lists it with your why, and Read again "
                   "takes it back.", made, route, "health_exclude_folder")


def ide(project: Any, m: re.Match[str]) -> dict[str, Any]:
    from kernel import ide_links
    from kernel.health_ops import out, title

    scheme = "cursor" if "cursor" in m.group("ide").lower() else "vscode"
    url = ide_links.link(project, m.group("file"), m.group("line"), scheme)
    route = f"#/p/{project.pid}/checks"
    if url is None:
        return out(f"{m.group('file')} is not a file in {title(project)}'s folder on this machine, so there is nothing "
                   "to open.", route, "health_open_ide")
    return {**out(f"This opens {m.group('file')} in {'Cursor' if scheme == 'cursor' else 'VS Code'} on this machine: "
                  f"{url}. On Health, Open in IDE beside each file does the same.", route, "health_open_ide"),
            "open": url}


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    q = " ".join(str(question or "").split())
    if not q:
        return None
    if TREND.search(q):
        return trend(factory, project)
    if project is None or project.pid.startswith("_"):
        return None
    if IMPORTED.search(q):
        return imported(project)
    if (m := IDE.search(q)) is not None:
        return ide(project, m)
    if (m := FOLDER.search(q)) is not None:
        return folder(factory, project, persona, m)
    return None


__all__ = ["answer", "imported", "trend"]
