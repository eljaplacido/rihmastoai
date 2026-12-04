"""The write routes of knowledge given to the agents, compression findings filed and a project's own requirements
imported (FR-CTX1-AC-9, FR-CTX1-AC-10, FR-SRC1-AC-11), for the completeness tables (tests/test_brief_ln.py,
tests/test_access.py): each signed by a named person and recorded.

- a note given to the built project's agents by a developer, then retired;
- the first group of the compression audit's findings filed as one change on Rihmasto's own project (the planning
  project's packs give one: tests/test_context_findings.py);
- a rules engine attached with its own requirements source mapped (tests/native_fixture.py), its requirements
  imported into the contract by a developer.
"""

from __future__ import annotations

from typing import Any
from unittest import mock

ENGINE = "Rules engine"


def _group(case: Any) -> str:
    from kernel import context_audit, context_findings

    rows = context_findings.groups(context_audit.audit(case.factory, commands=False))
    assert rows, "the world's planned projects give at least one compression finding"
    return rows[0]["id"]


def _engine(case: Any) -> str:
    """The attached rules engine, its requirements source mapped (made once; signed by a named person)."""
    import native_fixture as fx

    from kernel import native_apply, native_sources
    from kernel.attach import attach

    found = [p for p in case.factory.projects() if p.meta.get("title") == ENGINE]
    if found:
        return found[0].pid
    who = {"person": "Ida Example", "persona": "developer"}
    p = attach(case.factory, ENGINE, repo=fx.make_repo(case.tmp / "rules-engine-repo"), **who)
    key = next(d["key"] for d in native_apply.view(p)["detected"] if d["kind"] == "requirements")
    with mock.patch("kernel.access.require", lambda *a, **k: None):   # the fixture's set-up, not the write tested
        native_sources.map_source(p, key=key, **who)
    return p.pid


def write_rows(case: Any, w: dict[str, Any]) -> list[tuple[Any, ...]]:
    b = w["built"].pid
    dev = lambda who, got: {"person": who, "persona": "developer"}   # noqa: E731
    return [
        ("post_context_knowledge", "POST", f"/api/projects/{b}/context/knowledge",
         lambda who, got: {"term": "loan desk", "text": "The loan desk is where drills and laptops are signed out.",
                           "surfaces": ["handoff", "mcp"], **dev(who, got)}),
        ("post_context_knowledge_retire", "POST",
         lambda got: f"/api/projects/{b}/context/knowledge/{got['post_context_knowledge']['note']['id']}/retire",
         lambda who, got: {"reason": "said in the brief now", **dev(who, got)}),
        ("post_context_findings_file", "POST", "/api/context/findings/file",
         lambda who, got: {"group": _group(case), **dev(who, got)}),
        ("post_own_requirements_import", "POST", lambda got: f"/api/projects/{_engine(case)}/own-requirements/import",
         dev),
    ]
