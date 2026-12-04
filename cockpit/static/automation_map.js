/* What runs by itself, and where (kernel/automation_map.py, kernel/automation_score.py, FR-AUM1, FB-0014): the numbers
   at the top, each opening the things behind it; the coverage of every project against what it should run, each
   cell opening what covers it or the suggestion that would; and the places things run, as bands (this PC, other
   machines, GitHub's cloud runners, self-hosted runners) by what starts them, each pill opening its item with why it
   exists, where it runs, what it reads, its last result and its controls.

     kpiStrip(map)                  the numbers, each a button
     coverageCard(opts)             the scorecard of the automations area: a matrix, or one project's strip
     whereCard(map, opts)           the place bands
     openItem(item, opts)           an item's drawer
     itemFromRoute()                ?item= in the address

   Reuses the kit: scorecard.js for the cells, tracedrawer.js for every drawer, fixes.js for one confirmation of a
   suggestion on every project it fits. Classes only (automations.css, status.css). */

import { pick } from "./words.js";
import { S, h, fill, icon, chip, api, button, card, enc, ago, say, signed, needPerson, act, plural } from "./core.js";
import { matrix, strip, table } from "./scorecard.js";
import { openDrawer } from "./tracedrawer.js";
import { confirmFix } from "./fixes.js";
import { openAssistant, send as askRihma } from "./assistant.js";
import { linksFigure } from "./automation_links.js";   // what each place reads and acts on (FR-AUM1-AC-16)

const HEALTH = { ok: ["good", "check-circle", "ok"], failing: ["critical", "x-circle", "failing"],
  not_measured: ["nm", "dashed", "not measured"], look: ["warning", "eye", "needs a look"], paused: ["warning", "pause", "paused"],
  waiting: ["neutral", "clock", "waiting for its first run"], unknown: ["neutral", "info", "not recorded"] };
const KIND_ICON = { automation: "clock", check: "pulse", ci: "pipeline", hook: "link" };

export function kindWord(kind) {
  return { automation: "automation", check: pick("scheduled check", "scheduled check"),
    ci: pick("automatic check on GitHub", "CI workflow"), hook: "git hook" }[kind] || kind;
}
export function healthChip(hl) {
  const [tone, ic, word] = HEALTH[hl] || HEALTH.unknown;
  return chip(tone, ic, word, { "data-health": hl });
}
const titleOf = (pid) => ((S.projects || []).find((p) => p.id === pid) || {}).title || pid;
// the projects an item reaches, in words (an automation whose projects were archived reaches none)
const reachOf = (it) => (it.projects.length ? it.projects.map(titleOf).join(", ") : "no project now");

export function itemFromRoute() {
  const q = (window.location.hash || "").split("?")[1] || "";
  const p = new URLSearchParams(q);
  return { item: p.get("item"), run: p.get("run") };
}

// -- the numbers ------------------------------------------------------------------------------------------------

function listDrawer(title, rows, opts) {
  openDrawer({ title, icon: "list", what: rows.length ? plural(rows.length, "thing") + " in this number. Each opens with why it exists and where it runs."
    : "None now.", body: h("ul", { class: "plain amp-list" }, rows.map((it) => h("li", null,
    button(it.name, { kind: "small quiet", icon: KIND_ICON[it.kind], key: "amp-open:" + it.id, onclick: () => openItem(it, opts) }),
    " ", h("span", { class: "muted small" }, kindWord(it.kind) + " · " + reachOf(it)), " ", healthChip(it.health)))) });
}

export function kpiStrip(map, opts) {
  const items = map.items || [];
  const tile = (key, label, rows, tone) => {
    const b = h("button", { type: "button", class: "amp-kpi st-" + tone, "data-key": "amp-kpi:" + key,
      "aria-label": label + ": " + rows.length + ", open the list" }, h("b", null, String(rows.length)), h("span", null, label));
    b.addEventListener("click", () => listDrawer(label, rows, opts));
    return b;
  };
  const of = (fn) => items.filter(fn);
  const scheduled = of((i) => i.kind === "check" && i.trigger.kind === "schedule");
  return h("div", { class: "amp-kpis", role: "group", "aria-label": "What runs by itself, in numbers" },
    tile("automations", "automations", of((i) => i.kind === "automation"), "info"),
    tile("checks", "checks on a schedule", scheduled, "info"),
    tile("ci", pick("automatic checks on GitHub", "CI workflows"), of((i) => i.kind === "ci"), "info"),
    tile("hooks", "git hooks", of((i) => i.kind === "hook"), "info"),
    tile("failing", "failing now", of((i) => i.health === "failing"), "critical"),
    tile("nm", "not measured", of((i) => i.health === "not_measured"), "nm"),
    tile("waiting", "waiting for a first run", of((i) => i.health === "waiting"), "neutral"),
    tile("paused", "paused", of((i) => i.health === "paused"), "warning"),
    tile("look", "needing a look", of((i) => i.health === "look"), "warning"));
}

// -- one item --------------------------------------------------------------------------------------------------

async function runsOf(item) {
  const pid = item.projects[0];
  if (!pid || !["automation", "check", "ci"].includes(item.kind)) return [];
  const r = await api("GET", "/api/automations/runs?project=" + enc(pid));
  const key = item.kind === "automation" ? item.id + "@" + pid : item.id;
  const lane = (r.lanes || []).find((l) => l.key === key);
  return lane ? lane.marks.slice(-8).reverse() : [];
}

function itemSteps(it) {
  const steps = [];
  if (it.origin) steps.push({ icon: "flag", text: "Why it exists: " + it.origin_said, tone: it.origin.derived ? "nm" : "good" });
  steps.push({ icon: KIND_ICON[it.kind], text: "Starts: " + it.trigger.words });
  steps.push({ icon: "server", text: "Runs on: " + it.runner + (it.reads && it.reads.length ? "; reads " + it.reads.map((r) => r.words).join(", ") : "") });
  if (it.orphan) steps.push({ icon: "alert", text: it.orphan, tone: "warning" });
  if (it.last) steps.push({ icon: "check-circle", text: "Last: " + [it.last.outcome, it.last.verdict, it.last.detail || it.last.summary].filter(Boolean).join(", "),
    at: it.last.at, tone: (HEALTH[it.health] || HEALTH.unknown)[0] });
  else if (!it.orphan) steps.push({ icon: "clock", text: it.kind === "hook" ? "Git runs it on each commit here; nothing records its runs, so no result is shown"
    : it.why_unknown ? "No result: " + it.why_unknown : "No run yet: it waits for its trigger", tone: "neutral" });
  if (it.state === "paused" && it.paused_why) steps.push({ icon: "pause", text: (/^paused\b/i.test(it.paused_why) ? "P" + it.paused_why.slice(1) : "Paused: " + it.paused_why) + "; Resume runs it on its schedule again", tone: "warning" });
  if (it.next_at) steps.push({ icon: "diamond", text: "Next: " + it.next_at });
  if (it.cause) steps.push({ icon: "info", text: "Health: " + it.cause.title + ". " + it.cause.fix, href: "#/p/" + enc(it.projects[0]) + "/checks",
    tone: it.cause.tone });
  return steps;
}

function itemActions(it, opts) {
  const again = (opts && opts.again) || (() => {});
  const out = [];
  if (it.kind === "automation") {
    const post = (path, body, done) => async (e, d) => {
      if (!needPerson()) return;
      const res = await api("POST", "/api/automations/" + enc(it.id) + path, Object.assign({}, body || {}, signed()));
      if (done) done(res, d);
      again();
    };
    out.push({ label: "Run now", icon: "play", kind: "small primary", control: "automations_run", key: "amp-run:" + it.id,
      onclick: post("/run", {}, (res) => say(res.ran === false ? res.why : it.id + " runs now; its trace appears on the timeline.", res.ran === false ? "warning" : "good")) });
    out.push({ label: "Dry run", icon: "eye", kind: "small", control: "automations_dry_run", key: "amp-dry:" + it.id,
      onclick: post("/dry-run", {}, (res) => say(res.dry_run.firings.length ? res.dry_run.firings.map((f) => f.would).join("; ") : "Nothing would run on the next tick.", "info")) });
    out.push(it.state === "paused"
      ? { label: "Resume", icon: "play", kind: "small", control: "automations_resume", key: "amp-resume:" + it.id, onclick: post("/resume") }
      : { label: "Pause", icon: "pause", kind: "small", control: "automations_pause", key: "amp-pause:" + it.id, onclick: post("/pause", { reason: "paused from what runs where" }) });
  }
  if (it.kind === "check") {      // Pause keeps its settings and schedule; Resume runs it on its schedule again (FR-CHK1)
    const paused = it.state === "paused";
    out.push({ label: paused ? "Resume" : "Pause", icon: paused ? "play" : "pause", kind: "small", control: paused ? "checks_resume" : "checks_pause",
      key: (paused ? "amp-cresume:" : "amp-cpause:") + it.id, onclick: async () => {
        if (!needPerson()) return;
        await api("POST", "/api/projects/" + enc(it.projects[0]) + "/checks/" + enc(it.check) + (paused ? "/resume" : "/pause"),
          Object.assign(paused ? {} : { reason: "paused from what runs where" }, signed()));
        say(it.name + (paused ? " resumed: it runs on its schedule again." : " paused: its settings are kept; Resume turns it back on."), "good");
        again();
      } });
  }
  if (it.kind === "hook" && opts && opts.trace) out.push({ label: "Trace its runs", icon: "timeline", kind: "small", key: "amp-trace:" + it.id, onclick: () => opts.trace(it.id) });
  if (it.kind === "check" || it.kind === "ci") out.push({ label: "Open on Health", icon: "pulse", kind: "small", href: "#/p/" + enc(it.projects[0]) + "/checks", key: "amp-health:" + it.id });
  out.push({ label: "Ask Rihma about it", icon: "sparkles", kind: "small", key: "amp-ask:" + it.id, onclick: () => {
    openAssistant();
    askRihma(it.kind === "automation" ? "Trace the last run of " + it.id : "What runs where on " + titleOf(it.projects[0]) + "?");
  } });
  return out;
}

export function openItem(it, opts) {
  const [tone, ic, word] = HEALTH[it.health] || HEALTH.unknown;
  openDrawer({ title: it.name, sub: kindWord(it.kind) + " · " + reachOf(it), icon: KIND_ICON[it.kind],
    state: { tone, icon: ic, text: word }, what: it.summary || it.action, stepsTitle: "How, why and where",
    steps: itemSteps(it), source: it.file ? { path: it.file, label: "Where it is written" } : it.folder ? { path: it.folder, label: "Folder" } : null,
    actions: itemActions(it, opts),
    load: async () => {
      const marks = await runsOf(it);
      if (!marks.length) return {};
      return { body: h("section", { class: "td-sec" }, h("h3", { class: "td-sec-h" }, icon("timeline"), h("span", null, "Its last runs")),
        h("ul", { class: "plain amp-list" }, marks.map((m) => h("li", null,
          button(m.run, { kind: "small quiet", icon: "timeline", key: "amp-trace:" + m.run, onclick: () => opts && opts.trace && opts.trace(m.run) }),
          " ", chip(m.tone, null, m.said || m.outcome.replace("_", " ")), " ", h("span", { class: "muted small" }, ago(m.end || m.at)))))) };
    } });
}

// -- coverage --------------------------------------------------------------------------------------------------

async function fixNamed(id) {
  if (!id) return null;
  const out = await api("GET", "/api/fixes");
  return (out.fixes || []).find((f) => f.id === id) || null;
}

function openCell(c, row, col, opts) {
  const pid = row.project;
  const sid = c.fix && c.fix.startsWith("automations.") ? c.fix.slice("automations.".length) : null;
  const actions = [];
  if (sid) {
    actions.push({ label: pick("Set it up here", "Accept here"), icon: "check", kind: "small primary", control: "automations_suggest_accept",
      key: "amx-accept:" + pid + ":" + sid, onclick: async (e, d) => {
        if (!needPerson()) return;
        const out = await api("POST", "/api/projects/" + enc(pid) + "/automation-suggestions/" + enc(sid) + "/accept", signed());
        say(out.automation.id + " is set: " + out.automation.summary, "good");
        d.close();
        if (opts.again) opts.again();
      } });
  }
  // the link says where it goes: Health's checks page, or what covers the job, or the project's automations
  const onHealth = c.evidence_href && c.evidence_href.indexOf("/checks") >= 0;
  if (c.evidence_href) actions.push({ label: onHealth ? (c.state === "ok" || c.state === "failing" ? "Open on Health" : "Set it on Health")
    : c.state === "ok" || c.state === "failing" || c.state === "not_measured" || c.state === "paused" ? "Open what covers it" : "Open the project's automations",
    icon: "arrow-right", kind: "small", href: c.evidence_href, key: "amx-open:" + pid + ":" + col.key });
  const d = openDrawer({ title: col.label + ": " + row.title, sub: "Now against what it should have", icon: "layers",
    state: { tone: { ok: "good", failing: "critical", not_measured: "nm", suggested: "suggested", gap: "gap", paused: "warning", look: "warning" }[c.state] || "neutral",
      icon: null, text: c.label || c.state }, what: c.why, actions,
    load: async () => {
      const fix = await fixNamed(c.fix);
      if (!fix) return {};
      const many = fix.projects.length > 1;
      return { body: h("section", { class: "td-sec" }, h("h3", { class: "td-sec-h" }, icon("sparkles"), h("span", null, "Rihma suggests")),
        h("p", null, h("b", null, fix.title), " · " + fix.impact), h("p", { class: "small", "data-ud": "" }, (fix.evidence || {}).said || ""),
        h("div", { class: "btns" }, button(many ? "Set up on all " + fix.projects.length : "Set it up", { icon: "check", kind: "small" + (sid ? "" : " primary"),
          control: "fixes_apply", key: "amx-all:" + fix.id, onclick: () => { d.close(); confirmFix(fix, fix.projects, () => opts.again && opts.again()); } }))) };
    } });
}

export function coverageCard(opts) {
  const o = opts || {};
  const box = h("div", { class: "amx-cov", "data-control": "automations_map", "aria-live": "polite" }, h("p", { class: "muted" }, "Reading the coverage…"));
  const url = "/api/scorecard?area=automations" + (o.project ? "&project=" + enc(o.project) : "") + "&persona=" + enc(S.persona || "");
  api("GET", url).then((data) => {
    if (!box.isConnected && !o.detached) return;
    const onCell = (c, r, col) => openCell(c, r, col, o);
    if (o.project) {
      fill(box, strip(data, { onCell, title: "This project against what it should run by itself" }));
      return;
    }
    fill(box, matrix(data, { onCell, rowHref: (r) => "#/p/" + enc(r.project) + "/automations", title: "Project",
      empty: "Add or adopt a project; Rihma then shows what it should run by itself." }),
    h("details", { class: "viz-twin" }, h("summary", null, icon("table"), h("span", null, "Table")), table(data)));
  }).catch((e) => fill(box, h("p", { class: "note warning" }, icon("alert"), h("span", null, "The coverage could not be read: " + e.message))));
  return card({ title: o.project ? "This project against what it should run" : "Coverage: every project against what it should run", icon: "layers",
    id: o.project ? "amx-strip" : "amx-matrix",
    info: "Each cell says what covers the job now (an automation, or Health's check), or what Rihma suggests. A click opens it with its fix." }, box);
}

// -- where it runs ---------------------------------------------------------------------------------------------

function pill(it, opts) {
  const [tone] = HEALTH[it.health] || HEALTH.unknown;
  const b = h("button", { type: "button", class: "amp-pill st-" + tone, "data-key": "amp-pill:" + it.id,
    "aria-label": kindWord(it.kind) + " " + it.name + ", " + (HEALTH[it.health] || HEALTH.unknown)[2] },
  icon(KIND_ICON[it.kind]), h("span", { class: "amp-pill-n", "data-ud": "" }, it.name));
  b.addEventListener("click", () => openItem(it, opts));
  return b;
}

function cellOf(rows, opts) {
  const shown = rows.slice(0, 6);
  const box = h("div", { class: "amp-cell" }, shown.map((it) => pill(it, opts)));
  if (rows.length > shown.length) {
    const more = button("+" + (rows.length - shown.length) + " more", { kind: "small quiet", key: "amp-more:" + (rows[0] || {}).id });
    more.addEventListener("click", () => { fill(box, rows.map((it) => pill(it, opts))); });
    box.append(more);
  }
  return box;
}

function bandHead(b) {
  const status = [];
  if (b.kind === "this_pc") {
    const sch = b.scheduler || {};
    status.push(chip(sch.running ? "good" : "warning", sch.running ? "check-circle" : "alert",
      sch.running ? "automations scheduler running" + (sch.last ? ", last " + ago(sch.last.at) : "") : "automations scheduler not running here"));
    status.push(chip((b.ticker || {}).running ? "good" : "warning", (b.ticker || {}).running ? "check-circle" : "alert",
      (b.ticker || {}).running ? "checks ticker running" : "checks ticker not running here"));
  }
  const tally = Object.entries(b.tally || {}).map(([k, n]) => {
    const [tone, ic, word] = HEALTH[k] || HEALTH.unknown;
    return chip(tone, ic, n + " " + word);
  });
  return h("div", { class: "amp-bhead" }, h("b", null, b.label), ...status, ...tally,
    h("p", { class: "amp-note small", "data-ud": "" }, b.note));
}

// The runner band's confirmation: pick the machine its label runs on (a listed machine, or this computer), and Runs
// here adds the label beside the machine's others, signed; the map then reads again and the band becomes that machine's.
function runnerConfirm(b, opts) {
  const label = b.unresolved;
  const here = b.this || {};
  const listed = b.machines || [];
  const id = "amp-rsel-" + String(b.key).replace(/[^\w-]/g, "-");
  const sel = h("select", { id, "data-control": "automations_runner_confirm", "data-key": "amp-rsel:" + b.key },
    listed.map((m) => h("option", { value: m.name }, m.name + (m.name === here.machine ? " (this computer)" : ""))),
    here.machine ? null : h("option", { value: "" }, "This computer (" + (here.host || "here") + ")"));
  if (here.machine) sel.value = here.machine;
  const go = button("Runs here", { icon: "check", kind: "small primary", control: "automations_runner_confirm",
    key: "amp-rconfirm:" + b.key, aria: "The runner label " + label + " runs on the machine chosen" });
  go.addEventListener("click", () => act(go, async () => {
    if (!needPerson()) return;
    const m = listed.find((x) => x.name === sel.value);
    const body = m ? { name: m.name, labels: (m.labels || []).concat([label]) } : { name: here.host, reach: "hand", labels: [label] };
    const out = await api("POST", "/api/machines", Object.assign(body, signed()));
    say((out.said || "") + " The runner label " + label + " now runs on " + body.name + ".", "good");
    if (opts && opts.again) await opts.again();
  }));
  return h("div", { class: "field amp-rconfirm" }, h("label", { for: id }, "Where does " + label + " run?"), h("div", { class: "btns" }, sel, go));
}

function bandFix(b, opts) {
  if (b.kind !== "runner") return null;
  return h("div", null, runnerConfirm(b, opts), h("div", { class: "btns" },
    h("a", { class: "btn small", href: "#/settings", "data-key": "amp-machines:" + b.key }, icon("server"), h("span", { class: "lbl" }, "Open Machines")),
    button("Ask Rihma which machine it is", { icon: "sparkles", kind: "small", key: "amp-askrunner:" + b.key, onclick: () => {
      openAssistant();
      askRihma("Add the runner label " + b.unresolved + " to the machine it runs on");
    } })));
}

export function whereCard(map, opts) {
  const byId = {};
  (map.items || []).forEach((it) => { byId[it.id] = it; });
  const cols = map.triggers || [];
  const bands = (map.bands || []).filter((b) => b.items.length || b.reads.length || b.kind === "this_pc");
  const grid = h("div", { class: "amp-grid", role: "table", "aria-label": "What runs where, by what starts it" },
    h("div", { class: "amp-r amp-hr", role: "row" }, h("span", { role: "columnheader", class: "amp-c0" }, "Where it runs"),
      cols.map((c) => h("span", { role: "columnheader", class: "amp-ch" }, c.label))),
    bands.map((b) => {
      const rows = b.items.map((id) => byId[id]).filter(Boolean);
      return h("div", { class: "amp-r amp-band k-" + b.kind, role: "row", "data-band": b.key },
        h("div", { role: "rowheader", class: "amp-c0" }, bandHead(b), bandFix(b, opts)),
        cols.map((c) => h("div", { role: "cell", class: "amp-cc", "data-label": c.label },
          cellOf(rows.filter((it) => it.trigger.kind === c.key), opts))));
    }));
  const none = !(map.items || []).length;
  return card({ title: "Where it runs", icon: "server", id: "amp-where",
    info: "Each band is a machine or a service that runs things; a pill is one thing, coloured by its last result. Places only read from (a machine over ssh) say so." },
  none ? h("p", { class: "note" }, icon("info"), h("span", null, "Nothing runs by itself here yet. Rihma suggests below what would; Set it up adds it in your name.")) : null,
  h("div", { class: "amp-wrap", "data-control": "automations_map" }, grid),
  none ? null : linksFigure(map, Object.assign({ openItem }, opts || {})),
  h("ul", { class: "legend amp-legend", "aria-label": "Kinds" }, Object.keys(KIND_ICON).map((k) => h("li", null, icon(KIND_ICON[k]), h("span", null, kindWord(k))))));
}

// -- audit or apply --------------------------------------------------------------------------------------------

export function modeCard(pid, mode, again) {
  const m = mode || { mode: "apply", said: "" };
  const said = h("p", { class: "small", "aria-live": "polite" }, m.said + (m.by ? " (set by " + m.by + " " + ago(m.at) + ")" : ""));
  const seg = h("div", { class: "seg amn-mode", role: "radiogroup", "aria-label": "Audit only, or apply", "data-control": "automations_mode" },
    [["audit", "Audit and trace only"], ["apply", "Enforce and apply"]].map(([v, label]) => {
      const b = h("button", { type: "button", role: "radio", class: "seg-b", "aria-checked": String(v === m.mode), "data-key": "amn-mode:" + v,
        "data-control": "automations_mode" }, label);
      b.addEventListener("click", () => act(seg, async () => {
        if (!needPerson() || v === m.mode) return;
        const out = await api("PUT", "/api/projects/" + enc(pid) + "/automations/mode", Object.assign({ mode: v }, signed()));
        say(out.mode.said + ".", "good");
        if (again) await again();
      }));
      return b;
    }));
  return card({ title: "What the automations may do here", icon: "shield", id: "amn-mode-card",
    info: "Audit and trace only: each automation here records what it would do and changes nothing. Health's scheduled checks only read, and keep running." }, seg, said);
}

export { titleOf };
