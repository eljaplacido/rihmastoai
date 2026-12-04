"""FR-RCH3: Test connection is offered wherever a connection is typed, in every channel: the cockpit's places and
routes, a project's typed connections, Ask Rihma by rule, the command line and MCP. Every way out of this computer
is faked (tests/conn_fakes.py); nothing here reaches a real host.
"""

import contextlib
import io
import json
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

import conn_fakes as cf  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import conn_places, conn_test, machines, project_origin, reach  # noqa: E402
from kernel.assistant import ask  # noqa: E402
from kernel.checks import infra_targets  # noqa: E402
from kernel.cli import main  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
STATIC = REPO / "cockpit" / "static"


class SurfaceCase(CockpitTestCase):
    def setUp(self):
        super().setUp()
        conn_test.forget()
        self.addCleanup(conn_test.forget)
        self.probes, self.calls = cf.probes(ssh="auth_denied")
        for patcher in (mock.patch.object(conn_test, "PROBES", self.probes),
                        mock.patch.object(reach, "public_key", return_value=("/k.pub", cf.KEY))):
            patcher.start()
            self.addCleanup(patcher.stop)

    def adopted(self, title="Webshop", origin=None):
        p = self.factory.new_project(title, mode="mixed", maturity="demo")
        p.write("adopted.json", {"base_url": "https://shop.example.com"})
        p.write("checks.json", {"enabled": {"probe:prod": {"config": {
            "url": "https://shop.example.com/health?token=abc123"}}}})
        p.write("parts.json", [{"path": str(self.tmp / "webshop-api"), "label": "api"},
                               {"path": "/srv/app", "label": "on box", "machine": "build-box"}])
        return p


class PlacesTest(SurfaceCase):
    def test_FR_RCH3_AC_1_every_place_has_its_control_in_the_static_files_and_in_the_guide(self):
        used = set()
        for js in STATIC.glob("*.js"):
            used |= set(re.findall(r'testControl\("([a-z_.]+)"', js.read_text(encoding="utf-8")))
        self.assertEqual(used, set(conn_places.PLACES))
        for pid, place in conn_places.PLACES.items():
            self.assertTrue(place["kinds"], pid)
            self.assertIn(place["scope"], ("platform", "project"), pid)
            self.assertTrue(place["where"][0].startswith("#/"), pid)
            self.assertTrue(place["savers"](self.factory), pid)
        status, d, _ = self.call("GET", "/api/connections/places")
        self.assertEqual(status, 200, d)
        self.assertEqual({r["place"] for r in d["places"]}, set(conn_places.PLACES))
        guide = (REPO / "docs" / "guides" / "machines-and-asks.md").read_text(encoding="utf-8")
        for pid in conn_places.PLACES:
            self.assertIn(f"`{pid}`", guide, pid)


class RoutesTest(SurfaceCase):
    def test_FR_RCH3_AC_2_the_routes_any_held_persona_404_400_no_lock_and_test_all_by_id(self):
        from kernel.people import PERSONAS

        for persona in PERSONAS:
            status, r, _ = self.call("POST", "/api/connections/test", {"value": "https://shop.example.com",
                                                                       "place": "adopt.base_url", "persona": persona})
            self.assertEqual((status, r["state"]), (200, "works"), persona)
        status, r, _ = self.call("POST", "/api/connections/test", {"value": "https://shop.example.com",
                                                                   "pid": "no-such-project", "persona": "developer"})
        self.assertEqual(status, 404, r)
        for bad in ({"place": "nowhere"}, {"kind": "carrier-pigeon"}, {"value": "-oProxyCommand=calc"}):
            body = {"value": "https://shop.example.com", "persona": "developer"} | bad
            status, r, _ = self.call("POST", "/api/connections/test", body)
            self.assertEqual(status, 400, (bad, r))
            self.assertNotIn("ProxyCommand", json.dumps(r))
        with self.server.write_lock:                           # another write holds the lock: the test does not wait
            status, r, _ = self.call("POST", "/api/connections/test", {"value": "db.internal:5432",
                                                                       "place": "check.endpoint", "persona": "it"})
        self.assertEqual((status, r["state"]), (200, "works"))

        p = self.adopted()
        status, d, _ = self.call("GET", f"/api/projects/{p.pid}/connections")
        self.assertEqual(status, 200, d)
        ids = [r["id"] for r in d["rows"]]
        self.assertNotIn("value", json.dumps(d["rows"][0]))
        status, out, _ = self.call("POST", f"/api/projects/{p.pid}/connections/test-all", {"persona": "developer"})
        self.assertEqual((status, [r["id"] for r in out["rows"]]), (200, ids))
        self.calls.http.clear()
        self.probes.clock.t += 31                              # a saved row is tested at most once in 30 s
        status, out, _ = self.call("POST", f"/api/projects/{p.pid}/connections/test-all", {
            "persona": "developer", "id": "runs:today", "value": "https://evil.example.org"})
        self.assertEqual((status, [r["id"] for r in out["rows"]]), (200, ["runs:today"]))
        self.assertEqual(self.calls.http, ["https://shop.example.com"])   # read from the records, not the body
        status, out, _ = self.call("POST", f"/api/projects/{p.pid}/connections/test-all", {
            "persona": "developer", "id": "runs:elsewhere"})
        self.assertEqual(status, 404, out)


class ProjectConnectionsTest(SurfaceCase):
    def test_FR_RCH3_AC_3_a_projects_typed_connections_beside_what_connections_tests_itself(self):
        p = self.adopted()
        endpoint = [{"name": "Orders DB", "environments": [{"environment": "prod",
                                                            "endpoint": "postgres://db.internal:5432/orders"}]}]
        before = cf.home_files(self.factory.home)
        gitlab = {"kind": "gitlab", "url": "https://deploy@gitlab.example.com/org/webshop.git"}
        with mock.patch.object(project_origin, "origin", return_value=gitlab), \
                mock.patch.object(infra_targets, "bindings", return_value=endpoint):
            rows = conn_places.project_connections(p)
        by = {r["id"]: r for r in rows}
        self.assertEqual(set(by), {"upstream", "runs:today", "check:probe:prod:url:0", "endpoint:Orders DB:prod",
                                   "part:0"})
        self.assertEqual((by["upstream"]["kind"], by["upstream"]["place"], by["upstream"]["scope"]),
                         ("origin", "sources.upstream", "project"))
        self.assertEqual(by["upstream"]["shown"], "https://gitlab.example.com/org/webshop.git")   # no user
        self.assertEqual(by["check:probe:prod:url:0"]["shown"], "https://shop.example.com/health")   # no query
        self.assertNotIn("abc123", json.dumps(conn_places.public(rows)))
        self.assertEqual(by["endpoint:Orders DB:prod"]["kind"], "tcp")
        self.assertEqual(by["part:0"]["place"], "parts.folder")
        self.assertTrue(all(r["last"] is None for r in rows))             # not tested yet
        self.assertEqual(self.calls.total(), 0)
        self.assertEqual(cf.home_files(self.factory.home), before)

        machines.add(self.factory, {"name": "build-box", "reach": "ssh", "address": "me@build-box"}, **cf.DANA)
        q = self.factory.new_project("Orders", mode="mixed", maturity="demo")
        q.write("parts.json", [{"path": "/srv/orders", "label": "orders", "machine": "build-box"}])
        for origin in ({"kind": "github", "url": "https://github.com/org/orders.git"},
                       {"kind": "machine", "url": "me@build-box:/srv/orders"}):
            with mock.patch.object(project_origin, "origin", return_value=origin):
                self.assertEqual(conn_places.project_connections(q), [], origin)


class ChatTest(SurfaceCase):
    def ask(self, q, pid=None):
        return ask(self.factory, q, persona="developer", project_id=pid, model=None)

    def test_FR_RCH3_AC_4_ask_rihma_runs_the_same_tests_by_rule_and_proposes_the_next_step(self):
        a = self.ask("test git@github.com:org/app.git")
        self.assertEqual(a.get("by"), "rule", a)
        self.assertIn("Works", a["answer"])
        self.assertIn("default branch is main", a["answer"])
        self.assertTrue(a["navigate"]["route"].startswith("#/"))

        self.probes, self.calls = cf.probes(ssh="ok")
        with mock.patch.object(conn_test, "PROBES", self.probes):
            a = self.ask("can you reach me@build-box")
        self.assertEqual(a.get("by"), "rule", a)
        self.assertEqual([x["action"] for x in a["propose"]], ["machine_add"], a)
        self.assertEqual(a["propose"][0]["args"]["address"], "me@build-box")

        p = self.adopted()
        machines.add(self.factory, {"name": "laptop", "reach": "ssh", "address": "me@laptop", "os": "windows",
                                    "agents": ["claude-code"]}, **cf.DANA)
        a = self.ask("can you reach me@laptop", pid=p.pid)                # a registered machine's address
        self.assertIn("Needs a fix", a["answer"])
        self.assertEqual([x["action"] for x in a["propose"]], ["ask_put"], a)
        self.assertIn("1) ", a["answer"])

        gitlab = {"kind": "gitlab", "url": "https://gitlab.example.com/org/webshop.git"}
        with mock.patch.object(project_origin, "origin", return_value=gitlab):
            a = self.ask("test the upstream", pid=p.pid)
        self.assertEqual(a.get("by"), "rule", a)
        self.assertIn("gitlab.example.com/org/webshop.git", a["answer"])
        a = self.ask("test the upstream")
        self.assertIn("Open the project first", a["answer"])
        a = self.ask("is where it runs up", pid=p.pid)
        self.assertIn("shop.example.com", a["answer"])
        self.assertIn("Works", a["answer"])
        a = self.ask("test this project's connections", pid=p.pid)
        self.assertIn("Also typed for it", a["answer"])
        a = self.ask("where can I test a connection")
        self.assertIn("Test connection is beside every field", a["answer"])
        self.assertEqual(a["navigate"]["control"], "conn_test")
        a = self.ask("is laptop reachable?", pid=p.pid)                   # the doctor's, as FR-RCH1
        self.assertNotIn("conn_test", a.get("matches") or [])

    def test_FR_RCH3_AC_4_only_an_address_with_a_test_word_next_to_it_is_tested(self):
        self.probes, self.calls = cf.probes(ssh="ok")
        with mock.patch.object(conn_test, "PROBES", self.probes):
            for q in ("email dana@shop.example.com when the site is up", "does the check at tests/test_x.py:40 work?",
                      "what's up with kernel/cli.py:120", "check kernel/cli.py:120 works",
                      "test the fix in app.py:40", "can you check this works for dana@shop.example.com",
                      "send the report to dana@shop.example.com and check it",
                      "add the machine build-server, reached by ssh me@build-server, linux"):
                a = self.ask(q)
                self.assertNotIn("conn_test", a.get("matches") or [], q)
                self.assertFalse(str(a.get("answer") or "").startswith("Not tested"), q)
                self.assertEqual(self.calls.total(), 0, q)                # nothing left this computer
            for q in ("is db.internal:5432 reachable", "test the connection to https://shop.example.com",
                      "testaa yhteys https://shop.example.com", "can you reach dana@shop.example.com",
                      "test ssh dana@shop.example.com", "ping db.internal:5432", "is https://shop.example.com up?"):
                a = self.ask(q)
                self.assertIn("conn_test", a.get("matches") or [], q)
                self.assertIn("Works", a["answer"], q)
            a = self.ask("test https://user:secret-pw@shop.example.com")     # asked to test: the refusal is the answer
            self.assertIn("credential", a["answer"])
            self.assertNotIn("secret-pw", a["answer"])


class ChannelsTest(SurfaceCase):
    def cli(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = main(["--home", str(self.factory.home), *args])
        return code, out.getvalue()

    def test_FR_RCH3_AC_5_cockpit_cli_chat_and_mcp_give_the_same_result(self):
        from mcp.server import RihmaMCP

        value = "me@build-box"
        draft_keys = ("verdict", "state", "fix")
        status, web, _ = self.call("POST", "/api/connections/test", {"value": value, "persona": "developer"})
        self.assertEqual(status, 200, web)
        code, text = self.cli("reach", value, "--persona", "developer")
        self.assertEqual(code, 0, text)
        conn_test.forget()
        cli_r = conn_test.test(self.factory, value, persona="developer")
        server = RihmaMCP(self.factory, person="Dana Example", persona="developer", lanes_root=self.tmp / "no-lanes")
        got = server.tools_call({"name": "rihma_test_connection", "arguments": {"value": value}})
        self.assertFalse(got["isError"], got)
        mcp_r = got["structuredContent"]
        chat = ask(self.factory, f"test {value}", persona="developer", model=None)
        for k in draft_keys:
            self.assertEqual(web[k], cli_r[k], k)
            self.assertEqual(web[k], mcp_r[k], k)
        self.assertIn(web["fix"][0], chat["answer"])
        self.assertIn(conn_test.STATE_WORDS[web["state"]], text)

        self.assertEqual(self.cli("reach", value, "--strict")[0], 3)                         # needs a fix
        self.probes.ssh = cf.probes(ssh="ok")[0].ssh
        self.assertEqual(self.cli("reach", value, "--strict")[0], 0)                         # works
        self.probes.route = lambda ip: False
        self.assertEqual(self.cli("reach", "https://shop.example.com", "--strict")[0], 4)   # not measured
        with self.assertRaises(SystemExit) as refused:                                       # refused
            self.cli("reach", "-oProxyCommand=calc")
        self.assertEqual(refused.exception.code, 2)
        self.assertEqual(self.cli("reach", "me@build box")[0], 2)
        machines.add(self.factory, {"name": "laptop", "reach": "ssh", "address": "me@laptop", "os": "linux"},
                     **cf.DANA)
        with mock.patch.object(reach, "doctor", return_value={"target": "laptop", "ok": True, "said": "ok"}) as doc:
            self.assertEqual(self.cli("reach", "laptop")[0], 0)
        doc.assert_called_once()                                                             # as FR-RCH1
        p = self.adopted()
        before = self.calls.total()
        got = server.tools_call({"name": "rihma_connections", "arguments": {"pid": p.pid}})
        self.assertFalse(got["isError"], got)
        self.assertTrue(got["structuredContent"]["rows"])
        self.assertEqual(self.calls.total(), before)                                         # tests nothing


class RegistriesTest(unittest.TestCase):
    def test_FR_RCH3_AC_6_scope_map_control_pages_and_needs_cover_the_new_controls(self):
        from cockpit import solo_routes
        from kernel import control_pages, scope_table

        self.assertEqual(scope_table.covers("conn_test"), "machines")
        controls = {c["id"]: c for c in json.loads((REPO / "cockpit" / "ui_map.json").read_text(
            encoding="utf-8"))["controls"]}
        for cid in ("conn_test", "conn_test_all"):
            self.assertTrue(controls[cid]["synonyms"], cid)
            self.assertIn(cid, control_pages.CONTROL_PAGES)
        for route in ("post_conn_test", "post_conn_test_all"):
            self.assertIn(route, solo_routes.NEEDS)


if __name__ == "__main__":
    unittest.main()
