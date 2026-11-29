/* Rich read-only platform views for the observer page (/o/, observer.js).
   Renders the real Rihmasto visual components (7-stage Overview with KPIs & WIP, organic 3-layer
   Live Map SVG, 5-lane Kanban Board, interactive Knowledge Graph SVG + Table, Deploy & runtime
   reach / Destinations, and live Context with origins & blind spots) strictly read-only and CSP-safe. */

import { h, icon, chip, segmented } from "./core.js";
import { datum, emptyState, localDateTime } from "./words.js";
import { drawGraph, severity, shapeOf } from "./graph_draw.js";

const SVG_NS = "http://www.w3.org/2000/svg";
const LENSES = [["all", "All layers"], ["delivery", "Delivery"], ["business", "Business"],
  ["operations", "Operations"], ["compliance", "Compliance"]];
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
const LANE_LABEL = { planned: "Planned", in_progress: "In progress", in_review: "In review", blocked: "Blocked", done: "Done" };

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

function healthChip(hdata) {
  const s = (hdata && hdata.state) || "not_measured";
  if (s === "on_track" || s === "healthy") return chip("good", "check-circle", "On track");
  if (s === "at_risk" || s === "warning") return chip("warning", "alert", "At risk");
  if (s === "off_track" || s === "failing") return chip("critical", "x-circle", "Off track");
  return chip("nm", "dashed", "Not measured");
}

// -- 1. Overview (stage stepper + KPI strip + WIP + brief + quick jumps) ----------------------------------

export function renderOverview(p, panel, onJump) {
  const d = panel || {};
  const counts = d.counts || {};
  const stages = d.stages || [];
  const wip = d.wip || {};
  const stepper = stages.length ? h("ol", { class: "ob-stepper", "aria-label": "Project stages" },
    stages.map((st) => h("li", { class: "ob-step" + (st.current ? " is-now" : st.done ? " is-done" : "") },
      h("span", { class: "ob-step-n" }, String(st.n)), h("span", { class: "ob-step-lbl" }, st.name)))) : null;
  const kpis = h("div", { class: "ob-kpis" },
    h("div", { class: "ob-kpi" }, h("span", { class: "ob-kpi-k" }, "Stage & health"),
      h("div", { class: "ob-kpi-v" }, "Stage " + (p.stage || "?"), " ", healthChip(d.health)),
      h("span", { class: "small muted" }, p.stage_name || d.profile || "")),
    h("div", { class: "ob-kpi" }, h("span", { class: "ob-kpi-k" }, "Work items"),
      h("div", { class: "ob-kpi-v" }, String(counts.board_cards ?? p.plan.tasks.length)),
      h("span", { class: "small muted" }, (counts.in_progress || 0) + " in progress · " + (counts.blocked || 0) + " blocked · " + (counts.done || 0) + " done")),
    h("div", { class: "ob-kpi" }, h("span", { class: "ob-kpi-k" }, "Working copy"),
      h("div", { class: "ob-kpi-v" }, wip.measured ? (wip.branch || "git") : "—"),
      h("span", { class: "small muted" }, wip.measured ? (wip.changed ? wip.changed + " uncommitted" : "Clean working tree") : (wip.said || "No local working copy"))),
    h("div", { class: "ob-kpi" }, h("span", { class: "ob-kpi-k" }, "Deploy & CI/CD"),
      h("div", { class: "ob-kpi-v" }, String(counts.pipelines || 0) + " pipeline" + ((counts.pipelines || 0) === 1 ? "" : "s")),
      h("span", { class: "small muted" }, (counts.open_decisions ?? p.decisions.length) + " decision(s) waiting")));
  const jumps = h("div", { class: "btns ob-jumps" },
    [["map", "Live map", "graph"], ["board", "Board", "pipeline"], ["graph", "Knowledge graph", "layers"], ["destinations", "Destinations", "globe"]]
      .map(([id, lbl, ic]) => h("button", { type: "button", class: "btn small", onclick: () => onJump(id) }, icon(ic), h("span", { class: "lbl" }, lbl))));
  const nowLine = (d.now && d.now.line) || (p.now && p.now.line) || "No news.";
  return h("div", { class: "ob-pane" },
    h("div", { class: "ob-banner" }, h("p", { class: "ob-now", "data-ud": "" }, nowLine),
      h("p", { class: "small muted" }, p.plan.requirements.length + " requirements · " + p.plan.tasks.length + " tasks · " + p.decisions.length + " decisions waiting")),
    stepper, kpis,
    d.brief ? h("section", { class: "ob-box" }, h("h3", { class: "ob-sub" }, "Project brief"), h("p", { class: "small", "data-ud": "" }, d.brief)) : null,
    wip.said && wip.measured ? h("p", { class: "small muted", "data-ud": "" }, wip.said) : null,
    jumps);
}

// -- 2. Live Map (Organic 3-layer Mycelium SVG + lens filter + node inspector) ----------------------------

function layoutMap(nodes) {
  const pos = new Map();
  for (const layer of ["canopy", "core", "soil"]) {
    const row = nodes.filter((n) => n.layer === layer);
    const step = 840 / Math.max(1, row.length);
    row.forEach((n, i) => pos.set(n.id, { x: Math.round(40 + step * (i + 0.5)), y: LAYER_META[layer].y }));
  }
  return pos;
}

export function renderMap(data, ui, onRedraw) {
  if (!data || !(data.nodes || []).length) {
    return emptyState("observer", null, { what: "Live map has no nodes yet.", how: "Activity from IDE sessions, specs, channel, or CI pipelines appears here automatically." });
  }
  const lens = ui.mapLens || "all";
  const match = (n) => lens === "all" || (n.lenses || []).includes(lens);
  const nodes = data.nodes || [];
  const selected = nodes.find((n) => n.id === ui.mapNode) || nodes[0];
  const pos = layoutMap(nodes);
  const byId = new Map(nodes.map((n) => [n.id, n]));
  const bands = ["canopy", "core", "soil"].map((k) => svgEl("g", { class: "myc-band myc-band-" + k }, [
    svgEl("rect", { x: 16, y: LAYER_META[k].bandY, width: 888, height: 124, rx: 14, class: "myc-band-bg" }),
    svgEl("text", { x: 30, y: LAYER_META[k].bandY + 20, class: "myc-band-lbl" }, [LAYER_META[k].label]),
  ]));
  const edges = (data.edges || []).map((e) => {
    const a = pos.get(e.from); const b = pos.get(e.to);
    if (!a || !b) return null;
    const midY = Math.round((a.y + b.y) / 2);
    const dim = !match(byId.get(e.from) || {}) && !match(byId.get(e.to) || {});
    return svgEl("path", { d: `M ${a.x} ${a.y} C ${a.x} ${midY}, ${b.x} ${midY}, ${b.x} ${b.y}`,
      class: "myc-edge" + (e.active ? " is-active" : "") + (e.dashed ? " is-dashed" : "") + (dim ? " is-dim" : "") });
  });
  const svgnodes = nodes.map((n) => {
    const pt = pos.get(n.id);
    if (!pt) return null;
    const cls = "myc-node myc-st-" + n.state + (match(n) ? "" : " is-dim") + (selected && n.id === selected.id ? " is-sel" : "");
    const g = svgEl("g", { class: cls, tabindex: "0", role: "button", "aria-label": n.label + ": " + (n.sub || "") }, [
      n.state === "active" ? svgEl("rect", { x: pt.x - 86, y: pt.y - 28, width: 172, height: 56, rx: 14, class: "myc-pulse" }) : null,
      svgEl("rect", { x: pt.x - 82, y: pt.y - 24, width: 164, height: 48, rx: 12, class: "myc-box" }),
      svgEl("circle", { cx: pt.x - 66, cy: pt.y, r: 5, class: "myc-dot" }),
      svgEl("text", { x: pt.x - 54, y: pt.y - 4, class: "myc-title" }, [String(n.label || "").slice(0, 21)]),
      svgEl("text", { x: pt.x - 54, y: pt.y + 13, class: "myc-sub" }, [String(n.sub || "").slice(0, 24)]),
    ]);
    const pick = () => { ui.mapNode = n.id; onRedraw(); };
    g.addEventListener("click", pick);
    g.addEventListener("keydown", (ev) => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); pick(); } });
    return g;
  });
  const svg = svgEl("svg", { class: "myc-svg", viewBox: "0 0 920 440", role: "img", "aria-label": "Organic live map" }, [...bands, ...edges, ...svgnodes]);
  const bar = h("div", { class: "seg myc-lenses", role: "radiogroup", "aria-label": "Filter map by lens" },
    LENSES.map(([id, lbl]) => h("button", { type: "button", role: "radio", class: "seg-b", "aria-checked": String(lens === id),
      onclick: () => { ui.mapLens = id; onRedraw(); } }, h("span", { class: "lbl" }, lbl))));
  const [tone, ic, word] = STATE_INFO[(selected && selected.state) || "idle"] || STATE_INFO.idle;
  const origins = ((selected && selected.origins) || []).length ? h("details", { class: "small" },
    h("summary", null, "Origin & references (" + selected.origins.length + ")"),
    h("ul", { class: "plain" }, selected.origins.map((o) => h("li", { class: "mono small" },
      h("b", null, (o.label || o.kind) + ": "), String(o.ref || ""))))) : null;
  const insp = selected ? h("aside", { class: "panel myc-insp" },
    h("div", { class: "myc-insp-top" }, h("h3", null, selected.label), chip(tone, ic, word)),
    h("p", { class: "small", "data-ud": "" }, selected.sub || ""),
    selected.why_missing ? h("p", { class: "note warning small" }, icon("alert"), h("span", null, selected.why_missing)) : null,
    origins) : null;
  return h("div", { class: "myc-view" }, bar, h("div", { class: "myc-stage" }, svg), insp);
}

// -- 3. Development Board (5 Kanban lanes) ---------------------------------------------------------------

export function renderBoard(data) {
  const cards = (data && data.cards) || [];
  if (!cards.length) {
    return emptyState("observer", null, { what: "No board items yet.", how: "Tasks, mapped native sources, open findings, and active IDE work appear in lanes here." });
  }
  const lanes = (data.lanes || ["planned", "in_progress", "in_review", "blocked", "done"]);
  return h("div", { class: "ob-lanes" }, lanes.map((ln) => {
    const mine = cards.filter((c) => c.lane === ln);
    return h("section", { class: "ob-lane", "data-lane": ln },
      h("header", { class: "ob-lane-h" }, h("b", null, LANE_LABEL[ln] || ln), h("span", { class: "chip neutral" }, String(mine.length))),
      mine.length ? h("div", { class: "ob-lane-cards" }, mine.map((c) => h("article", { class: "ob-card" },
        h("div", { class: "ob-card-top" }, h("span", { class: "mono small muted" }, c.id),
          c.harness ? h("span", { class: "chip info" }, c.harness) : c.source && c.source !== "task" ? h("span", { class: "chip neutral" }, c.source) : null),
        h("p", { class: "ob-card-t", "data-ud": "" }, c.title || c.id),
        c.why ? h("p", { class: "small muted", "data-ud": "" }, c.why) : null)))
        : h("p", { class: "small muted" }, "Empty"));
  }));
}

// -- 4. Knowledge Graph (real interactive SVG via graph_draw.js + Table toggle) --------------------------

export function renderKnowledgeGraph(data, ui, onRedraw) {
  if (!data || data.outcome !== "answered" || !(data.nodes || []).length) {
    return emptyState("observer", null, { what: "No knowledge graph records yet.", how: "Requirements, criteria, tests, decisions, and releases appear here as linked nodes." });
  }
  const mode = ui.graphMode || "graph";
  const c = data.counts || {};
  const top = h("div", { class: "ob-gbar" },
    segmented("ob-gmode", [["graph", "Graph", "graph"], ["table", "Table", "table"]], mode,
      (v) => { ui.graphMode = v; onRedraw(); }, { label: "Knowledge graph view mode" }),
    h("span", { class: "small muted" }, (c.shown ?? data.nodes.length) + " nodes · " + (c.edges ?? (data.edges || []).length) + " links"));
  const selected = (data.nodes || []).find((n) => n.id === ui.graphNode) || null;
  let body;
  if (mode === "table") {
    body = h("div", { class: "ob-tbl-wrap" }, h("table", { class: "tbl" },
      h("thead", null, h("tr", null, h("th", null, "Node"), h("th", null, "Kind"), h("th", null, "State"), h("th", null, "Summary"))),
      h("tbody", null, data.nodes.slice(0, 80).map((n) => h("tr", null,
        h("td", { class: "mono small" }, n.short || n.id),
        h("td", { class: "small" }, n.kind || ""),
        h("td", { class: "small" }, n.state || "—"),
        h("td", { class: "small", "data-ud": "" }, n.label || ""))))));
  } else {
    const drawing = drawGraph(data, { selected: ui.graphNode, onSelect: (id) => { ui.graphNode = id; onRedraw(); } });
    body = h("div", { class: "ob-gcanvas" }, drawing.el);
  }
  const detail = selected ? h("aside", { class: "panel ob-box" },
    h("div", { class: "myc-insp-top" }, h("h3", null, selected.short || selected.id),
      h("span", { class: "chip " + (severity(selected) || "info") }, selected.kind || "node")),
    h("p", { class: "small", "data-ud": "" }, selected.label || ""),
    h("p", { class: "small muted" }, "Shape: " + shapeOf(selected.family) + (selected.state ? " · State: " + selected.state : ""))) : null;
  return h("div", { class: "ob-pane" }, top, body, detail);
}

// -- 5. Destinations & Deploy Reach ----------------------------------------------------------------------

export function renderDestinations(data) {
  const pipes = (data && data.pipelines) || [];
  const groups = (data && data.destinations && data.destinations.groups) || {};
  const pipeBox = h("section", { class: "ob-box" },
    h("h3", { class: "ob-sub" }, "Detected external CI/CD & runtime definitions"),
    pipes.length ? h("ul", { class: "ob-list" }, pipes.map((p) => h("li", null,
      h("b", null, p.tool || "Pipeline"), " ", h("span", { class: "chip info" }, p.kind || "ci"),
      h("p", { class: "mono small muted" }, (p.files || []).join(", ")))))
      : h("p", { class: "small muted" }, "No external CI/CD workflow files detected in this repository yet."));
  const groupKeys = [["deployed", "Deployed environments"], ["data", "Data & integrations"], ["channels", "Channels"], ["published", "Published & outputs"]];
  const groupBoxes = groupKeys.map(([k, lbl]) => {
    const items = groups[k] || [];
    if (!items.length) return null;
    return h("section", { class: "ob-box" }, h("h3", { class: "ob-sub" }, lbl),
      h("ul", { class: "ob-list" }, items.map((it) => h("li", null,
        h("b", null, datum(it.title || it.name || it.id)), " ",
        it.state ? h("span", { class: "chip neutral" }, String(it.state)) : null,
        it.summary ? h("p", { class: "small muted", "data-ud": "" }, it.summary) : null))));
  }).filter(Boolean);
  return h("div", { class: "ob-pane" }, pipeBox,
    groupBoxes.length ? groupBoxes : h("p", { class: "small muted" }, "No paved-road cloud destinations are configured yet; local preview and Console remain available to the project owner."));
}

// -- 6. Live Context (commits, WIP, local agents, origins, visibility gaps) ------------------------------

export function renderContext(data) {
  const live = (data && data.live) || {};
  const commits = live.recent_commits || [];
  const agents = (live.local_agents && live.local_agents.sessions) || [];
  const gaps = live.visibility_gaps || [];
  const origins = live.origin_refs || [];
  return h("div", { class: "ob-pane" },
    live.wip_summary ? h("section", { class: "ob-box" }, h("h3", { class: "ob-sub" }, "Work in progress"),
      h("p", { class: "small", "data-ud": "" }, live.wip_summary)) : null,
    agents.length ? h("section", { class: "ob-box" }, h("h3", { class: "ob-sub" }, "Local IDE & terminal activity"),
      h("ul", { class: "ob-list" }, agents.map((s) => h("li", null,
        h("b", null, s.harness_label || s.harness || "Agent"), " ",
        s.active ? h("span", { class: "chip good" }, "Active") : h("span", { class: "chip neutral" }, "Recent"),
        s.title ? h("p", { class: "small", "data-ud": "" }, s.title) : null,
        s.last_active_at ? h("p", { class: "small muted" }, localDateTime(s.last_active_at)) : null)))) : null,
    commits.length ? h("section", { class: "ob-box" }, h("h3", { class: "ob-sub" }, "Recent commits"),
      h("ul", { class: "ob-list" }, commits.map((c) => h("li", { class: "mono small", "data-ud": "" }, String(c))))) : null,
    origins.length ? h("section", { class: "ob-box" }, h("h3", { class: "ob-sub" }, "Origin references"),
      h("ul", { class: "ob-list" }, origins.map((o) => h("li", { class: "mono small" },
        h("b", null, (o.label || o.kind || "ref") + ": "), String(o.ref || ""))))) : null,
    gaps.length ? h("section", { class: "ob-box" }, h("h3", { class: "ob-sub" }, "Honest blind spots (what Rihmasto cannot see)"),
      h("ul", { class: "ob-list" }, gaps.map((g) => h("li", { class: "small muted", "data-ud": "" }, String(g))))) : null);
}
