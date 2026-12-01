"""A project adopted from a small local repository, for the Data and context tests (FR-DAT1) and the write-route
inventories (tests/test_brief_ln.py, tests/test_access.py): its upstream is a folder of this test, so a sync fetches
from it without any network, and its baseline check is not run."""

from __future__ import annotations

from typing import Any
from unittest import mock

TITLE = "Loans of the data desk"
NOT_RUN = {"verdict": "not measured", "reason": "not run in this test", "meaning": "", "runs": []}


def adopted(case: Any, title: str = TITLE) -> Any:
    """The adopted project of this title in the case's factory, adopted once from a repository under case.tmp."""
    from alignment_fixture import make_repo

    from kernel.adopt import adopt

    found = [p for p in case.factory.projects() if p.meta.get("title") == title]
    if found:
        return found[0]
    repo = case.tmp / ("data-repo-" + title.lower().replace(" ", "-"))
    if not (repo / ".git").exists():
        make_repo(repo)
    with mock.patch("kernel.adopt.characterise", return_value=NOT_RUN):
        return adopt(case.factory, title, source=str(repo), intent="maintain", person="Aino Example",
                     persona="developer")


def write_rows(case: Any, w: dict[str, Any]) -> list[tuple[Any, ...]]:
    """The Data and context area's signed write: its code synced from where it lives (POST .../data/sync)."""
    pid = adopted(case).pid
    return [("post_data_sync", "POST", f"/api/projects/{pid}/data/sync",
             lambda who, got: {"person": who, "persona": "developer"})]
