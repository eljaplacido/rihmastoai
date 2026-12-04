"""FR-DEV4-AC-1 and FR-DEV4-AC-6: dev-event/1 checked line by line, and the bounded buffer the events are kept in.

The contract's own example is taken; a line that breaks each rule is refused with its reason; secret-like text is
redacted, unknown fields dropped and counted, files made relative or reduced to their names. The buffer keeps the
newest 5,000 events within seven days per machine, from two writers at once, without losing or doubling one, holds
no token, address or secret, and Forget empties it, signed, recorded with its count only.
"""

from __future__ import annotations

import datetime as dt
import json
import sys
import threading
import time
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from devlive_fakes import machine  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import devlive_contract as contract  # noqa: E402
from kernel import devlive_store as store  # noqa: E402
from kernel.canon import DecisionRefused  # noqa: E402
from kernel.learn import factory_project  # noqa: E402


def at(seconds_ago: float = 60, now: float | None = None) -> str:
    t = (now or time.time()) - seconds_ago
    return dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def example(**changes):
    doc = {"v": 1, "id": "c0de-42", "at": at(), "event": "test.ran",
           "agent": {"harness": "claude-code", "session": "1a2b3c4d"},
           "where": {"cwd": "/home/me/src/shop", "project": "shop"},
           "what": {"summary": "run the cart tests", "tool": "Bash", "files": ["src/cart.py"],
                    "test": {"command": "pytest -q", "outcome": "failed", "passed": 41, "failed": 2}}}
    for key, value in changes.items():
        part, _, field = key.partition("__")
        if field:
            doc[part] = dict(doc[part], **{field: value})
        else:
            doc[part] = value
    return doc


class ContractTest(FactoryTestCase):
    def test_FR_DEV4_AC_1_the_example_is_taken_and_each_broken_rule_is_refused_with_its_reason(self):
        now = time.time()
        rec = contract.checked(example(), now=now)
        self.assertEqual((rec["event"], rec["harness"], rec["session"], rec["cwd"], rec["hint"]),
                         ("test.ran", "claude-code", "1a2b3c4d", "/home/me/src/shop", "shop"))
        self.assertEqual(rec["test"], {"outcome": "failed", "command": "pytest -q", "passed": 41, "failed": 2})
        self.assertEqual(rec["dropped"], 0)
        broken = {
            "version": (example(v=2), "version 2 is not known"),
            "id": (example(id="a b"), "id is 1 to 80"),
            "future": (example(at=at(-3600, now)), "in the future"),
            "old": (example(at=at(8 * 86400, now)), "older than 7 days"),
            "no zone": (example(at="2026-12-02T10:41:07"), "with its zone"),
            "event": (example(event="file.deleted"), "is not one of"),
            "harness": (example(agent={"harness": "Claude Code!", "session": "x"}), "agent.harness"),
            "session": (example(agent={"harness": "codex"}), "agent.session is needed"),
            "cwd": (example(where={"cwd": "relative/path"}), "absolute folder"),
            "control": (example(where={"cwd": "/home/me/\x07shop"}), "control characters"),
            "long": (example(where={"cwd": "/" + "a" * 500}), "at most 400"),
            "outcome": (example(what={"test": {"outcome": "green"}}), "outcome is passed, failed or unknown"),
            "count": (example(what={"test": {"outcome": "passed", "passed": -1}}), "whole number"),
            "project": (example(where={"project": "Not An Id"}), "where.project is a project id"),
        }
        for name, (raw, why) in broken.items():
            with self.assertRaises(contract.Refused, msg=name) as got:
                contract.checked(raw, now=now)
            self.assertIn(why, str(got.exception), name)
        # secrets redacted, unknown fields dropped and counted, files made relative or reduced to their names
        rec = contract.checked(example(what={"summary": "use " + "sk-" + "abcdefghijklmnop1234 now", "colour": "red",
                                             "files": ["/home/me/src/shop/app/cart.py", "/etc/passwd", "README.md"]},
                                       extra=1, agent={"harness": "codex", "session": "s1", "model": "x"}), now=now)
        self.assertEqual(rec["summary"], "use [redacted] now")
        self.assertEqual(rec["files"], ["app/cart.py", "passwd", "README.md"])
        self.assertEqual(rec["dropped"], 3)
        self.assertEqual(contract.checked(example(what={"summary": "x" * 400}), now=now)["summary"][:140], "x" * 140)
        self.assertIsNone(contract.checked(example(), now=now, words="none")["summary"])
        # who and where come from the transport, never the payload
        rec = contract.normalise(example(machine="elsewhere"), machine="build-server", person="Aino", source="relay",
                                 now=now)
        self.assertEqual((rec["machine"], rec["person"], rec["source"]), ("build-server", "Aino", "relay"))
        self.assertTrue(contract.claims_other(example(machine="elsewhere"), machine="build-server", person="Aino"))
        # the batch: JSON lines and arrays, each bad line named, more than 500 refused at once
        got = contract.lines(b'{"v": 1}\nnot json\n', "application/x-ndjson")
        self.assertIsInstance(got[1], contract.Refused)
        self.assertIn("line 2", str(got[1]))
        with self.assertRaises(contract.TooMany):
            contract.lines(json.dumps([example()] * 501).encode(), "application/json")
        schema = contract.schema()
        self.assertEqual(schema["properties"]["event"]["enum"], list(contract.EVENTS))

    def test_FR_DEV4_AC_1_the_schema_is_served(self):
        from cockpit.devlive_routes import DevliveRoutes

        api = DevliveRoutes()
        api.factory = self.factory
        status, out = api.get_devlive_contract()
        self.assertEqual(status, 200)
        self.assertEqual(out["events"], list(contract.EVENTS))
        self.assertIn("claude_code.user_prompt", out["otlp"])
        self.assertIn("event", out["schema"]["required"])


class BufferTest(FactoryTestCase):
    def rec(self, n: int, seconds_ago: float = 60, now: float | None = None, read_at: float | None = None) -> dict:
        return contract.normalise(example(id=f"e-{n}", at=at(seconds_ago, now)), machine="build-server", person="Aino",
                                  source="relay", now=read_at or now or time.time())

    def test_FR_DEV4_AC_6_two_writers_keep_the_newest_within_seven_days_without_losing_or_doubling(self):
        now = time.time()
        old = [self.rec(700 + i, 8 * 86400 - 60, now, read_at=now - 2 * 86400) for i in range(3)]   # taken two days ago
        store.add(self.factory, "build-server", old, now=now - 2 * 86400)
        batches = [[self.rec(w * 1000 + i, 600 - i * 0.01, now) for i in range(400)] for w in range(2)]
        threads = [threading.Thread(target=store.add, args=(self.factory, "build-server", b), kwargs={"now": now})
                   for b in batches]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        kept = store.read(self.factory, "build-server", now=now)
        ids = [r["id"] for r in kept]
        self.assertEqual(len(ids), len(set(ids)))                     # never doubled
        self.assertEqual(set(ids), {r["id"] for b in batches for r in b})   # none lost; the week-old ones cut
        again = store.add(self.factory, "build-server", batches[0][:5], now=now)
        self.assertEqual(again, {"accepted": 0, "duplicates": 5})
        with mock.patch.object(store, "KEEP_EVENTS", 300):
            store.add(self.factory, "build-server", [self.rec(9000 + i, 1, now) for i in range(200)], now=now)
            kept = store.read(self.factory, "build-server", now=now)
        self.assertEqual(len(kept), 300)
        self.assertEqual({r["id"] for r in kept if r["id"].startswith("e-9")}, {f"e-{9000 + i}" for i in range(200)})

    def test_FR_DEV4_AC_6_the_buffer_holds_no_secret_is_outside_the_ledger_and_forget_empties_it_signed(self):
        machine(self.factory)
        now = time.time()
        raw = example(what={"summary": "token ghp_abcdefghijklmnopqrstuvwx1234 here"})
        store.add(self.factory, "build-server", [contract.normalise(raw, machine="build-server", person="Aino",
                                                                    source="relay", now=now)], now=now)
        own = factory_project(self.factory)
        text = store.path(self.factory, "build-server").read_text(encoding="utf-8")
        self.assertNotIn("ghp_", text)
        self.assertNotIn("example.com", text)                          # the machine's address is never kept
        self.assertFalse([r for r in own.ledger().records() if "c0de-42" in json.dumps(r)])
        with self.assertRaises(DecisionRefused):
            store.forget(self.factory, "build-server", person="Aino", persona="business_owner")
        with self.assertRaises(DecisionRefused):
            store.forget(self.factory, "build-server", person="", persona="it")
        got = store.forget(self.factory, "build-server", person="Aino", persona="it")
        self.assertEqual(got["events"], 1)
        self.assertEqual(store.read(self.factory, "build-server", now=now), [])
        logged = own.ledger().of_kind(store.FORGOTTEN)[-1]["event"]["payload"]
        self.assertEqual(logged, {"machine": "build-server", "events": 1, "person": "Aino", "persona": "it"})
