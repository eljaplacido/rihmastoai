/* Every agent across every project (FR-SWV1-AC-8, kernel/swarm_across.py), on the Agent activity page above the
   reach grid.

     acrossCard(A)   a filter bar (project, tool, band, state: active, waiting, stuck, offline, failed, idle; and the
                     window), then the lanes grouped by project, each with its state, what it does, its heartbeat or
                     when it was last seen, and its cost in the window ("not measured", hatched, never $0), a subtotal
                     per project and a total; a row opens that project's swarm on the lane; Nudge on every coding row.

   The filters are read from the address (#/agents?state=waiting&tool=claude-code), so Ask Rihma's Take me there
   opens the same list. Reading only: /api/swarm. Classes only (swarm.css). */

import { S, h, fill, icon, chip, api, enc, segmented, button, AuthError } from "./core.js";
import { routeQuery, keepInRoute } from "./swarm_strip.js";

const STATE_TONE = { waiting: "warning", stuck: "serious", failed: "critical", offline: "neutral", active: "good", idle: "neutral" };
const BANDS = [["", "Every band"], ["coding", "Coding agents"], ["rihma", "Rihma's agents"], ["pipelines", "Pipelines"]];
const KEYS = ["project", "tool", "band", "state", "window"];

function costCell(c) {
  if (!c) return h("span", { class: "muted small" }, "");
  return c.measured ? h("span", { class: "sw-cost" }, "$" + Number(c.usd || 0).toFixed(2) + (c.partial ? " (partial)" : ""))
    : h("span", { class: "sw-cost nm", tip: c.why || "not measured" }, "not measured");
}

function laneRow(r, A, again) {
  const beat = (r.heartbeat || {}).said || (r.seen || {}).said || "";
  const href = "#/p/" + enc(r.project) + "/swarm/" + enc(r.key);
  return h("li", { class: "sw-xrow", "data-key": "sw-x:" + r.project + ":" + r.key },
    h("a", { href, class: "sw-xrow-who" }, icon(r.band === "coding" ? "bot" : r.band === "pipelines" ? "pipeline" : "sparkles"), h("b", null, " " + A.laneWord(r.label || r.key))),
    h("span", { class: "sw-xrow-now small" }, chip(STATE_TONE[r.state] || "neutral", null, r.state), r.title ? h("span", { class: "muted", "data-ud": "" }, " " + r.title) : null),
    h("span", { class: "small muted" }, beat),
    costCell(r.cost),
    r.band === "coding" && r.harness ? button("Nudge", { icon: "send", kind: "small", key: "sw-x-nudge:" + r.project + ":" + r.key, control: "swarm_nudge",
      onclick: () => A.openNudge(r.project, { to: r.harness, session: r.session ? String(r.session).slice(0, 8) : null, label: A.laneWord(r.label), reach: r.reach }, again) }) : h("span"));
}

function select(key, options, value, onChange, label) {
  const el = h("select", { "data-key": "sw-x-" + key, "data-control": "swarm_across_filter", "aria-label": label },
    options.map(([v, w]) => h("option", { value: v, selected: v === (value || "") || null }, w)));
  el.addEventListener("change", () => onChange(el.value || null));
  return el;
}

export function acrossCard(A) {
  const q = routeQuery();
  const F = { window: q.get("window") || "24h" };
  KEYS.slice(0, 4).forEach((k) => { if (q.get(k)) F[k] = q.get(k); });
  const bar = h("div", { class: "sw-xbar", role: "group", "aria-label": "Filter the agents" });
  const body = h("div", { class: "sw-xbody", "aria-live": "polite" }, h("p", { class: "muted" }, "Reading every project's agents…"));
  const said = h("p", { class: "small sw-said", "data-ud": "" });
  const card = h("section", { class: "card sw-across", "data-id": "sw-across", "data-control": "swarm_across", "aria-labelledby": "sw-across-h" },
    h("header", { class: "card-head" }, h("span", { class: "card-ic" }, icon("bot")), h("h3", { class: "card-t", id: "sw-across-h" }, "Every agent, across projects")),
    bar, said, body);
  const set = (k, v) => { if (v) F[k] = v; else delete F[k]; keepInRoute(k, k === "window" && v === "24h" ? null : v); paint(); };
  function drawBar(d) {
    const projects = [["", "Every project"]].concat((S.projects || []).filter((p) => !p.archived && !String(p.id).startsWith("_")).map((p) => [p.id, p.title || p.id]));
    const tools = [["", "Every tool"]].concat((d.tools || []).map((t) => [t, A.TOOL_WORD[t] || t]));
    fill(bar, select("project", projects, F.project, (v) => set("project", v), "Project"), select("tool", tools, F.tool, (v) => set("tool", v), "Tool"),
      select("band", BANDS, F.band, (v) => set("band", v), "Band"),
      h("span", { class: "sw-xstates", role: "group", "aria-label": "State" }, (d.states || []).map((s) => h("button", { type: "button", class: "chip-btn" + (F.state === s ? " on" : ""),
        "aria-pressed": String(F.state === s), "data-key": "sw-x-state:" + s, "data-control": "swarm_across_filter", onclick: () => set("state", F.state === s ? null : s) }, s))),
      segmented("sw-x-window", [["24h", "24 hours"], ["7d", "7 days"], ["30d", "30 days"]], F.window, (v) => set("window", v), { label: "Time window", "data-control": "swarm_across_filter" }));
  }
  async function paint() {
    const qs = KEYS.filter((k) => F[k]).map((k) => k + "=" + enc(F[k])).join("&");
    let d;
    try { d = await api("GET", "/api/swarm?" + qs); }
    catch (e) { if (!(e instanceof AuthError)) fill(body, h("p", { class: "td-err" }, icon("alert"), " The agents could not be read: " + e.message)); return; }
    drawBar(d);
    said.textContent = d.said;
    const by = new Map();
    d.lanes.forEach((r) => { if (!by.has(r.project)) by.set(r.project, []); by.get(r.project).push(r); });
    const groups = d.projects.filter((p) => p.error || by.has(p.project)).map((p) => {
      if (p.error) return h("div", { class: "sw-xgroup" }, h("h4", null, p.title), h("p", { class: "small td-err" }, icon("alert"), " Could not be read: " + p.error));
      const t = p.totals || {};
      const mine = by.get(p.project) || [];
      return h("div", { class: "sw-xgroup", "data-key": "sw-xg:" + p.project },
        h("h4", null, h("a", { href: "#/p/" + enc(p.project) + "/swarm" }, p.title), h("span", { class: "small muted" },
          " · " + mine.length + " lane(s) shown · $" + Number(t.usd || 0).toFixed(2) + " measured" + (t.not_measured ? ", " + t.not_measured + " not measured" : ""))),
        h("ul", { class: "plain sw-xlist" }, mine.map((r) => laneRow(r, A, paint))));
    });
    fill(body, groups.length ? groups : h("p", { class: "muted" }, "No agent matches these filters in this window: clear a filter or choose 7 or 30 days."),
      d.archived_skipped && d.archived_skipped.length ? h("p", { class: "small muted" }, "Archived, left out: " + d.archived_skipped.join(", ") + ".") : null);
  }
  paint();
  return card;
}
