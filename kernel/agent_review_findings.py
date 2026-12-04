"""Reading an agent review's findings report (FR-ARV2): findings by rule, ranked, each evidence checked once.

``parse`` reads the report as it came, in memory: a JSON report (a fenced ```json block or the whole text,
``{"findings": [...]}`` or a list), else Markdown (a list item or heading carrying a severity tag, ``- [HIGH] …``,
``### Critical: …``, ``1. **High**: …``, ``- (P1) …``, or a heading followed by ``Severity: x``), else nothing:
``unstructured``. Findings are numbered F1… in report order, so a finding's id is stable for one report. A severity is
normalised to critical, high, medium, low or info; one the report does not state is "not stated", never guessed.

``verify`` checks each evidence once, when the report is filed, read-only and local, through repo_structure's ``_git``
(argument lists, no prompt, no hooks, timeouts): at the report's revision when it resolves, else the repository's own.
A file's existence is a lookup in one ``ls-tree`` listing of that commit, so no path an agent wrote is ever an argument
to git; a line is read as ``<sha>:<path>`` of a path found in that listing. A link is never opened, free text has
nothing to check, and a path outside the repository, too many checks or a spent time budget is "not measured" with
why, never "failed".

``proposed`` says what each finding would become in the change loop; a person may change it.
"""

from __future__ import annotations

import json
import re
import time
from typing import Any

from kernel.assess_repo import SEVERITIES

RANK = (*SEVERITIES, "not stated")
SYNONYMS = {"blocker": "critical", "severe": "critical", "p0": "critical", "major": "high", "p1": "high",
            "moderate": "medium", "p2": "medium", "minor": "low", "p3": "low", "nit": "info", "note": "info",
            "suggestion": "info", "informational": "info"}
KINDS = ("bug", "security", "performance", "reliability", "infra", "test", "docs", "design", "question", "other")
MAX_FINDINGS = 100
MAX_EVIDENCE = 8
MAX_CHECKS = 60
MAX_LINES = 20
MAX_BLOB = 512 * 1024
BUDGET_S = 10.0
CLOCK = time.monotonic
_TREES: dict[tuple[str, str], set[str]] = {}
_SEV_WORDS = "|".join(sorted({*SEVERITIES, *SYNONYMS}, key=len, reverse=True))
_SEV_COLON = "|".join(sorted({*SEVERITIES, *SYNONYMS} - {"note", "suggestion"}, key=len, reverse=True))
_TAG = re.compile(rf"^(?:\[(?P<a>{_SEV_WORDS})\]|\((?P<b>{_SEV_WORDS})\)|\*\*(?P<c>{_SEV_WORDS})\*\*:?|"
                  rf"(?P<d>{_SEV_COLON})\s*:)\s*(?P<title>.*)$", re.I)
_ITEM = re.compile(r"^\s*(?P<mark>#{1,6}\s+|[-*+]\s+|\d+[.)]\s+)(?P<rest>.+)$")
_FIELD = re.compile(r"^\s*(?:[-*+]\s+)?\**(?P<key>severity|evidence|suggested(?: change| fix)?|suggestion|"
                    r"(?:suggested )?fix|requirement|"
                    r"kind|category|summary|description)\**\s*:\**\s*(?P<value>.*)$", re.I)
_BULLET = re.compile(r"^[-*+]\s+")
_ONE_LINE = {"severity": "sev", "requirement": "req", "kind": "kind", "category": "kind"}
_REF = re.compile(r"(?<![\w/])([\w.@+-]+(?:/[\w.@+-]+)*\.\w+:\d+(?:-\d+)?)")
_REQ = re.compile(r"\b((?:FR|R|NFR)-[A-Z0-9]+(?:-[A-Z0-9]+)*)\b")
_HEX = re.compile(r"[0-9a-f]{7,40}\Z")
_PATH = re.compile(r"[\w./@+-]+\Z")
_EVIDENCE = re.compile(r"^`?(?P<ref>[^\s`]+)`?(?:\s.*)?$", re.S)
_FILEREF = re.compile(r"^(?P<path>.+?)(?::(?P<line>\d+)(?:-(?P<end>\d+))?)?$")
_REVISION = re.compile(r"^\s*(?:[-*]\s+)?\**(?:revision|commit)\**\s*:\s*`?(?P<rev>[0-9a-fA-F]{7,40})`?\s*$",
                       re.I | re.M)


def severity(word: Any) -> str:
    """A severity word normalised to RANK; "not stated" when it is not one, never guessed."""
    w = str(word or "").strip().strip("*[]()").lower()
    return w if w in SEVERITIES else SYNONYMS.get(w, "not stated")


def _kind(word: Any) -> str:
    w = str(word or "").strip().lower()
    return w if w in KINDS else ("other" if w else "")


def requirement(text: Any) -> str | None:
    """The requirement a finding names: FR-2, or FR-2 for a criterion such as FR-2-AC-3."""
    m = _REQ.search(str(text or "").upper())
    if not m:
        return None
    return re.sub(r"-AC-\d+$", "", m.group(1))


def _evidence_list(item: dict[str, Any]) -> list[str]:
    ev = item.get("evidence")
    out = [str(e) for e in ev] if isinstance(ev, list) else [str(ev)] if ev else []
    if item.get("file"):
        out.append(f"{item['file']}:{item['line']}" if item.get("line") else str(item["file"]))
    if item.get("location"):
        out.append(str(item["location"]))
    return [e.strip() for e in out if str(e).strip()][:MAX_EVIDENCE]


def _finding(n: int, *, title: Any, sev: Any = None, kind: Any = None, summary: Any = "",
             evidence: list[str] | None = None, req: Any = None, suggestion: Any = "",
             regression: Any = None) -> dict[str, Any]:
    reg = regression if isinstance(regression, dict) else None
    return {"id": f"F{n}", "title": " ".join(str(title).split()), "severity": severity(sev), "kind": _kind(kind),
            "summary": str(summary or "").strip(), "evidence": list(evidence or [])[:MAX_EVIDENCE],
            "requirement": requirement(req), "suggestion": str(suggestion or "").strip(),
            "regression": {k: str(reg.get(k) or "") for k in ("given", "when", "then")} if reg else None}


# -- JSON --------------------------------------------------------------------------------------------------------

def _json_of(text: str) -> Any:
    fenced = re.search(r"```json\s*\n(.*?)```", text, re.S | re.I)
    for raw in ([fenced.group(1)] if fenced else []) + [text.strip()]:
        try:
            return json.loads(raw)
        except (ValueError, TypeError, RecursionError):    # deep nesting is no JSON a report gives
            continue
    return None


def _from_json(data: Any) -> tuple[list[dict[str, Any]], str | None] | None:
    items = data.get("findings") if isinstance(data, dict) else data
    if not isinstance(items, list):
        return None
    rev = str(data.get("revision") or "") if isinstance(data, dict) else ""
    out = []
    for item in items:
        if not isinstance(item, dict) or not str(item.get("title") or "").strip():
            continue
        out.append(_finding(len(out) + 1, title=item["title"], sev=item.get("severity"), kind=item.get("kind"),
                            summary=item.get("summary") or item.get("description"), evidence=_evidence_list(item),
                            req=item.get("requirement"), suggestion=item.get("suggestion") or item.get("fix"),
                            regression=item.get("regression")))
    return out, rev or None


# -- Markdown ----------------------------------------------------------------------------------------------------

def _start(line: str, after: str) -> tuple[str, str] | None:
    """(severity, title) when the line starts a finding."""
    m = _ITEM.match(line)
    if not m or _FIELD.match(line):
        return None
    rest = m.group("rest").strip()
    tag = _TAG.match(rest)
    if tag:
        word = next(g for g in (tag.group("a"), tag.group("b"), tag.group("c"), tag.group("d")) if g)
        return word, tag.group("title").strip(" -:*")
    nxt = _FIELD.match(after)
    if m.group("mark").startswith("#") and nxt and nxt.group("key").lower() == "severity":
        return "", rest.strip("* ")
    return None


def _fill(f: dict[str, Any], lines: list[str]) -> None:
    """The lines under a finding fill its fields; path:line references in its body are its evidence."""
    key, body = "summary", []
    for line in lines:
        m = _FIELD.match(line)
        if m:
            key = m.group("key").lower().split()[0]
            line = m.group("value")
        value = line.strip()
        if not value:
            continue
        if key in _ONE_LINE:              # one line each; what follows is the finding's own words again
            f[_ONE_LINE[key]] = value
            key = "summary"
        elif key == "evidence":
            f["evidence"].append(_BULLET.sub("", value).strip())     # a bullet, never an option's dashes
        elif key in ("suggested", "suggestion", "fix"):
            f["suggestion"].append(value)
        else:
            body.append(_BULLET.sub("", value).strip())
    f["summary"] = " ".join(body)
    if not f["evidence"]:
        f["evidence"] = _REF.findall(f["summary"])


def _from_markdown(text: str) -> list[dict[str, Any]]:
    lines = text.splitlines()
    raw: list[dict[str, Any]] = []
    for i, line in enumerate(lines):
        started = _start(line, lines[i + 1] if i + 1 < len(lines) else "")
        if started:
            raw.append({"sev": started[0], "title": started[1], "evidence": [], "suggestion": [], "req": None,
                        "kind": None, "under": []})
        elif raw and line.lstrip().startswith("#"):
            raw[-1]["closed"] = True       # a heading that starts no finding ends the one before it
        elif raw and not raw[-1].get("closed"):
            raw[-1]["under"].append(line)
    for r in raw:
        _fill(r, r["under"])
    return [_finding(n, title=r["title"], sev=r["sev"], kind=r["kind"], summary=r["summary"],
                     evidence=r["evidence"], req=r["req"], suggestion=" ".join(r["suggestion"]))
            for n, r in enumerate(raw, 1) if r["title"]]


def parse(text: str) -> dict[str, Any]:
    """The report's findings by rule, in report order: ``{"findings", "unstructured", "more", "revision"}``."""
    text = str(text or "")
    data = _json_of(text)
    got = _from_json(data) if data is not None else None
    findings, rev = got if got and got[0] else (_from_markdown(text), None)
    if rev is None:
        m = _REVISION.search(text)
        rev = m.group("rev").lower() if m else None
    more = max(0, len(findings) - MAX_FINDINGS)
    return {"findings": findings[:MAX_FINDINGS], "unstructured": not findings, "more": more,
            "revision": rev.lower() if rev and _HEX.match(rev.lower()) else None}


def ranked(findings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Critical first, "not stated" last; findings of one severity keep the report's order."""
    return sorted(findings, key=lambda f: RANK.index(f.get("severity") if f.get("severity") in RANK else "not stated"))


def counts(findings: list[dict[str, Any]]) -> dict[str, int]:
    out = {s: 0 for s in RANK}
    for f in findings:
        out[f.get("severity") if f.get("severity") in RANK else "not stated"] += 1
    return {s: n for s, n in out.items() if n}


def headline(findings: list[dict[str, Any]]) -> str:
    if not findings:
        return "no findings could be read"
    n = len(findings)
    parts = ", ".join(f"{k} {s}" for s, k in counts(findings).items())
    return f"{n} finding{'s' if n != 1 else ''}: {parts}"


# -- the evidence, checked once ------------------------------------------------------------------------------------

def evidence_kind(e: str) -> dict[str, Any]:
    """What one evidence line is: a link, a file reference (path and line), or free text."""
    text = str(e or "").strip()
    if re.match(r"https?://", text, re.I):
        return {"kind": "link", "path": None, "line": None, "end": None}
    m = _EVIDENCE.match(text)
    ref = m.group("ref") if m else ""
    if ref and re.search(r"[/\\.:]", ref) and not re.fullmatch(r"[\d.:,-]+", ref):
        f = _FILEREF.match(ref)
        if f:
            return {"kind": "file", "path": f.group("path"), "line": int(f.group("line")) if f.group("line") else None,
                    "end": int(f.group("end")) if f.group("end") else None}
    return {"kind": "text", "path": None, "line": None, "end": None}


def path_ok(path: str) -> bool:
    """A path inside the repository: relative, no "..", no drive or ":", no leading "-" or "/", at most 300."""
    p = str(path or "")
    return (0 < len(p) <= 300 and bool(_PATH.match(p)) and not p.startswith(("-", "/"))
            and ".." not in p.split("/") and ":" not in p)


class _Check:
    """One filing's checks: the commit, its file listing (once), the time budget and the counts."""

    def __init__(self, repo: Any, sha: str | None, why: str) -> None:
        self.repo, self.sha, self.why = repo, sha, why
        self.until = CLOCK() + BUDGET_S
        self.lines = 0
        self.checked = 0
        self.names: set[str] | None = None

    def git(self, *args: str) -> bytes | None:
        """git when time is left (None when it ran out)."""
        from kernel.repo_structure import _git

        if CLOCK() >= self.until:
            return None
        return _git(self.repo, *args)

    def listing(self) -> set[str] | None:
        if self.names is None:
            key = (str(self.repo), str(self.sha))
            if key not in _TREES:
                raw = self.git("ls-tree", "-r", "--name-only", "-z", str(self.sha))
                if raw is None:
                    return None
                if len(_TREES) >= 16:
                    _TREES.pop(next(iter(_TREES)))
                _TREES[key] = {n for n in raw.decode("utf-8", "replace").split("\0") if n}
            self.names = _TREES[key]
        return self.names


def _nm(why: str) -> dict[str, str]:
    return {"verdict": "not measured", "why": why}


def _line(c: _Check, path: str, line: int) -> dict[str, str]:
    at = str(c.sha)[:12]
    if c.lines >= MAX_LINES:
        return {"verdict": "found", "why": f"found at {at}; its line was not checked (at most {MAX_LINES} per report)"}
    c.lines += 1
    size = c.git("cat-file", "-s", f"{c.sha}:{path}")
    if size is None:
        return _nm("not checked: the time for checks ran out")
    if not size.strip().isdigit():
        return _nm("not checked: git could not read the file")
    if int(size) > MAX_BLOB:
        return {"verdict": "found", "why": f"found at {at}; its line was not checked (too large to read)"}
    body = c.git("show", f"{c.sha}:{path}")
    if body is None:
        return _nm("not checked: the time for checks ran out")
    if not body and int(size) > 0:                  # git failed or timed out: never read as a short file
        return _nm("not checked: git could not read the file")
    total = body.count(b"\n") + (1 if body and not body.endswith(b"\n") else 0)
    if line > total:
        return {"verdict": "not found", "why": f"line {line} is past its {total} lines at {at}"}
    return {"verdict": "found", "why": f"found at {at}, line {line}"}


def _one(c: _Check, e: str) -> dict[str, Any]:
    kind = evidence_kind(e)
    if kind["kind"] == "link":
        return kind | _nm("a link: Rihmasto does not open links an agent gives")
    if kind["kind"] == "text":
        return kind | _nm("free text: nothing to check")
    if not path_ok(kind["path"]):
        return kind | _nm("not a path inside the repository")
    if c.sha is None:
        return kind | _nm(c.why)
    names = c.listing()
    if names is None:
        return kind | _nm("not checked: the time for checks ran out")
    if not names:
        return kind | _nm("git listed nothing at that commit")
    path = kind["path"].rstrip("/")
    if path not in names:
        folder = any(n.startswith(path + "/") for n in names)
        return kind | ({"verdict": "found", "why": f"a folder at {str(c.sha)[:12]}"} if folder else
                       {"verdict": "not found", "why": f"not at {str(c.sha)[:12]}"})
    return kind | (_line(c, path, kind["line"]) if kind["line"] else
                   {"verdict": "found", "why": f"found at {str(c.sha)[:12]}"})


def _commit(project: Any, revision: str | None) -> tuple[Any, str | None, str, str]:
    """(repository, the commit checked, why not, which) for one filing."""
    from kernel import runner_record
    from kernel.repo_structure import _git

    try:
        repo, rev = runner_record.repository(project)
    except Exception:  # noqa: BLE001 - a repository that cannot be found is not measured
        repo, rev = None, ""
    if repo is None:
        return None, None, "no copy of the repository on this machine", ""
    for which, want in (("report", revision if revision and _HEX.match(str(revision)) else None),
                        ("repository", rev or "HEAD")):
        if want:
            sha = _git(repo, "rev-parse", "--verify", "-q", f"{want}^{{commit}}").decode("utf-8", "replace").strip()
            if _HEX.match(sha):
                return repo, sha, "", which
    return repo, None, "git could not read the repository", ""


def verify(project: Any, findings: list[dict[str, Any]], revision: str | None = None) -> dict[str, Any]:
    """Each finding's evidence with its verdict, checked once now: ``{"findings", "checked_at", "which", "names"}``
    (``names``: the paths found in the listing, which stay readable when the report is masked)."""
    repo, sha, why, which = _commit(project, revision)
    c = _Check(repo, sha, why)
    out = []
    for f in findings:
        rows = []
        for e in f.get("evidence") or []:
            c.checked += 1
            row = {"text": str(e)} | (evidence_kind(e) | _nm(f"not checked: more than {MAX_CHECKS} evidence lines")
                                      if c.checked > MAX_CHECKS else _one(c, str(e)))
            rows.append(row)
        out.append(f | {"evidence": rows})
    tree = c.names or set()
    held = {r["path"].rstrip("/") for f in out for r in f["evidence"] if r.get("path") and path_ok(r["path"])}
    found = {p for p in held if p in tree or any(n.startswith(p + "/") for n in tree)}
    return {"findings": out, "checked_at": sha, "which": which, "names": sorted(found)}


def proposed(f: dict[str, Any], spec_live: set[str], contract_ids: set[str] | dict[str, Any]) -> dict[str, Any]:
    """What a finding becomes by rule: a defect on a live requirement it names, infra_change, question,
    change_request on a requirement it names, else new_requirement. A person may change both."""
    req = requirement(f.get("requirement"))
    live = bool(req) and (req in spec_live or req in contract_ids)
    kind = f.get("kind") or ""
    if live and kind in ("bug", "reliability", "security", ""):
        return {"class": "defect", "requirement": req, "why": f"a fault against {req}, a live requirement"}
    if kind == "infra":
        return {"class": "infra_change", "requirement": req if live else None,
                "why": "hosting, network or deployment: IT's road card"}
    if kind == "question":
        return {"class": "question", "requirement": req if live else None, "why": "the report asks a question"}
    if live:
        return {"class": "change_request", "requirement": req, "why": f"names {req}, and is not a fault"}
    from kernel.assess import CLASS_DEFAULT

    why = f"names {req}, which is not a live requirement" if req else "names no requirement"
    return {"class": CLASS_DEFAULT, "requirement": None, "why": why}


__all__ = ["KINDS", "MAX_CHECKS", "MAX_FINDINGS", "RANK", "SYNONYMS", "counts", "evidence_kind", "headline", "parse",
           "path_ok", "proposed", "ranked", "requirement", "severity", "verify"]
