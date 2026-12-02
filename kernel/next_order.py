"""One ordered list of what holds a project up (FR-NXT1), read by Start here, Ask's "what next?", the Board's next
step and the persona guide, so none of them leads with a setup step while a real failure waits.

A sweep of a real home found Start here and "what should I do next?" leading with "Confirm what kind of work it is"
while Health said its CI failed and a value might be a real key, operations told "nothing waits on you" with three
incidents open, and a run a confidential project refused shown as Ready. Each reader built its own list from its own
source. Here, by rule and in this order:

1. **failure**: each Health check that fails for real, or has values a person must look at (its standing, from its
   cause: kernel/checks/health.py), and a run the project refused because a role is hosted (kernel/run_refusal.py);
   an open incident about the same check, or about that refusal, is said with it, once;
2. **incident**: every other open incident (kernel/incidents.py);
3. **blocking**: what waits on a person and holds work up (kernel/decide_queue.py: an escalation, an approval, a
   required answer, an agent that waits to act...).

Setup comes after, from each reader's own steps (Start here's kind, sources, findings; Health's ready fixes). Each
step names the personas who act on it, so a persona's list (``mine``) holds only theirs. Reading only.
"""

from __future__ import annotations

from typing import Any

RANKS = ("failure", "incident", "blocking")
# Who acts on a check that fails, by its kind; any other kind: developer, IT and operations.
OWNERS: dict[str, tuple[str, ...]] = {
    "tests": ("developer",), "custom": ("developer",), "ci": ("developer",), "repo_gate": ("developer",),
    "gnomon_check": ("developer",), "gnomon_eval": ("developer",), "gnomon_claim_check": ("developer",),
    "dependencies": ("developer", "it"), "secrets": ("it", "developer"), "security_gate": ("it", "compliance"),
    "licences": ("compliance", "developer"), "sbom": ("compliance", "it"), "gnomon_compliance": ("compliance",),
    "gnomon_dataflow": ("compliance", "it"), "gnomon_audit_verify": ("compliance", "it"),
}
DEFAULT_OWNERS = ("developer", "it", "operations")
GENERIC = ("failing", "not_measured")      # causes that say no more than the verdict: the check's name says it
INCIDENT_OWNERS = ("operations", "it", "developer")    # who looks into an incident (kernel/heal_wiring.py lists all)
EVERYONE = ("business_owner", "product_owner", "developer", "it", "operations", "compliance")


def _step(sid: str, label: str, why: str, route: str, control: str | None, rank: str,
          personas: tuple[str, ...] | list[str], **extra: Any) -> dict[str, Any]:
    return {"id": sid, "label": label, "why": why, "route": route, "control": control, "rank": rank,
            "personas": list(personas), **extra}


def _clip(text: Any, limit: int = 160) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0].rstrip(" ,.;:") + "…"


def _check_step(pid: str, r: dict[str, Any], look: bool) -> dict[str, Any]:
    cause = r.get("cause") or {}
    summary = _clip((r.get("last") or {}).get("summary"), 100)
    plain = cause.get("id") in GENERIC or not cause.get("title")
    label = f"{r['label']} {'needs a look' if look else 'fails'}" if plain else f"{r['label']}: {cause['title']}"
    why = "; ".join(x.rstrip(".") for x in (f"Health says {summary}" if summary else "", cause.get("fix")) if x)
    return _step(f"check:{r['check']}", label, why, f"#/p/{pid}/checks?explain={r['check']}",
                 "health_secret_mark" if look and r.get("kind") == "secrets" else None, "failure",
                 OWNERS.get(str(r.get("kind")), DEFAULT_OWNERS), check=r["check"], incidents=[])


def _checks(project: Any) -> list[dict[str, Any]]:
    from kernel.checks.health import LOOK, project_health, standing

    try:
        rows = project_health(project)["checks"]
    except (OSError, ValueError, KeyError):
        return []
    failed = [_check_step(project.pid, r, False) for r in rows if standing(r) == "failed"]
    return failed + [_check_step(project.pid, r, True) for r in rows if standing(r) == LOOK]


def _refused(project: Any) -> list[dict[str, Any]]:
    from kernel.run_refusal import standing

    got = standing(project)
    if got is None:
        return []
    return [_step("set_up_model", got["label"], got["said"], "#/models", "models_set", "failure", EVERYONE,
                  incidents=[], refused=True)]


def _incident_step(pid: str, i: dict[str, Any]) -> dict[str, Any]:
    return _step(f"incident:{i['id']}", f"Incident {i['id']}: {_clip(i.get('summary'), 90).rstrip('.')}",
                 f"it is {i.get('state') or 'open'}: look into it on Incidents, or ask Rihma to investigate it",
                 f"#/p/{pid}/incidents/{i['id']}", "incidents_open", "incident", INCIDENT_OWNERS, incidents=[i["id"]])


def _joined(step: dict[str, Any], i: dict[str, Any]) -> None:
    """An incident about a step already listed is said with that step, once; its people act on it too."""
    step["incidents"].append(i["id"])
    step["label"] += f" (incident {i['id']})"
    step["personas"] = list(dict.fromkeys(step["personas"] + list(INCIDENT_OWNERS)))


def _incidents(project: Any, said: list[dict[str, Any]]) -> list[dict[str, Any]]:
    from kernel import incidents as inc

    try:
        rows = [i for i in inc.incidents(project.factory, pid=project.pid) if i["state"] not in inc.DONE]
    except (OSError, ValueError):
        return []
    by_check = {f"check:{s['check']}": s for s in said if s.get("check")}
    refused = next((s for s in said if s.get("refused")), None)
    out = []
    for i in rows:
        where = str(i.get("where") or "")
        joined = by_check.get(where) or (refused if i.get("kind") == "confidential_refused" else None)
        if joined is not None:
            _joined(joined, i)
        elif i.get("kind") != "confidential_refused":     # a policy refusal with no run refused now: a notice
            out.append(_incident_step(project.pid, i))
    return out


def _blocking(project: Any) -> list[dict[str, Any]]:
    from kernel.decide_queue import project_items

    try:
        items, _ = project_items(project.factory, project)
    except (OSError, ValueError, KeyError):
        return []
    out = []
    for i in items:
        if not i["blocking"]:
            continue
        card = i["ref"] if i["source"] == "card" else None
        asked = _question_of(project, card) if i["kind"] == "question" else None
        if asked:          # a question card is settled by answering its question, where the question is
            out.append(_step(f"answer:{asked}", f"Answer {asked}: {_clip(i['title'], 90)}", i["why"],
                             f"#/p/{project.pid}/questions/{asked}", "answer", "blocking", i["deciders"] or EVERYONE,
                             card=card, question=asked))
            continue
        out.append(_step(f"decide:{i['ref']}", f"Decide {i['ref']}: {_clip(i['title'], 90)}", i["why"], i["href"],
                         "decide" if card else None, "blocking", i["deciders"] or EVERYONE,
                         **({"card": card} if card else {"ref": i["ref"]})))
    return out


def _question_of(project: Any, card: str | None) -> str | None:
    from kernel.canon import Canon

    try:
        return (Canon(project).get_card(card)["refs"] or {}).get("question") if card else None
    except (KeyError, OSError, ValueError):
        return None


def urgent(project: Any) -> list[dict[str, Any]]:
    """What holds the project up, most pressing first: real failures and values to look at (with the run it
    refused), then open incidents, then what blocks work until a person decides. Archived: nothing."""
    if project.pid.startswith("_") or project.meta.get("archived"):
        return []
    failing = _refused(project) + _checks(project)
    return failing + _incidents(project, failing) + _blocking(project)


def blocking_across(factory: Any, persona: str | None) -> list[dict[str, Any]]:
    """What blocks work in any project and ``persona`` may decide (Decide what matters' queue), longest wait first."""
    from kernel.decide_queue import queue

    try:
        items = queue(factory, persona=None if persona in (None, "*") else persona)["items"]
    except (OSError, ValueError, KeyError):
        return []
    rows = [i for i in items if i["blocking"] and i["yours"]]
    return sorted(rows, key=lambda i: -(i["wait_h"] or 0.0))


def waiting_on(factory: Any, project: Any, persona: str | None, holding_of: Any = None) -> dict[str, Any]:
    """What waits on the person, counted once as Decide what matters counts it (SW-decide-4): the cards they decide,
    and beside them the questions put to them, the agents waiting for their approval and the assumptions that now
    block; one project's, or every project's when ``project`` is None."""
    from kernel.decide_queue import queue

    try:
        q = queue(factory, project, persona=None if persona in (None, "*") else persona, holding_of=holding_of)
    except (OSError, ValueError, KeyError):
        return {"count": None, "cards": None, "beside": []}
    yours = [i for i in q["items"] if i["source"] != "repo" and i["yours"]]
    beside = [{"project": i["project"], "ref": i["ref"], "kind": i["kind"], "title": i["title"], "href": i["href"],
               "blocking": i["blocking"], "why": i["why"]} for i in yours if i["source"] != "card"]
    return {"count": len(yours), "cards": len(yours) - len(beside), "beside": beside}


def acts(step: dict[str, Any], persona: str | None) -> bool:
    """Whether ``persona`` acts on the step: everyone does when no persona (or "*", everything) is named."""
    return persona in (None, "*") or not step.get("personas") or persona in step["personas"]


def mine(project: Any, persona: str | None) -> list[dict[str, Any]]:
    """The urgent steps ``persona`` acts on."""
    return [s for s in urgent(project) if acts(s, persona)]


def keys(step: dict[str, Any]) -> set[str]:
    """What a step says, so the same card, check or incident is said once wherever two lists meet."""
    out = {str(step.get("id"))}
    if step.get("card"):
        out |= {f"card:{step['card']}", f"decide:{step['card']}"}
    return out | {f"incident:{i}" for i in step.get("incidents") or []}


def merged(*lists: list[dict[str, Any]], most: int | None = None) -> list[dict[str, Any]]:
    """The lists in order, each card, check or incident once; at most ``most``."""
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for s in (s for rows in lists for s in rows):
        if most is not None and len(out) == most:
            break
        k = keys(s)
        if k & seen:
            continue
        seen |= k
        out.append(s)
    return out


__all__ = ["OWNERS", "RANKS", "acts", "blocking_across", "keys", "merged", "mine", "urgent", "waiting_on"]
