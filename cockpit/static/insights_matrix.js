/* Now vs should by perspective (FR-INS2-AC-2; kernel/insights/matrix.py): security, CI/CD, maintenance, compliance,
   architecture, own tests, infra / IT and spec and trace, across every project (rows: projects, worst first) or
   inside one project (rows: the whole project, then its code areas). The lens's perspectives come first.

     perspectiveMatrix(m, ctx)   m: the lens's `matrix` (or GET /api/insights/matrix); ctx: { pid, title, repaint }

   Each row header has its 30-day commits as a small spark (the 23 days before against the last 7, per week) and
   its overall chip; each cell is the scorecard's own (scorecard.js cell) and opens the drill drawer
   (nowshould.cellDrawer: its reason, evidence, fix and Ask Rihma). A table twin is never gated behind hover, and
   "Set it up for me" applies Rihma's fixes for the gaps in one signed batch. Classes only (insights.css). */

import { h, icon, api, button, chip, enc, plural } from "./core.js";
import { pick } from "./words.js";
import { cell, legend, STATES } from "./scorecard.js";
import { dataTable } from "./charts.js";
import { TONE, cellDrawer, setUpForMe, ask } from "./nowshould.js";

const COL_WORD = { "CI/CD": ["Automatic checks", "CI/CD"], "Spec & trace": ["Requirements & trace", "Spec & trace"] };
const colWord = (l) => (COL_WORD[l] ? pick(COL_WORD[l][0], COL_WORD[l][1]) : l);

function spark(c) {
  if (!c) return h("span", { class: "pm-spark nm", tip: "its history was not read: no commits to show" }, h("span", { class: "nm-text" }, "history not read"));
  const before = Math.max(0, c.days_30 - c.days_7) * 7 / 23;
  const top = Math.max(before, c.days_7, 1);
  const bar = (v, cls, word) => h("span", { class: "pm-spark-b " + cls, style: { height: Math.max(8, Math.round(v / top * 100)) + "%" }, tip: word });
  return h("span", { class: "pm-spark", role: "img", "aria-label": plural(c.days_30, "commit") + " in 30 days, " + c.days_7 + " in the last 7" },
    bar(before, "pm-before", Math.round(before) + " a week before"), bar(c.days_7, "pm-last", c.days_7 + " in the last 7 days"),
    h("small", { class: "pm-spark-n" }, String(c.days_30)));
}

function overall(r) {
  const s = STATES[r.worst] || STATES.na;
  return chip(TONE[r.worst] || "neutral", s.icon || null, r.worst === "na" ? "nothing measured" : s.word);
}

function rowHead(r) {
  return h("div", { class: "pm-rh" + (r.kind === "area" ? " pm-area" : ""), role: "rowheader" },
    h("a", { href: r.href, class: "pm-rh-t", "data-ud": "" }, r.label), h("span", { class: "pm-rh-m" }, spark(r.commits_30), overall(r)));
}

function openCell(x, r, col, ctx) {
  const row = { project: r.project, title: r.label };
  const draw = (fixes) => cellDrawer(Object.assign({}, x, { why: x.reason || x.why }), row, col, fixes, ctx.repaint);
  api("GET", "/api/fixes" + (ctx.pid ? "?project=" + enc(ctx.pid) : "")).then((fx) => draw(fx.fixes || [])).catch(() => draw([]));
}

function grid(m, ctx) {
  const cols = m.columns || [];
  return h("div", { class: "nvs-grid pm-grid", role: "grid", "aria-label": "Now vs should by perspective", "aria-rowcount": m.rows.length + 1,
    "aria-colcount": cols.length + 1, style: { gridTemplateColumns: "minmax(11rem, max-content) repeat(" + cols.length + ", minmax(4.5rem, 1fr))" } },
  h("div", { class: "nvs-r", role: "row" }, h("span", { class: "nvs-corner", role: "columnheader" }, ctx.pid ? "Area" : "Project"),
    cols.map((c) => h("span", { class: "nvs-col" + (c.focus ? " focus" : ""), role: "columnheader", "data-control": "insights_perspective",
      tip: c.focus ? "this lens reads it first" : null }, h("span", { class: "nvs-col-t" }, colWord(c.label))))),
  m.rows.map((r) => h("div", { class: "nvs-r", role: "row", "data-row": r.key }, rowHead(r),
    cols.map((c) => cell(r.cells[c.key] || { state: "na" }, { control: "insights_cell", role: "gridcell", rowLabel: r.label,
      colLabel: colWord(c.label), onCell: (x) => openCell(x, r, c, ctx) })))));
}

function twin(m) {
  const cols = [{ label: m.scope === "project" ? "Area" : "Project", value: (r) => r.label }].concat((m.columns || []).map((c) => ({
    label: colWord(c.label), value: (r) => { const x = r.cells[c.key]; return x ? x.label + (x.reason ? " (" + x.reason + ")" : "") : null; } })));
  return h("details", { class: "pm-twin" }, h("summary", null, "As a table"), dataTable(cols, m.rows, "Now vs should by perspective"));
}

function gapFixes(m, fixes) {
  const ids = new Set();
  m.rows.forEach((r) => Object.values(r.cells).forEach((x) => { if (x.fix && ["gap", "not_measured", "failing", "look"].includes(x.state)) ids.add(x.fix); }));
  return (fixes || []).filter((f) => ids.has(f.id));
}

export function perspectiveMatrix(m, ctx) {
  if (!m || !(m.rows || []).length) return h("p", { class: "nvs-empty" }, (m && m.line) || "Nothing to compare yet.");
  const setUp = ctx.pid ? button("Set it up for me", { icon: "sparkles", kind: "small primary", key: "pm-setup", "data-control": "set_up_for_me",
    onclick: async () => {
      const fx = await api("GET", "/api/fixes?project=" + enc(ctx.pid)).catch(() => ({ fixes: [] }));
      setUpForMe(ctx.pid, ctx.title || ctx.pid, gapFixes(m, fx.fixes), ctx.repaint);
    } }) : null;
  return h("div", { class: "nvs pm", "data-control": "insights_perspective" },
    h("p", { class: "nvs-line" }, icon("gauge"), " " + m.line + "."),
    h("div", { class: "nvs-wrap" }, grid(m, ctx)), legend({ rows: m.rows }), twin(m),
    h("div", { class: "btns" }, setUp, ask(ctx.pid ? "Which areas of " + (ctx.title || ctx.pid) + " need what?" : "How does security stand across my projects?",
      "Ask Rihma", "pm-ask")));
}
