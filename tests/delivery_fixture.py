"""A project with tasks and a coding agent's sessions, for the delivery tests (FR-SWM2-AC-5/6, FR-HOF1, FR-LND1-AC-10,
FR-RMN1, FR-XAG2): made-up folders, session ids, machines and people, never a real project's."""

from __future__ import annotations

import sys
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from test_swarm import SID, SID2, SwarmCase  # noqa: E402

from kernel import agent_hook, ide_connect, machines  # noqa: E402

DANA = {"person": "Dana Example", "persona": "developer"}
IT = {"person": "Ilkka Example", "persona": "it"}

CONTRACT = {"requirements": [
    {"id": "R-1", "statement": "The cart totals its lines.", "provenance": "customer-endorsed", "notes": "",
     "acceptance": [{"id": "R-1-AC-1", "given": "two lines", "when": "totalled", "then": "the sum",
                     "check": {"kind": "test"}}]},
    {"id": "R-2", "statement": "The cart shows its tax.", "provenance": "customer-endorsed", "notes": "",
     "acceptance": [{"id": "R-2-AC-1", "given": "a line", "when": "shown", "then": "its tax",
                     "check": {"kind": "test"}}]}],
    "tasks": [{"id": "T-001", "title": "Total the cart", "criteria": ["R-1-AC-1"]},
              {"id": "T-002", "title": "Show the tax", "criteria": ["R-2-AC-1"]},
              {"id": "T-003", "title": "Ship the cart", "criteria": []}]}


class DeliveryCase(SwarmCase):
    """The swarm's case (tests/test_swarm.py) with a contract of three tasks and the hooks connected."""

    def setUp(self) -> None:
        super().setUp()
        self.p.write("contract.json", CONTRACT)
        self.p.write("tasks.json", {"T-001": {"status": "pending"}, "T-002": {"status": "pending"},
                                    "T-003": {"status": "pending"}})

    def connect(self, *heard: str) -> None:
        """The hooks connected; each session in ``heard`` was heard by its hook since (so it hears you now)."""
        ide_connect.connect(self.p, tool="claude", which=lambda n: None, **DANA)
        at = self.clock.stamp()     # the hook's clock is real: a slow machine must not put the beat after a delivery
        with mock.patch.object(agent_hook, "_stamp", lambda: at):
            for sid in heard:
                agent_hook.beat(self.p.path("."), "claude-code", sid, "SessionStart", {})

    def machine(self, name: str = "gpu-box") -> None:
        machines.add(self.factory, {"name": name, "reach": "https", "address": f"https://{name}.example.com",
                                    "os": "linux", "agents": ["claude-code"]}, **IT)


__all__ = ["CONTRACT", "DANA", "IT", "SID", "SID2", "DeliveryCase"]
