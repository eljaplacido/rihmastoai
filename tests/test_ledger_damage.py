"""A damaged ledger or record file is said as damaged, never a crash and never a lost event.

A last line cut short (a crash mid-write, a copy that stopped), a record whose newline was stripped, and bytes
that are not UTF-8 (a file saved by an editor in another encoding): the next append stands on its own line and
is read back, verify names the break without raising, and one project's unreadable project.json leaves the
other projects of the home readable (FR-NVL3).
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402

from kernel.ledgerstore import LedgerStore  # noqa: E402


class LedgerDamageTest(FactoryTestCase):
    def ledger(self) -> LedgerStore:
        store = LedgerStore(self.tmp / "ledger.jsonl")
        store.append("a", {"n": 1})
        store.append("b", {"n": 2})
        return store

    def test_an_append_after_a_line_cut_short_stands_on_its_own_line_and_is_read_back(self) -> None:
        store = self.ledger()
        raw = store.path.read_bytes()
        store.path.write_bytes(raw[:-40])           # the last record torn mid-line, no newline
        store.append("c", {"n": 3})
        self.assertEqual([r["event"]["payload"] for r in store.of_kind("c")], [{"n": 3}], "the new event is readable")
        self.assertFalse(store.verify().intact, "the torn line is still reported")

    def test_an_append_after_a_stripped_newline_keeps_the_chain_intact(self) -> None:
        store = self.ledger()
        store.path.write_bytes(store.path.read_bytes().rstrip(b"\n"))
        store.append("c", {"n": 3})
        self.assertEqual(len(store.records()), 3)
        self.assertTrue(store.verify().intact)

    def test_bytes_that_are_not_utf8_are_a_broken_line_never_a_crash(self) -> None:
        store = self.ledger()
        with open(store.path, "ab") as fh:
            fh.write(b"\xff\xfe not text\n")
        self.assertFalse(store.verify().intact)
        self.assertEqual(len(store.records()), 3)
        store.head()
        store.append("c", {"n": 3})
        self.assertEqual(len(store.of_kind("c")), 1)

    def test_a_line_nested_too_deep_to_read_is_a_broken_line_never_a_crash(self) -> None:
        store = self.ledger()
        with open(store.path, "ab") as fh:
            fh.write(b"[" * 200_000 + b"\n")
        self.assertFalse(store.verify().intact)
        self.assertIsInstance(store.records()[-1], str)
        store.append("c", {"n": 3})
        self.assertEqual(len(store.of_kind("c")), 1)

    def test_FR_NVL3_a_project_json_in_another_encoding_is_named_and_the_others_keep_working(self) -> None:
        good, bad = self.new(title="Good one"), self.new(title="Bad one")
        bad.path("project.json").write_bytes(b'{"id":"x","title":"caf\xe9"}')
        self.assertEqual([p.pid for p in self.factory.projects()], [good.pid])
        self.assertEqual([u["id"] for u in self.factory.unreadable_projects()], [bad.pid])


if __name__ == "__main__":
    unittest.main()
