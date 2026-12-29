"""FR-L3: signed and anchored ledger heads. Someone with file access rewrites the whole ledger and recomputes every
hash, so the chain is consistent again; an anchor made before the rewrite catches it, a signed anchor catches a
rewrite of the anchors too, and a witness catches a rewrite of everything on the machine. Anchoring never fires
inside an all-or-nothing change, and an anchor put off is made at the next append."""

import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from kernel import journal, ledger_anchor, pack_sign
from kernel.ledger import canonical_json, event_hash
from kernel.ledgerstore import LedgerStore

NO_ENV = {ledger_anchor.KEY_ENV: "", ledger_anchor.WITNESS_ENV: "", ledger_anchor.PUBLIC_ENV: "",
          ledger_anchor.EVERY_ENV: ""}


def rewrite_whole_chain(store: LedgerStore, seq: int, payload: dict) -> None:
    """What an attacker with file access does: change one record and recompute every hash after it."""
    recs = store.records()
    recs[seq]["event"]["payload"] = payload
    prev = None
    lines = []
    for r in recs:
        r["prev"] = prev
        r["hash"] = event_hash(r["seq"], r["event"], prev)
        prev = r["hash"]
        lines.append(canonical_json(r))
    store.path.write_text("\n".join(lines) + "\n", encoding="utf-8")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        env = mock.patch.dict(os.environ, NO_ENV)
        env.start()
        self.addCleanup(env.stop)
        (self.tmp / "proj").mkdir()
        self.store = LedgerStore(self.tmp / "proj" / "ledger.jsonl")
        for i in range(5):
            self.store.append("decided", {"n": i, "by": "Ada"})


class AnchorTest(Base):
    def test_FR_L3_AC_1_a_whole_chain_rewrite_after_an_anchor_is_detected(self):
        ledger_anchor.anchor(self.store)
        self.assertTrue(ledger_anchor.check(self.store)["intact"])
        rewrite_whole_chain(self.store, 2, {"n": 2, "by": "Mallory"})
        self.assertTrue(self.store.verify().intact)                  # the chain alone is fooled
        said = ledger_anchor.check(self.store)
        self.assertFalse(said["intact"])
        self.assertTrue(any("rewritten" in p for p in said["problems"]), said["problems"])

    def test_FR_L3_AC_1_records_removed_after_an_anchor_are_detected(self):
        ledger_anchor.anchor(self.store)
        lines = self.store.path.read_text(encoding="utf-8").splitlines()[:3]
        self.store.path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        self.assertTrue(any("removed" in p for p in ledger_anchor.check(self.store)["problems"]))

    def test_FR_L3_AC_2_anchoring_the_same_head_twice_adds_nothing_and_a_new_head_chains(self):
        first = ledger_anchor.anchor(self.store)
        self.assertFalse(ledger_anchor.anchor(self.store)["new"])
        self.store.append("decided", {"n": 9})
        second = ledger_anchor.anchor(self.store)["anchor"]
        self.assertEqual(second["prev_anchor"], first["anchor"]["digest"])
        said = ledger_anchor.check(self.store)
        self.assertEqual((said["anchors"], said["unanchored_records"]), (2, 0))

    def test_FR_L3_AC_2_an_edited_or_removed_anchor_is_detected(self):
        ledger_anchor.anchor(self.store)
        self.store.append("decided", {"n": 9})
        ledger_anchor.anchor(self.store)
        path = ledger_anchor.anchors_path(self.store.path)
        lines = path.read_text(encoding="utf-8").splitlines()
        path.write_text(lines[1] + "\n", encoding="utf-8")            # the first anchor removed
        self.assertTrue(any("removed or reordered" in p for p in ledger_anchor.check(self.store)["problems"]))

    def test_FR_L3_AC_3_a_broken_ledger_is_never_anchored_and_an_empty_one_says_so(self):
        with open(self.store.path, "a", encoding="utf-8") as fh:
            fh.write("not json\n")
        with self.assertRaisesRegex(ValueError, "broken"):
            ledger_anchor.anchor(self.store)
        empty = LedgerStore(self.tmp / "proj" / "empty.jsonl")
        with self.assertRaisesRegex(ValueError, "empty"):
            ledger_anchor.anchor(empty)

    def test_FR_L3_AC_4_check_says_what_it_protects_against(self):
        self.assertIn("not detected", ledger_anchor.check(self.store)["protects"])
        ledger_anchor.anchor(self.store)
        self.assertIn("leaves its anchors alone", ledger_anchor.check(self.store)["protects"])


class WitnessTest(Base):
    def test_FR_L3_AC_5_a_witness_catches_a_rewrite_of_the_ledger_and_its_anchors(self):
        witness = self.tmp / "elsewhere"
        done = ledger_anchor.anchor(self.store, witnesses=[witness])
        self.assertEqual(len(done["witnessed"]), 1)
        self.assertTrue(ledger_anchor.witness_file(witness, self.store.path).exists())   # a file per ledger
        rewrite_whole_chain(self.store, 1, {"n": 1, "by": "Mallory"})
        ledger_anchor.anchors_path(self.store.path).unlink()               # and the local anchors removed
        said = ledger_anchor.check(self.store, witnesses=[witness])
        self.assertFalse(said["intact"])
        self.assertTrue(any("witness" in p and "rewritten" in p for p in said["problems"]), said["problems"])
        self.assertTrue(any("gone from beside the ledger" in p for p in said["problems"]))

    def test_FR_L3_AC_5_an_unreachable_witness_is_said_and_the_local_anchor_stands(self):
        blocker = self.tmp / "a-file"
        blocker.write_text("x", encoding="utf-8")
        done = ledger_anchor.anchor(self.store, witnesses=[blocker / "sub"])     # a folder under a file: unwritable
        self.assertTrue(done["new"])
        self.assertEqual(len(done["witness_failed"]), 1)
        self.assertEqual(ledger_anchor.check(self.store)["anchors"], 1)

    def test_FR_L3_AC_5_adding_a_witness_after_local_anchors_seeds_prior_anchors(self):
        witness = self.tmp / "later"
        first = ledger_anchor.anchor(self.store)
        self.store.append("decided", {"n": 9})
        second = ledger_anchor.anchor(self.store, witnesses=[witness])
        self.assertEqual(len(second["witnessed"]), 1)
        said = ledger_anchor.check(self.store, witnesses=[witness])
        self.assertTrue(said["intact"], said["problems"])
        self.assertEqual(said["witnesses"][0]["anchors"], 2)
        entries = [json.loads(ln) for ln in ledger_anchor.witness_file(witness, self.store.path).read_text(
            encoding="utf-8").splitlines()]
        self.assertEqual([e["digest"] for e in entries], [first["anchor"]["digest"], second["anchor"]["digest"]])

    def test_FR_L3_AC_5_adding_a_witness_when_head_is_already_anchored_seeds_it(self):
        witness = self.tmp / "later-same-head"
        first = ledger_anchor.anchor(self.store)
        again = ledger_anchor.anchor(self.store, witnesses=[witness])
        self.assertFalse(again["new"])
        self.assertEqual(len(again["witnessed"]), 1)
        said = ledger_anchor.check(self.store, witnesses=[witness])
        self.assertTrue(said["intact"], said["problems"])
        self.assertEqual(said["witnesses"][0]["anchors"], 1)
        entry = json.loads(ledger_anchor.witness_file(witness, self.store.path).read_text(encoding="utf-8").strip())
        self.assertEqual(entry["digest"], first["anchor"]["digest"])


class ReviewFindingsTest(Base):
    """What the independent review of FR-L3 found, each held."""

    def test_FR_L3_AC_9_a_rewrite_from_the_first_record_is_named_by_the_witness(self):
        witness = self.tmp / "w"
        ledger_anchor.anchor(self.store, witnesses=[witness])
        rewrite_whole_chain(self.store, 0, {"n": 0, "by": "Mallory"})
        ledger_anchor.anchors_path(self.store.path).unlink()
        said = ledger_anchor.check(self.store, witnesses=[witness])
        self.assertTrue(any("rewritten from its first record" in p for p in said["problems"]), said["problems"])

    def test_FR_L3_AC_9_two_projects_with_one_id_in_two_homes_never_share_a_witness_file(self):
        other_home = self.tmp / "home2" / "proj"
        other_home.mkdir(parents=True)
        other = LedgerStore(other_home / "ledger.jsonl")
        other.append("decided", {"n": "something else"})
        witness = self.tmp / "shared"
        ledger_anchor.anchor(self.store, witnesses=[witness])
        ledger_anchor.anchor(other, witnesses=[witness])
        self.assertNotEqual(ledger_anchor.witness_file(witness, self.store.path),
                            ledger_anchor.witness_file(witness, other.path))
        self.assertTrue(ledger_anchor.check(self.store, witnesses=[witness])["intact"])
        self.assertTrue(ledger_anchor.check(other, witnesses=[witness])["intact"])

    def test_FR_L3_AC_9_a_tampered_sequence_number_is_reported_never_a_crash(self):
        ledger_anchor.anchor(self.store)
        path = ledger_anchor.anchors_path(self.store.path)
        entry = json.loads(path.read_text(encoding="utf-8"))
        entry["seq"] = "4"
        path.write_text(canonical_json(entry) + "\n", encoding="utf-8")
        said = ledger_anchor.check(self.store)
        self.assertFalse(said["intact"])
        self.assertTrue(any("without a sequence number" in p for p in said["problems"]), said["problems"])

    def test_FR_L3_AC_9_anchors_removed_where_anchoring_is_expected_are_said(self):
        ledger_anchor.anchor(self.store, witnesses=[self.tmp / "w"])
        ledger_anchor.anchors_path(self.store.path).unlink()
        with mock.patch.dict(os.environ, {ledger_anchor.WITNESS_ENV: str(self.tmp / "w2")}):
            said = ledger_anchor.check(self.store)
        self.assertTrue(any("anchors were removed" in p for p in said["problems"]), said["problems"])

    def test_FR_L3_AC_9_anchors_made_at_once_from_two_threads_keep_one_chain(self):
        import threading

        def anchor_after_append(i: int) -> None:
            self.store.append("decided", {"t": i})
            with contextlib.suppress(ValueError):
                ledger_anchor.anchor(self.store)

        threads = [threading.Thread(target=anchor_after_append, args=(i,)) for i in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        ledger_anchor.anchor(self.store)
        self.assertTrue(ledger_anchor.check(self.store)["intact"], ledger_anchor.check(self.store)["problems"])

    def test_FR_L3_AC_9_a_signing_timeout_never_fails_the_write(self):
        import subprocess

        with mock.patch.dict(os.environ, {ledger_anchor.KEY_ENV: str(self.tmp / "k.pem"), ledger_anchor.EVERY_ENV: "1"}), \
                mock.patch.object(ledger_anchor.pack_sign, "sign", side_effect=subprocess.TimeoutExpired("openssl", 10)):
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                record = self.store.append("decided", {"n": 99})
        self.assertEqual(record["seq"], 5)
        self.assertIn("automatic ledger anchor failed", err.getvalue())


@unittest.skipUnless(pack_sign.openssl_path(), "openssl is not installed")
class SignedTest(Base):
    def test_FR_L3_AC_6_a_signed_anchor_catches_a_rewrite_of_the_anchors_without_the_key(self):
        priv, pub = self.tmp / "keys" / "anchor.pem", self.tmp / "keys" / "anchor.pub.pem"
        pack_sign.generate_keypair(priv, pub)
        ledger_anchor.anchor(self.store, key=priv)
        self.assertTrue(ledger_anchor.check(self.store, public_key=pub)["intact"])
        # The attacker rewrites the ledger, then re-anchors it without the key: the forged anchor is unsigned.
        rewrite_whole_chain(self.store, 0, {"n": 0, "by": "Mallory"})
        ledger_anchor.anchors_path(self.store.path).unlink()
        ledger_anchor.anchor(self.store)
        said = ledger_anchor.check(self.store, public_key=pub)
        self.assertFalse(said["intact"])
        self.assertTrue(any("not signed" in p for p in said["problems"]), said["problems"])
        self.assertIn("without the private key", said["protects"])
        self.assertIn("only a witness off this machine catches that", said["protects"])

    def test_FR_L3_AC_6_a_signature_over_a_changed_anchor_does_not_verify(self):
        priv, pub = self.tmp / "k" / "a.pem", self.tmp / "k" / "a.pub.pem"
        pack_sign.generate_keypair(priv, pub)
        ledger_anchor.anchor(self.store, key=priv)
        path = ledger_anchor.anchors_path(self.store.path)
        entry = json.loads(path.read_text(encoding="utf-8"))
        rewrite_whole_chain(self.store, 3, {"n": 3, "by": "Mallory"})
        entry["hash"] = self.store.head()["hash"]                      # point the anchor at the forged head
        entry["seq"] = self.store.head()["seq"]
        entry["digest"] = pack_sign.digest({k: entry.get(k) for k in ledger_anchor.BODY_KEYS})
        path.write_text(canonical_json(entry) + "\n", encoding="utf-8")
        said = ledger_anchor.check(self.store, public_key=pub)
        self.assertTrue(any("does not verify" in p for p in said["problems"]), said["problems"])


class AutoTest(Base):
    def test_FR_L3_AC_7_without_a_key_or_witness_nothing_is_anchored_automatically(self):
        for i in range(60):
            self.store.append("decided", {"n": i})
        self.assertEqual(ledger_anchor.anchors(self.store), [])

    def test_FR_L3_AC_7_with_a_witness_the_ledger_anchors_itself_every_n_records(self):
        witness = self.tmp / "w"
        with mock.patch.dict(os.environ, {ledger_anchor.WITNESS_ENV: str(witness), ledger_anchor.EVERY_ENV: "4"}):
            for i in range(8):
                self.store.append("decided", {"n": i})
        # setUp wrote records 0-4 with nothing configured; from then on, an anchor once 4 records are unanchored
        self.assertEqual([a["seq"] for a in ledger_anchor.anchors(self.store)], [5, 9])
        self.assertTrue(ledger_anchor.check(self.store, witnesses=[witness])["intact"])

    def test_FR_L3_AC_7_no_automatic_anchor_inside_a_change_and_the_next_append_catches_up(self):
        witness = self.tmp / "w"
        with mock.patch.dict(os.environ, {ledger_anchor.WITNESS_ENV: str(witness), ledger_anchor.EVERY_ENV: "2"}):
            with journal.all_or_nothing():
                for i in range(4):
                    self.store.append("decided", {"n": i})
            self.assertEqual(ledger_anchor.anchors(self.store), [])
            self.store.append("decided", {"n": 99})
        self.assertEqual([a["seq"] for a in ledger_anchor.anchors(self.store)], [self.store.head()["seq"]])


class CliTest(Base):
    def test_FR_L3_AC_8_rihmasto_ledger_anchor_and_check(self):
        from kernel import ledger_anchor_cli

        class P:
            def __init__(s, store):
                s._store = store

            def ledger(s):
                return s._store

        class F:
            def project(s, pid):
                if pid != "proj":
                    raise KeyError(f"no project {pid}")
                return P(self.store)

        shown = []
        run = ledger_anchor_cli.handlers(shown.append)
        args = mock.Mock(pid="proj", key=None, witness=None, person="Ada", public_key=None)
        self.assertEqual(run["ledger anchor"](F(), args), 0)
        self.assertEqual(run["ledger check"](F(), args), 0)
        self.assertTrue(shown[-1]["intact"])
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(run["ledger check"](F(), mock.Mock(pid="nope", public_key=None, witness=None)), 2)
        self.assertIn("no project nope", err.getvalue())


if __name__ == "__main__":
    unittest.main()
