"""Look again, Not here, and Rihma asks first (FR-SIG1-AC-12): a fresh look finds a place committed since the last
one at once (a read: nothing is written to the project or the home), a find a person says is not where users talk is
never proposed again, and Start here asks to hear from a project's users until it does, or until each place found is
said not to be one. Skipped when git is not installed."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

import signal_fixture  # noqa: E402
from signal_tools_base import WHO, ToolsCase, snapshot, tree_of  # noqa: E402

from kernel import assistant  # noqa: E402
from kernel import signal_find_dismiss as sfd  # noqa: E402
from kernel import signal_found, signal_view, signals_chat, start_here, start_here_listen  # noqa: E402
from kernel.signal_sources import SignalRefused  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
BETA = '{"id": "b1", "summary": "The mill wheel turns backwards", "found_by": "player", "status": "open"}\n'
NEW_KEY = "file:beta/feedback.jsonl"


class LookAgainTest(ToolsCase):
    def commit_beta(self) -> None:
        signal_fixture.write(self.repo, {"beta/feedback.jsonl": BETA})
        signal_fixture.git(self.repo, "add", "-A")
        signal_fixture.git(self.repo, "commit", "-q", "-m", "Beta feedback", when="2026-11-23T10:00:00+00:00")
        signal_fixture.git(self.game.path("repo.git"), "fetch", "-q", "upstream")   # the project's sync, as it runs

    def test_FR_SIG1_AC_12_look_again_finds_a_place_added_since_and_rihma_asks_first(self) -> None:
        first = sfd.look_again(self.factory, self.game)
        self.assertNotIn(NEW_KEY, [f["key"] for f in first["finds"]])
        self.commit_beta()
        kept = signal_found.detect(self.factory, self.game)                 # within the cache: not seen yet
        self.assertNotIn(NEW_KEY, [f["key"] for f in kept["finds"]])
        repo, home = tree_of(self.repo), snapshot(self.factory.home)
        again = sfd.look_again(self.factory, self.game)
        self.assertEqual(again["since"]["new"], [NEW_KEY])
        self.assertEqual(again["since"]["new_finds"][0]["state"], "found")
        self.assertEqual((tree_of(self.repo), snapshot(self.factory.home)), (repo, home))   # a read writes nothing
        step = start_here_listen.listen_step(self.game, start_here._step)
        self.assertEqual((step["id"], step["control"]), ("listen", "fixes_apply"))
        self.assertIn("Rihma found", step["why"])
        self.assertEqual(step["fix"]["projects"], [self.game.pid])
        with mock.patch.object(start_here, "_kind_step", return_value=None), \
                mock.patch.object(start_here, "_upstream_step", return_value=None), \
                mock.patch.object(start_here, "_sources_step", return_value=None), \
                mock.patch.object(start_here, "_findings_step", return_value=None), \
                mock.patch.object(start_here, "_agent_step", return_value=None):
            ids = [s["id"] for s in start_here.steps(self.game)[0]]
        self.assertIn("listen", ids)                                         # Start here carries it
        self.connect("file:docs/evidence/reports.jsonl")
        signal_found.forget()
        self.assertIsNone(start_here_listen.listen_step(self.game, start_here._step))   # heard: it stops by itself

    def test_FR_SIG1_AC_12_not_here_is_signed_never_proposed_again_and_undone_by_connecting(self) -> None:
        key = "playtest:docs/playtests"
        with self.assertRaises(SignalRefused):
            sfd.dismiss_find(self.factory, self.game, key, person="assistant", persona="product_owner", reason="old")
        with self.assertRaises(SignalRefused):
            sfd.dismiss_find(self.factory, self.game, key, **WHO, reason="  ")
        with self.assertRaises(KeyError):
            sfd.dismiss_find(self.factory, self.game, "file:nowhere.jsonl", **WHO, reason="no")
        out = sfd.dismiss_find(self.factory, self.game, key, **WHO, reason="an old export, not where players talk")
        self.assertEqual(out["dismissed"]["by"], "Aino Example")
        self.assertEqual(self.finds()[key]["state"], "dismissed")
        sq = signal_view.square(self.factory, self.game.pid)
        self.assertNotIn(key, [p["key"] for p in sq["proposals"]])
        logged = self.game.ledger().of_kind("signal_find_dismissed")
        self.assertEqual(logged[-1]["event"]["payload"]["key"], key)
        sfd.dismiss_find(self.factory, self.game, "file:docs/evidence/reports.jsonl", **WHO, reason="a sample")
        signal_found.forget()
        self.assertIsNone(start_here_listen.listen_step(self.game, start_here._step))   # nothing left to ask about
        self.connect(key)                                                    # connected after all: the mark goes
        self.assertEqual(self.finds()[key]["state"], "connected")
        self.assertNotIn(key, sfd.dismissed(self.game))

    def test_FR_SIG1_AC_12_ask_rihma_looks_again_and_proposes_the_new_place(self) -> None:
        sfd.look_again(self.factory, self.game)
        self.commit_beta()
        out = signals_chat.answer(self.factory, "look again where users of Lakeside Village talk", None,
                                  "product_owner")
        self.assertIn("1 new since the last look", out["answer"])
        ops = [(p["args"]["op"], p["args"]["source"]) for p in out["propose"] if p.get("action") != "open"]
        self.assertEqual(ops, [("connect_signal_source", NEW_KEY)])
        nothere = signals_chat.answer(self.factory, "the playtest notes are not where our players talk: an old export",
                                      self.game, "product_owner")
        ops = [(p["args"]["op"], p["args"]["source"]) for p in nothere["propose"] if p.get("action") != "open"]
        self.assertEqual(ops, [("dismiss_signal_find", "playtest:docs/playtests")])

    def test_FR_SIG1_AC_12_ask_rihma_rescan_phrases_reach_look_again_not_code_scan(self) -> None:
        sfd.look_again(self.factory, self.game)
        for q in (
            "rescan where users of Lakeside Village talk",
            "rescan for feedback places on Lakeside Village",
            "scan again for feedback on Lakeside Village",
        ):
            out = assistant.ask(self.factory, q, project_id=self.game.pid, persona="product_owner")
            self.assertEqual(out["navigate"].get("control"), "signal_look_again", (q, out))
            self.assertIn("looked again where the users of", out["answer"], (q, out))

    def test_FR_SIG1_AC_12_archived_project_dismiss_is_refused_with_no_disk_writes(self) -> None:
        key = "playtest:docs/playtests"
        self.game.update_meta(archived={"by": "Aino", "persona": "product_owner", "at": "x", "reason": "done"})
        before = snapshot(self.factory.home)
        with self.assertRaises(SignalRefused):
            sfd.dismiss_find(self.factory, self.game, key, **WHO, reason="archived")
        self.assertEqual(snapshot(self.factory.home), before)

    def test_FR_SIG1_AC_12_ui_renders_dismissed_state_undo_and_closes_drawer(self) -> None:
        sq_js = (ROOT / "cockpit" / "static" / "square_signals.js").read_text(encoding="utf-8")
        tools_js = (ROOT / "cockpit" / "static" / "square_signal_tools.js").read_text(encoding="utf-8")
        self.assertIn('dismissed: ["neutral", "x", "Not here"]', sq_js)
        self.assertIn('f.state === "dismissed"', sq_js)
        self.assertIn("Collect anyway", sq_js)
        self.assertIn("f.dismissed", sq_js)
        self.assertIn("closeDrawer()", tools_js)


if __name__ == "__main__":
    unittest.main()
