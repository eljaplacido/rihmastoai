/* Who handed what to whom, and which agents work on which goal (FR-SWV1-AC-3, FR-SWV1-AC-4; kernel/swarm_graph.py).

     viewControls(F, change)          two segmented controls beside the window: Lanes | Hand-off graph (sw-view) and
                                      group by None | Goal (sw-group); the choice is kept like the window and in the
                                      address (?view=graph, ?group=goal), so Ask Rihma's Take me there opens it
     graphCard(pid, v, again, A)      the hand-off graph drawn with the knowledge graph's kit (graph_draw.js): people,
                                      goals, sessions and Rihma's cells left to right; each node opens its drawer (a
                                      session its lane, a person or goal the hand-offs it holds); beside it a table of
                                      every edge with its record and state, the stalled ones first, each record opening
                                      the tracker item
     goalCards(pid, v, again, A)      the lanes grouped under their goal (collapsible, with sessions, state and open
                                      items), each group one agents card; sessions with no goal under "No goal said",
                                      never guessed

   Reading only. Classes only (swarm.css, graph.css). */

import { h, icon, chip, api, enc, fill, segmented, button } from "./core.js";
import { drawGraph } from "./graph_draw.js";
import { dataTable } from "./charts.js";

const KIND = { person: "a person", goal: "a goal or change", session: "a coding agent session", role: "Rihma's cell", tool: "a tool no session took it on" };
const STATE_TONE = { stalled: "serious", answered: "good", "picked up": "info", handed: "neutral", "works on": "neutral" };

export function viewControls(F, change) {
  return h("span", { class: "sw-views" },
    segmented("sw-view", [["lanes", "Lanes"], ["graph", "Hand-off graph"]], F.view, (x) => change("view", x), { label: "Show the agents as", "data-control": "swarm_graph" }),
    segmented("sw-group", [["none", "No grouping"], ["goal", "By goal"]], F.group, (x) => change("group", x), { label: "Group the lanes", "data-control": "swarm_group_goal" }));
}

function edgeRows(model) {
  const label = new Map((model.nodes || []).map((n) => [n.id, n.short]));
  return (model.edges || []).map((e) => ({ e, from: label.get(e.from) || e.from, to: label.get(e.to) || e.to, kind: e.kind.replace("_", " "), state: e.state, record: e.record }));
}

export function graphCard(pid, v, again, A) {
  const box = h("div", { class: "sw-graph-body" }, h("p", { class: "muted" }, "Reading who handed what to whom…"));
  const card = h("section", { class: "card sw-graph", "data-id": "sw-graph", "aria-labelledby": "sw-graph-h" },
    h("header", { class: "card-head" }, h("span", { class: "card-ic" }, icon("graph")), h("h3", { class: "card-t", id: "sw-graph-h" }, "Hand-off graph")), box);
  const openNode = (nid, model) => {
    const n = (model.nodes || []).find((x) => x.id === nid);
    if (!n) return;
    if (n.kind === "session") { A.openLane(pid, n.id, again); return; }
    const mine = (model.edges || []).filter((e) => (e.from === nid || e.to === nid) && e.record);
    const t = mine.map((e) => v.tracker.find((x) => x.id === e.record)).find(Boolean);
    if (t) A.openItem(pid, t, again);
  };
  api("GET", "/api/projects/" + enc(pid) + "/swarm/graph?window=" + enc(v.window || "24h")).then((model) => {
    if (!(model.edges || []).length) {
      fill(box, h("p", { class: "muted" }, model.said || "Nothing was handed or sent to an agent in this window."),
        h("p", { class: "small muted" }, "Hand a change to an agent from the Board, or nudge one above: each becomes an edge here."));
      return;
    }
    const g = drawGraph(model, { kindLabel: (k) => KIND[k] || k, onSelect: (nid) => openNode(nid, model), label: "Hand-off graph" });
    const rows = edgeRows(model);
    const table = dataTable([{ label: "From", key: "from" }, { label: "To", key: "to" }, { label: "What", key: "kind" },
      { label: "State", value: (r) => chip(STATE_TONE[r.state] || "neutral", null, r.state) },
      { label: "Record", value: (r) => (r.record ? button(r.record, { kind: "small quiet", key: "sw-edge:" + r.record, onclick: () => {
        const t = v.tracker.find((x) => x.id === r.record);
        if (t) A.openItem(pid, t, again); else location.hash = "#/p/" + enc(pid) + "/agents/" + enc(r.record);
      } }) : null), none: "none: it rests on the session's goal" }], rows, "Every hand-off, nudge and agent reply with its record");
    fill(box, h("p", { class: "sw-said small" }, model.said), g.el, h("details", { class: "viz-twin", open: true }, h("summary", null, icon("table"), h("span", null, "Every edge with its record")), table));
  }).catch((e) => fill(box, h("p", { class: "td-err" }, icon("alert"), " The hand-off graph could not be read: " + e.message)));
  return card;
}

export function goalCards(pid, v, again, A) {
  const visible = new Set(v.lanes.map((l) => l.key));
  const goals = (v.goals || []).map((g) => Object.assign({}, g, { lanes: (g.lanes || []).filter((k) => visible.has(k)) })).filter((g) => g.lanes.length);
  if (!goals.length) return A.agentsCard(pid, v, again, A);
  const rest = v.lanes.filter((l) => l.band !== "coding" || !l.session);
  const parts = goals.map((g) => {
    const keys = new Set(g.lanes);
    const sub = Object.assign({}, v, { lanes: v.lanes.filter((l) => keys.has(l.key) || (l.key === "people")), bands: v.bands.filter((b) => b.key === "coding" || b.key === "people") });
    const tone = g.state === "stuck" ? "serious" : g.state === "active" ? "good" : "neutral";
    return h("details", { class: "sw-goal", open: true, "data-key": "sw-goal:" + g.id },
      h("summary", null, icon(g.id === "none" ? "dashed" : "flag"), h("b", null, " " + g.title), " · " + g.lanes.length + " session(s) · " + g.open_items + " open item(s) ", chip(tone, null, g.state)),
      A.agentsCard(pid, sub, again, A, { id: "sw-goal-" + g.id.replace(/[^\w-]/g, "-"), title: g.id === "none" ? "No goal said" : "Working on " + g.title,
        none: "No session of this goal worked in this window." }));
  });
  const hasOtherCoding = rest.some((l) => l.band === "coding");
  const others = Object.assign({}, v, { lanes: rest, bands: hasOtherCoding ? v.bands : v.bands.filter((b) => b.key !== "coding") });
  const restTitle = hasOtherCoding ? "Other agents, People, Rihma and the pipelines" : "People, Rihma and the pipelines";
  return h("div", { class: "sw-goals", "data-id": "sw-agents" }, parts, A.agentsCard(pid, others, again, A, { id: "sw-goal-rest", title: restTitle }));
}
