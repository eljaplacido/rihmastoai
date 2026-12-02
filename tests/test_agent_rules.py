"""What each coding agent is given on a project, now against what it should be (FR-AGR1; the owner's FB-0014 for
AI tools, Context, Agent sessions, Agent operations and Who acted).

A project adopted from a small repository whose CLAUDE.md and AGENTS.md tell agents different test commands, with a
part folder of its own rules: which agent reads which file (and why), the sessions of the agents working on it,
Rihmasto's record against the code (missing, recorded, behind), the drift, the scorecard's context area and its
fixes applied through apply_fixes, Ask Rihma's answers, who did what with every record behind it, and the routes.
"""

import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import agent_rules, agent_rules_chat, agent_rules_score, agent_rules_view, scorecard, who_did  # noqa: E402
from kernel import fixes as kfixes  # noqa: E402
from kernel import project_parts  # noqa: E402

AINO, DEV = "Aino Example", "developer"
NOT_RUN = {"verdict": "not measured", "reason": "not run in this test", "meaning": "", "runs": []}
FILES = {
    "CLAUDE.md": "# Desk\n\nRun the tests with `pytest -q`.\n",
    "AGENTS.md": "# Desk\n\nRun the tests with `npm test`.\n",
    ".cursor/rules/style.mdc": "---\ndescription: house style\nalwaysApply: true\n---\nKeep functions short.\n",
    ".claude/skills/release/SKILL.md": "---\nname: release\ndescription: cut a release\n---\nSteps.\n",
    "src/app.py": "print('hello')\n",
}


def git(root: Path, *args: str) -> None:
    env = dict(os.environ, GIT_AUTHOR_NAME="Dev", GIT_AUTHOR_EMAIL="dev@example.org", GIT_COMMITTER_NAME="Dev",
               GIT_COMMITTER_EMAIL="dev@example.org", GIT_CONFIG_NOSYSTEM="1")
    subprocess.run(["git", "-c", "core.autocrlf=false", *args], cwd=root, env=env, check=True, capture_output=True)


def make_repo(root: Path, files: dict[str, str]) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    git(root, "init", "-q", "-b", "main")
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_bytes(text.encode("utf-8"))
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "rules")
    return root


def adopted(case, files=None, title="Loans desk"):
    from kernel.adopt import adopt

    repo = make_repo(case.tmp / ("repo-" + title.lower().replace(" ", "-")), files or FILES)
    with mock.patch("kernel.adopt.characterise", return_value=NOT_RUN):
        p = adopt(case.factory, title, source=str(repo), intent="maintain", person=AINO, persona=DEV)
    return p, repo


def sessions(rows=(), installed=None):
    """What kernel/agent_sessions.py would read on this computer: the given sessions, the tools installed."""
    return {"sessions": list(rows), "installed": installed or {"claude-code": True, "cursor": True},
            "folders": [], "cannot_see": []}


CURSOR = {"harness": "cursor", "id": "ws-1234abcd", "lane": "cursor:ws-1234a", "active": True,
          "last_active_at": "2026-11-30T10:00:00Z", "title": "styling the form"}


class AgentRulesCase(FactoryTestCase):
    def setUp(self):
        super().setUp()
        agent_rules.clear_cache()
        agent_rules_score.forget()
        self.patch = mock.patch("kernel.agent_sessions.sessions", return_value=sessions([CURSOR]))
        self.patch.start()
        self.addCleanup(self.patch.stop)


class ReadTest(AgentRulesCase):
    def test_FR_AGR1_AC_1_each_agent_reads_its_own_files_with_why_and_the_sessions_of_the_agents_working_here(self):
        p, _ = adopted(self)
        v = agent_rules_view.view(p)
        self.assertTrue(v["applies"])
        rows = {r["agent"]: r for r in v["agents"]}
        self.assertEqual(rows["claude-code"]["counts"]["instructions"], 1)          # CLAUDE.md
        self.assertEqual(rows["claude-code"]["counts"]["skills"], 1)                # .claude/skills/release
        self.assertEqual(rows["cursor"]["counts"]["instructions"], 2)               # AGENTS.md and its .cursor rule
        self.assertEqual(rows["codex"]["counts"]["instructions"], 1)                # AGENTS.md only
        why = {f["path"]: f["why"] for f in rows["cursor"]["files"]["instructions"]}
        self.assertIn("AGENTS.md", why["AGENTS.md"])
        self.assertTrue(rows["cursor"]["working"])
        self.assertEqual(rows["cursor"]["sessions"][0]["lane"], "cursor:ws-1234a")  # its Swarm lane
        self.assertEqual(v["agents"][0]["agent"], "cursor")                         # the one working here first
        self.assertEqual(agent_rules.reads("opencode", "CLAUDE.md", has_agents_md=False),
                         agent_rules.OPENCODE_FALLBACK)
        self.assertIsNone(agent_rules.reads("opencode", "CLAUDE.md", has_agents_md=True))
        self.assertIn("Cursor worked here", v["lede"]["tells"])

    def test_FR_AGR1_AC_1_a_part_is_read_where_it_is_and_one_not_here_says_why(self):
        p, _ = adopted(self)
        part = self.tmp / "web-part"
        (part / ".cursor" / "rules").mkdir(parents=True)
        (part / ".cursor" / "rules" / "web.mdc").write_text("---\ndescription: web\n---\nUse the design tokens.\n",
                                                            encoding="utf-8")
        project_parts.add(p, str(part), label="web", person=AINO, persona=DEV)
        srcs = agent_rules.sources(p)
        self.assertEqual([s["label"] for s in srcs], ["main", "web"])
        self.assertTrue(srcs[1]["read"])
        self.assertEqual(srcs[1]["counts"]["instructions"], 1)
        cursor = next(r for r in agent_rules_view.view(p)["agents"] if r["agent"] == "cursor")
        self.assertIn("web", {f["source"] for f in cursor["files"]["instructions"]})
        import shutil

        shutil.rmtree(part)
        agent_rules.clear_cache()
        away = agent_rules.sources(p)[1]
        self.assertFalse(away["read"])
        self.assertIn("not on this computer", away["read_from"])

    def test_FR_AGR1_AC_2_an_agent_working_here_that_reads_no_rule_is_a_gap_with_the_change_to_make(self):
        p, _ = adopted(self, {"AGENTS.md": "# Desk\n", "src/a.py": "x = 1\n"}, title="Only agents md")
        claude = {"harness": "claude-code", "id": "abcdef1234", "lane": "claude-code:abcdef12", "active": False,
                  "last_active_at": "2026-11-30T09:00:00Z", "title": None}
        with mock.patch("kernel.agent_sessions.sessions", return_value=sessions([claude])):
            v = agent_rules_view.view(p)
            cells = agent_rules_score.cells(p)
        row = next(r for r in v["agents"] if r["agent"] == "claude-code")
        self.assertEqual(row["state"], "gap")
        self.assertEqual((cells["agents"].state, cells["agents"].fix), ("gap", "context.cover"))
        self.assertIn("@AGENTS.md", agent_rules_score.cover_text(v, row))
        self.assertIn("Give Claude Code rules it reads", v["lede"]["do"])


class RecordAndDriftTest(AgentRulesCase):
    def test_FR_AGR1_AC_3_the_record_is_missing_then_recorded_signed_then_behind_when_the_code_moves(self):
        p, repo = adopted(self)
        p.path(agent_rules.FILE).unlink(missing_ok=True)          # as on the 7 of 22 real projects without one
        rec = agent_rules_view.view(p)["record"]
        self.assertEqual(rec["state"], "missing")
        self.assertEqual(agent_rules_score.cells(p)["recorded"].fix, "context.record-missing")
        out = agent_rules_view.record(p, person=AINO, persona=DEV)
        self.assertIn("Recorded 4 files", out["said"])
        self.assertEqual(out["record"]["state"], "ok")
        kept = p.read(agent_rules.FILE)
        self.assertEqual(kept["recorded"]["by"], AINO)
        self.assertIn("stated", kept)                                 # the shape kernel/ide.py reads
        last = list(p.ledger().records())[-1]["event"]
        self.assertEqual((last["kind"], last["payload"]["person"]), ("agent_context_read", AINO))
        (repo / "GEMINI.md").write_text("# Desk\n", encoding="utf-8")
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", "gemini")
        agent_rules.clear_cache()
        rec = agent_rules_view.view(p)["record"]
        self.assertEqual((rec["state"], rec["added"]), ("behind", ["GEMINI.md"]))
        self.assertIn("1 file came", rec["why"])

    def test_FR_AGR1_AC_4_rules_that_tell_agents_different_test_commands_are_drift_with_the_change_to_make(self):
        p, _ = adopted(self)
        found = agent_rules_view.view(p)["drift"]
        self.assertEqual([d["kind"] for d in found], ["tests_disagree"])
        self.assertIn("`npm test`", found[0]["said"])
        self.assertIn("`pytest -q`", found[0]["said"])
        self.assertIn("Codex", found[0]["said"])                      # who reads AGENTS.md is named
        cell = agent_rules_score.cells(p)["drift"]
        self.assertEqual((cell.state, cell.count, cell.fix), ("look", 1, "context.align"))
        # a person's test command for the project: rules naming another are drift too
        with mock.patch("kernel.agent_rules_view.declared", return_value={
                "roots": [{"command": "python -m unittest", "cwd": ""}], "said": "mapped by Aino Example"}):
            kinds = [d["kind"] for d in agent_rules_view.drift(p, agent_rules.sources(p))]
        self.assertEqual(kinds, ["tests_disagree", "runner_differs"])
        # a pipeline that lints first and then tests: compared with each of its commands, the lint never "the test"
        with mock.patch("kernel.agent_rules_view.declared", return_value={
                "roots": [{"command": "ruff check src", "cwd": ""}, {"command": "pytest -q tests", "cwd": ""}],
                "said": "stated in .github/workflows/ci.yml:12"}):
            runner = [d for d in agent_rules_view.drift(p, agent_rules.sources(p)) if d["kind"] == "runner_differs"]
        self.assertEqual(runner[0]["files"], ["AGENTS.md"])                 # CLAUDE.md's `pytest -q` is the pipeline's
        self.assertIn("`pytest -q tests`", runner[0]["said"])

    def test_FR_AGR1_AC_4_rihmastos_own_section_naming_an_older_contract_is_drift(self):
        section = "<!-- rihmasto:begin {pid} -->\n### The contract (revision sha256:old)\n<!-- rihmasto:end {pid} -->\n"
        p, repo = adopted(self, {"CLAUDE.md": "# Desk\n" + section.format(pid="other-desk-1a2b3c")},
                          title="Old section")
        # the section in the file names another project's id: said, with the command that makes this one's
        found = agent_rules_view.view(p)["drift"]
        self.assertEqual(found[0]["kind"], "section_old")
        self.assertIn("another project", found[0]["said"])
        self.assertIn(f"rihmasto ide {p.pid} --section", found[0]["do"])
        # this project's own section, copied at an older contract than the project's now
        (repo / "CLAUDE.md").write_text("# Desk\n" + section.format(pid=p.pid), encoding="utf-8")
        git(repo, "commit", "-qam", "section")
        p.write("contract.json", {**(p.read("contract.json", None) or {}), "revision": "sha256:newer"})
        agent_rules.clear_cache()
        found = agent_rules_view.view(p)["drift"]
        self.assertIn("names contract revision sha256:old", found[0]["said"])


class ScoreAndFixTest(AgentRulesCase):
    def test_FR_AGR1_AC_5_the_scorecard_has_the_context_area_for_every_project_and_its_fixes_apply_signed(self):
        p, _ = adopted(self)
        p.path(agent_rules.FILE).unlink(missing_ok=True)
        built = self.new(title="Built here")
        grid = scorecard.grid(self.factory, area="context")
        self.assertEqual([c["key"] for c in grid["columns"]], ["recorded", "rules", "agents", "drift"])
        rows = {r["project"]: r for r in grid["rows"]}
        self.assertEqual(rows[p.pid]["cells"]["recorded"]["state"], "gap")
        self.assertNotIn(built.pid, rows)                       # built here: Rihmasto's own builder, no rules of its own
        self.assertFalse(agent_rules_view.view(built)["applies"])
        found, problems = kfixes.collect(self.factory)
        self.assertEqual(problems, [])
        mine = {f.id: f for f in found if f.area == "context"}
        self.assertEqual(set(mine), {"context.record-missing", "context.align"})
        self.assertEqual(mine["context.record-missing"].op, "record_agent_rules")
        align = mine["context.align"]
        self.assertEqual((align.op, align.args[p.pid]["to"]), ("nudge_agent", "cursor"))   # the agent working there
        self.assertIn("npm test", align.args[p.pid]["text"])
        self.assertNotIn(".json", " ".join(align.writes[p.pid]))                           # nothing in its folders


class ChatTest(AgentRulesCase):
    def test_FR_AGR1_AC_6_ask_rihma_answers_the_areas_questions_from_the_records(self):
        p, _ = adopted(self)
        a = agent_rules_chat.answer(self.factory, "Which agents read which rules here?", p, DEV)
        self.assertIn("Cursor", a["answer"])
        self.assertEqual(a["navigate"]["route"], f"#/p/{p.pid}/aitools")
        d = agent_rules_chat.answer(self.factory, "Do the agents' rules drift here?", p, DEV)
        self.assertIn("1 disagreement", d["answer"])
        self.assertEqual(d["propose"][0]["args"]["op"], "apply_fixes")
        r = agent_rules_chat.answer(self.factory, "record the agent rules", p, DEV)
        self.assertEqual(r["propose"][0]["args"]["op"], "record_agent_rules")
        x = agent_rules_chat.answer(self.factory, "Which projects lack agent rules?", None, DEV)
        self.assertIn("Agent context on 1 project", x["answer"])
        w = agent_rules_chat.answer(self.factory, "Who did what here?", p, DEV)
        self.assertIn(AINO, w["answer"])
        self.assertIsNone(agent_rules_chat.answer(self.factory, "How do I pause the project?", p, DEV))


class WhoDidTest(AgentRulesCase):
    def test_FR_AGR1_AC_7_who_did_what_names_people_and_agents_and_each_opens_its_records(self):
        p, _ = adopted(self)
        p.log("channel_posted", {"author": "claude-code", "text": "done"})
        p.log("model_run", {"role": "analyst", "model": "m", "harness": "claude-code"})   # Rihma's, through it
        d = who_did.actors(p, "all")
        keys = [a["key"] for a in d["actors"]]
        self.assertIn(f"person:{AINO}", keys)
        self.assertIn("agent:Claude Code", keys)                       # an agent's post is the agent's, not the system's
        self.assertIn("rihma:analyst", keys)
        self.assertEqual(next(a for a in d["actors"] if a["key"] == "agent:Claude Code")["count"], 1)
        self.assertEqual(d["total"], sum(a["count"] for a in d["actors"]))
        recs = who_did.records(p, "agent:Claude Code", "all")
        self.assertEqual(recs["count"], 1)
        self.assertTrue(recs["records"][0]["ref"].startswith("L-"))
        with self.assertRaises(KeyError):
            who_did.records(p, "person:Nobody Here", "all")
        with self.assertRaises(ValueError):
            who_did.actors(p, "1y")


class ReviewFindingsTest(AgentRulesCase):
    """What an adversarial review on a copy of real projects found, each kept from coming back."""

    def test_FR_AGR1_AC_7_a_name_that_is_no_person_is_not_counted_among_the_people(self):
        p, _ = adopted(self)
        p.log("change_submitted", {"card": "C-0001", "person": "upstream sync", "persona": DEV})
        p.log("incident_opened", {"id": "I-0001", "by": "the ledger sweep", "summary": "a check failed"})
        p.log("confidential_set", {"confidential": True, "person": "Claude Code for Aino Example", "persona": DEV})
        p.log("channel_posted", {"author": "claude-code", "text": "done"})
        p.log("decision", {"id": "D-0001", "verdict": "yes", "by": "claude-code for Aino Example"})
        p.log("automation_ran", {"id": "AU-007", "trigger": "schedule", "outcome": "done"})
        with mock.patch("kernel.automations.get", return_value={"id": "AU-007", "name": "Watch the desk"}):
            d = who_did.actors(p, "all")
            recs = who_did.records(p, "automation:AU-007", "all")
        rows = {a["key"]: a for a in d["actors"]}
        self.assertEqual([k for k, a in rows.items() if a["kind"] == "person"], [f"person:{AINO}"])
        self.assertEqual(rows["system:upstream sync"]["word"], "Rihmasto itself")
        self.assertEqual(rows["system:the ledger sweep"]["kind"], "system")
        self.assertEqual(rows["agent:Claude Code"]["count"], 3)          # its post and what it signed for its operator
        self.assertEqual(rows["automation:AU-007"]["name"], "Watch the desk")   # its name, not its id
        self.assertEqual(recs["name"], "Watch the desk")
        self.assertTrue(d["said"].startswith("1 person and "), d["said"])

    def test_FR_AGR1_AC_7_an_incidents_process_is_named_an_automation_not_a_person(self):
        from kernel import check_incidents

        p, _ = adopted(self)
        p.log("incident_closed", {"id": "I-0001", "by": check_incidents.BY, "note": "passes now"})
        p.log("incident_opened", {"id": "I-0002", "by": "Gnomon's audit", "summary": "an eval failed"})
        p.log("incident_opened", {"id": "I-0003", "by": "the nightly probe", "summary": "down"})
        p.log("incident_opened", {"id": "I-0004", "by": "the cockpit", "summary": "a bug"})
        p.log("incident_opened", {"id": "I-0005", "by": "the cockpit", "person": AINO, "persona": DEV,
                                  "summary": "reported"})
        d = who_did.actors(p, "all")
        rows = {a["key"]: a for a in d["actors"]}
        self.assertEqual([k for k, a in rows.items() if a["kind"] == "person"], [f"person:{AINO}"])
        for name in (check_incidents.BY, "Gnomon's audit", "the nightly probe"):
            self.assertEqual(rows[f"automation:{name}"]["word"], "automation")
        self.assertEqual(rows["system:the cockpit"]["word"], "Rihmasto itself")
        self.assertTrue(d["said"].startswith("1 person and "), d["said"])

    def test_FR_AGR1_AC_6_on_a_project_rihmasto_builds_itself_rihma_says_so_instead_of_failing(self):
        built = self.new(title="Built here")
        for q in ("Which agents read which rules here?", "Do the agents' rules drift?", "record the agent rules"):
            a = agent_rules_chat.answer(self.factory, q, built, DEV)
            self.assertIn("built by Rihmasto itself", a["answer"], q)
            self.assertNotIn("record_agent_rules", str(a["propose"]))       # no proposal its route would refuse

    def test_FR_AGR1_AC_6_the_owners_own_words_reach_the_area_and_a_named_agent_comes_first(self):
        p, _ = adopted(self, {"CLAUDE.md": "# Desk\n", "src/a.py": "x = 1\n"}, title="Only claude md")
        a = agent_rules_chat.answer(self.factory, "Why is Cursor working blind here?", p, DEV)
        self.assertTrue(a["answer"].startswith("Only claude md: "), a["answer"])
        self.assertIn("Cursor works here and reads none of the project's rules. Cursor: 0 rule files", a["answer"])
        self.assertEqual(a["propose"][0]["args"]["fixes"], ["context.cover"])
        x = agent_rules_chat.answer(self.factory, "Are my coding agents following the same rules on every project?",
                                    None, DEV)
        self.assertIn("Agent context on", x["answer"])
        from kernel.learn import factory_project

        f = agent_rules_chat.answer(self.factory, "Which agents read which rules?", factory_project(self.factory),
                                    DEV)                                # Rihmasto's own records: every project's
        self.assertIn("Agent context on", f["answer"])

    def test_FR_AGR1_AC_5_with_no_rule_file_rihma_offers_the_writing_not_an_empty_record(self):
        p, _ = adopted(self, {"src/a.py": "x = 1\n"}, title="No rules")
        p.path(agent_rules.FILE).unlink(missing_ok=True)
        with mock.patch("kernel.agent_sessions.sessions", return_value=sessions([])):     # nobody works here
            v = agent_rules_view.view(p)
            cells = agent_rules_score.cells(p)
            found = {f.id: f for f in agent_rules_score.provide(self.factory, p)}
        self.assertEqual(v["record"]["state"], "missing")
        self.assertEqual((cells["recorded"].state, cells["recorded"].fix), ("na", None))
        self.assertEqual((cells["rules"].state, cells["rules"].fix), ("suggested", "context.write"))
        self.assertIn("the next coding agent that works here", cells["rules"].why)
        self.assertEqual(set(found), {"context.write"})
        self.assertEqual(found["context.write"].args[p.pid]["to"], "coding-agent")
        self.assertIn("Write the project's rules", v["lede"]["do"])

    def test_FR_AGR1_AC_5_a_change_already_handed_to_an_agent_is_said_and_not_offered_twice(self):
        from kernel import nudge

        p, _ = adopted(self)
        v = agent_rules_view.view(p)
        nudge.create(p, to="cursor", text=agent_rules_score.align_text(v), person=AINO, persona=DEV, kind="instruct")
        agent_rules_score.forget()
        cell = agent_rules_score.cells(p)["drift"]
        self.assertEqual((cell.state, cell.label, cell.fix), ("look", "handed to an agent", None))
        self.assertIn("N-0001", cell.why)
        self.assertNotIn("context.align", {f.id for f in agent_rules_score.provide(self.factory, p)})
        self.assertIn("Follow the change handed to Cursor (N-0001", agent_rules_view.view(p)["lede"]["do"])
        d = agent_rules_chat.answer(self.factory, "Do the agents' rules drift here?", p, DEV)
        self.assertIn("was handed to Cursor", d["answer"])
        self.assertEqual(d["propose"][0]["args"]["route"], f"#/p/{p.pid}/swarm")


class RoutesTest(CockpitTestCase):
    def setUp(self):
        super().setUp()
        agent_rules.clear_cache()
        agent_rules_score.forget()
        patch = mock.patch("kernel.agent_sessions.sessions", return_value=sessions([CURSOR]))
        patch.start()
        self.addCleanup(patch.stop)

    def test_FR_AGR1_AC_8_the_routes_read_and_the_record_is_signed(self):
        p, _ = adopted(self)
        status, v, _ = self.call("GET", f"/api/projects/{p.pid}/agent-rules")
        self.assertEqual(status, 200)
        self.assertTrue(v["applies"])
        self.assertEqual(self.call("GET", f"/api/projects/{p.pid}/who-did?window=all")[1]["project"], p.pid)
        self.assertEqual(self.call("POST", f"/api/projects/{p.pid}/agent-rules/record", {})[0], 403)   # unsigned
        status, out, _ = self.call("POST", f"/api/projects/{p.pid}/agent-rules/record",
                                   {"person": AINO, "persona": DEV})
        self.assertEqual(status, 200, out)
        self.assertEqual(out["record"]["state"], "ok")
        self.assertEqual(self.call("GET", f"/api/projects/{p.pid}/who-did?window=1y")[0], 400)


if __name__ == "__main__":
    unittest.main()
