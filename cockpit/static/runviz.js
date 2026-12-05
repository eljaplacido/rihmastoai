/* Runs and records as figures, not only tables (FR-VIZ3; the chart and drawer kit: timelanes.js, charts.js,
   tracedrawer.js). Four builders, each keeping its table as the Table twin (accessibility) and opening the drill
   drawer on a mark:

     cellLanes(rows)          a project's Gnomon runs (Cell): a lane per role and model on a time axis, a mark per run
                              toned by its verdict (passed good, failed critical, not measured hatched), the AI tool's
                              own failures in a lane of their own, counted apart; each lane's cost as a sparkline
     evalsMultiples(evals)    Audits & evals: small multiples, one tile per audit with its last result and its
                              pass rate (or score) over its runs; fewer than two runs says so, never a line from one
     whoActedLanes(runs)      Who acted: a lane per agent, a mark per run toned enforced (Gnomon's rules applied),
                              switched off (warning) or checked another way
     ledgerActivity(pid)      the Ledger: records per day stacked by kind (GET /api/projects/<pid>/activity,
                              kernel/runviz_data.py), the decisions as lanes per accountable person, the chain's verdict
                              kept on top; undated records are counted apart, never put on a day

   Not measured is never drawn as zero. Classes only (the CSP): vizkit.css, readiness.css. */

import { h, fill, icon, chip, api, enc, plural, AuthError } from "./core.js";
import { pick, ledgerEvent } from "./words.js";
import { timelanes, msOf } from "./timelanes.js";
import { columns, sparkline, smallMultiples, dataTable, SERIES } from "./charts.js";
import { openDrawer } from "./tracedrawer.js";

const HOUR = 3600e3;
const VERDICT_TONE = { passed: "good", failed: "critical", violation: "critical", regressed: "critical", escalate: "warning" };
const EVAL_WORD = { "Security posture": ["Security rules", "Security posture"], "Degradation contract": ["Fallback behaviour", "Degradation contract"] };
const evalLabel = (l) => (EVAL_WORD[l] ? pick(EVAL_WORD[l][0], EVAL_WORD[l][1]) : l);

// The window the marks span, with a margin so the first and last are not on the edge.
function windowOf(items) {
  const ts = items.map((x) => msOf(x.at)).filter((t) => t !== null);
  if (!ts.length) return null;
  const lo = Math.min(...ts);
  const hi = Math.max(...ts);
  const pad = Math.max(HOUR, (hi - lo) * 0.04);
  return { from: lo - pad, to: hi + pad, now: Date.now() };
}

function wrap(fig, line) { return h("div", { class: "rv-wrap" }, line ? h("p", { class: "small muted" }, line) : null, fig); }

function runDrawer(r, title, state) {
  openDrawer({ title, sub: [r.role, r.model].filter(Boolean).join(" · "), icon: "cpu", state,
    what: r.what || (r.task ? "Run on " + r.task + (r.round !== null && r.round !== undefined ? ", round " + r.round : "") : "A run with no task"),
    record: r, recordId: r.run || r.id });
}

/* Cell: the Gnomon runs on lanes per role and model. rows: the Cell view's runs. */
export function cellLanes(rows) {
  const w = windowOf(rows || []);
  if (!w) return null;
  const lanes = new Map();
  const failed = [];
  (rows || []).forEach((r) => {
    if (r.apparatus_failure) { failed.push(r); return; }
    const key = String(r.role || "agent") + " · " + String(r.model || "model not recorded");
    if (!lanes.has(key)) lanes.set(key, []);
    lanes.get(key).push(r);
  });
  const mark = (r, failure) => {
    const tone = failure ? "serious" : VERDICT_TONE[r.verdict] || "nm";
    return { id: String(r.run || r.task || ""), at: r.at, kind: failure ? "triangle" : "dot", tone,
      label: (r.task || "no task") + ": " + (failure ? "the AI tool failed" : r.verdict || "not measured"),
      run: r };
  };
  const costs = (list) => list.map((r) => (r.cost && r.cost.measured && r.cost.amount !== undefined ? Number(r.cost.amount) : null));
  const out = Array.from(lanes.entries()).map(([key, list]) => ({ key, label: key, icon: "cpu",
    tail: sparkline(costs(list)) || h("small", { class: "muted" }, costs(list).some((c) => c !== null) ? "" : "cost not measured"),
    marks: list.map((r) => mark(r, false)) }));
  if (failed.length) out.push({ key: "_apparatus", label: "The AI tool itself failed", icon: "alert", marks: failed.map((r) => mark(r, true)) });
  return wrap(timelanes({ ...w, label: "Gnomon runs on a time axis, a lane per role and model", rows: out, table: true,
    legend: [{ tone: "good", label: "passed", icon: "check-circle" }, { tone: "critical", label: "failed", icon: "x-circle" },
      { tone: "nm", label: "not measured", icon: "dashed" }, { tone: "serious", label: "the AI tool failed, counted apart", icon: "alert" }],
    onMark: (m) => runDrawer(m.run, m.label, { tone: m.tone, icon: m.tone === "good" ? "check-circle" : "alert", text: m.run.verdict || "not measured" }) }),
  "Each mark is one run: open it for its record. The table under the figure holds the same runs.");
}

/* Audits & evals: one tile per audit, its pass rate or score over its runs. */
export function evalsMultiples(evals) {
  const items = (evals || []).map((e) => {
    const vals = (e.trend || []).map((t) => (t.score !== null && t.score !== undefined ? Number(t.score)
      : t.verdict === "passed" ? 1 : t.verdict === "failed" ? 0 : null));
    const tone = e.state === "passed" ? "good" : e.state === "failed" ? "critical" : "nm";
    return { key: e.id, label: evalLabel(e.label), values: vals, display: e.state || "not measured", tone,
      sub: plural((e.trend || []).length, "run") + (e.score ? " · " + e.score : " · passed 1, failed 0"),
      none: (e.trend || []).length ? "one run: not enough for a line" : "not run yet" };
  });
  if (!items.length) return null;
  return h("div", { class: "rv-wrap", "data-figure": "evals" }, smallMultiples(items, { label: "Each audit's results over its runs", shared: false }),
    h("details", { class: "viz-twin" }, h("summary", null, icon("table"), h("span", null, "Table")),
      dataTable([{ label: "Audit", key: "label" }, { label: "Last result", key: "display" }, { label: "Runs", value: (i) => i.sub }], items, "Audits and their runs")));
}

/* Who acted: a lane per agent, a mark per run, toned by whether Rihmasto's rules applied. */
export function whoActedLanes(runs) {
  const w = windowOf(runs || []);
  if (!w) return null;
  const lanes = new Map();
  (runs || []).forEach((r) => {
    const key = (r.agent || "agent") + " (" + (r.role || "role") + ")";
    if (!lanes.has(key)) lanes.set(key, []);
    lanes.get(key).push(r);
  });
  const tone = (r) => (r.applied ? "good" : r.opted_out ? "warning" : "info");
  const rows = Array.from(lanes.entries()).map(([key, list]) => ({ key, label: key, icon: "bot",
    marks: list.map((r) => ({ id: String(r.id), at: r.at, kind: "dot", tone: tone(r), label: r.what + " · " + r.harness + " · " + r.model, run: r })) }));
  return wrap(timelanes({ ...w, label: "Who acted, a lane per agent", rows, table: true,
    legend: [{ tone: "good", label: "Gnomon's rules applied", icon: "shield" }, { tone: "warning", label: "rules switched off then", icon: "alert" },
      { tone: "info", label: "checked another way", icon: "eye" }],
    onMark: (m) => runDrawer(m.run, m.run.what, { tone: m.tone, icon: m.tone === "good" ? "shield" : "alert",
      text: m.run.applied ? "rules applied" : m.run.opted_out ? "rules switched off" : "checked another way" }) }),
  "Each mark is one run; the list under it says the same in words.");
}

function decisionLanes(d) {
  const w = windowOf(d.decisions || []);
  if (!w) return h("p", { class: "small muted" }, "No decision is recorded yet.");
  const lanes = new Map();
  d.decisions.forEach((x) => { const k = x.person || "not recorded"; if (!lanes.has(k)) lanes.set(k, []); lanes.get(k).push(x); });
  const tone = (v) => (v === "approve" || v === "accept" ? "good" : v === "reject" ? "critical" : "info");
  return timelanes({ ...w, label: "Decisions, a lane per accountable person", table: true,
    rows: Array.from(lanes.entries()).map(([k, list]) => ({ key: k, label: k, icon: "user",
      marks: list.map((x) => ({ id: "L-" + x.seq, at: x.at, kind: "diamond", tone: tone(x.verdict), label: (x.card || "a card") + ": " + (x.verdict || ""), rec: x })) })),
    onMark: (m) => openDrawer({ title: m.label, sub: m.rec.person + (m.rec.persona ? " · " + String(m.rec.persona).replace(/_/g, " ") : ""), icon: "check",
      what: "A decision in the ledger, record " + m.rec.seq + ".", record: m.rec, recordId: "L-" + m.rec.seq }) });
}

/* The Ledger: activity per day by kind of record, the decisions per person, the chain's verdict on top. */
export function ledgerActivity(pid) {
  const box = h("section", { class: "rv-wrap", "data-figure": "ledger", "aria-label": "The ledger's activity" }, h("p", { class: "muted small" }, "Drawing the ledger's activity…"));
  api("GET", "/api/projects/" + enc(pid) + "/activity").then((d) => {
    if (!d.records) { fill(box, h("p", { class: "small muted" }, d.why || "No record yet.")); return; }
    const series = d.kinds.map((k, i) => ({ key: k, label: pick(ledgerEvent(k), k.replace(/_/g, " ")), color: SERIES((i % 8) + 1) }));
    const rows = d.days.map((x) => ({ label: x.day, short: x.day.slice(5), values: x.kinds }));
    fill(box, h("p", { class: "small" }, d.intact ? chip("good", "check-circle", "chain intact") : chip("critical", "x-circle", "chain broken at " + d.broken_seq),
      " " + plural(d.records, "record") + "; the last " + d.window_days + " days by kind" + (d.undated ? "; " + d.undated + " without a time, counted apart" : "") + "."),
    rows.length ? columns({ series, rows, height: 140 }) : h("p", { class: "small muted" }, "Nothing recorded in the last " + d.window_days + " days."),
    rows.length ? h("details", { class: "viz-twin" }, h("summary", null, icon("table"), h("span", null, "Table")),
      dataTable([{ label: "Day", key: "label" }].concat(series.map((s) => ({ label: s.label, value: (r) => String(r.values[s.key] || 0), num: true }))), rows, "Records per day by kind")) : null,
    decisionLanes(d));
  }).catch((e) => { if (!(e instanceof AuthError)) fill(box, h("p", { class: "nm-box small" }, icon("alert"), " Not drawn: " + e.message + ".")); });
  return box;
}

