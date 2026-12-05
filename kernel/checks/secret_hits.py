"""Every secret-scan hit judged, kept whole, and read the same way by Health, the Assessment and Insights (FR-HLT1).

The owner (FB-0016): Health listed failing secret scans without saying what they mean, whether they are real, or
how to fix them. Most hits in real repositories are test fixtures, documentation examples and local development
values. Each hit is judged here, by rule and by people's marks:

- **By rule**: kernel/assess_precise.py ``judge_line`` reads the hit's own line in the workspace (where it sits, a
  canary marker, a documented example key, a local database's value, an obviously fake value, a URL path). A
  secret file committed inside the test suite is a fixture; anywhere else it needs a look.
- **By a person**: a mark given on the Assessment page or on Health (``mark``) is kept in the same file
  (``assessments/marks.json``, by file, covering only the lines it was given for by their fingerprint) and the same
  ledger kind (``assessment_secret_marked``), so the two pages always agree.

Each hit has one **realness**: ``real`` (confirmed real by a person), ``look`` (possibly real, or a secret file
outside the tests: a person decides), or ``noise`` (judged not a secret, by rule or by a person). The check fails
only on real or look hits. Every judged hit is kept in ``checks/hits/secrets.json`` (never cut at 20 lines); the
value itself is never kept, only the scanner's masked evidence.

``read(project)`` is the one reader: the kept hits with people's marks applied as they stand now, so a mark moves
Health's cell at once, without waiting for the next scan.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

from kernel import assess_precise as ap
from kernel import assess_secret_context as sctx
from kernel.redteam.secretscan import test_path
from kernel.store import updating_json

HITS = "checks/hits/secrets.json"
FILE_RULE = "RT-SECRET-FILE"
SECRET_FILE = "secret file"
REALNESS = ("real", "look", "noise")
REALNESS_WORDS = {"real": "confirmed real", "look": "needs a look", "noise": "judged not secret"}
MAX_HITS = 2000
MAX_FILES = 200


class MarkRefused(ValueError):
    """A mark Health will not take: no such hit, no reason, a persona that does not judge secrets."""


def realness(hit: dict[str, Any]) -> str:
    """real, look or noise, from the hit's verdict."""
    verdict = hit.get("verdict")
    if verdict == ap.CONFIRMED:
        return "real"
    if verdict == ap.LIKELY_NOT:
        return "noise"
    return "look"


def _line(root: Path, rel: str, n: int) -> str:
    try:
        with (root / rel).open(encoding="utf-8", errors="replace") as fh:
            for i, text in enumerate(fh, 1):
                if i == n:
                    return text.rstrip("\n")
    except OSError:
        return ""
    return ""


def judge_one(pid: str, rel: str, rule: str, text: str) -> dict[str, Any]:
    """One hit's verdict and reason by rule, and the fingerprint of its line a mark covers."""
    if rule == FILE_RULE:
        if test_path(rel):
            return {"verdict": ap.LIKELY_NOT, "reason": f"a credentials file inside the test suite ({rel}): a fixture "
                    "the tests read, not one a service uses", "by": "rule", "line_mark": sctx.line_mark(pid, rel)}
        return {"verdict": SECRET_FILE, "reason": f"a credentials file is committed ({rel}): a person decides whether "
                "it holds real values; if so, rotate them and take the file out of git", "by": "rule",
                "line_mark": sctx.line_mark(pid, rel)}
    verdict, reason = ap.judge_line(rel, text)
    return {"verdict": verdict, "reason": reason, "by": "rule", "line_mark": sctx.line_mark(pid, text)}


def _apply_mark(hit: dict[str, Any], mark: dict[str, Any] | None) -> dict[str, Any]:
    """The hit as a person's mark on its file says, when the mark covers its line."""
    if not mark or not sctx.covers(mark, hit):
        return hit
    who = f"{mark.get('person')} ({mark.get('persona')}) on {str(mark.get('at', ''))[:10]}"
    if mark.get("mark") == "fixture":
        why = f"marked a fixture by {who}: {mark.get('reason') or 'no reason given'}"
        return hit | {"verdict": ap.LIKELY_NOT, "reason": why, "by": "person", "marked": _who(mark)}
    return hit | {"verdict": ap.CONFIRMED, "reason": f"confirmed real by {who}", "by": "person", "marked": _who(mark)}


def _who(mark: dict[str, Any]) -> dict[str, Any]:
    return {k: mark.get(k) for k in ("mark", "person", "persona", "at", "reason")}


def judge(project: Any, root: Path, findings: list[Any]) -> list[dict[str, Any]]:
    """Each secret finding of the scan (kernel/redteam/report.py Finding) judged by rule on its own line under
    ``root``. The value is never kept: only the scanner's masked evidence. People's marks: ``with_marks``."""
    out = []
    for f in findings[:MAX_HITS]:
        rel = str(f.path).replace("\\", "/")
        text = _line(Path(root), rel, int(f.line or 0)) if f.rule != FILE_RULE else ""
        out.append({"file": rel, "line": int(f.line or 0), "rule": f.rule, "title": f.title,
                    "evidence": f.evidence, "where": sctx.where_kind(rel)} | judge_one(project.pid, rel, f.rule, text))
    return out


def with_marks(project: Any, hits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The hits as people's marks (assessments/marks.json) say them now."""
    marks = project.read(ap.MARKS, {}) or {}
    return [_apply_mark(h, marks.get(h.get("file"))) for h in hits]


def keep(project: Any, hits: list[dict[str, Any]], *, coverage: dict[str, Any] | None = None) -> None:
    """Keep every hit of the latest scan as the rule judged it (people's marks are applied on each read)."""
    project.write(HITS, {"at": project.factory.clock.stamp(), "hits": hits[:MAX_HITS], "coverage": coverage or {}})


def read(project: Any) -> dict[str, Any]:
    """The latest scan's hits with people's marks applied as they stand now: ``{at, hits, coverage, tally, files}``;
    empty when the secret scan has not run since hits were kept."""
    kept = project.read(HITS, None)
    if not isinstance(kept, dict):
        return {"at": None, "hits": [], "coverage": {}, "tally": tally([]), "files": []}
    hits = with_marks(project, [h for h in kept.get("hits") or [] if isinstance(h, dict)])
    return {"at": kept.get("at"), "hits": hits, "coverage": kept.get("coverage") or {}, "tally": tally(hits),
            "files": files(hits), "groups": groups(hits)}


def _value_of(h: dict[str, Any]) -> str:
    """One value's key across copies: its line's fingerprint (the same line text), else its own place."""
    return str(h.get("line_mark") or f"{h.get('file')}:{h.get('line')}")


def tally(hits: list[dict[str, Any]]) -> dict[str, int]:
    """How many hits are real, need a look, and were judged not secret (by rule and by a person); and how many
    distinct values are real or need a look (a line repeated in each copy of a part counted once)."""
    out = {r: 0 for r in REALNESS} | {"by_rule": 0, "by_person": 0, "total": len(hits)}
    seen: dict[str, set[str]] = {"real": set(), "look": set()}
    for h in hits:
        r = realness(h)
        out[r] += 1
        if r == "noise":
            out["by_person" if h.get("by") == "person" else "by_rule"] += 1
        else:
            seen[r].add(_value_of(h))
    return out | {"real_distinct": len(seen["real"]), "look_distinct": len(seen["look"])}


def groups(hits: list[dict[str, Any]], limit: int = MAX_FILES) -> list[dict[str, Any]]:
    """The real and look hits grouped by value (the same line text in several files, such as a part's copies), worst
    first, then the most copies: each with its count, its files and the first hit's place and reason."""
    by: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for h in hits:
        r = realness(h)
        if r != "noise":
            by.setdefault((r, _value_of(h)), []).append(h)
    rows = [{"realness": r, "said": REALNESS_WORDS[r], "line_mark": mark, "count": len(hs),
             "files": sorted({str(h.get("file")) for h in hs}), "file": hs[0].get("file"), "line": hs[0].get("line"),
             "rule": hs[0].get("rule"), "reason": hs[0].get("reason"), "hits": hs} for (r, mark), hs in by.items()]
    return sorted(rows, key=lambda g: (REALNESS.index(g["realness"]), -g["count"], str(g["file"])))[:limit]


def files(hits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The hits grouped by file, worst first: each file's realness, its hits and the reason the first one gives."""
    by: dict[str, list[dict[str, Any]]] = {}
    for h in hits:
        by.setdefault(str(h.get("file")), []).append(h)
    rows = []
    for rel, hs in by.items():
        worst = min((realness(h) for h in hs), key=REALNESS.index)
        lead = next(h for h in hs if realness(h) == worst)
        rows.append({"file": rel, "realness": worst, "said": REALNESS_WORDS[worst], "hits": hs, "count": len(hs),
                     "reason": lead.get("reason"), "by": lead.get("by"), "where": lead.get("where"),
                     "lines": [h.get("line") for h in hs]})
    return sorted(rows, key=lambda r: (REALNESS.index(r["realness"]), r["file"]))[:MAX_FILES]


def said(t: dict[str, int]) -> str:
    """The tally in words: '1 needs a look, 9 judged not secret (8 by rule, 1 by a person)'; a value repeated in
    copies is said once: '851 need a look (37 distinct values, the rest repeats in copies)'."""
    parts = []
    if t.get("real"):
        parts.append(f"{t['real']} confirmed real" + _repeats(t["real"], t.get("real_distinct")))
    if t.get("look"):
        need = "needs" if t["look"] == 1 else "need"
        parts.append(f"{t['look']} {need} a look" + _repeats(t["look"], t.get("look_distinct")))
    if t.get("noise"):
        how = [f"{t['by_rule']} by rule" if t.get("by_rule") else "", f"{t['by_person']} by a person"
               if t.get("by_person") else ""]
        parts.append(f"{t['noise']} judged not secret ({', '.join(x for x in how if x)})")
    return ", ".join(parts) or "no hit"


def _repeats(n: int, distinct: int | None) -> str:
    """' (37 distinct values, the rest repeats in copies)' when copies repeat a value; else nothing."""
    if not distinct or distinct >= n:
        return ""
    return f" ({distinct} distinct value{'s' if distinct != 1 else ''}, the rest repeats in copies)"


def _may_mark(person: str, persona: str, verdict: str, reason: str | None) -> str:
    """The reason kept with a mark, once the person, persona and verdict may give it; refused otherwise."""
    from kernel.canon import DecisionRefused
    from kernel.people import is_person

    if not is_person(person):         # refused as access is (a 403), like any signed write by a non-person
        raise DecisionRefused(f"{person!r} is not a person: a secret is judged by a named person")
    if persona not in ap.MARKERS:
        raise ap.SecretJudgeRefused(f"a secret is judged by a {', '.join(ap.MARKERS)}, not {persona}")
    if verdict not in ap.SECRET_MARKS:
        raise MarkRefused(f"a mark is {' or '.join(ap.SECRET_MARKS)}, not {verdict!r}")
    why = " ".join(str(reason or "").split())[:ap.MAX_REASON]
    if verdict == "fixture" and len(why) < 3:
        raise MarkRefused("say why these are fixtures, in a few words: the reason is kept with the mark")
    return why


def mark(project: Any, file_list: list[str], verdict: str, *, person: str, persona: str,
         reason: str | None = None) -> dict[str, Any]:
    """A person's mark on files of the latest scan: ``fixture`` (with a reason) or ``real``. Kept where the
    Assessment keeps its marks, covering only the lines of the hits in each file now; one ledger record per file."""
    why = _may_mark(person, persona, verdict, reason)
    wanted = [str(f).replace("\\", "/") for f in (file_list or []) if str(f).strip()][:MAX_FILES]
    if not wanted:
        raise MarkRefused("name the files to mark")
    hits = read(project)["hits"]
    by_file = {f: [h for h in hits if h.get("file") == f] for f in wanted}
    gone = [f for f, hs in by_file.items() if not hs]
    if gone:
        raise MarkRefused(f"no secret-scan hit in {', '.join(gone[:3])}: run the secret scan again first")
    at = project.factory.clock.stamp()
    with updating_json(project.path(ap.MARKS), {}) as marks:
        for rel, hs in by_file.items():
            marks[rel] = {"mark": verdict, "person": person, "persona": persona, "at": at, "reason": why,
                          "lines": sorted({str(h["line_mark"]) for h in hs if h.get("line_mark")}), "from": "health"}
    for rel, hs in by_file.items():
        project.log("assessment_secret_marked", {"file": rel, "mark": verdict, "reason": why, "person": person,
                                                 "persona": persona, "hits": len(hs), "from": "health"})
    now = read(project)
    return {"marked": wanted, "verdict": verdict, "tally": now["tally"], "said": said(now["tally"])} | _rotation(
        project, wanted, verdict, person, persona)


def _rotation(project: Any, files: list[str], verdict: str, person: str, persona: str) -> dict[str, Any]:
    """Confirming a value real starts its rotation, a change per file (kernel/secret_rotation.py, FR-HLT2)."""
    if verdict != "real":
        return {}
    from kernel import secret_rotation

    return {"rotation": secret_rotation.start(project, files, person=person, persona=persona, via="health")}


def coverage_of(reason: str) -> dict[str, Any]:
    """'1270 of 1274 files checked; not checked: ...' as numbers, or {} when the scan did not say."""
    import re

    m = re.search(r"(\d+) of (\d+) files checked", reason or "")
    if not m:
        return {}
    done, of = int(m.group(1)), int(m.group(2))
    return {"checked": done, "of": of, "share": round(done / of, 4) if of else 1.0,
            "skipped": (reason.split("not checked:", 1)[1].strip()[:600] if "not checked:" in reason else "")}


def age_days(at: str | None) -> int | None:
    try:
        then = dt.datetime.fromisoformat(str(at).replace("Z", "+00:00"))
    except ValueError:
        return None
    return max(0, (dt.datetime.now(dt.UTC) - then).days)


__all__ = ["HITS", "MarkRefused", "REALNESS", "REALNESS_WORDS", "coverage_of", "files", "groups", "judge", "judge_one",
           "keep", "mark", "read", "realness", "said", "tally", "with_marks"]
