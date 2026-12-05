"""The game of tests/signal_fixture.py, adopted and with its sources connected, for the tests that act on the Square's
signals and themes (FR-SGA1): told, reopen, not noise, theme edits, every theme made a change, weekly volume and a
tester's verdict. Generic names only. Skipped when git is not installed."""

from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

import signal_fixture  # noqa: E402

from kernel import signal_detect, signal_found, signal_sources  # noqa: E402
from kernel.store import Factory, FixedClock  # noqa: E402

WHO = {"person": "Aino Example", "persona": "product_owner"}
TESTER = {"person": "Tess Tester", "persona": "end_user"}
REPORTS = "file:docs/evidence/reports.jsonl"
NOTES = "playtest:docs/playtests"


class SquareBase(unittest.TestCase):
    """A factory with the game adopted; ``connect`` collects one of the places Rihma found."""

    NOW = "2026-11-23T12:00:00Z"

    def setUp(self) -> None:
        if shutil.which("git") is None:
            self.skipTest("git is not installed")
        self.tmp = Path(tempfile.mkdtemp(prefix="rihma-sga-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.factory = Factory(self.tmp / "home", clock=FixedClock(self.NOW))
        signal_detect.clear()
        signal_found.forget()
        self.game = signal_fixture.adopted(self)

    def connect(self, key: str = REPORTS) -> dict[str, Any]:
        return signal_sources.connect(self.factory, self.game, key, **WHO)

    def kinds(self) -> list[str]:
        return [r["event"]["kind"] for r in self.game.ledger().records()]

    def events(self, kind: str) -> list[dict[str, Any]]:
        return [r["event"]["payload"] for r in self.game.ledger().records() if r["event"]["kind"] == kind]

    def tryit(self, text: str, *, decide: bool = False, person: str = TESTER["person"]) -> str:
        """A report a tester filed on Try it (an end user's change card), decided when ``decide``."""
        from kernel.canon import Canon
        from kernel.change import submit

        card = submit(self.game, persona="end_user", person=person, text=text)
        with Canon(self.game).edit_card(card["id"]) as c:
            c["payload"].update(source="end_user", person=person)
        if decide:
            Canon(self.game).decide(card["id"], "accept", person="Pia Owner", persona="product_owner",
                                    reason="fixed in the next build")
        return card["id"]
