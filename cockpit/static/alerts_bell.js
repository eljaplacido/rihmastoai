/* Top-bar Live Sync & Alerts Bell (kernel/agent_drift.py): surfaces proactive Dev-to-Deploy sync alerts,
   failing checks, overdue HITL asks, and missing judgement lenses with 1-click live investigation & Ask Rihma.
   100% CSP-safe (no inline styles or scripts). */

import { S, $, h, fill, icon, chip, api, say, signed, needPerson, button, openModal, closeModal, enc, AuthError } from "./core.js";
import { openAssistant, send as askRihma } from "./assistant.js";

const TONE = { critical: "critical", warning: "warning", info: "info" };
const CAT = { ide_sync: "IDE & WIP sync", ci_cd: "CI/CD & Health", hitl: "People in the loop", judgement: "Missing lens" };

let lastData = null;
let bellBtn = null;
let countEl = null;

function updateBadge(data) {
  if (!countEl || !bellBtn) return;
  const n = (data && data.alert_count) || 0;
  countEl.textContent = n > 99 ? "99+" : String(n);
  countEl.hidden = n === 0;
  bellBtn.classList.toggle("has-alerts", n > 0);
  bellBtn.setAttribute("aria-label", n ? "Live sync alerts (" + n + " active)" : "Live sync alerts (all calm)");
}

export async function refreshAlerts() {
  if (document.documentElement.classList.contains("signed-out")) return null;
  try {
    lastData = await api("GET", "/api/investigate/sync");
    updateBadge(lastData);
    return lastData;
  } catch (e) {
    if (e instanceof AuthError) return null;
    return null;
  }
}

function alertRow(a) {
  return h("li", { class: "alrt-row", "data-severity": a.severity },
    h("div", { class: "alrt-top" },
      chip(TONE[a.severity] || "neutral", a.severity === "critical" ? "x-circle" : "alert", CAT[a.category] || a.category),
      h("b", null, a.title)),
    h("p", { class: "small muted" }, a.detail),
    h("div", { class: "btns" },
      h("a", { class: "btn tiny", href: a.route, onclick: () => closeModal() }, icon("arrow-right"), "Open"),
      button("Ask Rihma", { icon: "sparkles", kind: "tiny primary", key: "alrt-ask:" + a.project + ":" + a.category, onclick: () => {
        closeModal();
        openAssistant();
        askRihma(a.ask_prompt);
      } })));
}

function openAlertsModal() {
  const pid = S.route && S.route.name === "project" ? S.route.pid : null;
  const body = h("div", { class: "au-body", "data-key": "alerts-modal" });
  const paint = (data, running) => {
    const prog = running ? h("div", null,
      h("div", { class: "prog-head" }, icon("sparkles"), h("span", null, "Investigating IDE sync, CI/CD health, HITL asks & missing lenses (65%)…")),
      h("div", { class: "prog-bar", role: "progressbar", "aria-label": "Investigating sync" }, h("div", { class: "prog-fill is-indet" }))) : null;
    const runBtn = button(pid ? "Investigate this project now" : "Investigate all projects now", {
      icon: "refresh", kind: "small primary", key: "alrt-run-sync", disabled: !!running,
      onclick: async () => {
        paint(data, true);
        try {
          let fresh;
          if (pid && S.person && S.person.trim()) {
            fresh = await api("POST", "/api/projects/" + enc(pid) + "/investigate/sync", signed());
          } else {
            fresh = await api("GET", pid ? "/api/projects/" + enc(pid) + "/investigate/sync" : "/api/investigate/sync");
          }
          if (!pid) { lastData = fresh; updateBadge(fresh); }
          say("Sync investigation complete: " + fresh.headline, fresh.critical_count ? "warning" : "good");
          paint(fresh, false);
        } catch (e) {
          say("Investigation failed: " + e.message, "warning");
          paint(data, false);
        }
      },
    });
    const alerts = (data && data.alerts) || [];
    fill(body,
      h("div", { class: "hd" }, h("p", { class: "small" }, (data && data.headline) || "Checking dev-to-deploy sync…"), runBtn),
      prog,
      alerts.length
        ? h("ul", { class: "plain alrt-list" }, alerts.map(alertRow))
        : h("p", { class: "note" }, icon("check-circle"), h("span", null, "Everything looks synced and calm right now.")));
  };
  openModal("Live sync alerts & investigations", body, { icon: "bell", wide: true });
  paint(lastData, !lastData);
  api("GET", pid ? "/api/projects/" + enc(pid) + "/investigate/sync" : "/api/investigate/sync").then((d) => {
    if (!pid) { lastData = d; updateBadge(d); }
    paint(d, false);
  }).catch(() => paint(lastData, false));
}

export function wireAlertsBell() {
  if (document.getElementById("alerts-bell")) return;
  const bar = $(".tb-right");
  if (!bar) return;
  countEl = h("span", { class: "count alrt-cnt", hidden: true }, "0");
  bellBtn = h("button", { type: "button", id: "alerts-bell", class: "icon-btn alrt-btn",
    "aria-label": "Live sync alerts and investigations", tip: "Live sync alerts & proactive investigations",
    onclick: openAlertsModal }, icon("bell"), countEl);
  const before = $("#density") || bar.firstChild;
  bar.insertBefore(bellBtn, before);
  setTimeout(() => { refreshAlerts(); }, 1800);
}
