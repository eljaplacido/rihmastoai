/* Cluster bubbles on the Knowledge graph's map (FR-GRV3, M-221): on a big map each cluster is one bubble, and a person
   expands the ones they want in place.

     collapseModel(model, {collapse, expand})  the model the map draws: with collapse "all", or "auto" and more than
                               BUBBLE_AT nodes, each cluster not in expand whose drawn members are two or more becomes one
                               node {id: "bubble:<cid>", family: "bubble", cluster, size, tested, untested, critical,
                               nottestable, ghosts, r}; links are rewired to the bubbles and counted once per pair.
                               "none", or a small map on "auto", returns the model unchanged. The coverage numbers are
                               the cluster's own (kernel/graph_cluster.py summarise), over the whole match.
     bubbleMark(n)             the bubble: a tinted circle (r = 14 + 4 * sqrt(size)) in its cluster's slot, the count in
                               its centre, an outer ring of four arcs (tested: good, untested: warning, contradictions:
                               critical, nothing to test: neutral), and a dashed ring when something is missing.

   Pure: no state, no styles (the CSP): geometry is attributes, colour is classes. */

import { svg } from "./core.js";

export const BUBBLE_AT = 250;
export const bubbleRadius = (size) => 14 + 4 * Math.sqrt(Math.max(1, size || 1));

function drawnBy(nodes) {
  const by = new Map();
  nodes.forEach((n) => { if (n.cluster) by.set(n.cluster, (by.get(n.cluster) || 0) + 1); });
  return by;
}

// Which clusters the map draws as bubbles, for these settings.
export function collapsedOf(model, o) {
  const nodes = model.nodes || [];
  const mode = (o && o.collapse) || "auto";
  if (mode === "none" || (mode === "auto" && nodes.length <= BUBBLE_AT)) return [];
  const open = new Set((o && o.expand) || []);
  return [...drawnBy(nodes).entries()].filter(([cid, k]) => k >= 2 && !open.has(cid)).map(([cid]) => cid);
}

function bubbleOf(c, cid, drawn) {
  const size = c ? c.size : drawn;
  const tested = c ? c.tested : 0;
  const testable = c ? c.testable : 0;
  const critical = c ? c.critical : 0;
  return { id: "bubble:" + cid, node: "bubble:" + cid, family: "bubble", kind: "bubble", cluster: cid, short: c ? c.label : cid,
    label: c ? c.label : cid, state: null, issues: [], size, drawn, tested, testable, untested: Math.max(0, testable - tested), critical,
    nottestable: c ? Math.max(0, c.items - testable) : 0, ghosts: c ? c.ghosts : 0, slot: c ? c.slot || 0 : 0, r: bubbleRadius(size) };
}

export function collapseModel(model, o) {
  const shut = new Set(collapsedOf(model, o));
  if (!shut.size) return model;
  const info = new Map((model.clusters || []).map((c) => [c.id, c]));
  const drawn = drawnBy(model.nodes || []);
  const to = new Map();
  const nodes = [];
  (model.nodes || []).forEach((n) => {
    if (n.cluster && shut.has(n.cluster)) { to.set(n.id, "bubble:" + n.cluster); return; }
    nodes.push(n);
  });
  shut.forEach((cid) => nodes.push(bubbleOf(info.get(cid), cid, drawn.get(cid) || 0)));
  const seen = new Map();
  (model.edges || []).forEach((e) => {
    const a = to.get(e.from) || e.from; const b = to.get(e.to) || e.to;
    if (a === b) return;
    const k = a + "|" + b;
    if (seen.has(k)) { seen.get(k).count += 1; return; }
    seen.set(k, Object.assign({}, e, { from: a, to: b, count: 1 }));
  });
  return Object.assign({}, model, { nodes, edges: [...seen.values()], collapsed: [...shut] });
}

function arc(r, a0, a1) {
  const p = (a) => (r * Math.cos(a)).toFixed(2) + " " + (r * Math.sin(a)).toFixed(2);
  if (a1 - a0 >= Math.PI * 2 - 1e-6) {           // a whole ring: two halves, an arc cannot close on itself
    const mid = a0 + Math.PI;
    return "M" + p(a0) + " A" + r + " " + r + " 0 1 1 " + p(mid) + " A" + r + " " + r + " 0 1 1 " + p(a0);
  }
  return "M" + p(a0) + " A" + r + " " + r + " 0 " + (a1 - a0 > Math.PI ? 1 : 0) + " 1 " + p(a1);
}

export function bubbleMark(n) {
  const r = n.r || bubbleRadius(n.size);
  const parts = [["good", n.tested], ["warning", n.untested], ["critical", n.critical], ["neutral", n.nottestable]].filter((x) => x[1] > 0);
  const total = parts.reduce((s, x) => s + x[1], 0);
  let at = -Math.PI / 2;
  const ring = total ? parts.map(([cls, v]) => {
    const a1 = at + (Math.PI * 2 * v) / total;
    const el = svg("path", { class: "gv-arc " + cls, d: arc(r + 4, at, a1) });
    at = a1;
    return el;
  }) : [svg("circle", { class: "gv-arc nm", r: r + 4 })];
  return svg("g", { class: "gv-bubble-mark" },
    svg("circle", { class: "gv-bubble c-" + (n.slot || 0), r }),
    ring,
    n.ghosts ? svg("circle", { class: "gv-bubble-ghost", r: r + 9 }) : null,
    svg("text", { class: "gv-bubble-n", "text-anchor": "middle", y: 4 }, String(n.size)));
}

// The words a bubble is read by: its name, its size, its coverage, and how to open it.
export function bubbleWords(n) {
  return "Cluster " + n.label + ": " + n.size + " records" + (n.testable ? ", " + n.tested + " of " + n.testable + " tested" : ", nothing to test")
    + (n.critical ? ", " + n.critical + " contradictions" : "") + (n.ghosts ? ", " + n.ghosts + " missing" : "") + ", collapsed. Press E to expand";
}
