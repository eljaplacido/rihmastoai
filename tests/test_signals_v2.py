"""The signal record, version 2 (FR-SIG1-AC-10): a signal carries its project, its kind and its voice from the start.

A caller that knows the project (a doorbell bound to it, a website chat made for it, a check failing on it) files the
signal there, so it counts on that project's Square at once (its stream, volume and flow) and its triage routes there
without matching words. End users' free text is masked when it arrives; an old ``signals.json`` reads the same.
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import embeds, hooks, signal_record, signal_themes, signal_view, signals  # noqa: E402
from kernel.checks import store as check_store  # noqa: E402
from kernel.hooks import sign_standard  # noqa: E402

IT = {"person": "Ilkka Example", "persona": "it"}
KEY = b"signal-v2-test-signing-key-012345"
SECRET = "whsec_" + __import__("base64").b64encode(KEY).decode("ascii")


class SignalV2Case(FactoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.shop = self.factory.new_project("Bike shop", mode="assume", maturity="demo", profile="web_service")
        self.other = self.factory.new_project("Ferry timetable", mode="assume", maturity="demo",
                                              profile="web_service")

    def held(self, pid: str) -> list[dict]:
        return [r for r in signal_themes.records(self.factory.project(pid)) if r["source"] == "held"]


class RecordTest(SignalV2Case):
    def test_FR_SIG1_AC_10_a_signal_carries_its_project_kind_and_voice(self) -> None:
        s = signals.receive(self.factory, "The checkout button does nothing on a phone", channel="form",
                            source="the shop's contact form", project=self.shop.pid, kind="bug", voice="customer",
                            ext={"system": "form", "url": "https://shop.example.invalid/contact", "junk": "x"})
        self.assertEqual((s["project"], s["kind"], s["voice"]), (self.shop.pid, "bug", "customer"))
        self.assertEqual(s["ext"], {"system": "form", "url": "https://shop.example.invalid/contact"})
        sq = signal_view.square(self.factory, self.shop.pid)
        self.assertIn(f"held:{s['id']}", [r["ref"] for r in sq["stream"]])
        self.assertEqual(sq["flow"]["steps"][0]["count"], 1)               # arrived, on this project's flow
        self.assertEqual(sum(sq["volume"]["series"]["people"]), 1)        # this week's volume, a form is people
        self.assertEqual(signal_view.square(self.factory, self.other.pid)["stream"], [])   # never on another
        self.assertEqual(signals.square(self.factory)["signals"]["projects"], {self.shop.pid: {"new": 1, "total": 1}})
        rec = self.factory.project("_factory").ledger().of_kind("signal_received")[-1]["event"]["payload"]
        self.assertEqual((rec["project"], rec["kind"]), (self.shop.pid, "bug"))

    def test_FR_SIG1_AC_10_an_old_signals_file_reads_with_the_new_defaults(self) -> None:
        signals.receive(self.factory, "seed", channel="manual", source="a call")   # the factory's canon exists
        path = self.factory.project("_factory").path("signals.json")
        old = [{"id": f"S-00{n}", "text": f"old need {n}", "channel": ch, "source": "a call", "person": None,
                "persona": per, "ref": None, "state": "new", "at": "2026-11-01T10:00:00Z", "routed_to": None}
               for n, ch, per in ((1, "manual", None), (2, "monitoring", None), (3, "chat", "end_user"))]
        path.write_text(json.dumps(old), encoding="utf-8")
        got = signals.signals(self.factory)
        self.assertEqual([(s["project"], s["kind"], s["voice"], s["ext"], s["masked"]) for s in got],
                         [(None, "need", "person", {}, False), (None, "need", "machine", {}, False),
                          (None, "need", "customer", {}, False)])

    def test_FR_SIG1_AC_10_end_users_text_is_masked_where_they_type_freely(self) -> None:
        said = "Mail me at a.person@example.com or call +358 40 123 4567 about order 2026-11-20"
        for channel in ("embed", "webhook", "telegram"):
            s = signals.receive(self.factory, said, channel=channel, source="a test", project=self.shop.pid)
            self.assertTrue(s["masked"], channel)
            self.assertNotIn("a.person@example.com", s["text"])
            self.assertNotIn("123 4567", s["text"])
            self.assertIn("2026-11-20", s["text"])                          # a date is not a phone number
        plain = signals.receive(self.factory, said, channel="manual", source="a call")
        self.assertFalse(plain["masked"])                                   # a person typed it in: kept as said

    def test_FR_SIG1_AC_10_an_archived_project_or_an_unknown_kind_is_refused(self) -> None:
        self.other.update_meta(archived={"by": "Aino", "persona": "product_owner", "at": "x", "reason": "done"})
        before = signals.signals(self.factory)
        with self.assertRaises(ValueError) as caught:
            signals.receive(self.factory, "a need", channel="manual", source="a call", project=self.other.pid)
        self.assertIn("archived", str(caught.exception))
        with self.assertRaises(ValueError):
            signals.receive(self.factory, "a need", channel="manual", source="a call", kind="rumour")
        with self.assertRaises(ValueError):
            signals.receive(self.factory, "a need", channel="manual", source="a call", project="no-such-project")
        self.assertEqual(signals.signals(self.factory), before)

    def test_FR_SIG1_AC_10_triage_routes_by_its_project_without_matching_words(self) -> None:
        s = signals.receive(self.factory, "Nothing in these words names any project", channel="manual",
                            source="a call", project=self.other.pid)
        out = signals.triage(self.factory, s["id"])
        self.assertEqual((out["state"], out["routed_to"]["project"]), ("routed", self.other.pid))
        held = self.held(self.other.pid)
        self.assertEqual((held[0]["status"], held[0]["card"]), ("open", out["routed_to"]["card"]))


class CallersTest(SignalV2Case):
    def test_FR_SIG1_AC_10_a_webhook_source_bound_to_one_project_files_its_signal_there(self) -> None:
        hooks.add_source(self.factory, "shopping", scheme="standard", secret_env="HOOK_SHOP", becomes="signal",
                         bind=[self.shop.pid], **IT)
        body = json.dumps({"type": "order.failed", "ref": "orders:991"}).encode("utf-8")
        stamp = int(self.clock.now().timestamp())
        headers = {"webhook-id": "msg_1", "webhook-timestamp": str(stamp),
                   "webhook-signature": sign_standard(KEY, "msg_1", stamp, body)}
        out = hooks.receive(self.factory, "shopping", headers, body, environ={"HOOK_SHOP": SECRET})
        s = next(x for x in signals.signals(self.factory) if x["id"] == out["signal"])
        self.assertEqual((s["project"], s["channel"], s["voice"]), (self.shop.pid, "webhook", "machine"))
        self.assertEqual(s["ext"]["ref"], "orders:991")
        self.assertIn(f"held:{s['id']}", [r["ref"] for r in self.held(self.shop.pid)])

    def test_FR_SIG1_AC_10_an_embed_made_for_a_project_files_its_need_there(self) -> None:
        e = embeds.create(self.factory, kind="need", origins=["https://shop.example.invalid"], person="Aino Example",
                          persona="product_owner", project_id=self.shop.pid, label="shop chat")
        out = embeds.converse(self.factory, e["id"], e["key"], "https://shop.example.invalid",
                              [{"role": "person", "text": "Please add gift cards, write to me at x.y@example.com"}])
        s = next(x for x in signals.signals(self.factory) if x["id"] == out["filed"]["id"])
        self.assertEqual((s["project"], s["voice"], s["kind"], s["masked"]), (self.shop.pid, "customer", "need", True))
        self.assertNotIn("x.y@example.com", s["text"])

    def test_FR_SIG1_AC_10_a_failing_check_files_its_signal_on_its_project(self) -> None:
        entry = {"by": {"person": "Aino Example", "persona": "developer"}, "on_fail": ["signal"]}
        done = check_store._on_fail(self.shop, "http_ok", entry, {"verdict": "failed", "summary": "503"}, "passed")
        self.assertEqual(done, ["signal"])
        s = signals.signals(self.factory)[-1]
        self.assertEqual((s["project"], s["voice"], s["kind"]), (self.shop.pid, "machine", "error"))
        held = self.held(self.shop.pid)
        self.assertEqual(held[0]["family"], signal_record.CHANNEL_FAMILY["monitoring"])

    def test_FR_SIG1_AC_10_mcp_signal_accepts_an_optional_project(self) -> None:
        from mcp.server import RihmaMCP

        srv = RihmaMCP(self.factory, person="Aino Example", persona="developer", lanes_root=self.tmp / "no-lanes")
        out = srv.tool_signal("Add barcode lookup on the shelf page", "code review", project=self.shop.pid)
        self.assertEqual(out["project"], self.shop.pid)
        s = next(x for x in signals.signals(self.factory) if x["id"] == out["signal"])
        self.assertEqual(s["project"], self.shop.pid)


if __name__ == "__main__":
    unittest.main()
