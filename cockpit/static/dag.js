/* A layered flow graph (F5, the chart and drawer kit): who hands off to whom, what feeds what, drawn left to right in
   layers, aggregated so it never turns into a hairball, and laid out the same way every time it opens (no physics, no
   randomness: the order comes from the ids and the edges alone).

     dag(o)                 the chart (a figure)
     layoutDag(nodes, edges)  the layout alone: {layers: [[id]], back: Set of edges drawn backwards, edges}
     aggregateDag(nodes, edges, keyOf, labelOf)  nodes merged by a key (a group, a tool, a lane kind), their counts
                            summed, their edges merged and counted, the edges inside a group dropped

   o: {nodes: [{id, label, sub, count, tone, group, href}], edges: [{from, to, count, tone}], max, label, table,
       onNode(node, element), none}

   With more than o.max nodes (24 by default) the graph is aggregated first: by group when every node has one, else
   the most connected stay and the rest become one "+N more" node; the figure says so. A cycle is drawn with its
   closing edge dashed under the nodes. Edge width says how many (1, 2-3, 4-9, 10 or more), never colour alone.
   Nodes carry their status as a class (status.css), hatched when not measured. One tab stop: the arrow keys move
   between nodes (left and right across layers, up and down within one), Enter or a click calls onNode. */

import { h, svg, icon, attachTip } from "./core.js";
import { tipBox, dataTable, vizDefs, worseTone, TONE_WORD } from "./charts.js";

const W = 156;   // a node's width, in the drawing's units
const NH = 38;   // a node's height
const GX = 56;   // between layers
const GY = 14;   // between nodes of a layer
const PAD = 8;
const cmp = (a, b) => (a < b ? -1 : a > b ? 1 : 0);

/* The layers: cycles broken by a depth-first walk in id order (an edge back to a node still on the walk is drawn
   backwards), each node in the layer of its longest path from a source, then a fixed number of barycentre sweeps
   to order each layer, ties kept in their order. Same input, same layout. */
export function layoutDag(nodes, edges) {
  const ids = nodes.map((n) => String(n.id)).sort(cmp);
  const known = new Set(ids);
  const es = (edges || []).filter((e) => known.has(e.from) && known.has(e.to) && e.from !== e.to)
    .sort((a, b) => cmp(a.from, b.from) || cmp(a.to, b.to));
  const out = new Map(ids.map((id) => [id, []]));
  es.forEach((e) => out.get(e.from).push(e));
  const back = new Set();
  const state = new Map();
  const visit = (id) => {
    state.set(id, 1);
    out.get(id).forEach((e) => { const s = state.get(e.to); if (s === 1) back.add(e); else if (!s) visit(e.to); });
    state.set(id, 2);
  };
  const into = new Set(es.map((e) => e.to));
  ids.filter((id) => !into.has(id)).concat(ids).forEach((id) => { if (!state.get(id)) visit(id); });
  const fwd = es.filter((e) => !back.has(e));
  const layer = new Map(ids.map((id) => [id, 0]));
  const indeg = new Map(ids.map((id) => [id, 0]));
  fwd.forEach((e) => indeg.set(e.to, indeg.get(e.to) + 1));
  const queue = ids.filter((id) => !indeg.get(id));
  while (queue.length) {
    const id = queue.shift();
    fwd.filter((e) => e.from === id).forEach((e) => {
      layer.set(e.to, Math.max(layer.get(e.to), layer.get(id) + 1));
      indeg.set(e.to, indeg.get(e.to) - 1);
      if (!indeg.get(e.to)) queue.push(e.to);
    });
  }
  const layers = Array.from({ length: Math.max(0, ...layer.values()) + 1 }, () => []);
  ids.forEach((id) => layers[layer.get(id)].push(id));
  sweep(layers, fwd);
  return { layers, back, edges: es };
}

function sweep(layers, fwd) {
  const idx = new Map();
  layers.forEach((l) => l.forEach((id, i) => idx.set(id, i)));
  const preds = new Map();
  const succs = new Map();
  fwd.forEach((e) => {
    preds.set(e.to, (preds.get(e.to) || []).concat(e.from));
    succs.set(e.from, (succs.get(e.from) || []).concat(e.to));
  });
  for (let round = 0; round < 4; round += 1) {
    const down = round % 2 === 0;
    const order = down ? layers.slice(1) : layers.slice(0, -1).reverse();
    order.forEach((l) => {
      const near = down ? preds : succs;
      const key = new Map(l.map((id) => {
        const ns = near.get(id) || [];
        return [id, ns.length ? ns.reduce((a, x) => a + idx.get(x), 0) / ns.length : idx.get(id)];
      }));
      l.sort((a, b) => key.get(a) - key.get(b) || idx.get(a) - idx.get(b));
      l.forEach((id, i) => idx.set(id, i));
    });
  }
}

export function aggregateDag(nodes, edges, keyOf, labelOf) {
  const groups = new Map();
  const keyFor = new Map();
  nodes.forEach((n) => {
    const k = String(keyOf(n));
    keyFor.set(String(n.id), k);
    const g = groups.get(k) || { id: k, label: labelOf ? labelOf(k, n) : k, count: 0, members: [], tone: null };
    g.count += n.count || 1;
    g.members.push(n);
    g.tone = g.tone ? worseTone(g.tone, n.tone) : (n.tone || "neutral");
    groups.set(k, g);
  });
  const merged = new Map();
  (edges || []).forEach((e) => {
    const a = keyFor.get(String(e.from));
    const b = keyFor.get(String(e.to));
    if (!a || !b || a === b) return;
    const k = a + "\u0000" + b;
    const x = merged.get(k) || { from: a, to: b, count: 0, tone: null };
    x.count += e.count || 1;
    x.tone = x.tone ? worseTone(x.tone, e.tone) : (e.tone || "neutral");
    merged.set(k, x);
  });
  groups.forEach((g) => { if (!g.sub) g.sub = g.members.length + (g.members.length === 1 ? " item" : " items"); });
  return { nodes: [...groups.values()], edges: [...merged.values()] };
}

// Too many nodes: aggregated by group, or the most connected kept and the rest folded into one.
function tame(nodes, edges, max) {
  if (nodes.length <= max) return { nodes, edges, folded: 0 };
  if (nodes.every((n) => n.group)) return Object.assign(aggregateDag(nodes, edges, (n) => n.group), { folded: nodes.length });
  const degree = new Map(nodes.map((n) => [n.id, 0]));
  edges.forEach((e) => { [e.from, e.to].forEach((id) => { if (degree.has(id)) degree.set(id, degree.get(id) + (e.count || 1)); }); });
  const keep = new Set(nodes.slice().sort((a, b) => degree.get(b.id) - degree.get(a.id) || cmp(a.id, b.id)).slice(0, max - 1).map((n) => n.id));
  const rest = nodes.length - keep.size;
  const out = aggregateDag(nodes, edges, (n) => (keep.has(n.id) ? n.id : "_more"),
    (k, n) => (k === "_more" ? "+" + rest + " more" : n.label));
  out.nodes.forEach((g) => { if (g.id !== "_more") Object.assign(g, g.members[0], { members: g.members, sub: g.members[0].sub }); });
  return Object.assign(out, { folded: rest });
}

const widthOf = (n) => (n >= 10 ? 4 : n >= 4 ? 3 : n >= 2 ? 2 : 1);
const clip = (s, n) => (String(s).length > n ? String(s).slice(0, n - 1) + "…" : String(s));

function edgeEl(e, pos, isBack) {
  const a = pos.get(e.from);
  const b = pos.get(e.to);
  let d;
  if (isBack) {
    const y = Math.max(a.y, b.y) + NH + 12;
    d = "M" + (a.x + W / 2) + " " + (a.y + NH) + " C" + (a.x + W / 2) + " " + y + " " + (b.x + W / 2) + " " + y + " " + (b.x + W / 2) + " " + (b.y + NH);
  } else {
    const x1 = a.x + W;
    const y1 = a.y + NH / 2;
    const x2 = b.x;
    const y2 = b.y + NH / 2;
    const xm = (x1 + x2) / 2;
    d = "M" + x1 + " " + y1 + " C" + xm + " " + y1 + " " + xm + " " + y2 + " " + (x2 - 2) + " " + y2;
  }
  const g = svg("g", { class: "dag-e st-" + (e.tone || "neutral") + " w" + widthOf(e.count || 1) + (isBack ? " back" : "") },
    svg("path", { class: "dag-hit", d }), svg("path", { class: "dag-line", d, "marker-end": "url(#vk-arrow)" }));
  attachTip(g, () => tipBox(e.fromLabel + " → " + e.toLabel, [{ value: String(e.count || 1), label: (e.count || 1) === 1 ? "time" : "times" }],
    isBack ? "goes back to an earlier step" : null));
  return g;
}

function nodeEl(n, p, o) {
  const tone = n.tone || "neutral";
  const g = svg("g", { class: "dag-n st-" + tone, transform: "translate(" + p.x + " " + p.y + ")", tabindex: "-1",
    role: o.onNode ? "button" : "img", "data-node": n.id,
    "aria-label": [n.label, n.sub || (n.count ? n.count + "" : ""), TONE_WORD[tone]].filter(Boolean).join(", ") },
  svg("rect", { class: "dag-box", width: String(W), height: String(NH), rx: "6" }),
  svg("rect", { class: "dag-bar", width: "4", height: String(NH - 8), x: "3", y: "4", rx: "2" }),
  svg("text", { class: "dag-t", x: "14", y: "16" }, clip(n.label, 21)),
  svg("text", { class: "dag-s", x: "14", y: "30" }, clip(n.sub || (n.count !== undefined ? String(n.count) : ""), 26)));
  attachTip(g, () => tipBox(n.label, [{ value: n.sub || String(n.count || ""), label: TONE_WORD[tone] || "" }],
    n.members && n.members.length > 1 ? n.members.slice(0, 6).map((m) => m.label).join(", ") + (n.members.length > 6 ? "…" : "") : null));
  if (o.onNode) g.addEventListener("click", () => o.onNode(n, g));
  return g;
}

function wireKeys(root, layers, els, o) {
  const first = layers[0] && layers[0][0];
  if (!first) return;
  let cur = els.get(first);
  cur.setAttribute("tabindex", "0");
  const where = new Map();
  layers.forEach((l, li) => l.forEach((id, i) => where.set(els.get(id), [li, i])));
  const pick = (li, i) => { const l = layers[li]; return l && l.length ? els.get(l[Math.min(i, l.length - 1)]) : null; };
  root.addEventListener("keydown", (e) => {
    const pos = where.get(e.target.closest && e.target.closest(".dag-n"));
    if (!pos) return;
    if ((e.key === "Enter" || e.key === " ") && o.onNode) { e.preventDefault(); e.target.dispatchEvent(new MouseEvent("click", { bubbles: true })); return; }
    const [li, i] = pos;
    const next = { ArrowRight: () => pick(li + 1, i), ArrowLeft: () => pick(li - 1, i), ArrowDown: () => pick(li, i + 1),
      ArrowUp: () => pick(li, Math.max(0, i - 1)) }[e.key];
    const el = next ? next() : null;
    if (!el) return;
    e.preventDefault();
    cur.setAttribute("tabindex", "-1");
    el.setAttribute("tabindex", "0");
    cur = el;
    el.focus();
  });
}

export function dag(opts) {
  const o = opts || {};
  const given = (o.nodes || []).map((n) => Object.assign({}, n, { id: String(n.id) }));
  if (!given.length) return h("p", { class: "muted small viz-none" }, o.none || "Nothing flows here yet.");
  const raw = (o.edges || []).map((e) => Object.assign({}, e, { from: String(e.from), to: String(e.to) }));
  const t = tame(given, raw, o.max || 24);
  const byId = new Map(t.nodes.map((n) => [n.id, n]));
  const L = layoutDag(t.nodes, t.edges);
  L.edges.forEach((e) => { e.fromLabel = byId.get(e.from).label; e.toLabel = byId.get(e.to).label; });
  const tallest = Math.max(...L.layers.map((l) => l.length));
  const vw = PAD * 2 + L.layers.length * W + (L.layers.length - 1) * GX;
  const vh = PAD * 2 + tallest * NH + (tallest - 1) * GY + (L.back.size ? 16 : 0);
  const pos = new Map();
  L.layers.forEach((l, li) => {
    const off = (tallest - l.length) * (NH + GY) / 2;
    l.forEach((id, i) => pos.set(id, { x: PAD + li * (W + GX), y: PAD + off + i * (NH + GY) }));
  });
  vizDefs();
  const els = new Map();
  const nodesG = svg("g", { class: "dag-nodes" }, L.layers.flat().map((id) => { const el = nodeEl(byId.get(id), pos.get(id), o); els.set(id, el); return el; }));
  const root = svg("svg", { class: "dag-svg", viewBox: "0 0 " + vw + " " + vh, role: "group", "aria-label": o.label || "Flow",
    style: { maxWidth: vw + "px" } }, svg("g", { class: "dag-edges" }, L.edges.map((e) => edgeEl(e, pos, L.back.has(e)))), nodesG);
  wireKeys(root, L.layers, els, o);
  const rows = L.edges.map((e) => ({ from: e.fromLabel, to: e.toLabel, count: e.count || 1 }));
  return h("figure", { class: "viz dag" }, // never shrunk past four fifths, where its words stop being readable: a long flow scrolls inside its frame
    h("div", { class: "dag-wrap", style: { "--dag-min": Math.round(vw * 0.8) + "px" } }, root),
    t.folded ? h("p", { class: "viz-note" }, icon("layers"), " " + t.folded + " items grouped into " + t.nodes.length + " so the picture stays readable") : null,
    o.table ? h("details", { class: "viz-twin" }, h("summary", null, icon("table"), h("span", null, "Table")),
      dataTable([{ label: "From", key: "from" }, { label: "To", key: "to" }, { label: "How many", key: "count", num: true }], rows, o.label || "Flow")) : null);
}
