"""The Square's fixture for the write-route inventories (FR-SIG1; tests/test_brief_ln.py, tests/test_access.py): the
built project's release stopped answering once (a real incident, so Rihma finds it as a source of signals), and one
need was logged by hand, so a person can connect the incidents, read them, make a change from their theme, stop the
source and mark the logged need as noise, each signed."""

from __future__ import annotations

from typing import Any

THEME = "area:product-not-running"   # an incident's theme is its kind (kernel/signal_adapters.py ``incidents``)


def seed(factory: Any, pid: str) -> dict[str, Any]:
    """A real incident on the project and one need logged by hand; the logged signal."""
    from kernel import incidents, signals

    incidents.open_incident(factory, kind="product_not_running", where="production",
                            message="the release stopped answering", project=pid)
    return signals.receive(factory, "A test need, logged to try the square", channel="manual", source="a test")


def write_rows(case: Any, w: dict[str, Any]) -> list[tuple[Any, ...]]:
    b = w["built"].pid
    sig = seed(case.factory, b)

    def source(got: dict[str, Any]) -> str:
        return (got.get("post_signal_source") or {}).get("source", {}).get("id", "SS-1")

    return [("post_signal_source", "POST", f"/api/projects/{b}/signal-sources",
             lambda who, got: {"source": "incidents", "person": who, "persona": "operations"}),
            ("post_signal_source_read", "POST", lambda got: f"/api/projects/{b}/signal-sources/{source(got)}/read",
             lambda who, got: {"person": who, "persona": "operations"}),
            ("post_signal_theme_change", "POST", f"/api/projects/{b}/signal-themes/change",
             lambda who, got: {"theme": THEME, "person": who, "persona": "product_owner"}),
            ("post_signal_source_stop", "POST", lambda got: f"/api/projects/{b}/signal-sources/{source(got)}/stop",
             lambda who, got: {"reason": "enough for now", "person": who, "persona": "operations"}),
            ("post_signal_mark", "POST", "/api/signals/mark",
             lambda who, got: {"signal": sig["id"], "verdict": "noise", "reason": "a test", "person": who,
                               "persona": "product_owner"})]
