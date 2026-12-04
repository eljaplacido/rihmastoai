/* "Who hands off to whom" on the Swarm (FR-VIZ1-AC-3): the kit's layered flow (dag.js) built in the page from the
   swarm's own tracker, with no read of its own.

     flowCard(pid, v, A, again)   people (who handed or nudged) on the left, the coding agents they went to and
                                  Rihma's builder cell on the right; an edge is how many hand-offs and nudges, toned
                                  serious when one is stalled, good when all were answered, neutral while sent. Nodes
                                  are grouped as people and agents, so a busy swarm stays readable; the same tracker
                                  draws the same picture. A node opens the drawer with its items, each opening the
                                  tracker item. The table twin lists every edge; one tab stop, the arrow keys move.

   Classes only (vizkit.css, swarm.css). */

import { h, icon } from "./core.js";
import { dag } from "./dag.js";
import { openDrawer } from "./tracedrawer.js";

const WHO = { "claude-code": "Claude Code", cursor: "Cursor", codex: "Codex", opencode: "OpenCode", agy: "Antigravity CLI", "coding-agent": "any coding agent" };

export function flowModel(tracker) {
  const nodes = new Map();
  const edges = new Map();
  const items = new Map();
  (tracker || []).filter((t) => t.kind === "handoff" || t.kind === "nudge").forEach((t) => {
    const by = String(t.by || (t.nudge || {}).by || "someone");
    const to = t.via === "run" ? "builder" : String(t.to || "coding-agent");
    const a = "p:" + by;
    const b = "a:" + to;
    if (!nodes.has(a)) nodes.set(a, { id: a, label: by, sub: "a person", group: "people", count: 0 });
    if (!nodes.has(b)) nodes.set(b, { id: b, label: to === "builder" ? "Rihma's builder cell" : WHO[to] || to, sub: to === "builder" ? "a run" : "a coding agent", group: "agents", count: 0 });
    nodes.get(a).count += 1;
    nodes.get(b).count += 1;
    const k = a + ">" + b;
    const e = edges.get(k) || { from: a, to: b, count: 0, stalled: 0, answered: 0 };
    e.count += 1;
    if (t.stalled) e.stalled += 1;
    if (t.state === "answered") e.answered += 1;
    edges.set(k, e);
    [a, b].forEach((n) => { if (!items.has(n)) items.set(n, []); items.get(n).push(t); });
  });
  const tone = (e) => (e.stalled ? "serious" : e.answered === e.count ? "good" : "neutral");
  nodes.forEach((n) => { const mine = items.get(n.id) || []; n.tone = mine.some((t) => t.stalled) ? "serious" : mine.every((t) => t.state === "answered") ? "good" : "neutral"; });
  return { nodes: [...nodes.values()].sort((x, y) => (x.id < y.id ? -1 : 1)), edges: [...edges.values()].map((e) => Object.assign(e, { tone: tone(e) })), items };
}

function openNode(pid, node, items, A, again) {
  const mine = items.get(node.id) || [];
  openDrawer({ title: node.label, sub: node.sub, icon: node.group === "people" ? "user" : "bot",
    what: mine.length + " hand-off(s) and nudge(s) in this window, the stalled ones first.",
    steps: mine.slice().sort((x, y) => Number(!!y.stalled) - Number(!!x.stalled)).map((t) => ({ icon: t.kind === "handoff" ? "arrow-right" : "send",
      text: t.id + ": " + (t.title || t.kind) + " (" + t.state + (t.stalled ? ", stalled" : "") + ")", at: t.at, id: t.id,
      tone: t.stalled ? "serious" : t.state === "answered" ? "good" : "neutral" })), stepsTitle: "Its items",
    body: h("div", { class: "btns" }, mine.slice(0, 6).map((t) => h("button", { type: "button", class: "btn small quiet", "data-key": "sw-flow-item:" + t.id,
      onclick: () => A.openItem(pid, t, again) }, icon("eye"), h("span", { class: "lbl" }, "Open " + t.id)))) });
}

export function flowCard(pid, v, A, again) {
  const m = flowModel(v.tracker);
  const chart = dag({ nodes: m.nodes, edges: m.edges, table: true, label: "Who hands off to whom",
    none: "Nothing was handed to an agent yet: hand a change from the Board, or nudge an agent above.",
    onNode: (node) => openNode(pid, node, m.items, A, again) });
  return h("section", { class: "card sw-flow", "data-id": "sw-flow", "data-control": "swarm_flow", "aria-labelledby": "sw-flow-h" },
    h("header", { class: "card-head" }, h("span", { class: "card-ic" }, icon("merge")), h("h3", { class: "card-t", id: "sw-flow-h" }, "Who hands off to whom")),
    chart);
}
