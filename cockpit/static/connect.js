/* Connected vs needed (kernel/connect_*.py, FR-CNX1; FB-0014): IT's one view of every connection the platform makes or
   reads and what each project needs connected. Used by the Integrations and data page (#/connections), a project's
   Integrations and data view (#/p/<pid>/itdata), Settings' lead card and the Runners page's machines.

     needsSection(view, o)    the strip of counts, the mode (audit only or apply), the matrix of every project
                              against what it needs (the swarm's agent columns beside it) and what is needed first,
                              grouped, each with its fix, its one-click setup or its Ask Rihma line
     connActions(x, o)        a connection's Test and Disconnect (or Turn off), and its who-wrote-it line
     openConnection(x, o)     a connection in the drill drawer: what it is, where it is kept, who wrote it (its ledger
                              record opens), its last test, Test and Disconnect
     settingsLead(box)        Settings' first card: the one line and Open
     machinesCard(o)          the machines list with reach, last test and when last reached, and the machines the
                              projects need (Runners)

   Every number and row opens its records; a missing thing says how it is fixed and offers the fix. Classes only
   (itdata.css), no inline styles. */

import { S, h, fill, icon, chip, api, act, say, signed, needPerson, button, ago, card, plural, enc, link, segmented } from "./core.js";
import { datum, pick } from "./words.js";
import { openAssistant, send as askRihma } from "./assistant.js";
import { openDrawer } from "./tracedrawer.js";
import { matrix, table as gridTable } from "./scorecard.js";
import { confirmFix } from "./fixes.js";
import { openTrail } from "./data_view.js";
// >>> conn: Test connection everywhere (FR-RCH2, FR-RCH3)
import { testAll } from "./conntest.js";
import { webhookSourcesCard } from "./feedback_sources.js";   // webhook sources, IT's, in the cockpit (FR-SIG1-AC-16)
// <<< conn

const TONE = { failing: "critical", look: "warning", not_measured: "nm", gap: "gap", ok: "good", na: "neutral",
  unavailable: "neutral", suggested: "suggested" };
const ICON = { failing: "x-circle", look: "eye", not_measured: "dashed", gap: "plus", ok: "check-circle", unavailable: "key", suggested: "sparkles" };
const TESTED = { passed: ["good", "check-circle", "Test passed"], failed: ["critical", "x-circle", "Test failed"],
  "never tested": ["nm", "dashed", "Never tested"], "nothing to measure": ["neutral", "dashed", "Nothing to measure"] };

function ask(q) { openAssistant(); askRihma(q); }
function askBtn(q, key) { return button(pick("Ask Rihma", "Ask"), { icon: "bot", kind: "small quiet", key, aria: "Ask Rihma: " + q, onclick: () => ask(q) }); }
function line(iconName, kids, cls) { return h("p", { class: "itd-line" + (cls ? " " + cls : "") }, icon(iconName), h("span", null, kids)); }
function testedChip(x) {
  const [t, i, w] = TESTED[x.tested] || ["neutral", "pulse", x.tested];
  return chip(t, i, w, { "data-tested": x.tested });
}

/* Who wrote it, when, and its ledger record as a button that opens the record and its trail. */
export function writtenLine(x) {
  const w = x.written || {};
  const rec = w.record ? h("button", { type: "button", class: "dv-link", "data-control": "record_trail", "data-key": "cn-rec:" + x.id,
    "aria-label": "Open the record " + w.record, onclick: () => openTrail(w.ledger, w.record) }, w.record) : null;
  return line("user", [datum(w.what || "set up"), w.by ? " by " + w.by : "", w.at ? " · " + ago(w.at) : "", rec ? " · " : null, rec], "muted");
}

async function post(path, body, again) {
  if (!needPerson()) return null;
  const out = await api("POST", path, Object.assign({}, body, signed()));
  say(out.said || "Done.", out.ok === false ? "warning" : "good");
  if (again) await again();
  return out;
}

function testBody(x, o) {
  const pid = o.project || (x.scope === "project" && x.projects.length ? x.projects[0] : null);
  return Object.assign({ item: x.id }, pid ? { project: pid } : {});
}

export function testButton(x, o) {
  const b = button("Test", { icon: "play", kind: "small", key: "cn-test:" + x.id, "data-control": "connect_test", aria: "Test " + x.label,
    onclick: () => act(b.parentElement, () => post("/api/connect/test", testBody(x, o), o.again)) });
  return b;
}

function disconnectButton(x, o) {
  const d = x.disconnect || {};
  if (!d.how || d.how === "turn_off") return null;
  const b = button(d.label || "Disconnect", { icon: "x", kind: "small", key: "cn-off:" + x.id, "data-control": "connect_disconnect",
    aria: (d.label || "Disconnect") + ": " + x.label, onclick: () => {
      if (b.parentElement.querySelector(".itd-off")) return;
      const ok = button("Yes, " + (d.label || "disconnect").toLowerCase(), { icon: "x", kind: "small danger", key: "cn-off-ok:" + x.id, "data-control": "connect_disconnect" });
      const box = h("div", { class: "itd-off" }, line("alert", datum(d.said)), ok, button("Cancel", { kind: "small quiet", onclick: () => box.remove() }));
      ok.addEventListener("click", () => act(box, () => post("/api/connect/disconnect", testBody(x, o), o.again)));
      b.parentElement.after(box);
    } });
  return b;
}

export function connActions(x, o) {
  return [testButton(x, o), disconnectButton(x, o)].filter(Boolean);
}

/* One connection in the drawer: what it is, where it is kept, who wrote it, its last test, and what to do. */
export function openConnection(x, o) {
  const w = x.written || {};
  const steps = [];
  if (w.at || w.by) steps.push({ icon: "user", text: (w.what || "set up") + (w.by ? " by " + w.by : ""), at: w.at, id: w.record, tone: "neutral" });
  if (x.health) steps.push({ icon: "pulse", text: (x.health.ok === true ? "Test passed" : x.health.ok === false ? "Test failed" : "Tested: nothing to measure")
    + (x.health.why ? ": " + x.health.why : ""), at: x.health.at, tone: x.health.ok === false ? "critical" : x.health.ok ? "good" : "neutral", current: true });
  const tests = Object.entries(x.role_tests || {});
  const actions = [{ label: "Test", icon: "play", kind: "primary", key: "cn-dt:" + x.id, control: "connect_test",
    onclick: (e, dr) => act(null, async () => { const out = await post("/api/connect/test", testBody(x, o), o.again); if (out) dr.close(); }) }];
  const d = x.disconnect || {};
  if (d.how && d.how !== "turn_off") {
    actions.push({ label: d.label || "Disconnect", icon: "x", key: "cn-dd:" + x.id, control: "connect_disconnect",
      onclick: (e, dr) => act(null, async () => { const out = await post("/api/connect/disconnect", testBody(x, o), o.again); if (out) dr.close(); }) });
  }
  if (w.record) actions.push({ label: "Open its record", icon: "layers", key: "cn-dr:" + x.id, control: "record_trail", onclick: () => openTrail(w.ledger, w.record) });
  if (x.open) actions.push({ label: x.kind === "signal" ? "Open on the Square" : "Open where it is set", icon: "arrow-right", href: x.open, key: "cn-do:" + x.id });
  openDrawer({ title: x.label, icon: "plug", sub: (o.kinds || {})[x.kind] || x.kind,
    state: { tone: (TESTED[x.tested] || ["neutral"])[0], icon: (TESTED[x.tested] || [null, "pulse"])[1], text: (TESTED[x.tested] || [0, 0, x.tested])[2] },
    what: [x.note, x.missing.length ? "To do: " + x.missing[0] : null].filter(Boolean).join(". "),
    source: (x.kept_in || []).length ? { path: x.kept_in[0], label: "Where it is kept" } : null,
    steps, stepsTitle: "Who set it up, and its last test",
    body: () => h("div", { class: "cn-facts" },
      h("dl", { class: "kv" },
        (x.kept_in || []).length > 1 ? h("div", null, h("dt", null, "Also kept in"), h("dd", null, x.kept_in.slice(1).map((k) => h("div", { class: "mono small" }, k)))) : null,
        x.credentials.length ? h("div", null, h("dt", null, "Credentials (names only)"), h("dd", null, x.credentials.map((c) => h("div", null, h("code", null, c.name), " · " + c.where + (c.set === false ? " · not set here" : ""))))) : null,
        h("div", null, h("dt", null, "Where it is"), h("dd", null, x.locality + (x.host ? " · " + x.host : ""))),
        x.projects.length ? h("div", null, h("dt", null, "Projects"), h("dd", null, x.projects.map((p) => h("a", { href: link(p, "itdata"), class: "cn-proj" }, titleOf(p))))) : null,
        tests.length ? h("div", null, h("dt", null, "Each role's last Test"), h("dd", null, tests.map(([r, t]) => h("div", { class: "small" },
          r.replace(/_/g, " ") + ": " + (t.ok ? "answered in " + t.latency_ms + " ms" : "failed: " + (t.error || "no answer")) + " · " + ago(t.at))))) : null,
        d.why_not ? h("div", null, h("dt", null, "Disconnect"), h("dd", null, datum(d.why_not))) : null),
      x.health && x.health.ok === false && (x.health.fix || []).length ? h("ol", { class: "small" }, x.health.fix.map((s) => h("li", null, datum(s)))) : null),
    record: { id: x.id, kind: x.kind, written: x.written, kept_in: x.kept_in, health: x.health, test: x.test, disconnect: x.disconnect },
    recordId: x.id, actions });
}

function titleOf(pid) {
  const p = (S.projects || []).find((x) => x.id === pid);
  return p && p.title ? p.title : pid;
}

// -- the needs ------------------------------------------------------------------------------------------------------

function counts(view) {
  const s = view.summary;
  const tile = (n, label, tone, key, onclick) => h("li", { class: "cn-tile t-" + tone },
    h("button", { type: "button", class: "cn-tile-b", "data-key": "cn-kpi:" + key, "aria-label": label + ": " + n + ". Show them", onclick },
      h("span", { class: "cn-tile-n" }, String(n)), h("span", { class: "cn-tile-l" }, label)));
  const go = (sel) => () => { const el = document.querySelector(sel); if (el) { el.scrollIntoView({ block: "start" }); el.focus({ preventScroll: true }); } };
  return h("ul", { class: "plain cn-tiles", "aria-label": "Connections at a glance" },
    tile(s.on, pick("Working", "On"), "good", "on", go("#itd-conns-h")),
    tile(s.failing.length, "Failing", s.failing.length ? "critical" : "neutral", "failing", go("#itd-conns-h")),
    tile(s.untested.length, "Never tested", s.untested.length ? "nm" : "neutral", "untested", go("#itd-conns-h")),
    tile(s.needed, plural(s.needed_projects, "project") + (s.needed_projects === 1 ? " needs" : " need"), s.needed ? "warning" : "good", "needed", go("#cn-needs-h")));
}

function modeSwitch(view, o) {
  const seg = segmented("cn-mode", [["apply", "Apply: Rihma offers fixes", "sparkles"], ["audit", "Audit only: trace, fix nothing", "eye"]], view.mode, (v) => {
    act(seg, async () => {
      if (!needPerson()) return;
      const out = await api("PUT", "/api/connect/mode", Object.assign({ mode: v }, o.project ? { project: o.project } : {}, signed()));
      say(out.said, "good");
      if (o.again) await o.again();
    });
  }, { label: "Connections: audit only or apply" });
  return h("div", { class: "cn-mode", "data-control": "connect_mode" }, h("span", { class: "small muted" }, o.project ? "This project:" : "Every project:"), seg);
}

function cellDrawer(c, row, col, o) {
  const swarm = col.key.startsWith("swarm_");
  const actions = [];
  if (c.fix) actions.push({ label: "Fix it", icon: "sparkles", kind: "primary", key: "cn-cfix", control: "fixes_apply", onclick: (e, dr) => { dr.close(); applyFix(c.fix, [row.project], o); } });
  if (c.evidence_href) actions.push({ label: swarm ? "Open the Agent swarm" : "Open where it shows", icon: "arrow-right", href: c.evidence_href, key: "cn-cev" });
  actions.push({ label: "Ask Rihma about it", icon: "bot", key: "cn-cask", onclick: (e, dr) => { dr.close(); ask("What is not connected in " + row.title + "?"); } });
  openDrawer({ title: col.label + " · " + row.title, icon: ICON[c.state] || "plug",
    state: { tone: TONE[c.state] || "neutral", icon: ICON[c.state] || null, text: c.label },
    what: c.why, sub: swarm ? "measured by the Agent swarm" : "what it needs connected, now", actions,
    body: () => h("p", { class: "small muted" }, c.fix ? "Rihma can fix it: Fix it asks you to confirm, signed, and records it in the project's ledger."
      : c.state === "ok" || c.state === "na" ? "Nothing to do here."
        : o.mode === "audit" ? "Audit only: Rihma traces it and offers no fix. Switch to Apply to have the fix offered."
          : "The sentence above says how; Ask Rihma about it proposes what Rihma can do for you, and says what only you can."),
    record: c, recordId: row.project + " · " + col.key });
}

async function applyFix(fid, pids, o) {
  try {
    const got = await api("GET", "/api/fixes" + (pids.length === 1 ? "?project=" + enc(pids[0]) : ""));
    const fix = (got.fixes || []).find((f) => f.id === fid);
    if (!fix) { say("That fix is not offered now: it may be done already. Refresh to see.", "warning"); return; }
    confirmFix(fix, pids.filter((p) => fix.projects.includes(p)).length ? pids.filter((p) => fix.projects.includes(p)) : fix.projects, () => o.again && o.again());
  } catch (e) { say(e.message, "warning"); }
}

/* The one-click setups beside the ranked fixes: this computer runs a CI runner; use the local model; test every role. */
function groupActions(g, view, o) {
  const pids = g.projects.map((p) => p.project);
  const out = [];
  if (g.fix) {
    out.push(button(pids.length > 1 ? "Fix on " + pids.length + " projects" : "Fix it", { icon: "sparkles", kind: "small primary", key: "cn-gfix:" + g.fix,
      "data-control": "fixes_apply", onclick: () => applyFix(g.fix, pids, o) }));
  }
  // audit only: no fix and no one-click setup either, only the question
  if (view.mode === "audit") return [askBtn("How do I fix " + g.label + " (" + g.column_label + ")?", "cn-gask:" + g.column + ":" + g.label)];
  const hp = view.helpers || {};
  if (g.column === "where" && g.label === "CI runner unknown") {
    (hp.runners || []).filter((r) => pids.includes(r.project)).forEach((r) => {
      const b = button("This computer runs " + r.label, { icon: "monitor", kind: "small primary", key: "cn-runner:" + r.project + ":" + r.label, "data-control": "connect_machine",
        aria: "This computer (" + hp.this_machine.host + ") runs the CI runner " + r.label, onclick: () => act(b.parentElement, () => post("/api/connect/machine",
          { project: r.project, name: hp.this_machine.machine || hp.this_machine.host, reach: "hand", labels: r.label }, o.again)) });
      out.push(b);
    });
    // another machine is added where the machines list is kept (Settings, Machines), with the runner label
    out.push(h("a", { class: "btn small", href: "#/settings", "data-key": "cn-runner-other", "aria-label": "Another machine runs it: add it in Settings, Machines, with the runner label" },
      icon("server"), h("span", { class: "lbl" }, "Another machine")));
  }
  if (g.column === "models" && /blocked$/.test(g.label) && hp.local_offer) {
    const lo = hp.local_offer;
    const roles = lo.roles.map((r) => r.replace(/_/g, " ")).join(", ");
    // It changes Models setup for every project, not only the confidential ones: said, and confirmed, first.
    const b = button("Use my local model for these roles", { icon: "cpu", kind: "small primary", key: "cn-local", "data-control": "use_local_model",
      aria: "Point " + roles + " at " + lo.model, onclick: () => {
        if (b.parentElement.querySelector(".itd-off")) return;
        const ok = button("Yes, use " + lo.model, { icon: "cpu", kind: "small primary", key: "cn-local-ok", "data-control": "use_local_model" });
        const left = Object.entries(lo.left || {}).map(([r, why]) => " The " + r.replace(/_/g, " ") + " stays: " + why + ".").join("");
        const box = h("div", { class: "itd-off" }, line("alert", datum("Points the " + roles + " at " + lo.model + " on " + lo.host
          + " in Models setup, for every project, not only the confidential ones." + left)), ok, button("Cancel", { kind: "small quiet", onclick: () => box.remove() }));
        ok.addEventListener("click", () => act(box, async () => {
          if (!needPerson()) return;
          await api("POST", "/api/models/use-local", signed());
          say("The " + roles + " use " + lo.model + " now.", "good");
          if (o.again) await o.again();
        }));
        b.parentElement.after(box);
      } });
    out.push(b);
  }
  if (g.column === "models" && g.state !== "failing" && !/blocked$/.test(g.label)) {
    const models = view.items.filter((x) => x.kind === "model" && x.tested !== "passed" && x.tested !== "a fallback only");
    if (models.length) {
      const b = button("Test every role", { icon: "play", kind: "small primary", key: "cn-test-models", "data-control": "connect_test",
        onclick: () => act(b.parentElement, async () => { for (const x of models) await post("/api/connect/test", { item: x.id }, null); if (o.again) await o.again(); }) });
      out.push(b);
    }
  }
  if (!out.length || g.state === "failing") out.push(askBtn("How do I fix " + g.label + " (" + g.column_label + ")?", "cn-gask:" + g.column + ":" + g.label));
  return out;
}

function groupRow(g, view, o) {
  const list = h("ul", { class: "plain cn-gprojects", hidden: true }, g.projects.map((p) => h("li", null,
    h("button", { type: "button", class: "dv-row", "data-key": "cn-need:" + p.project + ":" + g.column, "aria-label": titleOf(p.project) + ": " + p.why + ". Open it",
      // each project's own label and reason (22 can't hear on one, 1 on another), never the group's
      onclick: () => cellDrawer(Object.assign({}, g, { why: p.why, label: p.label || g.label, state: p.state || g.state, evidence_href: p.evidence_href }),
        { project: p.project, title: p.title }, { key: g.column, label: g.column_label }, o) },
    h("b", null, p.title), " ", p.label && p.label !== g.label ? [chip(TONE[p.state] || "neutral", null, p.label), " "] : null, h("span", { class: "small muted" }, datum(p.why))))));
  const more = button(plural(g.projects.length, "project"), { icon: "chevron-down", kind: "small quiet", key: "cn-gmore:" + g.column + ":" + g.label,
    expanded: "false", aria: "Show the " + plural(g.projects.length, "project"), onclick: () => { list.hidden = !list.hidden; more.setAttribute("aria-expanded", String(!list.hidden)); } });
  return h("li", { class: "cn-group s-" + g.state, "data-key": "cn-group:" + g.column + ":" + g.label },
    h("div", { class: "itd-top" }, h("span", null, chip(TONE[g.state] || "neutral", ICON[g.state] || null, g.label), " ", h("b", null, g.column_label)), more),
    h("p", { class: "small" }, datum(g.why)), list, h("div", { class: "itd-acts" }, groupActions(g, view, o)));
}

export function needsSection(view, o0) {
  const o = Object.assign({}, o0, { mode: view.mode });
  const g = view.grid;
  const groups = view.summary.groups;
  const grid = matrix(g, { title: o.project ? "This project" : "Project", control: null, rowHref: (r) => link(r.project, "itdata"),
    onCell: (c, row, col) => cellDrawer(c, row, col, o), empty: "No project yet: bring one in, and what it needs connected shows here." });
  const needs = groups.length ? h("ol", { class: "plain cn-groups" }, groups.map((x) => groupRow(x, view, o)))
    : h("p", { class: "note good", "data-key": "cn-all-good" }, icon("check-circle"), h("span", null, o.project ? "This project has what it needs connected." : "Every project has what it needs connected."));
  return [h("div", { class: "cn-head" }, counts(view), modeSwitch(view, o)),
    card({ title: pick("What is connected, and what is needed", "Connected vs needed"), icon: "plug", id: "cn-matrix", dataId: "cn-matrix",
      info: "One row per project, one column per thing it needs connected; Claude Code and Cursor are the Agent swarm's own measure. Press a cell for its reason, its evidence and its fix." },
    grid,
    h("details", { class: "dv-twin" }, h("summary", null, "As a table"), gridTable(g))),
    card({ title: "Needed first", icon: "sparkles", id: "cn-needs", dataId: "cn-needs", info: "What is needed and not there, the most serious first, grouped by what fixes it. Fix it applies Rihma's fix on your confirmation; one only a person can do says how." },
      view.mode === "audit" ? h("p", { class: "note" }, icon("eye"), h("span", null, "Audit only: Rihma traces what is missing and offers no fix. Switch to Apply above to have the fixes offered.")) : null,
      needs),
    // >>> conn: what is typed for the project that the inventory above does not test, each tested here (FR-RCH3)
    o.project ? card({ title: "Also typed for this project", icon: "plug", id: "cn-typed", dataId: "cn-typed",
      info: "Its upstream when it is not on GitHub, where it runs, its checks' addresses and endpoints, and the folders it is made of. Each test is read-only; the value is read on this computer, never sent from the page." },
    testAll(o.project)) : null,
    // <<< conn
    // >>> square-signals-tools: the doorbells other systems ring, platform-wide, bound per project (FR-SIG1-AC-16)
    o.project ? null : webhookSourcesCard(),
    // <<< square-signals-tools
  ];
}

// -- Settings' lead card --------------------------------------------------------------------------------------------

export function settingsLead() {
  const box = h("div", { "data-key": "set-connect" }, h("p", { class: "muted small", role: "status" }, "Reading what is connected and what is needed…"));
  api("GET", "/api/connect").then((v) => {
    const first = v.summary.groups.slice(0, 3);
    fill(box, h("p", { class: "itd-sum" }, datum(v.summary.line)),
      // each need opens the IT view at what is needed first, where it is fixed
      first.length ? h("ul", { class: "plain cn-lead" }, first.map((g) => h("li", null, h("a", { href: "#/connections", class: "dv-link", "data-key": "set-connect-need:" + g.column + ":" + g.label,
        "aria-label": g.label + ", " + g.column_label + ", on " + plural(g.projects.length, "project") + ": open what is needed" },
      chip(TONE[g.state] || "neutral", ICON[g.state] || null, g.label), " ", h("span", null, g.column_label + " · " + plural(g.projects.length, "project")))))) : null);
  }).catch((e) => fill(box, h("p", { class: "note warning" }, icon("alert"), h("span", null, "Not read: " + e.message))));
  return card({ title: pick("Connections: what is connected and what is needed", "Connections and IT data"), icon: "plug", id: "set-connect-card",
    tools: [h("a", { href: "#/connections", class: "btn small primary", "data-key": "set:connections" }, icon("plug"), h("span", { class: "lbl" }, "Open"))] }, box);
}

// -- the machines (Runners) -----------------------------------------------------------------------------------------

function machineRow(x, o) {
  const h0 = x.health;
  return h("li", { class: "itd-card", "data-state": x.state, "data-key": "cn-machine:" + x.machine },
    h("div", { class: "itd-top" }, h("button", { type: "button", class: "dv-link itd-label", "aria-label": "Open " + x.label, onclick: () => openConnection(x, o) }, x.label), testedChip(x)),
    h("div", { class: "itd-chips" }, chip("neutral", "monitor", x.os), x.aliases.length ? chip("neutral", "link", "also " + x.aliases.join(", ")) : null,
      x.labels.length ? chip("neutral", "layers", pick("runs the automatic checks: ", "CI runner ") + x.labels.join(", ")) : null, x.agents.length ? chip("neutral", "bot", x.agents.join(", ")) : null),
    line("pulse", h0 ? [(h0.ok ? "Reached " : h0.ok === false ? "Not reached " : "Tested ") + ago(h0.at) + ": ", datum(h0.why)]
      : x.reach === "hand" ? "Reached by hand: nothing connects to it, so there is nothing to test." : "Never tested: press Test.", h0 && h0.ok === false ? "bad" : null),
    writtenLine(x), h("div", { class: "itd-acts" }, connActions(x, o)));
}

export function machinesCard() {
  const box = h("div", { "data-key": "cn-machines" }, h("p", { class: "muted small", role: "status" }, "Reading the machines and what the projects need…"));
  const draw = () => api("GET", "/api/connect").then((v) => {
    const o = { again: draw, kinds: v.kinds };
    const ms = v.items.filter((x) => x.kind === "machine");
    const needs = v.summary.groups.filter((g) => g.column === "where");
    fill(box, h("p", { class: "small" }, ms.length ? plural(ms.length, "machine") + " in the list." : "No machine in the list yet."),
      ms.length ? h("ul", { class: "itd-grid" }, ms.map((x) => machineRow(x, o))) : null,
      needs.length ? h("div", null, h("h4", null, "What your projects need"), h("ol", { class: "plain cn-groups" }, needs.map((g) => groupRow(g, v, o))))
        : h("p", { class: "small muted" }, pick("Every project's code, and the machines its automatic checks run on, are known.",
          "Every project's code and CI runners are on a known machine.")));
  }).catch((e) => fill(box, h("p", { class: "note warning" }, icon("alert"), h("span", null, "Not read: " + e.message))));
  draw();
  return card({ title: "Machines", icon: "server", id: "rn-machines",
    info: "Rihmasto's one list of machines: how each is reached, its other names and CI runner labels, its last test and when it was last reached; and the machines your projects' code and CI runners need." }, box);
}

