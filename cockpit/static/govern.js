/* Governance and delivery (FR-GOV1; kernel/govern.py): each governance area of a project now against what it should
   be, with the choice to only audit and trace or to enforce and apply, every row opening its record, and Rihma's
   fix on one confirmation. Used on the Assessment, IT checks, Gnomon safety, Enforcement, Releases, Destinations,
   Ledger and Evidence views, on the Catalogue, and as its own page (#/govern) across every project.

     governPanel(pid, area)   one area of one project: the mode, the items (now, should, state), drill, fix, ask
     tracePanel(pid)          the delivery trace: report, fix, CI run, release, deploy target, running
     ledgerPanel(pid)         the record of events, filterable (also by the kind of actor), its activity by day,
                              each record opening what it signed; the anchors. A deep link lands on its filters
                              or its record: #/p/<pid>/ledger?kind=..&who=..&q=..&actor=..&seq=N, or .../ledger/L-N
     catalogueSection()       per project: in use, in a pilot or proposed, with the reason, its proof and a fix
     renderGovern(seq)        the page: every project by area, the platform's modes, Rihma's governance fixes

   100% CSP-safe (no inline styles or scripts): classes in govern.css and scorecard.css. */

import { S, h, fill, icon, chip, api, enc, button, say, signed, needPerson, mayAct, orList, plural, pageHead, AuthError } from "./core.js";
import { pick, datum, localDateTime } from "./words.js";
import { cell as stateCell, matrix, STATES } from "./scorecard.js";
import { openDrawer } from "./tracedrawer.js";
import { columns, SERIES } from "./charts.js";
import { confirmFix, fixesPanel } from "./fixes.js";

// The areas in each reader's words: [plain, technical].
export const AREA_WORDS = {
  assessment: ["Code review", "Assessment"], itops: ["IT checks", "IT checks"], posture: ["AI agent safety", "Gnomon safety"],
  enforcement: ["How strict each stage is", "Enforcement"], delivery: ["From report to running", "Releases and destinations"],
  ledger: ["Record of events", "Ledger and evidence"], catalogue: ["What we have", "Catalogue"],
  hitl: ["Who must answer", "People in the loop"],
  // seven more areas, each from its scorecard (kernel/govern_areas_more.py, FR-GVA1)
  health: ["Health", "Health"], data: ["What agents read", "Data and context"], square: ["Where users are heard", "Square"],
  insights: ["Runs and play-tests", "Insights"], graph: ["Knowledge", "Knowledge graph"], board: ["The work as it is", "Board and status"],
  agent_rules: ["Agents' rules", "Agents' rules"],
};
const HOP_WORDS = { report: ["Report", "Report"], commit: ["The fix", "Fix commit"], ci: ["Automatic checks", "CI run"],
  release: ["Release", "Release"], target: ["Where it goes", "Deploy target"], running: ["Running", "Running"] };
const TONE = { failing: "critical", look: "warning", not_measured: "nm", gap: "nm", suggested: "accent", unavailable: "neutral",
  ok: "good", na: "neutral", paused: "warning" };
const ICON = { failing: "x-circle", look: "eye", not_measured: "dashed", gap: "plus", suggested: "sparkles", unavailable: "key",
  ok: "check-circle", na: "", paused: "pause" };
const MODE_ICON = { audit: "eye", enforce: "shield" };
const SCOPE = { project: ["this project's own", "project"], platform: ["all projects' choice", "platform default"],
  default: ["Rihmasto's default", "default"] };

export function areaWord(key) { const w = AREA_WORDS[key]; return w ? pick(w[0], w[1]) : key; }
function stateWord(s) { return (STATES[s] || STATES.na).word; }
function stateChip(s, text) { return chip(TONE[s] || "neutral", ICON[s] || null, text || stateWord(s)); }

async function ask(question) {
  const a = await import("./assistant.js");
  a.openAssistant();
  a.send(question);
}
function askBtn(question, key) {
  return question ? button("Ask Rihma", { icon: "bot", kind: "small quiet", key: "gv-ask:" + key, control: "assistant",
    aria: "Ask Rihma: " + question, onclick: () => ask(question) }) : null;
}
function fixBtn(fix, pid, after, key) {
  if (!fix) return null;
  return button(fix.title, { icon: "check", kind: "small primary", key: "gv-fix:" + key, control: "fixes_apply",
    onclick: () => confirmFix(fix, [pid], after) });
}

// -- the drill drawer: one item, one hop or one record ------------------------------------------------------------

// A file the home keeps for the project is said from the home ("projects/<pid>/..."); one said in words (its own
// working copy, its deploy files, Rihmasto's own repository) is shown as it is.
function kept(pid, source) {
  return pid === "_factory" || /^(its |Rihmasto)/.test(source) ? source : "projects/" + pid + "/" + source;
}

function trailSteps(trail) {
  return (trail || []).slice().reverse().map((s) => ({ icon: "layers", at: s.at, id: "L-" + s.seq,
    text: (s.what || String(s.kind || "").replace(/_/g, " ")) + (s.who && s.who.name ? " · " + s.who.name : "") }));
}

export function openItem(pid, title, it, fix, after) {
  const actions = [];
  if (fix) actions.push({ label: fix.title, icon: "check", kind: "primary", key: "gvd-fix:" + it.key, control: "fixes_apply",
    onclick: (e, dr) => { dr.close(); confirmFix(fix, [pid], after); } });
  if (it.ask) actions.push({ label: "Ask Rihma", icon: "bot", key: "gvd-ask:" + it.key, onclick: (e, dr) => { dr.close(); ask(it.ask); } });
  if (it.href) actions.push({ label: "Open where it shows", icon: "arrow-right", href: it.href, key: "gvd-open:" + it.key });
  const body = () => h("dl", { class: "kv gv-facts" },
    h("div", null, h("dt", null, "Now"), h("dd", null, datum(it.now))),
    h("div", null, h("dt", null, "Should be"), h("dd", null, datum(it.should))),
    it.ref ? h("div", null, h("dt", null, "Rests on"), h("dd", { class: "mono" }, it.ref)) : null,
    !fix && !it.ask && it.state !== "ok" ? h("div", null, h("dt", null, "What to do"), h("dd", null, "Open where it shows: the view there has its own button.")) : null);
  return openDrawer({ title: datum(it.label), sub: title, icon: "shield", state: { tone: TONE[it.state], icon: ICON[it.state], text: stateWord(it.state) },
    what: it.why, source: it.source ? { path: kept(pid, it.source), label: "Where it is kept" } : null,
    body, actions,
    load: it.ref && /^[A-Za-z]{1,4}-\d/.test(it.ref) ? async () => {
      const d = await api("GET", "/api/projects/" + enc(pid) + "/trail?ref=" + enc(it.ref));
      return { steps: trailSteps(d.trail), stepsTitle: plural((d.trail || []).length, "step") + " that name " + it.ref, record: d.record, recordId: it.ref };
    } : null });
}

function openRecord(pid, ref) {
  return openDrawer({ title: ref, icon: "layers", load: async () => {
    const d = await api("GET", "/api/projects/" + enc(pid) + "/trail?ref=" + enc(ref));
    return { title: ref + " · " + d.kind, what: d.title, source: d.file ? { path: "projects/" + pid + "/" + d.file + (d.line ? ":" + d.line : ""), label: "Where it is kept" } : null,
      steps: trailSteps(d.trail), stepsTitle: plural((d.trail || []).length, "step") + " that name it", record: d.record, recordId: ref,
      recordOpen: !(d.trail || []).length,
      actions: [{ label: "Ask Rihma about it", icon: "bot", key: "gvr-ask:" + ref, onclick: (e, dr) => { dr.close(); ask("trace " + ref); } }] };
  } });
}

// -- the mode: audit and trace, or enforce and apply ----------------------------------------------------------------

function modeSwitch(pid, a, words, setters, after) {
  const m = a.mode;
  const may = mayAct(setters || []);
  const note = h("p", { class: "small muted gv-mode-said" }, datum(m.means), " ", h("span", null, "(" + pick(SCOPE[m.scope][0], SCOPE[m.scope][1]) + ")"));
  const pickMode = async (wanted) => {
    if (wanted === m.mode) return;
    if (!may) { say("A " + orList(setters) + " chooses how an area is governed.", "warning"); return; }
    if (!needPerson()) return;
    try {
      const out = await api("POST", "/api/govern/mode", Object.assign({ area: a.area, mode: wanted, project: pid === "_factory" ? null : pid }, signed()));
      say(out.said, "good");
      after();
    } catch (e) { say("Not changed: " + e.message, "warning"); }
  };
  const group = h("div", { class: "gvn-mode", role: "radiogroup", "aria-label": areaWord(a.area) + ": audit or enforce", "data-control": "govern_mode" },
    ["audit", "enforce"].map((k) => h("button", { type: "button", role: "radio", class: "gv-mode-b" + (m.mode === k ? " on" : ""),
      "aria-checked": String(m.mode === k), "data-key": "gv-mode:" + a.area + ":" + k, "aria-disabled": may ? null : "true",
      onclick: () => pickMode(k) }, icon(MODE_ICON[k]), h("span", null, (words[k] || [k])[0]))));
  return h("div", { class: "gv-mode-row" }, group, note);
}

// -- one area of one project ------------------------------------------------------------------------------------------

function itemRow(pid, a, it, fixes, after) {
  const fix = it.fix ? fixes[it.fix] : null;
  return h("li", { class: "gv-item s-" + it.state, "data-key": "gv-item:" + a.area + ":" + it.key, "data-state": it.state },
    stateCell({ state: it.state, label: stateWord(it.state), why: it.why }, { colLabel: it.label,
      onCell: () => openItem(pid, areaWord(a.area), it, fix, after) }),
    h("button", { type: "button", class: "gv-item-b", "aria-label": it.label + ": " + it.now + ". Open its record",
      onclick: () => openItem(pid, areaWord(a.area), it, fix, after) },
    h("b", { class: "gv-item-t" }, datum(it.label)), h("span", { class: "gv-now" }, datum(it.now)),
    it.state === "ok" || it.state === "na" ? null : h("span", { class: "gv-should small muted" }, "Should be: ", datum(it.should))),
    h("span", { class: "gv-acts" }, fixBtn(fix, pid, after, a.area + ":" + it.key), fix ? null : askBtn(it.ask, a.area + ":" + it.key)));
}

function areaCard(pid, a, out, after) {
  const words = out.mode_words || {};
  const fixes = out.fixes || {};
  const rows = a.items || [];
  return h("section", { class: "panel gv-area", "data-panel": "govern:" + a.area, "data-area": a.area, "aria-labelledby": "gv-h-" + a.area },
    h("div", { class: "gv-head" }, h("h3", { id: "gv-h-" + a.area }, icon("shield"), " ", pick("Now and what it should be", "Now vs should"), ": ", areaWord(a.area)),
      stateChip(a.state, a.state === "na" ? "does not apply" : a.problems ? a.problems + " of " + rows.length + " to act on" : "as it should be")),
    h("p", { class: "small" }, datum(a.question), " ", datum(a.said)),
    modeSwitch(pid, a, words, out.setters, after),
    rows.length ? h("ul", { class: "plain gv-items" }, rows.map((it) => itemRow(pid, a, it, fixes, after)))
      : h("p", { class: "muted small" }, datum(a.said)));
}

/* One area (or several) of a project, loading itself; redrawn after a fix or a change of mode. */
export function governPanel(pid, areas) {
  const keys = Array.isArray(areas) ? areas : [areas];
  const box = h("div", { class: "gvn-panel", "data-panel": "govern" }, h("p", { class: "muted small", "aria-busy": "true" }, pick("Reading how this stands…", "Reading now vs should…")));
  const paint = () => Promise.all(keys.map((k) => api("GET", "/api/projects/" + enc(pid) + "/govern?area=" + enc(k)))).then((outs) => {
    fill(box, outs.map((out) => out.areas.map((a) => areaCard(pid, a, out, paint))));
  }).catch((e) => { if (!(e instanceof AuthError)) fill(box, h("p", { class: "note warning" }, icon("alert"), h("span", null, "Could not read it: " + e.message))); });
  paint();
  return box;
}

// -- the delivery trace ---------------------------------------------------------------------------------------------

function hopWord(k) { const w = HOP_WORDS[k]; return w ? pick(w[0], w[1]) : k; }

function openHop(pid, t, hop, fixes, after) {
  const fix = hop.fix ? fixes[hop.fix] : null;
  const actions = [];
  if (fix) actions.push({ label: fix.title, icon: "check", kind: "primary", key: "gvh-fix:" + hop.key, control: "fixes_apply",
    onclick: (e, dr) => { dr.close(); confirmFix(fix, [pid], after); } });
  if (hop.ask) actions.push({ label: "Ask Rihma", icon: "bot", key: "gvh-ask:" + hop.key, onclick: (e, dr) => { dr.close(); ask(hop.ask); } });
  if (hop.href) actions.push({ label: "Open where it shows", icon: "arrow-right", href: hop.href, key: "gvh-open:" + hop.key });
  openDrawer({ title: hopWord(hop.key), sub: datum(t.title), icon: "timeline", state: { tone: TONE[hop.state], icon: ICON[hop.state], text: stateWord(hop.state) },
    what: hop.said, source: hop.source ? { path: kept(pid, hop.source), label: "Read from" } : null,
    steps: (hop.steps || []).slice().reverse().map((s) => ({ icon: "layers", at: s.at, id: (s.project || pid) + " L-" + s.seq, text: s.what })),
    stepsTitle: plural((hop.steps || []).length, "record") + " that name " + (hop.ref || "it"),
    record: hop.record || null, recordId: hop.ref || null, recordOpen: !(hop.steps || []).length, actions });
}

// The trace in plain words: the steps known, then the first one that is not and why (as its record says it).
function plainSaid(t) {
  const gap = (t.hops || []).find((x) => x.key === t.gap);
  if (!gap) return "Every step is known, from the fix to where it runs.";
  const known = t.hops.slice(0, t.hops.indexOf(gap)).filter((x) => x.state === "ok").map((x) => hopWord(x.key).toLowerCase());
  return h("span", null, (known.length ? "Known: " + known.join(", ") + ". " : "") + "Not known yet: " + hopWord(gap.key).toLowerCase() + ": ",
    datum(gap.said));
}

export function tracePanel(pid) {
  const box = h("section", { class: "panel gv-trace", "data-panel": "govern:trace", "aria-labelledby": "gv-trace-h" },
    h("p", { class: "muted small", "aria-busy": "true" }, "Following the latest change…"));
  let ref = "";
  const paint = () => api("GET", "/api/projects/" + enc(pid) + "/govern/trace" + (ref ? "?ref=" + enc(ref) : "")).then((t) => {
    const fixes = t.fixes || {};
    const choose = h("select", { "aria-label": "Follow which change", "data-key": "gv-trace-ref" },
      h("option", { value: "" }, "The latest change"),
      (t.reports || []).map((r) => h("option", { value: r.id, selected: r.id === ref }, r.id + " · " + r.state + " · " + r.words)));
    choose.addEventListener("change", () => { ref = choose.value; paint(); });
    fill(box, h("div", { class: "gv-head" }, h("h3", { id: "gv-trace-h" }, icon("timeline"), " ", pick("From report to running", "Delivery trace")),
      t.gap ? stateChip("look", "unknown from " + hopWord(t.gap).toLowerCase()) : stateChip("ok", "every step known")),
    h("p", { class: "small" }, pick(plainSaid(t), datum(t.said))),
    (t.reports || []).length ? h("div", { class: "filters" }, choose) : null,
    h("ol", { class: "gv-hops", "aria-label": "The change, step by step" }, t.hops.map((hop, i) =>
      h("li", { class: "gv-hop s-" + hop.state + (t.gap === hop.key ? " is-gap" : ""), "data-key": "gv-hop:" + hop.key, "data-state": hop.state },
        h("button", { type: "button", class: "gv-hop-b", "aria-label": hopWord(hop.key) + ": " + stateWord(hop.state) + ". " + hop.said,
          onclick: () => openHop(pid, t, hop, fixes, paint) },
        h("span", { class: "gv-hop-n" }, String(i + 1)), h("span", { class: "gv-hop-t" }, hopWord(hop.key)),
        stateChip(hop.state), h("span", { class: "gv-hop-said small" }, datum(hop.said))),
        hop.fix && fixes[hop.fix] ? fixBtn(fixes[hop.fix], pid, paint, "hop:" + hop.key) : null))));
  }).catch((e) => { if (!(e instanceof AuthError)) fill(box, h("p", { class: "note warning" }, icon("alert"), h("span", null, "The trace could not be read: " + e.message))); });
  paint();
  return box;
}

// -- the record of events: filter, open, anchors --------------------------------------------------------------------

function anchorsCard(pid, d, after) {
  const an = d.anchors || {};
  const c = an.check || {};
  const may = mayAct(["compliance", "it", "developer", "operations", "business_owner"]);
  const go = button(pick("Lock in the record now", "Anchor now"), { icon: "shield", kind: "small primary", key: "gv-anchor", control: "ledger_anchor",
    onclick: async () => {
      if (!may) { say("A compliance, IT, developer, operations or business owner anchors the record.", "warning"); return; }
      if (!needPerson()) return;
      go.disabled = true;
      try { const out = await api("POST", "/api/projects/" + enc(pid) + "/ledger/anchor", signed()); say(out.said, "good"); after(); }
      catch (e) { go.disabled = false; say("Not anchored: " + e.message, "warning"); }
    } });
  const tone = c.intact ? (c.anchors ? "ok" : "gap") : "failing";
  return h("div", { class: "gv-anchors", "data-control": "ledger_anchor" },
    h("div", { class: "gv-head" }, h("h4", null, icon("shield"), " ", pick("Locked in", "Anchors")),
      stateChip(tone, c.anchors ? plural(c.anchors, "anchor") + ", " + plural(c.unanchored_records || 0, "record") + " since" : "never anchored")),
    h("p", { class: "small" }, datum(an.said || "")),
    (an.anchors || []).length ? h("ul", { class: "plain gv-anchor-list small" }, an.anchors.slice(0, 5).map((a) => h("li", null,
      h("button", { type: "button", class: "dv-link mono", "data-control": "record_trail", onclick: () => openRecord(pid, a.ref) }, a.ref),
      " " + (a.signed ? "signed" : "unsigned") + (a.by ? " · by " + a.by : "") + (a.at ? " · " + localDateTime(a.at) : "")))) : null,
    h("div", { class: "btns" }, go));
}

// Who acted, by kind (kernel/devtrace.py actor): the ledger's actor filter.
const ACTOR_WORDS = { person: "People", agent: "Agents", rihma: "Rihma", automation: "Automations", system: "Rihmasto itself" };

// What a deep link asks of the ledger: its filters from the hash's query, and the record to land on from ?seq=N or
// the focus .../ledger/L-N (the route keeps only the path; the query is the view's own, as on Context).
function ledgerLink() {
  const [path, query] = (location.hash || "").split("?");
  const q = new URLSearchParams(query || "");
  const f = { kind: "", who: "", q: "", actor: "", before: null, seq: null };
  for (const k of ["kind", "who", "q", "actor"]) f[k] = (q.get(k) || "").slice(0, 80);
  const tail = path.replace(/^#\/?/, "").split("/")[3] || "";
  const seq = q.get("seq") || (/^L-\d+$/.test(tail) ? tail.slice(2) : "");
  if (/^\d{1,9}$/.test(seq)) f.seq = Number(seq);
  return f;
}

// The records matched, by day (the last 30 days to the newest): a day with no time is said apart, never a zero.
function activityStrip(d) {
  const days = d.days || [];
  if (!days.length && !d.undated) return null;
  return h("div", { class: "gv-activity", "data-control": "ledger_activity" },
    h("h4", null, icon("bar-chart"), " ", pick("Activity by day", "Records per day")),
    days.length ? columns({ series: [{ key: "n", label: "records", color: SERIES(1) }], height: 80, maxLabels: 6,
      rows: days.map((x) => ({ label: x.day, short: x.day.slice(5), values: { n: x.count } })) }) : null,
    d.undated_said ? h("p", { class: "muted small" }, d.undated_said) : null);
}

export function ledgerPanel(pid, opts) {
  const o = opts || {};
  const f = ledgerLink();
  let landed = false;
  const box = h("section", { class: "panel gv-ledger", "data-panel": "govern:ledger", "aria-labelledby": "gv-led-h" },
    h("p", { class: "muted small", "aria-busy": "true" }, "Reading the record of events…"));
  const again = () => { f.before = null; f.seq = null; paint(); };
  const paint = () => {
    const qs = ["limit=" + (o.limit || 40)].concat(["kind", "who", "q", "actor"].filter((k) => f[k]).map((k) => k + "=" + enc(f[k])),
      f.before !== null ? ["before=" + f.before] : [], f.seq !== null ? ["seq=" + f.seq] : []);
    return api("GET", "/api/projects/" + enc(pid) + "/govern/ledger?" + qs.join("&")).then((d) => {
      const kindSel = h("select", { "aria-label": "Kind of record", "data-key": "gv-led-kind" }, h("option", { value: "" }, "Every kind"),
        d.kinds.map((k) => h("option", { value: k.kind, selected: k.kind === f.kind }, k.kind.replace(/_/g, " ") + " (" + k.count + ")")));
      const whoSel = h("select", { "aria-label": "Who acted", "data-key": "gv-led-who" }, h("option", { value: "" }, "Everyone"),
        d.people.map((p) => h("option", { value: p.name, selected: p.name === f.who }, p.name + " (" + p.count + ")")));
      const actorSel = h("select", { "aria-label": "Kind of actor", "data-key": "gv-led-actor", "data-control": "ledger_activity" },
        h("option", { value: "" }, "Every kind of actor"),
        (d.actors || []).map((a) => h("option", { value: a.kind, selected: a.kind === f.actor }, (ACTOR_WORDS[a.kind] || a.kind) + " (" + a.count + ")")));
      const q = h("input", { type: "search", value: f.q, placeholder: "Words in a record", "aria-label": "Words in a record", "data-key": "gv-led-q" });
      kindSel.addEventListener("change", () => { f.kind = kindSel.value; again(); });
      whoSel.addEventListener("change", () => { f.who = whoSel.value; again(); });
      actorSel.addEventListener("change", () => { f.actor = actorSel.value; again(); });
      q.addEventListener("change", () => { f.q = q.value.trim(); again(); });
      const last = d.rows.length ? d.rows[d.rows.length - 1].seq : null;
      const focus = d.focus === null || d.focus === undefined ? null : d.focus;
      fill(box, h("div", { class: "gv-head" }, h("h3", { id: "gv-led-h" }, icon("layers"), " ", pick("Every recorded event", "Ledger records")),
        h("span", { class: "muted small" }, d.matched + " of " + d.records + " match")),
      o.anchors === false ? null : anchorsCard(pid, d, paint),
      h("div", { class: "filters" }, kindSel, whoSel, actorSel, q),
      activityStrip(d),
      f.seq !== null && focus === null ? h("p", { class: "note small" }, icon("info"),
        h("span", null, "L-" + f.seq + " is not among the records these filters match.")) : null,
      d.rows.length ? h("div", { class: "tbl" }, h("table", { class: "gv-led-t" },
        h("thead", null, h("tr", null, ["No.", "What happened", "Who acted", "When", "What it names", pick("Locked in", "Anchored")].map((t) => h("th", { scope: "col" }, t)))),
        h("tbody", null, d.rows.map((r) => h("tr", { "data-key": "gv-led:" + r.seq, "data-id": r.ref || "L-" + r.seq,
          class: r.seq === focus ? "focused" : null, "aria-current": r.seq === focus ? "true" : null },
          h("td", { class: "num" }, h("button", { type: "button", class: "dv-link mono", "data-control": "record_trail", "aria-label": "Open record " + r.ref,
            onclick: () => openRecord(pid, r.ref) }, r.ref)),
          h("td", null, datum(r.what || r.kind)),
          h("td", null, datum((r.who && r.who.name) || "Rihmasto")),
          h("td", { class: "num" }, r.at ? localDateTime(r.at) : ""),
          h("td", null, (r.signed || []).map((s) => s.opens
            ? h("button", { type: "button", class: "dv-link mono gv-ref", "data-control": "record_trail", "aria-label": "Open " + s.id, onclick: () => openRecord(pid, s.id) }, s.id)
            : h("span", { class: "mono gv-ref" }, String(s.id).slice(0, 12)))),
          h("td", null, r.anchored ? icon("check-circle") : h("span", { class: "muted small" }, "not yet")))))))
        : h("p", { class: "muted small" }, "No record matches these filters."),
      last !== null && d.more ? h("div", { class: "btns" },
        button("Older records", { icon: "chevron-down", kind: "small", key: "gv-led-older", onclick: () => { f.before = last; f.seq = null; paint(); } })) : null,
      f.before !== null || f.seq !== null ? h("div", { class: "btns" }, button("Newest records", { icon: "refresh", kind: "small quiet", key: "gv-led-newest", onclick: again })) : null);
      if (focus !== null && !landed) {      // a deep link lands on its record once, never again on a later page
        landed = true;
        const row = box.querySelector('tr[data-id="L-' + focus + '"]');
        if (row) { row.setAttribute("tabindex", "-1"); row.scrollIntoView({ block: "center" }); row.focus({ preventScroll: true }); }
      }
    }).catch((e) => { if (!(e instanceof AuthError)) fill(box, h("p", { class: "note warning" }, icon("alert"), h("span", null, e.message))); });
  };
  paint();
  return box;
}

// -- across projects: the page and the Catalogue's section ------------------------------------------------------

function openCell(row, key) {
  const pid = row.project;
  openDrawer({ title: areaWord(key) + " · " + row.title, icon: "shield", load: async () => {
    const out = await api("GET", "/api/projects/" + enc(pid) + "/govern?area=" + enc(key));
    const a = out.areas[0];
    if (!a) {   // Rihmasto's own records: only its record of events and the trace of its own feedback apply
      return { state: { tone: TONE.na, icon: null, text: stateWord("na") },
        what: "This does not apply to " + row.title + ": only its record of events and the way from your feedback to running here do.",
        actions: [{ label: "Open the record of events", icon: "arrow-right", href: "#/p/" + enc(pid) + "/ledger", key: "gvc-open" }] };
    }
    const again = () => openCell(row, key);
    return { state: { tone: TONE[a.state], icon: ICON[a.state], text: stateWord(a.state) }, what: a.said,
      body: () => h("div", null, modeSwitch(pid, a, out.mode_words || {}, out.setters, again),
        h("ul", { class: "plain gv-items" }, a.items.map((it) => itemRow(pid, a, it, out.fixes || {}, again)))),
      actions: [{ label: "Open " + areaWord(key), icon: "arrow-right", href: key === "catalogue" ? "#/catalogue" : key === "square" ? "#/square?project=" + enc(pid) : "#/p/" + enc(pid) + "/" + a.view, key: "gvc-open" }] };
  } });
}

export function catalogueSection() {
  const box = h("section", { class: "panel gv-cat", "data-panel": "govern:catalogue", "aria-labelledby": "gv-cat-h" },
    h("p", { class: "muted small" }, "Reading each project's place…"));
  api("GET", "/api/govern").then((d) => {
    const rows = (d.rows || []).filter((r) => r.cells.catalogue && r.cells.catalogue.state !== "na");
    fill(box, h("div", { class: "gv-head" }, h("h3", { id: "gv-cat-h" }, icon("catalogue"), " ", pick("Each project: where it stands and its proof", "Per project: state, reason, proof"))),
      rows.length ? h("ul", { class: "plain gv-cat-list" }, rows.map((r) => {
        const c = r.cells.catalogue;
        return h("li", { class: "gv-cat-row", "data-key": "gv-cat:" + r.project },
          h("a", { href: "#/p/" + enc(r.project) + "/overview" }, r.title),
          stateCell(c, { colLabel: r.title, onCell: () => openCell(r, "catalogue") }),
          h("span", { class: "small" }, datum(c.why)));
      })) : h("p", { class: "muted small" }, "No project yet."));
  }).catch((e) => { if (!(e instanceof AuthError)) fill(box, h("p", { class: "note warning" }, e.message)); });
  return box;
}

function areaStrip(d, again) {
  return h("ul", { class: "plain gv-strip" }, (d.areas_said || []).map((a) => {
    const fake = { area: a.area, mode: a.mode };
    return h("li", { class: "gv-strip-i", "data-key": "gv-strip:" + a.area },
      h("b", null, areaWord(a.area)), h("span", { class: "small" }, a.problems ? plural(a.problems, "project") + " to act on, of " + a.projects : "all " + a.projects + " as they should be"),
      modeSwitch("_factory", fake, d.mode_words || {}, ["business_owner", "it", "compliance", "developer"], again));
  }));
}

export async function renderGovern(seq) {
  const main = document.getElementById("main");
  const head = pageHead(pick("Governance and delivery", "Governance and delivery"), pick(
    "Every project now and what it should be: its code review, IT checks, AI agent safety, how strict each stage is, the way from a report to running, the record of events and what we have. Each square opens its records and Rihma's fix.",
    "Per project, now vs should for assessment, IT checks, Gnomon posture, enforcement, the delivery trace, ledger anchors and the catalogue; every cell drills to its records and fix. Each area: audit and trace, or enforce and apply."), { icon: "shield" });
  document.title = "Governance and delivery · Rihmasto";
  fill(main, head, h("p", { class: "muted", role: "status", "aria-busy": "true", "data-loading": "govern" }, "Reading every project…"));
  let d;
  try { d = await api("GET", "/api/govern?persona=" + enc(S.persona || "")); }
  catch (e) { fill(main, head, h("p", { class: "note critical" }, e.message)); return; }
  if (seq !== S.seq) return;
  const again = () => renderGovern(S.seq);
  fill(main, head,
    h("section", { class: "panel", "aria-labelledby": "gv-modes-h" }, h("h2", { id: "gv-modes-h", class: "label-h" }, icon("shield"), " ", pick("For all projects: audit or enforce", "Platform default per area")),
      h("p", { class: "small muted" }, "Audit and trace: Rihma shows and suggests, nothing is held. Enforce and apply: what is not as it should be is a finding when a change enters testing or production, and its fixes come first. A project may choose its own on its view."),
      areaStrip(d, again)),
    h("section", { class: "panel gv-matrix", "data-panel": "govern:matrix", "aria-labelledby": "gv-mx-h" }, h("h2", { id: "gv-mx-h", class: "label-h" }, icon("table"), " ", pick("Every project, now and what it should be", "Now vs should, per project")),
      matrix(Object.assign({}, d, { columns: (d.columns || []).map((c) => Object.assign({}, c, { label: areaWord(c.key) })) }), { title: "Project", onCell: (c, r, col) => openCell(r, col.key),
        empty: "No project yet: bring one in from Projects." })),
    fixesPanel({ area: "govern" }));
}
