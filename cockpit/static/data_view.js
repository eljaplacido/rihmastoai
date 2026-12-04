/* Data and context (FR-DAT1; FB-0018, FB-0014): every table row and number drills to its records.

   The Data and context page (#/data): Rihma's suggestions for the data area; where each project's knowledge comes
   from and how fresh it is (the scorecard's data area, one row per project, one column per source); what the home
   keeps (stores as ranked bars); whether each project's record of events holds (with its last two weeks); the
   incidents; Context health; and the clean-up. Each card starts with one sentence of what it tells and what to do,
   built by the kernel from its own numbers.

   A project's Context view uses the same pieces: its sources as rows that open the drawer, and its records' counts
   as buttons that open the list behind them, each row of which opens the record and its trail.

   Every drill opens the one drawer of the chart kit (tracedrawer.js): what it is, the file it lives in, the ledger
   steps with who acted, the record itself (custody-safe) and the actions (read it again, signed; map its own
   plans; open where it is used). Classes only (the CSP): context.css. */

import { S, h, fill, icon, chip, button, api, enc, say, needPerson, signed, num, card, plural, link, personaLabel } from "./core.js";
import { sparkline, dataTable } from "./charts.js";
import { openDrawer } from "./tracedrawer.js";
import { matrix, table as gridTable } from "./scorecard.js";
import { fixesPanel } from "./fixes.js";
import { pick, datum, localDateTime } from "./words.js";
import { coverageCard } from "./data_coverage.js";   // what each project's agents know (FR-CTX2-AC-4)
import { confirmReread } from "./data_reread.js";      // Read again, confirmed first (FR-DAT2-AC-1)
import { budgetsCard } from "./data_budgets.js";       // stores against their budgets (FR-DAT2-AC-4)

const TONE = { ok: "good", look: "warning", gap: "neutral", failing: "critical", not_measured: "nm", na: "neutral" };
const ICON = { ok: "check-circle", look: "eye", gap: "plus", failing: "x-circle", not_measured: "dashed", na: "" };
const SYNC = { "data-control": "data_sync" };   // "Sync its code": the repository's own button (FR-DAT1)
const LEVEL = { high: ["good", "fresh: read within a day"], medium: ["info", "recent: read within a week"],
  low: ["warning", "old: read more than a week ago"], none: ["neutral", "never read"] };

export function kb(bytes) {
  if (bytes === null || bytes === undefined) return "-";
  if (bytes < 1024) return bytes + " B";
  if (bytes < 1048576) return (bytes / 1024).toFixed(1) + " KB";
  if (bytes < 1073741824) return (bytes / 1048576).toFixed(1) + " MB";
  return (bytes / 1073741824).toFixed(1) + " GB";
}

/* The sentence a card starts with: what it tells, what to do, and why it matters for the persona (FR-DAT1-AC-9). */
export function lede(ex) {
  if (!ex) return null;
  return h("div", { class: "dv-lede" }, h("p", { class: "dv-tells" }, datum(ex.tells)),
    ex.do ? h("p", { class: "dv-do" }, icon("arrow-right"), " ", datum(ex.do)) : null,
    ex.why ? h("p", { class: "dv-why" }, icon("user"), " For you as " + personaLabel(ex.persona || S.persona) + ": ", datum(ex.why)) : null);
}

/* A number that opens the records behind it: a quiet button, never bare text. */
export function drillNum(n, label, onclick, key) {
  return h("button", { type: "button", class: "dv-num", "data-control": "record_trail", "data-key": key || null,
    "aria-label": label + ": " + num(n) + ". Open the records", onclick }, num(n));
}

function whoSaid(w) {
  if (!w || typeof w !== "object") return "";
  return w.name ? " · " + w.name + (w.persona ? " (" + String(w.persona).replace(/_/g, " ") + ")" : "") : "";
}

function stepsOf(pid, trail) {
  return (trail || []).map((s) => ({ icon: "layers", text: (s.what || String(s.kind || "").replace(/_/g, " ")) + whoSaid(s.who),
    at: s.at, id: "L-" + s.seq, tone: null, href: null })).reverse();
}

function stepList(pid, trail) {
  if (!trail || !trail.length) return null;
  return h("ol", { class: "plain dv-trail" }, trail.slice().reverse().map((s) => h("li", null,
    h("button", { type: "button", class: "dv-link", "data-control": "record_trail", "aria-label": "Open ledger record L-" + s.seq,
      onclick: () => openTrail(pid, "L-" + s.seq) }, "L-" + s.seq), " ",
    h("span", null, datum(s.what || String(s.kind || "").replace(/_/g, " ")), whoSaid(s.who)),
    s.at ? h("small", { class: "muted" }, " · " + localDateTime(s.at)) : null)));
}

/* Run a signed request from the drawer, then say what happened and redraw what opened it. */
async function signedPost(path, body, done) {
  if (!needPerson()) return;
  try {
    const out = await api("POST", path, Object.assign({}, body || {}, signed()));
    say(out && out.said ? out.said : "Done.", (out && out.tone) || "good");      // a sync not measured warns
    if (done) done(out);
  } catch (e) { say("Not done: " + e.message, "warning"); }
}

function stateChip(row) {
  return chip(TONE[row.state] || "neutral", ICON[row.state] || null, row.cell, { title: (LEVEL[row.level] || LEVEL.none)[1] });
}

/* One source of one project, in the drawer. */
export function openSource(pid, sid, after) {
  return openDrawer({ title: "Reading the source…", icon: "folder", load: async () => {
    const d = await api("GET", "/api/projects/" + enc(pid) + "/data/source?source=" + enc(sid));
    const r = d.source;
    const actions = [];
    if (r.reread) {
      actions.push({ label: r.reread.label, icon: "refresh", kind: "primary", key: "dv-reread:" + sid,
        control: r.reread.op === "sync_upstream" ? SYNC["data-control"] : r.reread.control,
        onclick: (e, dr) => (r.reread.op === "sync_upstream" ? signedPost(r.reread.path, {}, () => { dr.close(); if (after) after(); })
          : confirmReread(r, () => { dr.close(); if (after) after(); })) });
    }
    const props = d.proposals;
    const body = () => h("div", { class: "dv-facts" },
      h("dl", { class: "kv" },
        h("div", null, h("dt", null, "Holds"), h("dd", null, datum(r.detail))),
        h("div", null, h("dt", null, "Read"), h("dd", null, r.at ? localDateTime(r.at) + " (" + r.age_said + ")" : "never")),
        h("div", null, h("dt", null, "Freshness"), h("dd", null, chip((LEVEL[r.level] || LEVEL.none)[0], null, (LEVEL[r.level] || LEVEL.none)[1]))),
        r.behind ? h("div", null, h("dt", null, "Behind"), h("dd", null, datum(r.behind))) : null,
        d.drift ? h("div", null, h("dt", null, "Since read"), h("dd", null, datum(d.drift))) : null,
        r.fix ? h("div", null, h("dt", null, "Rihma suggests"), h("dd", null, r.reread ? r.reread.label + " (the button below), or apply it to every project it fits from Rihma suggests." : "see Rihma suggests")) : null),
      props ? h("div", { class: "dv-props" }, h("h4", null, "What Rihma finds to map"),
        props.items.length ? h("ul", { class: "plain dv-list" }, props.items.map((p) => h("li", null,
          h("span", null, datum(p.label || p.kind)), p.glob ? h("code", null, " " + p.glob) : null, " ",
          button("Map it", { icon: "plus", kind: "small", key: "dv-map:" + p.key, control: "sources_map",
            onclick: () => signedPost("/api/projects/" + enc(pid) + "/sources/map", { key: p.key }, () => openSource(pid, sid, after)) }))))
          : h("p", { class: "muted small" }, datum("Nothing to map: " + props.why))) : null,
      h("h4", null, "Who read it, and when"),
      stepList(pid, d.trail) || h("p", { class: "muted small" }, "No reading of it is recorded yet."));
    actions.push({ label: "Open the project's Context", icon: "arrow-right", href: link(pid, "context"), key: "dv-ctx:" + sid });
    return { title: pick(r.plain, r.label) + " · " + d.title,
      state: { tone: TONE[r.state] || "neutral", icon: ICON[r.state] || null, text: r.cell }, what: r.why,
      source: d.file ? { path: "projects/" + pid + "/" + d.file, label: "Where it is kept" } : null,
      body, record: d.record, recordId: d.file || null, actions };
  } });
}

/* One record by its id, with its trail. */
export function openTrail(pid, ref) {
  return openDrawer({ title: ref, icon: "layers", load: async () => {
    const d = await api("GET", "/api/projects/" + enc(pid) + "/trail?ref=" + enc(ref));
    const fx = d.fix || {};
    const first = fx.none || !fx.label ? [] : [fx.path ? { label: fx.label, icon: "sparkles", kind: "primary", key: "dv-fix:" + ref, control: "record_fix",
      onclick: (e, dr) => signedPost(fx.path, fx.args || {}, () => { dr.close(); openTrail(pid, ref); }) }
      : { label: fx.label, icon: "sparkles", kind: "primary", href: fx.href, key: "dv-fix:" + ref, control: fx.control || "record_fix" }];
    return { title: ref + " · " + d.kind, sub: d.state ? "state: " + d.state : null, what: d.title,
      body: () => h("div", { class: "dv-facts", "data-control": "record_fix" }, h("h4", null, "What fixes it"),
        h("p", { class: "small" + (fx.none ? " muted" : "") }, datum(fx.none || fx.why || "Nothing to fix here."))),
      source: { path: "projects/" + pid + "/" + d.file + (d.line ? ":" + d.line : ""), label: "Where it is kept" },
      steps: stepsOf(pid, d.trail), stepsTitle: plural((d.trail || []).length, "step") + " in the record of events",
      record: d.record, recordId: ref, recordOpen: !(d.trail || []).length,
      actions: [...first, { label: "Ask Rihma about it", icon: "bot", key: "dv-ask:" + ref, onclick: (e, dr) => askAbout(dr, "trace " + ref) },
        { label: "See it in the graph", icon: "graph", href: link(pid, "graph") + "?focus=" + enc(ref), key: "dv-graph:" + ref }] };
  } });
}

async function askAbout(dr, q) {
  dr.close();
  const a = await import("./assistant.js");
  a.openAssistant();
  a.send(q);
}

/* The records behind a count, as a list whose every row opens its record. */
export function openRecords(pid, kind, state, label) {
  return openDrawer({ title: label, icon: "layers", load: async () => {
    const d = await api("GET", "/api/projects/" + enc(pid) + "/records?kind=" + enc(kind) + (state ? "&state=" + enc(state) : ""));
    const rows = d.rows.slice().reverse();
    return { title: label + " · " + num(d.count), sub: "projects/" + pid + "/" + d.file,
      what: d.count ? "Newest first. Press one to see its record and every step that names it." : "None recorded yet.",
      source: { path: "projects/" + pid + "/" + d.file, label: "Where they are kept" },
      body: () => h("ul", { class: "plain dv-rows" }, rows.map((r) => h("li", null,
        h("button", { type: "button", class: "dv-row", "data-control": "record_trail", "data-key": "dv-rec:" + r.ref,
          "aria-label": "Open " + r.ref, onclick: () => openTrail(pid, r.ref) },
        h("b", null, r.ref), " ", h("span", { class: "dv-row-t" }, datum(r.title)), r.state ? chip("neutral", null, r.state) : null)))) };
  } });
}

// -- a project's Context view: its sources, and its records' counts ----------------------------------------------

export function sourcesCard(pid, redraw) {
  const box = h("div", { "data-control": "data_sources" }, h("p", { class: "muted small", role: "status" }, "Reading where its knowledge comes from…"));
  api("GET", "/api/projects/" + enc(pid) + "/data/sources?persona=" + enc(S.persona || "")).then((d) => {
    fill(box, lede(d), h("ul", { class: "plain dv-src" }, d.sources.map((r) => h("li", null,
      h("button", { type: "button", class: "dv-row", "data-key": "dv-src:" + r.id, "data-source": r.id,
        "aria-label": pick(r.plain, r.label) + ": " + r.cell + ". Open its record and trail", onclick: () => openSource(pid, r.id, redraw) },
      h("span", { class: "dv-src-t" }, h("b", null, pick(r.plain, r.label)), h("small", { class: "muted" }, datum(r.detail))),
      h("span", { class: "dv-src-s" }, stateChip(r), r.at ? h("small", { class: "muted" }, r.age_said) : null))))));
  }).catch((e) => fill(box, h("p", { class: "note critical" }, e.message)));
  return card({ title: pick("Where its knowledge comes from", "Sources and freshness"), icon: "folder", id: "dv-sources",
    info: "Each source Rihma's knowledge of this project rests on: what it holds, when it was read, and whether the code moved on since. Press one for its record, its file and who read it." }, box);
}

export function recordsList(pid, m) {
  const counts = (o) => Object.entries(o || {});
  const kindBtn = (kind, state, n, label) => drillNum(n, label, () => openRecords(pid, kind, state, label), "dv-n:" + kind + ":" + (state || ""));
  const line = (dt, ...dd) => h("div", null, h("dt", null, dt), h("dd", null, dd));
  const r = m.records;
  return h("dl", { class: "kv dv-counts" },
    line("Questions", counts(r.questions).length ? counts(r.questions).map(([s, n]) => [kindBtn("questions", s, n, "Questions " + s), " " + s.replace(/_/g, " ") + " "]) : "none"),
    line("Assumptions", counts(r.assumptions).length ? counts(r.assumptions).map(([s, n]) => [kindBtn("assumptions", s, n, "Assumptions " + s), " " + s + " "]) : "none",
      r.assumptions_overdue ? " · " + r.assumptions_overdue + " overdue" : null),
    line("Decisions", kindBtn("decisions", null, r.decisions.total, "Decisions"), r.decisions.stale ? [" · ", kindBtn("decisions", "stale", r.decisions.stale, "Decisions to give again"), " to give again"] : null),
    line("Cards", kindBtn("cards", null, counts(r.cards.open).reduce((a, [, n]) => a + n, 0) + (r.cards.decided || 0), "Cards"), " (" + counts(r.cards.open).reduce((a, [, n]) => a + n, 0) + " open)"),
    line(pick("Requirements", "Spec requirements"), m.spec.present ? kindBtn("requirements", null, m.spec.requirements, "Requirements") : "not written yet",
      m.spec.superseded && m.spec.superseded.length ? " · " + plural(m.spec.superseded.length, "earlier version") : null),
    line("Tasks", m.contract.present ? kindBtn("tasks", null, m.contract.tasks, "Tasks") : "none yet"));
}

// -- the Data and context page -----------------------------------------------------------------------------------

function sourcesGrid(d) {
  const lv = d.levels || {};
  const tiles = h("ul", { class: "plain dv-tiles", "aria-label": "Projects by freshness" },
    [["high", "Fresh today"], ["medium", "Read this week"], ["low", "Older than a week"], ["none", "Something never read"]].map(([k, label]) =>
      h("li", { class: "dv-tile t-" + k }, h("span", { class: "dv-tile-n" }, String(lv[k] || 0)), h("span", { class: "dv-tile-l" }, label))));
  const grid = matrix(d.grid, { title: "Project", control: "data_sources", rowHref: (r) => link(r.project, "context"),
    onCell: (c, row, col) => openSource(row.project, col.key, () => renderDataAgain()),
    empty: "No project yet: bring one in, and where its knowledge comes from shows here." });
  return card({ title: pick("Where each project's knowledge comes from", "Sources and freshness"), icon: "folder", id: "dv-grid",
    info: "One row per project, one column per source. Fresh: read within a day; recent: within a week; old: more than a week ago; never read. Behind: the code moved on after it was read. Press a cell for its record, its file and who read it, and to read it again." },
  h("div", { "data-control": "data_sources" }, lede(d), tiles, grid,
    h("details", { class: "dv-twin" }, h("summary", null, "As a table"), gridTable(d.grid))));
}

let rerender = null;
function renderDataAgain() { if (rerender) rerender(); }

function storeBars(d) {
  const rows = d.stores.slice().sort((a, b) => b.bytes - a.bytes);
  const max = Math.max(1, ...rows.map((r) => r.bytes));
  return h("ul", { class: "plain dv-bars", "data-control": "data_store_open" }, rows.map((r) => h("li", null,
    h("button", { type: "button", class: "dv-bar-b", "data-key": "dv-store:" + r.store, "data-store": r.store,
      "aria-label": r.label + ": " + kb(r.bytes) + ". Open what it holds", onclick: () => openStore(r.store) },
    h("span", { class: "dv-bar-l" }, r.unnamed ? icon("alert") : null, datum(r.label), r.outside ? h("small", { class: "muted" }, " outside the home") : null),
    h("span", { class: "dv-track" }, r.bytes ? h("span", { class: "dv-fill" + (r.unnamed ? " warn" : ""), style: { width: Math.max(0.8, r.bytes / max * 100) + "%" } }) : null),
    h("span", { class: "dv-bar-v" }, kb(r.bytes))))));
}

export function openStore(store) {
  return openDrawer({ title: store, icon: "server", load: async () => {
    const d = await api("GET", "/api/data/store?store=" + enc(store));
    const max = Math.max(1, ...d.entries.map((e) => e.bytes));
    const actions = d.href ? [{ label: d.store === "heal" ? "Open Incidents" : "Open the projects", icon: "arrow-right", href: d.href, key: "dv-store-go" }] : [];
    return { title: d.label, sub: d.outside ? "outside the home" : d.store, what: d.said,
      state: d.unnamed ? { tone: "warning", icon: "alert", text: "not named yet" } : null,
      body: () => h("div", { class: "dv-facts" },
        d.custody ? h("p", { class: "small" }, icon("shield"), " Sizes only: what is held here never leaves its custody.") : null,
        d.entries.length ? h("ul", { class: "plain dv-bars" }, d.entries.map((e) => h("li", null,
          h(e.href ? "a" : "span", { class: "dv-bar-b", href: e.href || null },
            h("span", { class: "dv-bar-l" }, h("span", null, datum(e.title || e.name))),
            h("span", { class: "dv-track" }, e.bytes ? h("span", { class: "dv-fill", style: { width: Math.max(0.8, e.bytes / max * 100) + "%" } }) : null),
            h("span", { class: "dv-bar-v" }, kb(e.bytes)))))) : null,
        d.more ? h("p", { class: "muted small" }, d.more + " smaller entries not shown.") : null,
        h("h4", null, "Can be cleaned now"),
        d.cleanable.length ? h("ul", { class: "plain dv-list" }, d.cleanable.map((c) => h("li", { class: "small" },
          h("code", null, c.path), " · " + kb(c.bytes) + " · ", datum(c.why)))) : h("p", { class: "muted small" }, "Nothing here can go safely now.")),
      actions };
  } });
}

export function openLedger(pid, title) {
  return openDrawer({ title, icon: "layers", load: async () => {
    const d = await api("GET", "/api/projects/" + enc(pid) + "/ledger/recent?limit=20");
    const l = d.ledger;
    return { title: d.title, sub: "projects/" + pid + "/ledger.jsonl",
      state: l.intact ? { tone: "good", icon: "check-circle", text: "intact" } : { tone: "critical", icon: "x-circle", text: "broken at " + l.broken_seq },
      what: num(l.records) + " records, " + kb(l.bytes) + (l.last ? ", the latest " + localDateTime(l.last) : "") + ". Its latest 20, newest first:",
      source: { path: "projects/" + pid + "/ledger.jsonl", label: "Where it is kept" },
      steps: stepsOf(pid, d.records.slice().reverse()), stepsTitle: "Latest records",
      body: () => h("p", { class: "small muted" }, "Press a record's id on the project's Context view to see everything that names it."),
      actions: [{ label: pick("Open its history", "Open its ledger"), icon: "arrow-right", href: link(pid, "ledger"), key: "dv-led:" + pid }] };
  } });
}

function ledgersCard(d) {
  const ex = d.explain.ledgers;
  const rows = d.ledgers.slice().sort((a, b) => (a.archived - b.archived) || (b.records - a.records));
  return card({ title: pick("Each project's record of events", "Ledgers"), icon: "layers", id: "data-ledgers",
    info: "Every project's record of events, its chain checked now, with how many records each of the last 14 days holds. Press a row for its latest records." },
  lede(ex),
  h("ul", { class: "plain dv-ledgers", "data-control": "data_ledgers" }, rows.map((l) => h("li", null,
    h("button", { type: "button", class: "dv-row", "data-key": "dv-ledger:" + (l.project || l.ledger), disabled: l.project ? null : true,
      "aria-label": (l.title || l.ledger) + ": " + num(l.records) + " records, " + (l.intact ? "intact" : "broken") + ". Open its latest records",
      onclick: () => l.project && openLedger(l.project, l.title || l.project) },
    h("span", { class: "dv-src-t" }, h("b", null, datum(l.title || l.ledger)), l.archived ? h("small", { class: "muted" }, "archived") : null),
    sparkline(l.daily || [], { min: 0 }),
    h("span", { class: "dv-src-s" }, h("span", { class: "small" }, num(l.records)),
      l.intact ? chip("good", "check-circle", "intact") : chip("critical", "x-circle", "broken at " + l.broken_seq)))))));
}

/* Who may clean up, and whether anything can go: the button is offered only when both hold, else a line says who
   proposes and applies it, or that nothing can go today (sweep SW-adopt-data-5: never a button the server refuses). */
function cleanupWho(d) {
  const may = (d.cleaners || []).includes(S.persona);
  const who = "Proposed and applied by " + (d.cleaners || []).join(" or ") + ".";
  if (!d.cleanable.items.length) return { may, line: "Nothing can go safely today: no clean-up to propose. " + who };
  return { may, line: may ? who : who + " Switch to that persona to propose it." };
}

function cleanupCard(d) {
  const ex = d.explain.clean;
  const can = cleanupWho(d);
  const propose = !can.may || !d.cleanable.items.length ? null : button("Propose a clean-up", { icon: "refresh", key: "data-cleanup", "data-control": "data_cleanup", onclick: async () => {
    if (!needPerson()) return;
    try {
      const out = await api("POST", "/api/data/cleanup", signed());
      say(out.proposal.id + " proposed: " + plural(out.proposal.items.length, "item") + ", " + kb(out.proposal.bytes) + ".", "good");
      renderDataAgain();
    } catch (e) { say("Not proposed: " + e.message, "warning"); }
  } });
  const apply = (cid) => button("Apply " + cid, { icon: "check", kind: "small", key: "data-apply:" + cid, "data-control": "data_apply", onclick: async () => {
    if (!needPerson()) return;
    try {
      const out = await api("POST", "/api/data/cleanup/" + enc(cid) + "/apply", signed());
      say(cid + ": " + out.proposal.removed.length + " removed, " + out.proposal.kept.length + " kept.", "good");
      renderDataAgain();
    } catch (e) { say("Not applied: " + e.message, "warning"); }
  } });
  const item = (i) => h("li", null, h("button", { type: "button", class: "dv-row", "data-key": "dv-clean:" + i.path,
    "aria-label": i.path + ": " + kb(i.bytes) + ". Why it can go",
    onclick: () => openDrawer({ title: i.path, icon: "refresh", what: i.why + ".", source: { path: i.path, label: "Where it is" },
      body: h("p", { class: "small" }, kb(i.bytes) + ", last changed " + localDateTime(new Date(i.mtime * 1000).toISOString()) + ". It goes only when a proposal is applied, and only if it is unchanged since.") }) },
  h("code", null, i.path), h("span", { class: "dv-bar-v" }, kb(i.bytes))));
  return card({ title: "Clean-up", icon: "refresh", id: "data-clean", info: "What can go safely, by rule. Records of events, decisions and the hidden test scenarios are never cleaned." },
    lede(ex),
    d.cleanable.items.length ? h("ul", { class: "plain dv-list" }, d.cleanable.items.map(item)) : null,
    h("div", { class: "cx-actions" }, propose, h("span", { class: "small muted", "data-id": "data_cleanup_who",
      "data-control": propose ? null : "data_cleanup" }, can.line)),      // Take me there finds who may
    d.proposals.length ? h("ul", { class: "plain dv-list" }, d.proposals.map((p) => h("li", { class: "small" },
      chip(p.state === "applied" ? "good" : "warning", null, p.state), " ", h("b", null, p.id), " by " + p.person + " · " + plural(p.items.length, "item") + " · "
      + kb(p.bytes), p.state === "proposed" && can.may ? apply(p.id) : null))) : null);
}

/* A demo marker left over in a home that holds projects of its own (kernel/data_stores.py leftover_marker): what it
   is, and Retire it for IT, operations or a developer (signed; the marker is renamed, never deleted), else who may. */
function leftoverMarker(d) {
  const left = d.demo_marker;
  if (!left) return null;
  const may = (left.retirers || []).includes(S.persona);
  const retire = !may ? null : button("Retire the marker", { icon: "check", kind: "small", key: "data-demo-retire", "data-control": "data_demo_retire", onclick: async () => {
    if (!needPerson()) return;
    try {
      const out = await api("POST", "/api/data/demo-marker/retire", signed());
      say("The demo marker is retired: kept as " + out.retired.retired + ".", "good");
      renderDataAgain();
    } catch (e) { say("Not retired: " + e.message, "warning"); }
  } });
  return h("p", { class: "note warning small", "data-id": "data_demo_marker" }, icon("info"), " ",
    h("span", null, "A " + left.said + ". "), retire,
    may ? null : h("span", { class: "muted", "data-control": "data_demo_retire" }, "Retired by " + (left.retirers || []).join(", ") + ": switch to one of them, or run " + left.retire + "."));
}

export async function renderDataPage(seq, healthCard) {
  const main = document.getElementById("main");
  rerender = () => renderDataPage(S.seq, healthCard);
  const head = h("div", { class: "page-head" }, h("div", { class: "ph-main" }, h("span", { class: "ph-ic" }, icon("server")),
    h("div", null, h("h1", { id: "view-title", tabindex: "-1" }, "Data and context"),
      h("p", { class: "lede" }, "Where Rihma's knowledge of each project comes from and how fresh it is, what this home keeps, and whether every record holds. Every number opens its records."))),
  h("div", { class: "ph-actions" }, button("Refresh", { icon: "refresh", kind: "quiet", key: "data-refresh", "data-control": "context_refresh", onclick: () => renderDataAgain() })));
  document.title = "Data and context · Rihmasto";
  fill(main, head, h("p", { class: "muted", role: "status", "aria-busy": "true", "data-loading": "data" }, "Reading what each project's knowledge rests on…"));
  let d, src;
  try {
    const who = "?persona=" + enc(S.persona || "");
    [d, src] = await Promise.all([api("GET", "/api/data" + who), api("GET", "/api/data/sources" + who)]);
  } catch (e) { fill(main, head, h("p", { class: "note critical" }, e.message)); return; }
  if (seq !== S.seq) return;
  const inc = d.explain.incidents;
  fill(main, head,
    coverageCard(seq),     // loads on its own, as Context health does
    sourcesGrid(src),
    fixesPanel({ area: "data" }),
    h("div", { class: "cx-grid" },
      card({ title: pick("What this home keeps", "Stores"), icon: "server", id: "data-stores",
        info: "Every place of this home, largest first, with how long it is kept. Press one to see its largest entries and what can be cleaned." },
      lede(d.explain.stores), leftoverMarker(d), storeBars(d),
      h("p", { class: "small dv-inc" }, icon("alert"), " ", datum(inc.tells + " " + inc.do), " ", h("a", { href: "#/incidents" }, "Open Incidents"))),
      ledgersCard(d),
      healthCard,
      cleanupCard(d),
      budgetsCard(openStore)));
  // a deep link opens its store drawer: #/data?store=<name>
  const qStore = new URLSearchParams((location.hash.split("?")[1]) || "").get("store");
  if (qStore) openStore(qStore);
}

export { dataTable };
