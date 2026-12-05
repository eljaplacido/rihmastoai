"""FR-ITO1-AC-8, AC-9: the service's uptime, its error rate and its database replication, as IT checks.

A metrics service on this machine serves JSON and Prometheus counts and a replication status; the PostgreSQL and
MySQL stand-ins answer their first round trip (tests/itops_fixture.py); the uptime check counts results kept as Health
keeps them. Nothing leaves this machine (itops_fixture.guard).
"""

from __future__ import annotations

import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from test_itops import IT, ItOpsCase  # noqa: E402

from kernel import assistant, itops, itops_heal  # noqa: E402
from kernel.checks import catalogue, infra_settings  # noqa: E402
from kernel.checks import store as cstore  # noqa: E402
from kernel.checks.infra_ops import prometheus  # noqa: E402
from kernel.store import updating_json  # noqa: E402

PROM_OK = ('# HELP http_requests_total requests\nhttp_requests_total{status="200"} 9990\n'
           'http_requests_total{status="503"} 10\n')
PROM_BAD = 'http_requests_total{code="200"} 900\nhttp_requests_total{code="500"} 100\n'


class _Metrics(BaseHTTPRequestHandler):
    def log_message(self, *args):
        return

    def do_GET(self):  # noqa: N802
        body, kind = self.server.pages.get(self.path, (None, None))   # type: ignore[attr-defined]
        if body is None:
            self.send_response(404)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class OpsCase(ItOpsCase):
    def setUp(self):
        super().setUp()
        self.metrics = ThreadingHTTPServer(("127.0.0.1", 0), _Metrics)
        self.metrics.pages = {
            "/json-ok": (json.dumps({"requests": 2000, "errors": 4, "window": "the last 15 minutes"}).encode(),
                         "application/json"),
            "/json-rate": (json.dumps({"error_rate": 0.03}).encode(), "application/json"),
            "/prom-ok": (PROM_OK.encode(), "text/plain"), "/prom-bad": (PROM_BAD.encode(), "text/plain"),
            "/prom-named": (b"orders_errors_total 2\norders_requests_total 400\n", "text/plain"),
            "/nothing": (b"process_cpu_seconds_total 3\n", "text/plain"),
            "/lag-ok": (json.dumps({"replication_lag_s": 2.5}).encode(), "application/json"),
            "/lag-prom": (b'pg_replication_lag{slot="a"} 4\npg_replication_lag{slot="b"} 75\n', "text/plain"),
            "/prom-nan": (b'http_requests_total{status="500"} NaN\nhttp_requests_total{status="200"} +Inf\n',
                          "text/plain"),
            "/json-bool": (json.dumps({"requests": True, "errors": False}).encode(), "application/json"),
            "/lag-nan": (b'pg_replication_lag{slot="a"} NaN\n', "text/plain"),
            "/lag-bool": (json.dumps({"replication_lag_s": True}).encode(), "application/json")}
        threading.Thread(target=self.metrics.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
        self.addCleanup(self.metrics.server_close)
        self.addCleanup(self.metrics.shutdown)
        self.base = f"http://127.0.0.1:{self.metrics.server_address[1]}"

    def history(self, key: str, verdicts: list[str], days_ago: float = 1) -> None:
        """Results as Health keeps them, the last one ``days_ago`` before the fixed clock."""
        import datetime as dt

        now = self.factory.clock.now()
        rows = [{"check": key, "kind": key.split(":")[0], "verdict": v, "summary": v,
                 "at": (now - dt.timedelta(days=days_ago, minutes=i)).strftime("%Y-%m-%dT%H:%M:%SZ")}
                for i, v in enumerate(verdicts)]
        with updating_json(self.project.path("checks", "results.json"), {}) as kept:
            kept.setdefault(key, []).extend(sorted(rows, key=lambda r: r["at"]))


class ChecksTest(OpsCase):
    def test_FR_ITO1_AC_8_uptime_counts_the_health_checks_runs_with_their_gaps_and_says_too_few(self):
        self.assertTrue({"uptime", "error_rate", "replication"} <= set(catalogue()))
        self.enable("uptime")
        got = self.run_check("uptime")
        self.assertEqual(got["verdict"], "not measured")
        self.assertIn("no app, probe or destinations check", got["summary"])
        self.enable("app", url=f"{self.s.base}/health")
        self.history("app", ["passed"] * 5)
        got = self.run_check("uptime")
        self.assertEqual(got["verdict"], "not measured")
        self.assertIn("fewer than 12", got["summary"])
        self.history("app", ["passed"] * 994 + ["failed"] * 5 + ["not measured"] * 3, days_ago=2)
        self.history("app", ["failed"] * 50, days_ago=40)                         # outside the window
        got = self.run_check("uptime")
        self.assertEqual((got["verdict"], got["runs"], got["uptime_pct"]), ("passed", 1004, 99.502), got)
        self.assertIn("warning", got["summary"])                                  # under 99.9
        self.assertIn("3 not measured (gaps)", " ".join(got["evidence"]))
        self.history("app", ["failed"] * 20, days_ago=3)
        got = self.run_check("uptime")
        self.assertEqual((got["verdict"], got["remedy"]), ("failed", "uptime"))
        self.assertIn("under 99.0%", got["summary"])
        from kernel import incidents

        inc = incidents.get(self.factory, got["incident"])
        self.assertEqual(inc["context"]["remedy"], itops_heal.REMEDY["uptime"])

    def test_FR_ITO1_AC_8_error_rate_reads_json_or_prometheus_and_says_not_measured_with_how(self):
        self.enable("error_rate")
        got = self.run_check("error_rate")
        self.assertEqual(got["verdict"], "not measured")
        self.assertIn("give this check metrics_url", got["summary"])
        cases = (("/json-ok", "passed", 0.2), ("/prom-ok", "passed", 0.1), ("/prom-named", "passed", 0.5),
                 ("/json-rate", "failed", 3.0), ("/prom-bad", "failed", 10.0))
        for path, verdict, pct in cases:
            self.enable("error_rate", metrics_url=self.base + path)
            got = self.run_check("error_rate")
            self.assertEqual((got["verdict"], got.get("error_pct")), (verdict, pct), (path, got))
        self.enable("error_rate", metrics_url=self.base + "/json-ok")
        self.assertIn("the last 15 minutes", " ".join(self.run_check("error_rate")["evidence"]))
        self.enable("error_rate", metrics_url=self.base + "/prom-named", max_error_pct=1)
        self.assertIn("warning", self.run_check("error_rate")["summary"])        # 0.5% is half of 1%
        self.enable("error_rate", metrics_url=self.base + "/nothing")
        self.assertEqual(self.run_check("error_rate")["verdict"], "not measured")
        self.enable("error_rate", metrics_url=self.base + "/missing")
        got = self.run_check("error_rate")
        self.assertEqual((got["verdict"], got["remedy"]), ("failed", "error_rate"))
        self.assertEqual(len(prometheus(PROM_OK)), 2)
        self.assertEqual(prometheus('http_requests_total{status="500"} NaN\nhttp_requests_total{status="200"} +Inf\n'),
                         [])
        for bad in ("/prom-nan", "/json-bool"):
            self.enable("error_rate", metrics_url=self.base + bad)
            self.assertEqual(self.run_check("error_rate")["verdict"], "not measured", bad)
        from kernel import incidents

        self.enable("error_rate", metrics_url=self.base + "/prom-bad")
        failed = self.run_check("error_rate")
        self.assertEqual(failed["remedy"], "error_rate")
        self.assertEqual(incidents.get(self.factory, failed["incident"])["context"]["remedy"],
                         itops_heal.REMEDY["error_rate"])

    def test_FR_ITO1_AC_8_replication_answers_each_replica_and_reads_the_lag_from_a_status_address(self):
        self.enable("replication")
        self.assertIn("no replica declared", self.run_check("replication")["summary"])
        self.enable("replication", replicas=[f"127.0.0.1:{self.s.pg_port}", f"mysql://127.0.0.1:{self.s.my_port}"])
        got = self.run_check("replication")
        self.assertEqual((got["verdict"], got["answered"]), ("passed", 2), got)
        self.assertIn("lag not measured", got["summary"])
        self.assertIn("signs in to no database server", " ".join(got["evidence"]))
        self.assertIn("MySQL greeted", " ".join(got["evidence"]))
        self.enable("replication", replicas=[f"127.0.0.1:{self.s.pg_port}"], status_url=self.base + "/lag-ok")
        got = self.run_check("replication")
        self.assertEqual((got["verdict"], got["lag_s"]), ("passed", 2.5))
        self.enable("replication", replicas=[f"127.0.0.1:{self.s.pg_port}"], status_url=self.base + "/lag-prom")
        got = self.run_check("replication")
        self.assertEqual((got["verdict"], got["lag_s"], got["remedy"]), ("failed", 75.0, "replication"))
        self.assertTrue(got.get("incident"), got)                              # opened, with its remedy
        from kernel import incidents

        self.assertEqual(incidents.get(self.factory, got["incident"])["context"]["remedy"],
                         itops_heal.REMEDY["replication"])
        for bad in ("/lag-nan", "/lag-bool"):
            self.enable("replication", replicas=[f"127.0.0.1:{self.s.pg_port}"], status_url=self.base + bad)
            res = self.run_check("replication")
            self.assertNotIn("lag_s", res, bad)
            self.assertIn("lag not measured", res["summary"], bad)
        self.enable("replication", replicas=[f"127.0.0.1:{self.s.my_port}"], kind="postgres")
        got = self.run_check("replication")                                       # MySQL is no PostgreSQL
        self.assertEqual(got["verdict"], "failed")

    def test_FR_ITO1_AC_8_a_bad_setting_is_refused_when_enabled(self):
        for key, config in (("error_rate", {"metrics_url": "ftp://x"}), ("replication", {"replicas": ["db-only"]}),
                            ("replication", {"status_url": "not an address"})):
            with self.assertRaisesRegex(ValueError, "settings"):
                cstore.enable(self.project, key, person=IT[0], persona=IT[1], config=config)
        self.assertEqual(infra_settings.problems("replication", {"replicas": "db.lan:5432"}), [])


class SetAndChatTest(OpsCase):
    def test_FR_ITO1_AC_9_the_check_set_proposes_them_per_type_and_heals_them(self):
        web = [c["check"] for c in itops.TYPES["web_service"]["checks"]]
        self.assertTrue({"uptime", "error_rate"} <= set(web))
        self.assertIn("replication", [c["check"] for c in itops.TYPES["database"]["checks"]])
        self.assertTrue({"uptime", "error_rate"} <= {c["check"] for c in itops.TYPES["mobile"]["checks"]})
        for kind in ("uptime", "error_rate", "replication"):
            self.assertIn(kind, itops.INFRA)
            self.assertIn(kind, itops_heal.REMEDY)
            self.assertIn(kind, itops_heal.TITLES)
        s = itops.check_set(self.project)
        self.assertTrue({"uptime", "error_rate"} <= {r["check"] for r in s["checks"]})

    def test_FR_ITO1_AC_9_ask_rihma_says_each_figure_from_its_last_result_or_how_to_measure_it(self):
        out = assistant.ask(self.factory, "What is the uptime?", persona="it", project_id=self.project.pid)
        self.assertIn("Uptime is not measured", out["answer"])
        self.assertIn("app, probe or destinations check", out["answer"])
        self.assertEqual([p["args"]["op"] for p in out["propose"] if p.get("action") == "act"], ["enable_check"])
        out = assistant.ask(self.factory, "What is the error rate of the service?", persona="it",
                            project_id=self.project.pid)
        self.assertIn("metrics_url", out["answer"])
        self.enable("error_rate", metrics_url=self.base + "/prom-bad")
        self.run_check("error_rate")
        out = assistant.ask(self.factory, "What is the error rate?", persona="it", project_id=self.project.pid)
        self.assertIn("failed, error rate 10.0%", out["answer"])
        self.assertEqual([p["args"]["op"] for p in out["propose"] if p.get("action") == "act"], ["run_check"])
        out = assistant.ask(self.factory, "Is the replication lagging?", persona="business_owner",
                            project_id=self.project.pid)
        self.assertIn("Database replication is not measured", out["answer"])
        self.assertEqual([p for p in out["propose"] if p.get("action") == "act"], [])   # not this persona's write

    def test_FR_ITO1_AC_9_figures_first_does_not_steal_actions_or_agent_tool_errors_and_resolves_named_project(self):
        from kernel import itops_chat

        for q in ("What is the agents tool error rate?", "What is the agent's tool error rate?",
                  "Pause the uptime check", "Resume the uptime check", "Disable the error rate check",
                  "Remove the replication check", "Configure the uptime check"):
            self.assertIsNone(itops_chat.figures_first(self.factory, q, self.project, "it"), q)
            self.assertIsNone(itops_chat.answer(self.factory, q, self.project, "it"), q)
        self.enable("uptime")
        paused = assistant.ask(self.factory, "Pause the uptime check", persona="it", project_id=self.project.pid)
        self.assertEqual([p["args"]["op"] for p in paused["propose"] if p.get("action") == "act"], ["pause_check"])
        title = self.project.meta.get("title") or self.project.pid
        named = assistant.ask(self.factory, f"What is the uptime of {title}?", persona="it", project_id=None)
        self.assertIn("Uptime is enabled", named["answer"])


if __name__ == "__main__":
    import unittest

    unittest.main()
