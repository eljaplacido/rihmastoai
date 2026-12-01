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

// The alerts across projects, filtered by project and kind and grouped under each project, most severe first:
// one long row of every project's alerts says too little (the owner, 2026-11-30).
const SEV_RANK = { critical: 0, warning: 1, info: 2 };
const filters = { project: "all", category: "all" };     // kept while the cockpit is open

function alertsBrowser(alerts, acrossProjects) {
  const wrap = h("div", { class: "alrt-browse", "data-key": "alerts-browser" });
  const projects = new Map();
  for (const a of alerts) {
    const p = projects.get(a.project) || { title: a.project_title || a.project, n: 0, worst: 9 };
    p.n += 1; p.worst = Math.min(p.worst, SEV_RANK[a.severity] ?? 3);
    projects.set(a.project, p);
  }
  if (filters.project !== "all" && !projects.has(filters.project)) filters.project = "all";
  const paint = () => {
    const shown = alerts.filter((a) => (filters.project === "all" || a.project === filters.project)
      && (filters.category === "all" || a.category === filters.category));
    const cats = new Map();
    for (const a of alerts.filter((x) => filters.project === "all" || x.project === filters.project)) {
      cats.set(a.category, (cats.get(a.category) || 0) + 1);
    }
    const pick = acrossProjects && projects.size > 1 ? h("label", { class: "alrt-pick small" }, "Project ",
      h("select", { "data-key": "alrt-project", "aria-label": "Show the alerts of one project",
        onchange: (e) => { filters.project = e.target.value; paint(); } },
      h("option", { value: "all", selected: filters.project === "all" || null }, "All projects (" + alerts.length + ")"),
      [...projects.entries()].sort((x, y) => x[1].worst - y[1].worst || y[1].n - x[1].n || x[1].title.localeCompare(y[1].title))
        .map(([id, p]) => h("option", { value: id, selected: filters.project === id || null }, p.title + " (" + p.n + ")")))) : null;
    const chips = h("div", { class: "alrt-cats", role: "group", "aria-label": "Show one kind of alert" },
      [["all", "All kinds", [...cats.values()].reduce((x, y) => x + y, 0)], ...[...cats.entries()].map(([c, n]) => [c, CAT[c] || c, n])]
        .map(([c, label, n]) => h("button", { type: "button", class: "btn tiny" + (filters.category === c ? " primary" : " quiet"),
          "aria-pressed": String(filters.category === c), "data-key": "alrt-cat:" + c,
          onclick: () => { filters.category = c; paint(); } }, label + " (" + n + ")")));
    const groups = new Map();
    for (const a of [...shown].sort((x, y) => (SEV_RANK[x.severity] ?? 3) - (SEV_RANK[y.severity] ?? 3))) {
      if (!groups.has(a.project)) groups.set(a.project, []);
      groups.get(a.project).push(a);
    }
    const list = shown.length ? h("div", { class: "alrt-groups" }, [...groups.entries()]
      .sort((x, y) => (projects.get(x[0]).worst - projects.get(y[0]).worst) || (y[1].length - x[1].length))
      .map(([id, rows]) => h("section", { class: "alrt-group", "data-key": "alrt-group:" + id },
        acrossProjects ? h("h4", { class: "alrt-group-h" },
          h("a", { href: "#/p/" + enc(id) + "/overview", onclick: () => closeModal() }, projects.get(id).title),
          h("span", { class: "muted small" }, " · " + rows.length + (rows.length === 1 ? " alert" : " alerts"))) : null,
        h("ul", { class: "plain alrt-list" }, rows.map(alertRow)))))
      : h("p", { class: "note small" }, "No alerts of this kind here.");
    fill(wrap, h("div", { class: "alrt-filters" }, pick, chips), list);
  };
  paint();
  return wrap;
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
      alerts.length ? alertsBrowser(alerts, !pid)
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
