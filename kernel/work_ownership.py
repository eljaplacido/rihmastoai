"""Who owns what, which decisions are logged and which contracts a project keeps, read by rule (FR-STA1-AC-20).

Called from kernel/work_signals.py for one folder (or Rihmasto's mirror of it); nothing is written anywhere and a
file that cannot be read gives nothing, never a guess.

- ``owners``: the CODEOWNERS rules as ``{pattern, owners}`` (the first 50), with ``generated`` and its source when
  the file's header says it is generated from a registry; OWNERS, OWNERS.md, MAINTAINERS(.md) and .github/OWNERS;
  an owner file (OWNER, .owner, owner.json, owner.md); the reviewers and owners a contracts registry names
  (TOML, JSON, or YAML read line by line); and per-person team folders (docs/team/<person>/);
- ``decisions``: decision ids (``D-0012``, ``ADR-7``) in a decisions log, and ADR files by their name
  (``NNNN-title.md`` under adr/, adrs/, decisions/, decision-records/ or architecture/decisions/, a template left
  out) even when they carry no id, with the newest three titles; dated hand-over notes;
- ``contracts``: ``[{path, kind}]``, the kinds being registry, contract, schema, fixture, binding, known-gaps,
  snapshot, openapi, asyncapi, pact and proto; and ``verify``: a contract verify script, with whether the coding
  agent's Stop hook (.claude/settings.json) runs it.
"""

from __future__ import annotations

import json
import re
import tomllib
from pathlib import PurePosixPath
from typing import Any

from kernel.work_structures import MAX_FILES_READ, Source, _line_of, _text

DECISION = re.compile(r"\b(D-(?:[A-Z]{1,6}-)?\d{2,4}|ADR-\d{1,4})\b")
HANDOVER = re.compile(r"(^|/)hand(over|off)s?/|(^|/)hand[-_]?(over|off)[\w.-]*\.md$")
ADR_DIR = re.compile(r"(^|/)(adr|adrs|decisions|decision-records|architecture/decisions)/(\d{3,5})[-_]([\w.-]+)\.md$",
                     re.I)
CODEOWNERS = ("CODEOWNERS", ".github/CODEOWNERS", "docs/CODEOWNERS", ".gitlab/CODEOWNERS")
OWNER_LISTS = ("OWNERS", "OWNERS.md", "MAINTAINERS", "MAINTAINERS.md", ".github/OWNERS")
OWNER_FILES = ("OWNER", ".owner", "owner.json", "owner.md", "OWNER.md")
GENERATED = re.compile(r"#.*\b(?:generated|do not edit|auto-?generated)\b", re.I)
FROM = re.compile(r"\bfrom\s+([\w./-]+)", re.I)
REGISTRY = re.compile(r"(^|/)contracts?/(registry|index)\.(toml|ya?ml|json)$|(^|/)contract[-_]registry\.(toml|ya?ml|"
                      r"json|md)$", re.I)
KINDS = (("registry", REGISTRY), ("openapi", re.compile(r"(^|/)(openapi|swagger)[\w.-]*\.(ya?ml|json)$", re.I)),
         ("asyncapi", re.compile(r"(^|/)asyncapi[\w.-]*\.(ya?ml|json)$", re.I)),
         ("pact", re.compile(r"(^|/)pacts?/[\w.-]+\.json$", re.I)), ("proto", re.compile(r"\.proto$", re.I)),
         ("schema", re.compile(r"\.schema\.json$|(^|/)schemas?/[\w./-]+\.(json|ya?ml)$", re.I)),
         ("known-gaps", re.compile(r"(^|/)known[-_]gaps[\w.-]*\.(md|json|ya?ml)$", re.I)),
         ("snapshot", re.compile(r"(^|/)(__snapshots__|snapshots)/|\.snap$", re.I)),
         ("fixture", re.compile(r"(^|/)contracts?/[\w./-]*fixtures?/", re.I)),
         ("binding", re.compile(r"(^|/)contracts?/[\w./-]*bindings?[\w./-]*\.(json|ya?ml|toml|py|ts)$", re.I)),
         ("contract", re.compile(r"(^|/)(contracts\.md|contract\.json|contract-registry\.md)$|(^|/)contracts?/[\w.-]+\."
                                 r"(json|ya?ml|toml|md)$", re.I)))
VERIFY = re.compile(r"(^|/)(verify|check)[-_]?contracts?\w*\.(py|sh|js|ts|mjs)$|(^|/)contracts?/verify\w*\."
                    r"(py|sh|js|ts|mjs)$", re.I)
MAX_RULES = 50
PER_KIND = 10


# -- owners ----------------------------------------------------------------------------------------------------

def _codeowners(root: Source) -> dict[str, Any] | None:
    for rel in CODEOWNERS:
        text = _text(root, rel, 256 * 1024)
        if not text:
            continue
        lines = text.splitlines()
        rules = [(i, ln.split()) for i, ln in enumerate(lines, 1) if ln.strip() and not ln.lstrip().startswith("#")]
        owners = sorted({w for _, r in rules for w in r[1:] if "@" in w})
        gen = next((ln for ln in lines[:15] if GENERATED.search(ln)), None)
        src = FROM.search(gen) if gen else None
        return {"path": rel, "rules": len(rules), "owners": owners[:30],
                "patterns": [{"pattern": r[0], "owners": r[1:][:8], "line": i} for i, r in rules[:MAX_RULES]],
                "generated": gen is not None, "generated_from": src.group(1).rstrip(".:,") if src else None}
    return None


def _names(text: str) -> list[str]:
    """The people an owners list names: @handles, emails, and "- Name" lines."""
    got = re.findall(r"@[\w.-]+|[\w.+-]+@[\w-]+\.[\w.]+", text)
    got += [m.strip() for m in re.findall(r"^\s*[-*]\s+([A-Z][\w'-]+(?: [A-Z][\w'-]+){0,3})\s*(?:[<(,]|$)", text, re.M)]
    return sorted(set(got))[:30]


def _read_owner_file(root: Source, rel: str) -> list[str]:
    text = _text(root, rel, 64 * 1024)
    if rel.endswith(".json"):
        try:
            doc = json.loads(text or "null")
        except ValueError:
            return []
        vals = doc.values() if isinstance(doc, dict) else (doc if isinstance(doc, list) else [])
        return [str(v) for v in vals if isinstance(v, str)]
    return _names(text) or [ln.strip() for ln in text.splitlines()[:5] if ln.strip() and not ln.startswith("#")][:3]


def _owner_lists(root: Source, files: list[str]) -> list[dict[str, Any]]:
    out = []
    for rel in OWNER_LISTS + OWNER_FILES:
        if rel not in files:
            continue
        names = _read_owner_file(root, rel)
        if names:
            out.append({"path": rel, "owners": names[:30], "kind": "owner file" if rel in OWNER_FILES else "list"})
    return out


def _yaml_block(lines: list[str], start: int, key_indent: int, is_item: bool) -> list[str]:
    """Read indented ``- item`` lines directly under a YAML key, stopping at the next sibling key."""
    items: list[str] = []
    min_indent = key_indent + 1 if is_item else key_indent
    for nx in lines[start:start + 50]:
        s = nx.strip()
        if not s or s.startswith("#"):
            continue
        indent = len(nx) - len(nx.lstrip(" "))
        hit = re.match(r"^\s*-\s+(.+)$", nx)
        if not hit or indent < min_indent:
            break
        val = hit.group(1).strip(" '\"")
        if val:
            items.append(val)
    return items


def _yaml_lists(text: str, keys: tuple[str, ...]) -> list[str]:
    """``key: [a, b]`` and ``key:`` followed by ``- a`` lines: a small, safe reader for the owners in YAML."""
    out: list[str] = []
    lines = text.splitlines()
    for i, ln in enumerate(lines):
        m = re.match(rf"^(\s*)(-?\s*)({'|'.join(keys)})\s*:\s*(.*)$", ln)
        if not m:
            continue
        inline = re.sub(r"\s+#.*$", "", m.group(4)).strip()
        if inline.startswith("["):
            out += [w.strip(" '\"") for w in inline.strip("[]").split(",") if w.strip(" '\"")]
        elif inline and not inline.startswith("#"):
            out.append(inline.strip(" '\""))
        else:
            out += _yaml_block(lines, i + 1, len(m.group(1)), m.group(2).startswith("-"))
    return out


def _walk(doc: Any, keys: tuple[str, ...], out: list[str], depth: int = 0) -> None:
    if depth > 6:
        return
    if isinstance(doc, dict):
        for k, v in doc.items():
            if str(k).lower() in keys:
                out += [str(x) for x in (v if isinstance(v, list) else [v]) if isinstance(x, (str, int))]
            else:
                _walk(v, keys, out, depth + 1)
    elif isinstance(doc, list):
        for v in doc[:500]:
            _walk(v, keys, out, depth + 1)


def _registry_owners(root: Source, files: list[str]) -> list[dict[str, Any]]:
    keys = ("reviewers", "owners", "owner", "reviewer", "maintainers")
    out = []
    for rel in [f for f in files if REGISTRY.search(f)][:6]:
        text = _text(root, rel, 512 * 1024)
        names: list[str] = []
        try:
            if rel.endswith(".toml"):
                _walk(tomllib.loads(text), keys, names)
            elif rel.endswith(".json"):
                _walk(json.loads(text), keys, names)
            else:
                names = _yaml_lists(text, keys)
        except (ValueError, tomllib.TOMLDecodeError):
            continue
        if names:
            out.append({"path": rel, "owners": sorted(set(names))[:30]})
    return out


def owners(root: Source, files: list[str]) -> dict[str, Any]:
    """CODEOWNERS with its rules, owner lists and files, a registry's reviewers, and team folders."""
    team = sorted({f.split("/")[2] for f in files if f.lower().startswith("docs/team/") and f.count("/") >= 3})
    return {"codeowners": _codeowners(root), "owner_files": _owner_lists(root, files),
            "registry": _registry_owners(root, files), "team_folders": team[:30]}


# -- decisions -------------------------------------------------------------------------------------------------

def _adr_title(root: Source, rel: str, slug: str) -> str:
    head = next((ln.lstrip("# ").strip() for ln in _text(root, rel, 4096).splitlines() if ln.startswith("#")), "")
    return (head or slug.replace("-", " ").replace("_", " "))[:160]


def _decision_logs(root: Source, files: list[str]) -> tuple[list[str], set[str], dict[str, Any] | None]:
    logs = [f for f in files if re.search(r"(^|/)(decisions?|adr|adrs|decision-records)(/|\.md$|-log\.md$)", f.lower())
            or PurePosixPath(f).name.lower() in ("decisions.md", "decision-log.md", "decision_log.md")]
    ids: set[str] = set()
    first: dict[str, Any] | None = None
    for rel in logs[:MAX_FILES_READ]:
        text = _text(root, rel, 256 * 1024)
        got = DECISION.findall(text)
        ids.update(got)
        if got and first is None:
            first = {"path": rel, "line": _line_of(text, got[0])}
    return logs, ids, first


def decisions(root: Source, files: list[str]) -> dict[str, Any]:
    """Decision ids in its logs, ADR files by name (with the newest three titles), and its hand-over notes."""
    logs, ids, first = _decision_logs(root, files)
    adrs = sorted((m.group(3), f, m.group(4)) for f in files if (m := ADR_DIR.search(f))
                  and "template" not in f.lower())
    newest = [{"path": f, "number": num, "title": _adr_title(root, f, slug)} for num, f, slug in adrs[::-1][:3]]
    handovers = sorted((f for f in files if HANDOVER.search(f.lower()) and f.lower().endswith(".md")
                        and "template" not in f.lower()), reverse=True)
    return {"ids": len(ids), "files": logs[:20], "first": first or ({"path": adrs[0][1], "line": 1} if adrs else None),
            "adr_files": len(adrs), "adrs": newest, "handovers": handovers[:10], "handover_count": len(handovers)}


# -- contracts -------------------------------------------------------------------------------------------------

def _kind(rel: str) -> str | None:
    if re.search(r"(^|/)(node_modules|vendor|\.venv|venv|dist|build)/", rel):
        return None
    return next((k for k, rule in KINDS if rule.search(rel)), None)


def _stop_runs(root: Source, script: str) -> bool:
    try:
        doc = json.loads(_text(root, ".claude/settings.json", 256 * 1024) or "null")
    except ValueError:
        return False
    hooks = (doc or {}).get("hooks") if isinstance(doc, dict) else None
    stop = json.dumps((hooks or {}).get("Stop") or []) if isinstance(hooks, dict) else ""
    return PurePosixPath(script).name in stop


def contracts(root: Source, files: list[str]) -> list[dict[str, Any]]:
    """``[{path, kind}]`` (at most ``PER_KIND`` of a kind), and the verify gate as ``{path, kind: "verify",
    stop_hook}`` when there is one."""
    seen: dict[str, int] = {}
    found = []
    for f in files:
        k = _kind(f)
        if k and seen.get(k, 0) < PER_KIND:
            seen[k] = seen.get(k, 0) + 1
            found.append({"path": f, "kind": k})
    script = next((f for f in files if VERIFY.search(f)), None)
    return found + ([{"path": script, "kind": "verify", "stop_hook": _stop_runs(root, script)}] if script else [])


__all__ = ["contracts", "decisions", "owners"]
