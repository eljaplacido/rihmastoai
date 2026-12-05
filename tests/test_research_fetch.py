"""External research fetches cited public sources (M-014, FR-RSH1): fixed fetch rules against a loopback fixture server,
change detection, not measured on failure, the confidential refusal, a model's references kept within the fetched set,
the scheduled automation, Ask Rihma by rule, and the platform-wide catalogue. Invented fixtures; nothing leaves this
machine."""

from __future__ import annotations

import http.server
import json
import os
import sys
import threading
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import research, research_auto, research_chat  # noqa: E402
from kernel import research_sources as rs  # noqa: E402
from kernel.store import REPO_ROOT  # noqa: E402


def atom(*titles: str) -> bytes:
    entries = "".join(f"<entry><title>{t}</title><updated>2026-12-0{i + 1}T00:00:00Z</updated>"
                      f"<link href=\"https://example.org/notes/{t.split()[0]}\"/></entry>"
                      for i, t in enumerate(titles))
    return (f'<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom"><title>Example notes</title>{entries}'
            "</feed>").encode()


class Fixture(http.server.BaseHTTPRequestHandler):
    feed = atom("v1.0 released")

    def log_message(self, *args: object) -> None:   # quiet
        pass

    def do_GET(self) -> None:   # noqa: N802
        port = self.server.server_address[1]
        if self.path == "/feed":
            self._send(200, self.feed, "application/atom+xml")
        elif self.path == "/big":
            self._send(200, b"x" * (rs.MAX_BYTES + 10), "text/plain")
        elif self.path == "/same":
            self.send_response(302)
            self.send_header("Location", f"http://127.0.0.1:{port}/feed")
            self.end_headers()
        elif self.path == "/other":
            self.send_response(302)
            self.send_header("Location", f"http://localhost:{port}/feed")
            self.end_headers()
        elif self.path == "/other-port":
            self.send_response(302)
            self.send_header("Location", f"http://127.0.0.1:{port + 1}/feed")
            self.end_headers()
        elif self.path == "/page":
            self._send(200, b"<html><title>Spec</title><h2>Tool calls</h2><h3>Breaking: auth</h3></html>",
                       "text/html")
        else:
            self._send(500, b"down", "text/plain")

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class Served(FactoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        Fixture.feed = atom("v1.0 released")
        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Fixture)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        self.base = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        self.sources = [{"id": "notes", "label": "Example notes", "url": self.base + "/feed",
                         "topics": ["integrations_radar"], "areas": ["mcp", "tool"]},
                        {"id": "down", "label": "A source that is down", "url": self.base + "/down",
                         "topics": ["integrations_radar"], "areas": []}]
        patcher = mock.patch.object(rs, "DEFAULTS", self.sources)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.p = self.new(title="Orders")


class FetchTest(Served):
    def test_FR_RSH1_AC_1_fetch_rules_https_only_same_host_redirects_and_the_size_cap(self):
        ctype, body = rs.fetch(self.base + "/feed")
        self.assertIn("atom", ctype)
        self.assertEqual(rs.extract(ctype, body)["entries"][0]["title"], "v1.0 released")
        self.assertEqual(rs.fetch(self.base + "/same")[1], body, "a redirect on the same host is followed")
        with self.assertRaisesRegex(rs.Unread, "another host"):
            rs.fetch(self.base + "/other")
        with self.assertRaisesRegex(rs.Unread, "larger than 512 KB"):
            rs.fetch(self.base + "/big")
        with self.assertRaisesRegex(rs.Unread, "https only"):
            rs.fetch("http://example.org/feed")
        with self.assertRaisesRegex(rs.Unread, "HTTP 500"):
            rs.fetch(self.base + "/down")
        page = rs.extract(*rs.fetch(self.base + "/page"))
        self.assertEqual((page["title"], [e["title"] for e in page["entries"]]),
                         ("Spec", ["Tool calls", "Breaking: auth"]))
        with mock.patch.dict(os.environ, {rs.OFF_ENV: "off"}), self.assertRaisesRegex(rs.Unread, "off on this machine"):
            rs.fetch(self.base + "/feed")

    def test_FR_RSH1_AC_1_rejects_credentials_whitespace_inner_ips_and_cross_port_redirects(self):
        bad_urls = [
            "https://user:secret@example.org/feed",
            "https://user@example.org/feed",
            "https://example.org/feed with space",
            "https://example.org/feed\r\nx",
            "https://169.254.169.254/latest/meta-data/",
            "https://127.0.0.1:8443/x",
            "https://localhost/feed",
            "https://10.0.0.1/internal",
            "https://[::1]/feed",
        ]
        for bad in bad_urls:
            with self.subTest(url=bad):
                with self.assertRaises(rs.Unread):
                    rs.allowed(bad)
                with self.assertRaises(rs.SourcesRefused):
                    rs.set_sources(self.factory, [{"id": "bad_src", "url": bad}], person="Ilkka", persona="it")
        with self.assertRaises(rs.Unread):
            rs.allowed(f"http://user:pass@127.0.0.1:{self.httpd.server_address[1]}/feed")
        with self.assertRaisesRegex(rs.Unread, "another host"):
            rs.fetch(self.base + "/other-port")

    def test_FR_RSH1_AC_1_a_read_keeps_the_hash_and_entries_and_says_what_is_new(self):
        first = rs.read(self.factory, self.sources[0])
        self.assertEqual(first["state"], "changed")
        kept = rs.cached(self.factory, "notes")
        self.assertEqual(len(kept["sha256"]), 64)
        again = rs.read(self.factory, self.sources[0])
        self.assertEqual((again["state"], again["new"]), ("unchanged", []))
        Fixture.feed = atom("v1.1 released", "v1.0 released")
        newer = rs.read(self.factory, self.sources[0])
        self.assertEqual((newer["state"], [e["title"] for e in newer["new"]]), ("changed", ["v1.1 released"]))
        down = rs.read(self.factory, self.sources[1])
        self.assertEqual(down["state"], "failed")
        self.assertTrue(down["said"].startswith("not measured: "))


class RunTest(Served):
    def test_FR_RSH1_AC_2_new_entries_become_cited_recommendations_by_rule_and_nothing_new_is_said(self):
        rep = research.run(self.factory, self.p, topic="integrations_radar", person="Aino", persona="developer")
        self.assertEqual(rep["mode"], "fetched_rules")
        rec = rep["recommendations"][0]
        self.assertIn("Example notes published v1.0 released", rec["title"])
        self.assertEqual(rec["link"], "https://example.org/notes/v1.0")
        self.assertIn(self.base + "/feed", rep["references"])
        self.assertEqual({s["id"]: s["state"] for s in rep["sources"]}, {"notes": "changed", "down": "failed"})
        again = research.run(self.factory, self.p, topic="integrations_radar", person="Aino", persona="developer")
        self.assertEqual(again["recommendations"], [])
        self.assertTrue(again["summary"].startswith("Nothing new since "), again["summary"])
        promoted = research.promote(self.p, rep["id"], 0, person="Aino", persona="developer")
        self.assertTrue(promoted["card"].startswith("C-"))

    def test_FR_RSH1_AC_2_no_source_read_is_not_measured_never_canned_advice(self):
        with mock.patch.object(rs, "DEFAULTS", [self.sources[1]]):
            rep = research.run(self.factory, self.p, topic="integrations_radar", person="Aino", persona="developer")
        self.assertEqual((rep["mode"], rep["recommendations"]), ("not_measured", []))
        self.assertIn("Not measured", rep["summary"])
        self.assertFalse(hasattr(research, "_baseline_recs"), "no fixed advice is left")

    def test_FR_ITR1_AC_3_research_is_fetched_from_its_sources_and_the_route_passes_the_model(self):
        rep = research.run(self.factory, self.p, topic="integrations_radar", person="Aino", persona="developer")
        self.assertIn(rep["mode"], ("fetched_rules", "fetched_model", "not_measured"))
        self.assertTrue(rep["sources"], "each run names the sources it read")
        route = (REPO_ROOT / "cockpit" / "evolution_routes.py").read_text(encoding="utf-8")
        self.assertIn('getattr(self.server, "assistant_model", None)', route)
        self.assertIn("model_fn=", route)

    def test_FR_RSH1_AC_3_a_models_references_outside_the_fetched_set_are_dropped(self):
        answer = json.dumps({"summary": "One release matters.", "references": [self.base + "/feed",
                                                                                "https://elsewhere.example/x"],
                             "recommendations": [{"title": "Upgrade", "detail": "v1.0", "priority": "high",
                                                  "link": "https://example.org/notes/v1.0"},
                                                 {"title": "Invented", "detail": "x", "link": "https://made.up/y"}]})
        rep = research.run(self.factory, self.p, topic="integrations_radar", person="Aino", persona="developer",
                           model_fn=lambda prompt: answer)
        self.assertEqual(rep["mode"], "fetched_model")
        self.assertEqual(rep["references"], [self.base + "/feed"])
        self.assertEqual([r["title"] for r in rep["recommendations"]], ["Upgrade"])
        self.assertEqual(rep["dropped"], 2)

    def test_FR_RSH1_AC_5_a_confidential_project_is_refused(self):
        self.p.update_meta(confidential=True)
        with self.assertRaises(ValueError):
            research.run(self.factory, self.p, topic="integrations_radar", person="Aino", persona="developer")
        self.assertIsNone(rs.osv_source(self.p))
        out = research_chat.answer(self.factory, "run research on integrations", self.p, "developer")
        self.assertIn("confidential", out["answer"])
        for q in ("what's new in MCP?", "what's new upstream?"):
            ans = research_chat.answer(self.factory, q, self.p, "developer")
            self.assertIn("confidential", ans["answer"])
            self.assertFalse(any((p.get("args") or {}).get("op") == "run_research" for p in ans["propose"]), ans)

    def test_FR_RSH1_AC_6_on_rihmasto_itself_a_new_release_of_what_it_runs_on_asks_to_check_its_pin(self):
        from kernel.learn import factory_project

        own = [dict(self.sources[0], own=True)]
        with mock.patch.object(rs, "DEFAULTS", own):
            rep = research.run(self.factory, factory_project(self.factory), topic="integrations_radar",
                               person="Aino", persona="ai_architect")
        rec = rep["recommendations"][0]
        self.assertEqual(rec["priority"], "high")
        self.assertIn("Rihmasto runs on it", rec["detail"])
        self.assertIn("Nothing is applied automatically", rec["detail"])


class ScheduleTest(Served):
    def test_FR_RSH1_AC_4_the_automation_runs_research_with_its_owners_rights_and_records_the_mode(self):
        from kernel import automations, automations_actions

        self.assertIn("run_research", automations.ACTIONS)
        self.assertIn("run_research", automations_actions.HANDLERS)
        self.assertIn("weekly_research", {t["id"] for t in __import__("kernel.automations_text",
                                                                      fromlist=["TEMPLATES"]).TEMPLATES})
        got = research_auto.schedule(self.factory, self.p.pid, topic="integrations_radar", person="Aino",
                                     persona="developer")
        a = got["automation"]
        self.assertEqual((a["trigger"]["weekly"], a["action"]["topic"]), ("mon 06:00", "integrations_radar"))
        self.assertFalse(research_auto.schedule(self.factory, self.p.pid, topic="models_fit", person="Aino",
                                                persona="developer")["new"], "one per project")
        out = research_auto.handle(self.factory, a, {"project": self.p.pid}, None)
        self.assertEqual(out["outcome"], "done")
        self.assertEqual(out["refs"]["mode"], "fetched_rules")
        ran = [r["event"]["payload"] for r in self.p.ledger().of_kind("research_ran")]
        self.assertEqual((ran[-1]["mode"], ran[-1]["via"]), ("fetched_rules", f"automation {a['id']}"))
        with mock.patch.object(rs, "DEFAULTS", [self.sources[1]]):
            out = research_auto.handle(self.factory, a, {"project": self.p.pid}, None)
        self.assertEqual(out["outcome"], "not_measured")


class ChatTest(Served):
    def test_FR_RSH1_AC_5_ask_rihma_answers_from_state_and_proposes_signed_writes(self):
        run = research_chat.answer(self.factory, "run research on models", self.p, "developer")
        self.assertEqual(run["propose"][0]["args"]["op"], "run_research")
        self.assertEqual(run["propose"][0]["args"]["topic"], "models_fit")
        sched = research_chat.answer(self.factory, "schedule research weekly on integrations", self.p, "developer")
        self.assertEqual(sched["propose"][0]["args"]["op"], "schedule_research")
        none = research_chat.answer(self.factory, "when did research last run?", self.p, "developer")
        self.assertIn("not run here yet", none["answer"])
        research.run(self.factory, self.p, topic="integrations_radar", person="Aino", persona="developer")
        last = research_chat.answer(self.factory, "what failed to fetch in research?", self.p, "developer")
        self.assertIn("A source that is down", last["answer"])
        new = research_chat.answer(self.factory, "what's new upstream?", self.p, "developer")
        self.assertIn("v1.0 released", new["answer"])
        self.assertEqual(new["by"], "rule")
        stop = research_chat.answer(self.factory, "stop reading Example notes in research", self.p, "it")
        self.assertEqual(stop["propose"][0]["args"]["off"], ["notes"])
        self.assertIsNone(research_chat.answer(self.factory, "how is the weather", self.p, "developer"))

    def test_FR_RSH1_AC_5_ask_rihma_reaches_the_research_rules_through_its_chain(self):
        from kernel.assistant import ask

        out = ask(self.factory, "schedule research weekly on models", persona="developer", project_id=self.p.pid)
        self.assertEqual(out["by"], "rule")
        self.assertEqual(out["propose"][0]["args"]["op"], "schedule_research")
        out = ask(self.factory, "what's new in MCP?", persona="developer", project_id=self.p.pid)
        self.assertIn("last read", out["answer"])


class CatalogueTest(Served):
    def test_FR_RSH1_AC_6_the_catalogue_is_platform_wide_and_set_by_it_or_the_ai_architect_signed(self):
        cat = rs.catalogue(self.factory)
        self.assertEqual(cat["scope"], "platform")
        with self.assertRaises(rs.SourcesRefused):
            rs.set_sources(self.factory, [], off=["notes"], person="Aino", persona="developer")
        with self.assertRaises(rs.SourcesRefused):
            rs.set_sources(self.factory, [{"id": "plain", "url": "http://example.org/x"}], person="Ilkka",
                           persona="it")
        got = rs.set_sources(self.factory, [{"id": "vendor_notes", "url": "https://example.org/notes.atom"}],
                             off=["notes"], person="Ilkka", persona="it")
        on = {s["id"]: s["on"] for s in got["sources"]}
        self.assertEqual((on["notes"], on["vendor_notes"]), (False, True))
        led = [r["event"]["payload"] for r in self.factory.project("_factory").ledger().of_kind("research_sources_set")]
        self.assertEqual((led[-1]["person"], led[-1]["persona"]), ("Ilkka", "it"))

    def test_FR_RSH1_AC_6_the_scope_table_says_platform_wide_sources_and_this_projects_schedule(self):
        from kernel import scope_table

        self.assertEqual(scope_table.covers("research_schedule"), "research")
        self.assertEqual(research_auto.scope_source(self.factory, self.p), "default")
        rs.set_sources(self.factory, [], off=["down"], person="Ilkka", persona="ai_architect")
        self.assertEqual(research_auto.scope_source(self.factory, self.p), "home")
        research_auto.schedule(self.factory, self.p.pid, topic="integrations_radar", person="Aino",
                               persona="developer")
        self.assertEqual(research_auto.scope_source(self.factory, self.p), "project")

    def test_FR_RSH1_AC_6_the_card_shows_sources_mode_schedule_and_sources_and_the_map_points_at_them(self):
        from kernel import parity

        js = (REPO_ROOT / "cockpit" / "static" / "research.js").read_text(encoding="utf-8")
        for control in ("research_run", "research_schedule", "research_sources"):
            self.assertIn(f'"data-control": "{control}"', js)
            self.assertEqual(parity.CHAT[control][0], "op")
        for word in ("fetched_rules", "not_measured", "/api/research/sources", "/research/schedule"):
            self.assertIn(word, js)


class RouteTest(CockpitTestCase):
    def test_FR_RSH1_AC_4_the_routes_schedule_set_sources_and_say_the_scope(self):
        p = self.factory.new_project("Orders")
        status, out, _ = self.call("POST", f"/api/projects/{p.pid}/research/schedule",
                                   {"topic": "models_fit", "person": "Aino", "persona": "developer"})
        self.assertEqual(status, 200, out)
        status, view, _ = self.call("GET", f"/api/projects/{p.pid}/research")
        self.assertEqual(view["scheduled"]["id"], out["automation"]["id"])
        self.assertEqual(view["scope"]["sources"], "platform")
        status, cat, _ = self.call("GET", "/api/research/sources")
        self.assertEqual((status, cat["scope"]), (200, "platform"))
        status, out, _ = self.call("PUT", "/api/research/sources", {"sources": [], "off": ["owasp_llm"],
                                                                    "person": "Aino", "persona": "developer"})
        self.assertIn(status, (400, 403), out)


if __name__ == "__main__":
    unittest.main()
