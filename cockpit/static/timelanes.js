/* Swim lanes over a time window (F5, the chart and drawer kit): one row per lane (an agent seat, an automation, a
   check, a source), marks on a shared time axis, and a "now" rule. Swarm draws its agents with it, Automations its
   run timeline, Health its 30-day timeline, Square its signal volume, Context its freshness lanes.

     timelanes(o)        the chart (a figure); o below
     lanesTable(o)       its table twin, the window's marks as rows (also under a Table toggle with o.table)
     timeTicks(a, b, n)  the axis ticks of a window, in local time
     whenText(t)         a time as the chart says it ("28 Nov 14:05")

   o: {from, to, now, label, axisLabel, rowHeight, bands: [{key, label}], rows, links, legend, table, onMark, none}
     rows: [{key, label, sub, icon, href, band, tail, slots, off, marks, lead, height}]
       lead: an element drawn under the lane's name (a state chip, a heartbeat, a button): a row of a roster
       height: the row's own height in pixels, for a row with a lead (else o.rowHeight)
       slots: [iso | {at, missed}]: when something was expected (a schedule): a faint tick, a missed one in warning
       off: {note, action}: the lane is not connected; it is hatched and says so (never hidden), with its action
       marks: [{id, at, end, ongoing, kind, tone, hollow, label, tip, size}]
         kind: span (from at to end; ongoing runs to now), dot, square, diamond, triangle, tick
         tone: a status meaning from charts.TONES (status.css): critical a real failure, serious stuck or late,
         warning needs a look, nm not measured (hatched), suggested or gap (dashed), good, neutral, info
         a span cut off by the window's edge gets a chevron on that side
     links: [{from: {row, at}, to: {row, at}, tone, open}]: an arrow from one lane to another (a nudge delivered,
       an answer back); dashed while open
     legend: [{tone, label, icon}]

   Marks sit in HTML tracks, placed by percentages through the CSSOM (no style attribute: the CSP), so a dot stays
   round at any width; the now rule and the links are one SVG overlay with non-scaling strokes. Every mark has an
   aria-label and the shared tooltip on hover and focus. The chart is one tab stop: the arrow keys move along a lane
   (left, right) and between lanes (up, down, to the nearest time), Home and End go to a lane's ends, and Enter or a
   click calls onMark(mark, row, element). Nothing animates; the same data draws the same picture. */

import { h, svg, icon, attachTip } from "./core.js";
import { tipBox, dataTable, legend, toneKey, TONE_WORD } from "./charts.js";

const HOUR = 3600e3;
const DAY = 24 * HOUR;
const STEPS = [HOUR, 2 * HOUR, 3 * HOUR, 6 * HOUR, 12 * HOUR, DAY, 2 * DAY, 7 * DAY, 14 * DAY, 28 * DAY];
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const AXIS = 24;   // the axis row
const BAND = 22;   // a band's header row
const ROW = 32;    // a lane

export function msOf(t) {
  if (t === null || t === undefined || t === "") return null;
  const v = typeof t === "number" ? t : Date.parse(t);
  return Number.isNaN(v) ? null : v;
}
const two = (n) => String(n).padStart(2, "0");
const dayLabel = (d) => d.getDate() + " " + MONTHS[d.getMonth()];
export function whenText(t) {
  const d = new Date(t);
  return dayLabel(d) + " " + two(d.getHours()) + ":" + two(d.getMinutes());
}

/* The axis ticks for a window, at most max of them, on local hour or day boundaries. */
export function timeTicks(from, to, max) {
  const step = STEPS.find((s) => (to - from) / s <= (max || 6)) || STEPS[STEPS.length - 1];
  const d = new Date(from);
  if (step < DAY) {
    const hours = step / HOUR;
    d.setMinutes(0, 0, 0);
    d.setHours(Math.ceil((d.getHours() + (d.getTime() < from ? 1 : 0)) / hours) * hours);
  } else {
    d.setHours(0, 0, 0, 0);
    if (d.getTime() < from) d.setDate(d.getDate() + 1);
  }
  const out = [];
  for (let i = 0; i < 64 && d.getTime() <= to; i += 1) {
    out.push({ at: d.getTime(), label: step < DAY && d.getHours() ? two(d.getHours()) + ":00" : dayLabel(d) });
    if (step < DAY) d.setHours(d.getHours() + step / HOUR); else d.setDate(d.getDate() + step / DAY);
  }
  return out;
}

// -- the lines of the chart: band headers and lanes, in order ------------------------------------------------

function linesOf(rows, bands) {
  if (!bands || !bands.length) return rows.map((row) => ({ row }));
  const out = [];
  bands.forEach((b) => {
    const mine = rows.filter((r) => r.band === b.key);
    if (mine.length || b.keep) out.push({ band: b }, ...mine.map((row) => ({ row })));
  });
  const known = new Set(bands.map((b) => b.key));
  rows.filter((r) => !known.has(r.band)).forEach((row) => out.push({ row }));
  return out;
}

// a label near either end of the axis is set inside it, so it never spills past the chart
const edge = (x) => (x < 6 ? " at-start" : x > 94 ? " at-end" : "");

function at(row, col, extra) { return Object.assign({ gridRow: String(row), gridColumn: String(col) }, extra || {}); }

function axisCells(geo, o) {
  const track = h("div", { class: "tl-axis", "aria-hidden": "true", style: at(1, 2) },
    timeTicks(geo.from, geo.to, o.ticks || 6)
      // a tick label under the now label gives way to it; every other one gives way on a narrow chart (CSS)
      .filter((t) => !geo.nowIn || Math.abs(geo.x(t.at) - geo.x(geo.now)) > 7)
      .map((t, i) => h("span", { class: "tl-ax" + edge(geo.x(t.at)) + (i % 2 ? " odd" : ""), style: { left: geo.x(t.at) + "%" } }, t.label)));
  if (geo.nowIn) track.append(h("span", { class: "tl-now-l" + edge(geo.x(geo.now)), style: { left: geo.x(geo.now) + "%" } }, "now"));
  return [h("div", { class: "tl-axis-l", style: at(1, 1) }, o.axisLabel || "Local time"), track];
}

// -- the marks ---------------------------------------------------------------------------------------------------

function spanOf(m, geo) {
  const start = msOf(m.at);
  if (start === null) return null;
  const isSpan = m.kind === "span" || (!m.kind && (m.end !== undefined || m.ongoing));
  const endAt = msOf(m.end);
  const end = !isSpan ? start : endAt !== null ? endAt : m.ongoing ? (geo.now !== null ? geo.now : geo.to) : start;
  if (end < geo.from || start > geo.to) return null;
  return { start, end, isSpan };
}

function tipOf(m, row, s) {
  if (typeof m.tip === "function") return m.tip();
  if (m.tip) return m.tip;
  const when = whenText(s.start) + (s.isSpan && s.end !== s.start ? " to " + whenText(s.end) : "");
  const word = TONE_WORD[m.tone] || "";
  return tipBox(m.label || row.label, [{ value: when, label: "" }].concat(word ? [{ value: word, label: "" }] : []),
    [row.label, m.id].filter(Boolean).join(" · "));
}

function markEl(m, row, geo, o) {
  const s = spanOf(m, geo);
  if (!s) return null;
  const kind = s.isSpan ? "span" : (m.kind || "dot");
  const cls = ["tl-m", "tl-" + kind, "st-" + (m.tone || "neutral"), m.hollow ? "hollow" : null,
    s.isSpan && s.start < geo.from ? "cut-l" : null, s.isSpan && s.end > geo.to ? "cut-r" : null].filter(Boolean).join(" ");
  const left = geo.x(s.start);
  const style = s.isSpan ? { left: left + "%", width: Math.max(0.5, geo.x(s.end) - left) + "%" } : { left: left + "%" };
  if (kind === "tick" && m.size !== undefined) style["--tl-size"] = String(Math.max(0.2, Math.min(1, m.size)));
  const words = [row.label, m.label, whenText(s.start), TONE_WORD[m.tone]].filter(Boolean).join(", ");
  const el = h("span", { class: cls, tabindex: "-1", role: o.onMark ? "button" : "img", "aria-label": words,
    "data-mark": m.id || null, style });
  attachTip(el, () => tipOf(m, row, s));
  if (o.onMark) el.addEventListener("click", () => o.onMark(m, row, el));
  return { el, at: s.start, x: left, span: s.isSpan };
}

/* Marks at (nearly) the same time in one lane are set a little above and below each other, the same way every time,
   so each stays visible and can be pointed at; the worse status is drawn on top (status.css order). */
const DY = [0, -7, 7, -4, 4, -10, 10];
function spread(marks) {
  let anchor = -10;
  let k = 0;
  marks.filter((m) => !m.span).forEach((m) => {
    if (m.x - anchor < 0.8) k += 1; else { k = 0; anchor = m.x; }
    if (k) m.el.style.setProperty("--tl-dy", DY[k % DY.length] + "px");
  });
}

function slotEl(slot, geo) {
  const t = msOf(typeof slot === "object" && slot ? slot.at : slot);
  if (t === null || t < geo.from || t > geo.to) return null;
  const missed = typeof slot === "object" && slot && slot.missed;
  const el = h("span", { class: "tl-slot" + (missed ? " missed" : ""), style: { left: geo.x(t) + "%" } });
  attachTip(el, (missed ? "Expected at " + whenText(t) + "; nothing ran" : "Expected at " + whenText(t)));
  return el;
}

function rowCells(row, gr, geo, o, nav) {
  const label = h("div", { class: "tl-l", style: at(gr, 1) }, row.icon ? icon(row.icon) : null,
    h("span", { class: "tl-n" }, row.href ? h("a", { href: row.href }, row.label) : h("span", null, row.label),
      row.sub ? h("small", null, row.sub) : null, row.lead ? h("span", { class: "tl-lead" }, row.lead) : null));
  const track = h("div", { class: "tl-track" + (row.off ? " off" : ""), "data-row": row.key || row.label, style: at(gr, 2) });
  (row.slots || []).forEach((sl) => { const el = slotEl(sl, geo); if (el) track.append(el); });
  if (row.off) track.append(h("span", { class: "tl-off" }, h("span", { class: "tl-off-t" }, row.off.note || "Not connected"), row.off.action || null));
  const marks = (row.marks || []).map((m) => markEl(m, row, geo, o)).filter(Boolean).sort((a, b) => a.at - b.at);
  spread(marks);
  marks.forEach((m) => track.append(m.el));
  nav.push(marks);
  const cells = [label, track];
  if (o.hasTail) cells.push(h("div", { class: "tl-tail", style: at(gr, 3) }, row.tail === undefined || row.tail === null ? "" : row.tail));
  return cells;
}

// -- the overlay: the now rule and the links between lanes ---------------------------------------------------

function overlay(geo, lines, heights, o) {
  const total = heights.reduce((a, b) => a + b, 0);
  const mid = {};
  let y = heights[0];
  lines.forEach((l, i) => { if (l.row) mid[l.row.key || l.row.label] = y + heights[i + 1] / 2; y += heights[i + 1]; });
  const s = svg("svg", { class: "tl-over", viewBox: "0 0 1000 " + total, preserveAspectRatio: "none", "aria-hidden": "true",
    focusable: "false", style: { gridRow: "1 / " + (heights.length + 1), gridColumn: "2" } });
  const X = (t) => (geo.x(t) * 10).toFixed(1);
  if (geo.nowIn) s.append(svg("line", { class: "tl-now", x1: X(geo.now), x2: X(geo.now), y1: "0", y2: String(total), "vector-effect": "non-scaling-stroke" }));
  (o.links || []).forEach((k) => {
    const a = msOf(k.from && k.from.at);
    const b = msOf(k.to && k.to.at);
    const y1 = mid[k.from && k.from.row];
    const y2 = mid[k.to && k.to.row];
    if (a === null || b === null || y1 === undefined || y2 === undefined) return;
    const x1 = X(a);
    const x2 = X(b);
    const xm = ((Number(x1) + Number(x2)) / 2).toFixed(1);
    s.append(svg("path", { class: "tl-link st-" + (k.tone || "neutral") + (k.open ? " open" : ""), "vector-effect": "non-scaling-stroke",
      d: "M" + x1 + " " + y1 + " C" + xm + " " + y1 + " " + xm + " " + y2 + " " + x2 + " " + y2 }));
  });
  return s;
}

// -- keyboard: one tab stop, the arrow keys move between marks ---------------------------------------------------

function wireKeys(grid, nav, o) {
  const lanes = nav.filter((r) => r.length);
  if (!lanes.length) return;
  let cur = lanes[0][0].el;
  cur.tabIndex = 0;
  const where = (el) => {
    for (let r = 0; r < lanes.length; r += 1) { const i = lanes[r].findIndex((x) => x.el === el); if (i >= 0) return [r, i]; }
    return null;
  };
  const nearest = (lane, t) => lane.reduce((best, x) => (Math.abs(x.at - t) < Math.abs(best.at - t) ? x : best), lane[0]);
  const move = (el) => { cur.tabIndex = -1; el.tabIndex = 0; cur = el; el.focus(); };
  const KEYS = {
    ArrowRight: (r, i) => lanes[r][i + 1], ArrowLeft: (r, i) => lanes[r][i - 1],
    ArrowDown: (r, i) => lanes[r + 1] && nearest(lanes[r + 1], lanes[r][i].at),
    ArrowUp: (r, i) => lanes[r - 1] && nearest(lanes[r - 1], lanes[r][i].at),
    Home: (r) => lanes[r][0], End: (r) => lanes[r][lanes[r].length - 1],
  };
  grid.addEventListener("keydown", (e) => {
    const pos = where(e.target);
    if (!pos) return;
    if ((e.key === "Enter" || e.key === " ") && o.onMark) { e.preventDefault(); e.target.click(); return; }
    const next = KEYS[e.key] ? KEYS[e.key](pos[0], pos[1]) : null;
    if (!next) return;
    e.preventDefault();
    move(next.el);
  });
  grid.addEventListener("focusin", (e) => { if (e.target !== cur && where(e.target)) { cur.tabIndex = -1; e.target.tabIndex = 0; cur = e.target; } });
}

// -- the chart and its table twin ----------------------------------------------------------------------------------

export function lanesTable(o) {
  const rows = [];
  const from = msOf(o.from);
  const to = msOf(o.to);
  const inside = (m) => { const s = msOf(m.at); const e = msOf(m.end); return (from === null || (e !== null ? e : s) >= from) && (to === null || s <= to); };
  (o.rows || []).forEach((r) => {
    if (r.off) rows.push({ lane: r.label, what: r.off.note || "Not connected", when: "", state: "not connected" });
    (r.marks || []).filter(inside).forEach((m) => {
      const t = msOf(m.at);
      const end = msOf(m.end);
      rows.push({ lane: r.label, what: m.label || "", when: t === null ? "" : whenText(t) + (end !== null && end !== t ? " to " + whenText(end) : ""),
        state: TONE_WORD[m.tone] || "" });
    });
  });
  return dataTable([{ label: "Lane", key: "lane" }, { label: "What", key: "what" }, { label: "When", key: "when" },
    { label: "State", key: "state" }], rows, o.label || "Timeline");
}

export function timelanes(opts) {
  const o = Object.assign({}, opts || {});
  const from = msOf(o.from);
  const to = msOf(o.to);
  const rows = o.rows || [];
  if (from === null || to === null || to <= from || !rows.length) return h("p", { class: "muted small viz-none" }, o.none || "Nothing to show in this window.");
  const now = msOf(o.now);
  const geo = { from, to, now, nowIn: now !== null && now >= from && now <= to,
    x: (t) => Math.min(100, Math.max(0, (t - from) / (to - from) * 100)) };
  o.hasTail = rows.some((r) => r.tail !== undefined && r.tail !== null);
  const lines = linesOf(rows, o.bands);
  const heights = [AXIS].concat(lines.map((l) => (l.band ? BAND : (l.row.height || o.rowHeight || ROW))));
  const rowSpec = (v, i) => (i && lines[i - 1].row && lines[i - 1].row.lead ? "minmax(" + v + "px, auto)" : v + "px");
  const grid = h("div", { class: "tl-grid" + (o.hasTail ? " has-tail" : ""), role: "group", "aria-label": o.label || "Timeline",
    style: { gridTemplateRows: heights.map(rowSpec).join(" ") } });
  grid.append(...axisCells(geo, o));
  const nav = [];
  lines.forEach((l, i) => {
    if (l.band) grid.append(h("div", { class: "tl-band", style: { gridRow: String(i + 2), gridColumn: "1 / -1" } }, l.band.label));
    else grid.append(...rowCells(l.row, i + 2, geo, o, nav));
  });
  grid.append(overlay(geo, lines, heights, o));
  wireKeys(grid, nav, o);
  return h("figure", { class: "viz tlanes" }, h("div", { class: "tl-wrap" }, grid),
    o.legend && o.legend.length ? legend(o.legend.map((k) => toneKey(k.tone, k.label, k.icon))) : null,
    o.table ? h("details", { class: "viz-twin" }, h("summary", null, icon("table"), h("span", null, "Table")), lanesTable(o)) : null);
}
