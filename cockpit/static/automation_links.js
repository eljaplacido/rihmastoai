/* What each place's automations read and act on (kernel/automation_links.py, FR-AUM1-AC-16): the lines of the
   "Where it runs" map. The places things run sit on the left; what they read (dashed lines, .aml-link.reads) and what
   they act on (solid lines, .aml-link.acts) on the right, each line as heavy as the number of things on it, with that
   number beside it. Every line is a focusable button (its aria-label says it in words); a click or Enter opens a drawer
   with the things on it, each opening its item. A Table toggle shows the same as a table, and below 640px the figure
   is a grouped list (automations.css).

     linksFigure(map, opts)    the figure, its legend, its table twin and its list

   An inline SVG through core.svg: classes only, no style attribute (the CSP); geometry is the SVG's own attributes. */

import { h, svg, icon, button, plural } from "./core.js";
import { dataTable } from "./charts.js";
import { openDrawer } from "./tracedrawer.js";

const ROW = 44;
const W = 720;
const LEFT = 200;
const RIGHT = 520;

const weight = (n) => "w" + Math.min(4, Math.max(1, Math.ceil(Math.log2(n + 1))));
const verb = (l) => (l.kind === "reads" ? "reads" : "acts on");

function openLink(l, labels, byId, opts) {
  const rows = l.items.map((id) => byId[id]).filter(Boolean);
  openDrawer({ title: labels[l.from] + " " + verb(l) + " " + labels[l.to], icon: l.kind === "reads" ? "eye" : "send",
    sub: plural(l.count, "thing") + (l.kind === "reads" ? " read it" : " act on it"), what: l.words,
    stepsTitle: "The things on this line",
    steps: rows.map((it) => ({ icon: "chevron-right", text: it.name + " (" + it.kind + ")" })),
    actions: rows.slice(0, 6).map((it) => ({ label: "Open " + it.name, icon: "arrow-right",
      onclick: () => (opts && opts.openItem ? opts.openItem(it, opts) : null) })) });
}

function yOf(keys) {
  const at = {};
  keys.forEach((k, i) => { at[k] = 28 + i * ROW; });
  return at;
}

function figure(ln, labels, byId, opts) {
  const runs = ln.nodes.filter((n) => n.side === "run").map((n) => n.key);
  const ends = ln.nodes.filter((n) => n.side !== "run").sort((a, b) => (a.side === b.side ? 0 : a.side === "reads" ? -1 : 1)).map((n) => n.key);
  const ly = yOf(runs);
  const ry = yOf(ends);
  const height = Math.max(runs.length, ends.length) * ROW + 16;
  const kinds = {};
  ln.nodes.forEach((n) => { kinds[n.key] = n; });
  const node = (k, x, y, side) => svg("g", { class: "aml-node " + side + (kinds[k].copy ? " copy" : "") },
    svg("text", { x: side === "run" ? x - 8 : x + 8, y: y + 4, class: "aml-label " + (side === "run" ? "end" : "start") }, labels[k]),
    svg("circle", { cx: x, cy: y, r: 5, class: "aml-dot" }));
  const line = (l) => {
    const y1 = ly[l.from]; const y2 = ry[l.to];
    const mid = (LEFT + RIGHT) / 2;
    const el = svg("g", { class: "aml-link " + l.kind + " " + weight(l.count), tabindex: "0", role: "button",
      "aria-label": l.words, "data-from": l.from, "data-to": l.to,
      onclick: () => openLink(l, labels, byId, opts),
      onkeydown: (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); openLink(l, labels, byId, opts); } } },
    svg("title", null, l.words),
    svg("path", { d: "M" + LEFT + " " + y1 + " C" + mid + " " + y1 + " " + mid + " " + y2 + " " + RIGHT + " " + y2, class: "aml-path" }),
    svg("text", { x: mid, y: (y1 + y2) / 2 - 4, class: "aml-count" }, String(l.count)));
    return el;
  };
  return svg("svg", { class: "aml-svg", viewBox: "0 0 " + W + " " + height, role: "group",
    "aria-label": "What each place's automations read and act on" },
  ln.links.map(line), runs.map((k) => node(k, LEFT, ly[k], "run")), ends.map((k) => node(k, RIGHT, ry[k], kinds[k].side)));
}

function list(ln, labels, byId, opts) {
  const runs = ln.nodes.filter((n) => n.side === "run");
  return h("ul", { class: "aml-list", "aria-label": "What each place reads and acts on" }, runs.map((r) =>
    h("li", null, h("b", null, r.label), h("ul", null, ln.links.filter((l) => l.from === r.key).map((l) =>
      h("li", { class: "aml-li " + l.kind }, button(verb(l) + " " + labels[l.to] + " (" + l.count + ")",
        { kind: "small quiet", key: "aml-li:" + l.from + ">" + l.to, onclick: () => openLink(l, labels, byId, opts), aria: l.words })))))));
}

export function linksFigure(map, opts) {
  const ln = (map && map.links) || { nodes: [], links: [] };
  if (!ln.links.length) {
    return h("p", { class: "note aml-none" }, icon("info"), h("span", null, "Nothing here reads another place or acts on one that the map can see: a line appears when an automation reads a repository elsewhere, notifies a subscription or probes an environment."));
  }
  const labels = {};
  ln.nodes.forEach((n) => { labels[n.key] = n.label; });
  const byId = {};
  (map.items || []).forEach((it) => { byId[it.id] = it; });
  const twin = h("div", { class: "aml-table", hidden: true }, dataTable([
    { label: "Runs on", value: (l) => labels[l.from] }, { label: "Line", value: (l) => (l.kind === "reads" ? "reads" : "acts on") },
    { label: "What", value: (l) => labels[l.to] }, { label: "Things", num: true, value: (l) => l.count }], ln.links, "What each place reads and acts on"));
  const pic = h("div", { class: "aml-fig" }, figure(ln, labels, byId, opts));
  const toggle = h("button", { type: "button", class: "btn small quiet", "aria-pressed": "false", "data-key": "aml-table",
    onclick: (e) => { const on = twin.hidden; twin.hidden = !on; pic.hidden = on; e.currentTarget.setAttribute("aria-pressed", String(on)); } },
  icon("table"), h("span", { class: "lbl" }, "Table"));
  return h("section", { class: "aml", "aria-label": "Reads and acts", id: "aml" },
    h("div", { class: "aml-head" }, h("b", null, "What they read and act on"), toggle),
    pic, twin, list(ln, labels, byId, opts),
    h("ul", { class: "legend aml-legend", "aria-label": "Lines" },
      h("li", null, h("span", { class: "aml-key reads" }), h("span", null, "reads (dashed)")),
      h("li", null, h("span", { class: "aml-key acts" }), h("span", null, "acts on (solid)")),
      h("li", null, h("span", { class: "aml-key copy" }), h("span", null, "only a local copy was read"))));
}
