/* The Portfolio widget on Home (FR-PFL1): every project you may see, worst first, from GET /api/portfolio
   (kernel/portfolio.py). One row each: the project (to its Overview), its 14 days of activity as a sparkline (hatched
   "not measured" when it was never scanned, never zeros), how old its last scan is (a warning when stale), its open
   work, and its status per area through the scorecard's own cell (a cell opens its evidence). "Scan the N stale
   projects" applies Rihma's scan fix (status.scan) to them with one signature (POST /api/fixes/apply). The list
   view is the top five rows. Classes only, as the scorecard's matrix (scorecard.css); sizes through the CSSOM. */

import { S, h, icon, api, say, signed, needPerson, button, plural, ago, fill, enc, AuthError } from "./core.js";
import { pick } from "./words.js";
import { sparkline, dataTable } from "./charts.js";
import { cell } from "./scorecard.js";

const LIST_ROWS = 5;

function activityCell(r) {
  const a = r.activity;
  if (!a) {
    const why = r.scanned.no_folder ? "no folder here to read" : "never scanned: activity not measured";
    return h("span", { class: "nvs-cell sm s-not_measured", "data-key": "pf-act:" + r.project, "aria-label": "Activity: " + why, tip: why },
      h("span", { class: "nvs-lbl" }, "not measured"));
  }
  const line = sparkline(a.daily, { min: 0 });
  const said = a.recent + " " + a.unit + " in 7 days";
  return h("span", { class: "nvs-cell sm pf-act", "data-key": "pf-act:" + r.project, "aria-label": "Activity: " + said, tip: said,
    style: { minWidth: "6rem", display: "grid" } }, line || h("span", { class: "nvs-lbl" }, said));
}

function scanCell(r) {
  const s = r.scanned;
  const state = s.never ? "not_measured" : s.no_folder ? "na" : s.stale ? "look" : "ok";
  const label = s.never ? "never" : s.no_folder ? "no folder" : s.age_days === 0 ? "today" : plural(s.age_days, "day") + " ago";
  return cell({ state, label, why: s.why, evidence_href: "#/p/" + enc(r.project) + "/overview" },
    { rowLabel: r.title, colLabel: "Last scan", role: "gridcell" });
}

function workCell(r) {
  const n = r.open_work;
  if (n === null || n === undefined) {
    return cell({ state: "not_measured", label: "not measured", why: "never scanned: its open work is not known" }, { rowLabel: r.title, colLabel: "Open work", role: "gridcell" });
  }
  return h("a", { class: "nvs-cell", role: "gridcell", href: "#/p/" + enc(r.project) + "/board", "aria-label": r.title + ": " + plural(n, "open card") },
    h("span", { class: "nvs-lbl" }, String(n)));
}

function head(label, why) {
  return h("span", { class: "nvs-col", role: "columnheader", tip: why || null }, h("span", { class: "nvs-col-t" }, label));
}

function grid(doc, rows) {
  const cols = doc.columns || [];
  const g = h("div", { class: "nvs-grid pf-grid", role: "grid", "aria-label": "Portfolio: each project, worst first",
    style: { gridTemplateColumns: "minmax(8rem, max-content) minmax(6rem, 1fr) repeat(" + (cols.length + 2) + ", minmax(4.5rem, max-content))" } },
  h("div", { class: "nvs-r", role: "row" }, h("span", { class: "nvs-corner", role: "columnheader" }, "Project"),
    head("Activity (14 days)", "commits or files changed each day, from the last scan"), head("Last scan", "stale when over " + doc.stale_days + " days old, or when a person acted after it"),
    head("Open work", "cards not done on the Board"), cols.map((c) => head(c.label, c.why))),
  rows.map((r) => h("div", { class: "nvs-r", role: "row", "data-key": "pf-row:" + r.project },
    h("a", { class: "nvs-row", role: "rowheader", href: r.href }, r.title),
    activityCell(r), scanCell(r), workCell(r),
    cols.map((c) => cell((r.status || {})[c.key] || { state: "na" }, { rowLabel: r.title, colLabel: c.label, role: "gridcell" })))));
  return h("div", { class: "nvs-wrap" }, g);
}

function listView(rows) {
  return h("ul", { class: "plain pf-list" }, rows.slice(0, LIST_ROWS).map((r) => h("li", { "data-key": "pf-li:" + r.project },
    h("a", { href: r.href }, h("b", null, r.title)), " ",
    h("span", { class: "muted small" }, [r.worst === "failing" ? "failing" : null, r.scanned.never ? "never scanned" : r.scanned.stale ? "stale: " + r.scanned.why : null,
      r.open_work === null || r.open_work === undefined ? "open work not measured" : plural(r.open_work, "open card")].filter(Boolean).join(" · ")))));
}

/* Each project stale because a person acted after its scan, scanned on its own (the scan fix leaves those out). */
async function scanActed(acted, said, refused) {
  for (const pid of acted) {
    try {
      await api("POST", "/api/projects/" + enc(pid) + "/scan", signed());
      said.push(pid + " scanned");
    } catch (e) { refused.push(pid + ": " + e.message); }
  }
}

/* Every stale row is scanned: the scan fix takes those never scanned or over a week old with one signature, and
   each one a person acted on after its scan is scanned on its own. */
function scanButton(doc, again) {
  const pids = (doc.scan || {}).projects || [], acted = (doc.scan || {}).acted || [];
  if (!pids.length && !acted.length) return null;
  return button("Scan the " + plural(pids.length + acted.length, pick("out-of-date project", "stale project")), { icon: "refresh", kind: "small primary", key: "pf-scan", "data-control": "portfolio_scan",
    onclick: async () => {
      if (!needPerson()) return;
      const said = [], refused = [];
      try {
        if (pids.length) {
          const out = await api("POST", "/api/fixes/apply", Object.assign({ fixes: ["status.scan"], projects: pids }, signed()));
          said.push(out.said);
          refused.push(...(out.refused || []));
        }
        await scanActed(acted, said, refused);
        say("Scanning: " + said.join("; ") + (refused.length ? " (" + refused.length + " not scanned)" : ""), refused.length ? "warning" : "good");
        again();
      } catch (e) { say("Not scanned: " + e.message, "warning"); }
    } });
}

const read = () => api("GET", "/api/portfolio?persona=" + enc(S.persona || ""));

/* The widget's body: it reads its own model, lazily, as the graph widget does. */
export function portfolioWidget(w) {
  const box = h("div", { class: "nvs pf", "data-control": "portfolio_widget", "data-key": "portfolio" }, h("p", { class: "muted small" }, "Reading the portfolio…"));
  const load = () => read().then((doc) => {
    const rows = doc.rows || [];
    if (!rows.length) { fill(box, h("p", { class: "nvs-empty" }, doc.line)); return; }
    const shown = w && w.view === "list" ? listView(rows) : grid(doc, w && !w.full && w.size === "S" ? rows.slice(0, LIST_ROWS) : rows);
    fill(box, h("p", { class: "nvs-line" }, doc.line, h("span", { class: "nvs-asof" }, " (read " + ago(doc.at) + ")")),
      h("div", { class: "btns" }, scanButton(doc, load)), shown);
  }).catch((e) => {
    if (!(e instanceof AuthError)) fill(box, h("div", { class: "nm-box err", role: "note" }, icon("alert"), h("div", null, h("b", null, "Could not be read"), h("p", null, e.message))));
  });
  load();
  return box;
}

/* The same rows as a plain table, for the widget's table view: not measured is said, never a zero. */
export function portfolioTable() {
  const box = h("div", { class: "pf", "data-key": "portfolio-table" }, h("p", { class: "muted small" }, "Reading the portfolio…"));
  read().then((doc) => fill(box, dataTable([{ label: "Project", key: "title" },
    { label: "Activity, 7 days", value: (r) => (r.activity ? r.activity.recent + " " + r.activity.unit : null) },
    { label: "Last scan", value: (r) => (r.scanned.never ? "never" : r.scanned.no_folder ? "no folder here" : r.scanned.why) },
    { label: "Stale", value: (r) => (r.scanned.stale ? "yes" : "no") },
    { label: "Open work", key: "open_work", num: true },
    { label: "Worst status", key: "worst" }], doc.rows || [], "Portfolio"))).catch((e) => {
    if (!(e instanceof AuthError)) fill(box, h("p", { class: "nm-text" }, "Could not be read: " + e.message));
  });
  return box;
}
