/* The Knowledge graph's comparisons (FR-GRV2): which cluster is least covered, and how deep each project's captured
   structure is, each row with what moves the needle.

     coverageStrip(model, o)  one row per cluster of the current grouping, the biggest gap first: how many records,
                              how much of what can be tested is, its issues, how much it moved in 30 days, failed
                              checks, what is missing, and the fix. A row's name focuses the map on its cluster.
     depthTable(model, o)     across projects: per project, how many records each layer holds (Rihmasto's own, the
                              project's own rules and findings, areas and documents, assessment checks, groups,
                              what is missing), "Only the starter records" where so, and Set it up.

   o: { onCluster(cid), onFix(fix ids, project ids, title), fixTitle(id), rows, compact }. rows (FR-GRV3, the widget on
   Home) shows at most that many rows with no "Show all"; compact leaves out the Moved and Failed checks columns. Bars are drawn with widths through the
   CSSOM (charts.js does the same); colours are classes. A number that is not measured says so, never 0. */

import { h, icon, chip, button } from "./core.js";
import { meter } from "./charts.js";

const SHOWN = 12;

function bar(value, max, cls) {
  const w = max ? Math.max(value ? 3 : 0, Math.round(100 * Math.log1p(value) / Math.log1p(max))) : 0;
  return h("span", { class: "gc-bar " + (cls || "") }, h("span", { class: "gc-fill", style: { width: w + "%" } }),
    h("span", { class: "gc-n" }, String(value)));
}

function tested(c) {
  if (!c.testable) return h("span", { class: "muted small" }, "nothing to test");
  const tone = c.tested === c.testable ? "var(--good-mark)" : "var(--warning-mark)";
  return h("span", { class: "gc-meter" }, meter(c.tested, c.testable, { color: tone }), h("span", { class: "small" }, c.tested + " of " + c.testable));
}

function issues(c) {
  const out = [];
  if (c.critical) out.push(chip("critical", "x-circle", String(c.critical), { tip: "contradictions" }));
  if (c.warning) out.push(chip("warning", "alert", String(c.warning), { tip: "need a look" }));
  return out.length ? out : h("span", { class: "muted small" }, "none");
}

export function coverageStrip(model, opts) {
  const o = opts || {};
  const clusters = (model.clusters || []).slice();
  const box = h("section", { class: "gc-strip card", "aria-labelledby": "gc-h", "data-control": "graph_cluster" });
  const by = ((model.modes || []).find((m) => m.id === model.mode) || { label: model.mode }).label;
  const head = h("h3", { class: "card-t", id: o.compact ? null : "gc-h" }, icon("bar-chart"), (o.compact ? " Coverage by " : " Now vs what to improve, by ") + by);
  if (o.compact) { box.removeAttribute("aria-labelledby"); box.setAttribute("aria-label", "Coverage by " + by); box.classList.add("gc-compact"); }
  if (clusters.length <= 1) {
    box.append(head, h("p", { class: "muted" }, "Everything is in one group: choose Area or Links (community) in Group by to compare the parts."));
    return box;
  }
  clusters.sort((a, b) => b.gap_score - a.gap_score || b.size - a.size || a.label.localeCompare(b.label));
  const maxItems = Math.max(1, ...clusters.map((c) => c.items));
  const maxMoved = Math.max(0, ...clusters.map((c) => c.activity_30d));
  let all = false;
  const most = o.rows || SHOWN;
  const body = h("tbody");
  const paint = () => {
    body.replaceChildren(...clusters.slice(0, all ? clusters.length : most).map((c) => {
      const fixes = (c.fixes || []).filter(Boolean);
      const said = o.fixTitle ? o.fixTitle(fixes[0]) : "Fix";
      const fixBtn = fixes.length && o.onFix ? button("Fix", { kind: "tiny primary", icon: "sparkles", "data-control": "graph_fix", tip: said,
        aria: said + ": " + c.label, onclick: () => o.onFix(fixes, null, said) }) : null;
      return h("tr", { "data-cluster": c.id, class: c.gap_score ? "gap" : null },
        h("th", { scope: "row" }, h("span", { class: "gc-sw c-" + (c.slot || 0), "aria-hidden": "true" }),
          h("button", { type: "button", class: "linkish", "aria-label": "Show " + c.label + " on the map", onclick: () => o.onCluster && o.onCluster(c.id) }, c.label)),
        h("td", { "data-label": "Records" }, bar(c.items, maxItems, "items")),
        h("td", { "data-label": "Tested" }, tested(c)),
        h("td", { "data-label": "Issues" }, issues(c)),
        o.compact ? null : h("td", { "data-label": "Moved in 30 days" }, maxMoved ? bar(c.activity_30d, maxMoved, "moved") : h("span", { class: "muted small" }, model.facts && model.facts.areas_read === false ? "not measured" : "—")),
        o.compact ? null : h("td", { "data-label": "Failed checks" }, c.failed_checks ? chip("warning", "alert", String(c.failed_checks)) : h("span", { class: "muted small" }, "0")),
        h("td", { "data-label": "Missing" }, c.ghosts ? h("span", { class: "gc-miss" }, chip("gap", "plus", String(c.ghosts)), fixBtn) : (fixBtn || h("span", { class: "muted small" }, "0"))));
    }));
  };
  paint();
  const more = !o.rows && clusters.length > SHOWN ? button("Show all " + clusters.length, { kind: "tiny quiet", onclick: (e) => { all = !all; paint(); e.target.closest("button").querySelector(".lbl").textContent = all ? "Show the first " + SHOWN : "Show all " + clusters.length; } }) : null;
  const cols = o.compact ? ["Cluster", "Records", "Tested", "Issues", "Missing"] : ["Cluster", "Records", "Tested", "Issues", "Moved in 30 days", "Failed checks", "Missing"];
  box.append(h("header", { class: "card-head" }, head, more),
    h("p", { class: "small muted" }, o.compact ? "Biggest gap first" + (clusters.length > most ? " (the first " + most + " of " + clusters.length + ")" : "") + "; a name opens it on the map."
      : "Biggest gap first. The gap counts what has no test, twice each contradiction, each missing piece, and five when an area changed with nothing captured. Click a name to see it on the map."),
    h("div", { class: "tbl gc-tbl" }, h("table", null, h("caption", { class: "vh" }, "Clusters compared"),
      h("thead", null, h("tr", null, cols.map((t) => h("th", { scope: "col" }, t)))), body)));
  return box;
}

const LAYERS = [["governed", "Records"], ["native", "Own rules"], ["areas", "Areas, docs"], ["assessment", "Checks"],
  ["gaps", "Missing"]];

export function depthTable(model, o) {
  const rows = (model.depth || []).filter((d) => !String(d.project).startsWith("_"));
  const box = h("section", { class: "gc-depth card", "aria-labelledby": "gd-h", "data-control": "graph_compare" });   // FR-WLK2
  if (!rows.length) {
    box.append(h("p", { class: "muted" }, "You hold a role on no project yet: Access gives you one."));
    return box;
  }
  const max = Math.max(1, ...rows.flatMap((d) => LAYERS.map(([k]) => d.layers[k] || 0)));
  rows.sort((a, b) => (b.starter_only - a.starter_only) || (b.fixes.length - a.fixes.length) || a.title.localeCompare(b.title));
  const setup = (d) => (d.fixes.length && o.onFix
    ? h("div", { class: "btns" }, d.fixes.slice(0, 2).map((f) => button(f.title, { kind: "tiny", icon: "sparkles", "data-control": "graph_fix",
      tip: f.said, onclick: () => o.onFix([f.id], [d.project], f.title) })))
    : h("span", { class: "muted small" }, "nothing to set up"));
  const row = (d) => h("tr", { "data-project": d.project },
    h("th", { scope: "row" }, h("a", { href: "#/p/" + encodeURIComponent(d.project) + "/graph" }, d.title),
      d.starter_only ? h("div", null, chip("gap", "plus", "Only the starter records")) : null),
    LAYERS.map(([k, label]) => h("td", { "data-label": label }, d.layers[k] ? bar(d.layers[k], max, "l-" + k)
      : h("span", { class: "muted small" }, k === "gaps" ? "0" : "none yet"))),
    h("td", { "data-label": "Set it up" }, setup(d)));
  box.append(h("header", { class: "card-head" }, h("h3", { class: "card-t", id: "gd-h" }, icon("layers"), " How deep each project's knowledge goes")),
    h("p", { class: "small muted" }, "Per project: Rihmasto's records, the project's own rules and findings, its areas and documents, its assessment checks, and what is missing (bars on a log scale, so a small project still shows). A project on its starter records only, or with a layer missing, offers its set-up."),
    h("div", { class: "tbl gc-tbl" }, h("table", null, h("caption", { class: "vh" }, "Structure depth by project"),
      h("thead", null, h("tr", null, ["Project"].concat(LAYERS.map((x) => x[1]), ["Set it up"]).map((t) => h("th", { scope: "col" }, t)))),
      h("tbody", null, rows.map(row)))));
  return box;
}
