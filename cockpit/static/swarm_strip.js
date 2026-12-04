/* The swarm's summary strip (FR-SWV1-AC-1, kernel/swarm_strip.py): the figures a person filters the swarm by.

     strip(v, filter, setFilter, extra)   the tiles: active now, waiting on you, need you, offline, failures today,
                                          open nudges, cost today (and extra tiles, such as agent tokens today)
     filtered(v, filter)                  the view with only the lanes and Needs you items that carry the flag
     filterFromRoute()                    ?filter= in the address (Ask Rihma opens #/p/<pid>/swarm?filter=offline)

   A tile that filters is a toggle (aria-pressed); the lanes, the roster and Needs you then show only the matching
   rows, with a "Showing: offline (3) · Show all" chip. The filter is kept in the address's query, so a reload and a
   link from Ask Rihma open the same view. Cost today is never $0 when a lane that worked today is not measured: it
   says not measured, with why. Classes only (swarm.css). */

import { h, icon, plural } from "./core.js";
import { pick, localDateTime } from "./words.js";

export const FLAG_WORD = { active: "active now", waiting: "waiting on you", stuck: "need you", offline: "offline", failed: "failures today" };

export function routeQuery() {
  const hs = location.hash || "";
  const i = hs.indexOf("?");
  return new URLSearchParams(i < 0 ? "" : hs.slice(i + 1));
}

export function filterFromRoute() {
  const f = routeQuery().get("filter");
  return f && FLAG_WORD[f] ? f : null;
}

/* The address keeps the filter (and any other key of the swarm's own query), so Back and a reload hold it. */
export function keepInRoute(key, value) {
  const hs = location.hash || "";
  const i = hs.indexOf("?");
  const q = routeQuery();
  if (value) q.set(key, value); else q.delete(key);
  const base = i < 0 ? hs : hs.slice(0, i);
  const next = base + (q.toString() ? "?" + q.toString() : "");
  if (next !== hs) history.replaceState(null, "", next || "#");
}

export function filtered(v, filter) {
  if (!filter) return v;
  const keep = (l) => (l.flags || []).includes(filter) || l.key === "people";
  return Object.assign({}, v, { lanes: v.lanes.filter(keep), stuck: v.stuck.filter((s) => (s.flags || []).includes(filter) || filter === "stuck"),
    idle: (v.idle || []).filter((i) => v.lanes.some((l) => l.key === i.key && keep(l))) });
}

function costWords(s) {
  const c = s.cost_today || {};
  if (s.cost_today_usd === null || s.cost_today_usd === undefined || c.measured === false) {
    return { n: pick("Not measured", "not measured"), sub: c.why || "a lane that worked today has no price", tone: "nm" };
  }
  return { n: "$" + Number(s.cost_today_usd).toFixed(2), sub: pick("Rihma's work and the coding agents", "Rihma's runs and agent sessions"), tone: "neutral" };
}

export function strip(v, filter, setFilter, extra) {
  const s = v.summary;
  const counts = v.filters || {};
  const tile = (key, n, label, sub, tone, flag, jump) => h("button", { type: "button", class: "sw-kpi st-" + tone + (flag && filter === flag ? " on" : ""),
    "data-key": "sw-kpi:" + key, "data-control": flag ? "swarm_filter" : null, "aria-pressed": flag ? String(filter === flag) : null,
    "aria-label": label + ": " + n + (sub ? ", " + sub : "") + (flag ? (filter === flag ? ". Showing only these; press to show all" : ". Press to show only these") : ""),
    onclick: () => (flag ? setFilter(filter === flag ? null : flag) : jump && jump()) },
  h("span", { class: "sw-kpi-n" }, String(n)), h("span", { class: "sw-kpi-l" }, label), sub ? h("span", { class: "sw-kpi-s" }, sub) : null);
  const cost = costWords(s);
  const jumpTo = (id) => () => { const el = document.querySelector('[data-id="' + id + '"]'); if (el) el.scrollIntoView({ block: "start", behavior: "smooth" }); };
  const tiles = h("div", { class: "sw-kpis", role: "group", "aria-label": "The swarm in figures: a tile shows only its agents" },
    tile("active", s.active, "active now", plural(s.sessions_in_window || 0, "session") + " in this window", s.active ? "good" : "neutral", "active"),
    tile("waiting", s.waiting_on_you, "waiting on you", null, s.waiting_on_you ? "warning" : "neutral", "waiting"),
    tile("stuck", s.stuck, "need you", s.quieted ? s.quieted + " quieted by your rules" : null, s.stuck ? "serious" : "good", "stuck"),
    tile("offline", s.offline === undefined ? "not read" : s.offline, "offline", "not heard for 30 min or more", s.offline ? "warning" : "neutral", "offline"),
    tile("failed", s.failures_today === undefined ? "not read" : s.failures_today, "failures today", "failed, refused or escalated", s.failures_today ? "critical" : "good", "failed"),
    tile("open", s.open_nudges, "open nudges", s.oldest_open_at ? "oldest sent " + localDateTime(s.oldest_open_at) : null, s.open_nudges ? "warning" : "neutral", null, jumpTo("sw-tracker")),
    tile("cost", cost.n, "cost today", cost.sub, cost.tone, null, jumpTo("sw-agents")),
    ...(extra || []));
  const showing = filter ? h("p", { class: "sw-showing", role: "status" }, icon("filter"),
    h("span", null, " Showing: " + FLAG_WORD[filter] + " (" + (counts[filter] || 0) + ")"), " · ",
    h("button", { type: "button", class: "linklike", "data-key": "sw-show-all", "data-control": "swarm_filter", onclick: () => setFilter(null) }, "Show all")) : null;
  return h("div", { class: "sw-strip" }, tiles, showing);
}
