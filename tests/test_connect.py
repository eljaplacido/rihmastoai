"""What is connected and what is needed (FR-CNX1): the IT view's read model, its scorecard area and fixes, Test and
Disconnect, registering a machine, audit only or apply, each role's last Test and the runs with no price, and Ask
Rihma's answers. Every project, folder and machine is invented in a temp folder (tests/connect_fakes.py)."""

from __future__ import annotations

import json
import os
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import connect_fakes as cf  # noqa: E402
from factory_fakes import FactoryTestCase, isolated_routing  # noqa: E402

from kernel import (  # noqa: E402
    agentops_prices,
    connect_actions,
    connect_chat,
    connect_items,
    connect_needs,
    connect_view,
    fixes,
    ide_connect,
    itdata,
    machines,
    model_status,
    scorecard,
)
from kernel.canon import DecisionRefused  # noqa: E402

GITHUB = "https://github.com/acme/tools.git"


def github_origin(project) -> None:
    adopted = project.read("adopted.json", {}) or {}
    project.write("adopted.json", {**adopted, "origin": GITHUB})


def keep_health(factory, key: str, ok: bool, why: str) -> None:
    from kernel.store import updating_json

    with updating_json(itdata.state_path(factory, "health.json"), {}) as kept:
        kept[key] = {"ok": ok, "why": why, "at": factory.clock.stamp(), "by": "check", "failures": 0 if ok else 1}
    connect_needs.forget()


class ConnectCase(FactoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        isolated_routing(self, self.tmp)
        cf.quiet(self, self.tmp / "person-home")
        self.on_box = self.new(title="Tools on the box")
        cf.origin_on_machine(self.on_box)
        self.hosted = self.new(title="Service on GitHub")
        github_origin(self.hosted)
        from kernel import project_origin

        project_origin.clear_cache()
        self.addCleanup(project_origin.clear_cache)

    def row(self, pid: str, area: str = "connect") -> dict:
        g = scorecard.grid(self.factory, area=area)
        return next(r for r in g["rows"] if r["project"] == pid)


class ReadTest(ConnectCase):
    def test_FR_CNX1_AC_1_every_connection_says_where_it_is_kept_who_wrote_it_and_its_last_test(self):
        folder = cf.connected_folder(self.on_box, self.tmp)
        machines.add(self.factory, {"name": "build-box", "reach": "ssh", "address": "build-box"}, person="Aino",
                     persona="developer")
        cursor = self.tmp / "person-home" / ".cursor" / "mcp.json"
        cursor.parent.mkdir(parents=True)
        cursor.write_text(json.dumps({"mcpServers": {"rihma": {"command": "python"}, "other": {}}}), encoding="utf-8")
        before = sorted(p.name for p in self.factory.home.rglob("*"))
        view = connect_view.platform(self.factory)
        self.assertEqual(before, sorted(p.name for p in self.factory.home.rglob("*")))     # reading writes nothing
        items = {x["id"]: x for x in view["items"]}
        agent = items[f"agent:claude:{connect_items.folder_key(str(folder))}"]
        self.assertEqual((agent["kind"], agent["level"], agent["state"]), ("agent", "live", "on"))
        self.assertEqual(agent["written"]["by"], "Aino")
        self.assertTrue(agent["written"]["record"].startswith("L-"))
        self.assertIn(str(folder / ".claude" / "settings.local.json") + " (git-ignored)", agent["kept_in"])
        self.assertEqual(agent["tested"], "never tested")
        self.assertEqual(agent["disconnect"]["how"], "agent")
        box = items["machine:build-box"]
        self.assertEqual((box["written"]["by"], box["reach"], box["test"]["how"]), ("Aino", "ssh", "machine"))
        self.assertEqual(box["kept_in"], ["_factory/machines.json (Rihmasto's own list)"])
        self.assertIn(connect_items.CURSOR_ID, items)
        gh = items[connect_items.GITHUB_ID]
        self.assertEqual(gh["projects"], [self.hosted.pid])
        self.assertEqual(gh["state"], "not set up")                 # no gh, no token: said, with how
        self.assertIn("gh auth login", gh["missing"][0])
        self.assertIn("why_not", gh["disconnect"])
        models = [x for x in view["items"] if x["kind"] == "model"]
        self.assertTrue(models)
        self.assertTrue(all(x["written"]["what"] and x["kept_in"] for x in models))
        self.assertIn("needed", view["summary"]["line"].lower())
        # a project's own view: its coding agent and the machine its code comes from, scoped to it
        mine = {x["id"]: x for x in connect_view.project(self.on_box)["items"]}
        self.assertIn(agent["id"], mine)
        self.assertIn("machine:build-box", mine)

    def test_FR_CNX1_AC_1_a_home_that_began_as_a_demo_lists_its_real_models(self):
        marker = self.factory.home / "demo.json"
        marker.write_text(json.dumps({"projects": {"loans": "loans-1"}}), encoding="utf-8")
        self.assertFalse(itdata.demo_home(self.factory))           # it holds projects of its own now
        self.assertNotIn("model:demo-model", [x["id"] for x in itdata.models(self.factory)])
        marker.write_text(json.dumps({"projects": {"a": self.on_box.pid, "b": self.hosted.pid}}), encoding="utf-8")
        self.assertTrue(itdata.demo_home(self.factory))


class NeedsTest(ConnectCase):
    def test_FR_CNX1_AC_2_a_machine_not_in_the_list_is_missing_with_its_fix_then_not_tested_then_failing(self):
        cell = self.row(self.on_box.pid)["cells"]["where"]
        self.assertEqual((cell["state"], cell["fix"]), ("gap", "connect.register-machine.build-box"))
        self.assertIn("not in your machines list", cell["why"])
        found = {f.id: f for f in fixes.collect(self.factory)[0]}
        fix = found["connect.register-machine.build-box"]
        self.assertEqual((fix.op, fix.projects, fix.args[self.on_box.pid]),
                         ("register_machine", [self.on_box.pid], {"name": "build-box", "address": "build-box"}))
        self.assertIn("_factory/machines.json", fix.writes[self.on_box.pid][0])
        connect_actions.register_machine(self.on_box, person="Aino", persona="developer")
        connect_needs.forget()
        cell = self.row(self.on_box.pid)["cells"]["where"]
        self.assertEqual((cell["state"], cell["fix"]), ("not_measured", "connect.test-machine.build-box"))
        keep_health(self.factory, "machine:build-box", False, "build-box: it does not answer")
        cell = self.row(self.on_box.pid)["cells"]["where"]
        self.assertEqual(cell["state"], "failing")
        self.assertIn("did not answer", cell["why"])

    def test_FR_CNX1_AC_2_code_host_models_confidential_and_the_swarm_columns(self):
        with mock.patch("kernel.connect_items.shutil.which", return_value="gh"):
            cell = self.row(self.hosted.pid)["cells"]["code_host"]
            self.assertEqual((cell["state"], cell["fix"]), ("not_measured", "connect.test-code-host"))
            keep_health(self.factory, connect_items.GITHUB_ID, True, "gh is signed in on this computer")
            self.assertEqual(self.row(self.hosted.pid)["cells"]["code_host"]["state"], "ok")
        self.assertEqual(self.row(self.on_box.pid)["cells"]["code_host"]["state"], "na")
        models = self.row(self.on_box.pid)["cells"]["models"]
        self.assertEqual(models["state"], "not_measured")            # no role tested yet
        self.on_box.write("project.json", {**self.on_box.meta, "confidential": True})
        connect_needs.forget()
        blocked = self.row(self.on_box.pid)["cells"]["models"]
        self.assertEqual(blocked["state"], "look")
        self.assertIn("confidential", blocked["why"])
        g = connect_view.grid(self.factory)
        self.assertIn("swarm_claude", [c["key"] for c in g["columns"]])
        self.assertTrue(all(r["project"] != "_factory" for r in g["rows"]))

    def test_FR_CNX1_AC_2_audit_only_keeps_the_cells_and_offers_no_fix(self):
        connect_actions.set_mode(self.factory, "audit", person="Ilkka", persona="it", project=self.on_box)
        cell = self.row(self.on_box.pid)["cells"]["where"]
        self.assertEqual((cell["state"], cell["fix"]), ("gap", None))
        self.assertIn("audit only", cell["why"])
        self.assertNotIn("connect.register-machine.build-box", [f.id for f in fixes.collect(self.factory)[0]])
        connect_actions.set_mode(self.factory, "apply", person="Ilkka", persona="it", project=self.on_box)
        self.assertIn("connect.register-machine.build-box", [f.id for f in fixes.collect(self.factory)[0]])
        self.assertEqual(len(self.on_box.ledger().of_kind("connection_mode_set")), 2)


class ActTest(ConnectCase):
    def test_FR_CNX1_AC_3_test_keeps_the_result_records_it_and_tests_a_machine_once_for_many_projects(self):
        machines.add(self.factory, {"name": "build-box", "reach": "ssh", "address": "build-box"}, person="Aino",
                     persona="developer")
        calls = []

        def ssh(argv, timeout):
            calls.append(argv)
            return 255, "ssh: connect to host build-box port 22: Connection refused"

        out = connect_actions.test(self.factory, "machine:build-box", person="Ilkka", persona="operations",
                                   reach_runner=ssh)
        self.assertEqual(out["ok"], False)
        self.assertIn("refuses the connection", out["why"])
        self.assertTrue(out["fix"])
        again = connect_actions.test(self.factory, "machine:build-box", person="Ilkka", persona="operations",
                                     reach_runner=ssh, reuse=True)
        self.assertTrue(again["again"])
        self.assertEqual(len(calls), 1)                             # a fix on many projects tests it once
        kept = itdata.kept(self.factory, "health.json")["machine:build-box"]
        self.assertEqual((kept["ok"], kept["person"], kept["failures"]), (False, "Ilkka", 1))
        from kernel.learn import factory_project

        rec = factory_project(self.factory).ledger().of_kind("connection_tested")[-1]["event"]["payload"]
        self.assertEqual((rec["id"], rec["person"], rec["ok"]), ("machine:build-box", "Ilkka", False))
        with self.assertRaises(DecisionRefused):
            connect_actions.test(self.factory, "machine:build-box", person="", persona="it", reach_runner=ssh)

    def test_FR_CNX1_AC_3_a_machine_removed_or_readdressed_is_not_tested_yet(self):
        machines.add(self.factory, {"name": "gpu", "reach": "ssh", "address": "wrong-host"}, person="Aino",
                     persona="it")

        def ssh(argv, timeout):
            return 255, "ssh: Could not resolve hostname wrong-host: Name or service not known"

        self.assertFalse(connect_actions.test(self.factory, "machine:gpu", person="Ilkka", persona="it",
                                              reach_runner=ssh)["ok"])

        def gpu() -> dict:
            return next(x for x in connect_view.platform(self.factory)["items"] if x["id"] == "machine:gpu")

        self.assertEqual(gpu()["state"], "failing")
        machines.remove(self.factory, "gpu", person="Aino", persona="it")
        machines.add(self.factory, {"name": "gpu", "reach": "ssh", "address": "right-host"}, person="Aino",
                     persona="it")
        again = gpu()
        self.assertNotIn("machine:gpu", itdata.kept(self.factory, "health.json"))
        self.assertNotEqual(again["state"], "failing")
        self.assertEqual(again["tested"], "never tested")
        self.assertNotIn("failing (gpu", str(connect_view.platform(self.factory)["summary"]))
        # changing the address in place forgets the old result too; a note alone keeps it
        self.assertFalse(connect_actions.test(self.factory, "machine:gpu", person="Ilkka", persona="it",
                                              reach_runner=ssh)["ok"])
        machines.add(self.factory, {"name": "gpu", "note": "the GPU machine"}, person="Aino", persona="it")
        self.assertEqual(gpu()["state"], "failing")
        machines.add(self.factory, {"name": "gpu", "address": "other-host"}, person="Aino", persona="it")
        self.assertEqual(gpu()["tested"], "never tested")

    def test_FR_CNX1_AC_3_disconnect_removes_only_rihmastos_own_entries(self):
        folder = cf.connected_folder(self.on_box, self.tmp)
        iid = f"agent:claude:{connect_items.folder_key(str(folder))}"
        run = cf.FakeRun()
        with mock.patch("kernel.connect_actions.shutil.which", return_value="claude"):
            ok = connect_actions.test(self.factory, iid, person="Aino", persona="developer", run=run,
                                      project=self.on_box)
            self.assertTrue(ok["ok"], ok)
            with self.assertRaises(DecisionRefused):
                connect_actions.disconnect(self.factory, iid, person="Aino", persona="business_owner",
                                           project=self.on_box, run=run)
            out = connect_actions.disconnect(self.factory, iid, person="Aino", persona="developer",
                                             project=self.on_box, run=run)
        self.assertIn("removed", out["said"])
        self.assertEqual(run.calls[-1][1:4], ["mcp", "remove", "rihma"])
        kept = json.loads((folder / ".claude" / "settings.local.json").read_text(encoding="utf-8"))
        commands = [h["command"] for es in kept["hooks"].values() for e in es for h in e["hooks"]]
        self.assertEqual(commands, ["node mine.mjs"])                # the person's own hook stays
        self.assertEqual(ide_connect.live_events(folder, self.on_box.pid), [])
        self.assertTrue(self.on_box.ledger().of_kind("connection_disconnected"))
        # Cursor: only the rihma server goes
        cursor = self.tmp / "person-home" / ".cursor" / "mcp.json"
        cursor.parent.mkdir(parents=True)
        cursor.write_text(json.dumps({"mcpServers": {"rihma": {"command": "x"}, "other": {"command": "y"}}}),
                          encoding="utf-8")
        connect_actions.disconnect(self.factory, connect_items.CURSOR_ID, person="Aino", persona="developer")
        self.assertEqual(list(json.loads(cursor.read_text(encoding="utf-8"))["mcpServers"]), ["other"])
        # the code host is not Rihmasto's to disconnect: said where it is changed
        with self.assertRaises(connect_actions.NotHere):
            connect_actions.disconnect(self.factory, connect_items.GITHUB_ID, person="Ilkka", persona="it")

    def test_FR_CNX1_AC_3_a_model_is_tested_by_its_roles_prompt_and_a_relay_is_turned_off_by_its_rule(self):
        from kernel import models_setup, relay

        sent = []

        def probe(role, **_):
            sent.append(role)
            return {"role": role, "model": "local-model", "ok": True, "latency_ms": 90, "reply": "OK"}

        with mock.patch.object(models_setup, "probe_role", probe):
            out = connect_actions.test(self.factory, "model:*", role="assistant", person="Ilkka", persona="it")
        self.assertEqual((sent, out["ok"], out["probe"]["reply"]), (["assistant"], True, "OK"))
        self.assertTrue(model_status.kept(self.factory)["assistant"]["ok"])
        relay.subscribe(self.factory, sink="webhook", url="https://hooks.example.invalid/x", secret_env="HOOK_SECRET",
                        person="Ilkka", persona="it")
        iid = next(x["id"] for x in connect_actions.inventory(self.factory) if x["kind"] == "relay")
        out = connect_actions.disconnect(self.factory, iid, person="Ilkka", persona="it", reason="not used")
        self.assertIn("is off", out["said"])
        self.assertNotIn(iid, [x["id"] for x in connect_actions.inventory(self.factory)])

    def test_FR_CNX1_AC_4_register_the_machine_or_this_computer_as_a_runner_once(self):
        out = connect_actions.register_machine(self.on_box, person="Aino", persona="developer")
        self.assertTrue(out["added"])
        self.assertEqual(machines.get(self.factory, "build-box")["address"], "build-box")
        again = connect_actions.register_machine(self.on_box, person="Aino", persona="developer")
        self.assertFalse(again["added"])
        self.assertEqual(len(self.on_box.ledger().of_kind("connection_machine_registered")), 1)
        here = connect_actions.register_machine(self.hosted, person="Aino", persona="developer", name="workstation",
                                                reach="hand", labels="ws-runner")
        self.assertEqual(machines.get(self.factory, "workstation")["labels"], ["ws-runner"])
        self.assertTrue(here["added"])
        with self.assertRaises(DecisionRefused):
            connect_actions.register_machine(self.on_box, person="Aino", persona="business_owner", name="x",
                                             address="x")
        with self.assertRaises(ValueError):
            connect_actions.set_mode(self.factory, "loud", person="Ilkka", persona="it")


class ModelsTest(ConnectCase):
    def test_FR_CNX1_AC_5_each_roles_last_test_its_preset_and_the_fill_in_for_unpriced_runs(self):
        from kernel import models_setup

        view = models_setup.models_view(probe=False)
        s = model_status.summary(self.factory, view)
        self.assertEqual(s["counts"]["untested"], len(view["roles"]))
        self.assertEqual(s["roles"]["builder"]["preset"]["id"], "opencode_go")
        self.assertEqual(s["roles"]["builder"]["plan"], "OpenCode Go")
        builder = next(r["model"] for r in view["roles"] if r["role"] == "builder")
        model_status.keep(self.factory, "builder", {"ok": True, "model": builder, "latency_ms": 420}, person="Ilkka")
        model_status.keep(self.factory, "verifier", {"ok": False, "model": "glm-5.3", "error": "HTTP 401"},
                          person="Ilkka")
        s = model_status.summary(self.factory, view)
        self.assertEqual(s["roles"]["builder"]["state"], "answered")
        self.assertEqual(s["roles"]["verifier"]["state"], "failed")
        self.assertIn("HTTP 401", s["roles"]["verifier"]["said"])
        # unpriced: on a plan, local, no tokens, or only a person's two figures
        served = {"deepseek-v4-pro": {"url": "https://opencode.ai/zen/go/v1/chat/completions", "local": False},
                  "qwen3.6-35b": {"url": "http://127.0.0.1:8080/v1/chat/completions", "local": True},
                  "mystery": {"url": "https://api.example.invalid/v1", "local": False}}
        row = {"unpriced": 3, "no_tokens": 0}
        self.assertEqual(model_status._suggest("deepseek-v4-pro", row, served["deepseek-v4-pro"])["args"],
                         {"model": "deepseek-v4-pro", "plan": "OpenCode Go"})
        self.assertEqual(model_status._suggest("qwen3.6-35b", row, served["qwen3.6-35b"])["args"],
                         {"model": "qwen3.6-35b", "local": True})
        self.assertEqual(model_status._suggest("mystery", row, served["mystery"])["kind"], "ask")
        self.assertEqual(model_status._suggest("glm", {"unpriced": 6, "no_tokens": 6}, None)["kind"], "no_tokens")
        got = agentops_prices.set_price(self.factory, model="deepseek-v4-pro", plan="OpenCode Go", person="Ilkka",
                                        persona="it")
        self.assertEqual(got["price"], {"input": 0.0, "output": 0.0, "plan": "OpenCode Go"})
        entry = agentops_prices.load(self.factory)["models"]["deepseek-v4-pro"]
        self.assertEqual(entry["plan"], "OpenCode Go")


class ChatTest(ConnectCase):
    def ask(self, q, project=None, persona="it"):
        return connect_chat.answer(self.factory, q, project, persona)

    def ops(self, out):
        return [p["args"].get("op") for p in out["propose"] if p.get("action") == "act"]

    def test_FR_CNX1_AC_6_ask_rihma_answers_the_areas_questions_and_proposes_the_writes(self):
        out = self.ask("What is not connected yet?")
        self.assertIn("Needed", out["answer"])
        self.assertIn("Where it lives", out["answer"])
        self.assertIn("apply_fixes", self.ops(out))
        out = self.ask("register the machine", self.on_box)
        self.assertEqual(self.ops(out), ["register_machine"])
        out = self.ask("only audit the connections", self.on_box)
        self.assertEqual(self.ops(out), ["set_connect_mode"])
        self.assertEqual(out["propose"][0]["args"]["mode"], "audit")
        out = self.ask("do the models answer?")
        self.assertIn("never tested", out["answer"])
        self.assertIn("test_connection", self.ops(out))
        with mock.patch.object(model_status, "unpriced", return_value={
                "line": "9 run(s) of 1 model(s) have no price in the last 30d: deepseek-v4-pro 9.", "models": [
                    {"model": "deepseek-v4-pro", "unpriced": 9, "runs": 9, "no_tokens": 0,
                     "suggest": model_status._suggest("deepseek-v4-pro", {"unpriced": 9, "no_tokens": 0},
                                                      {"url": "https://opencode.ai/zen/go/v1", "local": False})}]}):
            out = self.ask("which models are not priced?")
        self.assertIn("OpenCode Go", out["answer"])
        self.assertEqual(self.ops(out), ["set_model_price"])
        folder = cf.connected_folder(self.on_box, self.tmp)
        out = self.ask("who connected Claude Code?", self.on_box)
        self.assertIn("Aino", out["answer"])
        self.assertIn(folder.name, out["answer"])
        out = self.ask("disconnect rihmasto from claude code here", self.on_box)
        self.assertEqual(self.ops(out), ["disconnect_connection"])
        out = self.ask("test github", self.hosted)
        self.assertEqual(self.ops(out), ["test_connection"])
        self.assertIsNone(self.ask("what does this project connect to?", self.on_box))   # itdata's question
        self.assertIsNone(self.ask("is the laptop reachable?"))                             # the doctor's


class ReviewTest(ConnectCase):
    """What the review on a real home found (2026-12-01): each a test of the corrected behaviour."""

    def test_FR_CNX1_AC_2_an_unknown_ci_runner_says_its_label_and_the_words_that_fix_it_never_a_placeholder(self):
        r = {"machines": {"cannot_see": ["CI .github/workflows/nightly.yml runs on a self-hosted runner (self-hosted, "
                                         "build-runner) that no machine is labelled for"], "on": {}},
             "ci": [{"workflows": [{"file": ".github/workflows/nightly.yml", "runners": [
                 {"hosted": "self-hosted", "machine": None, "labels": ["self-hosted", "build-runner"]}]}]}]}
        cell = connect_needs._runners(self.hosted.pid, r, connect_needs.shared(self.factory), True)
        self.assertEqual(cell.state, "look")
        self.assertNotIn("<", cell.why)
        self.assertIn("this computer runs the CI runner build-runner", cell.why)
        with mock.patch.object(connect_needs, "unknown_runners",
                               lambda p: [{"file": "x.yml", "labels": ["build-runner"], "label": "build-runner"}]
                               if p.pid == self.hosted.pid else []):
            out = connect_chat.answer(self.factory, "this computer runs the CI runner build-runner", None, "it")
        act = next(p for p in out["propose"] if p.get("action") == "act")
        self.assertEqual(act["args"]["op"], "register_machine")
        self.assertEqual((act["args"]["reach"], act["args"]["labels"], act["args"]["project"]),
                         ("hand", "build-runner", self.hosted.pid))

    def test_FR_CNX1_AC_2_a_project_built_here_lives_in_the_home_and_an_adopted_one_without_a_folder_says_how(self):
        made = self.new(title="Made here")
        cell = self.row(made.pid)["cells"]["where"]
        self.assertEqual((cell["state"], cell["label"]), ("ok", "in Rihmasto's home"))
        adopted = self.new(title="Adopted without a folder")
        adopted.write("project.json", {**adopted.meta, "source_kind": "adopted"})
        adopted.write("adopted.json", {"taken": "last commit"})
        connect_needs.forget()
        cell = self.row(adopted.pid)["cells"]["where"]
        self.assertEqual((cell["state"], cell["label"]), ("gap", "folder not known"))
        self.assertIn("Parts", cell["why"])
        self.assertTrue(cell["evidence_href"].endswith("/overview"))

    def test_FR_CNX1_AC_2_a_group_keeps_each_projects_own_count_and_audit_only_strips_the_swarms_fix(self):
        rows = [{"project": "a", "title": "A", "column": "swarm_claude", "column_label": "Claude Code", "state": "look",
                 "label": "5 can't hear", "fix": "swarm.connect-claude", "why": "5 sessions"},
                {"project": "b", "title": "B", "column": "swarm_claude", "column_label": "Claude Code", "state": "look",
                 "label": "22 can't hear", "fix": "swarm.connect-claude", "why": "22 sessions"}]
        g = connect_view._grouped(rows)[0]
        self.assertEqual(g["label"], "can't hear")
        self.assertEqual([p["label"] for p in g["projects"]], ["5 can't hear", "22 can't hear"])
        self.assertTrue(g["why"].startswith("A: 5 sessions"))
        swarm = {self.on_box.pid: {"claude": {"state": "suggested", "label": "connect it", "why": "connect it here",
                                              "fix": "swarm.connect-claude"}}}
        connect_actions.set_mode(self.factory, "audit", person="Ilkka", persona="it", project=self.on_box)
        with mock.patch.object(connect_view, "_swarm_cells", lambda f, pid: swarm):
            row = next(r for r in connect_view.grid(self.factory)["rows"] if r["project"] == self.on_box.pid)
        self.assertIsNone(row["cells"]["swarm_claude"]["fix"])
        self.assertIn("audit only", row["cells"]["swarm_claude"]["why"])

    def test_FR_CNX1_AC_5_a_model_served_locally_anywhere_is_local_and_a_priced_model_gets_no_button_again(self):
        routing = {"endpoints": {"far": {"kind": "openai", "url": "https://api.example.invalid/v1"},
                                 "near": {"kind": "openai", "url": "http://127.0.0.1:8080/v1"}},
                   "roles": {"builder": {"model": "big", "endpoint": "far", "fallback": {"model": "small",
                                                                                         "endpoint": "far"}},
                             "assistant": {"model": "small", "endpoint": "near"}}}
        with mock.patch("kernel.lanes.read_routing", return_value=routing):
            served = model_status._endpoints_by_model()
        self.assertEqual((served["small"]["local"], served["small"]["endpoint"]), (True, "near"))
        done = model_status._suggest("glm", {"unpriced": 6, "no_tokens": 6, "priced": True, "plan": "OpenCode Go"},
                                     {"url": "https://opencode.ai/zen/go/v1", "local": False})
        self.assertEqual((done["kind"], done["args"]), ("no_tokens", None))
        self.assertIn("covered by OpenCode Go already", done["said"])
        first = model_status._suggest("glm", {"unpriced": 6, "no_tokens": 6},
                                      {"url": "https://opencode.ai/zen/go/v1", "local": False})
        self.assertEqual(first["args"], {"model": "glm", "plan": "OpenCode Go"})
        self.assertIn("from now on", first["said"])

    def test_FR_CNX1_AC_6_plain_questions_are_answered_by_rule_narrowed_and_acting(self):
        with mock.patch("kernel.connect_items.shutil.which", return_value="gh"):
            out = connect_chat.answer(self.factory, "Is everything connected that should be?", None, "business_owner")
            self.assertEqual(out["matches"], ["connections"])
            out = connect_chat.answer(self.factory, "which projects cannot reach GitHub?", None, "it")
        self.assertIn("About the code host (GitHub)", out["answer"])
        self.assertIn("- Code host", out["answer"])
        self.assertNotIn("- Where it lives", out["answer"])
        keep_health(self.factory, connect_items.GITHUB_ID, True, "gh is signed in on this computer")
        with mock.patch("kernel.connect_items.shutil.which", return_value="gh"):
            out = connect_chat.answer(self.factory, "which projects cannot reach GitHub?", None, "it")
        self.assertIn("Nothing is needed for the code host (GitHub)", out["answer"])
        self.assertNotIn("- Where it lives", out["answer"])
        out = connect_chat.answer(self.factory, "why can't Rihmasto reach the build-box?", None, "it")
        self.assertIn("About build-box", out["answer"])
        self.assertIn("connect.register-machine.build-box", json.dumps(out["propose"]))
        cf.connected_folder(self.on_box, self.tmp, person="Aino")
        cf.connected_folder(self.hosted, self.tmp, person="Ville")
        out = connect_chat.answer(self.factory, "who connected Claude Code?", None, "it")
        self.assertIn("Aino", out["answer"])
        self.assertIn("Ville", out["answer"])
        offer = {"endpoint": "near", "model": "small", "host": "127.0.0.1", "roles": ["analyst", "builder"],
                 "plan": {}, "left": {"verifier": "no local model of another family"}}
        with mock.patch("kernel.confidential_local.offer", return_value=offer):
            out = connect_chat.answer(self.factory, "use my local model for the blocked roles", None, "it")
        self.assertIn("every project", out["answer"])
        self.assertEqual([p["args"]["op"] for p in out["propose"] if p.get("action") == "act"], ["use_local_model"])


if __name__ == "__main__":
    unittest.main()
