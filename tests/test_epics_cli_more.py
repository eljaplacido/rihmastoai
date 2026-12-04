"""FR-S2-AC-7: `rihmasto epics accept`, `reopen` and `own-link` do on the command line what the epic routes do.

A temp factory with one project: an epic made by a product owner, no criterion under it (so accepting it is a gap),
and a saved scan that found the project's own epic CHECKOUT (tests/epic_fakes.py). Accepting is refused with why
(exit 2) until a reason is given, then recorded as the route records it; reopening undoes it; an own epic is linked to
the canon epic, or brought in without --epic. A non-person and a developer are refused and change nothing.
"""

import contextlib
import io
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from epic_fakes import own_scan  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import epics, parity  # noqa: E402
from kernel.cli import main  # noqa: E402

PO = ["--person", "Pia Product", "--persona", "product_owner"]


class EpicsCliTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.p = self.new(title="Stock arrivals")
        epics.add(self.p, title="Incoming stock is right", person="Pia Product", persona="product_owner")

    def cli(self, *argv: str) -> tuple[int, dict | None, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(["--home", str(self.factory.home), *argv])
        return code, (json.loads(out.getvalue()) if code == 0 and out.getvalue().strip() else None), err.getvalue()

    def kinds(self) -> list[str]:
        return [r["event"]["kind"] for r in self.p.ledger().records()]

    def test_FR_S2_AC_7_accept_is_refused_with_why_then_accepted_with_gaps_and_reopened(self):
        code, _, err = self.cli("epics", "accept", self.p.pid, "E-1", *PO)
        self.assertEqual(code, 2)
        self.assertIn("rihmasto epics accept: E-1 has no criterion yet", err)
        self.assertIn("accept it with gaps by saying why", err)
        self.assertNotIn("epic_accepted", self.kinds())
        code, out, err = self.cli("epics", "accept", self.p.pid, "e-1", "--reason", "the owner saw it work", *PO)
        self.assertEqual(code, 0, err)
        self.assertEqual((out["epic"]["state"], out["with_gaps"]), ("accepted", True))
        rec = self.p.ledger().of_kind("epic_accepted")[-1]["event"]["payload"]
        self.assertEqual((rec["id"], rec["reason"], rec["person"], rec["persona"]),
                         ("E-1", "the owner saw it work", "Pia Product", "product_owner"))
        code, out, err = self.cli("epics", "reopen", self.p.pid, "E-1", "--reason", "a gap came back", *PO)
        self.assertEqual(code, 0, err)
        self.assertEqual(out["epic"]["state"], "open")
        self.assertEqual(self.p.ledger().of_kind("epic_reopened")[-1]["event"]["payload"]["reason"], "a gap came back")
        code, _, err = self.cli("epics", "reopen", self.p.pid, "E-1", *PO)
        self.assertEqual(code, 2)
        self.assertIn("is not accepted", err)

    def test_FR_S2_AC_7_own_link_links_or_brings_in_an_own_epic(self):
        own_scan(self.p)
        code, out, err = self.cli("epics", "own-link", self.p.pid, "CHECKOUT", "--epic", "E-1", *PO)
        self.assertEqual(code, 0, err)
        self.assertEqual((out["epic"]["id"], out["own"], out["brought_in"]), ("E-1", "CHECKOUT", False))
        rec = self.p.ledger().of_kind("epic_linked")[-1]["event"]["payload"]
        self.assertEqual((rec["own"], rec["source"], rec["person"]), ("CHECKOUT", "planning/epics.json:3", "Pia Product"))
        code, _, err = self.cli("epics", "own-link", self.p.pid, "CHECKOUT", "--epic", "E-1", *PO)
        self.assertEqual(code, 2)
        self.assertIn("already linked to E-1", err)
        code, out, err = self.cli("epics", "own-link", self.p.pid, "CHECKOUT", *PO)
        self.assertEqual(code, 0, err)
        self.assertEqual((out["epic"]["id"], out["brought_in"]), ("E-2", True))
        code, _, err = self.cli("epics", "own-link", self.p.pid, "CHECKOUT", "--epic", "nope", *PO)
        self.assertEqual(code, 2)
        self.assertIn("canon epic's id", err)

    def test_FR_S2_AC_7_a_non_person_and_a_developer_are_refused_and_nothing_changes(self):
        own_scan(self.p)
        before = (len(self.p.ledger().records()), self.p.path("canon/epics.json").read_text(encoding="utf-8"))
        for who in (["--person", "kernel", "--persona", "product_owner"],
                    ["--person", "Dev Tester", "--persona", "developer"]):
            for argv in (("accept", self.p.pid, "E-1", "--reason", "r"), ("reopen", self.p.pid, "E-1"),
                         ("own-link", self.p.pid, "CHECKOUT")):
                code, out, err = self.cli("epics", *argv, *who)
                self.assertEqual((code, out), (2, None), (argv, who))
                self.assertTrue(err.startswith(f"rihmasto epics {argv[0]}: "), err)
        self.assertEqual((len(self.p.ledger().records()),
                          self.p.path("canon/epics.json").read_text(encoding="utf-8")), before)

    def test_FR_S2_AC_7_each_command_names_the_route_that_does_the_same(self):
        self.assertEqual({k: parity.CLI_ROUTES[k] for k in ("epics accept", "epics reopen", "epics own-link")},
                         {"epics accept": "post_epic_accept", "epics reopen": "post_epic_reopen",
                          "epics own-link": "post_epic_own_link"})


if __name__ == "__main__":
    unittest.main()
