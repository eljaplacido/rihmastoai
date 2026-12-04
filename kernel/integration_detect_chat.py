"""Ask Rihma what the code connects to that the plan does not declare, and declare it (FR-ITD1-AC-9), by rule.

"What does the code connect to that is not declared?", "undeclared integrations", "detected integrations": each item
the project's code shows (kernel/integration_detect.py: a Compose image, a setting's name, a driver) that no
declaration covers, with its evidence (file:line), what it would be declared as, and the declarations the code no
longer shows. "Declare the detected integrations" proposes each declarable one as ``declare_detected_integration``
(on the open plan; once it is compiled, a change); one that is not a declarable kind yet is proposed as
``dismiss_detected_integration``. Nothing here writes: the person confirms each, signed.
"""

from __future__ import annotations

import re
from typing import Any

OPS = {
    "declare_detected_integration": ("Declare a detected integration", "POST",
                                     "/api/projects/{pid}/integrations/detected/{item}/declare", ("item",),
                                     ("name", "reason"), "integrations_detected_declare"),
    "dismiss_detected_integration": ("Not an integration to declare", "POST",
                                     "/api/projects/{pid}/integrations/detected/{item}/dismiss", ("item", "reason"),
                                     ("reason",), "integrations_detected_dismiss"),
}
# "(not|un)declared" only beside an integration, a connection or a database: "which requirements are not declared in
# the plan?" is the plan's own question.
SYSTEM = r"(?:integrations?|connections?|connect\w*|databases?|data\s+sources?|systems?|services?)"
ASK = re.compile(rf"\b(?:not|un)[- ]?declared\s+(?:\w+\s+)?{SYSTEM}\b|"
                 rf"\b{SYSTEM}\b[^?.!]{{0,40}}\b(?:not|un)[- ]?declared\b|"
                 r"\bdetected\s+integrations?\b|\bdeclare\b[^?.!]{0,30}\bdetected\b|"
                 r"\bcode\b[^?.!]{0,30}\bconnect\w*\b[^?.!]{0,50}\b(?:declared|plan)\b|"
                 r"\bintegrations?\b[^?.!]{0,30}\b(?:missing|not)\b[^?.!]{0,20}\b(?:plan|declared)\b", re.I)
SHOWN = 6


def asks(question: str) -> bool:
    """Whether the words ask what the code connects to that the plan does not declare."""
    return ASK.search(question or "") is not None


def _line(i: dict[str, Any]) -> str:
    where = ", ".join(i["evidence"][:2])
    prop = i.get("proposal")
    as_ = f"declare it as {prop['kind']} {prop['name']}" if prop else "not a declarable kind yet"
    return f"{i['what']} ({where}): {as_}"


def _props(factory: Any, project: Any, items: list[dict[str, Any]], persona: str) -> list[dict[str, Any]]:
    from kernel import assistant_ops

    out, named = [], set()
    first = sorted(items, key=lambda i: not i["key"].startswith("setting:"))   # a setting's name says the most
    for i in first[:SHOWN]:
        prop = i.get("proposal")
        if prop and prop["name"] in named:           # one database seen three ways is one declaration
            continue
        if prop:
            named.add(prop["name"])
            op, args = "declare_detected_integration", {"item": i["key"], "name": prop["name"]}
            summary, why = f"Declare {prop['name']} ({prop['kind']})", f"Detected: {i['what']}"
        else:
            op, args = "dismiss_detected_integration", {"item": i["key"], "reason": "not a declarable kind yet"}
            summary, why = f"Note {i['what']} as not declarable", "It stays known, and is not asked about again"
        p = assistant_ops.proposal(factory, op, {"project": project.pid, **args}, persona=persona, project=project,
                                   summary=summary)
        if p:
            out.append(p | {"why": why})
    return out


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """The detected but undeclared integrations, with the signed declarations proposed; None for other words."""
    if not asks(question):
        return None
    if project is None or str(project.pid).startswith("_"):
        return _out("Open a project first (or name it): what its code connects to is read from its own files.",
                    None, [])
    from kernel import integration_detect

    got = integration_detect.compare(project)
    todo, gone = got["detected_not_declared"], got["declared_not_seen"]
    title = project.meta.get("title") or project.pid
    if not got.get("measured", True):       # no file read: never "everything is declared"
        return _out(f"{title}: not measured: " + "; ".join(got["not_measured_why"]) + ". Add the project's folder on "
                    "this machine as a part (Take me there opens its Overview › Parts), then ask again.", project, [],
                    {"route": f"#/p/{project.pid}/overview", "control": "parts"})
    if not todo:
        text = f"{title}: everything its code shows it connects to is declared or dismissed."
    else:
        text = (f"{title}'s code connects to {len(todo)} thing(s) its plan does not declare: "
                + "; ".join(_line(i) for i in todo[:SHOWN]) + ".")
        text += (" Confirm below to declare them on the open plan, signed." if got["plan_open"] else
                 " The plan is compiled, so each declaration is filed as a change for its loop, signed.")
    if gone:
        text += " Declared but not seen in the code: " + ", ".join(f"{d['name']} ({d['kind']})" for d in gone) + "."
    if got["not_measured_why"]:
        text += " Not measured: " + "; ".join(got["not_measured_why"]) + "."
    return _out(text, project, _props(factory, project, todo, persona))


def _out(text: str, project: Any, props: list[dict[str, Any]], nav: dict[str, str] | None = None) -> dict[str, Any]:
    route = f"#/p/{project.pid}/itdata" if project is not None else "#/projects"
    return {"answer": text, "navigate": nav or {"route": route, "control": "integrations_detected_declare"},
            "propose": props, "dropped": [], "sources": [], "by": "rule",
            "matches": ["integrations_detected_declare"]}


__all__ = ["OPS", "answer", "asks"]
