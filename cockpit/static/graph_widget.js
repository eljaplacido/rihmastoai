/* The Knowledge graph widget on Home (FR-GRV1, FR-GRV3 M-224): a slice pinned from the graph, or from Ask Rihma
   ("put the area coverage of Trail game on my Home"), drawn as the coverage strip of its grouping: the clusters,
   biggest gap first, at most ROWS rows and compact (graph_compare.js), each row opening its cluster on the map and
   with its Fix (shown before it runs, applied on one signed confirmation, graph_formalize.js confirmFix). What is not
   measured says so, never 0. The table view of the widget shows the same strip. */

import { h, fill, icon, api, enc, AuthError } from "./core.js";
import { coverageStrip } from "./graph_compare.js";
import { confirmFix } from "./graph_formalize.js";
import { sevChip } from "./graph_panel.js";
import { WIDGET_DEFS, SOURCES } from "./widgets.js";

const ROWS = 5;
const routeBase = (pid) => (pid ? "#/p/" + enc(pid) + "/graph" : "#/graph");

function fixTitle(m) {
  return (id) => {
    const g = (m.gaps || []).find((x) => x.id === id);
    if (g) return g.title;
    const d = (m.depth || []).flatMap((x) => x.fixes).find((x) => x.id === id);
    return d ? d.title : "Fix it";
  };
}

export function widgetBody(w) {
  const f = w.filter || {};
  const box = h("div", { class: "gv-widget" });
  const href = routeBase(f.project || null) + (f.query ? "?" + f.query : "");
  const path = (f.project ? "/api/projects/" + enc(f.project) + "/graph" : "/api/graph") + "?" + (f.query ? f.query + "&" : "") + "limit=8";
  const paint = () => {
    fill(box, h("p", { class: "muted small" }, "Reading the records…"));
    api("GET", path).then((m) => {
      if (m.outcome !== "answered") { fill(box, h("div", { class: "nm-box", role: "note" }, icon("dashed"), h("div", null, h("b", null, "Not measured now"), m.causes.map((c) => h("p", null, c))))); return; }
      const st = { pid: f.project || null, reload: paint };
      const strip = coverageStrip(m, { rows: ROWS, compact: true, fixTitle: fixTitle(m),
        onCluster: (cid) => { location.hash = href + (f.query ? "&" : "?") + "expand=" + enc(cid); },
        onFix: (ids, pids, title) => confirmFix(st, ids, pids || (f.project ? [f.project] : null), title) });
      fill(box, h("p", { class: "gv-w-sum" }, h("b", null, (f.name || m.title || "Every project")), " · " + m.counts.matching + " nodes match in " + (m.clusters || []).length + " clusters"),
        (m.issues || []).slice(0, 2).map((i) => h("p", { class: "small" }, sevChip(i.severity, i.count + " · " + i.text))),
        strip, h("p", { class: "viz-note" }, icon("graph"), h("a", { href }, "Open in the Knowledge graph")));
    }).catch((e) => {
      if (!(e instanceof AuthError)) fill(box, h("div", { class: "nm-box err", role: "note" }, icon("alert"), h("div", null, h("b", null, "Could not be read"), h("p", null, e.message))));
    });
  };
  paint();
  return box;
}
WIDGET_DEFS.graph = { views: ["chart"], render: (d, w) => widgetBody(w), table: (d, w) => widgetBody(w) };
SOURCES.graph = "kernel.graph_view: a slice of the knowledge graph, rebuilt from the records on every read; its coverage strip, biggest gap first.";
