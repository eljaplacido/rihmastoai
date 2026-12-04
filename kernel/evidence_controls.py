"""What proves each control on a project's Evidence (FR-BIZ1-AC-12): the records behind a control of the attestation,
what is not evidenced and the one step that raises it.

The control table is the evidence pack's own (kernel/evidence_pack.py ``CONTROLS`` through ``_controls``), read from
the same files the attestation reads: the project's ledger (decisions, Gnomon runs, gates), its security summary and
the people in the loop's signed answers. ``drill(project, control)`` gives that control's status and the records
behind it, each with a cockpit link into the Ledger, the Inbox or Health:

- ai-act:art14 (human oversight): the decisions and signed answers, with person, persona and when;
- ai-act:art12 (record-keeping): the ledger's records, whether its chain is intact, the Gnomon runs;
- ai-act:art15 and nis2:art21: the gates, the security scans and the risks a person accepted, with their expiry;
- ai-act:art50 and gdpr:art30: not evidenced by the factory, and where a person records it.

It never says "compliant": evidenced, partial or no, as the pack does; a reviewer judges conformity. An unknown
control is a LookupError. Reading only.
"""

from __future__ import annotations

from typing import Any

from kernel import evidence_pack
from kernel.scorecard import href

STATUS_WORD = {"evidenced": "evidenced", "partial": "partly evidenced", "no": "not evidenced"}
RECENT = 20
OUTSIDE = {
    "ai-act:art50": "not evidenced by the factory: it is a property of the product's screens. A person records it in "
                    "the product's own documents and adds them as material (Overview, Add material)",
    "gdpr:art30": "not evidenced by the factory: it does not record which personal data a product processes. The "
                  "controller keeps the record of processing; add it as material so the evidence pack names it",
}


def _events(project: Any) -> tuple[list[dict[str, Any]], Any]:
    led = project.ledger()
    return [r for r in led.records() if isinstance(r, dict)], led.verify()


def _files(project: Any, records: list[dict[str, Any]]) -> dict[str, Any]:
    from kernel import evidence_loop
    from kernel.security import summary

    return {"security.json": summary(project), evidence_loop.FILE: evidence_loop.loop_file(records)}


def controls(project: Any) -> list[dict[str, Any]]:
    """The control table as the attestation reads it: each control's status and what evidences it."""
    records, _ = _events(project)
    return [dict(c, word=STATUS_WORD.get(c["status"], c["status"]))
            for c in evidence_pack._controls(_files(project, records))]


def _of(records: list[dict[str, Any]], *kinds: str) -> list[dict[str, Any]]:
    return [r for r in records if (r.get("event") or {}).get("kind") in kinds]


def _rec(project: Any, r: dict[str, Any], what: str, view: str) -> dict[str, Any]:
    p = r["event"].get("payload") or {}
    return {"what": what, "person": p.get("person"), "persona": p.get("persona"), "at": r["event"].get("at"),
            "seq": r.get("seq"), "href": href(project.pid, view)}


def _oversight(project: Any, records: list[dict[str, Any]], files: dict[str, Any]) -> tuple[list, list]:
    from kernel import evidence_loop

    rows = [_rec(project, r, f"decision on {(r['event']['payload'] or {}).get('card') or 'a card'}: "
                             f"{(r['event']['payload'] or {}).get('verdict')}", "ledger")
            for r in _of(records, "decision")][-RECENT:][::-1]
    answers = evidence_loop.answered(files)
    if answers:
        rows.append({"what": f"{answers} signed answer(s) from people in the loop", "href": href(project.pid, "inbox")})
    missing = [] if rows else [{"what": "no decision is recorded yet: a person deciding a card in the Inbox evidences "
                                        "human oversight", "step": {"label": "Open the Inbox",
                                                                    "route": href(project.pid, "inbox"),
                                                                    "control": "decide"}}]
    return rows, missing


def _records(project: Any, records: list[dict[str, Any]], check: Any) -> tuple[list, list]:
    runs = _of(records, "gnomon_run")
    rows = [{"what": f"the ledger: {len(records)} record(s), chain {'intact' if check.intact else 'broken'}",
             "href": href(project.pid, "ledger")},
            {"what": f"{len(runs)} Gnomon run(s) recorded", "href": href(project.pid, "cell")}]
    missing: list[dict[str, Any]] = [{"what": "the product's own runtime logs are not here: the factory records its "
                                              "own runs and decisions", "step": None}]
    if not check.intact:
        missing.insert(0, {"what": f"the ledger's chain breaks at record {check.broken_seq}: what it covers cannot "
                                   "be trusted as recorded", "step": {"label": "Open the Ledger",
                                                                      "route": href(project.pid, "ledger"),
                                                                      "control": "who_acted"}})
    return rows, missing


def _robust(project: Any, records: list[dict[str, Any]], files: dict[str, Any]) -> tuple[list, list]:
    sec = files["security.json"]
    gates = _of(records, "gate")
    rows = [_rec(project, r, f"gate on {(r['event']['payload'] or {}).get('task')}: "
                             f"{(r['event']['payload'] or {}).get('verdict')}", "ledger")
            for r in gates][-RECENT:][::-1]
    rows += [{"what": f"security scan by {s.get('tool')} {s.get('version')}", "href": href(project.pid, "checks")}
             for s in sec.get("scans") or []]
    rows += [{"what": f"risk {a['finding']} ({a['level']}) accepted by {a['person']} until {a['expires']}",
              "person": a["person"], "persona": a["persona"], "href": href(project.pid, "checks")}
             for a in sec.get("accepted_risks") or []]
    missing = []
    if not sec.get("scans"):
        missing.append({"what": "no security scan yet", "step": {"label": "Run the secret scan",
                                                                 "route": href(project.pid, "checks"),
                                                                 "control": "health_run"}})
    if not gates:
        missing.append({"what": "no gate has judged a task yet: accuracy is evidenced by gated work",
                         "step": {"label": "Open Tasks", "route": href(project.pid, "tasks"), "control": None}})
    return rows, missing


def drill(project: Any, control: str) -> dict[str, Any]:
    """One control's status, the records behind it, what is missing with its step, and Ask Rihma's question."""
    records, check = _events(project)
    files = _files(project, records)
    table = {c["control"]: c for c in evidence_pack._controls(files)}
    if control not in table:
        raise LookupError(f"no control {control!r}; the controls are {', '.join(table)}")
    c = table[control]
    if control == "ai-act:art14":
        rows, missing = _oversight(project, records, files)
    elif control == "ai-act:art12":
        rows, missing = _records(project, records, check)
    elif control in ("ai-act:art15", "nis2:art21"):
        rows, missing = _robust(project, records, files)
    else:
        rows, missing = [], [{"what": OUTSIDE[control], "step": {"label": "Add material",
                                                                  "route": href(project.pid, "overview"),
                                                                  "control": "add_material"}}]
    nxt = next((m["step"] for m in missing if m.get("step")), None)
    return {"project": project.pid, "control": control, "topic": c["topic"], "status": c["status"],
            "word": STATUS_WORD.get(c["status"], c["status"]), "by": c["by"], "records": rows, "missing": missing,
            "next": nxt, "ask": f"What proves {control} on this project?",
            "note": "evidenced, partial or not: a reviewer judges conformity, never the factory"}


def detected_summary(got: dict[str, Any]) -> dict[str, Any]:
    """The Integrations view's one line (FR-ITD1-AC-10) from kernel/integration_detect.py ``compare``: detected in the
    code, declared on the plan, detected but not declared, declared but not seen; not measured (never 0) when no
    file of the project could be read."""
    if got.get("measured") is False:
        why = "; ".join(got.get("not_measured_why") or []) or "no file of the project could be read"
        return {"measured": False, "line": f"Detected in the code: not measured ({why})", "why": why}
    todo, matched = len(got.get("detected_not_declared") or []), len(got.get("matched") or [])
    unseen, dismissed = len(got.get("declared_not_seen") or []), len(got.get("dismissed") or [])
    detected, declared = todo + matched + dismissed, matched + unseen
    line = f"Detected in the code: {detected} · declared: {declared} · {todo} not declared"
    if unseen:
        line += f" · {unseen} declared but not seen"
    return {"measured": True, "detected": detected, "declared": declared, "not_declared": todo, "not_seen": unseen,
            "dismissed": dismissed, "line": line, "state": "ok" if not todo and not unseen else "look"}
