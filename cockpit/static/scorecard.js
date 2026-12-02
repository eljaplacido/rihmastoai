/* The scorecard (FR-SCO1): how projects stand now against what they should have, drawn from GET /api/scorecard
   (kernel/scorecard.py). One cell vocabulary for every area, so the Health map, the Automations coverage, the
   Square's sources, the swarm's reach and Insights' "Now vs should" read the same way.

     matrix(data, opts)  projects (rows) x the area's columns, or one column per area; worst rows first
     strip(data, opts)   one project's row as a line of tiles: the project's Overview and a project tab
     cell(c, opts)       one cell: a button with the state's icon, its few words and its reason on hover
     legend(data)        the states the grid uses, each with its icon and word
     table(data)         the table twin, never gated behind hover

   opts: { onCell(cell, row, column), rowHref(row), control (a data-control id for the cells), title, empty }.
   A cell with no onCell opens its evidence link. Every state has an icon and a word: colour is never the only
   cue, and not measured is hatched, never drawn as zero. Classes only (scorecard.css); sizes through the CSSOM. */

import { ago, h, icon, link } from "./core.js";
import { dataTable, tipBox } from "./charts.js";
import { titleOf } from "./words.js";

// The vocabulary, as kernel/scorecard.py STATES says it; the payload's own list wins when it has one.
export const STATES = {
  failing: { word: "failing", icon: "x-circle" }, look: { word: "needs a look", icon: "eye" },
  not_measured: { word: "not measured", icon: "dashed" }, gap: { word: "missing", icon: "plus" },
  suggested: { word: "suggested", icon: "sparkles" }, paused: { word: "paused", icon: "pause" },
  unavailable: { word: "unavailable", icon: "key" }, ok: { word: "ok", icon: "check-circle" },
  na: { word: "not applicable", icon: "" },
};

function vocab(data) {
  const out = Object.assign({}, STATES);
  ((data && data.states) || []).forEach((s) => { out[s.state] = { word: s.word, icon: s.icon }; });
  return out;
}

function go(href) { if (href) window.location.hash = href.replace(/^#/, ""); }

export function cell(c, opts) {
  const o = opts || {};
  const v = (o.states || STATES)[c.state] || STATES.na;
  const where = [o.rowLabel, o.colLabel].filter(Boolean).join(" · ");
  return h("button", { type: "button", class: "nvs-cell s-" + c.state, role: o.role || null,
    "data-control": o.control || null, "data-state": c.state,
    "aria-label": (where ? where + ": " : "") + (c.label || v.word) + (c.why ? ". " + c.why : ""),
    onclick: () => (o.onCell ? o.onCell(c) : go(c.evidence_href)),
    tip: () => tipBox(where || v.word, [{ icon: v.icon || null, value: c.label || v.word, label: "" }],
      [c.why, c.fix ? "Fix: " + c.fix : null].filter(Boolean).join(" · ") || null) },
  v.icon ? icon(v.icon) : h("span", { class: "nvs-dot", "aria-hidden": "true" }),
  c.state === "na" ? null : h("span", { class: "nvs-lbl" }, c.label || v.word));
}

// Arrow keys move between the grid's cells, Home and End to the row's ends (the grid pattern of WAI-ARIA).
function keys(grid, width) {
  grid.addEventListener("keydown", (e) => {
    const all = Array.from(grid.querySelectorAll(".nvs-cell"));
    const at = all.indexOf(document.activeElement);
    if (at < 0) return;
    const step = { ArrowRight: 1, ArrowLeft: -1, ArrowDown: width, ArrowUp: -width }[e.key];
    let to = step === undefined ? null : at + step;
    if (e.key === "Home") to = at - (at % width);
    if (e.key === "End") to = at - (at % width) + width - 1;
    if (to === null || to < 0 || to >= all.length) return;
    e.preventDefault();
    all[to].focus();
  });
}

function headCount(data, key) {
  const bad = (data.rows || []).filter((r) => r.cells[key] && ["failing", "look", "not_measured", "gap"]
    .includes(r.cells[key].state)).length;
  return bad ? bad + " of " + data.rows.length : "";
}

export function matrix(data, opts) {
  const o = opts || {};
  const cols = data.columns || [];
  const rows = data.rows || [];
  if (!rows.length || !cols.length) {
    return h("p", { class: "nvs-empty" }, o.empty || data.line || "Nothing to compare yet.");
  }
  const states = vocab(data);
  const grid = h("div", { class: "nvs-grid", role: "grid", "aria-label": o.title || "Now against what it should be",
    "aria-rowcount": rows.length + 1, "aria-colcount": cols.length + 1,
    style: { gridTemplateColumns: "minmax(9rem, max-content) repeat(" + cols.length + ", minmax(4.5rem, 1fr))" } },
  h("div", { class: "nvs-r", role: "row" }, h("span", { class: "nvs-corner", role: "columnheader" }, o.title || ""),
    cols.map((c) => h("span", { class: "nvs-col" + (c.focus ? " focus" : ""), role: "columnheader", tip: c.why || null },
      h("span", { class: "nvs-col-t" }, c.label), h("span", { class: "nvs-col-n" }, headCount(data, c.key))))),
  rows.map((r) => h("div", { class: "nvs-r", role: "row" },
    h("a", { class: "nvs-row" + (r.own ? " own" : ""), role: "rowheader",
      href: o.rowHref ? o.rowHref(r) : link(r.project, "overview") }, titleOf(r.project, r.title)),
    cols.map((c) => cell(r.cells[c.key] || { state: "na" }, { states, control: o.control, rowLabel: titleOf(r.project, r.title),
      role: "gridcell", colLabel: c.label, onCell: o.onCell ? (x) => o.onCell(x, r, c) : null })))));
  keys(grid, cols.length);
  return h("div", { class: "nvs" }, data.line ? h("p", { class: "nvs-line" }, data.line, asOf(data)) : null,
    h("div", { class: "nvs-wrap" }, grid), legend(data));
}

// A kept grid says when it was measured, and that it is being measured again (FR-PRF1): never shown as just now.
export function asOf(data) {
  if (!data.measured_at) return null;
  return h("span", { class: "nvs-asof" }, " (measured " + ago(data.measured_at) + (data.refreshing ? ", measuring again" : "") + ")");
}

export function strip(data, opts) {
  const o = opts || {};
  const r = (data.rows || [])[0];
  if (!r) return h("p", { class: "nvs-empty" }, o.empty || "Nothing measures this project yet.");
  const states = vocab(data);
  const list = h("ul", { class: "nvs-strip", "aria-label": o.title || titleOf(r.project, r.title) + ": now against what it should be" },
    (data.columns || []).map((c) => {
      const x = r.cells[c.key] || { state: "na" };
      return h("li", { class: "nvs-tile s-" + x.state + (c.focus ? " focus" : "") },
        h("span", { class: "nvs-tile-t" }, c.label),
        cell(x, { states, control: o.control, colLabel: c.label, onCell: o.onCell ? (y) => o.onCell(y, r, c) : null }),
        x.why ? h("span", { class: "nvs-tile-why" }, x.why) : null);
    }));
  return h("div", { class: "nvs" }, list);
}

export function legend(data) {
  const states = vocab(data);
  const used = new Set();
  (data.rows || []).forEach((r) => Object.values(r.cells).forEach((c) => used.add(c.state)));
  const shown = Object.keys(states).filter((s) => used.has(s));
  return h("ul", { class: "nvs-legend", "aria-label": "What the cells say" }, shown.map((s) =>
    h("li", null, h("span", { class: "nvs-cell sm s-" + s, "aria-hidden": "true" },
      states[s].icon ? icon(states[s].icon) : h("span", { class: "nvs-dot" })), h("span", null, states[s].word))));
}

export function table(data) {
  const states = vocab(data);
  const cols = [{ label: "Project", value: (r) => titleOf(r.project, r.title) }].concat((data.columns || []).map((c) => ({
    label: c.label, value: (r) => {
      const x = r.cells[c.key];
      if (!x) return null;
      return (x.label || (states[x.state] || STATES.na).word) + (x.why ? " (" + x.why + ")" : "");
    } })));
  return dataTable(cols, data.rows || [], "Now against what it should be");
}
