"""Everything that waits on a decision, per project and across projects, by cause and by how long (FR-DEC1).

The owner (2026-11-30, FB-0014): every view populated per project, actionable, every number traced to its records.
The Inbox showed cards; Decide what matters showed a ranked list. Neither said how long each had waited, why it
waits, which of them Rihma could settle for the person, or what never reached the Inbox at all: an agent that
stopped before a risky action, a question put to a person, and the hundreds of proposals an adopted project's own
repository raised. This module reads all of them, by rule, and writes nothing:

- **items**, one per thing to decide: an open card (kernel/canon.py), an agent's action waiting for approval
  (kernel/action_gate.py), an ask put to a person (kernel/hitl.py), an assumption that grew until it blocks the next
  step (kernel/assumption_weight.py), and per adopted project one row per action of its alignment's triage
  (kernel/alignment_triage.py: defer the convention items, reject the stale ones, accept those from current
  sources) plus the rest a person looks at. Each says its **cause** (why it waits, in the reader's words), whether it
  **blocks** work, when it was raised and how many hours it has **waited** against the inbox target
  (kernel/approval_rules.py ``WAIT_WARN_HOURS``), who may decide it, where to act on it, and **Rihma's proposal**
  when there is one (the triage's rule for a card, approval for a low-risk agent action, the alignment's own
  advice) or why it stays with a person;
- **groups** by cause, blocking causes first, each with its count and oldest wait;
- per project a **summary** (open, blocking, oldest wait, repository proposals, proposals Rihma can settle, the
  standing rules in force) so every project has its row, even one where nothing waits;
- **missing**: what cannot be known and how to fix it (an adopted project whose repository was never read for
  alignment, a project whose records cannot be read).

One item in depth, for the drill drawer, is kernel/decide_item.py.
"""

from __future__ import annotations

import datetime as dt
import os
import re
import threading
from collections.abc import Callable
from typing import Any

from kernel import action_gate, approval_rules, triage
from kernel.canon import Canon, deciders_of
from kernel.work_structures import plural as n

TARGET_HOURS = approval_rules.WAIT_WARN_HOURS
LATE_HOURS = 24.0
# Each cause: its heading, why it waits in the reader's words, and whether it blocks work. Blocking causes first.
CAUSES: dict[str, tuple[str, str, bool]] = {
    "incident": ("A production incident", triage.BLOCKS["incident"][1], True),
    "escalation": ("A stuck task", triage.BLOCKS["escalation"][1], True),
    "approval": ("A plan to approve", triage.BLOCKS["approval"][1], True),
    "go_ahead": ("A go-ahead on the spec", triage.BLOCKS["go_ahead"][1], True),
    "question": ("A question that blocks the requirements", triage.BLOCKS["question"][1], True),
    "validation": ("A release to accept", triage.BLOCKS["validation"][1], True),
    "holdout_ruling": ("A hidden test that failed", triage.BLOCKS["holdout_ruling"][1], True),
    "deploy_gate": ("A go-live to approve", triage.BLOCKS["deploy_gate"][1], True),
    "held": ("A decision that holds work up", "the next step waits on it", True),
    "agent_action": ("An agent waits to act", "a coding agent asked before a risky action and stops until a person "
                                              "decides", True),
    "assumption": ("An assumption that now blocks", "an assumption grew in importance and the next step rests on "
                                                     "it", True),
    "ask_required": ("A required answer", "delivery waits on a person's answer in People in the loop", True),
    "ask": ("A question put to a person", "it waits on that person's answer; nothing is held meanwhile", False),
    "question_open": ("Questions Rihma can assume", "the requirements can go on with a suggested answer until it "
                                                    "matters", False),
    "change": ("Changes and updates", "a change waits to be accepted, deferred or rejected; nothing is held", False),
    "repo": ("Proposals from the project's own repository", "the repository's own plans, tests and Rihmasto's "
                                                           "conventions wait to be accepted, deferred or rejected; "
                                                           "the code never changes", False),
    "insight": ("Insights from elsewhere to vet", "an imported insight waits to be accepted or dismissed; nothing "
                                                  "is held", False),
    "other": ("Other decisions a person takes", "only a person decides this kind; nothing is held meanwhile", False),
}
ORDER = list(CAUSES)
_ALIGN_PROPOSED = ("defer_convention", "reject_stale", "accept_current")
_CACHE: dict[str, tuple[tuple[float, ...], dict[str, Any]]] = {}
_CACHE_LOCK = threading.Lock()
Holding = Callable[[str], "tuple[str, ...]"]


def _when(stamp: object) -> dt.datetime | None:
    if not isinstance(stamp, str) or not stamp:
        return None
    try:
        at = dt.datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    except ValueError:
        return None
    return at if at.tzinfo else at.replace(tzinfo=dt.UTC)


def _now(factory: Any) -> dt.datetime:
    now = factory.clock.now()
    return now if now.tzinfo else now.replace(tzinfo=dt.UTC)


def wait_of(factory: Any, created: object) -> float | None:
    """Hours since ``created``, or None when the record does not say when."""
    at = _when(created)
    return None if at is None else round(max(0.0, (_now(factory) - at).total_seconds() / 3600), 1)


def tone_of(hours: float | None) -> str:
    """How late a wait is: within the inbox target (good), past it (warning), past a day (critical)."""
    if hours is None:
        return "neutral"
    return "good" if hours <= TARGET_HOURS else "warning" if hours <= LATE_HOURS else "critical"


def hours_said(hours: float | None) -> str:
    if hours is None:
        return "when it was raised is not recorded"
    if hours < 1:
        return "under an hour"
    if hours < 48:
        return f"{hours:.0f} h"
    return f"{hours / 24:.0f} days"


def _item(factory: Any, project: Any, **fields: Any) -> dict[str, Any]:
    cause = fields["cause"]
    wait = wait_of(factory, fields.get("created"))
    base = {"project": project.pid, "project_title": title_of(project),
            "blocking": CAUSES[cause][2], "why": CAUSES[cause][1], "wait_h": wait, "tone": tone_of(wait),
            "wait_said": hours_said(wait), "deciders": [], "proposal": None, "stays": "", "count": 1}
    return base | fields


def title_of(project: Any) -> str:
    """A project's name as people read it; Rihmasto's own records are "Rihmasto itself" on every face."""
    if project.pid.startswith("_"):
        return "Rihmasto itself"
    return str(project.meta.get("title") or project.pid)


def _href(pid: str, view: str, ref: str | None = None) -> str:
    return f"#/p/{pid}/{view}" + (f"/{ref}" if ref else "")


def page_of(pid: str) -> str:
    """The view a project's waiting decisions are on: Decide what matters, or for Rihmasto itself (which has no such
    tab) its Inbox, whose top carries the same chart."""
    return "inbox" if pid.startswith("_") else "triage"


def stays_said(items: list[dict[str, Any]]) -> str:
    """What a batch leaves with the person, said only when something blocking waits."""
    return "; the blocking ones stay with you" if any(i["blocking"] for i in items) else ""


# -- cards ------------------------------------------------------------------------------------------------------

def _card_cause(card: dict[str, Any]) -> str:
    if triage._blocking(card):
        return card["kind"] if card["kind"] in triage.BLOCKS else "held"
    if card["kind"] == "question":
        return "question_open"
    return "change" if card["kind"] in triage.DEFER else "other"


_REQUEST = re.compile(r"^\[(?:embed|signal|insight) [A-Z]+-\d+(?: via [\w-]+)?\]\s*")
_PLURAL = re.compile(r"\b(\d+) ([a-z][a-z -]*?)\(s\)")


def _clean(text: str) -> str:
    """A record's line as a person reads it: no "[embed E-001]" request prefix, "3 rounds" for "3 round(s)"."""
    return _PLURAL.sub(lambda m: f"{m.group(1)} {m.group(2)}{'' if m.group(1) == '1' else 's'}", _REQUEST.sub("", text))


def _card_item(factory: Any, project: Any, canon: Canon, card: dict[str, Any]) -> dict[str, Any]:
    from kernel.card_words import plain

    cause = _card_cause(card)
    said = plain(card | {"title": _clean(str(card.get("title") or ""))}, project)
    out = _item(factory, project, ref=card["id"], source="card", kind=card["kind"], cause=cause,
                title=_clean(said or str(card.get("title") or card["id"])), created=card.get("created"),
                deciders=list(deciders_of(card)), href=_href(project.pid, "inbox", card["id"]))
    if CAUSES[cause][2]:
        return out | {"stays": "it blocks work: Rihma never assumes it, a person decides it"}
    assume = triage._assume_of(canon, card)
    if assume["verdict"]:
        return out | {"proposal": {"verdict": assume["verdict"], "said": assume["said"]}}
    return out | {"stays": assume["said"]}


# -- agent actions, asks, assumptions -------------------------------------------------------------------------------

def _action_item(factory: Any, project: Any, act: dict[str, Any]) -> dict[str, Any]:
    risk = str(act.get("risk") or "medium")
    out = _item(factory, project, ref=act["id"], source="action", kind="agent_action", cause="agent_action",
                title=f"{act.get('agent') or 'an agent'}: {str(act.get('action') or '')[:200]}",
                created=act.get("created"), risk=risk,
                href=_href(project.pid, "loop"))
    if risk == "low":
        return out | {"proposal": {"verdict": "approve", "said": "approve it: low risk, judged from the action itself "
                                                                 "as well as from what the agent declared"}}
    if risk == "critical":
        return out | {"stays": "critical: it is decided on its own, never in a batch or by a rule"}
    return out | {"stays": f"{risk} risk: a person looks at it before the agent goes on"}


def _ask_items(factory: Any, project: Any) -> list[dict[str, Any]]:
    from kernel import hitl

    if not project.path(hitl.FILE).exists():
        return []
    required = {a["id"] for a in hitl.blocking(project)}
    out = []
    for a in hitl.asks(project, state="open"):
        to = (a.get("to") or {})
        who = to.get("person") or str(to.get("persona") or "someone").replace("_", " ")
        out.append(_item(factory, project, ref=a["id"], source="ask", kind="ask",
                         cause="ask_required" if a["id"] in required else "ask",
                         title=f"{str(a.get('text') or '')[:200]} (asked of {who})", created=a.get("at"),
                         deciders=[to["persona"]] if to.get("persona") else [], href=_href(project.pid, "loop"),
                         stays=f"{who} answers it in People in the loop"))
    return out


def _grown(factory: Any, project: Any) -> list[dict[str, Any]]:
    from kernel.assumption_weight import weights

    return [_item(factory, project, ref=w["id"], source="assumption", kind="assumption", cause="assumption",
                  title=str(w.get("text") or w["id"])[:200], created=None,
                  href=_href(project.pid, "assumptions", w["id"]),
                  stays=f"confirm or correct it: {w['blocks']} ({w['trigger']})")
            for w in weights(project) if w.get("blocking")]


# -- an adopted project's own repository (its alignment's triage) ---------------------------------------------------

def _stamps(project: Any) -> tuple[float, ...]:
    """When the alignment's inputs last changed: its triage is read again only when one of them did."""
    out = []
    for name in ("alignment/scan.json", "alignment/decisions.json", "alignment/deferred.json", "contract.json"):
        try:
            out.append(os.stat(project.path(name)).st_mtime)
        except OSError:
            out.append(0.0)
    return tuple(out)


def alignment_head(project: Any) -> dict[str, Any] | None:
    """The alignment's triage head (counts, advice, actions) when the project was read for alignment; None when it
    does not apply; ``{"scanned": False}`` when it applies and was never read. Kept while its inputs are unchanged."""
    from kernel import alignment_records as ar

    if not ar.applies(project):
        return None
    if not project.path(ar.SCAN).exists():
        return {"scanned": False}
    key, stamps = str(project.path(".")), _stamps(project)
    with _CACHE_LOCK:
        hit = _CACHE.get(key)
    if hit and hit[0] == stamps:
        return hit[1]
    view = ar.view(project)
    head = {"scanned": True, "at": (view.get("scan") or {}).get("at"), "triage": view.get("triage") or {}}
    with _CACHE_LOCK:
        _CACHE[key] = (stamps, head)
    return head


def _repo_items(factory: Any, project: Any, head: dict[str, Any]) -> list[dict[str, Any]]:
    t = head.get("triage") or {}
    advised = {a.get("do") for a in t.get("advice") or [] if a.get("do")}
    covered, out = 0, []
    for act in t.get("actions") or []:
        if act["do"] == "restore":
            continue
        covered += act["count"]
        proposed = act["do"] in _ALIGN_PROPOSED and act["do"] in advised
        out.append(_item(factory, project, ref=f"align:{act['do']}", source="repo", kind="alignment", cause="repo",
                         title=f"{act['label']}: {act['count']} item{'s' if act['count'] != 1 else ''}",
                         created=head.get("at"), count=act["count"], href=_href(project.pid, "align"),
                         deciders=["developer", "product_owner", "business_owner", "it"], items=list(act["items"]),
                         proposal={"verdict": act["do"], "said": act["impact"]} if proposed else None,
                         stays="" if proposed else "Rihma does not advise it here: decide it on the Alignment tab"))
    rest = int(t.get("to_decide") or 0) - covered
    if rest > 0:
        out.append(_item(factory, project, ref="align:look", source="repo", kind="alignment", cause="repo",
                         title=f"{n(rest, 'item')} to look at yourself (weak traces, possible risks or changed "
                               "since accepted)", created=head.get("at"), count=rest,
                         href=_href(project.pid, "align"), stays="a person reads each one on the Alignment tab"))
    return out


# -- one project ---------------------------------------------------------------------------------------------------

def project_items(factory: Any, project: Any) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    """Everything that waits on a decision in one project, and its alignment head (or None)."""
    canon = Canon(project)
    items = [_card_item(factory, project, canon, c) for c in canon.cards(state="open")]
    items += [_action_item(factory, project, a) for a in action_gate.list_requests(project, state="pending")]
    items += _ask_items(factory, project)
    items += _grown(factory, project)
    items += __import__("kernel.insight_import.view", fromlist=["x"]).decide_items(factory, project, _item, _href)
    head = None if project.pid.startswith("_") else alignment_head(project)
    if head and head.get("scanned"):
        items += _repo_items(factory, project, head)
    return items, head


def _rules(project: Any) -> dict[str, Any]:
    """The standing rules in force: the agent actions' rule (kernel/approval_rules.py) and delegated card kinds."""
    from kernel import delegation

    state = approval_rules.rules(project)
    rule = state.get("rule") or {}
    active = [d for d in delegation.delegations(project) if d.get("state") == "active"]
    asked = len(action_gate.list_requests(project))
    return {"preset": state["preset"], "active": bool(state.get("active")), "max_risk": state.get("max_risk"),
            "id": rule.get("id"), "by": rule.get("by"), "until": rule.get("until"),
            "approved_today": state.get("approved_today", 0), "asked": asked,
            "delegations": [{"id": d.get("id"), "kinds": d.get("kinds"), "by": d.get("person"), "until": d.get("until")}
                            for d in active],
            "mode": "apply" if state.get("active") or active else "audit"}


def _own(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """What waits on a person: every row but the repository's proposals."""
    return [i for i in items if i["source"] != "repo"]


def _waits(items: list[dict[str, Any]]) -> list[float]:
    return [i["wait_h"] for i in _own(items) if i["wait_h"] is not None]


def _counted(items: list[dict[str, Any]], source: str) -> int:
    return sum(i["count"] for i in items if i["source"] == source)


def _repo_state(head: dict[str, Any] | None) -> str:
    if head is None:
        return "na"
    return "read" if head.get("scanned") else "unread"


def summary(project: Any, items: list[dict[str, Any]], head: dict[str, Any] | None) -> dict[str, Any]:
    """One project's row: what waits, what blocks, how long, what Rihma can settle and the rules in force."""
    own, waits = _own(items), _waits(items)
    oldest = max(waits, default=None)
    return {"project": project.pid, "title": title_of(project),
            "open": len(own), "blocking": sum(1 for i in own if i["blocking"]),
            "oldest_h": oldest, "oldest_said": "nothing waits" if oldest is None else hours_said(oldest),
            "tone": tone_of(oldest) if own else "good", "over_target": sum(1 for w in waits if w > TARGET_HOURS),
            "repo": _counted(items, "repo"), "repo_state": _repo_state(head),
            "proposals": sum(i["count"] for i in items if i["proposal"]), "rules": _rules(project),
            "href": _href(project.pid, page_of(project.pid))}


# -- every project -------------------------------------------------------------------------------------------------

def key_of(item: dict[str, Any]) -> str:
    """An item's key across projects: card ids repeat from one project to the next."""
    return f"{item['project']}|{item['ref']}"


def mine(item: dict[str, Any], holding: tuple[str, ...] | None, persona: str | None) -> dict[str, Any]:
    """Whether the person may decide it, and the persona they would sign with (the one asked for, when it fits)."""
    need = item["deciders"]
    if holding is None:
        return item | {"key": key_of(item), "yours": True, "decide_as": persona if persona in need else None}
    if not need:
        return item | {"key": key_of(item), "yours": bool(holding),
                       "decide_as": persona if persona in holding else (holding[0] if holding else None)}
    pick = persona if persona in need and persona in holding else next((p for p in need if p in holding), None)
    return item | {"key": key_of(item), "yours": pick is not None, "decide_as": pick}


def _rank(item: dict[str, Any]) -> tuple[int, int, float, str]:
    return (ORDER.index(item["cause"]), 0 if item["blocking"] else 1, -(item["wait_h"] or 0.0), item["key"])


def _groups(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for cause in ORDER:
        group = [i for i in items if i["cause"] == cause]
        if not group:
            continue
        waits = [i["wait_h"] for i in group if i["wait_h"] is not None]
        label, why, blocking = CAUSES[cause]
        out.append({"cause": cause, "label": label, "why": why, "blocking": blocking, "items": group,
                    "count": sum(i["count"] for i in group), "rows": len(group),
                    "oldest_h": max(waits) if waits else None})
    return out


def by_project(take: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The proposal's count per project, the largest first (FR-ASK1-AC-32)."""
    rows: dict[str, dict[str, Any]] = {}
    for i in take:
        r = rows.setdefault(i["project"], {"project": i["project"], "title": i.get("project_title") or i["project"],
                                           "count": 0})
        r["count"] += i["count"]
    return sorted(rows.values(), key=lambda r: (-r["count"], r["title"]))


def _proposal(items: list[dict[str, Any]]) -> dict[str, Any]:
    take = [i for i in items if i["proposal"] and i["yours"]]
    theirs = [i for i in items if i["proposal"] and not i["yours"]]
    return {"keys": [i["key"] for i in take], "rows": len(take), "count": sum(i["count"] for i in take),
            "projects": sorted({i["project"] for i in take}), "not_yours": len(theirs), "by_project": by_project(take),
            "by_verdict": {v: sum(i["count"] for i in take if i["proposal"]["verdict"] == v)
                           for v in sorted({i["proposal"]["verdict"] for i in take})}}


def _missing(summaries: list[dict[str, Any]], broken: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = [{"project": s["project"], "title": s["title"], "kind": "repo_unread", "fix": "decide.align_scan",
            "said": f"{s['title']}: its repository was never read for alignment, so what its own plans and tests "
                    "ask you to decide is not known. Rihma reads it (nothing is written there) on your yes."}
           for s in summaries if s["repo_state"] == "unread"]
    return out + broken


def _blocking_said(own: list[dict[str, Any]]) -> str:
    blocking = [i for i in own if i["blocking"]]
    if not blocking:
        return ", none blocks work"
    b = max(blocking, key=lambda i: i["wait_h"] or 0)
    return (f"; {len(blocking)} block{'s' if len(blocking) == 1 else ''} work, the longest {b['project_title']} "
            f"{b['ref']} for {b['wait_said']} ({b['why']})")


def _target_said(waits: list[float]) -> str:
    if not waits:
        return ""
    late = sum(1 for w in waits if w > TARGET_HOURS)
    return f"; {late} past the {TARGET_HOURS:.0f} h target" if late else f"; all within the {TARGET_HOURS:.0f} h target"


def _head_said(summaries: list[dict[str, Any]], own: list[dict[str, Any]], waits: list[float]) -> str:
    if not own:
        return "Nothing waits on a person" + (" here." if len(summaries) == 1 else " in any project.")
    head = f"{n(len(own), 'decision')} wait{'s' if len(own) == 1 else ''}"
    if len(summaries) > 1:
        head += f" across {n(len({i['project'] for i in own}), 'project')}"
    yours = sum(1 for i in own if i.get("yours"))
    if yours != len(own):       # the badge and the Inbox count only these (FR-NXT1): each figure says what it counts
        head += f" ({yours} yours)"
    return head + _blocking_said(own) + _target_said(waits) + "."


def _said(summaries: list[dict[str, Any]], items: list[dict[str, Any]], proposal: dict[str, Any]) -> str:
    own, repo = _own(items), _counted(items, "repo")
    if not own and not repo:
        return ("Nothing waits on a decision here." if len(summaries) == 1 else
                f"Nothing waits on a decision in {n(len(summaries), 'project')}.")
    head = _head_said(summaries, own, _waits(items))
    if repo:
        whose = "its own repository" if len(summaries) == 1 else "the projects' own repositories"
        head += f" {n(repo, 'proposal')} from {whose} wait{'s' if repo == 1 else ''}" + (" too." if own else ".")
    if proposal["count"]:
        head += f" Rihma can settle {proposal['count']} of them for you in one signed batch{stays_said(own)}."
    return head


def _read_all(factory: Any, projects: list[Any], persona: str | None, holding_of: Holding | None
              ) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """(every project's rows for the person, each project's summary, the projects that cannot be read)."""
    items: list[dict[str, Any]] = []
    summaries: list[dict[str, Any]] = []
    broken: list[dict[str, Any]] = []
    for p in projects:
        try:
            rows, head = project_items(factory, p)
        except (OSError, ValueError, KeyError, TypeError) as exc:     # one unreadable project is said, never fatal
            title = title_of(p)
            broken.append({"project": p.pid, "title": title, "kind": "unreadable", "fix": None,
                           "said": f"{title}: its records cannot be read now ({exc}); ask Rihma why, or open its Data "
                                   "and context page"})
            continue
        holding = holding_of(p.pid) if holding_of else ((persona,) if persona else None)
        rows = [mine(i, holding, persona) for i in rows]
        items += rows
        summaries.append(summary(p, rows, head))
    return sorted(items, key=_rank), summaries, broken


def _stats(items: list[dict[str, Any]], proposal: dict[str, Any]) -> dict[str, Any]:
    waits = _waits(items)
    return {"open": len(_own(items)), "blocking": sum(1 for i in items if i["blocking"]),
            "yours": sum(1 for i in _own(items) if i["yours"]),
            "over_target": sum(1 for w in waits if w > TARGET_HOURS),
            "oldest_h": max(waits, default=None), "repo": _counted(items, "repo"), "proposals": proposal["count"]}


def queue(factory: Any, project: Any = None, *, persona: str | None = None,
          holding_of: Holding | None = None) -> dict[str, Any]:
    """What waits on a decision in one project or every project, for the person asking: items grouped by cause
    (blocking first), each project's summary, Rihma's proposal, what is missing, and one sentence of it all."""
    projects = [project] if project is not None else list(factory.projects())
    items, summaries, broken = _read_all(factory, projects, persona, holding_of)
    proposal = _proposal(items)
    public = [{k: v for k, v in i.items() if k != "items"} for i in items]    # an alignment row's ids: in its drawer
    return {"scope": project.pid if project is not None else None, "persona": persona, "target_hours": TARGET_HOURS,
            "late_hours": LATE_HOURS, "items": public, "groups": _groups(public), "projects": summaries,
            "proposal": proposal, "missing": _missing(summaries, broken), "stats": _stats(items, proposal),
            "said": _said(summaries, items, proposal)}


__all__ = ["CAUSES", "LATE_HOURS", "ORDER", "TARGET_HOURS", "alignment_head", "hours_said", "key_of", "mine",
           "page_of", "project_items", "queue", "stays_said", "summary", "title_of", "tone_of", "wait_of"]
