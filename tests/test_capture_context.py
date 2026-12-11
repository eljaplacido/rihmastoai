"""FR-CAP1 (M-085): capture an existing project's whole context, area by area (kernel/capture_context.py,
kernel/capture_channels.py, kernel/capture_checklist.py, kernel/capture_chat.py, docs/guides/alignment.md).

A team's repository (tests/alignment_fixture.py) with a CI workflow, quality tools, an architecture doc, an AI tool's
instructions and links to where the team works is read; its CI, IDE set-up, quality tools, architecture and
channels become alignment items of the group ``context`` a person accepts. A channel Rihmasto cannot read says so;
a webhook's address and a secret's value are never kept. The capture checklist says, per area, captured, proposed,
missing or not measured, with the next step, in the cockpit and in Ask Rihma.
"""

import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from alignment_fixture import git, make_repo, write  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402
from test_context import planned  # noqa: E402

from kernel import alignment_records as ar  # noqa: E402
from kernel import capture_channels, capture_checklist, capture_context  # noqa: E402
from kernel.assistant import ask  # noqa: E402
from kernel.attach import attach  # noqa: E402
from kernel.context_map import context_map  # noqa: E402

AINO, DEV = "Aino Virtanen", "developer"
HOOK = "https://hooks." + "slack.com/services/" + "T0000/B0000/" + "abcd" * 6     # never kept: made here
SECRET_VALUE = "xoxb-" + "1234-" * 3 + "abcdefgh"
CHANNELS = {
    "CONTRIBUTING.md": "# Contributing\n\nAsk in our Slack: https://loans-team.slack.com/archives/C0LOANS\n"
                       "or on Matrix: https://matrix.to/#/#loans:example.org\n"
                       f"Old notify address (do not use): {HOOK}\n",
    ".github/ISSUE_TEMPLATE/config.yml": "blank_issues_enabled: false\ncontact_links:\n  - name: Team chat\n"
                                         "    url: https://discord.gg/loanstm\n    about: Ask the team\n",
    ".github/workflows/notify.yml": "name: notify\non: [push]\njobs:\n  tell:\n    runs-on: ubuntu-latest\n"
                                    "    steps:\n      - uses: slackapi/slack-github-action@v1\n        env:\n"
                                    "          SLACK_WEBHOOK_URL: ${{ secrets.SLACK_WEBHOOK_URL }}\n",
}


class Captured(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.repo = make_repo(self.tmp / "loans")
        write(self.repo, CHANNELS)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "Channels", when="2026-03-02T10:00:00+00:00")
        self.p = attach(self.factory, "Loans", repo=self.repo, person=AINO, persona=DEV)

    def scan(self):
        return ar.scan(self.p, person=AINO, persona=DEV)

    def context(self):
        view = ar.view(self.p)
        return next(g for g in view["groups"] if g["id"] == "context")["items"]

    def test_FR_CAP1_AC_1_the_scan_proposes_ci_ide_quality_architecture_and_channels_as_context_items(self):
        self.scan()
        items = self.context()
        kinds = {i["kind"] for i in items}
        self.assertTrue({"ci", "ide", "quality", "architecture", "channels"} <= kinds, kinds)
        ci = next(i for i in items if i["kind"] == "ci" and i["source"]["path"] == ".github/workflows/ci.yml")
        self.assertEqual(ci["proposal"]["system"], "GitHub Actions")
        self.assertFalse(ci["proposal"]["runs_tests"])
        self.assertIn("none runs the tests", ci["adds"])
        self.assertTrue(ci["id"].startswith("ctx-"))
        ide = next(i for i in items if i["kind"] == "ide")
        self.assertIn("CLAUDE.md", ide["proposal"]["instructions"])
        self.assertIn("no coding agent is connected", ide["adds"])
        ids = sorted(i["id"] for i in items)
        self.scan()
        self.assertEqual(sorted(i["id"] for i in self.context()), ids)      # stable across scans
        ar.decide(self.p, [ci["id"]], "accept", person=AINO, persona=DEV)
        [took] = ar.accepted(self.p, "context")
        self.assertEqual((took["kind"], took["decided_by"]), ("ci", AINO))
        self.assertIn("context accepted: 1 ci", next(s for s in context_map(self.factory, self.p)["sources"]
                                                     if s["id"] == "alignment")["detail"])
        self.assertEqual(git(self.repo, "status", "--porcelain"), "")      # nothing written to the repository

    def test_FR_CAP1_AC_2_channels_are_found_said_unread_and_never_keep_a_webhook_or_a_secret_value(self):
        got = capture_channels.channels(self.p)
        self.assertTrue(got["measured"])
        by_kind = {r["kind"]: r for r in got["found"]}
        self.assertEqual(by_kind["matrix"]["path"], "CONTRIBUTING.md")
        self.assertEqual(by_kind["discord"]["name"], "Team chat")
        self.assertEqual(by_kind["matrix"]["how"], capture_channels.NOT_READ)
        secret = next(r for r in got["found"] if "SLACK_WEBHOOK_URL" in str(r["name"]))
        self.assertIn("its name only", secret["name"])
        said = json.dumps(got)
        self.assertNotIn(HOOK, said)
        self.assertNotIn("hooks.slack.com", said)
        self.assertNotIn(SECRET_VALUE, said)
        built = planned(self)
        none = capture_channels.channels(built)
        self.assertFalse(none["measured"])
        self.assertIn("no repository", none["why"])

    def test_FR_CAP1_AC_3_the_checklist_says_each_areas_state_with_its_next_step_never_missing_unread(self):
        before = capture_checklist.checklist(self.factory, self.p, persona="it")
        ci = next(a for a in before["areas"] if a["id"] == "ci")
        self.assertEqual((ci["state"], ci["next"]["op"]), ("not_measured", "align_scan"))
        self.assertIn("it", before["areas"][0]["roles"])      # the persona's own areas first
        self.scan()
        mid = {a["id"]: a for a in capture_checklist.checklist(self.factory, self.p)["areas"]}
        self.assertEqual(mid["ci"]["state"], "proposed")
        step = mid["ci"]["next"]
        self.assertEqual((step["op"], step["args"]["verdict"]), ("decide_alignment", "accept"))
        self.assertEqual(mid["channels"]["state"], "proposed")
        self.assertEqual(mid["description"]["state"], "captured")
        ar.decide(self.p, mid["ci"]["next"]["args"]["items"], "accept", person=AINO, persona=DEV)
        after = {a["id"]: a for a in capture_checklist.checklist(self.factory, self.p)["areas"]}
        self.assertEqual(after["ci"]["state"], "captured")
        built = capture_checklist.checklist(self.factory, planned(self))
        ci_built = next(a for a in built["areas"] if a["id"] == "ci")
        self.assertEqual(ci_built["state"], "not_measured")       # no repository of its own: never "missing"
        self.assertIn("no repository of its own", ci_built["said"])

    def test_FR_CAP1_AC_4_ask_rihma_says_what_was_captured_and_proposes_the_next_steps(self):
        out = ask(self.factory, "What did you capture?", persona="developer", project_id=self.p.pid)
        self.assertIn("areas captured", out["answer"])
        [scan] = [p for p in out["propose"] if p["args"]["op"] == "align_scan"]
        self.assertEqual(scan["project"], self.p.pid)
        self.scan()
        out = ask(self.factory, "What context is missing?", persona="developer", project_id=self.p.pid)
        ops = [p["args"]["op"] for p in out["propose"]]
        self.assertIn("decide_alignment", ops)
        accept = next(p for p in out["propose"] if p["args"]["op"] == "decide_alignment")
        self.assertEqual(accept["args"]["verdict"], "accept")
        self.assertEqual(out["navigate"]["control"], "align_decide")
        from kernel import capture_chat

        for phrase in ("capture everything", "context checklist", "Did you capture CI?",
                       "Did you capture the infra?", "Did you capture channels?"):
            self.assertTrue(capture_chat.asks(phrase), phrase)
        for other in ("What is missing in the graph?", "What is missing from the contract?",
                      "What is missing to deploy?"):
            self.assertFalse(capture_chat.asks(other), other)
        graph_q = ask(self.factory, "What is missing in the graph?", persona="developer", project_id=self.p.pid)
        self.assertEqual(graph_q["by"], "graph", graph_q)

    def test_FR_CAP1_AC_3_missing_ide_step_is_actionable_in_the_checklist_and_ui(self):
        bare = make_repo(self.tmp / "no-ide")
        (bare / "CLAUDE.md").unlink()
        git(bare, "add", "-A")
        git(bare, "commit", "-q", "-m", "Remove CLAUDE.md", when="2026-03-03T10:00:00+00:00")
        p = attach(self.factory, "Bare", repo=bare, person=AINO, persona=DEV)
        ar.scan(p, person=AINO, persona=DEV)
        ide = next(a for a in capture_checklist.checklist(self.factory, p)["areas"] if a["id"] == "ide")
        self.assertEqual(ide["state"], "missing")
        self.assertEqual(ide["next"]["op"], "ide_connect")
        self.assertEqual(ide["next"]["route"], f"#/p/{p.pid}/overview")
        js = (Path(__file__).resolve().parent.parent / "cockpit" / "static" / "capture.js").read_text(encoding="utf-8")
        self.assertIn("ide_connect:", js)

    def test_FR_CAP1_AC_5_proposals_name_the_source_and_why_and_a_project_without_infra_proposes_none(self):
        items = capture_context.propose(self.p, {"ci": [], "quality": [], "architecture": []})
        self.assertTrue(all(i["source"]["path"] and i["why"] and i["fingerprint"] for i in items))
        self.assertFalse([i for i in items if i["kind"] == "infra"])
        single = [i for i in capture_context.propose(self.p, {"quality": [{"tool": "TypeScript", "kind": "type checker",
                                                                           "path": "tsconfig.json"}]})
                  if i["kind"] == "quality"]
        self.assertEqual(single[0]["title"], "Quality: TypeScript (type checker)")
        multi = [i for i in capture_context.propose(self.p, {"quality": [
            {"tool": "TypeScript", "kind": "type checker", "path": "apps/api/tsconfig.json"},
            {"tool": "TypeScript", "kind": "type checker", "path": "apps/web/tsconfig.json"},
            {"tool": "prettier", "kind": "formatter", "path": ".prettierrc.json"},
        ]}) if i["kind"] == "quality"]
        self.assertEqual([i["title"] for i in multi], [
            "Quality: TypeScript (type checker) \u2014 apps/api/tsconfig.json",
            "Quality: TypeScript (type checker) \u2014 apps/web/tsconfig.json",
            "Quality: prettier (formatter)",
        ])


class CaptureRoutesTest(CockpitTestCase):
    def test_FR_CAP1_AC_3_the_cockpit_reads_the_checklist_for_a_persona(self):
        with mock.patch.dict(os.environ, {"GF_LANES": str(self.tmp / "lanes")}):
            p = planned(self)
            status, d, _ = self.call("GET", f"/api/projects/{p.pid}/capture?persona=it")
            self.assertEqual(status, 200, d)
            self.assertEqual(d["persona"], "it")
            self.assertEqual(len(d["areas"]), len(capture_checklist.AREAS))
            self.assertIn("platform's defaults", d["scope"])
            status, own, _ = self.call("GET", "/api/projects/_factory/capture")
            self.assertEqual(status, 200, own)
            self.assertIs(own["applies"], False)     # Rihmasto's own records have no checklist
            self.assertEqual(own["areas"], [])


if __name__ == "__main__":
    unittest.main()
