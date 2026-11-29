"""Governed external research and sanity-check runs (opt-in, cited, human-decided).

Lets operators sanity-check architecture assumptions, validate eval suites & rubrics, evaluate
best models per role, and review IDE/MCP/channel integrations without silently mutating code or
settings. Findings are stored per project (or on ``_factory``) and any recommendation can be
promoted into a formal signed change proposal for human decision.

Confidential projects strictly block external research so private code/context never leaves the host.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from typing import Any

from kernel import ide, mycelium
from kernel.canon import DecisionRefused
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


def _baseline_recs(topic: str, snap: dict[str, Any]) -> tuple[str, list[dict[str, str]], list[str]]:
    if topic == "models_fit":
        recs = [
            {"title": "Separate fast-triage vs deep-reasoning models", "priority": "high",
             "detail": "Route Ask Rihma & triage to fast low-latency models while reserving frontier reasoning "
                       "models for Builder/Verifier reviews."},
            {"title": "Track cost-per-merged-change alongside tokens", "priority": "medium",
             "detail": "Pair Agent operations token spend with rework ratio so cheap models that loop 5x are caught."},
        ]
        refs = ["https://modelcontextprotocol.io/specification", "https://platform.openai.com/docs/models"]
        return f"Baseline model-routing sanity-check for {snap['title']}.", recs, refs
    if topic == "evals_check":
        recs = [
            {"title": "Add negative/adversarial eval cases for prompt & context drift", "priority": "high",
             "detail": "Include at least 3 regression prompts verifying agents respect contract boundaries and do not "
                       "silently answer open human decisions."},
            {"title": "Run 360° health + static red-team checks on every release", "priority": "medium",
             "detail": "Combine automated repo tests with secrets and dependency gates before cloud promotion."},
        ]
        refs = ["https://owasp.org/www-project-top-10-for-large-language-model-applications/"]
        return f"Baseline evals & rubric sanity-check for {snap['title']}.", recs, refs
    if topic == "integrations_radar":
        recs = [
            {"title": "Connect Antigravity CLI (agy) & IDE agents over stdio MCP", "priority": "high",
             "detail": "Use `agy mcp add rihma -- ...` so local sessions read open decisions and post progress."},
            {"title": "Enable 2-way Telegram/Signal review bundles with /o/ + /r/ links", "priority": "medium",
             "detail": "Pair read-only observer views with one-use signed answer links for cross-lens feedback."},
        ]
        refs = ["https://modelcontextprotocol.io/", "https://core.telegram.org/bots/api"]
        return f"Baseline integration sanity-check for {snap['title']}.", recs, refs
    recs = [
        {"title": "Verify secret hygiene, least-privilege deploy roads, and missing lenses", "priority": "high",
         "detail": "Ensure no raw credentials sit in config files and invite Data/Security/Legal lenses before "
                   "production promotion."},
        {"title": "Link external CI/CD pipelines to Rihmasto Health checks", "priority": "medium",
         "detail": f"Detected CI: {', '.join(snap['ci_providers']) or 'none yet'} — enable matching Health checks."},
    ]
    refs = ["https://slsa.dev/", "https://owasp.org/www-project-top-10-for-large-language-model-applications/"]
    return f"Baseline architecture & security sanity-check for {snap['title']}.", recs, refs


def _try_model(model_fn: Callable[[str], str] | None, topic: str, query: str,
               snap: dict[str, Any]) -> dict[str, Any] | None:
    if model_fn is None:
        return None
    prompt = (
        f"You are Rihmasto's External Research & Sanity-Check Analyst. Topic: {TOPICS[topic]['label']}.\n"
        f"Question: {query or TOPICS[topic]['prompt']}\n"
        f"Project snapshot: {json.dumps(snap)}\n"
        "Respond in JSON with keys: summary (str), recommendations (list of {title, detail, priority}), "
        "references (list of URLs or standards)."
    )
    try:
        raw = model_fn(prompt)
    except (OSError, ValueError, RuntimeError):
        return None
    m = re.search(r"\{.*\}", str(raw or ""), re.S)
    if not m:
        return None
    try:
        parsed = json.loads(m.group(0))
    except json.JSONDecodeError:
        return None
    if not isinstance(parsed, dict) or not parsed.get("summary"):
        return None
    return parsed


def run(factory: Any, project: Any, *, topic: str, query: str = "", person: str, persona: str,
        model_fn: Callable[[str], str] | None = None) -> dict[str, Any]:
    """Run a governed sanity-check report and persist it (refused on confidential projects)."""
    if not is_person(person):
        raise DecisionRefused(f"{person!r} is not a person: research runs are signed by a named person")
    if project.meta.get("confidential"):
        raise ValueError("Confidential project: external research is disabled so private context stays strictly local")
    key = topic if topic in TOPICS else "custom"
    snap = _baseline_context(factory, project)
    q = str(query or "").strip()[:1200] or TOPICS[key]["prompt"]
    ai_out = _try_model(model_fn, key, q, snap)
    if ai_out:
        summary = str(ai_out.get("summary") or "")[:600]
        recs = [r for r in (ai_out.get("recommendations") or []) if isinstance(r, dict)][:6]
        refs = [str(u) for u in (ai_out.get("references") or [])][:6]
        mode = "ai_model"
    else:
        summary, recs, refs = _baseline_recs(key, snap)
        mode = "rule_baseline"
    existing = list_reports(project)
    rid = f"RES-{len(existing) + 1:04d}"
    report = {
        "id": rid, "at": factory.clock.stamp(), "topic": key, "topic_label": TOPICS[key]["label"],
        "query": q, "asked_by": {"person": person, "persona": persona}, "mode": mode,
        "summary": summary, "recommendations": recs, "references": refs, "snapshot": snap,
    }
    kept = (existing + [report])[-MAX_REPORTS:]
    project.write(FILE, kept)
    project.log("research_ran", {"report": rid, "topic": key, "mode": mode, "person": person, "persona": persona})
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
