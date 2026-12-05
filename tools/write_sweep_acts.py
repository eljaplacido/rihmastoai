"""More of the write sweep's resolvers (tools/write_sweep.py, FR-SWP1): the organic Board's own work (a card moved and
back, the scan's proposals decided and restored, the session hooks, a person's lane choices), the Square's signals and
themes acted on, a tester's verdict in Try it, a fixed feedback item moved back, a saved graph view and a project's
sync investigated. Each reads the record its operation acts on the way its own view or Ask Rihma answer reads it, and
returns the project and the arguments; with none it raises NotPressed("nothing").
"""

from __future__ import annotations

import os
import sys
from collections.abc import Callable
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from write_sweep_args import NotPressed, main_project
from write_sweep_records import _any

Found = tuple[Any, dict[str, Any]]
REASON = "the write sweep"


# -- the organic Board (FR-OBD1) ----------------------------------------------------------------------------

def _cards(p: Any) -> list[dict[str, Any]]:
    from kernel import project_scan

    doc = project_scan.latest(p)
    return list((doc or {}).get("cards") or [])


def card_to_move(f: Any) -> Found:
    from kernel import board_moves

    def read(p: Any) -> dict[str, Any] | None:
        moved = board_moves.moves(p)
        c = next((c for c in _cards(p) if c.get("id") and c["id"] not in moved), None)
        if c is None:
            return None
        return {"card": c["id"], "to": "in_progress" if c.get("column") == "review" else "review"}
    return _any(f, read, "a card on a scanned project's Board")


def card_moved(f: Any) -> Found:
    from kernel import board_moves

    def read(p: Any) -> dict[str, Any] | None:
        moved = sorted(board_moves.moves(p))
        return {"card": moved[0]} if moved else None
    return _any(f, read, "a card moved on the Board")


def _proposed(p: Any) -> list[dict[str, Any]]:
    from kernel import scan_proposals

    return list(scan_proposals.sheet(p).get("groups") or [])


def proposal_to_accept(f: Any) -> Found:
    def read(p: Any) -> dict[str, Any] | None:
        groups = _proposed(p)
        return {"accept": [groups[-1]["cards"][-1]["id"]]} if groups else None   # the last: the first is dismissed
    return _any(f, read, "a card the scan proposes that nobody decided")


def proposal_to_dismiss(f: Any) -> Found:
    def read(p: Any) -> dict[str, Any] | None:
        groups = _proposed(p)
        return {"dismiss": [groups[0]["cards"][0]["id"]], "reason": REASON} if groups else None
    return _any(f, read, "a card the scan proposes that nobody decided")


def source_to_dismiss(f: Any) -> Found:
    def read(p: Any) -> dict[str, Any] | None:
        groups = [g for g in _proposed(p) if g.get("source")]
        return {"dismiss_source": [groups[0]["source"]], "reason": REASON} if groups else None
    return _any(f, read, "a source the scan read that nobody dismissed")


def dismissed(f: Any) -> Found:
    from kernel import scan_proposals

    def read(p: Any) -> dict[str, Any] | None:
        st = scan_proposals.state(p)
        ids, sources = sorted(st["dismissed"]), sorted(st["dismissed_sources"])
        return {"ids": ids, "sources": sources} if ids or sources else None
    return _any(f, read, "a card or a source the scan proposed and someone dismissed")


def sources_to_accept(f: Any) -> Found:
    from kernel import scan_proposals

    def read(p: Any) -> dict[str, Any] | None:
        found = scan_proposals.sources(p)
        return {"keys": [found[0]["key"]]} if found else None
    return _any(f, read, "a native source the scan proposes that nobody mapped yet")


def auto_own(f: Any) -> Found:
    from kernel import scan_proposals

    p = main_project(f)
    if p is None:
        raise NotPressed("nothing", "no project of the home fits it")
    shown, _ = scan_proposals.auto_own(scan_proposals.state(p))
    return p, {"auto_own": not shown}


def board_hooks(f: Any) -> Found:
    from kernel import board_hooks as hooks

    p = main_project(f)
    if p is None:
        raise NotPressed("nothing", "no project of the home fits it")
    return p, {"inject_on_start": not hooks.setting(p)["inject_on_start"]}


def board_prefs(f: Any) -> Found:
    p = main_project(f)
    if p is None:
        raise NotPressed("nothing", "no project of the home fits it")
    return p, {"scope": p.pid, "prefs": {"by": "owner"}}


def graph_view(f: Any) -> Found:
    p = main_project(f)
    if p is None:
        raise NotPressed("nothing", "no project of the home fits it")
    return p, {"scope": p.pid, "add_preset": {"name": "Swept view", "query": "cluster=area"}}


def sync_project(f: Any) -> Found:
    p = main_project(f)
    if p is None:
        raise NotPressed("nothing", "no project of the home fits it")
    return p, {}


# -- the Square's signals and themes, Try it (FR-SGA1) ------------------------------------------------------

def _products(f: Any, read: Callable[[Any], dict[str, Any] | None], what: str) -> Found:
    from kernel import signal_view

    for p in signal_view.products(f):
        args = read(p)
        if args:
            return p, args
    raise NotPressed("nothing", what)


def _records(p: Any) -> list[dict[str, Any]]:
    from kernel import signal_themes as st

    return st.records(p, with_noise=True, marked=False)


def _themes(p: Any) -> list[dict[str, Any]]:
    from kernel import signal_themes as st

    return st.themes(p, p.factory.clock.stamp())


def _free(t: dict[str, Any]) -> bool:
    return not (t.get("change") and t["change"].get("state") == "open")


def signal_to_tell(f: Any) -> Found:
    from kernel import signal_marks

    def read(p: Any) -> dict[str, Any] | None:
        told = signal_marks.store(p)["told"]
        refs = [r["ref"] for r in _records(p) if r["ref"] not in told]
        return {"signal": refs[0], "how": "told them in " + REASON} if refs else None
    return _products(f, read, "a signal whose reporter was not told yet")


def signal_fixed(f: Any) -> Found:
    from kernel import signal_marks

    def read(p: Any) -> dict[str, Any] | None:
        held = signal_marks.store(p)["reopened"]
        refs = [r["ref"] for r in _records(p) if r.get("status") in signal_marks.DONE and r["ref"] not in held]
        return {"signal": refs[0], "why": f"{REASON}: it still happens"} if refs else None
    return _products(f, read, "a fixed or closed signal")


def signal_noise(f: Any) -> Found:
    from kernel import signal_themes as st

    def read(p: Any) -> dict[str, Any] | None:
        refs = sorted(st.store(p)["noise"])
        return {"signal": refs[0], "why": f"{REASON}: it is not noise"} if refs else None
    return _products(f, read, "a signal marked noise")


def _try(verdict: str) -> Callable[[Any], Found]:
    def resolve(f: Any) -> Found:
        from kernel import signal_marks, try_chat

        def read(p: Any) -> dict[str, Any] | None:
            for r in _records(p):
                if r.get("status") not in signal_marks.DONE:
                    continue
                b = try_chat._build_of(f, p, r["ref"])
                if b is not None:
                    words = {"words": f"{REASON}: it still happens"} if verdict == "reopen" else {}
                    return {"signal": r["ref"], "build": b["id"], "verdict": verdict, **words}
            return None
        return _products(f, read, "a signal fixed in a build Try it lists")
    return resolve


def theme_to_rename(f: Any) -> Found:
    def read(p: Any) -> dict[str, Any] | None:
        rows = _themes(p)
        return {"theme": rows[0]["key"], "label": "Swept theme"} if rows else None
    return _products(f, read, "a theme of what people say")


def themes_to_merge(f: Any) -> Found:
    def read(p: Any) -> dict[str, Any] | None:
        rows = _themes(p)
        free = [t for t in rows if _free(t)]
        into = next((t for t in rows if free and t["key"] != free[0]["key"]), None)
        return {"theme": free[0]["key"], "into": into["key"]} if into else None
    return _products(f, read, "two themes of what people say, one with no open change")


def theme_to_noise(f: Any) -> Found:
    def read(p: Any) -> dict[str, Any] | None:
        rows = [t for t in _themes(p) if _free(t)]
        return {"theme": rows[0]["key"], "reason": REASON} if rows else None
    return _products(f, read, "a theme of what people say with no open change")


def theme_noise(f: Any) -> Found:
    from kernel import signal_themes as st

    def read(p: Any) -> dict[str, Any] | None:
        keys = sorted(st.store(p).get("noise_themes") or {})
        return {"theme": keys[0], "undo": True} if keys else None
    return _products(f, read, "a theme marked noise")


def themes_open(f: Any) -> Found:
    def read(p: Any) -> dict[str, Any] | None:
        return {"themes": [t["key"] for t in _themes(p)]} if _themes(p) else None
    return _products(f, read, "a theme of what people say")


# -- Your feedback: Not fixed (FR-FBX1) ---------------------------------------------------------------------

def feedback_fixed(f: Any) -> Found:
    from kernel import feedback_loop

    rows = [i for i in feedback_loop.items(f) if i.get("state") == "fixed"]
    if not rows:
        raise NotPressed("nothing", "a feedback item marked fixed")
    return None, {"feedback": rows[0]["id"], "state": "being fixed", "note": f"{REASON}: it still happens"}


ACTS: dict[str, Callable[[Any], Found]] = {
    "move_board_card": card_to_move, "unmove_board_card": card_moved, "accept_scan_proposals": proposal_to_accept,
    "accept_scan_sources": sources_to_accept,
    "dismiss_scan_proposal": proposal_to_dismiss, "dismiss_scan_source": source_to_dismiss,
    "restore_scan_proposal": dismissed, "set_scan_auto_own": auto_own, "set_board_hooks": board_hooks,
    "save_board_prefs": board_prefs, "save_graph_view": graph_view, "investigate_sync": sync_project,
    "mark_signal_told": signal_to_tell, "reopen_signal": signal_fixed, "unmark_signal": signal_noise,
    "try_confirm": _try("confirm"), "try_reopen": _try("reopen"), "rename_signal_theme": theme_to_rename,
    "merge_signal_themes": themes_to_merge, "mark_theme_noise": theme_to_noise, "unmark_theme_noise": theme_noise,
    "themes_to_changes": themes_open, "reopen_feedback": feedback_fixed,
}
