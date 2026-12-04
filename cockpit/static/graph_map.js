/* The Knowledge graph as an organic map (FR-GRV2, FB-0019): the records settle into clusters (graph_layout.js),
   each cluster in a soft hull with its name, its size and how much of it is tested, and the map can be explored.

   The method (the dataviz skill): a node's colour and shape carry its family (asked: circle, decided: square,
   built: diamond, where it lives: triangle), the same as the trace and the table, so identity is never colour alone;
   a cluster's colour is its hull, a low-opacity tint from the categorical slots in size order (the seven largest;
   the rest share the neutral), with its name written on it. Issues wear the status colours as a ring. A dashed,
   unfilled node is a placeholder for what is missing ("Missing: ..."), never a record. Links inside a cluster are
   thin; links between clusters are bundled into one path per pair of clusters, its width by how many.

   Explore: drag to pan; Ctrl and the wheel, or the buttons, zoom, and labels follow the zoom (far: cluster names;
   middle: the busiest nodes and the selection; near: every label). Click a node: it and its neighbours stay, the
   rest fades (focus and context), and its details open. Click a cluster's name: its panel opens. The keyboard: one
   tab stop; the arrows move to the nearest node that way; [ and ] go to the previous and next cluster; Enter opens;
   Escape clears. Shift and drag draws a rectangle that selects the nodes in it, Shift and click or Space toggles one,
   and the selection bar formalizes them as a cluster (graph_lasso.js, FR-GRV2-AC-9). Positions are attributes,
   never styles (the CSP).

   FR-GRV3: a collapsed cluster is one bubble (graph_bubbles.js): a click or Enter opens its panel, E or a double click
   expands it in place (o.onExpand). Dragging a node puts it where it is dropped and pins it there (a pin glyph);
   pins() gives the pinned places, setPins(obj) puts nodes back where a saved view kept them, and o.pins passes them
   to the layout so the rest settles around them (o.onPin tells the page). */

import { h, svg, icon, attachTip } from "./core.js";
import { tipBox } from "./charts.js";
import { clusterLayout } from "./graph_layout.js";
import { severity } from "./graph_draw.js";
import { bubbleMark, bubbleWords } from "./graph_bubbles.js";
import { lassoOn } from "./graph_lasso.js";   // Shift and drag selects nodes, formalized as a cluster (FR-GRV2-AC-9)

let uid = 0;
const SHAPE = { asked: "circle", decided: "square", built: "diamond", where: "triangle", gap: "circle" };
export const mapShape = (family) => SHAPE[family] || "circle";

function mark(n) {
  if (n.family === "bubble") return bubbleMark(n);
  if (n.family === "gap") return svg("circle", { class: "gv-ghost-mark", r: 9 });
  const s = mapShape(n.family);
  if (s === "square") return svg("rect", { class: "gv-mark", x: -7, y: -7, width: 14, height: 14, rx: 3 });
  if (s === "diamond") return svg("polygon", { class: "gv-mark", points: "0,-9 9,0 0,9 -9,0" });
  if (s === "triangle") return svg("polygon", { class: "gv-mark", points: "0,-9 9,7 -9,7" });
  return svg("circle", { class: "gv-mark", r: 8 });
}
const pinGlyph = () => svg("path", { class: "gv-pin", d: "M6 -14 l5 5 l-3 1 l-3 4 l-2 -2 l4 -3 z" });
function clip(text, n) { const s = String(text || ""); return s.length > n ? s.slice(0, n - 1) + "…" : s; }

/* model: the read model (nodes with .cluster, clusters[]); o: {kindLabel, onSelect(id), onCluster(clusterId), selected,
   onExpand(clusterId), pins: {id: [x, y]}, onPin(pins)}. Returns {el, select, fit, focusCluster, highlight, pins, setPins}. */
export function drawMap(model, o) {
  const id = "gm" + (++uid);
  const nodes = model.nodes || [];
  const edges = model.edges || [];
  const info = new Map((model.clusters || []).map((c) => [c.id, c]));
  const L = clusterLayout(nodes, edges, model.clusters || [], o.pins);
  const byId = new Map(nodes.map((n) => [n.id, n]));
  const scoped = model.scope === "factory";
  const degree = new Map();
  edges.forEach((e) => { degree.set(e.from, (degree.get(e.from) || 0) + 1); degree.set(e.to, (degree.get(e.to) || 0) + 1); });
  const busy = new Set([...degree.entries()].sort((a, b) => b[1] - a[1]).slice(0, Math.max(5, Math.ceil(nodes.length / 10))).map((x) => x[0]));

  const vp = svg("g", { class: "gv-vp" });
  const root = svg("svg", { class: "gv-svg gv-map z-mid", role: "group", "aria-roledescription": "map", id,
    "aria-label": "Knowledge map: " + nodes.length + " nodes in " + L.hulls.size + " clusters. Arrow keys move between nodes, [ and ] between clusters, Enter shows details." }, vp);

  // hulls, behind everything, each with its name as a button
  const hullEls = new Map();
  const hullLayer = svg("g", { class: "gv-hulls" });
  const labelLayer = svg("g", { class: "gv-hlabels" });
  L.hulls.forEach((hl, cid) => {
    const c = info.get(cid) || { label: cid, size: hl.size, slot: 0, tested: 0, testable: 0 };
    const p = svg("path", { class: "gv-hull c-" + (c.slot || 0), d: hl.path, "data-cluster": cid });
    hullLayer.append(p);
    const tested = c.testable ? " · " + c.tested + "/" + c.testable + " tested" : "";
    const text = clip(c.label, 34) + " · " + c.size + tested;
    const g = svg("g", { class: "gv-hl", role: "button", tabindex: "-1", "data-cluster": cid,
      "aria-label": "Cluster " + c.label + ": " + c.size + " records" + tested + ". Open its panel", transform: "translate(" + hl.cx + " " + (hl.cy - hl.r - 6) + ")" },
    svg("rect", { class: "gv-hl-bg", x: -(text.length * 3.4) - 8, y: -13, width: text.length * 6.8 + 16, height: 20, rx: 10 }),
    svg("text", { class: "gv-hl-t", "text-anchor": "middle", y: 1 }, text));
    g.addEventListener("click", (e) => { e.stopPropagation(); if (o.onCluster) o.onCluster(cid); });
    g.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); if (o.onCluster) o.onCluster(cid); } });
    labelLayer.append(g);
    hullEls.set(cid, { path: p, label: g });
  });

  // links: inside a cluster one thin path each; between clusters one bundle per pair
  const inner = []; const bundles = new Map();
  edges.forEach((e) => {
    const a = L.pos.get(e.from); const b = L.pos.get(e.to);
    if (!a || !b) return;
    if (a.c === b.c) inner.push(e);
    else { const k = [a.c, b.c].sort().join("|"); if (!bundles.has(k)) bundles.set(k, []); bundles.get(k).push(e); }
  });
  const edgeEls = inner.map((e) => {
    const a = L.pos.get(e.from); const b = L.pos.get(e.to);
    return svg("path", { class: "gv-e" + (e.proposed ? " proposed" : "") + (e.origin === "convention" ? " conv" : "") + (e.ended ? " ended" : ""),
      d: "M" + a.x.toFixed(1) + " " + a.y.toFixed(1) + " L" + b.x.toFixed(1) + " " + b.y.toFixed(1), "data-from": e.from, "data-to": e.to });
  });
  const bundleEls = [...bundles.entries()].map(([k, list]) => {
    const [ca, cb] = k.split("|"); const A = L.hulls.get(ca); const B = L.hulls.get(cb);
    const mx = (A.cx + B.cx) / 2; const my = (A.cy + B.cy) / 2 - Math.hypot(A.cx - B.cx, A.cy - B.cy) * 0.12;
    const w = Math.min(6, 1 + Math.floor(Math.log2(list.length + 1)));
    const p = svg("path", { class: "gv-bundle w" + w, d: "M" + A.cx.toFixed(1) + " " + A.cy.toFixed(1) + " Q" + mx.toFixed(1) + " " + my.toFixed(1) + " " + B.cx.toFixed(1) + " " + B.cy.toFixed(1),
      "data-a": ca, "data-b": cb });
    const rels = {};
    list.forEach((e) => { rels[e.rel] = (rels[e.rel] || 0) + 1; });
    attachTip(p, () => tipBox(list.length + " links between " + clip((info.get(ca) || {}).label || ca, 24) + " and " + clip((info.get(cb) || {}).label || cb, 24),
      Object.entries(rels).map(([r, n]) => ({ value: String(n), label: r.replace(/_/g, " ") }))));
    return p;
  });

  const nodeEls = new Map();
  const pins = {};
  Object.entries(o.pins || {}).forEach(([k, v]) => { if (byId.has(k) && L.pos.get(k)) pins[k] = v; });
  nodes.forEach((n) => {
    const p = L.pos.get(n.id);
    const sev = severity(n);
    const ghost = n.family === "gap";
    const bubble = n.family === "bubble";
    const words = bubble ? bubbleWords(n) : [n.short, ghost ? "placeholder: " + n.label : o.kindLabel(n.kind), n.state || "", scoped ? n.project : "",
      sev ? (sev === "critical" ? "contradiction" : "needs a look") + ": " + n.issues.join(", ") : "", pins[n.id] ? "pinned in place" : ""].filter(Boolean).join(", ");
    const label = scoped ? clip(n.short, 16) + " · " + clip(n.project, 14) : clip(n.short, 24);
    const g = svg("g", { class: "gv-n fam-" + n.family + (sev ? " iss-" + sev : "") + (ghost ? " gv-ghost" : "") + (busy.has(n.id) ? " busy" : "")
      + (bubble ? " gv-bub" : "") + (pins[n.id] ? " gv-pinned" : ""),
    transform: "translate(" + p.x.toFixed(1) + " " + p.y.toFixed(1) + ")", role: "button", tabindex: "-1", "aria-label": words,
    "data-id": n.id, "data-kind": n.kind, "data-cluster": n.cluster || "" },
    svg("title", null, words),
    sev ? svg("circle", { class: "gv-ring " + sev, r: 12 }) : null, svg("circle", { class: "gv-hit", r: bubble ? n.r + 4 : 12 }), mark(n),
    bubble ? null : svg("text", { class: "gv-t", x: 12, y: 4 }, label), pins[n.id] ? pinGlyph() : null);
    attachTip(g, () => tipBox(n.short, (bubble ? [{ value: n.size + " records", label: n.testable ? n.tested + " of " + n.testable + " tested" : "nothing to test" }]
      : [{ value: ghost ? "Missing" : o.kindLabel(n.kind), label: n.state || "" }])
      .concat(sev ? [{ icon: "alert", value: sev === "critical" ? "Contradiction" : "Needs a look", label: n.issues.join(", ") }] : []), bubble ? "Press E to expand" : clip(n.label, 160)));
    g.addEventListener("click", (e) => {
      e.stopPropagation();
      if (dragged) { dragged = false; return; }               // a drag that pinned a node is not a click
      if (e.shiftKey) return;                                 // Shift and click toggles it in the selection (lasso)
      if (bubble) { if (o.onCluster) o.onCluster(n.cluster); } else select(n.id, true);
    });
    if (bubble) g.addEventListener("dblclick", (e) => { e.stopPropagation(); if (o.onExpand) o.onExpand(n.cluster); });
    else g.addEventListener("pointerdown", (e) => grab(e, n.id, g));
    nodeEls.set(n.id, g);
  });
  vp.append(hullLayer, svg("g", { class: "gv-bundles" }, bundleEls), svg("g", { class: "gv-edges" }, edgeEls), labelLayer,
    svg("g", { class: "gv-nodes" }, [...nodeEls.values()]));     // a node is never covered by a cluster's name

  // -- pan and zoom: a transform attribute; labels follow the zoom through a class on the root -------------
  const view = { k: 1, x: 0, y: 0 };
  const apply = () => {
    vp.setAttribute("transform", "translate(" + view.x.toFixed(1) + " " + view.y.toFixed(1) + ") scale(" + view.k.toFixed(3) + ")");
    root.classList.toggle("z-far", view.k < 0.6); root.classList.toggle("z-mid", view.k >= 0.6 && view.k < 1.2); root.classList.toggle("z-near", view.k >= 1.2);
  };
  const size = () => { const r = root.getBoundingClientRect(); return { w: r.width || 800, h: r.height || 520 }; };
  let touched = false;           // once a person pans or zooms, a resize no longer refits the map
  function zoom(f, cx, cy) {
    touched = true;
    const s = size();
    const px = cx === undefined ? s.w / 2 : cx; const py = cy === undefined ? s.h / 2 : cy;
    const k = Math.max(0.12, Math.min(3, view.k * f));
    view.x = px - (px - view.x) * (k / view.k); view.y = py - (py - view.y) * (k / view.k); view.k = k;
    apply();
  }
  function fitBox(x0, y0, w, hgt, most) {
    const s = size();
    const k = Math.max(0.12, Math.min(most || 1.4, (s.w - 30) / w, (s.h - 30) / hgt));
    view.k = k; view.x = (s.w - w * k) / 2 - x0 * k; view.y = (s.h - hgt * k) / 2 - y0 * k;
    apply();
  }
  function fit() { fitBox(0, 0, L.width, L.height, 1.3); }
  function focusCluster(cid) {
    const hl = L.hulls.get(cid);
    if (!hl) return;
    touched = true;
    fitBox(hl.cx - hl.r - 20, hl.cy - hl.r - 40, 2 * hl.r + 40, 2 * hl.r + 60, 2);
    highlight(cid);
  }
  function highlight(cid) {
    hullEls.forEach((x, k) => { x.path.classList.toggle("on", k === cid); x.label.classList.toggle("on", k === cid); });
  }
  function reveal(nid) {
    const p = L.pos.get(nid); const s = size();
    const sx = view.x + p.x * view.k; const sy = view.y + p.y * view.k;
    if (sx < 30 || sx > s.w - 120 || sy < 20 || sy > s.h - 20) { view.x = s.w / 2 - p.x * view.k; view.y = s.h / 2 - p.y * view.k; apply(); }
  }
  const lasso = lassoOn({ root, vp, view, pos: L.pos, nodeEls, model });
  let drag = null;
  root.addEventListener("pointerdown", (e) => {
    if (e.shiftKey && e.button === 0 && !e.target.closest(".gv-hl")) { const t = e.target.closest(".gv-n"); lasso.start(e, t ? t.dataset.id : null); return; }
    if (e.target.closest(".gv-n") || e.target.closest(".gv-hl")) return;
    drag = { x: e.clientX, y: e.clientY, vx: view.x, vy: view.y, moved: false };
    root.setPointerCapture(e.pointerId);
    root.classList.add("dragging");
  });
  root.addEventListener("pointermove", (e) => {
    if (!drag) return;
    if (Math.abs(e.clientX - drag.x) + Math.abs(e.clientY - drag.y) > 3) drag.moved = true;
    view.x = drag.vx + e.clientX - drag.x; view.y = drag.vy + e.clientY - drag.y; touched = true; apply();
  });
  const stop = () => { if (drag && !drag.moved && current) select(null, true); drag = null; root.classList.remove("dragging"); };
  root.addEventListener("pointerup", stop);
  root.addEventListener("pointercancel", () => { drag = null; root.classList.remove("dragging"); });
  root.addEventListener("wheel", (e) => {
    if (!e.ctrlKey && !e.metaKey) return;
    e.preventDefault();
    const r = root.getBoundingClientRect();
    zoom(e.deltaY < 0 ? 1.15 : 1 / 1.15, e.clientX - r.left, e.clientY - r.top);
  }, { passive: false });

  // -- drag a node to pin it where it is dropped (FR-GRV3) -------------------------------------------------
  let dragged = false;
  function place(nid, x, y) {
    const p = L.pos.get(nid); const g = nodeEls.get(nid);
    if (!p || !g) return;
    p.x = x; p.y = y;
    g.setAttribute("transform", "translate(" + x.toFixed(1) + " " + y.toFixed(1) + ")");
    edgeEls.forEach((el) => {
      if (el.dataset.from !== nid && el.dataset.to !== nid) return;
      const a = L.pos.get(el.dataset.from); const b = L.pos.get(el.dataset.to);
      el.setAttribute("d", "M" + a.x.toFixed(1) + " " + a.y.toFixed(1) + " L" + b.x.toFixed(1) + " " + b.y.toFixed(1));
    });
  }
  function pin(nid, x, y) {
    place(nid, x, y);
    pins[nid] = [Math.round(x * 10) / 10, Math.round(y * 10) / 10];
    const g = nodeEls.get(nid);
    if (g && !g.classList.contains("gv-pinned")) { g.classList.add("gv-pinned"); g.append(pinGlyph()); }
  }
  function grab(e, nid, g) {
    if (e.shiftKey || e.button > 0) return;
    e.stopPropagation();
    const p = L.pos.get(nid);
    const d = { x: e.clientX, y: e.clientY, px: p.x, py: p.y, go: false };
    g.setPointerCapture(e.pointerId);
    const move = (ev) => {
      if (!d.go && Math.abs(ev.clientX - d.x) + Math.abs(ev.clientY - d.y) <= 4) return;
      d.go = true;
      place(nid, d.px + (ev.clientX - d.x) / view.k, d.py + (ev.clientY - d.y) / view.k);
    };
    const up = () => {
      g.removeEventListener("pointermove", move); g.removeEventListener("pointerup", up); g.removeEventListener("pointercancel", up);
      if (!d.go) return;
      dragged = true;
      const q = L.pos.get(nid);
      pin(nid, q.x, q.y);
      if (o.onPin) o.onPin(Object.assign({}, pins));
    };
    g.addEventListener("pointermove", move); g.addEventListener("pointerup", up); g.addEventListener("pointercancel", up);
  }
  function setPins(obj) { Object.entries(obj || {}).forEach(([k, v]) => { if (byId.has(k) && Array.isArray(v)) pin(k, Number(v[0]), Number(v[1])); }); }

  // -- focus and context: the selection and its neighbours stay, the rest fades ---------------------------
  let current = null;
  const near = new Map(nodes.map((n) => [n.id, new Set()]));
  edges.forEach((e) => { if (near.has(e.from) && near.has(e.to)) { near.get(e.from).add(e.to); near.get(e.to).add(e.from); } });
  function select(nid, tell) {
    current = byId.has(nid) ? nid : null;
    const close = current ? near.get(current) : new Set();
    edgeEls.forEach((p) => p.classList.toggle("on", !!current && (p.dataset.from === current || p.dataset.to === current)));
    root.classList.toggle("has-sel", !!current);
    nodeEls.forEach((g, k) => {
      g.classList.toggle("on", k === current); g.classList.toggle("near", close.has(k));
      g.setAttribute("tabindex", k === (current || (nodes[0] || {}).id) ? "0" : "-1");
      g.setAttribute("aria-pressed", String(k === current));
    });
    if (current) { reveal(current); highlight(L.pos.get(current).c); if (tell) nodeEls.get(current).focus({ preventScroll: true }); }
    if (tell && o.onSelect) o.onSelect(current);
  }

  // -- the keyboard: spatial arrows, [ ] between clusters ------------------------------------------------
  const order = [...L.hulls.keys()];
  function step(nid, key) {
    const p = L.pos.get(nid);
    const dir = { ArrowRight: [1, 0], ArrowLeft: [-1, 0], ArrowDown: [0, 1], ArrowUp: [0, -1] }[key];
    let best = null; let bestD = Infinity;
    nodes.forEach((n) => {
      if (n.id === nid) return;
      const q = L.pos.get(n.id); const dx = q.x - p.x; const dy = q.y - p.y; const d = Math.hypot(dx, dy);
      const along = dx * dir[0] + dy * dir[1];
      if (along <= 0 || along < d * Math.SQRT1_2) return;          // within a 45 degree cone that way
      if (d < bestD) { bestD = d; best = n.id; }
    });
    return best;
  }
  function firstOf(cid) { const n = nodes.find((x) => L.pos.get(x.id).c === cid); return n ? n.id : null; }
  root.addEventListener("keydown", (e) => {
    const g = e.target.closest ? e.target.closest(".gv-n") : null;
    if (e.key === "+" || e.key === "=") { zoom(1.2); e.preventDefault(); return; }
    if (e.key === "-") { zoom(1 / 1.2); e.preventDefault(); return; }
    if (e.key === "0") { fit(); e.preventDefault(); return; }
    if (!g) return;
    const nid = g.dataset.id;
    let to = null;
    const isBubble = g.classList.contains("gv-bub");
    if (isBubble && (e.key === "e" || e.key === "E")) { e.preventDefault(); if (o.onExpand) o.onExpand(g.dataset.cluster); return; }
    if (e.key === " " && !isBubble) { e.preventDefault(); lasso.toggle(nid); return; }   // Space: in or out of the selection
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      if (isBubble) { if (o.onCluster) o.onCluster(g.dataset.cluster); } else select(nid, true);
      return;
    }
    if (e.key === "Escape") { select(null, true); lasso.clear(); g.focus(); return; }
    if (e.key === "[" || e.key === "]") {
      const at = order.indexOf(L.pos.get(nid).c);
      to = firstOf(order[(at + (e.key === "]" ? 1 : order.length - 1)) % order.length]);
    } else if (["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight"].includes(e.key)) to = step(nid, e.key);
    else return;
    e.preventDefault();
    if (!to) return;
    nodeEls.forEach((x, k) => x.setAttribute("tabindex", k === to ? "0" : "-1"));
    reveal(to); highlight(L.pos.get(to).c);
    nodeEls.get(to).focus({ preventScroll: true });
  });
  if (nodes.length) nodeEls.get(nodes[0].id).setAttribute("tabindex", "0");

  const tools = h("div", { class: "gv-zoom", role: "group", "aria-label": "Zoom the map" },
    h("button", { type: "button", class: "icon-btn tiny", "aria-label": "Zoom in", tip: "Zoom in (+)", onclick: () => zoom(1.25) }, icon("plus")),
    h("button", { type: "button", class: "icon-btn tiny", "aria-label": "Zoom out", tip: "Zoom out (−)", onclick: () => zoom(0.8) }, h("span", { class: "gv-minus", "aria-hidden": "true" }, "−")),
    h("button", { type: "button", class: "icon-btn tiny", "aria-label": "Fit the map", tip: "Fit (0)", onclick: fit }, icon("expand")));
  const el = h("div", { class: "gv-canvas gv-mapbox" }, tools, root, lasso.el);
  requestAnimationFrame(() => { fit(); if (o.selected) select(o.selected, false); });
  if (typeof ResizeObserver === "function") {
    let w = 0;
    new ResizeObserver(() => { const now = Math.round(root.getBoundingClientRect().width); if (now && now !== w) { w = now; if (!touched) fit(); } }).observe(root);
  }
  return { el, select: (nid) => select(nid, false), fit, focusCluster, highlight, pins: () => Object.assign({}, pins), setPins,
    focus: () => { const g = root.querySelector('.gv-n[tabindex="0"]'); if (g) g.focus(); } };
}
