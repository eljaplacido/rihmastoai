"""Following deployments in the cockpit, Ask Rihma, the command line and MCP (FR-DPL3 AC-1..7).

The routes give the followed rows with their reading; Destinations, Where this goes and "where is this running?"
show them, IT's address checks do not probe them a second time. Ask Rihma answers by rule from the readings and
proposes follow, stop following and check now only to a persona whose route takes them. The CLI prints each answer
(--json its record), refuses in one line with exit 2. MCP reads, checks signed as its operator, and refuses an SSH
reader. Every new control is on the map, its page, the scope table, and the parity tables. Fakes only.
"""

import contextlib
import io
import json
import sys
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from deploy_fakes import PERSON, FakeGh, Site, github, with_history  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402

from cockpit.server import make_server  # noqa: E402
from kernel import (  # noqa: E402
    assistant,
    assistant_ops,
    control_pages,
    deploy_discover,
    deploy_follow,
    destinations,
    destinations_cli,
    parity,
    scope_table,
)
from kernel.assistant_rules import ui_map  # noqa: E402
from kernel.checks import store as cstore  # noqa: E402
from kernel.cli import main  # noqa: E402
from mcp.server import RihmaMCP  # noqa: E402

DIRECT = urllib.request.build_opener(urllib.request.ProxyHandler({}))
CONTROLS = ("deploy_list", "deploy_follow", "deploy_unfollow", "deploy_check", "deploy_changes", "deploy_suggest")
FLOWS = [{"file": ".github/workflows/deploy.yml", "environments": ["production"], "deploy_jobs": ["deploy"]}]


class Served:
    """A cockpit on ``factory`` for one test, signed in."""

    def __init__(self, case, factory):
        self.server, boot = make_server(factory, 0)
        thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        case.addCleanup(lambda: (self.server.shutdown(), self.server.server_close(), thread.join(5)))
        self.token = self.call("POST", "/auth", {"bootstrap": boot}, auth=False)[1]["token"]

    def call(self, method, path, body=None, *, auth=True):
        headers = {"Origin": self.server.origin, "Content-Type": "application/json"}
        if auth:
            headers["Authorization"] = f"Bearer {self.token}"
        req = urllib.request.Request(self.server.origin + path, data=json.dumps(body).encode() if body is not None
                                     else None, headers=headers, method=method)
        try:
            with DIRECT.open(req, timeout=60) as res:
                return res.status, json.loads(res.read() or b"null")
        except urllib.error.HTTPError as exc:
            with exc:
                return exc.code, json.loads(exc.read() or b"null")


class Case(FactoryTestCase):
    def setUp(self):
        super().setUp()
        deploy_discover.forget()
        self.addCleanup(deploy_discover.forget)
        self.p = self.factory.new_project("Webshop", mode="mixed", maturity="production")

    def follow(self, site, name="web-prod", environment="production", **more):
        return deploy_follow.follow(self.p, {"name": name, "environment": environment, "url": site.url("/"),
                                             "private": True, "readers": [{"kind": "version_url",
                                                                          "url": site.url("/version.json")}]} | more,
                                    person=PERSON, persona="developer")

    def check(self, name="web-prod"):
        self.clock.advance(minutes=1)
        return cstore.run(self.p, f"deployment:{name}", person=PERSON, persona="developer")

    def ask(self, question, persona="developer", project=True):
        return assistant.ask(self.factory, question, persona=persona, project_id=self.p.pid if project else None,
                             person=PERSON)

    def cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(["--home", str(self.factory.home), *argv])
        return code, out.getvalue(), err.getvalue()


class RoutesTest(Case):
    def test_FR_DPL3_AC_1_the_followed_row_is_in_destinations_and_where_but_not_in_the_roads_it_runs_on(self):
        shas = with_history(self, self.p, 3)
        site = Site(self)
        site.version = json.dumps({"commit": shas[0]}).encode()
        self.follow(site)
        self.check()
        web = Served(self, self.factory)
        status, out = web.call("GET", f"/api/projects/{self.p.pid}/deployments")
        self.assertEqual(status, 200, out)
        [row] = out["rows"]
        self.assertEqual((row["id"], row["group"], row["kind"]), ("followed:web-prod", "deployed", "followed"))
        self.assertEqual((row["state"], row["tier"]), ("healthy", "production"))
        self.assertEqual(row["details"]["deployed"]["commit"], shas[0])
        self.assertEqual((row["details"]["drift"]["state"], row["details"]["drift"]["behind"]), ("behind", 2))
        self.assertTrue({"deploy_check", "deploy_changes", "deploy_unfollow"} <= {a["id"] for a in row["actions"]})
        self.assertEqual(out["scope"], "project")
        status, view = web.call("GET", f"/api/projects/{self.p.pid}/destinations")
        self.assertIn("followed:web-prod", [d["id"] for d in view["groups"]["deployed"]])
        status, where = web.call("GET", f"/api/projects/{self.p.pid}/destinations/where")
        self.assertIn("followed:web-prod", [d["id"] for d in where["deployed"]])
        self.assertNotIn("followed:web-prod", [d["id"] for d in destinations.deployed(self.p)])
        said = destinations_cli.chat_answer(self.p, "where is this running?")["answer"]
        self.assertIn(shas[0][:7], said)
        self.assertIn("2 commits behind main", said)
        self.assertIn("deployed 2026-11-22", said)
        # what changed, read without approval; a write needs a person
        base = f"/api/projects/{self.p.pid}/deployments/changes"
        status, changes = web.call("GET", f"{base}?name=web-prod&commit={shas[2]}")
        self.assertEqual(status, 200, changes)
        status, every = web.call("GET", base)                              # without a name: every one followed
        self.assertEqual((status, [d["name"] for d in every["deployments"]]), (200, ["web-prod"]))
        self.assertEqual(len(changes["commits"]), 2)
        self.assertFalse(changes["live"])
        status, refused = web.call("POST", f"/api/projects/{self.p.pid}/deployments/web-prod/check",
                                   {"person": "bot", "persona": "developer"})
        self.assertEqual(status, 403, refused)
        status, ran = web.call("POST", f"/api/projects/{self.p.pid}/deployments/web-prod/check",
                               {"person": PERSON, "persona": "developer"})
        self.assertEqual((status, ran["verdict"]), (200, "passed"))


class AskTest(Case):
    def test_FR_DPL3_AC_2_ask_rihma_answers_by_rule_with_the_time_and_the_way_to_destinations(self):
        shas = with_history(self, self.p, 4)
        prod, staging = Site(self), Site(self)
        prod.version = json.dumps({"commit": shas[1]}).encode()
        staging.version = json.dumps({"commit": shas[3]}).encode()
        self.follow(prod)
        self.follow(staging, name="web-staging", environment="staging")
        self.check()
        self.check("web-staging")
        route = f"#/p/{self.p.pid}/destinations"
        asked = {
            "what is deployed where?": ("is healthy", shas[1][:7]),
            "is production up?": ("is healthy", "read 2026-11-22"),
            "what changed since the last deploy?": ("2 commits behind main", shas[3][:7]),
            "what is in staging but not in production?": ("2 commits in web-staging not in web-prod", shas[2][:7]),
            "when did production last deploy?": ("last deployed " + shas[1][:7], "seen 2026-11-22"),
        }
        for question, words in asked.items():
            with self.subTest(question):
                out = self.ask(question)
                self.assertEqual(out.get("by"), "rule", out)
                for w in words:
                    self.assertIn(w, out["answer"])
                self.assertEqual(out["navigate"]["route"], route)
                self.assertTrue("2026-11-22" in out["answer"] or "read" in out["answer"])

    def test_FR_DPL3_AC_3_follow_is_proposed_to_a_developer_and_explained_to_a_business_owner(self):
        github(self)
        FakeGh().use(self)                                    # GitHub answers nothing more: the workflow's own
        web = Served(self, self.factory)
        with mock.patch.object(deploy_discover, "_workflows", return_value=FLOWS):
            out = self.ask("follow our deployment")
            owner = self.ask("follow our deployment", persona="business_owner")
        acts = [p for p in out["propose"] if p["action"] == "act"]
        self.assertTrue(acts, out)
        args = acts[0]["args"]
        self.assertEqual(args["op"], "follow_deployment")
        self.assertEqual((args["name"], args["environment"]), ("production", "production"))
        self.assertEqual(args["readers"][0]["repo"], "owner/website")
        self.assertFalse([p for p in owner["propose"] if p["action"] == "act"])
        self.assertIn("not yours to confirm", owner["answer"])
        self.assertIsNotNone(assistant_ops.check(self.factory, self.p, "business_owner", dict(args)))
        call = args["call"]
        status, made = web.call(call["method"], call["path"], call["body"] | {"person": PERSON,
                                                                            "persona": "developer"})
        self.assertEqual(status, 201, made)
        self.assertEqual(deploy_follow.get(self.p, "production")["environment"], "production")
        self.assertEqual(self.p.ledger().of_kind("deployment_followed")[-1]["event"]["payload"]["person"], PERSON)
        stop = self.ask("stop following production")
        [act] = [p for p in stop["propose"] if p["action"] == "act"]
        self.assertEqual((act["args"]["op"], act["args"]["name"]), ("unfollow_deployment", "production"))

    def test_FR_DPL3_AC_4_with_no_project_open_it_lists_every_project_and_machines_keep_their_answer(self):
        site = Site(self)
        self.follow(site)
        self.check()
        other = self.factory.new_project("Orders", mode="mixed", maturity="production")
        deploy_follow.follow(other, {"name": "api", "environment": "staging", "url": "https://api.example.org/"},
                             person=PERSON, persona="developer")
        out = self.ask("what is deployed where?", project=False)
        self.assertIn("Webshop: production healthy", out["answer"])
        self.assertIn("Orders: staging", out["answer"])
        from kernel import machines

        machines.add(self.factory, {"name": "laptop", "reach": "hand"}, person=PERSON, persona="it")
        up = self.ask("is the laptop up?", project=False)
        self.assertNotIn("deployments", up.get("matches") or [])


class CliTest(Case):
    def test_FR_DPL3_AC_5_every_command_prints_its_answer_json_its_record_and_a_refusal_is_one_line(self):
        shas = with_history(self, self.p, 3)
        site = Site(self)
        site.version = json.dumps({"commit": shas[0]}).encode()
        pid = self.p.pid
        who = ["--person", PERSON, "--persona", "developer"]
        reader = f"version_url:url={site.url('/version.json')}"
        code, out, err = self.cli("deployments", "follow", pid, "web-prod", "--environment", "production", "--url",
                                  site.url("/"), "--private", "--reader", reader, *who)
        self.assertEqual(code, 0, err)
        self.assertIn("web-prod", out)
        code, out, err = self.cli("deployments", "check", pid, "web-prod", *who)
        self.assertEqual(code, 0, err)
        self.assertIn("passed", out)
        code, out, err = self.cli("deployments", "list")
        self.assertEqual(code, 0, err)
        self.assertIn("Webshop: production healthy", out)
        code, out, err = self.cli("deployments", "list", pid, "--json")
        self.assertEqual(json.loads(out)["rows"][0]["id"], "followed:web-prod")
        code, out, err = self.cli("deployments", "show", pid, "web-prod")
        self.assertIn("2 commits behind main", out)
        code, out, err = self.cli("deployments", "changes", pid, "web-prod", "--commit", shas[2], "--json")
        self.assertEqual(code, 0, err)
        record = json.loads(out)
        self.assertEqual((len(record["commits"]), record["live"]), (2, False))
        code, out, err = self.cli("deployments", "suggest", pid)
        self.assertEqual(code, 0, err)
        code, out, err = self.cli("deployments", "follow", pid, "web-two", "--environment", "production", "--url",
                                  "https://admin:pw@www.example.org/", *who)
        self.assertEqual((code, out), (2, ""))
        self.assertEqual(len(err.strip().splitlines()), 1, err)
        self.assertIn("no user or password", err)
        code, out, err = self.cli("deployments", "unfollow", pid, "web-prod", *who)
        self.assertEqual(code, 0, err)
        self.assertEqual(deploy_follow.listed(self.p), [])


class McpTest(Case):
    def test_FR_DPL3_AC_6_mcp_reads_checks_signed_as_its_operator_and_refuses_an_ssh_reader(self):
        shas = with_history(self, self.p, 3)
        site = Site(self)
        site.version = json.dumps({"commit": shas[0]}).encode()
        self.follow(site)
        server = RihmaMCP(self.factory, person=PERSON, persona="developer", lanes_root=self.tmp / "no-lanes")

        def call(tool, **arguments):
            got = server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                 "params": {"name": tool, "arguments": arguments}})
            return got["result"]

        ran = call("rihma_running_check", pid=self.p.pid, name="web-prod")
        self.assertFalse(ran["isError"], ran)
        self.assertEqual(ran["structuredContent"]["verdict"], "passed")
        self.assertEqual(ran["structuredContent"]["signed"]["person"], PERSON)
        wrote = self.p.ledger().of_kind("mcp_write")[-1]["event"]["payload"]
        self.assertEqual((wrote["action"], wrote["target"], wrote["person"]), ("deployment_check", "web-prod", PERSON))
        listed = call("rihma_where_running", pid=self.p.pid)
        self.assertEqual(listed["structuredContent"]["rows"][0]["state"], "healthy")
        across = call("rihma_where_running")
        self.assertEqual(across["structuredContent"]["rows"][0]["deployment"], "web-prod")
        changes = call("rihma_running_changes", pid=self.p.pid, name="web-prod", commit=shas[0])
        self.assertTrue(changes["structuredContent"]["live"])
        self.assertEqual(len(changes["structuredContent"]["commits"]), 2)
        refused = call("rihma_running_follow", pid=self.p.pid, name="api", environment="production",
                       readers=json.dumps([{"kind": "ssh", "machine": "build-server", "template": "docker",
                                            "container": "web"}]))
        self.assertTrue(refused["isError"])
        self.assertIn("SSH reader is added by a person", json.dumps(refused))
        self.assertIsNone(deploy_follow.get(self.p, "api"))


class ParityTest(unittest.TestCase):
    def test_FR_DPL3_AC_7_every_new_control_is_mapped_paged_scoped_and_has_its_chat_and_cli(self):
        mapped = {c["id"] for c in ui_map()["controls"]}
        for control in CONTROLS:
            with self.subTest(control):
                self.assertIn(control, mapped)
                self.assertEqual(control_pages.CONTROL_PAGES[control][0], "destinations")
        surface = next(s for s in scope_table.SURFACES if s[0] == "deployments")
        self.assertEqual(set(surface[3]), set(CONTROLS))
        self.assertEqual(surface[2], ("project",))
        self.assertTrue({"deploy_list", "deploy_changes", "deploy_suggest"} <= parity.READS)
        self.assertEqual(parity.CHAT["deploy_follow"], ("op", "follow_deployment"))
        self.assertEqual(parity.CHAT["deploy_unfollow"], ("op", "unfollow_deployment"))
        self.assertEqual(parity.CHAT["deploy_check"], ("op", "check_deployment"))
        self.assertEqual(parity.CLI_ROUTES["deployments follow"], "post_deployment")
        self.assertEqual(parity.CLI_ROUTES["deployments unfollow"], "post_deployment_remove")
        self.assertEqual(parity.CLI_ROUTES["deployments check"], "post_deployment_check")
        for op in ("follow_deployment", "unfollow_deployment", "check_deployment"):
            self.assertIn(op, assistant_ops.OPS)


if __name__ == "__main__":
    unittest.main()
