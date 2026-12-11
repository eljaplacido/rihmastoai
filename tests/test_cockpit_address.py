"""The address others use to open the cockpit (FR-RMT1): links made on the host point at the configured address, a
loopback-only address says so with the walkthrough, the address is signed, https only and ledgered, Ask Rihma answers
"open Rihmasto on my phone" with the real source and the next step, the walkthrough's steps follow the real state, and
no token reaches any ledger. Invented fixtures; the network is a stand-in."""

from __future__ import annotations

import io
import sys
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import cockpit_address as address  # noqa: E402
from kernel import cockpit_address_steps as walk  # noqa: E402
from kernel import hitl, hitl_send, relay, remote_access_chat, teams  # noqa: E402
from kernel.canon import DecisionRefused  # noqa: E402
from kernel.learn import factory_project  # noqa: E402

DEV = {"person": "Aino Example", "persona": "developer"}
FRONT = "https://cockpit.example.test"
SHARER = {"person": "Aino Example", "persona": "product_owner"}


class FakeResponse(io.BytesIO):
    def __init__(self, status: int, body: bytes):
        super().__init__(body)
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def opener_of(status: int, body: bytes):
    def send(req, timeout):
        if status >= 400:
            raise urllib.error.HTTPError(req.full_url, status, "refused", {}, io.BytesIO(body))
        return FakeResponse(status, body)
    return send


class AddressKernelTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        address.served(None, None)
        self.addCleanup(address.served, None, None)

    def test_FR_RMT1_AC_3_the_address_is_signed_https_only_and_ledgered(self):
        for bad in ("http://cockpit.example.test", "https://cockpit.example.test/x", "https://a@cockpit.example.test",
                    "https://cockpit.example.test/?token=abc", "https://cockpit.example.test/#k=abc",
                    "https://127.0.0.1:8787", "ftp://cockpit.example.test", "https://",
                    "https://10.0.0.5", "https://192.168.1.20:8443", "https://169.254.169.254", "https://[fe80::1]",
                    "https://[::ffff:127.0.0.1]", "https://0.0.0.0"):     # a private or link-local literal: no front
            with self.assertRaises(ValueError, msg=bad):
                address.set_address(self.factory, bad, **DEV)
        with self.assertRaises(DecisionRefused):
            address.set_address(self.factory, FRONT, person="", persona="developer")
        with self.assertRaises(DecisionRefused):
            address.set_address(self.factory, FRONT, person="Aino Example", persona="end_user")
        teams.create(self.factory, "Platform", person="Aino Example", persona="it")     # a team: IT alone
        with self.assertRaises(DecisionRefused):
            address.set_address(self.factory, FRONT, **DEV)
        out = address.set_address(self.factory, FRONT + "/", person="Aino Example", persona="it",
                                  reason="our tailnet front")
        self.assertEqual((out["url"], out["saved"]), (FRONT, True))
        self.assertEqual(address.stored(self.factory), FRONT)
        rows = [r["event"]["payload"] for r in factory_project(self.factory).ledger().of_kind(address.SET_KIND)]
        self.assertEqual(rows, [{"before": None, "after": FRONT, "by": "Aino Example", "persona": "it",
                                 "reason": "our tailnet front"}])
        self.assertFalse(address.set_address(self.factory, FRONT, person="Aino Example", persona="it")["saved"])
        address.set_address(self.factory, "", person="Aino Example", persona="it")
        self.assertIsNone(address.stored(self.factory))

    def test_FR_RMT1_AC_1_the_precedence_of_where_links_point(self):
        here = "http://127.0.0.1:8787"
        now = address.reachable(self.factory, None, here)
        self.assertEqual((now["url"], now["source"], now["reachable_elsewhere"]), (here, "request", False))
        address.served(None, 8790)
        custom = address.reachable(self.factory, None)
        self.assertEqual((custom["url"], custom["source"]), ("http://127.0.0.1:8790", "request"))
        address.served(None, None)
        hitl.settings(self.factory)
        with mock.patch.object(address, "_link_base", return_value="https://reviewers.example.test"):
            self.assertEqual(address.reachable(self.factory, None, here)["source"], "link_base")
        with mock.patch.object(address, "_relay", return_value="https://relay-front.example.test"):
            self.assertEqual(address.reachable(self.factory, None, here)["source"], "relay")
            address.set_address(self.factory, FRONT, **DEV)
            now = address.reachable(self.factory, None, here)
            self.assertEqual((now["url"], now["source"], now["reachable_elsewhere"]), (FRONT, "home", True))
            self.assertEqual(address.reachable(self.factory, "https://front.example.test", here)["source"],
                             "public_origin")
        self.assertEqual(hitl_send.cockpit_for(self.factory, here), FRONT)         # a notice's link back
        cfg = relay.config(self.factory)
        self.assertEqual(cfg["cockpit"], "http://127.0.0.1:8787")                   # the relay's left as it was

    def test_FR_RMT1_AC_6_the_walkthrough_follows_the_real_state(self):
        d = walk.steps(self.factory, None, "http://127.0.0.1:8787", 8787)
        states = {s["id"]: s["state"] for s in d["steps"]}
        self.assertEqual(states, {"here": "done", "devices": "todo", "teammate": "todo", "tunnel": "fallback"})
        self.assertEqual(d["next"], "devices")
        devices = next(s for s in d["steps"] if s["id"] == "devices")
        self.assertIn("tailscale serve --bg http://127.0.0.1:8787", devices["commands"])
        self.assertIn("ssh -L 8787:127.0.0.1:8787 <this host>", d["steps"][3]["commands"])
        address.set_address(self.factory, FRONT, **DEV)
        d = walk.steps(self.factory, None, "http://127.0.0.1:8787", 8787)
        self.assertEqual({s["id"]: s["state"] for s in d["steps"]}["devices"], "restart")
        self.assertIn(f"--public-origin {FRONT}", " ".join(d["steps"][1]["commands"]))
        d = walk.steps(self.factory, FRONT, "http://127.0.0.1:8787", 8787)
        self.assertEqual({s["id"]: s["state"] for s in d["steps"]}["devices"], "done")
        self.assertEqual(d["next"], "teammate")
        ok = walk.test(FRONT, opener=opener_of(200, b"<html><title>Rihmasto cockpit</title></html>"))
        self.assertEqual((ok["ok"], ok["is_cockpit"]), (True, True))
        refused = walk.test(FRONT, opener=opener_of(403, b'{"error": "open the cockpit at http://127.0.0.1:8787/"}'))
        self.assertFalse(refused["ok"])
        self.assertIn(f"--public-origin {FRONT}", refused["says"])

        def down(req, timeout):
            raise urllib.error.URLError("name not known")
        self.assertIn("does not answer", walk.test(FRONT, opener=down)["says"])
        with self.assertRaises(ValueError):
            walk.test("http://cockpit.example.test")

    def test_FR_RMT1_AC_4_ask_rihma_answers_with_the_real_source_and_the_next_step(self):
        from kernel import assistant

        out = assistant.ask(self.factory, "Open Rihmasto on my phone", persona="developer")
        self.assertEqual((out["by"], out["matches"]), ("rule", ["reach_address"]))
        self.assertIn("http://127.0.0.1:8787", out["answer"])
        self.assertIn("opens only on this machine", out["answer"])
        self.assertIn("Next: your own devices", out["answer"])
        self.assertIn("tailscale serve", out["steps"][0]["text"])
        self.assertEqual(out["navigate"], {"route": "#/settings", "control": "reach_address"})
        said = remote_access_chat.answer(self.factory, f"set the address others use to {FRONT}", None, "developer")
        prop = said["propose"][0]
        self.assertEqual((prop["action"], prop["args"]["url"]), ("reach_address_set", FRONT))
        self.assertIn("--public-origin", said["answer"])
        self.assertIsNone(address.stored(self.factory))                                   # asking writes nothing
        refused = remote_access_chat.answer(self.factory, f"set the address others use to {FRONT}", None, "end_user")
        self.assertEqual(refused["propose"], [])
        address.set_address(self.factory, FRONT, **DEV)
        why = remote_access_chat.answer(self.factory, "why does my link say 127.0.0.1?", None, "developer")
        self.assertIn(FRONT, why["answer"])
        self.assertIn("the address others use", why["answer"])
        self.assertIn("Others can open them", why["answer"])
        for other in ("run the tests on another machine", "test connection to the build server",
                      "ask the agent on my laptop"):
            self.assertIsNone(remote_access_chat.asks(other), other)


class AddressRouteTest(CockpitTestCase):
    def setUp(self):
        super().setUp()
        address.served(None, None)
        self.addCleanup(address.served, None, None)
        self.p = self.new(title="Tool loans")

    def observe_link(self):
        body = {"scope": "project", "project": self.p.pid, "hours": 1, "guest": "Maria Example", **SHARER}
        status, out, _ = self.call("POST", "/api/observe/links", body)
        self.assertEqual(status, 201, out)
        return out

    def hitl_link(self):
        hitl.ask(self.p, text="May we keep loan history for two years?", kind="decision", family="legal",
                 options=["Yes", "No"], person="Aino Example", persona="business_owner")
        body = {"name": "Maria Example", "role": "External legal counsel", "asks": ["HQ-001"],
                "person": "Aino Example", "persona": "business_owner"}
        status, out, _ = self.call("POST", f"/api/projects/{self.p.pid}/hitl/links", body)
        self.assertEqual(status, 201, out)
        return out

    def test_FR_RMT1_AC_2_a_loopback_only_link_says_so_with_the_walkthrough(self):
        out = self.observe_link()
        self.assertTrue(out["url"].startswith(self.origin + "/"))
        self.assertEqual(out["reach"]["local_only"], True)
        self.assertEqual((out["reach"]["route"], out["reach"]["control"]), ("#/settings", "reach_address"))
        self.assertIn("opens only on this machine", out["said"])
        link = self.hitl_link()
        self.assertIn("opens only on this machine", link["reach"]["says"])
        status, d, _ = self.call("GET", "/api/reach/address")
        self.assertEqual(status, 200, d)
        self.assertEqual((d["source"], d["reachable_elsewhere"], d["next"]), ("request", False, "devices"))

    def test_FR_RMT1_AC_1_links_made_on_the_host_use_the_configured_address(self):
        status, out, _ = self.call("POST", "/api/reach/address", {"url": "http://cockpit.example.test", **DEV})
        self.assertEqual(status, 400, out)
        status, out, _ = self.call("POST", "/api/reach/address", {"url": FRONT, "person": "Aino Example",
                                                                  "persona": "end_user"})
        self.assertEqual(status, 403, out)
        status, out, _ = self.call("POST", "/api/reach/address", {"url": FRONT, **DEV})
        self.assertEqual(status, 200, out)
        self.assertEqual((out["url"], out["source"], out["next"]), (FRONT, "home", "devices"))
        shared = self.observe_link()
        self.assertTrue(shared["url"].startswith(FRONT + "/"), shared["url"])
        self.assertNotIn("reach", shared)
        link = self.hitl_link()
        self.assertTrue(link["url"].startswith(FRONT + "/"), link["url"])
        self.assertNotIn("warning", link)
        self.server.public_origin = "https://front.example.test"                    # the cockpit's own front wins
        self.assertTrue(self.observe_link()["url"].startswith("https://front.example.test/"))
        self.server.public_origin = None
        self.server.address_opener = opener_of(200, b"<title>Rihmasto cockpit</title>")
        status, tested, _ = self.call("POST", "/api/reach/address/test", DEV)
        self.assertEqual((status, tested["ok"], tested["url"]), (200, True, FRONT))

    def test_FR_RMT1_AC_3_only_those_who_set_the_address_test_another_one(self):
        asked = []

        def send(req, timeout):
            asked.append(req.full_url)
            return FakeResponse(200, b"<title>Rihmasto cockpit</title>")
        self.server.address_opener = send
        self.call("POST", "/api/reach/address", {"url": FRONT, **DEV})
        other = {"url": "https://internal.example.test", "person": "Aino Example", "persona": "end_user"}
        status, out, _ = self.call("POST", "/api/reach/address/test", other)
        self.assertEqual(status, 403, out)
        status, out, _ = self.call("POST", "/api/reach/address/test", {"url": "https://internal.example.test"})
        self.assertEqual(status, 403, out)                                     # nobody named: not another address
        self.assertEqual(asked, [])                                            # nothing was fetched for them
        for body in ({"person": "Aino Example", "persona": "end_user"}, {"url": FRONT}, {}):
            status, out, _ = self.call("POST", "/api/reach/address/test", body)   # the saved one: anyone
            self.assertEqual((status, out["url"]), (200, FRONT), body)
        status, out, _ = self.call("POST", "/api/reach/address/test", {"url": "https://other.example.test", **DEV})
        self.assertEqual((status, out["url"]), (200, "https://other.example.test"))   # the editor tests a new one
        status, out, _ = self.call("POST", "/api/reach/address/test", {"url": "https://169.254.169.254", **DEV})
        self.assertEqual(status, 400, out)
        self.assertEqual(asked, [FRONT + "/"] * 3 + ["https://other.example.test/"])

    def test_FR_RMT1_AC_3_the_test_follows_no_redirect(self):
        import urllib.request

        req = urllib.request.Request(FRONT + "/")
        self.assertIsNone(walk.NoRedirect().redirect_request(req, None, 302, "Found", {}, "https://elsewhere.test/"))
        moved = walk.test(FRONT, opener=opener_of(302, b"moved"))
        self.assertEqual((moved["ok"], moved["status"], moved["is_cockpit"]), (False, 302, False))
        self.assertIn("redirect", moved["says"])

    def test_FR_RMT1_AC_5_no_token_appears_in_any_ledger(self):
        self.call("POST", "/api/reach/address", {"url": FRONT, **DEV})
        tokens = [self.observe_link()["url"].split("#", 1)[1], self.hitl_link()["url"].rsplit("#", 1)[-1]]
        tokens = [t.split("=", 1)[-1] for t in tokens]
        self.assertTrue(all(len(t) > 12 for t in tokens), tokens)
        for path in self.factory.home.rglob("*.jsonl"):
            text = path.read_text(encoding="utf-8")
            for token in tokens:
                self.assertNotIn(token, text, path)
        rows = [r["event"]["payload"] for r in factory_project(self.factory).ledger().of_kind(address.SET_KIND)]
        self.assertEqual(rows[-1]["after"], FRONT)                                  # an origin: no path, no query


if __name__ == "__main__":
    unittest.main()
