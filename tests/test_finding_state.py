"""One definition of an open issue (kernel/finding_state.py, FR-SRC2 AC-10, M-251).

The Board, the Square (the signal records' open counts, its themes and the found records files), the tester lens
of Insights and the assessment's reading of a team's issue log all said a different set of words was open. Each
now asks finding_state, so they agree on every word; a record with no status is not open and is counted as such.
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from kernel import (assess_sources, finding_state, insights_playtest, signal_adapters,  # noqa: E402
                    signal_detect, signal_scorecard, signal_themes, signal_view, signals_chat, work_structures)

# Each word as a record says it, and whether it is open work.
WORDS = {
    "open": True, "new": True, "in progress": True, "triage": True, "blocked": True, "received": True,
    "ready": True, "": False, "supported": False, "accepted": False, "fixed": False, "wontfix": False,
    "closed": False, "verified": False, "done": False, "superseded": False, "resolved": False,
    "approved": False, "rejected": False, "duplicate": False, "obsolete": False, "complete": False,
}


def _project(findings: list[dict]) -> SimpleNamespace:
    read = {"requirements": [], "findings": findings, "at": "2026-12-01T10:00:00+00:00"}
    return SimpleNamespace(pid="example", read=lambda name, default=None: read if name == "native_read.json"
                           else default)


def _board(word: str) -> bool:
    return finding_state.is_open({"status": word or None})


NOW = "2026-12-02T10:00:00+00:00"


def _square(word: str) -> bool:
    """The Square's every count of one record: the scorecard cell, its theme, the found file, the headline (flow) and
    the volume chart's open series."""
    rec = {"id": "S-1", "ref": "f:S-1", "source": "f", "family": "testers", "at": "2026-12-01",
           "status": signal_adapters.status_of(word)}
    with mock.patch.object(signal_themes, "records", return_value=[rec]):
        total, open_n = signal_scorecard._open(SimpleNamespace(pid="example"), "testers")
    assert total == 1
    themed = signal_themes._theme("area:x", "x", "by area", [rec], [], None)
    found = signal_detect._open([{"status": word}] if word else [{"title": "a note"}])
    headline = signal_view.flow([rec], [])["open"]
    weekly = sum(signal_view.volume([rec], NOW)["open"])
    said = (themed["open"], open_n, found, headline, weekly)
    assert said == (open_n,) * 5, (word, said)
    none = (themed["no_status"], signal_view.flow([rec], [])["no_status"],
            sum(signal_view.volume([rec], NOW)["no_status"]))
    assert none == ((0 if word else 1),) * 3, (word, none)
    return bool(open_n)


def _tester_lens(word: str) -> bool:
    _, open_, _ = insights_playtest._requirement_groups(_project([{"id": "F-1", "title": "x", "status": word}]))
    return bool(open_)


def _assess_log(word: str) -> bool:
    row = {"id": "ISS-1", "title": "The save button does nothing"} | ({"status": word} if word else {})
    return bool(assess_sources.issues_in(json.dumps(row) + "\n"))


class OneOpenRuleTest(unittest.TestCase):
    def test_FR_SRC2_AC_10_board_square_tester_lens_and_assess_log_agree_on_every_word(self) -> None:
        for word, expected in WORDS.items():
            with self.subTest(word=word):
                said = {"board": _board(word), "square": _square(word), "tester lens": _tester_lens(word),
                        "assess log": _assess_log(word)}
                self.assertEqual(said, dict.fromkeys(said, expected), word)
                self.assertEqual(finding_state.word_open(word), expected)

    def test_FR_SRC2_AC_10_a_word_the_board_puts_in_done_is_closed_on_the_square(self) -> None:
        for word in ("supported", "accepted", "approved", "superseded", "complete", "obsolete"):
            self.assertEqual(work_structures.column(word), "done")
            self.assertIn(signal_adapters.status_of(word), ("fixed", "closed", "wontfix"), word)
        self.assertEqual(signal_adapters.status_of("wontfix"), "wontfix")
        self.assertEqual(signal_adapters.status_of("triage"), "open")
        self.assertIsNone(signal_adapters.status_of(""))

    def test_FR_SRC2_AC_10_records_with_no_status_are_counted_and_said_never_open(self) -> None:
        recs = [{"id": "S-1", "ref": "f:S-1", "family": "testers", "status": None},
                {"id": "S-2", "ref": "f:S-2", "family": "testers", "status": "open"}]
        themed = signal_themes._theme("area:x", "x", "by area", recs, [], None)
        self.assertEqual((themed["open"], themed["no_status"], themed["total"]), (1, 1, 2))
        with mock.patch.object(signal_themes, "records", return_value=recs), \
                mock.patch.object(signal_scorecard, "href", return_value="#/square"):
            cell = signal_scorecard._heard(SimpleNamespace(pid="example"), "testers", [{"label": "a file"}], "#/e")
        self.assertEqual(cell.count, 1)
        self.assertIn("1 with no status", cell.why)
        log = "\n".join(json.dumps(r) for r in ({"id": "A", "title": "no status here"},
                                                 {"id": "B", "title": "open one", "status": "open"})) + "\n"
        self.assertEqual([i["id"] for i in assess_sources.issues_in(log)], ["B"])
        self.assertEqual(assess_sources.unstated_in(log), 1)


def _notes(n: int) -> list[dict]:
    """Play-test notes as kernel/signal_adapters.py reads them: no status, a person's words."""
    return [{"id": f"notes.md#L{i}", "ref": f"playtest:notes.md#L{i}", "source": "playtest:notes", "family": "testers",
             "kind": "playtest", "voice": "person", "status": None, "at": "2026-12-01", "area": "boats",
             "text": f"The boat {i} sinks at the dock"} for i in range(n)]


class NoStatusThemeTest(unittest.TestCase):
    """A theme made only of play-test notes keeps no status, yet nobody has acted on it: it is left to act on."""

    def setUp(self) -> None:
        self.theme = signal_themes._theme("area:boats", "boats", "area = boats", _notes(4), [], None) | {
            "project": "example", "project_title": "Example"}

    def test_FR_SIG1_AC_4_a_theme_of_play_test_notes_is_undecided_not_fixed(self) -> None:
        t = self.theme
        self.assertEqual((t["open"], t["no_status"], t["undecided"], t["total"]), (0, 4, 4, 4))
        self.assertEqual(t["left"], "4 with no status")
        fixed = signal_themes._theme("area:dock", "dock", "area = dock",
                                     [r | {"status": "fixed", "ref": r["ref"] + "x"} for r in _notes(5)], [], None)
        self.assertEqual((fixed["undecided"], fixed["left"]), (0, "all fixed or closed"))
        ranked = sorted([fixed, t], key=signal_themes.rank)
        self.assertEqual([x["key"] for x in ranked], ["area:boats", "area:dock"])     # what is left to act on first

    def test_FR_SIG1_AC_4_the_scorecard_and_ask_rihma_propose_a_change_from_it(self) -> None:
        factory = SimpleNamespace(project=lambda pid: SimpleNamespace(pid=pid),
                                  clock=SimpleNamespace(stamp=lambda: NOW))
        with mock.patch.object(signal_themes, "themes", return_value=[self.theme]):
            got = signal_scorecard._themes([{"project": "example", "title": "Example"}], factory)
        self.assertEqual([f.args for f in got], [{"example": {"theme": "area:boats"}}])
        self.assertIn("4 with no status", got[0].evidence["said"])
        sq = {"themes": [self.theme], "proposals": [],
              "flow": {"open": 0, "no_status": 4}}
        with mock.patch.object(signal_view, "square", return_value=sq),                 mock.patch.object(signals_chat, "_here", return_value=SimpleNamespace(pid="example")),                 mock.patch("kernel.assistant_ops.proposal", side_effect=lambda f, op, args, **kw: {"op": op} | args):
            out = signals_chat.saying_answer(factory, None, "what do people say?", "product_owner")
        self.assertEqual(out["propose"], [{"op": "theme_to_change", "theme": "area:boats", "project": "example"}])
        self.assertIn("4 with no status", out["answer"])
        self.assertNotIn("count as open", out["answer"])

    def test_FR_SIG1_AC_4_the_square_never_says_all_fixed_of_what_is_undecided(self) -> None:
        js = (ROOT / "cockpit" / "static" / "square_signals.js").read_text(encoding="utf-8")
        self.assertNotIn("!t.open ?", js)
        self.assertNotIn("&& t.open)", js)
        self.assertIn("!t.undecided ? chip(\"good\", \"check\", \"All fixed\")", js)
        self.assertNotIn("count as open", js)


if __name__ == "__main__":
    unittest.main()
