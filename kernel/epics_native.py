"""An epic holds the project's own rules by their refs (FR-S2-AC-7, M-227).

An epic held only the spec's requirements (R-n) and questions, so a cluster of the project's own rules (read from its
own source, kernel/native_sources.py) could never become one. ``checked(project, refs)`` validates rule refs against
the latest read of its own requirements (an unknown ref is refused with the known ones, at most MAX_REFS);
``rows(project, refs)`` gives each with its title and path:line for the epic tree. Who writes an epic does not change:
a business owner or a product owner, signed (kernel/epics.py).
"""

from __future__ import annotations

from typing import Any

MAX_REFS = 200


def known(project: Any) -> dict[str, dict[str, Any]]:
    from kernel import native_sources

    reqs = native_sources.latest_read(project).get("requirements") or []
    return {str(q["ref"]): q for q in reqs if isinstance(q, dict) and q.get("ref")}


def refs_of(values: Any) -> list[str]:
    """The refs as given, each once, without a 'rule:' prefix (the graph's node ids carry one)."""
    out = [str(v).strip().split("rule:", 1)[-1] for v in values or [] if str(v).strip()]
    return list(dict.fromkeys(out))


def checked(project: Any, values: Any) -> list[str]:
    refs = refs_of(values)
    if not refs:
        return []
    if len(refs) > MAX_REFS:
        raise ValueError(f"an epic holds at most {MAX_REFS} of the project's own rules")
    have = known(project)
    unknown = [r for r in refs if r not in have]
    if unknown:
        listed = ", ".join(sorted(have)[:20]) + (" ..." if len(have) > 20 else "")
        raise ValueError(f"no rule {', '.join(unknown[:10])} in the project's own requirements"
                         + (f": it has {listed}" if have else ": none is read yet (map its requirements source)"))
    return refs


def rows(project: Any, refs: Any) -> list[dict[str, Any]]:
    have = known(project)
    return [{"ref": r, "title": (have.get(r) or {}).get("title"), "path": (have.get(r) or {}).get("path"),
             "line": (have.get(r) or {}).get("line"), "read": r in have} for r in refs or []]


__all__ = ["MAX_REFS", "checked", "known", "refs_of", "rows"]
