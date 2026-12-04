/* Organic three-layer Visual Command Center (kernel/mycelium.py):
   Minimalist, lens-driven visual view comparing local IDE/terminal agents (Soil) vs Rihmasto agents & governance (Core)
   and external CI/CD / local preview / cloud runtime (Canopy). Users can filter by lens or actor group, expand details
   modularly on click, see the recommended next step for their lens, and ask Rihma questions inline without leaving the map.
   100% CSP-safe (no inline styles or scripts). */

import { S, h, fill, icon, chip, api, enc, button, empty } from "./core.js";
import { openAssistant, send as askRihma } from "./assistant.js";
import { agentDriftCard } from "./drift.js";
import { columns, SERIES } from "./charts.js";

const SVG_NS = "http://www.w3.org/2000/svg";
const LENSES = [
  ["all", "All lenses"], ["delivery", "Delivery"], ["business", "Business"],
  ["concept", "Concept"], ["operations", "Operations"], ["compliance", "Compliance"], ["insight", "Insight"],
];
const GROUPS = [
  ["all", "Everything"], ["ide", "IDE & terminal agents"], ["rihmasto", "Rihmasto agents & loop"], ["attention", "Needs attention"],
];
const LAYER_META = {
  canopy: { y: 78, bandY: 16, label: "CANOPY · CI/CD, PREVIEW & LIVE RUNTIME" },
  core: { y: 220, bandY: 158, label: "RIHMASTO AGENTS · GOVERNANCE, DECISIONS & CHANNEL" },
  soil: { y: 362, bandY: 300, label: "YOUR IDE & TERMINAL AGENTS · CLAUDE, CURSOR, CODEX, AGY" },
};
const STATE_INFO = {
  active: ["good", "pulse", "Active now"],
  healthy: ["info", "check-circle", "Connected"],
  attention: ["warning", "alert", "Needs attention"],
  idle: ["neutral", "clock", "Ready"],
  missing: ["nm", "dashed", "Not connected"],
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

const needsYou = (n) => n.state === "attention" || n.state === "missing";

function matchesFilter(node, lens, group) {
  if (group === "attention") return needsYou(node);      // a lens never hides what needs you: the count says so
  const lensOk = lens === "all" || (node.lenses || []).includes(lens);
  if (!lensOk) return false;
  if (group === "ide") return node.layer === "soil";
  if (group === "rihmasto") return node.layer === "core";
  return true;
}

const LAYER_WORD = { soil: "your IDE and tools", core: "Rihmasto", canopy: "where it runs" };

// What needs you, in words, each with the place to fix it: the picture alone says too little.
function attentionList(data, onSelect) {
  const items = (data.nodes || []).filter(needsYou);
  if (!items.length) {
    return h("p", { class: "note small", "data-key": "myc-attn-none", "data-control": "map_attention" }, icon("check-circle"), h("span", null, "Nothing here needs you right now."));
  }
  return h("section", { class: "panel myc-attn", "data-key": "myc-attn", "data-control": "map_attention" },
    h("h3", null, items.length === 1 ? "1 thing needs you" : items.length + " things need you"),
    h("ul", { class: "plain myc-attn-list" }, items.map((n) => h("li", { class: "myc-attn-item", "data-key": "myc-attn:" + n.id },
      h("div", { class: "myc-attn-txt" },
        h("b", null, n.label), h("span", { class: "muted small" }, " · " + (LAYER_WORD[n.layer] || n.layer)),
        h("div", { class: "small" }, n.sub),
        n.why_missing ? h("div", { class: "small muted" }, n.why_missing) : null),
      h("div", { class: "btns" },
        n.route ? h("a", { class: "btn small primary", href: n.route, "data-key": "myc-attn-open:" + n.id },
          icon("arrow-right"), h("span", { class: "lbl" }, "Open")) : null,
        button("Show on map", { kind: "small", key: "myc-attn-show:" + n.id, onclick: () => onSelect(n.id) }))))));
}

function drawSvg(data, lens, group, selectedId, onSelect) {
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
    const dim = !matchesFilter(byId.get(e.from) || {}, lens, group) && !matchesFilter(byId.get(e.to) || {}, lens, group);
    const cls = "myc-edge" + (e.active ? " is-active" : "") + (e.dashed ? " is-dashed" : "") + (dim ? " is-dim" : "");
    return svgEl("path", { d, class: cls });
  });
  const nodes = (data.nodes || []).map((n) => {
    const p = pos.get(n.id);
    if (!p) return null;
    const hit = matchesFilter(n, lens, group);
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
    "aria-label": "Organic visual command map of " + (data.title || "project") }, [...bands, ...edges, ...nodes]);
}

function lensPulse(data, lens, pid) {
  const nodes = (data.nodes || []).filter((n) => matchesFilter(n, lens, "all"));
  const attn = nodes.filter((n) => n.state === "attention");
  const active = nodes.filter((n) => n.state === "active");
  const missing = nodes.filter((n) => n.state === "missing");
  const lensName = (LENSES.find(([id]) => id === lens) || ["", "All lenses"])[1];
  const line = attn.length
    ? attn.length + " item(s) need attention here: " + attn.map((n) => n.label).join(", ") + "."
    : active.length
      ? active.length + " live stream(s) active now: " + active.map((n) => n.label).join(", ") + "."
      : missing.length
        ? missing.length + " blind spot(s) not connected yet (" + missing.map((n) => n.label).join(", ") + ")."
        : "Connected and calm across this lens.";
  return h("div", { class: "myc-pulse-bar", "data-key": "myc-pulse" },
    h("div", { class: "myc-pulse-txt" },
      h("b", null, lensName + " lens: "), h("span", null, line)),
    h("div", { class: "btns" },
      button("Ask Rihma what to do next", { icon: "sparkles", kind: "small primary", key: "myc-next-ask", onclick: () => {
        openAssistant();
        askRihma("[UI focus · Visual map · " + lensName + " lens] Summarize what IDE agents vs Rihmasto agents have done here, what matters most from the "
          + lensName + " perspective right now, and give me 1-3 concrete next steps I can nudge Rihmasto or an agent to do.");
      } }),
      h("a", { class: "btn small", href: "#/p/" + enc(pid) + "/board" }, icon("layers"), "Board"),
      h("a", { class: "btn small", href: "#/p/" + enc(pid) + "/console" }, icon("terminal"), "Console")));
}

function compareStrip(data, group, onGroup) {
  const nodes = data.nodes || [];
  const ideNodes = nodes.filter((n) => n.layer === "soil");
  const rihmaNodes = nodes.filter((n) => n.layer === "core");
  const ideActive = ideNodes.filter((n) => n.state === "active").length;
  const rihmaActive = rihmaNodes.filter((n) => n.state === "active").length;
  const attn = nodes.filter(needsYou).length;
  const sessions = ideNodes.filter((n) => n.metrics && n.metrics.lane);   // one soil node per session (FR-SWM2-AC-1)
  const more = ideNodes.reduce((t, n) => t + ((n.metrics || {}).more || 0), 0);
  const measured = sessions.filter((n) => n.metrics.tokens_today !== null && n.metrics.tokens_today !== undefined);
  const today = measured.reduce((t, n) => t + Number(n.metrics.tokens_today || 0), 0);
  const ide = sessions.length ? (sessions.length + more) + " sessions · " + (measured.length ? today.toLocaleString("en-US") + " tokens today" : "tokens not measured")
    : ideActive ? ideActive + " active" : ideNodes.length + " nodes";
  const counts = { all: nodes.length, ide,
    rihmasto: rihmaActive ? rihmaActive + " active" : rihmaNodes.length + " nodes", attention: attn + " open" };
  return h("div", { class: "myc-compare", role: "radiogroup", "aria-label": "Compare IDE agents and Rihmasto agents" },
    GROUPS.map(([id, lbl]) => h("button", { type: "button", role: "radio",
      class: "myc-pill" + (group === id ? " on" : ""), "aria-checked": String(group === id),
      "data-key": "myc-grp:" + id, onclick: () => onGroup(id) },
    h("span", { class: "myc-pill-l" }, lbl),
    h("span", { class: "myc-pill-c" }, String(counts[id] || "")))));
}

/* A coding agent session's tokens per day over the last week (kernel/session_usage.py): not measured is said. */
function dailyChart(node) {
  const m = node.metrics || {};
  const daily = node.metrics && node.metrics.daily;
  if (!Array.isArray(daily) || !daily.length) return null;
  const today = m.tokens_today === null || m.tokens_today === undefined ? "tokens today not measured" : Number(m.tokens_today).toLocaleString("en-US") + " tokens today";
  return h("div", { class: "myc-daily" }, h("p", { class: "small" }, today),
    columns({ series: [{ key: "tokens", label: "tokens", color: SERIES(1) }], height: 90,
      rows: daily.map((d) => ({ label: d.day, short: String(d.day).slice(5), values: { tokens: d.tokens } })) }));
}

function renderInspector(node) {
  if (!node) return h("p", { class: "muted small" }, "Click any node on the map to expand its details or ask Rihma inline.");
  const [tone, ic, word] = STATE_INFO[node.state] || STATE_INFO.idle;
  const metrics = Object.entries(node.metrics || {}).filter(([k, v]) => k !== "daily" && v !== null && v !== undefined && v !== "" && (!Array.isArray(v) || v.length))
    .map(([k, v]) => h("div", { class: "myc-kv" }, h("dt", null, k.replace(/_/g, " ")),
      h("dd", null, typeof v === "object" ? (Array.isArray(v) ? v.join(", ") : JSON.stringify(v)) : String(v))));
  const qInput = h("input", { type: "text", class: "myc-q-in", maxlength: "400",
    placeholder: "Ask Rihma about " + node.label + " (or leave blank for a recommended next step)…",
    "aria-label": "Ask Rihma about " + node.label });
  const sendQ = () => {
    const q = qInput.value.trim();
    openAssistant();
    askRihma(q ? "[UI focus · Live map · " + node.label + "] " + q + " (Current state: " + node.sub + ")"
      : "[UI focus · Live map · " + node.label + "] " + node.ask_question);
    qInput.value = "";
  };
  qInput.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); sendQ(); } });
  const ask = button("Ask Rihma", { icon: "sparkles", kind: "small primary", key: "myc-ask:" + node.id, onclick: sendQ });
  const open = node.route ? h("a", { class: "btn small", href: node.route }, icon("arrow-right"), h("span", { class: "lbl" }, "Drill down")) : null;
  const origins = (node.origins || []).length ? h("details", { class: "small myc-det" },
    h("summary", null, "Files, sessions & references (" + node.origins.length + ")"),
    h("ul", { class: "plain" }, node.origins.map((o) => h("li", { class: "mono small" },
      h("b", null, (o.label || o.kind) + ": "),
      o.kind === "url" && /^https?:\/\//.test(o.ref)
        ? h("a", { href: o.ref, target: "_blank", rel: "noopener noreferrer" }, o.ref) : o.ref)))) : null;
  const details = metrics.length ? h("details", { class: "small myc-det", open: metrics.length <= 4 || null },
    h("summary", null, "Live details (" + metrics.length + ")"),
    h("dl", { class: "myc-dl" }, metrics)) : null;
  return h("aside", { class: "panel myc-insp", "data-node-detail": node.id },
    h("div", { class: "myc-insp-top" },
      h("div", { class: "myc-insp-id" },
        h("span", { class: "tag" }, node.layer === "soil" ? "IDE / local" : node.layer === "core" ? "Rihmasto" : "Runtime / CI"),
        h("h3", null, node.label), chip(tone, ic, word)),
      open),
    h("p", { class: "small" }, node.sub),
    node.why_missing ? h("p", { class: "note warning small" }, icon("alert"), h("span", null, node.why_missing)) : null,
    h("div", { class: "myc-ask-row" }, qInput, ask),
    dailyChart(node),
    details,
    origins);
}

export function render(p) {
  const pid = p.meta.id;
  const box = h("div", { class: "myc-view", "data-control": "mycelium_map" },
    h("div", { class: "q" }, h("h2", { id: "view-title", tabindex: "-1" }, "Live map"),
      h("p", null, "One visual map of your local IDE agents, Rihmasto agents, and deployment reach — click any node to expand or ask Rihma.")),
    h("p", { class: "muted" }, "Mapping live signals…"));
  api("GET", "/api/projects/" + enc(pid) + "/mycelium").then((data) => {
    if (!box.isConnected) return;
    let lens = S.lens && LENSES.some(([id]) => id === S.lens) ? S.lens : "all";
    let group = "all";
    const initial = (data.nodes || []).find((n) => n.state === "active") || (data.nodes || []).find((n) => n.state === "attention") || (data.nodes || [])[0];
    let selectedId = initial ? initial.id : null;
    const pulse = h("div", null);
    const compare = h("div", null);
    const canvas = h("div", { class: "myc-canvas" });
    const insp = h("div", { class: "myc-insp-wrap" });
    const attn = h("div", null);
    const bar = h("div", { class: "myc-lenses", role: "radiogroup", "aria-label": "Filter map by lens" });
    const paint = () => {
      fill(bar, LENSES.map(([id, lbl]) => h("button", { type: "button", role: "radio",
        class: "btn small" + (lens === id ? " primary" : " quiet"), "aria-checked": String(lens === id),
        "data-key": "myc-lens:" + id, onclick: () => { lens = id; paint(); } }, lbl)));
      fill(pulse, lensPulse(data, lens, pid));
      fill(compare, compareStrip(data, group, (g) => {
        group = g;
        const first = g === "attention" && (data.nodes || []).find(needsYou);
        if (first) selectedId = first.id;            // the panel opens on the first thing that needs you
        paint();
      }));
      fill(attn, attentionList(data, (nid) => { selectedId = nid; paint(); insp.scrollIntoView({ block: "nearest" }); }));
      fill(canvas, drawSvg(data, lens, group, selectedId, (nid) => { selectedId = nid; paint(); }));
      fill(insp, renderInspector((data.nodes || []).find((n) => n.id === selectedId)));
    };
    const head = h("div", { class: "q myc-head" },
      h("h2", { id: "view-title", tabindex: "-1" }, "Live map"),
      h("p", null, "Compare what your IDE/terminal agents are doing vs Rihmasto agents, switch lenses to see what matters next, and click any node to drill down."),
      bar);
    const driftDet = h("details", { class: "myc-det" },
      h("summary", null, "Agent performance, context drift & tool usage (expand)"),
      agentDriftCard(pid));
    fill(box, head, attn, pulse, compare, canvas, insp, driftDet);
    paint();
  }).catch((e) => { if (box.isConnected) fill(box, empty("alert", "The live map could not be read: " + e.message)); });
  return box;
}
