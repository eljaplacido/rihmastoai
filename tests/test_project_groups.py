"""Related projects under one automation (FR-AUM1-AC-12): Rihma finds the projects that belong together by rule (one
GitHub repository, one parent folder of their own, one shared tag), offers one shared watch for each group as a fix
in Rihma suggests, applies it signed (each part tagged, one automation scoped to the tag, set once), and remembers a
dismissal per project; Ask Rihma names the groups and proposes the watch."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from console_fakes import attached, git_repo  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import assistant_ops, automation_score, project_groups  # noqa: E402
from kernel import automations as au  # noqa: E402
from kernel.assistant import ask  # noqa: E402

README = {"README.md": "# part\n"}


class GroupsTest(CockpitTestCase):
    def setUp(self):
        super().setUp()
        if shutil.which("git") is None:
            self.skipTest("git is needed for the repositories")
        self.a, self.b, self.c = (attached(self.factory, git_repo(self.tmp / "suite" / n, README), t)
                                  for n, t in (("a", "Suite core"), ("b", "Suite web"), ("c", "Suite docs")))
        self.d = attached(self.factory, git_repo(self.tmp / "other" / "d", README), "Notes")
        self.e, self.f = (self._origin(n, t) for n, t in (("x", "Shop api"), ("y", "Shop app")))

    def _origin(self, where: str, title: str):
        repo = git_repo(self.tmp / where / "part", README)
        subprocess.run(["git", "remote", "add", "origin", "git@github.com:example/shop.git"], cwd=repo, check=True,
                       capture_output=True)
        return attached(self.factory, repo, title)

    def _groups(self) -> dict:
        return {g["basis"]: g for g in project_groups.related(self.factory)}

    def test_FR_AUM1_AC_12_related_projects_are_found_by_rule_and_offered_as_one_fix(self):
        groups = self._groups()
        self.assertEqual(set(groups), {"origin", "folder"})
        self.assertEqual(groups["origin"]["projects"], sorted([self.e.pid, self.f.pid]))
        self.assertEqual((groups["origin"]["label"], groups["origin"]["tag"]), ("shop", "shop"))
        self.assertEqual(groups["folder"]["projects"], sorted(p.pid for p in (self.a, self.b, self.c)))
        self.assertEqual(groups["folder"]["key"], "suite")
        self.assertNotIn(self.d.pid, [p for g in groups.values() for p in g["projects"]])
        fix = next(f for f in automation_score.provide(self.factory) if f.id == "automations.group.suite")
        self.assertEqual((fix.op, fix.dismiss, fix.kind), ("join_project_group", "dismiss_project_group",
                                                           "group_watch"))
        self.assertEqual(fix.title, "Watch the suite parts together")
        self.assertIn(fix.priority, ("P2", "P3"))
        self.assertEqual(sorted(fix.projects), groups["folder"]["projects"])
        status, out, _ = self.call("GET", "/api/project-groups")
        self.assertEqual(status, 200, out)
        self.assertEqual({g["key"]: g["state"] for g in out["groups"]}, {"example-shop": "offered", "suite": "offered"})
        folder = next(g for g in out["groups"] if g["basis"] == "folder")
        self.assertEqual(folder["value"], "suite")                         # a folder by its name, never its path
        self.assertNotIn(self.tmp.name, " ".join(str(v) for g in out["groups"] for v in g.values()))

    def test_FR_AUM1_AC_12_a_generic_parent_folder_is_never_a_group_and_finding_writes_nothing(self):
        from test_copilot import tree

        x, y = (attached(self.factory, git_repo(self.tmp / "dev" / n, README), t)
                for n, t in (("x", "Tool x"), ("y", "Tool y")))
        before = tree(self.factory.home)
        groups = project_groups.related(self.factory)
        project_groups.fixes(self.factory)
        self.assertEqual(tree(self.factory.home), before)                  # reading writes nothing
        self.assertNotIn(x.pid, [p for g in groups for p in g["projects"]])
        self.assertNotIn(y.pid, [p for g in groups for p in g["projects"]])
        self.assertEqual([g["key"] for g in groups if g["basis"] == "folder"], ["suite"])

    def test_FR_AUM1_AC_12_the_shared_watch_runs_once_a_night_for_each_tagged_part(self):
        import datetime as dt

        from kernel import automations_run as arun
        from kernel.learn import factory_project

        body = {"group": "suite", "person": "Aino", "persona": "developer"}
        for p in (self.a, self.b, self.c):
            status, out, _ = self.call("POST", f"/api/projects/{p.pid}/groups/join", body)
            self.assertEqual(status, 200, out)
        now = self.factory.clock.now()
        self.clock.advance(seconds=(arun.next_slot({"daily": "02:00"}, now) - now).total_seconds() + 60)
        self.assertEqual(self.factory.clock.now().astimezone(dt.UTC).hour, 2)
        arun.tick(self.factory, arun.Tools())
        ran = [r["event"]["payload"] for r in factory_project(self.factory).ledger().of_kind("automation_ran")
               if r["event"]["payload"]["id"] == out["automation"]]
        self.assertEqual(sorted(r.get("project") for r in ran), sorted(p.pid for p in (self.a, self.b, self.c)))

    def test_FR_AUM1_AC_12_joining_tags_each_part_and_sets_one_shared_watch_once(self):
        body = {"group": "suite", "person": "Aino", "persona": "developer"}
        status, out, _ = self.call("POST", f"/api/projects/{self.d.pid}/groups/join", body)
        self.assertEqual(status, 400, out)                                  # not one of its parts
        status, out, _ = self.call("POST", f"/api/projects/{self.a.pid}/groups/join", dict(body, person="factory"))
        self.assertEqual(status, 403, out)
        status, first, _ = self.call("POST", f"/api/projects/{self.a.pid}/groups/join", body)
        self.assertEqual(status, 200, first)
        self.assertTrue(first["made"])
        status, second, _ = self.call("POST", f"/api/projects/{self.b.pid}/groups/join", body)
        self.assertEqual((status, second["made"], second["automation"]), (200, False, first["automation"]))
        watch = next(a for a in au.automations(self.factory) if a["id"] == first["automation"])
        self.assertEqual((watch["scope"], watch["action"]["kind"]), ({"kind": "tag", "tag": "suite"}, "watch"))
        self.assertIn("suite", self.factory.project(self.a.pid).meta.get("tags"))
        rec = self.factory.project(self.b.pid).ledger().of_kind("project_group_joined")[-1]["event"]["payload"]
        self.assertEqual((rec["person"], rec["group"]), ("Aino", "suite"))
        fix = next(f for f in project_groups.fixes(self.factory) if f.id == "automations.group.suite")
        self.assertEqual(fix.projects, [self.c.pid])                       # only the part not joined yet
        status, out, _ = self.call("POST", f"/api/projects/{self.a.pid}/groups/join", dict(body, group="nothing"))
        self.assertEqual(status, 404, out)

    def test_FR_AUM1_AC_12_a_dismissal_is_remembered_per_project_and_the_group_leaves_when_all_dismiss(self):
        body = {"group": "example-shop", "person": "Aino", "persona": "developer"}
        for p in (self.e, self.f):
            status, out, _ = self.call("POST", f"/api/projects/{p.pid}/groups/dismiss", body)
            self.assertEqual(status, 200, out)
        self.assertEqual(set(project_groups.dismissed(self.factory, "example-shop")), {self.e.pid, self.f.pid})
        self.assertEqual(project_groups.dismissed(self.factory, "example-shop")[self.e.pid]["by"], "Aino")
        self.assertNotIn("automations.group.example-shop", [f.id for f in project_groups.fixes(self.factory)])
        self.assertEqual(project_groups.state(self.factory, project_groups.group(self.factory, "example-shop")),
                         "dismissed")
        status, out, _ = self.call("POST", f"/api/projects/{self.e.pid}/groups/dismiss", dict(body, group="Bad Key"))
        self.assertEqual(status, 400, out)

    def test_FR_AUM1_AC_12_ask_rihma_names_the_groups_and_proposes_one_watch(self):
        out = ask(self.factory, "Which projects belong together?", persona="developer")
        self.assertEqual(out["by"], "rule")
        self.assertIn("The suite parts (one parent folder, suite): Suite core, Suite docs, Suite web", out["answer"])
        self.assertIn("The shop parts (one GitHub repository, example/shop): Shop api, Shop app", out["answer"])
        self.assertNotIn(str(self.tmp), out["answer"])                     # a folder by its name, never its path
        self.assertIn("not watched together yet", out["answer"])
        self.assertEqual(out["navigate"], {"route": "#/automations", "control": "project_groups"})
        args = dict(out["propose"][0]["args"])
        self.assertEqual(args["op"], "apply_fixes")
        self.assertTrue(args["fixes"][0].startswith("automations.group."))
        self.assertIsNone(assistant_ops.check(self.factory, None, "developer", args))
        synced = ask(self.factory, "keep the suite parts in sync", persona="developer")
        self.assertEqual(synced["propose"][0]["args"]["fixes"], ["automations.group.suite"])


if __name__ == "__main__":
    unittest.main()
