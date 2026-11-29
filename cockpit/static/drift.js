/* Agent Performance, Context Drift & Tool/Skill Usage card (kernel/agent_drift.py).
   Visualizes IDE vs Rihmasto agent activity, context drift against project areas, active tools/skills,
   rework ratio, and 1-click "Investigate Dev-to-Deploy Sync" + Ask Rihma evaluation. */

import { h, fill, icon, chip, api, say, signed, enc, button, card, AuthError } from "./core.js";
import { pick } from "./words.js";
import { openAssistant, send as askRihma } from "./assistant.js";

const DRIFT_TONE = { aligned: ["good", "check-circle", "Aligned"], watch: ["warning", "alert", "Watch"],
  drifting: ["critical", "alert", "Drifting"], not_measured: ["neutral", "dashed", "Not measured"] };

export function agentDriftCard(pid) {
  if (!pid) return null;
  const holder = h("div", { class: "drift-holder", "data-key": "drift:" + pid },
    h("div", { class: "prog-head" }, icon("sparkles"), h("span", null, "Evaluating agent performance & context drift…")),
    h("div", { class: "prog-bar", role: "progressbar", "aria-label": "Loading agent drift" }, h("div", { class: "prog-fill is-indet" })));

  api("GET", "/api/projects/" + enc(pid) + "/agent-drift").then((d) => {
    if (!holder.isConnected) return;
    const vs = d.ide_vs_rihmasto || {};
    const dr = d.context_drift || {};
    const tu = d.tool_usage || {};
    const rw = d.rework || {};
    const pg = d.path_guard || {};
    const [dtone, dic, dlabel] = DRIFT_TONE[dr.state] || DRIFT_TONE.not_measured;
    const tools = (tu.top_tools || []).slice(0, 6);
    const askBtn = button(pick("Ask Rihma to evaluate", "Ask Rihma to investigate agents"), {
      icon: "sparkles", kind: "small primary", key: "drift-ask:" + pid,
      onclick: () => {
        openAssistant();
        askRihma("[UI focus · Agent performance & drift] Evaluate how our IDE agents vs Rihmasto agents are performing on "
          + d.title + ". Context drift: " + dr.line + " Tool calls: " + (tu.total_tool_calls || 0)
          + ". Rework: " + (rw.line || "") + ". What should we adjust in prompts, skills, or workflow?");
      },
    });
    const syncBtn = button("Investigate sync now", {
      icon: "refresh", kind: "small", key: "drift-sync:" + pid,
      onclick: async () => {
        say("Investigating Dev-to-Deploy sync for " + d.title + "…", "info");
        const out = await api("GET", "/api/projects/" + enc(pid) + "/investigate/sync").catch((e) => ({ headline: e.message }));
        say(out.headline || "Sync check done.", out.critical_count ? "warning" : "good");
      },
    });
    fill(holder, card({
      title: pick("Agent activity, drift & tools", "Agent performance, context drift & tool usage"),
      icon: "activity",
      id: "agent-drift-card",
      tools: [chip(dtone, dic, "Drift: " + dlabel), syncBtn, askBtn],
    },
    h("div", { class: "mdl-chips" },
      chip("info", "code", "IDE sessions: " + (vs.ide_sessions || 0) + (vs.ide_active ? " (" + vs.ide_active + " active)" : "")),
      chip("neutral", "bot", "Rihmasto runs: " + (vs.rihmasto_runs || 0)),
      chip("neutral", "comment", "Channel posts: " + (vs.channel_posts || 0)),
      chip(vs.uncommitted_files >= 5 ? "warning" : "neutral", "edit", "Uncommitted files: " + (vs.uncommitted_files || 0))),
    h("p", { class: "small" }, h("b", null, "Context drift: "), h("span", { "data-ud": "" }, dr.line || "")),
    pg.configured ? h("p", { class: "small" }, h("b", null, "Path boundaries: "),
      chip(pg.verdict === "pass" ? "good" : "critical", pg.verdict === "pass" ? "check-circle" : "alert", pg.verdict), " ",
      h("span", { "data-ud": "" }, pg.line || "")) : null,
    (dr.off_scope_files || []).length ? h("p", { class: "small mono muted", "data-ud": "" }, "Outside mapped areas: " + dr.off_scope_files.join(", ")) : null,
    h("p", { class: "small" }, h("b", null, "Rework & verification: "),
      h("span", { "data-ud": "" }, rw.measured ? (rw.line || "") : pick("No automated build runs recorded yet.", rw.line || ""))),
    tools.length
      ? h("div", { class: "mdl-chips" }, h("span", { class: "small muted" }, "Top agent tools:"),
        tools.map((t) => chip("neutral", null, t.tool + " ×" + t.count)))
      : h("p", { class: "small muted" }, "No local agent tool calls recorded yet."),
    (tu.configured_skills || []).length
      ? h("p", { class: "small muted" }, "Configured skills (" + tu.configured_skills.length + "): " + tu.configured_skills.join(", "))
      : null));
  }).catch((e) => {
    if (!(e instanceof AuthError) && holder.isConnected) fill(holder);
  });
  return holder;
}
