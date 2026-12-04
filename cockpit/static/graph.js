/* The Knowledge graph (FR-GRV1, FR-GRV2): a project's records, or every project's, as the ontology links them
   (kernel/graph_view.py), with what the project itself holds (its areas, its own rules and findings, its latest
   assessment, its named groups) and dashed placeholders for what is missing. One filter panel scopes everything
   shown: layers, kinds, relations, states, time, words and "only issues"; on a phone it is a sheet. Three ways to
   see the same slice: the Map (graph_map.js: organic clusters chosen by Group by, focus and context), the Trace
   (graph_draw.js: the columns from what was asked to what checks it) and the Table, the default on a narrow
   screen. Below the map, the coverage strip compares the clusters, biggest gap first, each with its fix; across
   projects, how deep each project's knowledge goes. A cluster's name opens its panel (Formalize, Fix, Ask Rihma). Click or press Enter on a
   node for its details, its links, its record, Focus here, and Ask Rihma. The filters live in the route
   (#/p/<pid>/graph?kinds=...), so Ask Rihma's Take me there opens a slice; a person saves slices as views, chooses
   the mode a view opens in, pins a slice to Home, and resets to the default. Nothing here writes a record.

   FR-GRV3: on a big map the clusters are bubbles (graph_bubbles.js; collapse= and expand= live in the route), a
   person drags a node to pin it in place, and a saved view keeps the cluster opened and the pinned places as well as
   the filters. A node's details say which cluster it is in for each grouping. The widget on Home is graph_widget.js. */

import { S, h, fill, icon, chip, api, say, button, empty, pageHead, enc, openModal, closeModal, openMenu, needPerson,
  signed, segmented, AuthError } from "./core.js";
import { drawGraph, severity, shapeOf } from "./graph_draw.js";
import { drawMap } from "./graph_map.js";
import { coverageStrip, depthTable } from "./graph_compare.js";
import { clusterPanel, confirmFix, nodeDepth } from "./graph_formalize.js";
import { graphPanel, legend, sevChip, stateChip } from "./graph_panel.js";
import { collapseModel, collapsedOf } from "./graph_bubbles.js";
import "./graph_widget.js";      // the Knowledge graph widget on Home registers itself (FR-GRV3 M-224)
import { governPanel } from "./govern.js";   // now vs should, audit or enforce here (FR-GVA1)

const LISTS = ["kinds", "rels", "states", "projects", "layers", "expand"];
const MODES = [["auto", "Chosen for you"], ["area", "Area"], ["community", "Links (community)"], ["kind", "Kind"], ["time", "Time"],
  ["project", "Project"], ["group", "Named group"], ["persona", "Who decided"]];
const narrow = () => window.matchMedia("(max-width: 720px)").matches;

export function parseQuery(q) {
  const f = {};
  new URLSearchParams(q || "").forEach((v, k) => {
    if (LISTS.includes(k)) f[k] = v.split(",").filter(Boolean);
    else if (["window", "q", "focus", "hops", "issues", "limit", "audience", "cluster", "collapse"].includes(k)) f[k] = v;
  });
  return f;
}
export function toQuery(f) {
  const parts = [];
  LISTS.forEach((k) => { if (f[k] && f[k].length) parts.push(k + "=" + f[k].map(enc).join(",")); });
  [["window", "all"], ["q", ""], ["focus", ""], ["hops", "1"], ["limit", "300"], ["audience", "person"], ["cluster", "auto"], ["collapse", "auto"]].forEach(([k, d]) => {
    if (f[k] !== undefined && f[k] !== null && String(f[k]) !== d && String(f[k]) !== "") parts.push(k + "=" + enc(f[k]));
  });
  if (f.issues === true || f.issues === "1") parts.push("issues=1");
  return parts.join("&");
}
const routeBase = (pid) => (pid ? "#/p/" + enc(pid) + "/graph" : "#/graph");
function routeQuery() { const hs = location.hash || ""; const i = hs.indexOf("?"); return i < 0 ? "" : hs.slice(i + 1); }
const apiPath = (st) => (st.pid ? "/api/projects/" + enc(st.pid) + "/graph" : "/api/graph") + "?" + toQuery(st.f);
const kindLabel = (st) => (k) => ((st.model && st.model.kinds) || []).reduce((a, x) => (x.id === k ? x.label : a), k.replace("_", " "));

// -- loading and drawing ------------------------------------------------------------------------------------

async function load(st) {
  st.box.classList.add("gv-busy");
  const q = toQuery(st.f);
  if (st.box.isConnected && location.hash.split("?")[0] === routeBase(st.pid)) {
    history.replaceState(null, "", routeBase(st.pid) + (q ? "?" + q : ""));
  }
  try {
    st.model = await api("GET", apiPath(st));
    st.error = null;
  } catch (e) {
    if (e instanceof AuthError) throw e;
    st.model = null; st.error = e.message;
  }
  st.box.classList.remove("gv-busy");
  draw(st);
}
function setFilters(st, change) { st.f = Object.assign({}, st.f, change); st.selected = null; st.cluster = null; load(st).catch(() => {}); }
// A change only the map draws (bubbles): kept in the route, drawn again without reading the records.
function setView(st, change) {
  st.f = Object.assign({}, st.f, change);
  const q = toQuery(st.f);
  if (st.box.isConnected && location.hash.split("?")[0] === routeBase(st.pid)) history.replaceState(null, "", routeBase(st.pid) + (q ? "?" + q : ""));
  draw(st);
}
// Expand or collapse clusters in place (FR-GRV3 M-221): expand= lists the clusters open on a map of bubbles.
function bubbles(st) {
  const shut = () => new Set(st.model ? collapsedOf(st.model, { collapse: st.f.collapse, expand: st.f.expand }) : []);
  return {
    collapsed: (cid) => shut().has(cid),
    expand: (cid) => setView(st, { expand: [...new Set((st.f.expand || []).concat([cid]))] }),
    collapse: (cid) => {
      const open = (st.f.expand || []).filter((x) => x !== cid);
      if (collapsedOf(st.model, { collapse: st.f.collapse, expand: open }).includes(cid)) { setView(st, { expand: open }); return; }
      setView(st, { collapse: "all", expand: (st.model.clusters || []).map((c) => c.id).filter((x) => x !== cid && !shut().has(x)) });
    },
    all: (open) => setView(st, { collapse: open ? "none" : "all", expand: [] }),
  };
}

function summary(st) {
  const m = st.model;
  const c = m.counts || {};
  const focus = m.focus ? chip("info", "eye", "Focus: " + (m.nodes.find((n) => n.id === m.focus) || {}).short + " within " + st.f.hops + " link" + (String(st.f.hops) === "1" ? "" : "s"), { "data-control": "graph_focus" }) : null;
  const clear = m.focus ? button("Clear focus", { kind: "tiny quiet", icon: "x", onclick: () => setFilters(st, { focus: "", hops: "1" }) }) : null;
  return h("div", { class: "gv-sum" },
    h("p", { class: "muted small", "aria-live": "polite" }, c.nodes + " nodes · " + c.matching + " match · " + c.shown + " shown · " + c.edges + " links"
      + (m.scope === "factory" ? " · " + (m.projects || []).length + " projects" : "")),
    focus, clear, m.note ? chip("info", "filter", m.note) : null, m.focus_missing ? chip("warning", "alert", m.hidden && m.hidden.focus_hidden
      ? st.f.focus + " is a kind of record your words hide: the focus is left out" : "No node " + st.f.focus + " here: the focus is left out") : null,
    m.hidden ? h("p", { class: "small muted", "data-key": "gv-hidden" }, chip("info", "eye", "Hidden by your words"), " ",
      h("span", { "data-ud": "" }, m.hidden.note + (m.hidden.said.length ? " " + m.hidden.said.join(" ") : ""))) : null,
    m.vocabulary && m.vocabulary.mixed ? h("p", { class: "small muted", "data-key": "gv-mixed" }, chip("neutral", "layers", "Several readings"), " ",
      h("span", { "data-ud": "" }, m.vocabulary.mixed.note)) : null,
    (m.issues || []).map((i) => h("button", { type: "button", class: "chip " + i.severity + " gv-iss", "aria-label": i.count + ": " + i.text + " Show only issues",
      onclick: () => setFilters(st, { issues: true }) }, icon(i.severity === "critical" ? "x-circle" : "alert"), h("span", null, i.count + " · " + i.text))));
}

function linksOf(st, n) {
  const byId = new Map(st.model.nodes.map((x) => [x.id, x]));
  return st.model.edges.filter((e) => e.from === n.id || e.to === n.id).map((e) => {
    const other = byId.get(e.from === n.id ? e.to : e.from);
    const rel = e.rel.replace(/_/g, " ");
    return h("li", null, e.from === n.id ? h("span", { class: "muted" }, rel + " ") : null,
      h("button", { type: "button", class: "linkish", onclick: () => select(st, other.id) }, other.short),
      e.to === n.id ? h("span", { class: "muted" }, " " + rel + " this") : null, e.proposed ? h("span", { class: "muted" }, " (a model's proposal)") : null);
  });
}

function focusRef(st, n) {
  const plain = n.kind === "requirement" && n.state === "open" ? n.detail.rid : n.kind === "criterion" ? n.detail.plain : n.node;
  return st.pid ? plain : n.pid + "/" + plain;
}

function details(st, n) {
  const hops = h("select", { class: "w-select", "aria-label": "Links away", "data-control": "graph_focus" },
    [1, 2, 3, 4].map((k) => h("option", { value: String(k), selected: String(k) === String(st.f.hops || 1) || null }, k + (k === 1 ? " link" : " links"))));
  const ask = button("Ask Rihma", { kind: "small quiet", icon: "message-square", onclick: async () => {
    const { openAssistant, send } = await import("./assistant.js");
    openAssistant();
    send("Explain " + (n.kind === "requirement" ? n.detail.rid : n.short) + " in the knowledge graph");
  } });
  return h("aside", { class: "gv-details card", "aria-labelledby": "gv-d-h" },
    h("header", { class: "card-head" }, h("span", { class: "gv-sw fam-" + n.family + " " + shapeOf(n.family), "aria-hidden": "true" }),
      h("h3", { class: "card-t", id: "gv-d-h", tabindex: "-1" }, n.short),
      h("span", { class: "card-tools" }, h("button", { type: "button", class: "icon-btn tiny", "aria-label": "Close the details", onclick: () => select(st, null) }, icon("x")))),
    h("p", { class: "gv-d-kind" }, kindLabel(st)(n.kind), " ", stateChip(n.state), n.issues.length ? sevChip(severity(n)) : null),
    n.issues.map((i) => h("p", { class: "gv-d-iss " + severity(n) }, icon("alert"), ((st.model.issue_kinds || []).find((x) => x.id === i) || {}).text || i)),
    h("p", { class: "gv-d-label" }, n.label),
    h("dl", { class: "kv" }, n.project && st.model.scope === "factory" ? h("div", null, h("dt", null, "Project"), h("dd", null, n.project)) : null,
      h("div", null, h("dt", null, "When"), h("dd", null, n.at ? n.at.replace("T", " ").replace("Z", " UTC") : "no time of its own")),
      h("div", null, h("dt", null, "Record"), h("dd", { class: "mono" }, n.record || "—"))),
    h("h4", { class: "gv-d-sub" }, "Links shown here"), h("ul", { class: "plain gv-links" }, linksOf(st, n)),
    nodeDepth(st, n, { select: (id) => (st.model.nodes.some((x) => x.id === id) ? select(st, id) : setFilters(st, { focus: id.includes("/") && st.pid ? id : id, hops: "1" })),
      openCluster: (mode, cid) => { st.pendingExpand = [cid]; setFilters(st, { cluster: mode }); } }),
    st.pins && st.pins[n.id] ? h("p", { class: "small muted" }, icon("flag"), " Pinned where you dropped it. ",
      button("Unpin", { kind: "tiny quiet", "data-control": "graph_node_pin", onclick: () => { delete st.pins[n.id]; draw(st); } })) : null,
    h("div", { class: "btns" }, n.href ? h("a", { class: "btn small", href: n.href }, icon("arrow-right"), h("span", { class: "lbl" }, "Open the record")) : null,
      button("Focus here", { kind: "small", icon: "eye", "data-control": "graph_focus", onclick: () => setFilters(st, { focus: focusRef(st, n), hops: hops.value }) }),
      hops, ask));
}

function select(st, id) {
  st.selected = id;
  st.cluster = null;
  if (st.drawing) st.drawing.select(id);
  const n = id ? st.model.nodes.find((x) => x.id === id) : null;
  fill(st.side, n ? details(st, n) : null);
  st.box.classList.toggle("gv-has-details", !!n);
  if (n && st.mode === "table") { const t = st.side.querySelector("#gv-d-h"); if (t) t.focus(); }
}

function fixTitle(st) {
  return (id) => {
    const g = (st.model.gaps || []).find((x) => x.id === id);
    if (g) return g.title;
    const d = (st.model.depth || []).flatMap((x) => x.fixes).find((x) => x.id === id);
    return d ? d.title : "Fix it";
  };
}

function openCluster(st, cid) {
  const c = (st.model.clusters || []).find((x) => x.id === cid);
  if (!c) return;
  st.selected = null;
  st.cluster = cid;
  if (st.drawing && st.drawing.select) st.drawing.select(null);
  if (st.drawing && st.drawing.highlight) st.drawing.highlight(cid);
  fill(st.side, clusterPanel(st, c, { close: () => { st.cluster = null; fill(st.side); st.box.classList.remove("gv-has-details"); },
    select: (id) => select(st, id), focusCluster: (x) => st.drawing && st.drawing.focusCluster && st.drawing.focusCluster(x), fixTitle: fixTitle(st),
    bubbles: st.mode === "graph" ? bubbles(st) : null }));
  st.box.classList.add("gv-has-details");
  st.box.querySelectorAll(".gc-strip tr[data-cluster]").forEach((tr) => tr.classList.toggle("on", tr.dataset.cluster === cid));
  const t = st.side.querySelector("#gv-c-h"); if (t) t.focus({ preventScroll: true });
}

// What is missing in words, each with the fix Rihma proposes: never a blank map without saying why.
function missing(st) {
  const gaps = st.model.gaps || [];
  if (!gaps.length) return null;
  return h("div", { class: "gv-missing card", role: "note", "data-key": "gv-missing" }, h("p", null, icon("plus"), h("b", null, " What is missing here")),
    h("ul", { class: "plain" }, gaps.map((g) => h("li", null, h("span", null, g.said.charAt(0).toUpperCase() + g.said.slice(1) + ". "),
      g.op ? button(g.title, { kind: "tiny primary", icon: "sparkles", "data-control": "graph_fix", onclick: () => confirmFix(st, [g.id], st.pid ? [st.pid] : null, g.title) }) : null))));
}

function nodeTable(st) {
  const kl = kindLabel(st);
  return h("div", { class: "tbl gv-tbl" }, h("table", null, h("caption", null, "Nodes (" + st.model.nodes.length + ")"),
    h("thead", null, h("tr", null, ["Node", "Kind", "State", "Label", "Issues", "Record"].map((t) => h("th", { scope: "col" }, t)))),
    h("tbody", null, st.model.nodes.map((n) => h("tr", { "data-id": n.id, class: n.id === st.selected ? "on" : null },
      h("th", { scope: "row" }, h("button", { type: "button", class: "linkish", "aria-label": "Details of " + n.short, onclick: () => select(st, n.id) }, n.short),
        st.model.scope === "factory" ? h("div", { class: "muted small" }, n.project) : null),
      h("td", null, h("span", { class: "gv-sw fam-" + n.family + " " + shapeOf(n.family), "aria-hidden": "true" }), " " + kl(n.kind)),
      h("td", null, stateChip(n.state)), h("td", { class: "gv-lbl" }, n.label),
      h("td", null, n.issues.length ? sevChip(severity(n), n.issues.join(", ")) : h("span", { class: "muted" }, "none")),
      h("td", null, n.href ? h("a", { href: n.href, "aria-label": "Open the record of " + n.short }, "Open") : h("span", { class: "muted" }, "—")))))));
}
function edgeTable(st) {
  const byId = new Map(st.model.nodes.map((x) => [x.id, x.short]));
  return h("div", { class: "tbl gv-tbl" }, h("table", null, h("caption", null, "Relations (" + st.model.edges.length + ")"),
    h("thead", null, h("tr", null, ["From", "Relation", "To", "Known by"].map((t) => h("th", { scope: "col" }, t)))),
    h("tbody", null, st.model.edges.map((e) => h("tr", null, h("th", { scope: "row" }, byId.get(e.from)), h("td", null, e.rel.replace(/_/g, " ")),
      h("td", null, byId.get(e.to)), h("td", { class: "muted" }, e.proposed ? "a model's proposal" : e.origin.replace(/_/g, " ") + (e.ended ? ", ended" : "")))))));
}

function draw(st) {
  const m = st.model;
  st.drawing = null;
  if (!m) { fill(st.main, empty("alert", "The graph could not be read: " + (st.error || "no answer"))); fill(st.top); return; }
  if (m.outcome !== "answered") {
    fill(st.top); fill(st.main, h("div", { class: "nm-box" }, icon("dashed"), h("div", null, h("b", null, "Not measured now"),
      m.causes.map((c) => h("p", null, c)), h("p", null, "The graph is rebuilt from the records on every read; it is never shown wrong."))));
    return;
  }
  fill(st.top, summary(st));
  const a = document.activeElement;     // a filter that was used keeps the focus when the panel is drawn again
  const where = a && a.dataset && a.dataset.key ? [st.sheetBody, st.panel].find((p) => p && p.contains(a)) : null;
  if (st.sheetBody) fill(st.sheetBody, graphPanel(st, setFilters));
  fill(st.panel, graphPanel(st, setFilters));
  if (where) { const again = where.querySelector('[data-key="' + CSS.escape(a.dataset.key) + '"]'); if (again) again.focus(); }
  const search = st.bar.querySelector(".gv-search");
  if (search && document.activeElement !== search) search.value = st.f.q || "";
  const group = st.bar.querySelector(".gv-group");
  if (group) group.value = st.f.cluster || "auto";
  const body = !m.nodes.length ? empty("filter", "Nothing matches these filters.", button("Reset filters", { kind: "small", onclick: () => setFilters(st, resetF(st)) }))
    : st.mode === "table" ? h("div", { class: "gv-tables" }, nodeTable(st), edgeTable(st))
      : st.mode === "trace" ? (st.drawing = drawGraph(m, { kindLabel: kindLabel(st), onSelect: (id) => select(st, id), selected: st.selected })).el
        : mapOf(st, m);
  const compare = { onCluster: (cid) => { if (st.drawing && st.drawing.focusCluster) st.drawing.focusCluster(cid); openCluster(st, cid); },
    onFix: (ids, pids, title) => confirmFix(st, ids, pids, title), fixTitle: fixTitle(st) };
  fill(st.main, missing(st), body, st.mode === "graph" ? bubbleNote(st) : null, m.more ? h("p", { class: "viz-note gv-more" }, icon("info"), m.more.note) : null,
    (m.unmeasured || []).map((u) => h("p", { class: "viz-note" }, icon("dashed"), u.project + " is not measured now: " + u.causes.join("; "))),
    st.mode !== "table" && m.nodes.length ? legend(m, st.mode) : null,
    m.scope === "factory" ? depthTable(m, compare) : null, coverageStrip(m, compare));
  const keepCluster = st.cluster;
  select(st, st.selected && m.nodes.some((n) => n.id === st.selected) ? st.selected : null);
  if (keepCluster && !st.selected) openCluster(st, keepCluster);
  if (st.pendingExpand) reopen(st);
  st.box.dataset.scope = m.scope;                 // drawn: what the page and its tests wait for
  st.box.dataset.drawn = String(Number(st.box.dataset.drawn || 0) + 1);
}
// The map, its clusters as bubbles when it is big (or collapsed), its pinned nodes kept in place.
function mapOf(st, m) {
  const shown = collapseModel(m, { collapse: st.f.collapse || "auto", expand: st.f.expand || [] });
  st.drawing = drawMap(shown, { kindLabel: kindLabel(st), onSelect: (id) => select(st, id), onCluster: (cid) => openCluster(st, cid), selected: st.selected,
    onExpand: (cid) => bubbles(st).expand(cid), pins: st.pins, onPin: (pins) => { st.pins = Object.assign({}, st.pins, pins); } });
  return st.drawing.el;
}
function bubbleNote(st) {
  const shut = st.model && st.model.nodes.length ? collapsedOf(st.model, { collapse: st.f.collapse, expand: st.f.expand }) : [];
  if (!shut.length) return null;
  return h("p", { class: "viz-note gv-bub-note", "data-key": "gv-bubbles" }, icon("layers"),
    h("span", null, shut.length + " cluster" + (shut.length === 1 ? " is" : "s are") + " drawn as bubbles" + ((st.f.collapse || "auto") === "auto" ? " (the map holds more than 250 nodes)" : "")
      + ": press E on one, or Expand in its panel, to open it in place. "),
    button("Expand all", { kind: "tiny quiet", "data-control": "graph_expand", onclick: () => bubbles(st).all(true) }));
}
// A saved view's (or a route's) cluster opened again once the map is drawn; one that is gone is said.
function reopen(st) {
  const ids = st.pendingExpand;
  st.pendingExpand = null;
  const gone = ids.filter((id) => !(st.model.clusters || []).some((c) => c.id === id));
  ids.filter((id) => !gone.includes(id)).forEach((id) => openCluster(st, id));
  if (gone.length) say("The saved cluster " + gone.join(", ") + " is not in this view any more: the records moved, or the filters leave it out.", "warning");
}
// Back to no filters (across projects, the projects chosen stay): the filters are replaced, not merged.
function resetF(st) { st.f = Object.assign({ hops: "1" }, st.pid ? {} : { projects: st.f.projects || [] }); return {}; }

// -- saved views, the default mode, pinning -------------------------------------------------------------------

async function savePrefs(st, change, done) {
  if (!needPerson()) return;
  try {
    const out = await api("PUT", "/api/graph/prefs", Object.assign({ scope: st.pid || "*" }, change, signed()));
    st.prefs = out.prefs;
    say(done, "good");
  } catch (e) { if (!(e instanceof AuthError)) say("It was not saved: " + e.message, "warning"); }
}
function saveAs(st) {
  const name = h("input", { type: "text", maxlength: "60", "aria-label": "Name of the view", placeholder: "Only open requirements and their tests" });
  const go = button("Save view", { kind: "primary", icon: "check", onclick: async () => {
    const n = name.value.trim();
    if (!n) { name.focus(); return; }
    const presets = (st.prefs.presets || []).filter((p) => p.name !== n).concat([viewNow(st, n)]);
    closeModal();
    await savePrefs(st, { presets }, "Saved “" + n + "” for you.");
  } });
  openModal("Save this graph view", h("div", { class: "gv-save" }, h("label", null, h("span", null, "Name"), name),
    h("p", { class: "muted small" }, "It keeps these filters: " + (toQuery(st.f) || "everything") + (st.cluster ? ", the cluster open" : "")
      + (Object.keys(st.pins || {}).length ? ", " + Object.keys(st.pins).length + " pinned nodes" : "") + ". Saved for you only."), h("div", { class: "btns" }, go)), { icon: "filter" });
}
// What a saved view keeps (FR-GRV3 M-229): the filters, the cluster open, the nodes pinned in place.
function viewNow(st, name) {
  const out = { name, query: toQuery(st.f) };
  if (st.cluster) out.expand = [st.cluster];
  const pins = st.pins || {};             // kept as they are dropped (drawMap's onPin), whichever way the slice is shown
  if (Object.keys(pins).length) out.pins = Object.fromEntries(Object.entries(pins).slice(0, 200));
  return out;
}
const sameView = (a, b) => a.query === b.query && JSON.stringify(a.expand || []) === JSON.stringify(b.expand || [])
  && JSON.stringify(Object.entries(a.pins || {}).sort()) === JSON.stringify(Object.entries(b.pins || {}).sort());
function openView(st, p) {
  st.pendingExpand = (p.expand || []).slice();
  st.pins = Object.assign({}, p.pins || {});
  setFilters(st, Object.assign({ hops: "1" }, parseQuery(p.query)));
}
function presetsMenu(st, anchor) {
  const now = viewNow(st, "");
  const presets = st.prefs.presets || [];
  const mine = presets.find((p) => sameView(p, now));
  const pinned = Object.keys(st.pins || {}).length;
  openMenu(anchor, [{ group: "Saved views" }].concat(presets.length ? presets.map((p) => ({ label: p.name, icon: "filter", checked: p === mine,
    onclick: () => openView(st, p) })) : [{ label: "None saved yet", disabled: true, onclick: () => {} }],
  [{ sep: true }, { label: "Save this view…", icon: "plus", onclick: () => saveAs(st) }],
  pinned ? [{ label: "Unpin all (" + pinned + ")", icon: "x", onclick: () => { st.pins = {}; draw(st); say("Every node settles again.", "good"); } }] : [],
  mine ? [{ label: "Open “" + mine.name + "” by default", icon: "check", onclick: () => savePrefs(st, { default_preset: mine.name }, "“" + mine.name + "” opens first from now on.") },
    { label: "Delete “" + mine.name + "”", icon: "x", onclick: () => savePrefs(st, { presets: presets.filter((p) => p !== mine), default_preset: st.prefs.default_preset === mine.name ? null : st.prefs.default_preset }, "Deleted.") }] : [],
  [{ sep: true }, { group: "Opens as" }], [["auto", "Table on a phone, graph elsewhere"], ["graph", "Graph"], ["table", "Table"]].map(([v, l]) => ({ label: l, checked: (st.prefs.mode || "auto") === v,
    onclick: () => savePrefs(st, { mode: v }, "The graph opens as " + l.toLowerCase() + " from now on.") })),
  [{ sep: true }, { label: "Reset to default", icon: "undo", onclick: async () => { await savePrefs(st, { reset: true }, "Back to the default view."); st.mode = narrow() ? "table" : "graph"; setFilters(st, resetF(st)); bar(st); } }]), "Saved graph views");
}
async function pin(st) {
  if (!needPerson()) return;
  const { loadLayout, saveLayout } = await import("./dashboard.js");
  try {
    const layout = JSON.parse(JSON.stringify(await loadLayout()));
    if ((layout.widgets || []).length >= 24) { say("A layout holds at most 24 widgets: remove one on Home first.", "warning"); return; }
    const mine = (st.prefs.presets || []).find((p) => p.query === toQuery(st.f));
    layout.widgets.push({ id: "graph-" + Math.random().toString(36).slice(2, 8), type: "graph", size: "M", view: "chart",
      filter: { project: st.pid || "", query: toQuery(st.f).slice(0, 280), name: mine ? mine.name.slice(0, 60) : "" } });
    await saveLayout(layout, { quiet: true });
    say("This slice of the graph is pinned to your Home layout for this lens.", "good");
  } catch (e) { if (!(e instanceof AuthError)) say("It could not be pinned: " + e.message, "warning"); }
}

function bar(st) {
  const search = h("input", { type: "search", class: "gv-search", value: st.f.q || "", placeholder: "Find in the graph", "aria-label": "Find words in the graph" });
  let t = null;
  search.addEventListener("input", () => { clearTimeout(t); t = setTimeout(() => setFilters(st, { q: search.value.trim() }), 350); });
  const filtersBtn = button("Filters", { kind: "small", icon: "filter", cls: "gv-sheet-btn", "data-control": "graph_filters", onclick: () => {
    st.sheetBody = h("div", { class: "gv-sheet" }, graphPanel(st, setFilters));
    openModal("Graph filters", st.sheetBody, { icon: "filter", onClose: () => { st.sheetBody = null; } });
  } });
  const presets = button("Saved views", { kind: "small", icon: "layers", "data-control": "graph_presets" });
  presets.setAttribute("aria-haspopup", "menu");
  presets.addEventListener("click", () => presetsMenu(st, presets));
  const group = h("select", { class: "w-select gv-group", "aria-label": "Group the map by", "data-control": "graph_cluster", "data-key": "gvc" },
    MODES.map(([v, l]) => h("option", { value: v, selected: (st.f.cluster || "auto") === v || null }, l)));
  group.addEventListener("change", () => setFilters(st, { cluster: group.value }));
  fill(st.bar, h("span", { class: "gv-mode", "data-control": "graph_mode" }, segmented("gv-mode", [["graph", "Map", "graph"], ["trace", "Trace", "layers"], ["table", "Table", "table"]],
    st.mode, (v) => { st.mode = v; draw(st); }, { label: "Show as a map, a trace or a table" })),
  h("label", { class: "gv-groupby" }, h("span", { class: "small muted" }, "Group by"), group), search, filtersBtn, presets,
  button("Pin to Home", { kind: "small quiet", icon: "plus", "data-control": "graph_pin", aria: "Pin this slice of the graph to Home", onclick: () => pin(st) }));
}

async function mount(box, pid) {
  let prefs = { mode: "auto", presets: [], default_preset: null };
  try {
    prefs = (await api("GET", "/api/graph/prefs?scope=" + enc(pid || "*") + "&person=" + enc((S.person || "").trim()))).prefs;
  } catch (e) { if (e instanceof AuthError) throw e; }
  const q = routeQuery();
  const preset = (prefs.presets || []).find((p) => p.name === prefs.default_preset);
  const st = { pid, box, prefs, f: Object.assign({ hops: "1" }, parseQuery(q || (preset ? preset.query : ""))), selected: null,
    mode: ["graph", "trace", "table"].includes(prefs.mode) ? prefs.mode : (narrow() ? "table" : "graph"), pins: {} };
  if (!q && preset) { st.pins = Object.assign({}, preset.pins || {}); st.pendingExpand = (preset.expand || []).slice(); }
  else if ((st.f.expand || []).length) st.pendingExpand = st.f.expand.slice(-1);   // Take me there to a cluster opens its panel
  st.reload = (change) => setFilters(st, change || {});
  st.bar = h("div", { class: "gv-bar" }); st.top = h("div"); st.panel = h("aside", { class: "gv-panel card", "aria-label": "Graph filters", "data-control": "graph_filters" });
  st.main = h("div", { class: "gv-main" }); st.side = h("div", { class: "gv-side" });
  fill(box, st.bar, st.top, h("div", { class: "gv-body" }, st.panel, st.main, st.side));
  bar(st);
  await load(st);
  return st;
}

export async function renderGraphPage(seq) {
  const main = document.querySelector("#main");
  if (!S.projects) { try { S.projects = await api("GET", "/api/projects"); } catch (e) { if (e instanceof AuthError) throw e; } }
  if (seq !== S.seq) return;
  document.title = "Knowledge graph · Rihmasto";
  const box = h("div", { class: "gv", id: "graph" });
  fill(main, pageHead("Knowledge graph", "Every project's knowledge as a map: what each holds, how it clusters, how deep it goes, and what is missing, with the fix.",
    { icon: "graph", info: "Rebuilt from the records on every read; nothing here writes a record. Filters live in the address, so a view can be shared or saved." }), box);
  await mount(box, null);
}

// A project's Knowledge graph tab.
export function graphView(pid) {
  const box = h("div", { class: "gv", id: "graph" }, h("p", { class: "muted" }, "Reading the records…"));
  mount(box, pid).catch(() => {});
  return pid ? h("div", { style: { display: "contents" } }, box, governPanel(pid, "graph")) : box;   // FR-GVA1
}
