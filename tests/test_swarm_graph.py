"""The swarm's hand-off graph and its grouping by goal (FR-SWV1-AC-3, FR-SWV1-AC-4, M-134), and who hands off to whom
(FR-VIZ1-AC-3, M-115)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from swarm_view_fixture import PERSON, SID, SID2, ViewCase, serve, tree  # noqa: E402

from kernel import assistant, nudge, swarm_chat, swarm_graph, swarm_plus  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


class GraphTest(ViewCase):
    def two(self) -> None:
        self.handoff(3, change="T-012")
        self.session(self.main, SID, minutes_ago=1, started_hours_ago=2)      # took T-012
        self.session(self.main, SID2, minutes_ago=5, started_hours_ago=6, title="Fix the checkout")

    def test_FR_SWV1_AC_3_the_graph_has_a_node_per_person_and_session_and_an_edge_per_record(self):
        self.two()
        g = swarm_graph.graph(self.p, swarm_plus.view(self.p, "24h"))
        kinds = {n["id"]: n["kind"] for n in g["nodes"]}
        self.assertEqual(kinds[f"person:{PERSON}"], "person")
        self.assertEqual(kinds["claude-code:1a2b3c4d"], "session")
        self.assertEqual(kinds["goal:T-012"], "goal")
        hand = next(e for e in g["edges"] if e["kind"] == "handoff")
        self.assertEqual((hand["from"], hand["to"]), (f"person:{PERSON}", "claude-code:1a2b3c4d"))
        self.assertTrue(hand["record"].startswith("H-") or hand["record"])
        self.assertEqual(hand["state"], "picked up")
        self.assertIn("1 hand-off(s)", g["said"])
        self.assertTrue(all(n["col"] in (0, 1, 2, 3) for n in g["nodes"]))

    def test_FR_SWV1_AC_3_a_hand_off_nobody_took_points_at_the_tool_as_a_gap(self):
        self.handoff(3, change="T-020", to="cursor")
        g = swarm_graph.graph(self.p, swarm_plus.view(self.p, "24h"))
        tool = next(n for n in g["nodes"] if n["kind"] == "tool")
        self.assertEqual((tool["id"], tool["family"], tool["state"]), ("tool:cursor", "gap", "unreached"))

    def test_FR_SWV1_AC_3_a_nudge_is_an_edge_with_its_state_and_stalled_edges_come_first(self):
        self.session(self.main, SID, minutes_ago=1)
        nudge.create(self.p, to="claude-code", session="1a2b3c4d", text="What is left?", person=PERSON,
                     persona="developer")
        self.clock.advance(hours=3)
        self.now = self.now.__class__.fromisoformat(self.factory.clock.stamp().replace("Z", "+00:00"))
        g = swarm_graph.graph(self.p, swarm_plus.view(self.p, "24h"))
        first = g["edges"][0]
        self.assertEqual((first["kind"], first["record"]), ("nudge", "N-0001"))

    def test_FR_SWV1_AC_4_sessions_group_by_the_goal_they_took_and_none_is_never_guessed(self):
        self.two()
        v = swarm_plus.view(self.p, "24h")
        goals = {g["id"]: g for g in v["goals"]}
        self.assertEqual(goals["T-012"]["lanes"], ["claude-code:1a2b3c4d"])
        self.assertEqual(goals[swarm_graph.NONE]["lanes"], ["claude-code:5e6f7a8b"])
        self.assertEqual(goals[swarm_graph.NONE]["title"], "No goal said")
        lane = next(r for r in v["lanes"] if r["key"] == "claude-code:1a2b3c4d")
        self.assertEqual(lane["goal"], "T-012")

    def test_FR_SWV1_AC_3_AC_4_ask_rihma_who_handed_what_and_which_agents_are_on_a_goal(self):
        self.two()
        got = assistant.ask(self.factory, "show the hand-off graph", project_id=self.p.pid, persona="developer")
        self.assertIn(f"{PERSON} to Claude Code 1a2b3c4d: handoff", got["answer"])
        self.assertEqual(got["navigate"], {"route": f"#/p/{self.p.pid}/swarm?view=graph", "control": "swarm_graph"})
        on = swarm_chat.answer(self.factory, "which agents are on goal T-012?", self.p, "developer")
        self.assertIn("Claude Code 1a2b3c4d", on["answer"])
        self.assertNotIn("5e6f7a8b", on["answer"])
        self.assertEqual(on["navigate"]["control"], "swarm_group_goal")
        none = swarm_chat.answer(self.factory, "which agents are on goal T-999?", self.p, "developer")
        self.assertIn("No coding agent session works on T-999", none["answer"])

    def test_FR_VIZ1_AC_3_ask_rihma_who_hands_off_to_whom_and_what_triggers_what(self):
        from kernel import automation_map
        from kernel.checks import store as cstore

        self.two()
        got = swarm_chat.answer(self.factory, "who hands off to whom?", self.p, "developer")
        self.assertIn(f"{PERSON} to Claude Code 1a2b3c4d: 1", got["answer"])
        self.assertEqual(got["navigate"]["control"], "swarm_flow")
        # Empty state: says nothing runs yet with a concrete next step (never just describing a view)
        automation_map.clear_cache()
        empty = swarm_chat.answer(self.factory, "what triggers what?", self.p, "developer")
        self.assertIn("Nothing runs by itself", empty["answer"])
        self.assertEqual(empty["navigate"], {"route": f"#/p/{self.p.pid}/automations", "control": "automations_flow"})
        # Real state: enable a scheduled check and add a CI workflow, verify real trigger -> item -> place edges
        cstore.enable(self.p, "ci", every="60m", person=PERSON, persona="developer")
        wf = self.main / ".github" / "workflows"
        wf.mkdir(parents=True, exist_ok=True)
        (wf / "tests.yml").write_text("name: Run tests\non: [push]\njobs:\n  test:\n    runs-on: ubuntu-latest\n",
                                      encoding="utf-8")
        automation_map.clear_cache()
        trig = swarm_chat.answer(self.factory, "what triggers what in the swarm automations?", self.p, "developer")
        self.assertIn("Run tests", trig["answer"])
        self.assertIn("GitHub Actions", trig["answer"])
        self.assertIn("->", trig["answer"])
        self.assertEqual(trig["navigate"], {"route": f"#/p/{self.p.pid}/automations", "control": "automations_flow"})

    def test_FR_SWV1_AC_3_the_graph_route_reads_and_writes_nothing(self):
        self.two()
        call = serve(self)                                       # signing in writes its session first
        before = tree(self.factory.home)
        status, g, _ = call("GET", f"/api/projects/{self.p.pid}/swarm/graph?window=24h")
        self.assertEqual(status, 200, g)
        self.assertTrue(any(e["kind"] == "handoff" for e in g["edges"]))
        self.assertEqual(call("GET", f"/api/projects/{self.p.pid}/swarm/graph?window=9y")[0], 400)
        self.assertEqual(tree(self.factory.home), before)

    def test_FR_SWV1_AC_3_the_graph_view_draws_with_the_graph_kit_and_a_table_beside(self):
        js = (ROOT / "cockpit" / "static" / "swarm_graph.js").read_text(encoding="utf-8")
        for needle in ("drawGraph", '"data-control": "swarm_graph"', '"data-control": "swarm_group_goal"', "<table"):
            self.assertIn(needle.replace("<table", "table"), js)
        draw = (ROOT / "cockpit" / "static" / "graph_draw.js").read_text(encoding="utf-8")
        self.assertIn("n.col", draw)
        self.assertIn("o.label", draw)

    def test_FR_SWV1_AC_4_swarm_view_resets_view_and_group_from_route_and_leaves_graph_for_goal(self):
        js = (ROOT / "cockpit" / "static" / "swarm.js").read_text(encoding="utf-8")
        self.assertNotIn('if (q.get("view"))', js)
        self.assertNotIn('if (q.get("group"))', js)
        self.assertIn('F.view = q.get("view") === "graph" ? "graph" : "lanes"', js)
        self.assertIn('F.group = q.get("group") === "goal" ? "goal" : "none"', js)
        self.assertIn('keepInRoute("view", null)', js)
        self.assertIn("aria-checked", js)

    def test_FR_SWV1_AC_4_goal_cards_keep_non_session_coding_lanes_and_filter_goals_to_surviving_lanes(self):
        import shutil
        import subprocess

        js = (ROOT / "cockpit" / "static" / "swarm_graph.js").read_text(encoding="utf-8")
        self.assertNotIn('people.filter((l) => l.band !== "coding")', js)
        if not shutil.which("node"):
            return
        script = r"""
globalThis.Node = class {};
const el = (tag, a, ...kids) => Object.assign(new Node(), { tag, attrs: a || {}, kids: kids.flat(Infinity).filter((x) => x !== null && x !== undefined && x !== false) });
const mk = (tag) => Object.assign(new Node(), { tag, attrs: {}, style: { setProperty() {} }, kids: [], setAttribute(k, v) { this.attrs[k] = String(v); },
  addEventListener() {}, append(...xs) { this.kids.push(...xs); }, replaceChildren(...xs) { this.kids = xs; } });
globalThis.document = {
  createElement: mk, createElementNS: (_ns, tag) => mk(tag), createTextNode: (t) => String(t),
  getElementById: () => null, querySelector: () => null, querySelectorAll: () => [],
};
globalThis.window = globalThis;
globalThis.location = { hash: "" };
globalThis.localStorage = { getItem: () => null, setItem() {}, removeItem() {} };
const { goalCards } = await import(process.argv[1]);
const calls = [];
const A = { agentsCard: (pid, sub, again, _A, opt) => { calls.push({ opt, lanes: sub.lanes.map((l) => l.key), bands: sub.bands.map((b) => b.key) }); return el("section", opt); } };
const bands = [{ key: "people", label: "People" }, { key: "coding", label: "Coding" }, { key: "rihma", label: "Rihma" }];
const v = {
  bands,
  lanes: [
    { key: "people", band: "people" },
    { key: "claude-code:1a2b3c4d", band: "coding", session: "1a2b3c4d" },
    { key: "away:remote", band: "coding", session: null, off: { note: "not on this computer" } },
    { key: "rihma:none", band: "rihma" },
  ],
  goals: [
    { id: "T-012", title: "T-012", lanes: ["claude-code:1a2b3c4d", "claude-code:filtered-out"], open_items: 1, state: "active" },
    { id: "T-999", title: "T-999", lanes: ["claude-code:filtered-out"], open_items: 0, state: "idle" },
  ],
};
const out = goalCards("p1", v, () => {}, A);
const text = JSON.stringify(out);
if (calls.some((c) => c.opt && c.opt.id === "sw-goal-T-999")) throw new Error("empty goal T-999 rendered");
if (!text.includes("1 session(s)")) throw new Error("filtered goal count wrong: " + text);
const rest = calls.find((c) => c.opt && c.opt.id === "sw-goal-rest");
if (!rest || !rest.lanes.includes("away:remote")) throw new Error("away:remote dropped from rest: " + JSON.stringify(rest));
if (!rest.bands.includes("coding")) throw new Error("coding band missing from rest: " + JSON.stringify(rest));
console.log("OK");
"""
        url = (ROOT / "cockpit" / "static" / "swarm_graph.js").resolve().as_uri()
        res = subprocess.run(["node", "--input-type=module", "-e", script, url],
                             capture_output=True, text=True, check=False)
        self.assertEqual(res.returncode, 0, res.stderr or res.stdout)

    def test_FR_VIZ1_AC_3_both_flows_use_the_kits_layered_flow_with_a_table_twin_and_a_drawer(self):
        static = ROOT / "cockpit" / "static"
        hand = (static / "handoff_flow.js").read_text(encoding="utf-8")
        auto = (static / "automation_flow.js").read_text(encoding="utf-8")
        for js, control in ((hand, "swarm_flow"), (auto, "automations_flow")):
            needles = ('from "./dag.js"', "dag({", "table: true", "onNode:", f'"data-control": "{control}"', "none:")
            for needle in needles:
                self.assertIn(needle, js, (control, needle))
        self.assertIn("openDrawer(", hand)                       # a node opens its items
        self.assertIn("openItem(it, opts)", auto)                # a thing opens its own drawer
        self.assertIn("flowCard(pid, v, A, again)", (static / "swarm.js").read_text(encoding="utf-8"))
        self.assertIn('import("./automation_flow.js")', (static / "automations.js").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
