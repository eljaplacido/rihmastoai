"""A team's own settings (FR-TM8, D-0029): enforcement levels, the model per role and the default road per environment,
resolved project > team > all teams > shipped default. Two teams with different levels get different gate decisions on
their projects, a project's own level beats its team's, a team's model reaches the builder's routing and the assistant's
lane, the team's road is used when a project names none, a home of one person sees no team row, and every change is
signed, ledgered and undone exactly. Ask Rihma proposes the same change by rule. Invented fixtures."""

from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import enforcement as ke  # noqa: E402
from kernel import enforcement_guard as guard  # noqa: E402
from kernel import scope_table, team_settings, team_settings_chat, team_settings_view, teams  # noqa: E402
from kernel import team as kteam  # noqa: E402
from kernel.canon import DecisionRefused  # noqa: E402
from kernel.learn import factory_project  # noqa: E402
from kernel.roads import SCHEMA as ROADS_SCHEMA  # noqa: E402
from kernel.roads import PavedRoads  # noqa: E402
from kernel.store import read_json, write_json  # noqa: E402

IT = {"person": "Aino Example", "persona": "it"}
PROD_GOV = {"prod": {"governance": "enforce"}}
FOUND = {"quality": [], "security": [], "legal": [], "governance": ["a change enters production"]}


class TeamsFixture(FactoryTestCase):
    def two_teams(self):
        """Two teams with one project each: Platform's Loans and Ops' Orders (a second team makes the home a team's)."""
        self.platform = teams.create(self.factory, "Platform", **IT)["team"]["id"]
        self.ops = teams.create(self.factory, "Ops", **IT)["team"]["id"]
        self.loans, self.orders = self.factory.new_project("Loans"), self.factory.new_project("Orders")
        teams.move_project(self.factory, self.loans, self.platform, **IT)
        teams.move_project(self.factory, self.orders, self.ops, **IT)

    def git_show(self, project, path: str) -> str:
        return subprocess.run(["git", "show", f"main:{path}"], cwd=project.path("repo.git"), capture_output=True,
                              text=True, check=True).stdout


class TeamSettingsKernelTest(TeamsFixture):
    def test_FR_TM8_AC_1_two_teams_with_different_enforcement_get_different_gate_decisions(self):
        self.two_teams()
        team_settings.set(self.factory, self.platform, enforcement={"levels": PROD_GOV}, **IT, reason="")
        team_settings.set(self.factory, self.ops, enforcement={"levels": {"prod": {"governance": "advise"}}}, **IT)
        held = guard.guard(self.loans, env="prod", source="deploy", subject="release r1", found=FOUND)
        went = guard.guard(self.orders, env="prod", source="deploy", subject="release r1", found=FOUND)
        self.assertEqual(held["outcome"], "refused")
        self.assertNotEqual(went["outcome"], "refused")
        loans = ke.cell(self.factory, self.loans, "prod", "governance")
        self.assertEqual((loans["level"], loans["scope"]), ("enforce", "team"))
        self.assertEqual(ke.cell(self.factory, self.orders, "prod", "governance")["scope"], "team")
        self.assertEqual(ke.cell(self.factory, self.loans, "dev", "governance")["scope"], "default")   # unset: below
        ke.set_levels(self.factory, None, levels={"dev": {"quality": "require_review"}}, **IT)
        self.assertEqual(ke.cell(self.factory, self.loans, "dev", "quality")["scope"], "platform")    # all teams'

    def test_FR_TM8_AC_2_a_project_override_beats_its_team(self):
        self.two_teams()
        ke.set_levels(self.factory, None, team=self.platform, levels=PROD_GOV, **IT)   # the same, through set_levels
        ke.set_levels(self.factory, self.loans, levels={"prod": {"governance": "advise"}}, person="Aino Example",
                      persona="developer", reason="a demo product, nobody uses production")
        cell = ke.cell(self.factory, self.loans, "prod", "governance")
        self.assertEqual((cell["level"], cell["scope"]), ("advise", "project"))
        out = guard.guard(self.loans, env="prod", source="deploy", subject="release r2", found=FOUND)
        self.assertNotEqual(out["outcome"], "refused")
        rows = team_settings_view.describe(self.factory, self.platform)["overriding"]
        self.assertEqual([(r["project"], r["cells"], r["from"]) for r in rows],
                         [(self.loans.pid, ["prod/governance"], "overrides the team")])
        with self.assertRaises(ValueError):          # a team sets levels and reviewers, not a project's own things
            ke.set_levels(self.factory, self.loans, team=self.platform, levels=PROD_GOV, **IT)

    def test_FR_TM8_AC_3_a_team_model_reaches_a_builder_cells_routing_and_the_assistant(self):
        from kernel import assistant_lane, lanes, model_usage
        from kernel import compile as kcompile
        from kernel.model import GnomonModel

        self.two_teams()
        machine = lanes.load_routing()
        self.assertNotEqual(machine["roles"]["builder"]["model"], "qwen3.6-35b")
        choices = {c["id"] for c in team_settings.model_choices(machine)}
        self.assertIn("qwen3.6-35b@local", choices)
        team_settings.set(self.factory, self.platform, models={"builder": "qwen3.6-35b@local",
                                                               "assistant": "glm-5.3@go"}, **IT)
        routed = team_settings.routing_for(self.loans)
        self.assertEqual(routed["roles"]["builder"], {"model": "qwen3.6-35b", "endpoint": "local"})
        self.assertEqual(team_settings.routing_for(self.orders), machine)               # another team: the machine's
        kcompile.init_repo(self.loans, {"schema": "gnomonfactory.contract/1", "contract": self.loans.pid,
                                        "requirements": [], "tasks": [], "revision": "sha256:" + "0" * 64})
        roles = self.git_show(self.loans, ".gnomon/roles.toml")
        builder = roles.split("[roles.builder]")[1].split("[roles.verifier]")[0]
        self.assertIn('model = "qwen3.6-35b"', builder)
        with self.assertRaises(ValueError):        # the verifier stays another family than the builder (FR-G6)
            team_settings.set(self.factory, self.platform, models={"verifier": "qwen3.6-35b@local"}, **IT)
        with self.assertRaises(ValueError):        # a model the machine does not know is added in Models setup first
            team_settings.set(self.factory, self.platform, models={"builder": "no-such-model"}, **IT)
        with self.assertRaises(ValueError):        # intake stays the machine's
            team_settings.set(self.factory, self.platform, models={"analyst": "glm-5.3@go"}, **IT)
        root = self.tmp / "lanes"
        base = GnomonModel(root / "analyst")
        with mock.patch.object(assistant_lane, "_OWN_LANES", {}):
            with model_usage.for_project(self.loans, task="assistant", factory=self.factory):
                mine = assistant_lane._own_lane(base)
            other = assistant_lane._own_lane(base, project=self.orders)
        self.assertIn(f"assistant-team-{self.platform}-", str(mine.lane_dir))
        self.assertIn('model = "glm-5.3"', (Path(mine.lane_dir) / ".gnomon" / "roles.toml").read_text(encoding="utf-8")
                      .split("[roles.assistant]")[1])
        self.assertEqual(Path(other.lane_dir).parent.name, "assistant")

    def builder_of(self, project) -> str:
        """The builder's own model on main (its fallback is listed after it)."""
        section = self.git_show(project, ".gnomon/roles.toml").split("[roles.builder]")[1]
        return section.split('model = "', 1)[1].split('"', 1)[0]

    def test_FR_TM8_AC_3_a_team_model_change_recompiles_the_surface_of_projects_that_already_have_one(self):
        from kernel import compile as kcompile

        self.two_teams()
        contract = {"schema": "gnomonfactory.contract/1", "contract": "c", "requirements": [], "tasks": [],
                    "revision": "sha256:" + "0" * 64}
        for p in (self.loans, self.orders):
            kcompile.init_repo(p, {**contract, "contract": p.pid})
        before = self.builder_of(self.loans)
        self.assertNotEqual(before, "qwen3.6-35b")
        out = team_settings.set(self.factory, self.platform, models={"builder": "qwen3.6-35b@local"}, **IT)
        self.assertEqual("qwen3.6-35b", self.builder_of(self.loans))         # on main, for the next cell
        self.assertEqual([(s["project"], s["changed"]) for s in out["surfaces"]], [(self.loans.pid, True)])
        self.assertTrue(any("recompiled" in line for line in out["lines"]), out["lines"])
        self.assertEqual(self.builder_of(self.orders), before)                        # Ops chose nothing
        self.assertEqual(self.loans.ledger().of_kind("surface_updated")[-1]["event"]["payload"]["reason"],
                         "team Platform's models changed")
        teams.move_project(self.factory, self.orders, self.platform, **IT)           # moved into the team
        self.assertEqual("qwen3.6-35b", self.builder_of(self.orders))
        teams.undo(self.factory, project=self.orders, **IT)                           # and back out of it
        self.assertEqual(self.builder_of(self.orders), before)
        back = team_settings.undo(self.factory, self.platform, **IT)                  # the undo reaches it too
        self.assertEqual(self.builder_of(self.loans), before)
        self.assertEqual([s["project"] for s in back["surfaces"]], [self.loans.pid])
        enf = team_settings.set(self.factory, self.platform, enforcement={"levels": PROD_GOV}, **IT)
        self.assertEqual(enf["surfaces"], [])                                         # levels compile nothing

    def test_FR_TM8_AC_3_an_adopted_project_is_compiled_with_its_teams_models(self):
        from kernel.adopt import adopt

        self.two_teams()
        team_settings.set(self.factory, teams.AUTO_ID, models={"builder": "qwen3.6-35b@local"}, **IT)
        repo = self.tmp / "desk"
        repo.mkdir()
        (repo / "README.md").write_text("A tool loan desk.\n", encoding="utf-8")
        git = ["git", "-c", "user.name=Aino Example", "-c", "user.email=aino@example.test"]
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, check=True)
        subprocess.run([*git, "add", "-A"], cwd=repo, check=True)
        subprocess.run([*git, "commit", "-q", "-m", "first"], cwd=repo, check=True)
        p = adopt(self.factory, "Loan desk", source=str(repo), intent="maintain", person="Aino Example",
                  persona="developer", which=lambda name: None, suite_timeout=30)
        self.assertEqual(teams.team_of(self.factory, p), teams.AUTO_ID)
        self.assertEqual("qwen3.6-35b", self.builder_of(p))
        teams.move_project(self.factory, p, self.ops, **IT)                         # Ops chose nothing: the machine's
        self.assertNotEqual("qwen3.6-35b", self.builder_of(p))

    def test_FR_TM8_AC_4_the_team_road_is_used_when_the_project_names_none(self):
        self.two_teams()
        road = {"kind": "docker", "configured": True, "environments": ["staging", "production"]}
        write_json(self.factory.paved_roads_path, {"schema": ROADS_SCHEMA, "roads": {"team-cloud": road,
                                                                                     "own-cloud": road}})
        team_settings.set(self.factory, self.platform, roads={"production": "team-cloud"}, **IT)
        paved = PavedRoads.load(self.factory)
        self.assertEqual(paved.name_for(self.loans, "production"), "team-cloud")
        self.assertIsNone(paved.name_for(self.orders, "production"))                 # Ops set none
        self.assertIsNone(paved.name_for(self.loans, "staging"))                     # nor for staging
        self.loans.update_meta(paved_road="own-cloud")
        self.assertEqual(PavedRoads.load(self.factory).name_for(self.loans, "production"), "own-cloud")
        with self.assertRaises(ValueError):
            team_settings.set(self.factory, self.platform, roads={"preview": "team-cloud"}, **IT)   # not served there
        with self.assertRaises(ValueError):
            team_settings.set(self.factory, self.platform, roads={"production": "no-such-road"}, **IT)

    def test_FR_TM8_AC_5_a_person_working_alone_sees_no_team_row(self):
        p = self.factory.new_project("Loans")
        self.assertTrue(teams.is_solo(self.factory))
        with self.assertRaises(team_settings.NotForSolo):
            team_settings.set(self.factory, teams.AUTO_ID, enforcement={"levels": PROD_GOV}, **IT)
        rows = {r["id"]: r for r in scope_table.rows(self.factory, p)}
        for sid in ("enforcement", "roads", "models"):
            self.assertNotIn("team", rows[sid]["scopes"], sid)
            self.assertIsNone(rows[sid]["change_for_own_team"], sid)
        write_json(team_settings.path_of(self.factory, teams.AUTO_ID),            # a file left from a team era
                   {**team_settings._blank(teams.AUTO_ID), "enforcement": {"levels": PROD_GOV}})
        self.assertEqual(team_settings.for_project(self.factory, p), {})
        self.assertEqual(ke.cell(self.factory, p, "prod", "governance")["scope"], "default")
        self.assertTrue(team_settings_view.describe(self.factory, teams.AUTO_ID)["solo"])
        said = team_settings_chat.answer(self.factory, "set my team to enforce in prod", p, "it", ("it",))
        self.assertIn("all your projects", said["answer"])
        self.assertEqual(said["propose"], [])

    def test_FR_TM8_AC_6_changes_are_signed_ledgered_and_undone_exactly(self):
        self.two_teams()
        with self.assertRaises(DecisionRefused):
            team_settings.set(self.factory, self.platform, enforcement={"levels": PROD_GOV}, person="",
                              persona="it")
        with self.assertRaises(DecisionRefused):
            team_settings.set(self.factory, self.platform, enforcement={"levels": PROD_GOV},
                              person="Aino Example", persona="end_user")
        with mock.patch.object(kteam, "mode", return_value=kteam.TEAM), self.assertRaises(DecisionRefused):
            team_settings.set(self.factory, self.platform, enforcement={"levels": PROD_GOV},     # in a team, IT alone
                              person="Aino Example", persona="developer")
        path = team_settings.path_of(self.factory, self.platform)
        first = team_settings.set(self.factory, self.platform, enforcement={"preset": "split"}, **IT)
        self.assertTrue(first["saved"])
        once = read_json(path)
        with self.assertRaises(ValueError):          # loosening a level needs a reason
            team_settings.set(self.factory, self.platform, enforcement={"levels": {"prod": {"security": "advise"}}},
                              **IT)
        team_settings.set(self.factory, self.platform, enforcement={"levels": {"prod": {"security": "advise"}}},
                          **IT, reason="security is reviewed by the platform's own pipeline")
        rows = [r["event"]["payload"] for r in factory_project(self.factory).ledger().of_kind("team_settings_set")]
        self.assertEqual(len(rows), 2)
        self.assertIsNone(rows[0]["before"])
        self.assertEqual(rows[1]["before"]["enforcement"]["levels"]["prod"]["security"], "enforce")
        self.assertEqual((rows[1]["by"], rows[1]["persona"]), ("Aino Example", "it"))
        team_settings.undo(self.factory, self.platform, **IT)
        self.assertEqual(read_json(path), once)                                     # exactly as before
        team_settings.undo(self.factory, self.platform, **IT)
        self.assertFalse(path.exists())
        with self.assertRaises(ValueError):
            team_settings.undo(self.factory, self.platform, **IT)
        self.assertEqual(len(factory_project(self.factory).ledger().of_kind("team_settings_undone")), 2)
        seen = team_settings.preview(self.factory, self.platform, enforcement={"levels": PROD_GOV}, persona="it")
        self.assertEqual(seen["projects"], [self.loans.pid])
        self.assertFalse(path.exists())                                              # a preview writes nothing

    def test_FR_TM8_AC_6_a_team_made_again_with_an_old_id_starts_without_its_settings(self):
        self.two_teams()
        team_settings.set(self.factory, self.ops, enforcement={"levels": PROD_GOV}, **IT)
        stored = team_settings.read(self.factory, self.ops)
        doc = teams.read(self.factory, self.ops)
        write_json(teams._file(self.factory, self.ops), {**doc, "created": "2027-01-01T00:00:00Z"})   # made again
        self.assertFalse(team_settings.is_set(team_settings.read(self.factory, self.ops)))
        self.assertTrue(team_settings.is_set(stored))

    def test_FR_TM8_AC_7_the_scope_table_says_team(self):
        self.two_teams()
        write_json(self.factory.paved_roads_path, {"schema": ROADS_SCHEMA, "roads": {
            "team-cloud": {"kind": "docker", "configured": True, "environments": ["production"]}}})
        team_settings.set(self.factory, self.platform, enforcement={"levels": PROD_GOV},
                          models={"builder": "qwen3.6-35b@local"}, roads={"production": "team-cloud"}, **IT)
        rows = {r["id"]: r for r in scope_table.rows(self.factory, self.loans)}
        for sid in ("enforcement", "roads", "models"):
            self.assertIn("team", rows[sid]["scopes"], sid)
            self.assertEqual((rows[sid]["source"], rows[sid]["source_word"]), ("team", "from the team"), sid)
            self.assertEqual(rows[sid]["change_for_own_team"], {"route": "#/settings", "control": "team_settings"})
        self.assertIn("this machine's routing", rows["models"]["note"])
        other = {r["id"]: r for r in scope_table.rows(self.factory, self.orders)}
        self.assertEqual(other["enforcement"]["source"], "default")
        ke.set_levels(self.factory, self.loans, levels={"dev": {"quality": "advise"}}, person="Aino Example",
                      persona="developer")
        self.assertEqual({r["id"]: r for r in scope_table.rows(self.factory, self.loans)}["enforcement"]["source"],
                         "project")


class TeamSettingsChatTest(TeamsFixture):
    def test_FR_TM8_AC_8_ask_rihma_proposes_the_change_and_answers_from_the_records(self):
        from kernel import assistant

        self.two_teams()
        out = assistant.ask(self.factory, "set team Platform to enforce in prod", persona="it",
                            project_id=self.orders.pid)
        self.assertEqual(out["by"], "rule")
        prop = out["propose"][0]
        self.assertEqual(prop["action"], "team_settings_set")
        self.assertEqual(prop["args"]["team"], self.platform)                     # the team named, not the project's
        self.assertEqual(prop["args"]["enforcement"]["levels"]["prod"]["governance"], "enforce")
        self.assertIn("Platform", out["answer"])
        self.assertFalse(team_settings.path_of(self.factory, self.platform).exists())   # nothing written by asking
        team_settings.set(self.factory, prop["args"]["team"], enforcement=prop["args"]["enforcement"], **IT)
        team_settings.set(self.factory, self.platform, models={"builder": "qwen3.6-35b@local"}, **IT)
        said = team_settings_chat.answer(self.factory, "which model does team Platform use?", None, "developer")
        self.assertIn("qwen3.6-35b at local (from the team)", said["answer"])
        self.assertIn("(all teams)", said["answer"])
        self.assertEqual(said["navigate"], {"route": "#/settings", "control": "team_settings"})
        mine = team_settings_chat.answer(self.factory, "what does our team set?", self.orders, "developer")
        self.assertIn("Ops: The builder uses deepseek-v4-pro at go (all teams)", mine["answer"])
        self.assertIn("Nothing is set by the team", mine["answer"])
        self.assertIn("set team Ops to enforce in prod", mine["answer"])          # the next step, by rule
        asked = team_settings_chat.answer(self.factory, "use deepseek-v4-pro for the builder in team Platform", None,
                                          "end_user")
        self.assertEqual(asked["propose"], [])
        self.assertIn("IT changes a team's settings", asked["answer"])
        undo = team_settings_chat.answer(self.factory, "undo the last team settings change for Platform", None, "it")
        self.assertEqual(undo["propose"][0]["action"], "team_settings_undo")
        for other in ("create a team called Data", "who is in my team?", "move this project to the Ops team"):
            self.assertIsNone(team_settings_chat.asks(other), other)


class TeamSettingsRouteTest(CockpitTestCase):
    def test_FR_TM8_AC_9_the_routes_read_preview_set_and_undo_signed(self):
        tid = teams.create(self.factory, "Platform", **IT)["team"]["id"]
        p = self.factory.new_project("Loans")
        teams.move_project(self.factory, p, tid, **IT)
        status, out, _ = self.call("GET", f"/api/teams/{tid}/settings")
        self.assertEqual(status, 200, out)
        self.assertFalse(out["solo"])
        self.assertEqual({c["from"] for c in out["cells"]}, {"shipped default"})
        self.assertEqual([m["role"] for m in out["models"]], ["builder", "verifier", "assistant"])
        body = {"enforcement": {"levels": PROD_GOV}, **IT}
        status, seen, _ = self.call("POST", f"/api/teams/{tid}/settings/preview", body)
        self.assertEqual(status, 200, seen)
        self.assertIn("Platform: governance in prod becomes enforce", " ".join(seen["lines"]))
        status, done, _ = self.call("POST", f"/api/teams/{tid}/settings", body)
        self.assertEqual(status, 200, done)
        self.assertEqual(ke.cell(self.factory, p, "prod", "governance")["scope"], "team")
        self.assertIn("from the team", {c["from"] for c in done["view"]["cells"]})
        status, refused, _ = self.call("POST", f"/api/teams/{tid}/settings", {**body, "person": "Aino Example",
                                                                               "persona": "end_user"})
        self.assertEqual(status, 403, refused)
        status, back, _ = self.call("POST", f"/api/teams/{tid}/settings/undo", IT)
        self.assertEqual(status, 200, back)
        self.assertEqual(ke.cell(self.factory, p, "prod", "governance")["scope"], "default")
        status, bad, _ = self.call("POST", f"/api/teams/{tid}/settings", {"models": "glm", **IT})
        self.assertEqual(status, 400, bad)


if __name__ == "__main__":
    unittest.main()
