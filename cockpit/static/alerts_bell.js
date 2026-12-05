/* Top-bar Live Sync & Alerts Bell (kernel/agent_drift.py): surfaces proactive Dev-to-Deploy sync alerts,
   failing checks, overdue HITL asks, and missing judgement lenses with 1-click live investigation & Ask Rihma.
   Solo (one person holds every persona), the badge counts only what blocks work; the rest is listed under Also
   worth a look. The alerts for the persona looked through are marked For you and shown first.
   Deploy sync (FR-SYN1): an environment failing, or running an older release than the latest. Deploy, GitHub and
   database (FR-SYA1): a failed release, a road not ready, an open incident, a failing GitHub or data connection. Every project with
   alerts stays in the project select (``by_project``, counted before the list is cut), and a project chosen there
   whose alerts were cut is read on its own (FR-SAL1, FB-0004). A row's Ask Rihma asks by rule for that project.
   100% CSP-safe (no inline styles or scripts). */

import { S, $, h, fill, icon, chip, api, say, signed, needPerson, button, openModal, closeModal, enc, AuthError } from "./core.js";
import { openAssistant, send as askRihma } from "./assistant.js";

const TONE = { critical: "critical", warning: "warning", info: "info" };
const CAT = { ide_sync: "IDE & WIP sync", ci_cd: "CI/CD & Health", hitl: "People in the loop", judgement: "Missing lens",
  deploy: "Deploy sync", deploy_drift: "Deploy behind code", github: "GitHub", database: "Database" };   // FR-SYA1
// A row's Ask Rihma: the by-rule answer for that project's alerts (kernel/sync_alerts_chat.py), deploy ones by kind.
const askFor = (a) => "Sync alerts for " + (a.project_title || a.project)
  + (a.category === "deploy" || a.category === "deploy_drift" ? " (deploy)" : "");

let lastData = null;
let bellBtn = null;
let countEl = null;

// The alerts for the persona the person looks through (?persona=): each one for it comes back marked mine.
function syncUrl(pid) {
  const base = pid ? "/api/projects/" + enc(pid) + "/investigate/sync" : "/api/investigate/sync";
  return base + "?persona=" + enc(S.persona || "");
}

function updateBadge(data) {
  if (!countEl || !bellBtn) return;
  const solo = !!(data && data.solo);
  const n = (data && (solo ? data.blocking_count : data.alert_count)) || 0;
  countEl.textContent = n > 99 ? "99+" : String(n);
  countEl.hidden = n === 0;
  bellBtn.classList.toggle("has-alerts", n > 0);
  bellBtn.setAttribute("aria-label", n ? "Live sync alerts (" + n + (solo ? " blocking work)" : " active)")
    : (solo ? "Live sync alerts (nothing blocks work)" : "Live sync alerts (all calm)"));
}

export async function refreshAlerts() {
  if (document.documentElement.classList.contains("signed-out")) return null;
  try {
    lastData = await api("GET", syncUrl(null));
    updateBadge(lastData);
    return lastData;
  } catch (e) {
    if (e instanceof AuthError) return null;
    return null;
  }
}

// The alert's own next step (kernel/sync_alerts_more.py): Test connection, Open the road, Open the release.
function nextStep(a) {
  const n = a.next;
  if (!n || !n.route) return null;
  return h("a", { class: "btn tiny", href: n.route, "data-key": "alrt-next:" + a.project + ":" + a.category,
    "data-control": n.control || null, onclick: () => closeModal() }, icon("arrow-right"), n.label);
}

function alertRow(a) {
  const same = !!(a.next && a.next.route === a.route);
  return h("li", { class: "alrt-row" + (a.mine ? " is-mine" : ""), "data-severity": a.severity,
    "data-mine": a.mine ? "1" : null, "data-blocking": a.blocking ? "1" : null },
    h("div", { class: "alrt-top" },
      chip(TONE[a.severity] || "neutral", a.severity === "critical" ? "x-circle" : "alert", CAT[a.category] || a.category),
      a.mine ? chip("accent", "user", "For you") : null,
      a.blocking ? chip("critical", "pause", "Blocks work") : null,
      h("b", null, a.title)),
    h("p", { class: "small muted" }, a.detail),
    h("div", { class: "btns" },
      same ? null : h("a", { class: "btn tiny", href: a.route, onclick: () => closeModal() }, icon("arrow-right"), "Open"),
      nextStep(a),
      button("Ask Rihma", { icon: "sparkles", kind: "tiny primary", key: "alrt-ask:" + a.project + ":" + a.category, onclick: () => {
        closeModal();
        openAssistant();
        askRihma(askFor(a));
      } })));
}

// The alerts across projects, filtered by project and kind and grouped under each project, most severe first:
// one long row of every project's alerts says too little (the owner, 2026-11-30).
const SEV_RANK = { critical: 0, warning: 1, info: 2 };
const byRank = (x, y) => (Number(!!y.mine) - Number(!!x.mine)) || ((SEV_RANK[x.severity] ?? 3) - (SEV_RANK[y.severity] ?? 3));
const filters = { project: "all", category: "all" };     // kept while the cockpit is open

function alertsBrowser(alerts, acrossProjects, solo, byProject) {
  const wrap = h("div", { class: "alrt-browse", "data-key": "alerts-browser" });
  const projects = new Map();
  // every project with alerts, counted before the list was cut to its first 30 (FB-0004), else from the list itself
  for (const [id, p] of Object.entries(byProject || {})) {
    projects.set(id, { title: p.title || id, n: p.count || 0, worst: SEV_RANK[p.worst] ?? 3 });
  }
  if (!byProject || !Object.keys(byProject).length) {
    for (const a of alerts) {
      const p = projects.get(a.project) || { title: a.project_title || a.project, n: 0, worst: 9 };
      p.n += 1; p.worst = Math.min(p.worst, SEV_RANK[a.severity] ?? 3);
      projects.set(a.project, p);
    }
  }
  if (filters.project !== "all" && !projects.has(filters.project)) filters.project = "all";
  // a project whose alerts were cut from the list is read on its own when it is chosen
  const readOne = async (id) => {
    if (id === "all" || alerts.some((a) => a.project === id)) return;
    try {
      const d = await api("GET", syncUrl(id));
      alerts.push(...((d && d.alerts) || []));
    } catch (e) { if (!(e instanceof AuthError)) say("Could not read the alerts of " + id + ": " + e.message, "warning"); }
  };
  const paint = () => {
    const cats = new Map();
    for (const a of alerts.filter((x) => filters.project === "all" || x.project === filters.project)) {
      cats.set(a.category, (cats.get(a.category) || 0) + 1);
    }
    if (filters.category !== "all" && !cats.has(filters.category)) filters.category = "all";
    const shown = alerts.filter((a) => (filters.project === "all" || a.project === filters.project)
      && (filters.category === "all" || a.category === filters.category));
    const total = Math.max(alerts.length, [...projects.values()].reduce((x, p) => x + (p.n || 0), 0));
    const pick = acrossProjects && projects.size > 1 ? h("label", { class: "alrt-pick small" }, "Project ",
      h("select", { "data-key": "alrt-project", "data-control": "sync_alerts_filter", "aria-label": "Show the alerts of one project",
        onchange: async (e) => { filters.project = e.target.value; await readOne(filters.project); paint(); } },
      h("option", { value: "all", selected: filters.project === "all" || null }, "All projects (" + total + ")"),
      [...projects.entries()].sort((x, y) => x[1].worst - y[1].worst || y[1].n - x[1].n || x[1].title.localeCompare(y[1].title))
        .map(([id, p]) => h("option", { value: id, selected: filters.project === id || null }, p.title + " (" + p.n + ")")))) : null;
    const chips = h("div", { class: "alrt-cats", role: "group", "aria-label": "Show one kind of alert", "data-control": "sync_alerts_filter" },
      [["all", "All kinds", [...cats.values()].reduce((x, y) => x + y, 0)], ...[...cats.entries()].map(([c, n]) => [c, CAT[c] || c, n])]
        .map(([c, label, n]) => h("button", { type: "button", class: "btn tiny" + (filters.category === c ? " primary" : " quiet"),
          "aria-pressed": String(filters.category === c), "data-key": "alrt-cat:" + c,
          onclick: () => { filters.category = c; paint(); } }, label + " (" + n + ")")));
    const grouped = (rows) => {
      const groups = new Map();
      for (const a of [...rows].sort(byRank)) {
        if (!groups.has(a.project)) groups.set(a.project, []);
        groups.get(a.project).push(a);
      }
      const mineFirst = (x) => Number(!x[1].some((a) => a.mine));
      const of = (id, rs) => projects.get(id) || { title: (rs[0] || {}).project_title || id, worst: SEV_RANK[(rs[0] || {}).severity] ?? 3 };
      return h("div", { class: "alrt-groups" }, [...groups.entries()]
        .sort((x, y) => (mineFirst(x) - mineFirst(y)) || (of(...x).worst - of(...y).worst) || (y[1].length - x[1].length))
        .map(([id, rs]) => h("section", { class: "alrt-group", "data-key": "alrt-group:" + id },
          acrossProjects ? h("h4", { class: "alrt-group-h" },
            h("a", { href: "#/p/" + enc(id) + "/overview", onclick: () => closeModal() }, of(id, rs).title),
            h("span", { class: "muted small" }, " · " + rs.length + (rs.length === 1 ? " alert" : " alerts"))) : null,
          h("ul", { class: "plain alrt-list" }, rs.map(alertRow)))));
    };
    // Solo, what blocks work comes first and the rest is listed under Also worth a look (never hidden).
    const blocking = solo ? shown.filter((a) => a.blocking) : shown;
    const also = solo ? shown.filter((a) => !a.blocking) : [];
    const list = shown.length ? h("div", null,
      solo ? h("p", { class: "small", "data-key": "alrt-blocking-head" }, blocking.length
        ? blocking.length + (blocking.length === 1 ? " alert blocks work." : " alerts block work.")
        : "Nothing here blocks work.") : null,
      blocking.length ? grouped(blocking) : null,
      also.length ? h("h4", { class: "alrt-also-h", "data-key": "alrt-also" }, "Also worth a look (" + also.length + ")") : null,
      also.length ? grouped(also) : null)
      : h("p", { class: "note small" }, "No alerts of this kind here.");
    fill(wrap, h("div", { class: "alrt-filters" }, pick, chips), list);
  };
  paint();
  return wrap;
}

function openAlertsModal() {
  const pid = S.route && S.route.name === "project" ? S.route.pid : null;
  const body = h("div", { class: "au-body", "data-key": "alerts-modal", "data-control": "sync_alerts" });
  const paint = (data, running) => {
    const prog = running ? h("div", null,
      h("div", { class: "prog-head" }, icon("sparkles"), h("span", null, "Investigating IDE sync, CI/CD health, deploy, HITL asks & missing lenses…")),
      h("div", { class: "prog-bar", role: "progressbar", "aria-label": "Investigating sync" }, h("div", { class: "prog-fill is-indet" }))) : null;
    const runBtn = button(pid ? "Investigate this project now" : "Investigate all projects now", {
      icon: "refresh", kind: "small primary", key: "alrt-run-sync", disabled: !!running, "data-control": "sync_alerts_investigate",
      onclick: async () => {
        paint(data, true);
        try {
          let fresh;
          if (pid && S.person && S.person.trim()) {
            fresh = await api("POST", "/api/projects/" + enc(pid) + "/investigate/sync", signed());
          } else {
            fresh = await api("GET", syncUrl(pid));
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
      alerts.length ? alertsBrowser(alerts, !pid, !!(data && data.solo), pid ? null : data && data.by_project)
        : h("p", { class: "note" }, icon("check-circle"), h("span", null, "Everything looks synced and calm right now.")));
  };
  openModal("Live sync alerts & investigations", body, { icon: "bell", wide: true });
  // inside a project only its alerts, also before its own read comes back (FR-SAL1)
  const first = pid && lastData ? Object.assign({}, lastData, { headline: "Reading this project's alerts…", by_project: null,
    alerts: (lastData.alerts || []).filter((a) => a.project === pid) }) : lastData;
  paint(first, !first);
  api("GET", syncUrl(pid)).then((d) => {
    if (!pid) { lastData = d; updateBadge(d); }
    paint(d, false);
  }).catch(() => paint(lastData, false));
}

export function wireAlertsBell() {
  if (document.getElementById("alerts-bell")) return;
  const bar = $(".tb-right");
  if (!bar) return;
  countEl = h("span", { class: "count alrt-cnt", hidden: true }, "0");
  bellBtn = h("button", { type: "button", id: "alerts-bell", class: "icon-btn alrt-btn", "data-control": "sync_alerts",
    "aria-label": "Live sync alerts and investigations", tip: "Live sync alerts & proactive investigations",
    onclick: openAlertsModal }, icon("bell"), countEl);
  const before = $("#density") || bar.firstChild;
  bar.insertBefore(bellBtn, before);
  setTimeout(() => { refreshAlerts(); }, 1800);
}
