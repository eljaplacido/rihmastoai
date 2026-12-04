"""The write-route inventories' rows for acting on the Square's signals and themes (FR-SGA1; tests/test_brief_ln.py,
tests/test_access.py). They run after tests/signal_fakes.py's rows, which connect the built project's incidents, read
them, make a change from the release-down theme and stop the source. Seeded here, before those rows run: a real CI
failure (a theme of its own), a second outage a person marked noise, and a tester's report decided in the build they
try. Then each act is signed: the reporter told, the tester's verdict, the decided report reopened, the noise mark
undone, a theme renamed, a theme marked noise, the tester's theme merged and every open theme made a change."""

from __future__ import annotations

from typing import Any

from signal_fakes import THEME

TESTER = "Tess Example"


def seed(factory: Any, pid: str) -> dict[str, Any]:
    """The incidents and the decided Try it report; the refs the rows act on (sources are numbered from SS-1)."""
    from kernel import incidents
    from kernel import signal_themes as st
    from kernel.canon import Canon
    from kernel.change import submit
    from kernel.store import updating_json

    p = factory.project(pid)
    incidents.open_incident(factory, kind="check_failed", where="check:tests", message="the tests fail",
                            project=pid, cause="tests_failing")
    other = incidents.open_incident(factory, kind="product_not_running", where="staging",
                                    message="staging stopped answering", project=pid)
    card = submit(p, persona="end_user", person=TESTER, text="The night map is too dark to read")["id"]
    with Canon(p).edit_card(card) as c:    # decided as a person decided it (access may be enforced on the routes)
        c["payload"].update(source="end_user", person=TESTER)
        c.update(state="decided", decision={"verdict": "accept", "person": "Pia Example", "persona": "product_owner",
                                            "at": factory.clock.stamp(), "reason": "fixed in this build"})
    noise = f"SS-1:{other['id']}"
    with updating_json(p.path(st.FILE), {"changes": {}, "noise": {}}) as doc:
        doc.setdefault("noise", {})[noise] = {"by": "Pia Example", "persona": "product_owner",
                                              "at": factory.clock.stamp(), "why": "a staging drill"}
    return {"tried": f"tryit:{card}", "noise": noise}


def _first_incident(factory: Any, pid: str) -> str:
    from kernel import signal_themes as st

    return next(r["ref"] for r in st.records(factory.project(pid)) if r["family"] == "errors"
                and r.get("area") == "product_not_running")


def _build(factory: Any, pid: str, ref: str) -> str:
    from kernel import signal_try

    p = factory.project(pid)
    return next(b["id"] for b in signal_try.builds(p)
                if any(i["ref"] == ref for g in signal_try.view(factory, p, b["id"])["test_this"] for i in g["items"]))


def _theme_of(factory: Any, pid: str, ref: str) -> str:
    from kernel import signal_themes as st

    p = factory.project(pid)
    return next(t["key"] for t in st.themes(p, factory.clock.stamp()) if ref in t["refs"])


def write_rows(case: Any, w: dict[str, Any]) -> list[tuple[Any, ...]]:
    b = w["built"].pid
    f = case.factory
    s = seed(f, b)
    base = f"/api/projects/{b}"

    def ops(who: str) -> dict[str, str]:
        return {"person": who, "persona": "operations"}

    def owner(who: str) -> dict[str, str]:
        return {"person": who, "persona": "product_owner"}

    return [("post_try_verdict", "POST", f"{base}/try/verdict",
             lambda who, got: {"signal": s["tried"], "build": _build(f, b, s["tried"]), "verdict": "confirm",
                               "person": who, "persona": "end_user"}),
            ("post_signal_told", "POST", f"{base}/signals/told",
             lambda who, got: {"signal": _first_incident(f, b), "how": "said so on the status page", **ops(who)}),
            ("post_signal_reopen", "POST", f"{base}/signals/reopen",
             lambda who, got: {"signal": s["tried"], "why": "still too dark on the pier", **owner(who)}),
            ("post_signal_unmark", "POST", f"{base}/signals/unmark",
             lambda who, got: {"signal": s["noise"], "why": "a real outage, not a drill", **ops(who)}),
            ("post_signal_theme_rename", "POST", f"{base}/signal-themes/rename",
             lambda who, got: {"theme": THEME, "label": "The release is down", **owner(who)}),
            ("post_signal_theme_noise", "POST", f"{base}/signal-themes/noise",
             lambda who, got: {"theme": "area:check-failed", "reason": "a flaky runner", **ops(who)}),
            ("post_signal_theme_merge", "POST", f"{base}/signal-themes/merge",
             lambda who, got: {"theme": _theme_of(f, b, s["tried"]), "into": THEME, **owner(who)}),
            ("post_signal_themes_change_all", "POST", f"{base}/signal-themes/change-all",
             lambda who, got: owner(who))]
