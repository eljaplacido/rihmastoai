/* Organic three-layer Mycelium map (kernel/mycelium.py): visualizes dev & IDE agents (Soil), Rihmasto
   governance & coordination (Core), and external CI/CD / local preview / cloud runtime (Canopy) with
   lens-aware highlighting, honest blind-spot explanations, and one-click Ask Rihma actions. CSP-safe SVG. */

import { S, h, fill, icon, chip, api, enc, button, empty } from "./core.js";
import { openAssistant, send as askRihma } from "./assistant.js";

const SVG_NS = "http://www.w3.org/2000/svg";
const LENSES = [
  ["all", "All layers"], ["delivery", "Delivery"], ["business", "Business"],
  ["concept", "Concept"], ["operations", "Operations"], ["compliance", "Compliance"], ["insight", "Insight"],
];
const LAYER_META = {
  canopy: { y: 78, bandY: 16, label: "CANOPY · DEPLOY & RUNTIME REACH" },
  core: { y: 220, bandY: 158, label: "MYCELIUM · RIHMASTO CORE & HITL" },
  soil: { y: 362, bandY: 300, label: "SOIL · DEV & LOCAL IDE AGENTS" },
};
const STATE_INFO = {
  active: ["good", "pulse", "Active now"],
  healthy: ["info", "check-circle", "Connected"],
  attention: ["warning", "alert", "Needs attention"],
  idle: ["neutral", "clock", "Ready to extend"],
  missing: ["nm", "dashed", "Not connected yet"],
};

function svgEl(tag, attrs, children) {
  const el = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v !== null && v !== undefined) el.setAttribute(k, String(v));
  }
  for (const c of children || []) {
    if (typeof c === "string") el.appendChild(document.createTextNode(c));
    else if (c) el.appendChild(c);
  }
  return el;
}

function layoutNodes(nodes) {
  const pos = new Map();
  for (const layer of ["canopy", "core", "soil"]) {
    const row = nodes.filter((n) => n.layer === layer);
    const span = 840;
    const step = span / Math.max(1, row.length);
    row.forEach((n, i) => {
      pos.set(n.id, { x: Math.round(40 + step * (i + 0.5)), y: LAYER_META[layer].y });
    });
  }
  return pos;
}

function matchesLens(node, lens) {
  return lens === "all" || (node.lenses || []).includes(lens);
}

function drawSvg(data, lens, selectedId, onSelect) {
  const pos = layoutNodes(data.nodes || []);
  const bands = ["canopy", "core", "soil"].map((k) => {
    const m = LAYER_META[k];
    return svgEl("g", { class: "myc-band myc-band-" + k }, [
      svgEl("rect", { x: 16, y: m.bandY, width: 888, height: 124, rx: 14, class: "myc-band-bg" }),
      svgEl("text", { x: 30, y: m.bandY + 20, class: "myc-band-lbl" }, [m.label]),
    ]);
  });
  const byId = new Map((data.nodes || []).map((n) => [n.id, n]));
  const edges = (data.edges || []).map((e) => {
    const a = pos.get(e.from);
    const b = pos.get(e.to);
    if (!a || !b) return null;
    const midY = Math.round((a.y + b.y) / 2);
    const d = `M ${a.x} ${a.y} C ${a.x} ${midY}, ${b.x} ${midY}, ${b.x} ${b.y}`;
    const dim = !matchesLens(byId.get(e.from) || {}, lens) && !matchesLens(byId.get(e.to) || {}, lens);
    const cls = "myc-edge" + (e.active ? " is-active" : "") + (e.dashed ? " is-dashed" : "") + (dim ? " is-dim" : "");
    return svgEl("path", { d, class: cls });
  });
  const nodes = (data.nodes || []).map((n) => {
    const p = pos.get(n.id);
    if (!p) return null;
    const hit = matchesLens(n, lens);
    const sel = n.id === selectedId;
    const cls = "myc-node myc-st-" + n.state + (hit ? "" : " is-dim") + (sel ? " is-sel" : "");
    const g = svgEl("g", { class: cls, tabindex: "0", role: "button", "data-node": n.id,
      "aria-label": n.label + ": " + n.sub }, [
      n.state === "active" ? svgEl("rect", { x: p.x - 86, y: p.y - 28, width: 172, height: 56, rx: 14, class: "myc-pulse" }) : null,
      svgEl("rect", { x: p.x - 82, y: p.y - 24, width: 164, height: 48, rx: 12, class: "myc-box" }),
      svgEl("circle", { cx: p.x - 66, cy: p.y, r: 5, class: "myc-dot" }),
      svgEl("text", { x: p.x - 54, y: p.y - 4, class: "myc-title" }, [n.label.slice(0, 21)]),
      svgEl("text", { x: p.x - 54, y: p.y + 13, class: "myc-sub" }, [(n.sub || "").slice(0, 24)]),
    ]);
    g.addEventListener("click", () => onSelect(n.id));
    g.addEventListener("keydown", (ev) => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); onSelect(n.id); } });
    return g;
  });
  return svgEl("svg", { class: "myc-svg", viewBox: "0 0 920 440", role: "img",
    "aria-label": "Organic live map of " + (data.title || "project") }, [...bands, ...edges, ...nodes]);
}

function renderInspector(node) {
  if (!node) return h("p", { class: "muted small" }, "Click any node on the map to inspect its live state or ask Rihma.");
  const [tone, ic, word] = STATE_INFO[node.state] || STATE_INFO.idle;
  const metrics = Object.entries(node.metrics || {}).filter(([, v]) => v !== null && v !== undefined && v !== "" && (!Array.isArray(v) || v.length))
    .map(([k, v]) => h("div", { class: "myc-kv" }, h("dt", null, k.replace(/_/g, " ")),
      h("dd", null, typeof v === "object" ? (Array.isArray(v) ? v.join(", ") : JSON.stringify(v)) : String(v))));
  const ask = button("Ask Rihma about this", { icon: "sparkles", kind: "small primary", key: "myc-ask:" + node.id,
    onclick: () => { openAssistant(); askRihma(node.ask_question); } });
  const open = node.route ? h("a", { class: "btn small", href: node.route }, icon("arrow-right"), h("span", { class: "lbl" }, "Open view")) : null;
  const origins = (node.origins || []).length ? h("details", { class: "small" },
    h("summary", null, "Origin & references (" + node.origins.length + ")"),
    h("ul", { class: "plain" }, node.origins.map((o) => h("li", { class: "mono small" },
      h("b", null, (o.label || o.kind) + ": "),
      o.kind === "url" && /^https?:\/\//.test(o.ref)
        ? h("a", { href: o.ref, target: "_blank", rel: "noopener noreferrer" }, o.ref) : o.ref)))) : null;
  return h("aside", { class: "panel myc-insp", "data-node-detail": node.id },
    h("div", { class: "myc-insp-top" }, h("h3", null, node.label), chip(tone, ic, word)),
    h("p", { class: "small" }, node.sub),
    node.why_missing ? h("p", { class: "note warning small" }, icon("alert"), h("span", null, node.why_missing)) : null,
    metrics.length ? h("dl", { class: "myc-dl" }, metrics) : null,
    origins,
    h("div", { class: "btns" }, ask, open));
}

export function render(p) {
  const pid = p.meta.id;
  const box = h("div", { class: "myc-view", "data-control": "mycelium_map" },
    h("div", { class: "q" }, h("h2", { id: "view-title", tabindex: "-1" }, "Live map"),
      h("p", null, "How your dev environment and local IDE agents connect through Rihmasto to deployment and runtime.")),
    h("p", { class: "muted" }, "Mapping live signals…"));
  api("GET", "/api/projects/" + enc(pid) + "/mycelium").then((data) => {
    if (!box.isConnected) return;
    let lens = S.lens && LENSES.some(([id]) => id === S.lens) ? S.lens : "all";
    const initial = (data.nodes || []).find((n) => n.state === "active") || (data.nodes || []).find((n) => n.state === "missing") || (data.nodes || [])[0];
    let selectedId = initial ? initial.id : null;
    const canvas = h("div", { class: "myc-canvas" });
    const insp = h("div", { class: "myc-insp-wrap" });
    const bar = h("div", { class: "myc-lenses", role: "radiogroup", "aria-label": "Filter map by lens" });
    const paint = () => {
      fill(bar, LENSES.map(([id, lbl]) => h("button", { type: "button", role: "radio",
        class: "btn small" + (lens === id ? " primary" : " quiet"), "aria-checked": String(lens === id),
        "data-key": "myc-lens:" + id, onclick: () => { lens = id; paint(); } }, lbl)));
      fill(canvas, drawSvg(data, lens, selectedId, (nid) => { selectedId = nid; paint(); }));
      fill(insp, renderInspector((data.nodes || []).find((n) => n.id === selectedId)));
    };
    const head = h("div", { class: "q myc-head" },
      h("h2", { id: "view-title", tabindex: "-1" }, "Live map"),
      h("p", null, "Your project as one living mycelium: local IDE & terminal agents in the soil, Rihmasto governance in the middle, and deployment reach above."),
      h("p", { class: "small muted" }, (data.summary && data.summary.line) || ""),
      bar);
    fill(box, head, canvas, insp);
    paint();
  }).catch((e) => { if (box.isConnected) fill(box, empty("alert", "The live map could not be read: " + e.message)); });
  return box;
}
