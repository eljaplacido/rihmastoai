"""Ask Rihma, by rule, who owns what, which decisions a project logs and which contracts it keeps (FR-STA1-AC-20).

Answered from the latest scan (kernel/work_ownership.py's readers), each with a next step and the file and line:

- owners: "who owns src/api?" names the CODEOWNERS rule that covers the path (the last matching rule wins, as git
  hosts read it) with its file and line; "who owns it?" lists the owners per folder, the owner files, a registry's
  reviewers and the items' own owners, and says when CODEOWNERS is generated from a registry;
- decisions: "which decisions are logged?", "any ADRs?", "latest hand-over notes?" (never "who decided", nor
  Rihmasto's own decisions waiting);
- contracts: "which contracts does it keep?", "is there a contract verify gate?" (never Rihmasto's own spec).

Never scanned proposes the scan (``scan_project``); nothing found says how to add it, with the starter's path.
"""

from __future__ import annotations

import fnmatch
import re
from typing import Any

OWNERS = re.compile(r"\bwho owns\b|\bcode ?owners\b|\bwho (?:is|are) (?:the |its )?owners?\b|\b(?:its|the project'?s?|"
                    r"the repo\w*'?s?|the code'?s?) owners?\b", re.I)
PATH = re.compile(r"\bwho owns\s+(?:the\s+)?([\w./*-]*[/.][\w./*-]*|[\w-]+/?)\s*(?:folder|directory|file)?\s*\??$",
                  re.I)
DECISIONS = re.compile(r"\b(?:which|what|any|list)\b[^?.!]{0,20}\b(?:decisions?|adrs?)\b[^?.!]{0,20}\b(?:logged|log|"
                       r"recorded|kept|written)\b|\bany adrs?\b|\barchitecture decision records?\b|\bdecisions? log\b|"
                       r"\b(?:latest|last|newest|any) hand-?(?:over|off) notes?\b", re.I)
CONTRACTS = re.compile(r"\b(?:which|what|any)\b[^?.!]{0,20}\bcontracts? (?:does|do|it|the project|files?|are)\b|"
                       r"\bcontract verify gate\b|\bverify gate\b[^?.!]{0,20}\bcontracts?\b|\b(?:api|openapi) "
                       r"(?:schemas?|contracts?)\b|\bcontracts? (?:it|the project) keeps\b", re.I)


def _scan(factory: Any, project: Any, persona: str, what: str) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """(the latest scan, None) or (None, the never-scanned answer proposing the scan)."""
    from kernel import project_scan
    from kernel.status_chat import _out, _title, scan_proposal

    doc = project_scan.latest(project)
    if doc is not None:
        return doc, None
    return None, _out(f"{_title(project)} was never scanned, so its {what} are not read. Scan it: I read its folders "
                      "where they are, nothing is written there.", f"#/p/{project.pid}/overview", "project_scan",
                      [scan_proposal(factory, project, persona)])


def _covers(pattern: str, path: str) -> bool:
    pat, p = pattern.strip(), path.strip().lstrip("./")
    anchored = pat.startswith("/")
    pat = pat.lstrip("/")
    if pat in ("*", "**"):
        return True
    if pat.endswith("/"):
        return p.startswith(pat) or p.rstrip("/") + "/" == pat or (not anchored and f"/{pat}" in f"/{p}/")
    if fnmatch.fnmatch(p, pat) or fnmatch.fnmatch(p, pat + "/*") or p.startswith(pat.rstrip("*") + "/"):
        return True
    return not anchored and "/" not in pat and any(fnmatch.fnmatch(part, pat) for part in p.split("/"))


def _for_path(st: dict[str, Any], path: str) -> list[str]:
    out = []
    for o in st.get("owners") or []:
        co = o.get("codeowners") or {}
        hit = next((r for r in reversed(co.get("patterns") or []) if _covers(r["pattern"], path)), None)
        if hit:
            out.append(f"{', '.join(hit['owners']) or 'nobody (the rule names no owner)'}: the rule `{hit['pattern']}` "
                       f"in {o['root']}:{co['path']}:{hit.get('line') or 1}"
                       + (f" (generated from {co.get('generated_from') or 'a registry'}: change it there)"
                          if co.get("generated") else ""))
    return out


def _lines(st: dict[str, Any], doc: dict[str, Any]) -> list[str]:
    out = []
    for o in st.get("owners") or []:
        co = o.get("codeowners")
        if co:
            gen = f"; generated from {co.get('generated_from') or 'a registry'}" if co.get("generated") else ""
            out.append(f"- {o['root']}: CODEOWNERS {co['path']}, {co['rules']} rule(s): {', '.join(co['owners'][:8])}"
                       f"{gen}")
        out += [f"- {o['root']}: {f['path']} names {', '.join(f['owners'][:6])}" for f in o.get("owner_files") or []]
        out += [f"- {o['root']}: {r['path']} names reviewers {', '.join(r['owners'][:6])}" for r in o.get("registry")
                or []]
        if o.get("team_folders"):
            out.append(f"- {o['root']}: team folders for {', '.join(o['team_folders'][:8])}")
    items = sorted({str(c.get("owner")) for c in doc.get("cards") or [] if c.get("owner")})
    if items:
        out.append(f"- its items name owners: {', '.join(items[:10])}")
    return out


def owners(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any]:
    from kernel.status_chat import _out, _title

    doc, never = _scan(factory, project, persona, "owners")
    if doc is None:
        return never or {}
    st = doc.get("structure") or {}
    route = f"#/p/{project.pid}/overview"
    m = PATH.search(q)
    if m and m.group(1).lower() not in ("it", "this", "the project"):
        hits = _for_path(st, m.group(1))
        if hits:
            return _out(f"{m.group(1)} in {_title(project)} is owned by " + "; ".join(hits) + ". Next: ask them, or "
                        "open Owners on the Project status card.", route, "ps_owners")
    lines = _lines(st, doc)
    if not lines:
        return _out(f"No owner is recorded for {_title(project)}: the scan found no CODEOWNERS, OWNERS or MAINTAINERS "
                    "file, no registry reviewers and no owner on any item. Next: add .github/CODEOWNERS (the status "
                    "card's What is missing has a starter to copy), then scan again.", route, "ps_owners")
    return _out(f"{_title(project)}'s owners, as its own files name them:\n" + "\n".join(lines[:12])
                + "\nNext: ask \"who owns <path>?\" for the rule that covers a path.", route, "ps_owners")


def decisions(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any]:
    from kernel.status_chat import _out, _title

    doc, never = _scan(factory, project, persona, "decisions")
    if doc is None:
        return never or {}
    rows = (doc.get("structure") or {}).get("decisions") or []
    route = f"#/p/{project.pid}/overview"
    if not rows:
        return _out(f"{_title(project)} logs no decisions the scan found: no decision ids, no ADR files and no "
                    "hand-over notes. Next: keep decisions in docs/decisions.md (D-0001, ...) or docs/adr/0001-*.md; "
                    "What is missing has the starter.", route, "ps_decisions")
    lines = []
    for d in rows:
        first = d.get("first") or {}
        lines.append(f"- {d['root']}: {d.get('ids', 0)} decision id(s), {d.get('adr_files', 0)} ADR file(s), "
                     f"{d.get('handover_count', 0)} hand-over note(s)" + (f"; first at {first['path']}:"
                                                                          f"{first.get('line') or 1}" if first else ""))
        lines += [f"    ADR {a['number']}: {a['title']} ({a['path']})" for a in d.get("adrs") or []]
        lines += [f"    hand-over: {h}" for h in (d.get("handovers") or [])[:3]]
    return _out(f"{_title(project)}'s own decisions log:\n" + "\n".join(lines[:16])
                + "\nNext: open Decisions on the Project status card for each file.", route, "ps_decisions")


def contracts(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any]:
    from kernel.status_chat import _out, _title

    doc, never = _scan(factory, project, persona, "contracts")
    if doc is None:
        return never or {}
    rows = (doc.get("structure") or {}).get("contracts") or []
    route = f"#/p/{project.pid}/overview"
    if not rows:
        return _out(f"{_title(project)} keeps no contract the scan found (no registry, schema, OpenAPI, pact or "
                    "contract file). Next: keep the agreements between its parts in contracts/ (a registry and a "
                    "schema per contract), then scan again.", route, "ps_contracts")
    kinds: dict[str, list[str]] = {}
    for c in rows:
        kinds.setdefault(str(c.get("kind") or "contract"), []).append(f"{c['root']}:{c['path']}")
    gate = next((c for c in rows if c.get("kind") == "verify"), None)
    lines = [f"- {k}: {', '.join(v[:4])}" + (f" and {len(v) - 4} more" if len(v) > 4 else "")
             for k, v in kinds.items() if k != "verify"]
    lines.append(f"Verify gate: {gate['path']}" + (", run by the coding agent's Stop hook" if gate.get("stop_hook")
                                                   else ", not run by a Stop hook: add it to .claude/settings.json "
                                                        "hooks.Stop so every session ends checked")
                 if gate else "Verify gate: none found. Next: a script that checks every contract, run by a Stop hook.")
    return _out(f"{_title(project)}'s contracts, by kind:\n" + "\n".join(lines), route, "ps_contracts")


__all__ = ["CONTRACTS", "DECISIONS", "OWNERS", "contracts", "decisions", "owners"]
