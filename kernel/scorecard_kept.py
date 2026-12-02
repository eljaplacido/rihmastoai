"""The scorecard for a page, each area's cells on each project kept while that project's records stand (FR-SCO1,
FR-PRF1).

Measuring every area on every project of a real home took 15 to 70 seconds, and the whole grid was measured again
after a minute or after any project's ledger changed. Here each area's cells on one project are kept with that
project's mark (kernel/kept_answers.py): a signed write to one project measures that project's row again and no
other. A cell older than a minute whose project did not change is served as it is and measured again in the
background, so a page never waits for it; the answer says when its oldest cell was measured (``measured_at``) and
whether a newer measure is on its way (``refreshing``). ``fresh`` measures every cell now.
"""

from __future__ import annotations

from typing import Any

from kernel import kept_answers, scorecard

CELLS = kept_answers.Kept("scorecard cells")


def measure_kept(factory: Any, *, fresh: bool = False) -> tuple[scorecard.Measure, dict[str, Any]]:
    """A ``measure`` for ``scorecard.grid`` that keeps the cells, and what it saw: the times its cells were measured
    and how many are being measured again."""
    home = kept_answers.home_mark(factory, automations=True)    # the Automations area and the fixes read them
    marks: dict[str, Any] = {}
    seen: dict[str, Any] = {"times": [], "stale": 0}

    def measure(provider: scorecard.Provider, project: Any) -> tuple[list[scorecard.Column],
                                                                    dict[str, scorecard.Cell]]:
        mark = marks.get(project.pid)
        if mark is None:
            mark = marks[project.pid] = kept_answers.project_mark(project, home)
        got = CELLS.get((str(factory.home), provider, project.pid), mark,
                        lambda: scorecard._measure(provider, project), fresh=fresh, stale_ok=True)
        seen["times"].append(got.measured_at)
        seen["stale"] += got.stale
        return got.value

    return measure, seen


def recent(factory: Any, area: str | None = None, project: str | None = None, persona: str | None = None, *,
           fresh: bool = False) -> dict[str, Any]:
    """``scorecard.grid`` from kept cells, with when its oldest cell was measured."""
    measure, seen = measure_kept(factory, fresh=fresh)
    doc = scorecard.grid(factory, area=area, project=project, persona=persona, measure=measure)
    return doc | {"measured_at": min(seen["times"]) if seen["times"] else factory.clock.stamp(),
                  "refreshing": seen["stale"] > 0}


__all__ = ["CELLS", "measure_kept", "recent"]
