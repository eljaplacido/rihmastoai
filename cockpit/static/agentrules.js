/* What each coding agent is given on a project, now against what it should be (FR-AGR1, FB-0014), at the head of
   the project's AI tools view, from GET /api/projects/<pid>/agent-rules (kernel/agent_rules_view.py):

   - one sentence of where it stands and what to do, and the area's row of the scorecard (Recorded, Rules, Agents,
     Drift, Parts): each tile opens the drawer with its reason and Rihma's fix, applied on one signed confirmation;
   - Rihma suggests (this area's fixes only);
   - Which agent reads which rules: one row per coding agent (working here first), one column per kind of file, each
     count a button that opens the files behind it with why that agent reads them; the sessions open their lanes
     on the Swarm;
   - Where the rules disagree: each finding with its files and the change Rihma hands the agent;
   - Recorded against the code now: Rihmasto's record beside the code, the files that came or went, its ledger
     record, and Record the rules (signed);
   - Where the rules live: the main source and every part, read or with why not;
   - Across your projects: the same columns for every project (contextMatrix, also on Agent operations).

   Classes only (the CSP): agents.css, agr-*. */

import { S, h, fill, icon, chip, api, enc, card, button, say, plural, signed, needPerson, link, AuthError } from "./core.js";
import { openDrawer } from "./tracedrawer.js";
import { strip, matrix } from "./scorecard.js";
import { fixesPanel, confirmFix } from "./fixes.js";
import { askButton } from "./devboard.js";
import { pick, datum, localDateTime } from "./words.js";
import { governPanel } from "./govern.js";   // now vs should, audit or enforce here (FR-GVA1)

const TONE = { ok: "good", look: "warning", gap: "neutral", suggested: "info", unavailable: "neutral", na: "neutral", failing: "critical" };
const ICON = { ok: "check-circle", look: "eye", gap: "plus", suggested: "sparkles", unavailable: "key", na: null, failing: "x-circle" };
const WORD = { ok: "has its rules", gap: "reads no rule here", suggested: "no rules for it here", na: "not used here" };

async function fixById(pid, id) {
  const out = await api("GET", "/api/fixes?project=" + enc(pid));
  return (out.fixes || []).find((f) => f.id === id) || null;
}

/* Rihma's fix for a tile or a finding: its confirmation, signed once; said plainly when it is no longer needed. */
async function applyFix(pid, id, repaint) {
  if (!needPerson()) return;
  const fix = await fixById(pid, id);
  if (!fix) { say("Nothing to apply now: it is set right already, or the change is with an agent (its tile says where).", "good"); repaint(); return; }
  confirmFix(fix, [pid], repaint);
}

function cellDrawer(pid, c, col, repaint) {
  openDrawer({ title: col.label + ": " + (c.label || c.state), icon: "bot", state: { tone: TONE[c.state] || "neutral", icon: ICON[c.state], text: c.label || c.state },
    what: c.why, body: c.fix ? h("p", { class: "small" }, "Rihma suggests a fix: it is listed with what it writes before you confirm it.") : null,
    actions: [c.fix ? { label: "Fix it", icon: "check", kind: "primary", key: "agr-cell-fix:" + col.key, control: "fixes_apply",
      onclick: (e, dr) => { dr.close(); applyFix(pid, c.fix, repaint); } } : null,
    c.evidence_href ? { label: "Show me where", icon: "arrow-right", key: "agr-cell-go:" + col.key, href: c.evidence_href } : null].filter(Boolean) });
}

function stripCard(pid, repaint) {
  const box = h("div", { "data-id": "agr-strip" }, h("p", { class: "muted small" }, "Measuring this project…"));
  api("GET", "/api/scorecard?area=context&project=" + enc(pid) + "&persona=" + enc(S.persona || "")).then((d) => {
    fill(box, strip(d, { title: "Agent context now against what it should be", onCell: (c, r, col) => cellDrawer(pid, c, col, repaint) }));
  }).catch((e) => { if (!(e instanceof AuthError)) fill(box, h("p", { class: "muted small" }, e.message)); });
  return box;
}

// -- which agent reads which rules ------------------------------------------------------------------------------------

function filesDrawer(row, group, label) {
  const files = row.files[group] || [];
  openDrawer({ title: row.word + ": " + label.toLowerCase(), icon: "file-check",
    what: files.length ? plural(files.length, "file") + " " + row.word + " reads, each with why." : row.word + " reads none of these here.",
    body: () => h("ul", { class: "plain agr-files" }, files.map((f) => h("li", null,
      h("code", null, f.path), f.source !== "main" ? chip("neutral", "layers", f.source) : null,
      h("p", { class: "small" }, datum(f.why)), f.about ? h("p", { class: "small muted" }, datum(f.about)) : null))) });
}

function sessionsDrawer(pid, row) {
  openDrawer({ title: row.word + " on this project", icon: "bot",
    what: plural(row.sessions.length, "session") + " on this computer" + (row.posts ? ", " + plural(row.posts, "post") + " in the agent channel" : "") + ". Each opens its lane on the Swarm: what it is doing, its to-dos, whether it hears you.",
    body: () => h("ul", { class: "plain agr-files" }, row.sessions.map((s) => h("li", null,
      h("a", { href: link(pid, "swarm", s.lane), "data-key": "agr-lane:" + s.lane }, icon("arrow-right"), " ", row.word + " " + s.id),
      s.active ? chip("good", "activity", "active now") : null,
      h("span", { class: "small muted" }, " last active " + localDateTime(s.last_at)), s.title ? h("p", { class: "small" }, datum(s.title)) : null))),
    actions: [{ label: "Open the Swarm", icon: "bot", href: link(pid, "swarm"), key: "agr-swarm" },
      row.posts ? { label: "Open the agent channel", icon: "message-square", href: link(pid, "agents"), key: "agr-channel" } : null].filter(Boolean) });
}

function countCell(row, g) {
  const n = row.counts[g.key] || 0;
  return h("td", { class: "num" }, n ? h("button", { type: "button", class: "dv-num agr-n", "data-key": "agr-n:" + row.agent + ":" + g.key,
    "aria-label": row.word + ", " + g.label + ": " + n + ". Open the files", onclick: () => filesDrawer(row, g.key, g.label) }, String(n))
    : h("span", { class: "agr-zero", "aria-label": "none" }, "–"));
}

function usedCell(pid, row) {
  if (!row.working) return h("td", null, h("span", { class: "small muted" }, row.installed ? "on this computer, not seen here" : "not seen"));
  const said = [row.sessions.length ? plural(row.sessions.length, "session") : null, row.posts ? plural(row.posts, "post") : null].filter(Boolean).join(", ");
  return h("td", null, h("button", { type: "button", class: "dv-num", "data-key": "agr-used:" + row.agent,
    "aria-label": row.word + " worked here: " + said + ". Open its sessions", onclick: () => sessionsDrawer(pid, row) }, said));
}

function agentsCard(pid, v) {
  const groups = v.groups.map((g) => (g.key === "mcp" ? Object.assign({}, g, { label: pick("Tool servers", "MCP servers") }) : g));
  const rows = v.agents;
  const table = h("div", { class: "tbl agr-tbl" }, h("table", { "aria-label": "Which coding agent reads which rules" },
    h("thead", null, h("tr", null, h("th", { scope: "col" }, "Agent"), h("th", { scope: "col" }, "Worked here"),
      groups.map((g) => h("th", { scope: "col", class: "num" }, g.label)), h("th", { scope: "col" }, "Now"))),
    h("tbody", null, rows.map((r) => h("tr", { "data-agent": r.agent, class: r.state === "gap" ? "agr-gap" : null },
      h("th", { scope: "row" }, r.word), usedCell(pid, r), groups.map((g) => countCell(r, g)),
      h("td", null, chip(TONE[r.state] || "neutral", ICON[r.state], WORD[r.state] || r.state, { title: r.why })))))));
  return card({ title: "Which agent reads which rules", icon: "bot", id: "agr-agents", dataId: "agr-agents",
    info: "Each coding agent reads its own files: Claude Code its CLAUDE.md and .claude folder; Codex, Cursor, Copilot and OpenCode AGENTS.md; Cursor its .cursor rules. A count opens the files behind it." },
  h("p", { class: "dv-tells" }, rows.length ? "A gap is an agent that works here and reads none of the project's rules: it works blind to the conventions."
    : "No coding agent works here, has rules here or is on this computer."),
  rows.length ? table : null);
}

// -- drift, the record, the sources -----------------------------------------------------------------------------------

/* A change already handed to a coding agent (kernel/agent_rules_score.py handed): where it stands, into the Swarm. */
function handedLine(pid, n) {
  return h("p", { class: "small" }, chip(n.state === "delivered" ? "info" : "neutral", "send", n.state === "delivered" ? "delivered" : "sent, not delivered yet"),
    " Handed to " + n.target + " " + localDateTime(n.at) + " (" + n.id + "). ",
    h("a", { href: link(pid, "swarm"), "data-key": "agr-handed:" + n.id }, icon("arrow-right"), " Follow it on the Swarm"));
}

function driftCard(pid, v, repaint) {
  const found = v.drift;
  const given = (v.handed || {}).align;
  const compared = v.sources.filter((s) => s.read && s.counts.instructions).length;
  return card({ title: "Where the rules disagree", icon: "alert", id: "agr-drift", dataId: "agr-drift",
    info: "Rule files at a root that tell agents different test commands, rules that name a test command other than the one set for the project, and Rihmasto's section in a rule file that is older than the project's agreement." },
  found.length ? h("ul", { class: "plain agr-drift" }, found.map((d) => h("li", { "data-key": "agr-drift:" + d.id },
    h("p", null, chip("warning", "eye", d.kind === "tests_disagree" ? "two test commands" : d.kind === "runner_differs" ? "not the project's tests" : "old section"), " ", datum(d.said)),
    h("p", { class: "small" }, icon("arrow-right"), " ", datum(d.do)),
    given ? handedLine(pid, given) : null,
    h("div", { class: "btns" }, given ? null : button("Hand it to the agent", { icon: "send", kind: "small primary", key: "agr-align:" + d.id, control: "fixes_apply",
      onclick: () => applyFix(pid, "context.align", repaint) }), askButton("Do the agents' rules drift here?", "Ask Rihma", "agr-drift-ask:" + d.id)))))
    : h("p", { class: "dv-tells" }, compared ? "The rules agree: " + plural(compared, "place") + " compared on the test command, the project's own tests and Rihmasto's section."
      : "No rule file to compare yet: once the project has one, Rihmasto compares it with the project's own tests."));
}

function recordCard(pid, v, repaint) {
  const r = v.record;
  const most = Math.max(r.kept || 0, r.now || 0, 1);
  const bar = (label, n, cls) => h("div", { class: "agr-bar-row" }, h("span", { class: "agr-bar-l" }, label),
    h("span", { class: "agr-bar" }, h("span", { class: "agr-bar-f " + cls, style: { width: Math.round((n || 0) / most * 100) + "%" } })),
    h("b", null, String(n || 0)));
  const empty = r.state === "missing" && !r.now;   // nothing to record: the code holds no file for coding agents
  const go = empty ? null : button(r.state === "missing" ? "Record the rules" : "Record them again", { icon: "refresh", kind: "small" + (r.state === "ok" ? "" : " primary"),
    key: "agr-record", "data-control": "agent_rules_record", disabled: !r.readable || null, onclick: async () => {
      if (!needPerson()) return;
      go.disabled = true;
      try {
        const out = await api("POST", "/api/projects/" + enc(pid) + "/agent-rules/record", signed());
        say(out.said, "good");
        repaint();
      } catch (e) { go.disabled = false; say("Not recorded: " + e.message, "warning"); }
    } });
  const list = (title, files) => (files.length ? h("details", null, h("summary", null, title + " (" + files.length + ")"),
    h("ul", { class: "plain small mono agr-paths" }, files.map((f) => h("li", null, f)))) : null);
  return card({ title: "Recorded against the code now", icon: "layers", id: "agr-record", dataId: "agr-record",
    info: "What Rihmasto recorded of the agents' rules (its own agent_context.json), beside what the code holds now. Recording writes nothing in the project's folders." },
  h("p", { class: "dv-tells" }, chip(TONE[empty ? "na" : r.state === "missing" ? "gap" : r.state === "behind" ? "look" : "ok"], r.state === "ok" ? "check-circle" : "eye",
    empty ? "nothing to record yet" : r.state === "missing" ? "not recorded" : r.state === "behind" ? "behind the code" : "current"), " ",
    datum(empty ? "The code holds no file for coding agents yet. Have one written (the Rules tile above), and Rihmasto offers to record it here." : r.why)),
  h("div", { class: "agr-bars", role: "img", "aria-label": "Recorded " + (r.kept || 0) + " files, the code holds " + (r.now || 0) },
    bar("Recorded", r.kept || 0, "rec"), bar("In the code now", r.now || 0, "now")),
  list("Came since it was recorded", r.added || []), list("Went since", r.gone || []),
  h("p", { class: "small muted" }, r.at ? "Recorded " + localDateTime(r.at) + (r.by ? " by " + r.by : "") : "Never recorded.",
    r.seq !== null && r.seq !== undefined ? [" · ", h("button", { type: "button", class: "dv-link", "data-control": "record_trail",
      onclick: () => import("./data_view.js").then((m) => m.openTrail(pid, "L-" + r.seq)) }, pick("its record", "ledger L-" + r.seq))] : null),
  go ? h("div", { class: "btns" }, go) : null);
}

function sourcesCard(v) {
  return card({ title: "Where the rules live", icon: "folder", id: "agr-sources", dataId: "agr-sources",
    info: "The project's main source and every part, each read where it is: its saved state on this computer, else Rihmasto's own copy." },
  h("ul", { class: "plain agr-src" }, v.sources.map((s) => h("li", { "data-key": "agr-src:" + s.key },
    h("p", null, h("b", null, s.label === "main" ? "Main source" : s.label), " ", s.read ? chip("good", "check", "read") : chip("neutral", "key", "not read here")),
    h("p", { class: "small muted" }, datum(s.read_from)),
    s.read ? h("p", { class: "small" }, v.groups.filter((g) => s.counts[g.key]).map((g) => plural(s.counts[g.key], g.label.toLowerCase().replace(/s$/, ""))).join(", ") || "no file for coding agents") : null,
    (s.stated || []).length ? h("p", { class: "small" }, "Commands its rules state: ", s.stated.slice(0, 4).map((c) => h("code", { class: "agr-cmd" }, c.kind + ": " + c.command))) : null,
    (s.sections || []).length ? h("p", { class: "small" }, icon("shield"), " Rihmasto's section is in ", s.sections.map((x) => x.file).join(", ")) : null))));
}

/* Every project's agent context: the area's columns, worst first; a row opens that project's AI tools. */
export function contextMatrix(opts) {
  const o = opts || {};
  const box = h("div", { "data-id": "agr-matrix" }, h("p", { class: "muted small" }, "Reading every project's agent rules…"));
  const paint = () => Promise.all([api("GET", "/api/scorecard?area=context&persona=" + enc(S.persona || "")), api("GET", "/api/fixes")]).then(([grid, fx]) => {
    const mine = (fx.fixes || []).filter((f) => f.area === "context");
    fill(box, h("p", { class: "dv-tells" }, "Each project's coding agents now: is the record current, do the agents get rules, does every agent working there read them, do the rules agree. Press any entry to open that project's AI tools."),
      matrix(grid, { title: "Project", rowHref: (r) => link(r.project, "aitools"), onCell: (c) => { if (c.evidence_href) location.hash = c.evidence_href.replace(/^#/, ""); } }),
      mine.length ? h("div", { class: "btns" }, mine.map((f) => button(f.title + " (" + f.projects.length + ")", { icon: "check", kind: "small" + (f.priority === "P2" ? " primary" : ""),
        key: "agr-all:" + f.id, control: "fixes_apply", onclick: () => { if (needPerson()) confirmFix(f, f.projects, paint); } }))) : null);
  }).catch((e) => { if (!(e instanceof AuthError)) fill(box, h("p", { class: "muted small" }, "Could not read the projects: " + e.message)); });
  paint();
  return o.bare ? box : card({ title: "Agent context across your projects", icon: "table", id: "agr-all", dataId: "agr-all" }, box);
}

/* The head of a project's AI tools view. opts.otherwise: what the view shows instead where the agents' rules do not
   apply (a project Rihmasto builds itself); kept hidden while they do, so the page never says both. */
export function agentRulesSection(pid, opts) {
  const otherwise = (opts || {}).otherwise || null;
  const holder = h("div", { class: "agr", "data-pid": pid, "aria-live": "polite" }, h("p", { class: "muted small", role: "status" }, "Reading which coding agent reads which rules…"));
  const gov = governPanel(pid, "agent_rules");   // now vs should, audit or enforce here (FR-GVA1)
  const paint = () => api("GET", "/api/projects/" + enc(pid) + "/agent-rules").then((v) => {
    if (otherwise) otherwise.hidden = !!v.applies;
    if (!v.applies) { fill(holder); holder.hidden = true; return; }
    fill(holder, h("div", { class: "dv-lede agr-lede" }, h("p", { class: "dv-tells" }, datum(v.lede.tells)),
      v.lede.do ? h("p", { class: "dv-do" }, icon("arrow-right"), " ", datum(v.lede.do)) : null,
      h("div", { class: "btns" }, askButton("Which agents read which rules here?", "Ask Rihma", "agr-ask"))),
    stripCard(pid, paint), gov, fixesPanel({ project: pid, area: "context" }),
    h("div", { class: "agr-grid" }, agentsCard(pid, v), driftCard(pid, v, paint), recordCard(pid, v, paint), sourcesCard(v)),
    contextMatrix());
    const focus = S.route && S.route.focus;
    const el = focus && holder.querySelector('[data-id="agr-' + focus + '"]');
    if (el) el.scrollIntoView({ block: "start" });
  }).catch((e) => {
    if (otherwise) otherwise.hidden = false;
    if (!(e instanceof AuthError)) fill(holder, h("p", { class: "note warning" }, icon("alert"), h("span", null, "The agents' rules could not be read: " + e.message)));
  });
  paint();
  return holder;
}

/* Sessions per coding agent on this computer, each a link into its Swarm lane: the Agent sessions view's first card. */
export function sessionsCard(pid) {
  const box = h("div", { "data-id": "agr-sessions" }, h("p", { class: "muted small" }, "Reading the coding agents' sessions…"));
  api("GET", "/api/projects/" + enc(pid) + "/agent-rules").then((v) => {
    const rows = (v.agents || []).filter((r) => r.working);
    fill(box, rows.length ? h("ul", { class: "plain agr-src" }, rows.map((r) => h("li", null,
      h("p", null, h("b", null, r.word), " ", chip(TONE[r.state], ICON[r.state], WORD[r.state] || r.state)),
      h("p", { class: "small" }, [r.sessions.length ? plural(r.sessions.length, "session") + " on this computer" : null, r.posts ? plural(r.posts, "post") + " in the agent channel" : null].filter(Boolean).join(", "),
        r.last_at ? ", last " + localDateTime(r.last_at) : ""),
      h("ul", { class: "plain small agr-lanes" }, r.sessions.slice(0, 6).map((s) => h("li", null,
        h("a", { href: link(pid, "swarm", s.lane), "data-key": "agr-lane:" + s.lane }, icon("arrow-right"), " ", r.word + " " + s.id),
        s.active ? chip("good", "activity", "active now") : null, s.title ? [" ", datum(s.title)] : null))))))
      : h("div", null, h("p", { class: "dv-tells" }, "No coding agent session ran in this project's folders on this computer, and none posted to its channel."),
        (v.cannot_see || []).length ? h("ul", { class: "plain small muted" }, v.cannot_see.map((x) => h("li", null, datum(x)))) : null,
        h("div", { class: "btns" }, h("a", { class: "btn small primary", href: link(pid, "swarm"), "data-key": "agr-connect" }, icon("plug"), h("span", { class: "lbl" }, "Connect an agent on the Swarm")))));
  }).catch((e) => { if (!(e instanceof AuthError)) fill(box, h("p", { class: "muted small" }, e.message)); });
  return card({ title: "Sessions per coding agent", icon: "bot", id: "agr-sess", dataId: "agr-sessions",
    info: "Read from the coding agents' own session files on this computer, matched to the project's folders. Each session opens its lane on the Swarm." }, box);
}

/* What the coding agents are given, in one card for the Context view: one line per agent, with its rules. */
export function codingAgentsCard(pid) {
  const box = h("div", null, h("p", { class: "muted small" }, "Reading what the coding agents are given…"));
  api("GET", "/api/projects/" + enc(pid) + "/agent-rules").then((v) => {
    if (!v.applies) { fill(box); return; }
    fill(box, h("p", { class: "dv-tells" }, datum(v.lede.tells)),
      v.agents.length ? h("ul", { class: "plain agr-src" }, v.agents.slice(0, 6).map((r) => h("li", null,
        chip(TONE[r.state], ICON[r.state], r.word), " ", h("span", { class: "small" }, plural(r.counts.instructions, "rule file")
          + (r.counts.skills ? ", " + plural(r.counts.skills, "skill") : "") + (r.working ? "; worked here" : ""))))) : null,
      h("div", { class: "btns" }, h("a", { class: "btn small", href: link(pid, "aitools"), "data-key": "agr-open-aitools" }, icon("arrow-right"), h("span", { class: "lbl" }, "Open what each agent reads"))));
  }).catch((e) => { if (!(e instanceof AuthError)) fill(box, h("p", { class: "muted small" }, e.message)); });
  return card({ title: "What the coding agents are given", icon: "bot", id: "cx-coding", dataId: "cx-coding",
    info: "The coding agents working on the project (Claude Code, Cursor, Codex...) read the project's own rule files; Rihma's own agents are given the packs below." }, box);
}
