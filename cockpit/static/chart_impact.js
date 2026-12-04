/* What a chart means (FR-VIZ2, kernel/chart_impact.py): every chart of the kit ends in one "What it means" line.

   The server states the impact of its main charts (Agent operations' cost and tokens, Where the work went, Insights'
   usage) as {said, tone, fix}; a chart whose API sent none gets a neutral, factual line derived here from its own
   numbers (the largest bar and its share, the trend from first to last, the largest part), so no chart is left
   silent. A point not measured is never read as zero: a chart with fewer than two measured points says there is
   not enough data to say. The caption carries the chart's key, so Point & Ask asks Rihma for the server's line. */

import { h, icon } from "./core.js";

const NOT_ENOUGH = "not enough data to say yet";
const fmt = (v) => (Math.abs(v) >= 100 || Number.isInteger(v) ? Math.round(v).toLocaleString("en-US") : (Math.round(v * 100) / 100).toString());
const measured = (v) => v !== null && v !== undefined && v !== "" && typeof v !== "boolean" && Number.isFinite(Number(v));

/* The largest of {label, value} rows and its share of the measured whole. */
function largest(rows, unit) {
  const got = (rows || []).filter((r) => measured(r.value));
  const total = got.reduce((a, r) => a + Number(r.value), 0);
  if (!got.length || !total) return { said: "Nothing measured: " + NOT_ENOUGH + ".", tone: "nm" };
  const top = got.reduce((a, r) => (Number(r.value) > Number(a.value) ? r : a));
  const gaps = (rows || []).length - got.length;
  return { said: top.label + " is the largest: " + fmt(Number(top.value)) + (unit ? " " + unit : "") + ", "
    + Math.round(Number(top.value) / total * 100) + "% of " + fmt(total) + (gaps ? " (" + gaps + " not measured)." : "."), tone: "neutral" };
}

/* The trend of a series from its first measured point to its last. */
export function trendOf(values, unit) {
  const got = (values || []).filter(measured).map(Number);
  if (got.length < 2) return { said: (got.length ? fmt(got[0]) + (unit ? " " + unit : "") + " so far: " : "") + NOT_ENOUGH + ".", tone: got.length ? "neutral" : "nm" };
  const first = got[0];
  const last = got[got.length - 1];
  const change = first ? (last - first) / Math.abs(first) : (last ? 1 : 0);
  if (Math.abs(change) < 0.05) return { said: "Steady at about " + fmt(last) + (unit ? " " + unit : "") + ".", tone: "neutral" };
  return { said: (last > first ? "Up " : "Down ") + (first ? Math.round(Math.abs(change) * 100) + "%" : "from none") + ": from "
    + fmt(first) + " to " + fmt(last) + (unit ? " " + unit : "") + ".", tone: "neutral" };
}

/* The neutral line for a chart of the kit, from its own options. */
export function derive(kind, o) {
  if (kind === "bars") return largest((o.rows || []).map((r) => ({ label: r.label, value: r.value })), o.unit);
  if (kind === "columns") {
    const series = o.series || [];
    const totals = (o.rows || []).map((r) => {
      const vals = series.map((s) => (r.values || {})[s.key]).filter(measured).map(Number);
      return vals.length ? vals.reduce((a, v) => a + v, 0) : null;
    });
    return (o.rows || []).length > 2 ? trendOf(totals, o.unit) : largest((o.rows || []).map((r, i) => ({ label: r.label, value: totals[i] })), o.unit);
  }
  if (kind === "stack100") {
    const sums = (o.series || []).map((s) => {
      const vals = (o.rows || []).map((r) => (r.values || {})[s.key]).filter(measured).map(Number);
      return { label: s.label, value: vals.length ? vals.reduce((a, v) => a + v, 0) : null };
    });
    return largest(sums, "");
  }
  if (kind === "segbar") return largest((o.parts || []).map((p) => ({ label: p.label, value: p.value })), "");
  if (kind === "sparkline") return trendOf(o.values || [], o.unit);
  if (kind === "meter") {
    if (!measured(o.value) || !measured(o.of) || !Number(o.of)) return { said: "Not measured: " + NOT_ENOUGH + ".", tone: "nm" };
    return { said: fmt(Number(o.value)) + " of " + fmt(Number(o.of)) + " (" + Math.round(Number(o.value) / Number(o.of) * 100) + "%).", tone: "neutral" };
  }
  if (kind === "smallMultiples") {
    const rows = (o.items || []).map((it) => {
      const vs = (it.values || []).filter(measured).map(Number);
      return { label: it.label, value: vs.length ? vs[vs.length - 1] : null };
    });
    return largest(rows, o.unit);
  }
  if (kind === "waterfall") {
    const tasks = o.tasks || [];
    const merged = tasks.filter((t) => t.merged_at).length;
    const failed = tasks.filter((t) => (t.rounds || []).some((r) => r.verdict && r.verdict !== "passed")).length;
    return { said: tasks.length + " task" + (tasks.length === 1 ? "" : "s") + ": " + merged + " merged, " + failed + " with a gate round that failed.", tone: failed ? "warning" : "neutral" };
  }
  return null;
}

/* The figure's caption: "What it means: ...", with the fix where the server gave one. ``key`` names the chart for
   Point & Ask (kernel/chart_impact.py CHARTS). */
export function caption(impact, key) {
  const it = typeof impact === "string" ? { said: impact, tone: "neutral" } : impact;
  if (!it || !it.said) return null;
  const fix = it.fix && it.fix.href ? h("a", { href: it.fix.href, class: "btn tiny", "data-key": "impact-fix:" + (key || "") }, icon("sparkles"), h("span", { class: "lbl" }, it.fix.label || "Fix it")) : null;
  return h("figcaption", { class: "viz-note viz-impact" + (it.tone ? " st-" + it.tone : ""), "data-control": "chart_impact", "data-impact": key || "" },
    h("b", null, "What it means: "), h("span", null, it.said), fix ? " " : null, fix);
}

/* The caption a chart gets: the server's impact when given, else the line derived from its own numbers. */
export function impactFor(kind, o) {
  if (o && o.impact === false) return null;
  return caption((o && o.impact) || derive(kind, o || {}), o && o.impactKey);
}
