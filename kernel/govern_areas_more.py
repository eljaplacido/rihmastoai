"""Audit or enforce, for seven more areas of the cockpit (M-065, FR-GVA1).

kernel/govern.py's areas answered now against should for assessment, IT checks, Gnomon safety, enforcement, delivery,
the ledger, the catalogue and people in the loop. Health, Data, the Square, Insights, the Knowledge graph, the Board and
the agents' rules each already had a now-vs-should scorecard (kernel/scorecard.py AREAS) but no mode, no panel and no
enforce path. This module gives them the governance wiring, in the same shape:

- ``AREAS``: each area's title, the view it is shown on, the enforcement family its findings belong to, the personas
  who look first, and its question;
- ``READERS``: each reads its scorecard provider into governance items (``items_from_scorecard``): the cell's state
  as it is (not measured stays not measured and never counts as failing; not applicable is dropped), its label, why,
  evidence link and fix carried over;
- ``STAMPS``: the records each read rests on, so a kept read is read again when they change;
- ``AREA_WORDS``: the words, in English and Finnish, that name each area in Ask Rihma ("enforce health on <project>",
  "only audit the board": kernel/govern_chat.py proposes set_govern_mode).

kernel/govern.py folds these in (a few lines), so ``govern.findings`` brings an enforced area's failing items to
kernel/enforcement_guard.py at the environment crossing, where its family's level notes, reviews or holds them, and the
mode is said with its scope (the project's own, the platform's, or the default audit).
"""

from __future__ import annotations

import importlib
from collections.abc import Callable
from typing import Any

FILE = "governance.json"
AREAS: dict[str, dict[str, Any]] = {
    "health": {"title": "Health", "view": "checks", "family": "quality", "provider": "kernel.scorecard_checks",
               "personas": ("developer", "operations", "it"),
               "question": "Are the checks it needs turned on, run and passing?"},
    "data": {"title": "Data and context", "view": "context", "family": "governance",
             "provider": "kernel.data_scorecard", "personas": ("it", "ai_architect", "developer"),
             "question": "Is what agents read about it fresh, whole and in the right place?"},
    "square": {"title": "Where users are heard", "view": "square", "route": "#/square?project={pid}",
               "family": "quality", "provider": "kernel.signal_scorecard",
               "personas": ("product_owner", "business_owner"),
               "question": "Is every place its users talk heard, and is what they say acted on?"},
    "insights": {"title": "Runs and play-tests", "view": "insights", "family": "governance",
                 "provider": "kernel.insights_scorecard", "personas": ("ai_architect", "developer", "product_owner"),
                 "question": "Does what should run on it run, and is it play-tested?"},
    "graph": {"title": "Knowledge", "view": "graph", "family": "governance", "provider": "kernel.graph_score",
              "personas": ("ai_architect", "developer"),
              "question": "Is its knowledge captured: requirements, decisions and their links?"},
    "board": {"title": "Board and status", "view": "board", "family": "governance", "provider": "kernel.status_area",
              "personas": ("product_owner", "developer", "business_owner"),
              "question": "Does its board show the work as it really is, with nothing stuck or missing?"},
    "agent_rules": {"title": "Agents' rules", "view": "aitools", "family": "governance",
                    "provider": "kernel.agent_rules_score", "personas": ("ai_architect", "developer", "it"),
                    "question": "Do its coding agents read the rules they should, and are the rules current?"},
}
STAMPS: dict[str, tuple[str, ...]] = {
    "health": ("ledger.jsonl", FILE, "checks.json", "checks/results.json"),
    "data": ("ledger.jsonl", FILE, "context.json"),
    "square": ("ledger.jsonl", FILE, "signals.json", "../_factory/signals.json"),
    "insights": ("ledger.jsonl", FILE, "automations.json"),
    "graph": ("ledger.jsonl", FILE, "canon.json"),
    "board": ("ledger.jsonl", FILE, "scan/latest.json"),
    "agent_rules": ("ledger.jsonl", FILE, "agent_rules.json"),
}
AREA_WORDS: dict[str, str] = {
    "health": r"health|checks?|terveys|tarkistu\w*",
    "data": r"data( and context)?|context|tiedot|konteksti",
    "square": r"(the )?square|signals?|users? (are )?heard|tori|signaal\w*",
    "insights": r"insights?|play-?tests?|oivallu\w*",
    "graph": r"(knowledge )?graph|knowledge|tietoverkko|tietograaf\w*",
    "board": r"(the )?board|status board|taulu",
    "agent_rules": r"agents?'? rules|agent rules|agentti\w* sään\w*",
}


def items_from_scorecard(provider_module: str, factory: Any, project: Any) -> list[dict[str, Any]]:
    """The provider's cells on the project as governance items: its state kept (not measured is never failing), its
    label, why, evidence and fix carried over; a column that does not apply is left out."""
    from kernel import govern
    from kernel.scorecard import STATES, Cell

    provider = importlib.import_module(provider_module).PROVIDER
    columns = list(provider.columns(project))
    cells = dict(provider.cells(project)) if columns else {}
    out = []
    for col in columns:
        cell = cells.get(col.key) or Cell("not_measured", why=f"{col.label}: nothing says how this project stands")
        if cell.state == "na":
            continue
        now = cell.label or STATES[cell.state]["word"]
        if cell.count is not None and str(cell.count) not in now:
            now = f"{now} ({cell.count})"
        title = project.meta.get("title") or project.pid
        out.append(govern.item(col.key, col.label, cell.state, now, col.why or "as it should be",
                               why=cell.why or now, href=cell.evidence_href, fix=cell.fix, count=cell.count,
                               ask=f"How does {col.label.lower()} stand on {title}?"))
    return out


def _reader(area: str) -> Callable[[Any, Any], list[dict[str, Any]]]:
    def read(factory: Any, project: Any) -> list[dict[str, Any]]:
        return items_from_scorecard(AREAS[area]["provider"], factory, project)
    read.__name__ = f"read_{area}"
    return read


READERS: dict[str, Callable[[Any, Any], list[dict[str, Any]]]] = {a: _reader(a) for a in AREAS}


def public() -> dict[str, dict[str, Any]]:
    """The areas as kernel/govern.py keeps them (without the provider's module name)."""
    return {k: {f: v for f, v in m.items() if f != "provider"} for k, m in AREAS.items()}


__all__ = ["AREAS", "AREA_WORDS", "READERS", "STAMPS", "items_from_scorecard", "public"]
