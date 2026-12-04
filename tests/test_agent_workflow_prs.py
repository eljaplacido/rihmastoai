"""How a project's coding agents work, and its pull requests linked to the Board by item code (FR-STA1-AC-21).

The scan reads a folder's eval sets (golden, promptfoo, evals/), its agents' tools file, its PR template and branch
rule; a git folder with a GitHub remote has its pull requests read through gh (a fake here, at
``gh_run.RUNNER["gh"]``), each linked to the cards whose code its branch or title carries. gh not signed in is not
measured with the sign-in step, never "no PR". Every name here is invented.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import board_fakes as bf  # noqa: E402
import status_fakes as sf  # noqa: E402
from deploy_fakes import FakeGh, j  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import agent_workflow, ask_state, board_prs, organic_board, pr_links, project_scan  # noqa: E402

DANA = {"person": "Dana Example", "persona": "developer"}
WORKFLOW = {
    "evals/golden.yaml": "- input: log in\n  expect: a code is sent\n- input: wrong code\n  expect: refused\n",
    "promptfooconfig.yaml": "prompts: [p.txt]\n",
    "tools.yaml": "tools:\n  - name: search\n  - name: run_tests\n",
    ".github/pull_request_template.md": "## What\n\n## Checks\n- [ ] Tests run\n- [ ] Item code in the branch\n",
    "CLAUDE.md": "# Rules\n\nName each branch after its item code: s1-22-short-words.\n",
}
PRS = [{"number": 14, "title": "S1-2: remember the device", "state": "OPEN", "headRefName": "s1-2-device",
        "url": "https://github.com/example-org/bookings/pull/14", "updatedAt": "2026-12-01T10:00:00Z"},
       {"number": 12, "title": "Report export", "state": "MERGED", "headRefName": "feature/s1-3-export",
        "url": "https://github.com/example-org/bookings/pull/12", "updatedAt": "2026-11-28T10:00:00Z"},
       {"number": 9, "title": "Tidy the README", "state": "CLOSED", "headRefName": "docs-tidy",
        "url": "https://github.com/example-org/bookings/pull/9", "updatedAt": "2026-11-20T10:00:00Z"}]


class ReadersTest(FactoryTestCase):
    def test_FR_STA1_AC_21_evals_tools_template_and_branch_rule_are_read_with_their_files(self):
        root = Path(tempfile.mkdtemp(dir=self.tmp))
        sf.write(root, WORKFLOW)
        files = sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())
        got = agent_workflow.read(root, files)
        self.assertEqual({(e["path"], e["kind"]) for e in got["evals"]},
                         {("evals/golden.yaml", "golden"), ("promptfooconfig.yaml", "promptfoo")})
        self.assertEqual(next(e for e in got["evals"] if e["kind"] == "golden")["cases"], 2)
        self.assertEqual(got["tools"], [{"path": "tools.yaml", "count": 2}])
        self.assertIn("- [ ] Tests run", got["pr_template"]["lines"])
        self.assertEqual((got["branch_rule"]["path"], got["branch_rule"]["line"]), ("CLAUDE.md", 3))

    def test_FR_STA1_AC_21_codes_come_from_branch_and_title_and_attach_to_cards(self):
        self.assertEqual(pr_links.codes("feature/s1-22-login", "S1-22: log in"), ["S1-22"])
        self.assertEqual(pr_links.codes("docs-tidy", "Tidy"), [])
        rows = [pr_links._row(p) for p in PRS]
        cards = board_prs.attach([{"id": "a", "code": "S1-2"}, {"id": "b", "code": "S1-9"}], rows)
        self.assertEqual([p["number"] for p in cards[0]["prs"]], [14])
        self.assertNotIn("prs", cards[1])
        self.assertEqual(board_prs.linked(cards, rows)["linked_cards"], 1)

    def test_FR_STA1_AC_21_pr_urls_accept_only_http_or_https_and_chips_are_not_nested_links(self):
        bad = [dict(PRS[0], url="javascript:alert(1)"), dict(PRS[1], url="data:text/html,hi"),
               dict(PRS[2], url="http://example.org/pull/9")]
        rows = [pr_links._row(p) for p in bad]
        self.assertEqual([r["url"] for r in rows], ["", "", "http://example.org/pull/9"])
        bf_src = (Path(HERE).parent / "cockpit" / "static" / "boardfacts.js").read_text(encoding="utf-8")
        pr_chips_src = bf_src.split("export function prChips", 1)[1].split("export function epicHead", 1)[0]
        self.assertNotIn('h("a"', pr_chips_src)
        self.assertIn(r"https?:\/\/", bf_src)
        ss_src = (Path(HERE).parent / "cockpit" / "static" / "structuresignals.js").read_text(encoding="utf-8")
        self.assertNotIn("const linked = (prs || []).length", ss_src)


class ScanPrsTest(FactoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        bf.stand_in(self)
        sf.write(self.main, WORKFLOW)
        sf.git(self.main, "add", "-A")
        sf.git(self.main, "remote", "add", "origin", "https://github.com/example-org/bookings.git")

    def ask(self, q):
        return ask_state.answer(self.factory, q, self.p, "developer")

    def test_FR_STA1_AC_21_scan_reads_prs_once_and_links_them_to_cards_by_code(self):
        gh = FakeGh([(["pr", "list"], 0, j(PRS), b"")]).use(self)
        project_scan.scan(self.p, home=self.home, **DANA)
        self.assertEqual(len([c for c in gh.calls if "pr" in c and "list" in c]), 1)
        self.assertIn("example-org/bookings", " ".join(gh.calls[0]))
        b = organic_board.board(self.p)
        s12 = next(c for c in b["cards"] if c.get("code") == "S1-2")
        self.assertEqual([(p["number"], p["state"]) for p in s12["prs"]], [(14, "open")])
        self.assertTrue(b["prs"]["read"])
        self.assertGreaterEqual(b["prs"]["linked_cards"], 2)
        out = self.ask("which PRs are open for S1-2?")
        self.assertIn("#14 open", out["answer"])
        self.assertEqual(out["navigate"]["control"], "board_prs")
        none = self.ask("is S1-1 in a PR?")
        self.assertIn("No pull request read", none["answer"])
        self.assertIn("s1-1-<words>", none["answer"])

    def test_FR_STA1_AC_21_gh_not_signed_in_is_not_measured_with_the_sign_in_step(self):
        FakeGh([(["pr", "list"], 4, b"", b"gh auth login required")]).use(self)
        project_scan.scan(self.p, home=self.home, **DANA)
        b = organic_board.board(self.p)
        self.assertFalse(b["prs"]["read"])
        out = self.ask("which PRs are open for S1-2?")
        self.assertIn("not measured, never 'none'", out["answer"])
        self.assertIn("gh auth login", out["answer"])

    def test_FR_STA1_AC_21_ask_rihma_answers_template_evals_and_tools_and_leaves_rules_alone(self):
        FakeGh([(["pr", "list"], 0, j(PRS), b"")]).use(self)
        project_scan.scan(self.p, home=self.home, **DANA)
        tpl = self.ask("what does the PR template ask?")
        self.assertIn("- [ ] Item code in the branch", tpl["answer"])
        self.assertEqual(tpl["navigate"]["control"], "ps_agent")
        ev = self.ask("what evals does it have?")
        self.assertIn("evals/golden.yaml (golden, 2 cases)", ev["answer"])
        tl = self.ask("which tools are the agents given?")
        self.assertIn("tools.yaml (2 tools)", tl["answer"])
        rules = self.ask("what are the agent rules?")
        self.assertNotEqual((rules or {}).get("navigate", {}).get("control"), "ps_agent")

    def test_FR_STA1_AC_21_no_eval_set_says_how_to_add_a_golden_set(self):
        FakeGh(missing=True).use(self)                        # gh not installed: never the real one in a test
        project_scan.scan(self.p, home=self.home, **DANA)
        self.assertFalse(organic_board.board(self.p)["prs"]["read"])
        p = self.factory.new_project("Plain", mode="mixed", maturity="demo")
        bf.scan_doc(p, [bf.card()])
        out = ask_state.answer(self.factory, "what evals does it have?", p, "developer")
        self.assertIn("golden set", out["answer"])
        self.assertTrue(json.dumps(out))


class StatusPrsRouteTest(CockpitTestCase):
    def test_FR_STA1_AC_21_status_surfaces_linked_card_count_not_unlinked_prs(self):
        bf.stand_in(self)
        sf.write(self.main, WORKFLOW)
        sf.git(self.main, "add", "-A")
        sf.git(self.main, "remote", "add", "origin", "https://github.com/example-org/bookings.git")
        FakeGh([(["pr", "list"], 0, j(PRS), b"")]).use(self)
        project_scan.scan(self.p, home=self.home, **DANA)
        status, out, _ = self.call("GET", f"/api/projects/{self.p.pid}/status")
        self.assertEqual(status, 200, out)
        self.assertEqual(out["prs"], {"read": 3, "linked_cards": 2})
