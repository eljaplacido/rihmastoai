/* Freshness lanes with repository drift (FR-CTX2-AC-2, docs/guides/context-and-data.md), drawn with timelanes.js
   from GET /api/projects/<pid>/context/lanes: one lane per source of the project's knowledge, each read a dot that
   opens its ledger record, a span from the last read to now (fresh, behind or stale; dashed when older than the
   window), and a chip in words ("behind 20 commits since read") that opens the source's drawer with its signed
   Re-read. The Repository lane on top has a tick per sync or merge ("+N commits") and the local folder's note
   (ahead, behind, its own branch, or not reachable here). Under 600 pixels the lanes read as text rows. Below the
   lanes, the project's own records written before something they rest on changed (the brief, the spec, the
   contract). Classes only (the CSP): context.css. */

import { S, h, fill, chip, api, enc, card, fmtAt } from "./core.js";
import { timelanes } from "./timelanes.js";
import { lede, openSource, openTrail } from "./data_view.js";
import { datum } from "./words.js";

const TONE = { good: ["good", "check"], warning: ["warning", "alert"], nm: ["nm", "dashed"], info: ["info", null] };

function chipBtn(pid, r, redraw) {
  const t = TONE[r.tone] || TONE.nm;
  return h("button", { type: "button", class: "cl-chip", "data-control": "context_lanes", "data-key": "cl-src:" + r.key,
    "data-source": r.source, "aria-label": r.label + ": " + r.chip + ". Open the source", onclick: () => openSource(pid, r.source, redraw) },
  chip(t[0], t[1], r.chip));
}

function rowsOf(pid, d, redraw) {
  return d.rows.map((r) => ({ key: r.key, label: r.label, sub: r.sub, tail: chipBtn(pid, r, redraw),
    marks: (r.marks || []).map((m) => Object.assign({}, m, { tip: m.label })) }));
}

function textRows(pid, d, redraw) {
  return h("ul", { class: "plain cl-text", "aria-label": "Each source, as text" }, d.rows.map((r) => {
    const last = (r.marks || []).filter((m) => m.kind !== "span").slice(-1)[0];
    return h("li", { class: "cl-tr", "data-lane": r.key }, h("b", null, r.label), " ", chipBtn(pid, r, redraw),
      last ? h("button", { type: "button", class: "dv-link", "data-control": "record_trail", "aria-label": "Open ledger record " + last.id,
        onclick: () => openTrail(pid, last.id) }, last.id) : h("small", { class: "muted" }, " no read recorded"));
  }));
}

function records(rows, ex) {
  if (!rows || !rows.length) return ex ? lede(ex) : null;
  return h("div", { class: "cl-records" }, h("h4", null, "Its own records"), ex ? lede(ex) : null,
    h("ul", { class: "plain cx-fresh" }, rows.map((f) => h("li", null,
      f.stale ? chip("warning", "alert", "stale") : chip("good", "check", "fresh"), " ", h("b", null, f.what),
      h("span", { class: "muted small" }, " · " + (f.updated ? fmtAt(f.updated) : "-")), f.why ? h("p", { class: "small" }, datum(f.why)) : null))));
}

export function lanesCard(pid, freshEx, focus, redraw) {
  const box = h("div", { "data-control": "context_lanes", "aria-live": "polite" },
    h("p", { class: "muted small", role: "status" }, "Reading when each source was read, and what moved since…"));
  const el = card({ title: "Freshness", icon: "clock", id: "cx-lanes",
    info: "One lane per source: each read, how long ago, and how many commits the code moved since. A dot opens its ledger record; a lane's chip opens the source with its Re-read." }, box);
  api("GET", "/api/projects/" + enc(pid) + "/context/lanes?persona=" + enc(S.persona || "")).then((d) => {
    fill(box, lede(d.explain),
      h("div", { class: "cl-chart" }, timelanes({ from: d.from, to: d.to, now: d.now, rows: rowsOf(pid, d, redraw), table: true,
        label: "When each source was read", legend: [{ tone: "good", label: "fresh" }, { tone: "warning", label: "behind or stale" },
          { tone: "nm", label: "older than " + d.days + " days, or never read" }, { tone: "info", label: "a read, a sync or a merge" }],
        onMark: (m) => { if (m.seq !== undefined && m.seq !== null) openTrail(pid, "L-" + m.seq); } })),
      textRows(pid, d, redraw),
      records(d.records, freshEx));
    if (focus) el.scrollIntoView({ block: "start" });
  }).catch((e) => fill(box, h("p", { class: "note critical" }, e.message)));
  return el;
}
