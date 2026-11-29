"""Judgement lenses and anti-rubber-stamp metrics (Producer = Agents, Judge = Lenses, Decider = Roles).

A role grants authority to decide; a lens is a viewpoint from which a person judges whether work is right
for the customer, the business, the data, security, ethics/law, operations, or architecture — even when
they do not own the project or task.

This module is read-only and pure stdlib:
- ``analyze_item`` detects which lenses a change, plan, or decision touches and which have not weighed in yet.
- ``quality_metrics`` measures approval speed, revision/rejection rate, and fast unchallenged approvals so a
  team can distinguish real judgement from fast rubber-stamping.
"""

from __future__ import annotations

import datetime as dt
import re
from statistics import median
from typing import Any

from kernel.canon import Canon
from kernel.learn import FACTORY_PID

LENSES: tuple[dict[str, Any], ...] = (
    {"id": "customer", "label": "Customer", "personas": ("product_owner", "end_user"),
     "question": "Does this actually solve the customer's problem without surprising or hurting users?",
     "pattern": r"\b(customer|user|ux|ui|onboard|checkout|notif|email|message|feedback|beta|experience|flow)\b"},
    {"id": "business", "label": "Business", "personas": ("business_owner", "product_owner"),
     "question": "Does the value, scope, pricing, or commercial commitment justify this change?",
     "pattern": r"\b(price|pricing|billing|sales|revenue|contract|cost|budget|sla|roadmap|scope|launch|tier)\b"},
    {"id": "data", "label": "Data", "personas": ("ai_architect", "developer", "compliance"),
     "question": "What happens to data quality, lineage, retention, schemas, or analytics?",
     "pattern": r"\b(data|schema|database|sql|table|migration|export|import|analytics|dataset|pii|retention|sync)\b"},
    {"id": "security", "label": "Security", "personas": ("it", "compliance"),
     "question": "Could this expose secrets, weaken auth/access control, or widen the attack surface?",
     "pattern": r"\b(auth|token|secret|key|password|oauth|sso|permission|role|encrypt|webhook|public|expose|cve)\b"},
    {"id": "legal", "label": "Legal & Ethics", "personas": ("compliance", "business_owner"),
     "question": "Is this ethically, morally, and lawfully right (privacy, consent, licences, compliance)?",
     "pattern": r"\b(gdpr|privacy|consent|legal|law|licen[cs]e|audit|compliance|policy|terms|ethic|personal|eu)\b"},
    {"id": "operations", "label": "Operations", "personas": ("it", "developer"),
     "question": "Can we deploy, monitor, roll back, and support this reliably in production?",
     "pattern": r"\b(deploy|cloud|docker|ci/cd|pipeline|monitor|alert|incident|backup|rollback|infra|scale|uptime)\b"},
    {"id": "architecture", "label": "Architecture", "personas": ("developer", "ai_architect"),
     "question": "Does this fit cleanly with our system boundaries, maintainability, and agent workflows?",
     "pattern": r"\b(api|mcp|agent|model|prompt|refactor|module|interface|coupling|dependency|sdk|architecture)\b"},
)
_COMPILED = tuple((item, re.compile(item["pattern"], re.I)) for item in LENSES)
FAST_APPROVAL_SECONDS = 60.0
MIN_SAMPLE = 3


def _parse_ts(raw: Any) -> dt.datetime | None:
    if not raw:
        return None
    try:
        return dt.datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except ValueError:
        return None


def _lens_prompt(touched: list[dict[str, str]], missing: list[dict[str, str]]) -> str:
    t_lbl = ", ".join(x["label"] for x in touched) or "general"
    m_part = ". Missing viewpoints so far: " + ", ".join(x["label"] for x in missing) if missing else ""
    return (f"Play Devil's Advocate on this decision. Touched viewpoints: {t_lbl}{m_part}. "
            "What hidden risk, data/legal/customer consequence, or blind spot could we miss if we approve now?")


def analyze_item(text: str, *, files: list[str] | None = None, covered_personas: list[str] | None = None,
                 covered_lenses: list[str] | None = None) -> dict[str, Any]:
    """Detect which judgement lenses an item touches and which have not yet weighed in."""
    haystack = (text or "") + "\n" + " ".join(files or [])
    personas = {str(p).lower() for p in (covered_personas or []) if p}
    explicit = {str(x).lower() for x in (covered_lenses or []) if x}
    touched: list[dict[str, str]] = []
    covered: list[dict[str, str]] = []
    missing: list[dict[str, str]] = []
    for lens, rx in _COMPILED:
        if not rx.search(haystack):
            continue
        entry = {"id": lens["id"], "label": lens["label"], "question": lens["question"]}
        touched.append(entry)
        is_hit = lens["id"] in explicit or bool(personas & set(lens["personas"]))
        (covered if is_hit else missing).append(entry)
    return {"touched": touched, "covered": covered, "missing": missing, "prompt": _lens_prompt(touched, missing)}


def _card_lenses(card: dict[str, Any]) -> dict[str, Any]:
    text = f"{card.get('title') or ''}\n{card.get('body') or ''}"
    payload = card.get("payload") or {}
    if isinstance(payload, dict) and payload.get("text"):
        text += f"\n{payload['text']}"
    covered = [str(o.get("persona")) for o in (card.get("opinions") or []) if isinstance(o, dict) and o.get("persona")]
    covered += [str(c.get("persona")) for c in (card.get("comments") or []) if isinstance(c, dict) and c.get("persona")]
    return analyze_item(text, covered_personas=covered)


def _projects(factory: Any, project: Any | None) -> list[Any]:
    if project is not None:
        return [project]
    return [p for p in factory.projects() if p.pid != FACTORY_PID]


def _decision_stats(cards: list[dict[str, Any]]) -> dict[str, Any]:
    accepted = 0
    rejected = 0
    fast = 0
    durations: list[float] = []
    for c in cards:
        d = c.get("decision")
        if not isinstance(d, dict):
            continue
        verdict = str(d.get("verdict") or "").lower()
        is_acc = verdict in ("accept", "approve", "validate")
        accepted += int(is_acc)
        rejected += int(not is_acc)
        t0, t1 = _parse_ts(c.get("created")), _parse_ts(d.get("at"))
        secs = (t1 - t0).total_seconds() if t0 and t1 and t1 >= t0 else None
        if secs is not None:
            durations.append(secs)
        has_note = bool(str(d.get("reason") or "").strip()) or bool(c.get("comments"))
        if is_acc and secs is not None and secs <= FAST_APPROVAL_SECONDS and not has_note:
            fast += 1
    total = accepted + rejected
    return {"total": total, "accepted": accepted, "rejected": rejected, "fast": fast, "durations": durations}


def quality_metrics(factory: Any, project: Any | None = None) -> dict[str, Any]:
    """Measure real judgement vs fast rubber-stamping across decided cards (honest when sample < 3)."""
    decided: list[dict[str, Any]] = []
    for p in _projects(factory, project):
        try:
            decided.extend(Canon(p).cards(state="decided"))
        except (OSError, ValueError, KeyError):
            continue
    st = _decision_stats(decided)
    total = st["total"]
    if total < MIN_SAMPLE:
        return {"measured": False, "decided_total": total, "accepted": st["accepted"],
                "rejected_or_revised": st["rejected"], "fast_approvals": st["fast"],
                "rejection_rate_pct": None, "fast_rate_pct": None, "median_seconds": None,
                "risk": "not_measured",
                "headline": (f"Not enough decided items yet ({total} of {MIN_SAMPLE} needed) "
                             "to measure judgement quality."),
                "recommendation": ("Keep using Devil's Advocate and lens checks on high-impact decisions "
                                   "as decisions accumulate.")}
    rej_pct = round(100.0 * st["rejected"] / total, 1)
    fast_pct = round(100.0 * st["fast"] / max(1, st["accepted"]), 1) if st["accepted"] else 0.0
    med = round(median(st["durations"]), 1) if st["durations"] else None
    if fast_pct >= 70.0 and rej_pct <= 5.0:
        risk = "high"
        headline = (f"{st['fast']} of {st['accepted']} approvals happened in under {int(FAST_APPROVAL_SECONDS)}s "
                    f"with no written rationale ({rej_pct}% rejected/revised) — high risk of rubber-stamping.")
        rec = "Move low-risk routine items to autopilot and pull in a second lens before approving high-impact changes."
    elif fast_pct >= 40.0 or rej_pct <= 5.0:
        risk = "watch"
        headline = f"{total} decisions recorded ({rej_pct}% rejected/revised, {fast_pct}% fast unchallenged)."
        rec = "Spot-check fast approvals with Devil's Advocate to ensure real judgement rather than signing."
    else:
        risk = "healthy"
        headline = f"Substantive judgement signal: {rej_pct}% rejected/revised across {total} decisions."
        rec = "Keep separating routine sign-offs from cross-lens judgement calls."
    return {"measured": True, "decided_total": total, "accepted": st["accepted"],
            "rejected_or_revised": st["rejected"], "fast_approvals": st["fast"],
            "rejection_rate_pct": rej_pct, "fast_rate_pct": fast_pct, "median_seconds": med,
            "risk": risk, "headline": headline, "recommendation": rec}


def summary(factory: Any, project: Any | None = None) -> dict[str, Any]:
    """Full judgement view: anti-rubber-stamp quality metrics plus open cards with missing lenses."""
    open_items: list[dict[str, Any]] = []
    for p in _projects(factory, project):
        try:
            cards = Canon(p).cards(state="open")
        except (OSError, ValueError, KeyError):
            continue
        for c in cards:
            lens_info = _card_lenses(c)
            if lens_info["touched"]:
                open_items.append({"project": p.pid, "project_title": p.meta.get("title") or p.pid,
                                   "card": c["id"], "kind": c.get("kind"), "title": str(c.get("title") or "")[:120],
                                   "touched": lens_info["touched"], "missing": lens_info["missing"]})
    return {"quality": quality_metrics(factory, project), "open_lenses": open_items[:25],
            "lenses": [{"id": x["id"], "label": x["label"], "question": x["question"]} for x in LENSES]}


__all__ = ["LENSES", "analyze_item", "quality_metrics", "summary"]
