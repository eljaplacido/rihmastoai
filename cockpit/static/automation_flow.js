/* "What feeds what" on Automations (FR-VIZ1-AC-3): the kit's layered flow (dag.js) built in the page from the map
   the page already read (/api/automations/map), with no read of its own.

     automationFlow(map, opts)   what starts each thing (a schedule, a commit, a push, by hand) on the left, each
                                 automation, scheduled check, CI workflow and git hook in the middle, the places they
                                 run on the right; where a thing reads code from feeds it too. Each item is toned by
                                 its last result (not measured hatched, never a pass). A thing opens its drawer
                                 (automation_map.js openItem); the table twin lists every edge; one tab stop.

   Classes only (vizkit.css, automations.css). */

import { h, icon, card } from "./core.js";
import { dag } from "./dag.js";
import { openItem } from "./automation_map.js";

const TONE = { ok: "good", failing: "critical", not_measured: "nm", look: "warning", paused: "warning", waiting: "neutral", unknown: "neutral" };
const TRIGGER = { schedule: "on a schedule", by_hand: "by hand", commits: "on a commit", push: "on a push", pull_request: "on a pull request" };

export function flowModel(map) {
  const nodes = new Map();
  const edges = new Map();
  const add = (n) => { if (!nodes.has(n.id)) nodes.set(n.id, n); };
  const link = (a, b, tone) => { const k = a + ">" + b; const e = edges.get(k) || { from: a, to: b, count: 0, tone }; e.count += 1; edges.set(k, e); };
  const placeOf = {};
  (map.bands || []).forEach((b) => (b.items || []).forEach((id) => { placeOf[id] = b; }));
  (map.items || []).forEach((it) => {
    const tone = TONE[it.health] || "neutral";
    const tk = (it.trigger || {}).kind || "by_hand";
    add({ id: "t:" + tk, label: TRIGGER[tk] || tk.replace(/_/g, " "), sub: "what starts it", group: "starts" });
    add({ id: "i:" + it.id, label: it.name, sub: it.kind, tone, group: "things", item: it });
    link("t:" + tk, "i:" + it.id, tone);
    const band = placeOf[it.id];
    if (band) { add({ id: "b:" + band.key, label: band.label, sub: "where it runs", group: "places" }); link("i:" + it.id, "b:" + band.key, tone); }
    (it.reads || []).forEach((r) => {
      const key = String(r.place || r.ref || r);
      add({ id: "r:" + key, label: String(r.words || r.ref || r), sub: "read from", group: "starts" });
      link("r:" + key, "i:" + it.id, "neutral");
    });
  });
  return { nodes: [...nodes.values()].sort((a, b) => (a.id < b.id ? -1 : 1)), edges: [...edges.values()] };
}

export function automationFlow(map, opts) {
  const m = flowModel(map || {});
  const chart = dag({ nodes: m.nodes, edges: m.edges, table: true, label: "What feeds what",
    none: "Nothing runs by itself here yet: Rihma suggests what would, below.",
    onNode: (node) => { const it = node.item || (m.nodes.find((n) => n.id === node.id) || {}).item; if (it) openItem(it, opts); } });
  return h("div", { "data-control": "automations_flow" }, card({ title: "What feeds what", icon: "merge", id: "amp-flow", dataId: "amp-flow",
    info: "What starts each thing, what it is, and where it runs: a thing is coloured by its last result, hatched when not measured. Open one to see why it exists and its controls." },
  chart));
}
