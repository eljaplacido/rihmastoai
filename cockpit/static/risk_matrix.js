/* The Assessment view's risk matrix (M-012 A, FR-ITR1; kernel/assess_matrix.py): the failed checks per severity
   (rows) and perspective (columns), an accessible table with a caption. Each non-zero cell is a button that shows only
   that cell's findings below (data-key as-risk:<severity>:<perspective>); a perspective with checks not measured says
   so, dashed, never 0. Ask Rihma answers the same by rule ("where are the risks?", kernel/risk_chat.py).
   CSP-safe: no inline styles or scripts. */

import { h, chip, plural, cap, button } from "./core.js";

const TONE = { critical: "critical", high: "critical", medium: "warning", low: "info", info: "neutral" };

// Show only the findings of one cell (or all again): other perspectives' cards and other severities' rows are hidden.
function only(sev, persp, note) {
  document.querySelectorAll(".as-persp").forEach((cardEl) => {
    const mine = !persp || cardEl.id === "as-p-" + persp;
    cardEl.hidden = !mine;
    cardEl.querySelectorAll("li.as-row[data-sev]").forEach((row) => { row.hidden = !!sev && row.dataset.sev !== sev; });
  });
  note.textContent = sev ? "Showing " + sev + " findings in one perspective. " : "";
  note.hidden = !sev;
  if (persp) {
    const target = document.getElementById("as-p-" + persp);
    if (target && target.scrollIntoView) target.scrollIntoView({ block: "start", behavior: "smooth" });
  }
}

export function riskMatrix(a) {
  const m = a.matrix;
  if (!m || !m.measured) return null;
  const note = h("span", { class: "small muted", role: "status", "aria-live": "polite", hidden: true });
  const reset = button("Show all findings", { kind: "tiny", key: "as-risk-all", type: "button",
    onclick: () => only(null, null, note) });
  const head = h("tr", null, h("th", { scope: "col" }, "Severity"),
    m.columns.map((c) => h("th", { scope: "col" }, c.label,
      c.not_measured ? h("div", null, chip("nm", "dashed", c.not_measured + " not measured")) : null)));
  const body = m.rows.map((r) => h("tr", { "data-sev": r.severity }, h("th", { scope: "row" }, chip(TONE[r.severity] || "neutral", null, cap(r.severity))),
    r.cells.map((c) => {
      const col = m.columns.find((x) => x.perspective === c.perspective) || {};
      if (!c.count) {
        return h("td", null, col.measured ? h("span", { class: "muted" }, "none")
          : chip("nm", "dashed", "not measured"));
      }
      return h("td", null, button(String(c.count), { kind: "tiny", type: "button", key: "as-risk:" + r.severity + ":" + c.perspective,
        "data-control": "as_risk_cell", "aria-label": plural(c.count, r.severity + " finding") + " in " + col.label,
        onclick: () => only(r.severity, c.perspective, note) }));
    })));
  return h("div", { class: "as-matrix", "data-key": "as-risk-matrix" },
    h("div", { class: "tbl" }, h("table", null,
      h("caption", { class: "small muted" }, "Where the risks are: " + plural(m.total, "failed check") + " in " + (m.record || "the latest record")
        + " by severity and perspective. Press a number to see those findings; not measured is never counted as none."),
      h("thead", null, head), h("tbody", null, body))),
    h("p", { class: "btns" }, note, reset));
}
