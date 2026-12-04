"""Ask Rihma about a project's one test-runner record (FR-TRN1-AC-5), by rule and from the record itself.

The record (kernel/runner_record.py) is what the Assessment view's tests card shows: the roots (each a folder and
the command run there), whether Rihmasto runs it here or reads results produced elsewhere, who or what says so,
the other places and whether they agree, the last result, and what the project's own CI proposes. Ask Rihma reads
the same record:

- **where do my tests run?** ("which test command does Rihmasto use?", "do the test commands agree?"): the
  command and folders, the source of truth in words, each other place agreeing or differing, the last result (or
  that none is measured yet), and the next step from the record's state: the CI's proposal to confirm, the places
  that disagree to settle, or the tests check to run;
- **use the CI's test command** ("use what the workflow runs"): the record's proposal as map_runner, which the person
  confirms, signed; **run the tests in agent/** ("run `pytest -q` in packages/engine"): map_runner with that folder
  as the root, run here, with the command said in backticks or the one the record names.

"Use the project's own test runner" stays Health's fix (kernel/ask_do.py): these words are kept apart. A persona
that maps no runner is told whose it is, as the route's 403 says; a folder outside the repository is refused in
words, as the route's 400 says. Nothing here writes: map_runner's route does, after Confirm.
"""

from __future__ import annotations

import re
from typing import Any

from kernel import runner_ci, runner_record

CONTROL = "test_runner_record"
MAP_CONTROL = "assessment_runner_map"
_where = runner_record._where        # "in agent", "in the repository's root"


def runs_now(rec: dict[str, Any]) -> str:
    """What Rihmasto runs now, beside the CI's proposal (cockpit/static/testrunner.js says the same)."""
    if not rec.get("chosen") or rec.get("runs") != "here" or not rec.get("command"):
        return "Rihmasto does not run it here yet"
    return f"Rihmasto runs `{rec['command']}` {_where(rec.get('cwd') or '')} instead"
ASKS = re.compile(
    r"\bwhere (?:do|does|are|is) (?:my|the|our|its|this project'?s?) (?:own )?tests? (?:run|ran|get run|being run)\b|"
    r"\b(?:which|what) test (?:command|runner) (?:does|do|is) (?:rihmasto|rihma|it|this project|the project)\b|"
    r"\b(?:do|does) (?:the|its|my|our) test (?:commands?|runners?) (?:agree|differ|match)\b|"
    r"\btest[- ]runner record\b|\bhow (?:are|do) (?:my|the|its|our) tests (?:run|get run)\b", re.I)
USE_CI = re.compile(
    r"\b(?:use|take|adopt|run with|switch to)\b[^?.!]{0,20}\b(?:the )?(?:ci|workflow|pipeline|github actions)(?:'s|s)?"
    r"\b[^?.!]{0,20}\btest (?:command|runner|line)s?\b|\buse what (?:the|its) (?:ci|workflow|pipeline) "
    r"(?:states|runs|says)\b", re.I)
RUN_IN = re.compile(
    r"\b(?:run|map|put)\s+(?:(?:the|its|my|our)\s+)?(?:`(?P<cmd>[^`]{2,300})`|tests?(?:\s+with\s+"
    r"`(?P<cmd2>[^`]{2,300})`)?)\s+(?:in|inside|from)\s+(?:the\s+)?(?:folder\s+)?(?P<dir>[\w.-]+(?:/[\w.-]+)*/?)"
    r"(?P<word>\s+(?:folder|directory))?", re.I)


def _out(project: Any, text: str, propose: list[dict[str, Any]] | None = None,
         control: str = CONTROL) -> dict[str, Any]:
    route = f"#/p/{project.pid}/assessment"
    return {"answer": text, "navigate": {"route": route, "control": control},
            "propose": propose or [{"action": "open", "args": {"route": route}, "project": project.pid,
                                    "why": "Take me there: the Assessment view's tests card shows the record"}],
            "dropped": [], "sources": [], "by": "rule", "matches": [CONTROL]}


def _norm(command: Any) -> str:
    return " ".join(str(command or "").split())


def agrees(rec: dict[str, Any], other: dict[str, Any]) -> bool:
    """Whether another place says what the record runs: the same first folder and command, and as many roots."""
    return (_norm(other.get("command")) == _norm(rec.get("command")) and (other.get("cwd") or "") == rec.get("cwd")
            and int(other.get("roots") or 1) == len(rec.get("roots") or []))


def _last(rec: dict[str, Any]) -> str:
    got = rec.get("last")
    if not got:
        return "Last result: not measured yet (no run of its tests is recorded)."
    when = str(got.get("at") or "")[:16].replace("T", " ")
    return (f"Last result: {got.get('verdict')} from {got.get('from')}" + (f" at {when}" if when else "")
            + (f" ({got['summary']})" if got.get("summary") else "") + ".")


def _others(rec: dict[str, Any]) -> str:
    rows = rec.get("others") or []
    if not rows:
        return "No other place states a test command."
    said = "; ".join(f"{o['said']}: `{o['command']}` {_where(o['cwd'])}, "
                     + ("agrees" if agrees(rec, o) else "differs") for o in rows[:5])
    more = f"; and {len(rows) - 5} more" if len(rows) > 5 else ""
    return f"Other places: {said}{more}."


def _offer(factory: Any, project: Any, persona: str, args: dict[str, Any], summary: str) -> list[dict[str, Any]]:
    from kernel import assistant_ops

    p = assistant_ops.proposal(factory, "map_runner", {"project": project.pid, **args}, persona=persona,
                               project=project, summary=summary)
    return [p | {"why": summary}] if p else []


def _setters() -> tuple[str, ...]:
    from kernel.assess_measure import RUNNER_SETTERS

    return RUNNER_SETTERS


def _refused(persona: str) -> str | None:
    if persona in _setters():
        return None
    return (f"A runner is mapped by a {', '.join(_setters()).replace('_', ' ')}, not {persona.replace('_', ' ')}: "
            "switch to one of them, or ask one of them to confirm it.")


def record_answer(factory: Any, project: Any, persona: str) -> dict[str, Any]:
    """Where the project's tests run, from its one record, with the next step from its state."""
    rec = runner_record.record(project)
    prop = runner_record.proposal(project)
    title = project.meta.get("title") or project.pid
    if not rec.get("command"):
        head = f"{title}: {runner_record.NONE}."
    else:
        more = f" (and {len(rec['roots']) - 1} more folders)" if len(rec["roots"]) > 1 else ""
        how = runner_record.RUNS_SAID.get(rec.get("runs") or "", "where it runs is not yet chosen by a person")
        head = (f"{title}'s tests: `{rec['command']}` {_where(rec['cwd'])}{more}. Source of truth: "
                f"{rec['source']['said']}. How it runs: {how}.")
    split = ("" if rec.get("agree", True)
             else " The places people said disagree: the newest word wins until one is mapped.")
    text = f"{head} {_others(rec)}{split} {_last(rec)}"
    if prop:
        refused = _refused(persona)
        step = (f" Next step: its own CI states `{prop['command']}` {_where(prop['roots'][0]['cwd'])} "
                f"and {runs_now(rec)}" + (f". {refused}" if refused else ": confirm below to use it, signed."))
        return _out(project, text + step, None if refused else _offer(
            factory, project, persona, prop, f"Use what its CI states: {prop['command']}"), MAP_CONTROL)
    if not rec.get("command"):
        return _out(project, text + " Next step: map its test runner on the Assessment view's tests card, or say "
                                    "\"run `<command>` in <folder>/\".", control=MAP_CONTROL)
    if not rec.get("agree"):
        return _out(project, text + " Next step: map one runner on the Assessment view's tests card, or say \"run "
                                    "`<command>` in <folder>/\".", control=MAP_CONTROL)
    if not rec.get("last"):
        return _out(project, text + " Next step: run the tests check on Health to measure it.")
    return _out(project, text + " Nothing to settle: every place a person said agrees.")


def use_ci_answer(factory: Any, project: Any, persona: str) -> dict[str, Any]:
    """The record's proposal (what its own CI or instructions state) as map_runner, for the person to confirm."""
    prop = runner_record.proposal(project)
    title = project.meta.get("title") or project.pid
    if prop is None:
        rec = runner_record.record(project)
        why = ("what Rihmasto runs is already what its CI states" if rec.get("source", {}).get("kind") != "none"
               and rec.get("command") else "no CI workflow or instruction of it states a test command")
        return _out(project, f"{title}: nothing to change: {why}. {runner_record.words(rec)}.")
    refused = _refused(persona)
    roots = ", ".join(f"`{r['command']}` {_where(r['cwd'])}" for r in prop["roots"][:4])
    text = f"{title}'s own CI states {roots} ({prop['note']}). "
    if refused:
        return _out(project, text + refused, control=MAP_CONTROL)
    return _out(project, text + "Confirm below to use it, run here by the tests check, signed with your name.",
                _offer(factory, project, persona, prop, f"Use what its CI states: {prop['command']}"), MAP_CONTROL)


def run_in_answer(factory: Any, project: Any, persona: str, found: re.Match[str]) -> dict[str, Any]:
    """map_runner with the folder named as the root, run here, with the command said or the one the record names."""
    folder = runner_ci.folder(found.group("dir"))
    if folder is None:
        return _out(project, f"{found.group('dir')} is not a folder inside the repository: name one such as agent/ "
                             "or packages/engine.", control=MAP_CONTROL)
    rec = runner_record.record(project)
    command = _norm(found.group("cmd") or found.group("cmd2") or rec.get("command") or "")
    if not command:
        return _out(project, f"Tell me the command to run in {folder or 'the root'}, in backticks (\"run `pytest -q` "
                             f"in {folder or '.'}/\"): no test command is stated for this project yet.",
                    control=MAP_CONTROL)
    refused = _refused(persona)
    text = f"I can map `{command}` {_where(folder)} as the project's test runner, run here by the tests check. "
    if refused:
        return _out(project, text + refused, control=MAP_CONTROL)
    args = {"command": command, "roots": [{"cwd": folder, "command": command}], "runs": "here",
            "note": "said in Ask Rihma"}
    return _out(project, text + "Confirm below, signed with your name; then run the tests check.",
                _offer(factory, project, persona, args, f"Run `{command}` {_where(folder)}"), MAP_CONTROL)


def _folder_like(found: re.Match[str]) -> bool:
    """A folder the words name: with a slash, or followed by "folder"; never a project's title."""
    return "/" in found.group("dir") or bool(found.group("word"))


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """The record's answer, or None when the question is not about it (or no project is open)."""
    q = str(question or "")
    if project is None or project.pid.startswith("_") or q.lstrip().startswith("[UI focus"):
        return None
    if re.search(r"\bown test runner\b", q, re.I):       # Health's fix (kernel/ask_do.py)
        return None
    if USE_CI.search(q):
        return use_ci_answer(factory, project, persona)
    found = RUN_IN.search(q)
    if found and _folder_like(found):
        return run_in_answer(factory, project, persona, found)
    if ASKS.search(q):
        return record_answer(factory, project, persona)
    return None


__all__ = ["ASKS", "CONTROL", "RUN_IN", "USE_CI", "agrees", "answer", "record_answer", "run_in_answer",
           "use_ci_answer"]
