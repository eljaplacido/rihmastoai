/* What waits on a decision, by cause and by how long (FR-DEC1; FB-0014 for Inbox, Decide what matters and Triage).

   One view, from GET /api/decide (kernel/decide_queue.py), on four pages: Decide what matters across projects
   (#/decide), a project's Decide what matters (#/p/<pid>/triage), and, compact, the top of the Inbox (all projects
   and one project's). Top to bottom:

   - the sentence of it all, written by the kernel from its own numbers;
   - the numbers as buttons (waiting on a person, holding work up, past the 4 h target, the oldest wait, from the
     projects' own plans, what Rihma can settle): each filters the chart to the rows behind it;
   - what is missing and its fix (a repository never read for what it asks to decide), applied on one confirmation;
   - the wait-age chart: every waiting thing a row, grouped by cause with the causes that hold work up first, its
     bar as long as it has waited on a log scale with the 4 h target marked, its tone saying within the target,
     past it, or past a day (with words, never colour alone); a row opens the drill drawer (its record, the file it
     is kept in, every recorded step that names it, who decides it and its actions);
   - Rihma's proposals ticked in the rows they belong to, and one Settle that applies the ticked ones in one signed
     batch, its progress live item by item (batches.js), its result with a link to each item;
   - on the pages that are not compact: each project's row (now against what it should be: the scorecard's
     decisions area), Rihma suggests for this area, and the standing rules (only audit and trace, or apply by a rule)
     with the change to make, signed.

   Classes only (the CSP): decide.css; sizes through the CSSOM. */

import { S, h, fill, icon, chip, button, api, enc, link, plural, say, signed, needPerson, openModal, closeModal, AuthError, num, personaLabel, inboxPersona } from "./core.js";
import { pick, datum, localDateTime, titleOf } from "./words.js";
import { openDrawer } from "./tracedrawer.js";
import { matrix } from "./scorecard.js";
import { fixesPanel, confirmFix } from "./fixes.js";
import { openAssistant, send as askRihma } from "./assistant.js";
import { followBatch } from "./batches.js";

const COMPACT_ROWS = 6;
const VERDICT = {
  assume: ["go on with its suggested answer", "assume"], defer: ["defer it until it matters", "defer"],
  approve: ["approve it (low risk)", "approve"], defer_convention: ["set Rihmasto's own convention items aside", "defer convention items"],
  reject_stale: ["turn down items from an old plan", "reject stale"], accept_current: ["accept what the project's own files say", "accept current"],
};
const TONE_WORD = { good: "within the target", warning: "past the target", critical: "past a day", neutral: "time not recorded" };
const SOURCE_ICON = { card: "inbox", action: "bot", ask: "users", assumption: "pulse", repo: "folder" };

// "as": the persona the person signs with, preferred where it may decide, as the signed write prefers it.
function lens() { return "persona=" + enc(inboxPersona() || "") + "&as=" + enc(S.persona || ""); }
function url(pid) { return "/api/decide?" + lens() + (pid ? "&project=" + enc(pid) : ""); }
// Rihmasto itself has no Decide what matters tab: its Inbox carries the same chart.
function pageOf(pid) { return link(pid, String(pid).startsWith("_") ? "inbox" : "triage"); }
// A repository proposal's id ("align:defer_convention") is a key, not a name: its title says what it is.
function nameOf(it) { return it.source === "repo" || String(it.ref || "").startsWith("align:") ? it.title || it.ref : it.ref; }
function verdictWord(v) { const w = VERDICT[v] || [v, v]; return pick(w[0], w[1]); }
function late(q, i) { return i.source !== "repo" && i.wait_h !== null && i.wait_h > q.target_hours; }

// The numbers, each a filter of the chart: [key, label, the stat, the rows behind it].
const TILES = [
  ["open", "Waiting on a person", (q) => q.stats.open, (q, i) => i.source !== "repo"],
  ["blocking", "Holding work up", (q) => q.stats.blocking, (q, i) => i.blocking],
  ["late", "Past the 4 h target", (q) => q.stats.over_target, (q, i) => late(q, i)],
  ["repo", "From the projects' own plans", (q) => q.stats.repo, (q, i) => i.source === "repo"],
  ["settle", "Rihma can settle", (q) => q.stats.proposals, (q, i) => !!i.proposal && i.yours],
];

function tiles(q, st, redraw) {
  const oldest = q.items.filter((i) => i.source !== "repo" && i.wait_h !== null).sort((a, b) => b.wait_h - a.wait_h)[0];
  const tile = (key, label, n, onclick, tone) => h("button", { type: "button", class: "dq-tile" + (tone ? " st-" + tone : ""),
    "aria-pressed": String(st.filter === key), "data-key": "dq-tile:" + key, "data-control": "decide_row",
    "aria-label": label + ": " + n + (st.filter === key ? ". Showing only these; press again for all" : ". Show only these"), onclick },
  h("span", { class: "dq-n" }, n), h("span", { class: "dq-tl" }, label));
  return h("div", { class: "dq-tiles", role: "group", "aria-label": "What waits, in numbers" },
    TILES.map(([key, label, stat]) => tile(key, key === "repo" && q.scope ? "From its own plans" : label, num(stat(q)), () => { st.filter = st.filter === key ? null : key; redraw(); },
      key === "blocking" && q.stats.blocking ? "warning" : key === "late" && q.stats.over_target ? "warning" : null)),
    tile("oldest", "Oldest wait", oldest ? oldest.wait_said : "none", () => (oldest ? openItem(oldest.project, oldest.ref, redraw) : null),
      oldest ? oldest.tone : null));
}

// -- the drill drawer ------------------------------------------------------------------------------------------

function stepsOf(trail) {
  return (trail || []).map((s) => ({ icon: "layers", at: s.at, id: "L-" + s.seq,
    text: (s.what || String(s.kind || "").replace(/_/g, " ")) + (s.who && s.who.name ? " · " + s.who.name : "") })).reverse();
}

function facts(d) {
  const it = d.item;
  const who = it.deciders.length ? it.deciders.map(personaLabel).join(" or ") : pick("anyone with a role here", "any persona");
  const row = (k, v) => (v ? h("div", null, h("dt", null, k), h("dd", null, v)) : null);
  return h("dl", { class: "kv dq-facts" },
    row("Why it waits", datum(d.cause.label + ": " + it.why)),
    row("Raised", it.created ? localDateTime(it.created) : null),
    row("Waited", it.wait_h !== null ? it.wait_said + " (" + TONE_WORD[it.tone] + "; the target is " + d.target_hours + " h)" : TONE_WORD.neutral),
    row("Who decides", who + (it.decide_as ? "; you would sign as " + personaLabel(it.decide_as) : it.yours ? "" : "; not you here")),
    row("Rihma proposes", it.proposal ? datum(verdictWord(it.proposal.verdict) + ": " + it.proposal.said) : null),
    row("Stays with a person", !it.proposal && it.stays ? datum(it.stays) : null),
    row("Risk", it.risk ? it.risk : null),
    row("Items", it.count > 1 ? num(it.count) : null));
}

function itemActions(d, after) {
  const it = d.item;
  const acts = [];
  if (it.proposal && it.yours) {
    acts.push({ label: "Settle just this one", icon: "check", kind: "primary", key: "dq-one:" + it.key, control: "decide_apply",
      onclick: async (e, dr) => { if (await settle([it.key], it.project, null)) { dr.close(); if (after) after(); } } });
  }
  const where = { card: "Decide it in the Inbox", action: "Decide it in People in the loop", ask: "Answer it in People in the loop",
    assumption: "Confirm or correct it", repo: "Open the project's alignment" }[it.source];
  acts.push({ label: where, icon: "arrow-right", href: it.href, key: "dq-go:" + it.key });
  acts.push({ label: "Ask Rihma why it waits", icon: "bot", key: "dq-ask:" + it.key, onclick: () => {
    openAssistant();
    askRihma("Which decisions wait on me in " + titleOf(it.project, it.project_title) + ", and why does " + it.ref + " wait?");
  } });
  return acts;
}

export function openItem(pid, ref, after) {
  return openDrawer({ title: ref, icon: "inbox", load: async () => {
    const d = await api("GET", "/api/decide/item?project=" + enc(pid) + "&ref=" + enc(ref) + "&" + lens());
    const it = d.item;
    return { title: nameOf(it) + " · " + titleOf(it.project, it.project_title), icon: SOURCE_ICON[it.source] || "inbox",
      state: { tone: it.tone, icon: "clock", text: it.wait_h !== null ? "waited " + it.wait_said : "time not recorded" },
      what: it.title, source: { path: "projects/" + it.project + "/" + d.file, label: pick("Where it is kept", "File") },
      steps: stepsOf(d.trail), stepsTitle: pick("What happened to it", "Ledger trail"), body: () => facts(d),
      record: d.record, recordId: ref, actions: itemActions(d, after) };
  } });
}

// -- the chart -------------------------------------------------------------------------------------------------

function scaleOf(rows) {
  const max = Math.max(24, ...rows.map((i) => i.wait_h || 0));
  return (hrs) => (hrs === null || hrs === undefined ? 0 : Math.max(2, Math.log1p(hrs) / Math.log1p(max) * 100));
}

function bar(q, i, scale) {
  return h("span", { class: "dq-bar-w", "aria-hidden": "true" },
    h("span", { class: "dq-bar st-fill st-" + i.tone + (i.wait_h === null ? " st-nm" : ""), style: { "--w": scale(i.wait_h) + "%" } }),
    h("span", { class: "dq-target", style: { "--t": scale(q.target_hours) + "%" } }));
}

function proposalCell(i, st, sync) {
  if (i.proposal && i.yours) {
    const box = h("input", { type: "checkbox", checked: st.picked.has(i.key), "data-key": "dq-pick:" + i.key,
      "aria-label": "Include " + i.ref + " in the batch Rihma settles" });
    box.addEventListener("change", () => { if (box.checked) st.picked.add(i.key); else st.picked.delete(i.key); sync(); });
    return h("label", { class: "dq-prop dq-yes" }, box, h("span", { class: "small" }, "Rihma: ", datum(verdictWord(i.proposal.verdict))));
  }
  const who = i.yours ? pick("Stays with you:", "Yours to decide:") : "Waits on " + (i.deciders.map(personaLabel).join(" or ") || "someone") + ":";
  const verb = { card: "decide it", action: "decide it", ask: "answer it", assumption: "confirm it", repo: "open it" }[i.source] || "open it";
  return h("span", { class: "dq-prop small" }, icon(i.yours ? "user" : "users"), " ", h("span", { class: "muted" }, who), " ",
    h("a", { href: i.href, "data-control": "triage_open", "data-key": "dq-go:" + i.key, "aria-label": verb + ": " + i.ref }, verb));
}

function row(q, i, st, scale, sync, after) {
  const all = !q.scope;
  const label = (all ? titleOf(i.project, i.project_title) + " · " : "") + i.ref + ": " + i.title + ". Waited " + i.wait_said
    + " (" + TONE_WORD[i.tone] + "). " + (i.blocking ? "Holds work up. " : "") + "Open its record";
  return h("li", { class: "dq-row" + (i.blocking ? " is-blocking" : ""), "data-key": "dq-row:" + i.key, "data-source": i.source },
    h("button", { type: "button", class: "dq-open", "data-control": "decide_row", "aria-label": label, onclick: () => openItem(i.project, i.ref, after) },
      h("span", { class: "dq-who" }, icon(SOURCE_ICON[i.source] || "inbox"), all ? h("b", null, datum(titleOf(i.project, i.project_title))) : null,
        h("span", { class: "mono small" }, i.ref), i.count > 1 ? h("span", { class: "chip neutral" }, num(i.count)) : null),
      h("span", { class: "dq-t" }, datum(i.title)),
      bar(q, i, scale),
      h("span", { class: "dq-age small" }, i.wait_h !== null ? i.wait_said : "—")),
    proposalCell(i, st, sync));
}

function chart(q, st, sync, after, compact) {
  const keep = st.filter ? (TILES.find((t) => t[0] === st.filter) || [])[3] : null;
  const rows = q.items.filter((i) => !keep || keep(q, i));
  if (!rows.length) {
    return h("div", { class: "empty teach", "data-empty": "decide" }, h("span", { class: "empty-ic" }, icon("check-circle")),
      h("p", { class: "empty-t" }, st.filter ? "Nothing of this kind waits." : "Nothing waits on a decision here."),
      h("p", { class: "empty-how" }, "A decision appears here when work waits on a person: a question, a plan or release to accept, a stuck "
        + "task, an agent that asked before acting, or what a project's own plans ask you to accept."));
  }
  const scale = scaleOf(rows);
  const shown = compact ? rows.slice(0, COMPACT_ROWS) : rows;
  const groups = q.groups.map((g) => [g, shown.filter((i) => i.cause === g.cause)]).filter(([, r]) => r.length);
  return h("div", { class: "dq-chart" },
    h("p", { class: "dq-key small muted" }, h("span", { class: "dq-sw st-fill st-good" }), " within " + q.target_hours + " h ",
      h("span", { class: "dq-sw st-fill st-warning" }), " past the target ", h("span", { class: "dq-sw st-fill st-critical" }),
      " past a day · the line marks " + q.target_hours + " h; bars on a log scale"),
    groups.map(([g, r]) => h("section", { class: "dq-group" + (g.blocking ? " blocking" : ""), "aria-label": g.label },
      h("h3", { class: "dq-gh" }, g.blocking ? chip("warning", "alert", pick("Holds work up", "Blocking")) : null, datum(g.label),
        h("span", { class: "count", "aria-label": plural(g.count, "item") }, num(g.count))),
      h("p", { class: "small muted dq-why" }, datum(g.why)),
      h("ol", { class: "plain dq-rows" }, r.map((i) => row(q, i, st, scale, sync, after))))),
    compact && rows.length > shown.length ? h("p", { class: "small" }, (rows.length - shown.length) + " more: ",
      h("a", { href: q.scope ? pageOf(q.scope) : "#/decide", "data-key": "dq-more" }, "see every one in Decide what matters")) : null);
}

// -- settling Rihma's proposals ----------------------------------------------------------------------------------

async function settle(keys, project, slot) {
  if (!needPerson()) return null;
  const stop = slot ? followBatch("decide", slot) : null;
  try {
    const out = await api("POST", "/api/decide/apply", Object.assign({ keys }, project ? { project } : {}, signed()));
    say(out.said, out.left.length ? "warning" : "good");
    return out;
  } catch (e) {
    if (!(e instanceof AuthError)) say("Not settled: " + e.message, "warning");
    return null;
  } finally { if (stop) stop(); }   // at once: a last poll must never paint over the result
}

function confirmSettle(q, st, done) {
  const take = q.items.filter((i) => st.picked.has(i.key));
  const byProject = {};
  take.forEach((i) => { (byProject[i.project] = byProject[i.project] || []).push(i); });
  const slot = h("div", { class: "dq-live", "aria-live": "polite" });
  const go = button("Settle " + plural(take.reduce((n, i) => n + i.count, 0), "decision"), { icon: "check", kind: "primary",
    key: "dq-confirm", control: "decide_apply", onclick: async () => {
      go.disabled = true;
      const out = await settle(take.map((i) => i.key), q.scope, slot);
      if (!out) { go.disabled = false; return; }
      fill(slot, resultBox(out));
      fill(btns, h("a", { class: "btn small", href: "#/jobs", "data-key": "dq-to-jobs" }, icon("terminal"), h("span", { class: "lbl" }, "See it on Jobs")),
        button("Close", { kind: "small", key: "dq-close", onclick: () => { closeModal(); done(); } }));
    } });
  const btns = h("div", { class: "btns" }, go, button("Cancel", { kind: "small", key: "dq-cancel", onclick: () => closeModal() }));
  openModal("Let Rihma settle these", h("div", { class: "dq-confirm" },
    h("p", null, "Signed once by you. Each decision is recorded where it lives, signed with the role it needs; the projects' own files "
      + "are never written. What holds work up is not in it."),
    h("ul", { class: "plain dq-confirm-list" }, Object.entries(byProject).map(([pid, rows]) => h("li", null,
      h("b", null, datum(titleOf(pid, rows[0].project_title))),
      h("ul", { class: "plain small" }, rows.map((i) => h("li", null, h("span", { class: "mono" }, i.ref), " ", datum(verdictWord(i.proposal.verdict)),
        i.count > 1 ? " (" + plural(i.count, "item") + ")" : "", ": ", datum(i.title))))))),
    slot, btns), { icon: "sparkles", wide: true });
}

function resultBox(out) {
  return h("div", { class: "dq-result" },
    h("p", null, h("b", null, out.batch + ": "), datum(out.said)),
    out.applied.length ? h("ul", { class: "plain small" }, out.applied.map((a) => h("li", null, icon("check-circle"), " ",
      h("a", { href: a.href }, nameOf(a)), " ", datum(a.did)))) : null,
    out.left.length ? h("ul", { class: "plain small" }, out.left.map((a) => h("li", null, icon("x-circle"), " ",
      a.href ? h("a", { href: a.href }, a.ref || a.key) : (a.ref || a.key), " ", datum(a.why)))) : null);
}

function settleBar(q, st, done) {
  const mine = q.items.filter((i) => i.proposal && i.yours);
  if (!mine.length) {
    return q.proposal.not_yours ? h("p", { class: "small muted dq-settle" }, icon("users"), " Rihma has proposals for "
      + plural(q.proposal.not_yours, "item") + " that another role decides.") : null;
  }
  const count = h("span", { class: "small dq-count" });
  const go = button("Settle", { icon: "check", kind: "primary", key: "dq-settle", "data-control": "decide_apply", onclick: () => {
    if (!st.picked.size) { say("Tick at least one item first.", "warning"); return; }
    confirmSettle(q, st, done);
  } });
  const sync = () => {
    const n = mine.filter((i) => st.picked.has(i.key)).reduce((s, i) => s + i.count, 0);
    count.textContent = plural(st.picked.size, "row") + " ticked";
    go.querySelector(".lbl").textContent = "Settle " + plural(n, "decision");
    go.disabled = !n || null;
  };
  const setAll = (on) => { mine.forEach((i) => (on ? st.picked.add(i.key) : st.picked.delete(i.key))); document.querySelectorAll('[data-key^="dq-pick:"]').forEach((b) => { b.checked = on; }); sync(); };
  st.sync = sync;
  setTimeout(sync, 0);
  return h("section", { class: "card dq-settle", "aria-label": "Rihma's proposals" },
    h("p", null, icon("sparkles"), " ", h("b", null, "Rihma can settle " + plural(q.proposal.count, "decision") + ". "),
      datum(Object.entries(q.proposal.by_verdict).map(([v, n]) => n + " " + verdictWord(v)).join("; ")),
      ". Each is ticked below; untick any to keep it. What holds work up stays with you."),
    h("div", { class: "btns" }, go, button("Tick all", { kind: "small", key: "dq-all", onclick: () => setAll(true) }),
      button("Untick all", { kind: "small", key: "dq-none", onclick: () => setAll(false) }), count));
}

// -- standing rules, per-project rows and what is missing ----------------------------------------------------------

function ruleButton(s, after) {
  const r = s.rules;
  const set = (preset, label) => button(label, { kind: "small", key: "dq-rule:" + s.project + ":" + preset, control: "act_auto", onclick: async () => {
    if (!needPerson()) return;
    try {
      await api("PUT", "/api/projects/" + enc(s.project) + "/approval-rules", Object.assign({ preset,
        reason: preset === "strict" ? "back to audit and trace: every action waits for a person" : "set from Decide what matters" }, signed()));
      say(preset === "strict" ? "Every agent action in " + s.title + " now waits for a person." : "Low-risk agent actions in " + s.title
        + " are now approved at once by a rule in your name; every other one still waits.", "good");
      if (after) after();
    } catch (e) { if (!(e instanceof AuthError)) say("Not changed: " + e.message, "warning"); }
  } });
  if (r.active) return set("strict", "Back to audit only");
  return r.asked ? set("balanced", "Approve low-risk agent actions by rule") : null;
}

function rulesPanel(q, after) {
  const told = q.projects.filter((s) => s.rules.mode === "apply" || s.rules.asked);
  const quiet = q.projects.length - told.length;
  return h("section", { class: "card dq-rules", "aria-labelledby": "dq-rules-h" },
    h("h3", { class: "card-t", id: "dq-rules-h" }, icon("shield"), " How decisions are taken: only audit and trace, or apply by a rule"),
    h("p", { class: "small" }, "Audit and trace: every decision waits for a person and each one is recorded. Apply by a rule: a rule you set "
      + "decides the routine ones in your name (low-risk agent actions, or a kind of decision you delegate for up to a week); a critical one never."),
    told.length ? h("ul", { class: "plain dq-rule-list" }, told.map((s) => h("li", { "data-key": "dq-rules:" + s.project },
      h("b", null, datum(titleOf(s.project, s.title))), " ",
      s.rules.mode === "apply" ? chip("info", "sparkles", "Apply by rule") : chip("neutral", "eye", "Audit and trace"), " ",
      h("span", { class: "small" }, datum(ruleWords(s.rules))), " ", ruleButton(s, after)))) : null,
    quiet ? h("p", { class: "small muted" }, (q.scope ? "This project only audits and traces, and its coding agents"
      : plural(quiet, "project") + (told.length ? " more" : "") + (quiet === 1 ? " only audits and traces, and its coding agents" : " only audit and trace, and their coding agents"))
      + " never asked before acting, so no risky action was held for you there. ",
    h("a", { href: "#/agents", "data-key": "dq-connect" }, "Connect a coding agent"), " so it asks first.") : null);
}

function ruleWords(r) {
  const bits = [];
  if (r.active) bits.push("agent actions up to " + r.max_risk + " risk approved by rule " + r.id + " (" + r.by + ") until " + String(r.until).slice(0, 10)
    + ", " + r.approved_today + " today");
  else if (r.asked) bits.push(r.asked + " agent action" + (r.asked === 1 ? "" : "s") + " asked so far, each waiting for a person");
  r.delegations.forEach((d) => bits.push(d.kinds.join(", ") + " delegated by " + d.by + " (" + d.id + ") until " + String(d.until).slice(0, 10)));
  return bits.join("; ");
}

function missingNotes(q, after) {
  if (!q.missing.length) return null;
  const byFix = {};
  q.missing.forEach((m) => { (byFix[m.fix || "-"] = byFix[m.fix || "-"] || []).push(m); });
  return h("section", { class: "dq-missing", "aria-label": "What cannot be known yet" }, Object.entries(byFix).map(([fid, rows]) => {
    const pids = rows.map((m) => m.project);
    const fix = fid === "-" ? null : button(rows.length > 1 ? "Read all " + rows.length + " now" : "Read it now", { icon: "refresh", kind: "small primary",
      key: "dq-fix:" + fid, "data-control": "fixes_apply", onclick: async () => {
        try {
          const out = await api("GET", "/api/fixes");
          const found = (out.fixes || []).find((f) => f.id === fid);
          if (!found) { say("Rihma has no such fix now: it may be done already.", "info"); if (after) after(); return; }
          confirmFix(found, pids.filter((p) => found.projects.includes(p)), () => { if (after) after(); });
        } catch (e) { if (!(e instanceof AuthError)) say(e.message, "warning"); }
      } });
    return h("div", { class: "note warning", "data-key": "dq-missing:" + fid },
      icon("alert"), h("div", null, rows.length > 1 ? h("ul", { class: "plain" }, rows.map((m) => h("li", null, datum(m.said)))) : datum(rows[0].said),
        fix ? h("p", { class: "btns" }, fix) : null));
  }));
}

// A project's tab shows that project's row only, with the way to every project's (SW-decide-2).
function projectGrid(after, pid) {
  const box = h("section", { class: "section dq-grid", "aria-labelledby": "dq-grid-h" },
    h("h3", { class: "label-h", id: "dq-grid-h" }, pid ? "This project, now against what it should be" : "Each project, now against what it should be"),
    h("p", { class: "muted small", "aria-busy": "true" }, "Reading each project…"));
  api("GET", "/api/scorecard?area=decide" + (pid ? "&project=" + enc(pid) : "") + "&persona=" + enc(S.persona || "")).then((grid) => {
    fill(box, box.firstChild, matrix(grid, { title: "Project", control: "decide_row", rowHref: (r) => pageOf(r.project),
      onCell: (c, r) => (c.fix ? fixFor(c.fix, r.project, after) : (window.location.hash = (c.evidence_href || pageOf(r.project)).replace(/^#/, ""))) }),
      pid ? h("p", { class: "muted small" }, h("a", { href: "#/decide", "data-key": "dq-every" }, "Every project in Decide what matters", icon("arrow-right"))) : null);
  }).catch((e) => { if (!(e instanceof AuthError)) fill(box, box.firstChild, h("p", { class: "note warning" }, icon("alert"), " " + e.message)); });
  return box;
}

async function fixFor(fid, pid, after) {
  try {
    const out = await api("GET", "/api/fixes?project=" + enc(pid));
    const fix = (out.fixes || []).find((f) => f.id === fid);
    if (fix) confirmFix(fix, [pid], () => { if (after) after(); });
    else say("Rihma has no such fix here now.", "info");
  } catch (e) { if (!(e instanceof AuthError)) say(e.message, "warning"); }
}

/* The view. opts: { project (a pid, or none for every project), compact (the Inbox's strip) }. */
export function decideQueue(opts) {
  const o = opts || {};
  const st = { filter: null, picked: new Set(), first: true, sync: () => null };
  const root = h("div", { class: "dq" + (o.compact ? " dq-compact" : ""), "data-panel": "decide" },
    h("p", { class: "muted", "aria-busy": "true" }, "Reading what waits on a decision…"));
  const load = async () => {
    let q;
    try { q = await api("GET", url(o.project)); } catch (e) {
      if (e instanceof AuthError) return;
      fill(root, h("div", { class: "note critical" }, icon("alert"), h("span", null, "What waits could not be read: " + e.message)));
      return;
    }
    if (st.first) { q.items.forEach((i) => { if (i.proposal && i.yours) st.picked.add(i.key); }); st.first = false; }
    const redraw = () => draw(q);
    draw(q, redraw);
  };
  const draw = (q) => {
    const after = () => { st.first = true; st.picked.clear(); load(); };
    const sync = () => st.sync();
    fill(root,
      h("p", { class: "lede dq-said" }, datum(q.said)),
      tiles(q, st, () => draw(q)),
      missingNotes(q, after),
      settleBar(q, st, after),
      chart(q, st, sync, after, o.compact),
      o.compact ? null : [projectGrid(after, o.project || null), fixesPanel({ project: o.project || null, area: "decide" }), rulesPanel(q, after)]);
  };
  load();
  return root;
}
