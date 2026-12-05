/* What the coding agents used and why a session is flagged (FR-SWM2-AC-1, FR-SWM2-AC-7; kernel/session_usage.py,
   kernel/swarm_lane_more.py).

     usageTile(pid)                  a tile of the swarm's strip: the agents' tokens today, from
                                     /api/projects/{pid}/swarm/usage?days=7 (read apart, so the swarm's own read
                                     stays as it was); not measured is said, never 0
     usageSection(d)                 a session's drawer: tokens per day (input, output, cache read and written,
                                     stacked) and what it cost, or "Cost not measured: <why>" with Price a model
     flagsSection(d, pid, A, again)  "Why it is flagged", first in the drawer: each reason with its evidence and fix
     worstTone(flags)                the drawer's state chip takes the worst flag's tone

   Classes only (swarm.css). */

import { h, icon, api, enc, chip, attachTip } from "./core.js";
import { columns, SERIES, worseTone } from "./charts.js";
import { askButton } from "./devboard.js";

const PARTS = [["input", "input"], ["output", "output"], ["cache_read", "cache read"], ["cache_write", "cache written"]];
const RULE_WORD = { waiting_on_you: "Waiting on you", context_high: "Context nearly full", long_step: "On a long step",
  not_hearing: "Cannot hear a nudge", predates_hooks: "Older than its hooks", cost_spike: "Used far more than usual" };
const num = (n) => Number(n || 0).toLocaleString("en-US");

export function usageTile(pid) {
  const n = h("span", { class: "sw-kpi-n" }, "…");
  const sub = h("span", { class: "sw-kpi-s" }, "reading the sessions");
  const tile = h("button", { type: "button", class: "sw-kpi st-neutral", "data-key": "sw-kpi:usage", "data-control": "swarm_usage",
    "aria-label": "Agent tokens today", onclick: () => { const el = document.querySelector('[data-id="sw-agents"]'); if (el) el.scrollIntoView({ block: "start", behavior: "smooth" }); } },
  n, h("span", { class: "sw-kpi-l" }, "agent tokens today"), sub);
  api("GET", "/api/projects/" + enc(pid) + "/swarm/usage?days=7").then((u) => {
    if (!u.measured) {
      n.textContent = "not measured";
      tile.classList.replace("st-neutral", "st-nm");
      sub.textContent = ((u.not_measured || [])[0] || {}).why || "no session with token counts";
    } else {
      n.textContent = num(u.today.tokens);
      sub.textContent = u.today.sessions_active + " session(s) today" + (u.today.top ? "; most: " + u.today.top.label : "");
    }
    tile.setAttribute("aria-label", "Agent tokens today: " + u.said);
    attachTip(tile, u.said);
  }).catch((e) => { n.textContent = "not read"; sub.textContent = e.message; });
  return tile;
}

function costLine(cost) {
  if (!cost) return null;
  if (cost.measured) {
    return h("p", null, icon("coins"), " Cost: ", h("b", null, Number(cost.amount).toFixed(4) + " " + (cost.currency || "USD")),
      cost.note ? h("span", { class: "muted" }, " (" + cost.note + ")") : null);
  }
  const model = (cost.unpriced || [])[0];
  return h("div", { class: "sw-nm" },
    h("p", null, chip("nm", "dashed", "not measured"), " Cost not measured: " + String(cost.why || "").replace(/^not measured: /, "")),
    cost.how ? h("p", { class: "small muted" }, cost.how) : null,
    h("div", { class: "btns" }, h("a", { class: "btn small", href: "#/agentops", "data-key": "sw-price-model" }, icon("coins"), h("span", { class: "lbl" }, "Price a model")),
      model ? askButton("Set the price of " + model, "Ask Rihma to price " + model, "sw-price-ask") : null));
}

export function usageSection(d) {
  const u = d.usage;
  if (!u) return null;
  const days = Object.entries(u.days || {}).sort((a, b) => (a[0] < b[0] ? -1 : 1)).slice(-14);
  const series = PARTS.map(([key, label], i) => ({ key, label, color: SERIES(i + 1) }));
  const chart = u.measured && days.length ? columns({ series, height: 120,
    rows: days.map(([day, t]) => ({ label: day, short: day.slice(5), values: { input: t.input, output: t.output, cache_read: t.cache_read, cache_write: t.cache_write } })) })
    : h("p", { class: "muted small" }, u.measured ? "No turn with a token count in its life yet." : "Tokens not measured: " + (u.why || "its tool keeps no counts Rihmasto can read") + ".");
  return h("section", { class: "td-sec sw-usage", "data-control": "swarm_usage" },
    h("h3", { class: "td-sec-h" }, icon("bar-chart"), h("span", null, "Tokens per day")), chart,
    u.measured ? h("p", { class: "small muted" }, num((u.total || {}).tokens) + " tokens in all" + (u.partial_from ? "; read from " + String(u.partial_from).slice(0, 10) + " (older not read)" : "")) : null,
    costLine(d.cost));
}

export function worstTone(flags) {
  return (flags || []).reduce((a, f) => worseTone(a, f.tone || "neutral"), "neutral");
}

function flagFix(f, pid, d, A, again) {
  const fix = f.fix;
  const s = d.session || {};
  const nudge = () => A.openNudge(pid, { to: s.harness, session: String(s.id).slice(0, 8), label: A.laneWord(d.lane || s.harness), reach: d.reach }, again);
  if (fix && fix.kind === "connect") return A.fixButton(pid, fix, { key: "flag-" + f.rule }, again);
  if (fix && fix.kind === "copy") return A.fixButton(pid, fix, { key: "flag-" + f.rule, title: String(s.id) }, again);
  if (f.rule === "not_hearing") return h("button", { type: "button", class: "btn small", "data-key": "sw-flag-again:" + f.rule, "data-control": "swarm_nudge", onclick: nudge }, icon("send"), h("span", { class: "lbl" }, "Send again"));
  if (f.rule === "waiting_on_you" || f.rule === "context_high") return h("button", { type: "button", class: "btn small", "data-key": "sw-flag-nudge:" + f.rule, "data-control": "swarm_nudge", onclick: nudge }, icon("send"), h("span", { class: "lbl" }, "Answer it"));
  return null;
}

export function flagsSection(d, pid, A, again) {
  const flags = d.flags || [];
  if (!flags.length) return h("section", { class: "td-sec sw-flags" }, h("p", { class: "sw-ok small" }, icon("check-circle"), " Nothing flags this session now."));
  return h("section", { class: "td-sec sw-flags", "aria-labelledby": "sw-flags-h" },
    h("h3", { class: "td-sec-h", id: "sw-flags-h" }, icon("alert"), h("span", null, "Why it is flagged")),
    h("ul", { class: "plain sw-flag-list" }, flags.map((f) => h("li", { class: "sw-flag st-" + (f.tone || "neutral"), "data-key": "sw-flag:" + f.rule },
      h("div", null, chip(f.tone || "neutral", "alert", RULE_WORD[f.rule] || f.rule), " ", h("span", null, f.said)),
      f.evidence ? h("p", { class: "small muted", "data-ud": "" }, "Evidence: " + f.evidence) : null,
      h("div", { class: "btns" }, flagFix(f, pid, d, A, again))))));
}
