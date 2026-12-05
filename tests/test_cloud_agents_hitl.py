"""People in the loop of cloud agents' work (FR-CLD2): the agent channel, the Review, the Swarm, a reply on the pull
request, Ask Rihma, the command line and MCP.

The same fixture as tests/test_cloud_agents.py: a real working copy with agents' commits and a fake gh.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import io
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

import cloud_fixture as cf  # noqa: E402
from test_cloud_agents import DEV, TOKEN, CloudCase, ledger_text, tree  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import (agent_channel, asks, assistant_ops, cloud_agents, cloud_follow, cloud_reply,  # noqa: E402
                    gh_run, project_archive, review, review_marks, swarm)
from kernel.assistant import ask  # noqa: E402

AT_PR16 = "2026-11-28T09:00:00Z"


class ChannelTest(CloudCase):
    def test_FR_CLD2_AC_1_a_new_output_posts_once_in_the_channel_and_an_unchanged_one_posts_nothing(self):
        self.gh.prs[2] = dict(self.gh.prs[2], title="Export orders as CSV for @verifier")
        got = cloud_follow.follow(self.p, **DEV)
        msgs = {m["trace"]["cloud_output"]: m for m in agent_channel.read(self.p)["messages"]
                if (m.get("trace") or {}).get("cloud_output")}
        self.assertEqual(sorted(msgs), sorted(got["seen"]))                         # one post per new output
        pr14 = msgs["pr-14"]
        self.assertEqual(pr14["author"]["kind"], "system")
        for words in ("Codex", "PR #14", "waits for your review", "your turn"):
            self.assertIn(words, pr14["text"])
        self.assertNotIn("@", pr14["text"])                                       # a title's @ mentions nobody
        self.assertIn("(at)verifier", pr14["text"])
        self.assertEqual(pr14["trace"]["agent"], "codex")
        self.assertEqual(msgs["pr-12"]["refs"]["commits"], [self.shas["coauthor"][:12]])
        count = len(agent_channel.read(self.p)["messages"])
        cloud_follow.follow(self.p, **DEV)                                         # nothing changed: nothing posted
        self.assertEqual(len(agent_channel.read(self.p)["messages"]), count)
        self.gh.prs.append(cf.pr(16, "Add a coupon field", author="app/copilot-swe-agent", bot=True,
                                 branch="copilot/coupon", review="REVIEW_REQUIRED", checks=[cf.check("done", "success")]))
        cloud_follow.follow(self.p, person="Dana Example", persona="developer", via="automation AU-0003")
        new = agent_channel.read(self.p)["messages"][count:]
        self.assertEqual([m["trace"]["cloud_output"] for m in new], ["pr-16"])
        self.assertEqual((new[0]["author"]["kind"], new[0]["author"]["name"], new[0]["author"]["operator"]),
                         ("automation", "AU-0003", "Dana Example"))
        self.assertFalse([m for m in agent_channel.read(self.p)["messages"] if m["author"]["kind"] == "rihma"])


class ReviewTest(CloudCase):
    def test_FR_CLD2_AC_2_the_review_lists_the_periods_outputs_and_every_output_still_waiting_first(self):
        cloud_follow.follow(self.p, **DEV)                                         # a week ago: PR 14 waits
        self.clock.advance(days=6)
        self.gh.prs.append(cf.pr(16, "Add a coupon field", author="app/copilot-swe-agent", bot=True, draft=True,
                                 branch="copilot/coupon", updated=AT_PR16))
        cloud_follow.follow(self.p, **DEV)
        calls = len(self.gh.calls)
        since = (self.clock.now() - dt.timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")
        out = review.review(self.factory, person="Dana Example", persona="developer", project=self.p.pid, since=since)
        items = [i for i in next(g for g in out["groups"] if g["id"] == "agents")["items"] if i["kind"].startswith("cloud_")]
        self.assertEqual([i["record"]["output"] for i in items], ["pr-14", "pr-16"])     # the waiting one first
        old, new = items
        self.assertEqual((old["kind"], old["new"], new["kind"], new["new"]), ("cloud_waiting_review", False, "cloud_draft", True))
        self.assertEqual(old["by"], {"type": "agent", "name": "Codex", "harness": "codex", "where": "cloud", "operator": None})
        self.assertEqual([link["href"] for link in old["links"]],
                         [f"#/p/{self.p.pid}/cloud/pr-14", f"https://github.com/{cf.SLUG}/pull/14"])
        self.assertTrue(old["links"][1]["external"])
        self.assertEqual([a["label"] for a in old["actions"]], ["Seen", "Reply to the agent"])
        repo = tree(self.repo["wc"])
        review_marks.mark(self.factory, [old["id"]], person="Dana Example", persona="developer")
        marked = [r["event"] for r in self.p.ledger().records() if r["event"]["kind"] == "review_marked"]
        self.assertEqual(marked[-1]["payload"]["item"], old["id"])
        again = review.review(self.factory, person="Dana Example", persona="developer", project=self.p.pid, since=since)
        seen = next(i for g in again["groups"] for i in g["items"] if i["id"] == old["id"])
        self.assertTrue(seen["reviewed"])
        self.assertEqual(len(self.gh.calls), calls)                                # nothing asked of GitHub
        self.assertEqual(tree(self.repo["wc"]), repo)                              # nothing changed on the host


class SwarmTest(CloudCase):
    def test_FR_CLD2_AC_3_the_swarm_has_a_cloud_band_with_a_lane_per_agent_and_what_waits_on_whom(self):
        self.gh.prs[2] = dict(self.gh.prs[2], updatedAt="2026-11-21T06:00:00Z")    # waiting review for 30 hours
        cloud_follow.follow(self.p, **DEV)
        calls = len(self.gh.calls)
        v = swarm.view(self.p, "24h")
        self.assertIn({"key": "cloud", "label": "Cloud and remote agents"}, v["bands"])
        lanes = {lane["key"]: lane for lane in v["lanes"] if lane.get("band") == "cloud"}
        self.assertIn("cloud:claude-code", lanes)
        self.assertIn("cloud:codex", lanes)
        spans = [m for m in lanes["cloud:claude-code"]["marks"] if m["kind"] == "span"]
        self.assertEqual([m["id"] for m in spans], ["pr-12"])
        self.assertEqual(spans[0]["tone"], "critical")
        needs = {s["item"]: s for s in v["stuck"] if s["lane"].startswith("cloud:")}
        self.assertEqual(needs["pr-12"]["rule"], "waiting_on_agent")
        self.assertEqual(needs["pr-12"]["fix"]["label"], "Reply to the agent")
        self.assertEqual(needs["pr-14"]["rule"], "waiting_on_you")
        self.assertEqual(needs["pr-14"]["fix"], {"kind": "cloud", "label": "Open PR #14",
                                                  "href": f"#/p/{self.p.pid}/cloud/pr-14"})
        self.assertEqual(set(needs["pr-14"]), {"rule", "lane", "item", "said", "fix"})   # as the coding agents' items
        self.assertGreaterEqual(v["summary"]["waiting_on_you"], 1)
        self.assertEqual(len(self.gh.calls), calls)                                # the Swarm never calls gh


class ReplyTest(CloudCase):
    def setUp(self):
        super().setUp()
        cloud_follow.follow(self.p, **DEV)

    def test_FR_CLD2_AC_4_in_a_solo_home_a_reply_is_posted_through_stdin_and_the_next_push_answers_it(self):
        preview = cloud_reply.preview(self.p, "pr-12")
        self.assertEqual((preview["posts"], preview["as"], preview["to"]), (True, "dana-example", "claude-code-cloud"))
        self.assertEqual(preview["said"], "Your reply is posted as a comment on PR #12")
        got = cloud_reply.reply(self.p, "pr-12", "add the timeout test", **DEV)
        self.assertEqual((got["posted"], got["how"]), (True, "comment"))
        sent = self.gh.of("pr comment")
        self.assertEqual(len(sent), 1)
        self.assertEqual(sent[0]["argv"], ["gh", "pr", "comment", f"--repo={cf.SLUG}", "--body-file", "-", "--", "12"])
        self.assertEqual(sent[0]["stdin"], b"add the timeout test\n\n(Rihmasto ask AK-0001)")
        self.assertNotIn("GH_TOKEN", sent[0]["env"])
        self.assertNotIn("GITHUB_TOKEN", sent[0]["env"])
        a = got["ask"]
        self.assertEqual((a["to"], a["source"]["cloud_output"], a["state"]), ("claude-code-cloud", "pr-12", "delivered"))
        self.assertEqual([d["how"] for d in a["delivered"]], ["comment"])
        posted = next(r["event"]["payload"] for r in self.p.ledger().records() if r["event"]["kind"] == "cloud_reply_posted")
        self.assertEqual(set(posted), {"output", "ask", "number", "how", "person", "persona"})
        self.assertNotIn("timeout test", ledger_text(self.p))
        before = next(o for o in cloud_agents.view(self.p, "7d")["outputs"] if o["id"] == "pr-14")
        self.assertEqual(before["turn"], "person")                                 # PR 14 waits on the person
        self.assertEqual(cloud_agents.snapshot(self.p)["seen"]["pr-14"]["turn"], "person")
        self.assertTrue(cloud_reply.reply(self.p, "pr-14", "rename the export column", **DEV)["posted"])
        after = next(o for o in cloud_agents.view(self.p, "7d")["outputs"] if o["id"] == "pr-14")
        self.assertEqual(after["turn"], "agent")                   # the agent's turn after the reply, not a cached page
        self.assertEqual(cloud_agents.snapshot(self.p)["seen"]["pr-14"]["turn"], "agent")   # Review, Swarm, across
        self.assertFalse([w for w in cloud_agents.across(self.factory)["waiting"] if w["id"] == "pr-14"])
        self.clock.advance(hours=1)
        later = (self.clock.now() + dt.timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.gh.prs[1] = dict(self.gh.prs[1], updatedAt=later, commits=[
            *self.gh.prs[1]["commits"], cf.pr_commit("f" * 40, "Add the timeout test", at=later)])
        followed = cloud_follow.follow(self.p, **DEV)
        self.assertEqual(followed["answered"], ["AK-0001"])
        done = asks.get(self.p, "AK-0001")
        self.assertEqual((done["state"], done["answer"]["via"]), ("answered", "cloud"))
        self.assertIn("pushed ffffffffffff", done["answer"]["text"])
        msg = next(m for m in agent_channel.read(self.p)["messages"] if m["id"] == done["answer"]["id"])
        self.assertEqual((msg["author"]["name"], msg["author"]["operator"]), ("claude-code-cloud", "Dana Example"))

    def test_FR_CLD2_AC_5_under_its_access_file_or_for_another_person_nothing_is_posted_as_this_server(self):
        from test_access import write_access

        from kernel import cloud_chat, team, teams

        team.name_solo(self.factory, "Sam Owner")
        other = cloud_reply.reply(self.p, "pr-14", "please rebase", **DEV)          # Dana is not the home's person
        self.assertEqual((other["posted"], other["how"], self.gh.of("pr comment")), (False, "copy", []))
        self.assertIn("only the person this home was set up for posts", other["said"])
        self.assertTrue(cloud_reply.preview(self.p, "pr-14", "Sam Owner")["posts"])
        write_access(self.factory)
        self.assertEqual((team.mode(self.factory), teams.is_solo(self.factory)), ("it", True))
        cloud_agents.clear_cache()
        preview = cloud_reply.preview(self.p, "pr-14", "Sam Owner")
        self.assertEqual((preview["posts"], preview["as"]), (False, None))
        got = cloud_reply.reply(self.p, "pr-14", "please rebase", person="Sam Owner", persona="developer")
        self.assertEqual(self.gh.of("pr comment"), [])                             # nothing sent under its account
        self.assertEqual((got["posted"], got["how"]), (False, "copy"))
        self.assertIn("under IT's access file, Rihmasto never comments under this server's GitHub account", got["said"])
        said = [c["said"] for c in cloud_agents.view(self.p, "7d", fresh=True)["cannot_see"]]
        self.assertIn("Read with the GitHub sign-in of the computer this cockpit runs on", said)
        chat = cloud_chat.answer(self.factory, "tell the agent on PR 14 to rebase", self.p, "developer")
        self.assertIn("drafted for you to paste as a comment: under IT's access file", chat["answer"])
        self.assertNotIn("under your GitHub sign-in", chat["answer"])

    def test_FR_CLD2_AC_5_in_a_team_or_signed_out_nothing_is_sent_and_the_reply_is_drafted_to_paste(self):
        with mock.patch("kernel.teams.is_solo", return_value=False):
            got = cloud_reply.reply(self.p, "pr-12", "add the timeout test", **DEV)
        self.assertEqual(self.gh.of("pr comment"), [])                             # nothing sent to GitHub
        self.assertEqual((got["posted"], got["how"]), (False, "copy"))
        self.assertEqual(got["copy"], "add the timeout test\n\n(Rihmasto ask AK-0001)")
        self.assertEqual(got["url"], f"https://github.com/{cf.SLUG}/pull/12")
        self.assertIn("in a team, Rihmasto never comments under this server's GitHub account", got["said"])
        self.assertIn(f"Paste it as a comment on https://github.com/{cf.SLUG}/pull/12", got["said"])
        self.assertEqual((got["ask"]["state"], [d["how"] for d in got["ask"]["delivered"]]), ("delivered", ["copy"]))
        self.use(cf.FakeGh(cf.four_prs(self.shas), signed_in=False))
        second = cloud_reply.reply(self.p, "pr-14", "please rebase", **DEV)
        self.assertEqual((second["posted"], self.gh.of("pr comment")), (False, []))
        self.assertIn("GitHub is not signed in on this computer", second["said"])
        made = asks.reply_link(self.p, "AK-0001", base="http://127.0.0.1:8787", **DEV)
        asks.answer_by_link(self.factory, made["token"], "Added the test in a new commit")
        self.assertEqual(asks.get(self.p, "AK-0001")["state"], "answered")


class ChatTest(CloudCase):
    def answer(self, q, project=True):
        return ask(self.factory, q, persona="developer", project_id=self.p.pid if project else None,
                   person="Dana Example")

    def test_FR_CLD2_AC_6_ask_rihma_answers_from_the_view_by_rule_with_the_next_step_first(self):
        cloud_follow.follow(self.p, **DEV)
        did = self.answer("what did the cloud agents do on Webshop today?")
        self.assertEqual((did["by"], did["matches"]), ("rule", ["cloud"]))
        self.assertTrue(did["answer"].startswith("On Webshop, in the last 24 hours: PR #14 by Codex for dana-example "
                                                 "waits for your review: open it."), did["answer"])
        self.assertEqual(did["navigate"], {"route": f"#/p/{self.p.pid}/cloud", "control": "cloud_outputs"})
        waiting = self.answer("which agent PRs wait for my review?")
        self.assertTrue(waiting["answer"].startswith("1 agent output(s) wait on you on Webshop"), waiting["answer"])
        state = self.answer("is CI green on the agent's PR 14?")
        self.assertEqual(state["answer"], "PR #14 by Codex for dana-example waits for your review: CI passed, review "
                                          "required.")
        self.assertEqual(self.answer("is CI green on PR 14?")["answer"], state["answer"])    # the plain question too
        self.assertEqual(self.answer("is CI green on PR 14?")["matches"], ["cloud"])
        missing = self.answer("is CI green on PR 99?")
        self.assertEqual(missing["answer"], "No agent pull request #99 on Webshop in the last 7 days.")
        self.assertEqual(missing["navigate"], {"route": f"#/p/{self.p.pid}/cloud", "control": "cloud_outputs"})
        across = self.answer("what did the cloud agents do today?", project=False)
        self.assertEqual(across["navigate"], {"route": "#/agents", "control": "cloud_across"})
        self.assertTrue(across["answer"].startswith("1 agent output waiting on you across 1 project"), across["answer"])
        self.use(cf.FakeGh(signed_in=False))
        cloud_agents.clear_cache()
        why = self.answer("why don't I see the cloud agents?")
        self.assertTrue(why["answer"].startswith("Pull requests not measured: GitHub is not signed in"), why["answer"])
        self.assertIn("Run gh auth login on this machine (you sign in yourself)", why["answer"])
        self.assertEqual(why["navigate"]["control"], "cloud_why")
        blind = self.answer("which agent PRs wait for my review?")                 # not measured, never "nothing"
        self.assertTrue(blind["answer"].startswith("Not measured: Pull requests not measured: GitHub is not signed in"),
                        blind["answer"])
        self.assertIn("Run gh auth login on this machine (you sign in yourself)", [s["text"] for s in blind["steps"]])


class ProposalTest(CockpitTestCase):
    def setUp(self):
        super().setUp()
        env = mock.patch.dict(os.environ, {"RIHMA_AGENTS_HOME": str(self.tmp / "agents-home"), "GH_TOKEN": TOKEN})
        env.start()
        self.addCleanup(env.stop)
        repo = cf.repos(self.tmp / "src")
        self.gh = cf.FakeGh(cf.four_prs(repo["shas"]))
        patch = mock.patch.dict(gh_run.RUNNER, {"gh": self.gh})
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(cloud_agents.clear_cache)
        self.p = cf.attach(self.new(title="Webshop"), repo["wc"])
        cloud_follow.follow(self.p, **DEV)

    def propose(self, q, persona="developer"):
        return ask(self.factory, q, persona=persona, project_id=self.p.pid, person="Dana Example")

    def test_FR_CLD2_AC_7_each_write_is_one_checked_proposal_and_confirm_sends_the_clicks_request(self):
        want = {"treat the label ai-generated as an agent here": ("declare_cloud_agent", "/cloud/identities"),
                "treat nightly-bot as an agent for all projects": ("declare_cloud_agent", "/cloud/identities"),
                "follow the cloud agents every 15 minutes": ("add_automation", "/api/automations"),
                "read the cloud agents now": ("follow_cloud_agents", "/cloud/follow"),
                "tell the agent on PR 12 to add tests": ("reply_cloud_output", "/cloud/reply")}
        for q, (op, path) in want.items():
            out = self.propose(q)
            self.assertEqual(len(out["propose"]), 1, (q, out))
            prop = out["propose"][0]
            self.assertEqual(prop["args"]["op"], op, q)
            args = {k: v for k, v in prop["args"].items() if k not in ("call", "control", "summary")}
            self.assertIsNone(assistant_ops.check(self.factory, self.p, "developer", args), q)
            call = prop["args"]["call"]
            self.assertTrue(call["path"].endswith(path), (q, call))
            status, done, _ = self.call(call["method"], call["path"], {**call["body"], **DEV})
            self.assertIn(status, (200, 201), (q, done))
        ids = self.call("GET", f"/api/projects/{self.p.pid}/cloud/identities")[1]
        self.assertEqual([x["match"] for x in ids["project"]], [{"labels": ["ai-generated"]}])
        self.assertEqual([x["match"] for x in ids["platform"]], [{"logins": ["nightly-bot"]}])
        draft = next(prop for prop in [self.propose("follow the cloud agents every 15 minutes")["propose"][0]])
        self.assertEqual(draft["args"]["automation"]["action"], {"kind": "cloud_follow"})
        self.assertEqual(draft["args"]["automation"]["scope"], {"kind": "project", "projects": [self.p.pid]})
        self.assertEqual(asks.get(self.p, "AK-0001")["text"], "add tests")
        owner = self.propose("treat nightly-bot as an agent for all projects", persona="product_owner")
        self.assertEqual(owner["propose"], [])
        self.assertIn("kept by the developer or it persona, not product owner", owner["answer"])

    def test_FR_CLD2_AC_7_the_homes_identities_answer_and_take_a_platform_identity_on_a_fresh_home(self):
        from kernel.learn import FACTORY_PID
        self.assertNotIn(FACTORY_PID, [p.pid for p in self.factory.projects()])   # nothing made the home's own yet
        status, ids, _ = self.call("GET", f"/api/projects/{FACTORY_PID}/cloud/identities")
        self.assertEqual((status, ids["platform"]), (200, []))                    # the Agent activity page's card
        status, _, _ = self.call("POST", f"/api/projects/{FACTORY_PID}/cloud/identities",
                                 {"scope": "platform", "identity": {"name": "nightly", "kind": "scheduled",
                                                                    "match": {"logins": ["nightly-bot"]}}, **DEV})
        self.assertEqual(status, 200)
        ids = self.call("GET", f"/api/projects/{FACTORY_PID}/cloud/identities")[1]
        self.assertEqual([x["match"] for x in ids["platform"]], [{"logins": ["nightly-bot"]}])

    def test_FR_CLD2_AC_8_the_command_line_and_mcp_give_the_routes_answers_and_refuse_where_the_route_does(self):
        from kernel.cli import main
        from mcp.server import RihmaMCP

        def cli(*argv):
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = main(["--home", str(self.factory.home), "cloud", *argv])
            return code, (json.loads(out.getvalue()) if out.getvalue().strip() else None), err.getvalue()

        pid, sign = self.p.pid, ["--person", "Dana Example", "--persona", "developer"]
        route = self.call("GET", f"/api/projects/{pid}/cloud?window=7d")[1]
        code, listed, _ = cli("list", pid, "--window", "7d")
        self.assertEqual((code, [o["id"] for o in listed["outputs"]]), (0, [o["id"] for o in route["outputs"]]))
        code, shown, _ = cli("show", pid, "pr-14")
        self.assertEqual(shown["output"]["state"], self.call("GET", f"/api/projects/{pid}/cloud/output?id=pr-14")[1]
                         ["output"]["state"])
        self.assertEqual(cli("follow", pid, *sign)[0], 0)
        code, _, _ = cli("declare", pid, "--name", "nightly", "--login", "nightly-bot", "--kind", "scheduled", *sign)
        self.assertEqual(code, 0)
        self.assertEqual(cli("identities", pid)[1]["project"],
                         self.call("GET", f"/api/projects/{pid}/cloud/identities")[1]["project"])
        self.assertEqual(cli("forget", pid, "--name", "nightly", *sign)[0], 0)
        self.assertEqual(cli("ignore", pid, "--name", "dependabot", *sign)[0], 0)
        code, replied, _ = cli("reply", pid, "pr-12", "--text", "add tests", "--draft", *sign)
        self.assertEqual((code, replied["how"], self.gh.of("pr comment")), (0, "copy", []))
        kinds = [r["event"]["kind"] for r in self.p.ledger().records()]
        for kind in ("cloud_identity_declared", "cloud_identity_removed", "cloud_identity_ignored", "ask_created"):
            self.assertIn(kind, kinds)
        code, _, err = cli("show", pid, "pr-999")
        self.assertEqual(code, 2)
        self.assertEqual(err.count("\n"), 1)
        self.assertTrue(err.startswith("rihmasto cloud show: "), err)
        server = RihmaMCP(self.factory, person="Dana Example", persona="developer", lanes_root=self.tmp / "no-lanes")

        def tool(name, **arguments):
            return server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                  "params": {"name": name, "arguments": arguments}})["result"]

        outputs = json.loads(tool("rihma_cloud_outputs", pid=pid, window="7d")["content"][0]["text"])
        route = self.call("GET", f"/api/projects/{pid}/cloud?window=7d")[1]       # after the CLI's ignore
        self.assertEqual([o["id"] for o in outputs["outputs"]], [o["id"] for o in route["outputs"]])
        self.assertFalse(tool("rihma_cloud_follow", pid=pid).get("isError"))
        project_archive.archive(self.factory, pid, person="Dana Example", persona="it", reason="done")
        status, _, _ = self.call("POST", f"/api/projects/{pid}/cloud/follow", DEV)
        self.assertIn(status, (400, 403, 409))
        self.assertTrue(tool("rihma_cloud_follow", pid=pid).get("isError"))


if __name__ == "__main__":
    unittest.main()
