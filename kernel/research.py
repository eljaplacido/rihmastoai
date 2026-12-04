"""Governed external research (FR-RSH1): cited public sources fetched on request or on a schedule, human-decided.

A run reads the topic's sources (kernel/research_sources.py: the platform's catalogue and, for a project, OSV for its
declared dependencies) and says what is new since the fetch before. With a model it summarises, and any reference
outside the fetched addresses is dropped; without one each new entry becomes a recommendation by rule, ranked by what
the project is made of. Its mode says which: ``fetched_model``, ``fetched_rules`` or ``not_measured`` (no source could
be read). Nothing is canned: "nothing new since <date>" is a real answer. A person promotes a recommendation to a
signed change card; nothing is applied automatically. A run on ``_factory`` that finds a new release of what Rihmasto
runs on (Gnomon) recommends checking Rihmasto's own pin.

Confidential projects strictly block external research so private code/context never leaves the host.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from typing import Any

from kernel import ide, mycelium
from kernel.canon import DecisionRefused
from kernel.learn import FACTORY_PID
from kernel.people import is_person

FILE = "research_reports.json"
MAX_REPORTS = 25

TOPICS: dict[str, dict[str, str]] = {
    "models_fit": {
        "label": "Best models per role",
        "prompt": "Evaluate which AI models fit each Rihmasto role (Analyst, Builder, Verifier, Ask Rihma) "
                  "balancing quality, latency, tool-calling reliability, and cost.",
    },
    "evals_check": {
        "label": "Validate evals & rubrics",
        "prompt": "Sanity-check our evaluation suites, test coverage, and acceptance rubrics against current "
                  "agentic evaluation best practices (context drift, hallucination, security, regression).",
    },
    "integrations_radar": {
        "label": "Review IDE, MCP & channel integrations",
        "prompt": "Review our IDE/CLI integrations (Claude Code, Cursor, Codex, Antigravity agy), MCP server, "
                  "CI/CD connectors, and Telegram/WhatsApp/Signal HITL flows for gaps or newer standards.",
    },
    "architecture_sanity": {
        "label": "Architecture, security & compliance sanity-check",
        "prompt": "Sanity-check this project's architecture, data handling, secret hygiene, and deployment "
                  "readiness against current industry best practices.",
    },
    "custom": {
        "label": "Custom sanity-check",
        "prompt": "Sanity-check the user's question against current engineering and agentic best practices.",
    },
}


def list_reports(project: Any) -> list[dict[str, Any]]:
    rows = project.read(FILE, [])
    return rows if isinstance(rows, list) else []


def _baseline_context(factory: Any, project: Any) -> dict[str, Any]:
    try:
        ctx = ide.context(project)
    except (OSError, ValueError, RuntimeError):
        ctx = {}
    pipes = mycelium.ci_pipelines(project)
    return {
        "project": project.pid,
        "title": project.meta.get("title") or project.pid,
        "profile": project.meta.get("profile") or "unknown",
        "maturity": project.meta.get("maturity") or "unknown",
        "ci_providers": [p["provider"] for p in pipes.get("detected") or []],
        "ai_skills": len(ctx.get("skills") or []),
        "ai_mcp": len(ctx.get("mcp") or []),
    }


def _interests(snap: dict[str, Any]) -> set[str]:
    """What the project is made of, as words a source's entry may name (by rule): its CI, MCP, models, dependencies."""
    words = {"security", "vulnerab", "cve", "injection", "breaking", "deprecat"}
    if snap.get("ci_providers"):
        words |= {"ci", "pipeline", "workflow", "actions"}
    if snap.get("ai_mcp"):
        words |= {"mcp", "tool", "server"}
    if snap.get("ai_skills"):
        words |= {"agent", "skill", "model"}
    return words


def _priority(text: str, interests: set[str]) -> str:
    low = text.lower()
    hits = {w for w in interests if re.search(rf"\b{re.escape(w)}", low)}
    return "high" if hits & {"security", "vulnerab", "cve", "injection", "breaking"} else "medium" if hits else "low"


OWN = ("Rihmasto runs on it: check the version Rihmasto pins against this release, and promote it to a change card "
       "to upgrade. Nothing is applied automatically.")


def _rec(r: dict[str, Any], e: dict[str, Any], src: dict[str, Any], snap: dict[str, Any], interests: set[str],
         own: bool) -> dict[str, Any]:
    """One new entry of a source as a recommendation with its address; on Rihmasto itself, what it runs on first."""
    area = ", ".join(src.get("areas") or []) or "what it covers"
    when = f" ({e['date'][:10]})" if e.get("date") else ""
    mine = own and bool(src.get("own"))
    return {"title": f"{r['label']} published {e['title'] or 'a change'}{when}"[:200],
            "detail": OWN if mine else f"Check {area} in {snap['title']} against it.", "source": r["id"],
            "link": e.get("link") or r["url"],
            "priority": "high" if mine else _priority(f"{e['title']} {area}", interests)}


def _rules(project: Any, snap: dict[str, Any], reads: list[dict[str, Any]],
           sources: dict[str, dict[str, Any]]) -> tuple[str, list[dict[str, Any]], str]:
    """Each new entry of a source that changed becomes a recommendation with its address, by rule."""
    read = [r for r in reads if r["state"] != "failed"]
    if not read:
        why = "; ".join(f"{r['label']}: {r['said']}" for r in reads) or "no source is on for this topic"
        return f"Not measured: no source could be read ({why}).", [], "not_measured"
    interests = _interests(snap)
    own = project.pid == FACTORY_PID
    recs = [_rec(r, e, sources.get(r["id"]) or {}, snap, interests, own) for r in read for e in r["new"][:3]]
    order = {"high": 0, "medium": 1, "low": 2}
    recs.sort(key=lambda x: order[x["priority"]])
    if not recs:
        since = min((r.get("last_read") or r["at"] for r in read), default="")
        return f"Nothing new since {since[:10]} in {len(read)} source(s) read.", [], "fetched_rules"
    said = f"{len(recs)} new item(s) in {len({x['source'] for x in recs})} source(s), by rule."
    return said, recs[:8], "fetched_rules"


def _gather(factory: Any, project: Any, key: str) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """Read every source on for the topic, and OSV for the project's declared dependencies."""
    from kernel import research_sources as rs

    pairs: list[tuple[dict[str, Any], bytes | None]] = [(s, None) for s in rs.for_topic(factory, key)]
    osv = rs.osv_source(project) if project.pid != FACTORY_PID else None
    if osv and key in ("architecture_sanity", "custom"):
        pairs.append(osv)
    reads = [rs.read(factory, s, data) for s, data in pairs]
    return reads, {s["id"]: s for s, _ in pairs}


def _fetched_refs(reads: list[dict[str, Any]]) -> set[str]:
    return {r["url"] for r in reads if r["state"] != "failed"} | {e["link"] for r in reads for e in r["new"]
                                                                  if e.get("link")}


def _try_model(model_fn: Callable[[str], str] | None, topic: str, query: str, snap: dict[str, Any],
               reads: list[dict[str, Any]]) -> dict[str, Any] | None:
    if model_fn is None or not any(r["state"] != "failed" for r in reads):
        return None
    fetched = [{"source": r["label"], "url": r["url"], "new": r["new"][:6]} for r in reads if r["state"] != "failed"]
    prompt = (
        f"You are Rihmasto's external research analyst. Topic: {TOPICS[topic]['label']}.\n"
        f"Question: {query or TOPICS[topic]['prompt']}\n"
        f"Project snapshot: {json.dumps(snap)}\n"
        f"What the sources published that is new since they were last read: {json.dumps(fetched)[:6000]}\n"
        "Use only these sources. Respond in JSON with keys: summary (str), recommendations (list of {title, detail, "
        "priority, link}), references (list of URLs, each one of the addresses above)."
    )
    try:
        raw = model_fn(prompt)
    except (OSError, ValueError, RuntimeError):
        return None
    m = re.search(r"\{.*\}", str(raw or ""), re.S)
    try:
        parsed = json.loads(m.group(0)) if m else None
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, dict) and parsed.get("summary") else None


def _from_model(out: dict[str, Any], allowed: set[str]) -> tuple[str, list[dict[str, Any]], list[str], int]:
    """The model's answer kept within the fetched addresses: references and recommendations citing others dropped."""
    refs, outside = _within([str(u) for u in (out.get("references") or [])], allowed)
    rows = [r for r in (out.get("recommendations") or []) if isinstance(r, dict)][:8]
    kept = [r for r in rows if not r.get("link") or str(r["link"]) in allowed]
    recs = [{k: str(r.get(k) or "")[:600] for k in ("title", "detail", "priority", "link")} for r in kept]
    return str(out.get("summary") or "")[:600], recs, refs[:8], outside + len(rows) - len(kept)


def _within(given: list[str], allowed: set[str]) -> tuple[list[str], int]:
    """The references among the fetched addresses, and how many were not."""
    kept = [u for u in given if u in allowed]
    return kept, len(given) - len(kept)


def run(factory: Any, project: Any, *, topic: str, query: str = "", person: str, persona: str,
        model_fn: Callable[[str], str] | None = None, via: str | None = None) -> dict[str, Any]:
    """Fetch the topic's sources, say what is new, and keep the report (refused on confidential projects)."""
    if not is_person(person):
        raise DecisionRefused(f"{person!r} is not a person: research runs are signed by a named person")
    if project.meta.get("confidential"):
        raise ValueError("Confidential project: external research is disabled so private context stays strictly local")
    key = topic if topic in TOPICS else "custom"
    snap = _baseline_context(factory, project)
    q = str(query or "").strip()[:1200] or TOPICS[key]["prompt"]
    reads, sources = _gather(factory, project, key)
    summary, recs, mode = _rules(project, snap, reads, sources)
    allowed = _fetched_refs(reads)
    refs, dropped = sorted({r["link"] for r in recs} | {r["url"] for r in reads if r["state"] != "failed"}), 0
    ai_out = _try_model(model_fn, key, q, snap, reads)
    if ai_out:
        summary, recs, model_refs, dropped = _from_model(ai_out, allowed)
        refs, mode = model_refs or refs, "fetched_model"
    existing = list_reports(project)
    rid = f"RES-{len(existing) + 1:04d}"
    report = {
        "id": rid, "at": factory.clock.stamp(), "topic": key, "topic_label": TOPICS[key]["label"],
        "query": q, "asked_by": {"person": person, "persona": persona}, "mode": mode, "via": via,
        "summary": summary, "recommendations": recs, "references": refs, "snapshot": snap, "dropped": dropped,
        "sources": [{k: r.get(k) for k in ("id", "label", "url", "at", "state", "said")} for r in reads],
    }
    kept = (existing + [report])[-MAX_REPORTS:]
    project.write(FILE, kept)
    project.log("research_ran", {"report": rid, "topic": key, "mode": mode, "person": person, "persona": persona,
                                 "sources": len(reads), "failed": sum(r["state"] == "failed" for r in reads),
                                 "via": via})
    return report


def promote(project: Any, report_id: str, rec_index: int, *, person: str, persona: str) -> dict[str, Any]:
    """Promote one research recommendation into a formal signed change proposal for human decision."""
    from kernel.change import submit, triage

    if not is_person(person):
        raise DecisionRefused(f"{person!r} is not a person")
    found = next((r for r in list_reports(project) if r.get("id") == report_id), None)
    if not found:
        raise KeyError(f"no research report {report_id}")
    recs = found.get("recommendations") or []
    if rec_index < 0 or rec_index >= len(recs):
        raise IndexError("recommendation index out of range")
    rec = recs[rec_index]
    text = (f"[Research {report_id} · {found.get('topic_label')}] {rec.get('title')}\n\n"
            f"{rec.get('detail') or ''}\n\nReferences: {', '.join(found.get('references') or [])}")
    card = submit(project, persona=persona, person=person, text=text[:4000])
    triage(project, card["id"], model=None)
    return {"card": card["id"], "report": report_id, "title": rec.get("title")}


__all__ = ["TOPICS", "list_reports", "promote", "run"]
