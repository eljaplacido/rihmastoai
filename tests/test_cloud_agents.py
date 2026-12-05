"""Cloud and remote agents' outputs, followed and attributed per project (FR-CLD1).

A real git working copy cloned from a bare origin (tests/cloud_fixture.py) and a fake gh behind kernel/gh_run.py's
runner: nothing reaches a real host, and the environment's GitHub tokens are set first so a test sees them dropped.
"""

from __future__ import annotations

import contextlib
import functools
import io
import json
import os
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

import cloud_fixture as cf  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import (adopt_origin, cloud_agents, cloud_follow, cloud_git, cloud_hook, cloud_rules,  # noqa: E402
                    gh_run, project_archive, project_origin, team_access)
from kernel.canon import DecisionRefused  # noqa: E402
from kernel.learn import factory_project  # noqa: E402

DEV = {"person": "Dana Example", "persona": "developer"}
TOKEN = "ghp_" + "Q" * 36


def tree(root: Path) -> dict[str, bytes]:
    return {str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def ledger_text(project) -> str:
    return json.dumps([r["event"] for r in project.ledger().records()], ensure_ascii=False)


class CloudCase(FactoryTestCase):
    """A Webshop project attached to a working copy whose origin holds agents' work, and a fake gh."""

    prs: list | None = None

    def setUp(self):
        super().setUp()
        env = mock.patch.dict(os.environ, {"RIHMA_AGENTS_HOME": str(self.tmp / "agents-home"), "GH_TOKEN": TOKEN,
                                           "GITHUB_TOKEN": TOKEN})
        env.start()
        self.addCleanup(env.stop)
        self.repo = cf.repos(self.tmp / "src")
        self.shas = self.repo["shas"]
        self.p = cf.attach(self.new(title="Webshop"), self.repo["wc"])
        self.gh = cf.FakeGh(cf.four_prs(self.shas) if self.prs is None else self.prs)
        self.use(self.gh)
        self.refreshed = []
        patch = mock.patch.object(adopt_origin, "refresh", lambda *a, **k: self.refreshed.append(a))
        patch.start()
        self.addCleanup(patch.stop)
        cloud_agents.clear_cache()
        self.addCleanup(cloud_agents.clear_cache)

    def use(self, gh):
        patch = mock.patch.dict(gh_run.RUNNER, {"gh": gh})
        patch.start()
        self.addCleanup(patch.stop)
        self.gh = gh

    def view(self, project=None, window="24h"):
        return cloud_agents.view(project or self.p, window, fresh=True)

    @staticmethod
    def by_id(v):
        return {o["id"]: o for o in v["outputs"]}


class AttributionTest(CloudCase):
    prs = []

    def test_FR_CLD1_AC_1_agents_commits_and_branches_are_attributed_by_rule_and_a_persons_own_work_is_not_listed(self):
        home, ledger = self.factory.home, len(self.p.ledger().records())
        before = tree(home)
        v = self.view()
        out = self.by_id(v)
        co = out["commit-" + self.shas["coauthor"][:12]]
        self.assertEqual((co["agent"], co["confidence"]), ("claude-code", "certain"))
        self.assertIn("Co-Authored-By", co["matched_by"])
        session = out["commit-" + self.shas["session"][:12]]
        self.assertEqual((session["agent"], session["confidence"], session["matched_by"]),
                         ("claude-code", "certain", "its session link"))
        bot = out["commit-" + self.shas["bot"][:12]]
        self.assertEqual((bot["agent"], bot["agent_kind"], bot["confidence"]), ("dependabot", "dependency_bot", "certain"))
        groups = {a["name"]: a for a in v["agents"]}
        self.assertEqual(groups["dependabot"]["kind"], "dependency_bot")
        self.assertEqual(groups["dependabot"]["outputs"], [bot["id"]])           # in its own group
        branch = out["branch-claude/fix-login"]
        self.assertEqual((branch["agent"], branch["confidence"], branch["state"]), ("claude-code", "inferred", "pushed"))
        self.assertIn("branch prefix claude/", branch["matched_by"])
        listed = {s for o in v["outputs"] for s in o.get("commits") or []} | set(out)
        self.assertNotIn(self.shas["person"][:12], listed)
        self.assertNotIn("commit-" + self.shas["person"][:12], listed)
        self.assertTrue(v["measured"]["git"])
        self.assertEqual(tree(home), before)                                     # a read writes nothing
        self.assertEqual(len(self.p.ledger().records()), ledger)


class PullRequestTest(CloudCase):
    def test_FR_CLD1_AC_2_pull_requests_have_one_state_whose_turn_and_fold_their_commits(self):
        cloud_rules.declare(self.factory, None, {"name": "nightly", "kind": "scheduled",
                                                 "match": {"logins": ["nightly-bot"]}}, scope="platform", **DEV)
        out = self.by_id(self.view())
        self.assertEqual({k: out[k]["state"] for k in ("pr-11", "pr-12", "pr-14", "pr-15")},
                         {"pr-11": "draft", "pr-12": "ci_failed", "pr-14": "waiting_review", "pr-15": "merged"})
        self.assertEqual((out["pr-12"]["turn"], out["pr-14"]["turn"]), ("agent", "person"))
        self.assertEqual(out["pr-12"]["by"], "Claude Code for dana-example")
        self.assertEqual(out["pr-11"]["agent"], "copilot")
        self.assertEqual(out["pr-14"]["agent"], "codex")
        self.assertEqual(out["pr-15"]["agent"], "nightly")
        for n in (11, 12, 14, 15):
            self.assertEqual(out[f"pr-{n}"]["url"], f"https://github.com/{cf.SLUG}/pull/{n}")
        self.assertEqual((out["pr-11"]["ci"], out["pr-12"]["ci"], out["pr-14"]["ci"]), ("running", "failed", "passed"))
        self.assertEqual((out["pr-14"]["review"], out["pr-15"]["review"]), ("required", "approved"))
        co = self.shas["coauthor"][:12]
        self.assertIn(co, out["pr-12"]["commits"])                               # the PR's commit is folded into it
        self.assertNotIn("commit-" + co, out)

    def test_FR_CLD1_AC_3_declared_identities_have_their_scope_ignores_are_per_project_and_values_stay_out_of_the_ledger(self):
        other = cf.attach(self.new(title="Orders"), self.repo["wc"])
        self.gh.prs = [cf.pr(21, "Nightly refresh", author="nightly-bot", branch="nightly/one"),
                       cf.pr(22, "Tidy the README", author="dana-example", branch="docs/readme", labels=["ai-generated"])]
        cloud_rules.declare(self.factory, None, {"name": "nightly", "kind": "scheduled",
                                                 "match": {"logins": ["nightly-bot"], "workflows": ["Nightly agent"]}},
                            scope="platform", **DEV)
        cloud_rules.declare(self.factory, self.p, {"name": "labelled", "match": {"labels": ["ai-generated"]}},
                            scope="project", **DEV)
        cloud_rules.ignore(self.factory, self.p, "dependabot", on=True, **DEV)
        here, there = self.by_id(self.view()), self.by_id(self.view(other))
        self.assertTrue(here["pr-21"]["matched_by"].startswith("declared for all projects"))
        self.assertTrue(there["pr-21"]["matched_by"].startswith("declared for all projects"))
        self.assertTrue(here["pr-22"]["matched_by"].startswith("declared for this project"))
        self.assertNotIn("pr-22", there)                                         # the label counts on one project only
        bot = "commit-" + self.shas["bot"][:12]
        self.assertNotIn(bot, here)                                              # ignored here
        self.assertEqual(there[bot]["agent"], "dependabot")                      # still an agent elsewhere
        ids = cloud_rules.identities(self.factory, self.p)
        self.assertEqual([(x["name"], x["scope"]) for x in ids["platform"]], [("nightly", "platform")])
        self.assertEqual([(x["name"], x["scope"]) for x in ids["project"]], [("labelled", "project")])
        self.assertEqual(ids["ignored"], ["dependabot"])
        with self.assertRaises(DecisionRefused) as refused:
            cloud_rules.declare(self.factory, None, {"name": "other", "match": {"logins": ["x"]}}, scope="platform",
                                person="Dana Example", persona="product_owner")
        self.assertIn("developer or it persona", str(refused.exception))
        fp = factory_project(self.factory)
        rec = next(r["event"]["payload"] for r in fp.ledger().records() if r["event"]["kind"] == "cloud_identity_declared")
        self.assertEqual((rec["name"], rec["scope"], rec["matches"]), ("nightly", "platform", {"logins": 1, "workflows": 1}))
        text = ledger_text(fp) + ledger_text(self.p)
        for value in ("nightly-bot", "Nightly agent", "ai-generated"):
            self.assertNotIn(value, text)                                        # match values are never recorded


class HostileTest(CloudCase):
    def test_FR_CLD1_AC_4_no_value_from_an_answer_reaches_an_option_and_gh_runs_as_the_person_without_tokens(self):
        argvs = []
        real = cloud_git._git

        def git(cwd, *args, timeout=cloud_git.TIMEOUT):
            argvs.append(list(args))
            code, out = real(cwd, *args, timeout=timeout)
            if args[0] == "for-each-ref":
                out += "refs/remotes/origin/--upload-pack=x\x1f" + "a" * 40 + "\x1f2026-11-22T10:00:00+00:00\n"
            return code, out

        evil = cf.pr(31, "Fix " + TOKEN + " for @analyst", author="app/copilot-swe-agent", bot=True,
                     branch="copilot/fix", url="javascript:alert(1)")
        self.gh.prs = [evil, dict(cf.pr(32, "Bad number", author="dependabot[bot]", bot=True), number="12; rm"),
                       cf.pr(33, "Bad branch", author="dependabot[bot]", bot=True, branch="--upload-pack=x")]
        with mock.patch.object(cloud_git, "read", functools.partial(cloud_git.read, git=git)):
            v = self.view()
        out = self.by_id(v)
        self.assert_git_argv_plain(argvs)
        said = " ".join(c["said"] for c in v["cannot_see"])
        self.assertIn("1 branch name(s) not read", said)
        self.assertIn("2 answer(s) from GitHub not read", said)
        self.assertEqual(sorted(k for k in out if k.startswith("pr-")), ["pr-31"])
        self.assertEqual(out["pr-31"]["url"], f"https://github.com/{cf.SLUG}/pull/31")   # rebuilt, never the answer's
        self.assertIn("[redacted]", out["pr-31"]["title"])
        self.assertNotIn(TOKEN, json.dumps(v))
        self.assert_gh_as_the_person()

    def assert_git_argv_plain(self, argvs):
        self.assertFalse([a for argv in argvs for a in argv if "upload-pack" in a])
        log = next(a for a in argvs if a[0] == "log")
        self.assertRegex(log[1], r"\A--since=\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ\Z")
        refs = [a for a in log[2:] if not a.startswith("--")]
        self.assertTrue(refs and all(re.match(r"\^?refs/remotes/", a) for a in refs), refs)

    def assert_gh_as_the_person(self):
        self.assertTrue(self.gh.calls)
        for call in self.gh.calls:
            self.assertNotIn("GH_TOKEN", call["env"])
            self.assertNotIn("GITHUB_TOKEN", call["env"])
            self.assertEqual(call["env"]["GH_PROMPT_DISABLED"], "1")
            self.assertIsNone(call["stdin"])                                      # a read never gets the cockpit's stdin
            if call["argv"][1] in ("pr", "run"):
                self.assertIn(f"--repo={cf.SLUG}", call["argv"])
                self.assertNotIn("-R", call["argv"])
        search = next(c["argv"] for c in self.gh.of("pr list"))
        self.assertRegex(search[search.index("--search") + 1], r"\Aupdated:>=\d{4}-\d\d-\d\d\Z")

    def test_FR_CLD1_AC_4_an_option_looking_repository_is_not_read_and_a_hanging_gh_is_not_measured(self):
        with mock.patch.object(project_origin, "origin", return_value={"kind": "github", "slug": "-R/evil"}):
            v = self.view()
        self.assertFalse(v["measured"]["forge"])
        self.assertIn("not a plain owner/name", v["cannot_see"][0]["said"])
        self.assertEqual(self.gh.of("pr list"), [])
        cloud_agents.clear_cache()
        self.use(cf.FakeGh(cf.four_prs(self.shas), hang=("pr list",)))
        v = self.view()
        self.assertFalse(v["measured"]["forge"])
        self.assertIn("GitHub did not answer in 30 s", v["cannot_see"][0]["said"])
        self.assertIsNone(v["kpis"]["waiting_on_you"])


class NotMeasuredTest(CloudCase):
    def assert_git_still_read(self, v):
        self.assertTrue(v["measured"]["git"])
        self.assertIn("commit-" + self.shas["bot"][:12], self.by_id(v))
        self.assertTrue(v["fresh"]["said"].startswith("As of the last fetch in the working copy at "))
        self.assertEqual({k: v["kpis"][k] for k in ("waiting_on_you", "waiting_on_agent", "ci_failing", "merged")},
                         dict.fromkeys(("waiting_on_you", "waiting_on_agent", "ci_failing", "merged")))   # never 0
        self.assertIsNotNone(v["kpis"]["outputs"])

    def test_FR_CLD1_AC_5_what_cannot_be_read_is_not_measured_with_its_reason_and_fix(self):
        self.use(cf.FakeGh(missing=True))
        v = self.view()
        self.assertFalse(v["measured"]["forge"])
        self.assertIn("Install the GitHub CLI (gh) on this computer (cli.github.com)", v["cannot_see"][0]["fix"])
        self.assert_git_still_read(v)
        cloud_agents.clear_cache()
        self.use(cf.FakeGh(signed_in=False))
        v = self.view()
        self.assertIn("not signed in", v["cannot_see"][0]["said"])
        self.assertIn("Run gh auth login on this machine (you sign in yourself)", v["cannot_see"][0]["fix"])
        self.assertIn("Then use Test connection: GitHub", v["cannot_see"][0]["fix"])
        self.assertEqual(v["cannot_see"][0]["control"], "reach_test")
        self.assert_git_still_read(v)
        cloud_agents.clear_cache()
        cf.git(self.repo["wc"], "remote", "set-url", "origin", "https://gitlab.com/owner/webshop.git")
        project_origin.clear_cache()
        v = self.view()
        self.assertIn("merge requests are not read for GitLab yet, commits and branches are read from git",
                      v["cannot_see"][0]["said"])
        self.assert_git_still_read(v)
        bare = self.new(title="Somewhere else")
        v = self.view(bare)
        self.assertEqual(v["measured"], {"git": False, "forge": False})
        self.assertIn("its code is not on this computer", " ".join(c["said"] for c in v["cannot_see"]))
        self.assertIsNone(v["kpis"]["outputs"])
        self.assertTrue(v["said"].startswith("Not measured"))


class FollowTest(CloudCase):
    def test_FR_CLD1_AC_6_following_records_what_is_new_or_changed_and_nothing_when_idle_never_a_title_or_login(self):
        first = cloud_follow.follow(self.p, **DEV)
        recs = [r["event"] for r in self.p.ledger().records()]
        seen = [e for e in recs if e["kind"] == "cloud_output_seen"]
        self.assertEqual(sorted(e["payload"]["output"] for e in seen), sorted(first["seen"]))
        self.assertEqual(len(seen), len(self.view(window="7d")["outputs"]))
        count = len(self.p.ledger().records())
        a = {"id": "AU-0001", "owner": DEV}
        for _ in range(2):                                                        # the schedule, nothing new: idle
            self.assertEqual(cloud_hook.run(self.factory, a, {"project": self.p.pid}, None)["outcome"], "nothing")
        self.assertEqual(len(self.p.ledger().records()), count)
        self.gh.prs[2] = dict(self.gh.prs[2], statusCheckRollup=[cf.check("done", "failure")],
                              updatedAt="2026-11-22T11:00:00Z")
        got = cloud_hook.run(self.factory, a, {"project": self.p.pid}, None)
        self.assertEqual(got["outcome"], "done")
        changed = [r["event"] for r in self.p.ledger().records() if r["event"]["kind"] == "cloud_output_changed"]
        self.assertEqual([(e["payload"]["output"], e["payload"]["from"], e["payload"]["to"]) for e in changed],
                         [("pr-14", "waiting_review", "ci_failed")])
        for e in seen + changed:
            pl = e["payload"]
            for key in ("output", "agent", "harness", "matched_by", "state", "ci", "review", "via", "person"):
                self.assertIn(key, pl)
        self.assertEqual(seen[0]["payload"]["via"], "person")
        self.assertEqual(changed[0]["payload"]["via"], "automation AU-0001")
        pr = next(e for e in seen if e["payload"]["output"] == "pr-14")["payload"]
        self.assertEqual(pr["number"], 14)                                      # the url is rebuilt from it
        self.assertNotIn("url", pr)
        self.assertNotIn("github.com/", ledger_text(self.p))                     # no address in the ledger
        text = ledger_text(self.p)
        for never in ("Export orders", "Fix the login", "dana-example", "example.org", "example.com", "chatgpt.com"):
            self.assertNotIn(never, text)
        from kernel import devtrace

        trail = devtrace.trace(self.p, harness="codex")["items"]
        whos = {i["kind"]: i["who"] for i in trail}
        self.assertEqual(whos["cloud_output_seen"]["kind"], "agent")              # Read now: the agent acted
        self.assertEqual(whos["cloud_output_seen"]["harness"], "codex")
        self.assertEqual(whos["cloud_output_changed"]["kind"], "automation")      # the schedule: the automation acted
        self.assertEqual((whos["cloud_output_changed"]["name"], whos["cloud_output_changed"]["operator"],
                          whos["cloud_output_changed"]["harness"]), ("AU-0001", "Dana Example", "codex"))

    def test_FR_CLD1_AC_6_a_follow_records_at_most_fifty_and_says_how_many_more(self):
        many = [cf.pr(100 + i, f"Change {i}", author="app/copilot-swe-agent", bot=True, branch=f"copilot/c{i}")
                for i in range(60)]
        far = self.new(title="Far away")
        self.use(cf.FakeGh(many))
        with mock.patch.object(project_origin, "origin", return_value={"kind": "github", "slug": cf.SLUG}):
            got = cloud_follow.follow(far, **DEV)
        self.assertEqual((len(got["seen"]), got["more"]), (50, 10))
        self.assertIn("10 more next time", got["said"])
        self.assertEqual(sum(1 for r in far.ledger().records() if r["event"]["kind"] == "cloud_output_seen"), 50)
        followed = next(r["event"]["payload"] for r in far.ledger().records() if r["event"]["kind"] == "cloud_followed")
        self.assertEqual(followed["more"], 10)


    def test_FR_CLD1_AC_6_an_output_whose_state_did_not_change_keeps_a_fresh_snapshot_without_a_record(self):
        cloud_follow.follow(self.p, **DEV)
        count = len(self.p.ledger().records())
        later = "2026-11-22T12:00:00Z"
        self.gh.prs[1] = dict(self.gh.prs[1], title="Fix the login timeout, take two", updatedAt=later, commits=[
            *self.gh.prs[1]["commits"], cf.pr_commit("e" * 40, "Retry the login", at=later)])
        cloud_agents.clear_cache()
        cloud_follow.follow(self.p, **DEV)
        now = self.by_id(self.view(window="7d"))["pr-12"]
        kept = cloud_agents.snapshot(self.p)["seen"]["pr-12"]
        self.assertEqual(kept["state"], "ci_failed")                              # the same state: nothing recorded
        self.assertEqual(len(self.p.ledger().records()), count)
        self.assertEqual((kept["last_commit_at"], kept["updated_at"]), (now["last_commit_at"], now["updated_at"]))
        self.assertEqual(kept["title"], "Fix the login timeout, take two")       # Review and Swarm read it fresh
        self.assertIsInstance(kept["seq"], int)                                   # Seen still finds its record


class AcrossTest(CockpitTestCase):
    def setUp(self):
        super().setUp()
        env = mock.patch.dict(os.environ, {"RIHMA_AGENTS_HOME": str(self.tmp / "agents-home")})
        env.start()
        self.addCleanup(env.stop)
        repo = cf.repos(self.tmp / "src")
        self.gh = cf.FakeGh(cf.four_prs(repo["shas"]))
        patch = mock.patch.dict(gh_run.RUNNER, {"gh": self.gh})
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(cloud_agents.clear_cache)
        self.a, self.b, self.c = (cf.attach(self.new(title=t), repo["wc"]) for t in ("Webshop", "Orders", "Archive"))
        for p in (self.a, self.b, self.c):
            cloud_follow.follow(p, **DEV)
        project_archive.archive(self.factory, self.c.pid, person="Dana Example", persona="it", reason="done")

    def test_FR_CLD1_AC_7_whats_waiting_across_projects_reads_the_snapshots_for_whoever_may_see_them(self):
        calls = len(self.gh.calls)
        member = cloud_agents.across(team_access.Seen(self.factory, frozenset({self.a.pid})))
        self.assertEqual({w["project"] for w in member["waiting"]}, {self.a.pid})
        status, route, _ = self.call("GET", "/api/cloud")
        self.assertEqual(status, 200, route)
        self.assertEqual({w["project"] for w in route["waiting"]}, {self.a.pid, self.b.pid})
        self.assertNotIn(self.c.pid, {r["project"] for r in route["projects"]})
        self.assertEqual([w["id"] for w in route["waiting"]], ["pr-14", "pr-14"])
        stamps = [w["updated_at"] for w in route["waiting"]]
        self.assertEqual(stamps, sorted(stamps, reverse=True))                   # newest first
        from kernel.cli import main

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(main(["--home", str(self.factory.home), "cloud", "waiting"]), 0)
        cli = json.loads(buf.getvalue())
        from mcp.server import RihmaMCP

        server = RihmaMCP(self.factory, person="Dana Example", persona="developer", lanes_root=self.tmp / "no-lanes")
        res = server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                             "params": {"name": "rihma_cloud_waiting", "arguments": {}}})["result"]
        mcp_out = json.loads(res["content"][0]["text"])
        key = [(w["project"], w["id"]) for w in route["waiting"]]
        self.assertEqual([(w["project"], w["id"]) for w in cli["waiting"]], key)
        self.assertEqual([(w["project"], w["id"]) for w in mcp_out["waiting"]], key)
        self.assertEqual(len(self.gh.calls), calls)                              # no gh call: the snapshots only

    def test_FR_CLD1_AC_7_a_project_whose_last_follow_could_not_read_github_is_not_measured_never_0(self):
        self.gh.signed_in = False
        cloud_agents.clear_cache()
        cloud_follow.follow(self.b, **DEV)
        out = cloud_agents.across(self.factory)
        rows = {r["project"]: r for r in out["projects"]}
        self.assertEqual((rows[self.b.pid]["waiting_on_you"], rows[self.b.pid]["waiting_on_agent"]), (None, None))
        self.assertIn("not signed in", rows[self.b.pid]["why"])
        self.assertEqual({w["project"] for w in out["waiting"]}, {self.a.pid})
        self.assertIn("Not measured on Orders: GitHub is not signed in", out["said"])
        cloud_follow.follow(self.a, **DEV)
        blind = cloud_agents.across(self.factory)
        self.assertEqual(blind["waiting"], [])
        self.assertTrue(blind["said"].startswith("Not measured on "), blind["said"])
        self.assertNotIn("waits on you", blind["said"])                           # never said as nothing waiting
        self.assertEqual({r["waiting_on_you"] for r in blind["projects"]}, {None})

    def test_FR_CLD1_AC_8_the_scope_table_parity_and_persona_needs_cover_every_cloud_control_and_route(self):
        from cockpit import cloud_routes, solo_routes
        from kernel import assistant_ops, parity, scope_sources, scope_table

        row = next(s for s in scope_table.SURFACES if s[0] == "cloud_agents")
        self.assertEqual(row[2], ("default", "home", "project"))
        self.assertEqual(set(row[3]), {"cloud_identities", "cloud_identity_add", "cloud_identity_remove",
                                       "cloud_identity_ignore"})
        self.assertEqual(scope_sources.cloud_agents(self.factory, self.a), "default")
        cloud_rules.declare(self.factory, self.a, {"name": "labelled", "match": {"labels": ["ai"]}}, scope="project",
                            **DEV)
        self.assertEqual(scope_sources.cloud_agents(self.factory, self.a), "project")
        self.assertEqual(scope_sources.cloud_agents(self.factory, self.b), "default")
        ui = json.loads((Path(__file__).parents[1] / "cockpit" / "ui_map.json").read_text(encoding="utf-8"))
        controls = [c["id"] for c in ui["controls"] if c["id"].startswith("cloud_")]
        self.assertEqual(len(controls), 14)
        for c in controls:
            self.assertTrue(c in parity.READS or c in parity.CHAT, c)
            if c in parity.CHAT and parity.CHAT[c][0] == "op":
                self.assertIn(parity.CHAT[c][1], assistant_ops.OPS)
        writes = [n for m, _, n in cloud_routes.ROUTES if m == "POST"]
        self.assertEqual(len(writes), 5)
        for name in writes:
            self.assertIn(name, solo_routes.NEEDS)
        for cmd, route in {"cloud follow": "post_cloud_follow", "cloud declare": "post_cloud_identity",
                           "cloud forget": "post_cloud_identity_remove", "cloud ignore": "post_cloud_identity_ignore",
                           "cloud reply": "post_cloud_reply"}.items():
            self.assertEqual(parity.CLI_ROUTES[cmd], route)
        self.assertEqual(solo_routes.NEEDS["post_cloud_identity"](self.factory, {}, {}),
                         ("developer", "it", "ai_architect", "operations"))


if __name__ == "__main__":
    unittest.main()
