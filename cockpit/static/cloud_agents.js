/* Cloud and remote agents (FR-CLD1, FR-CLD2): what agents working away from this computer did on a project.

   - The project view "Cloud agents" (#/p/{pid}/cloud): the next step first, Read now, Follow every 15 minutes (only
     when no automation follows the project yet, confirmed first) and Ask Rihma; the counts (a figure that needs
     GitHub says "not measured" with the reason when GitHub was not read, never 0; each jumps to its list); what
     could not be read with its fix as a button (Test connection: GitHub, Sync now, Declare an identity), leading
     when pull requests were not read; Needs you (the outputs on your turn, then failed CI, with Open, Reply and
     Seen); every output (pull request, pushed branch, commit) with its state, whose turn it is, the agent and the
     rule that named it; and who counts as an agent (this project, all projects, the shipped rules).
   - An output opens in the drawer: its trail (records, channel posts, asks) and Reply to the agent, which says first
     where the words go and as whom (posted on the pull request in a solo home, else drafted to paste).
   - Agent activity (#/agents): what waits on you from every project's cloud agents, and who counts as an agent for
     all projects.
   Every write is signed with the person chip's name and persona. Reads record nothing. */

import { h, fill, icon, chip, button, api, enc, card, act, say, needPerson, signed, plural, segmented, local, ago, openModal, closeModal } from "./core.js";
import { pick, datum, emptyState } from "./words.js";
import { openDrawer } from "./tracedrawer.js";
import { askButton } from "./devboard.js";
import { reachResult } from "./asks.js";

const WINDOWS = [["24h", "24 hours"], ["7d", "7 days"], ["30d", "30 days"]];
const STATE = {
  draft: ["info", "edit", "Draft"], ci_running: ["info", "refresh", "Checks running"], ci_failed: ["critical", "x-circle", "CI failed"],
  waiting_review: ["warning", "eye", "Waits for your review"], changes_requested: ["serious", "message-square", "Changes requested"],
  approved: ["warning", "check", "Approved: merge it"], merged: ["good", "check", "Merged"], closed: ["neutral", "x", "Closed"],
  pushed: ["info", "upload", "Pushed"], committed: ["neutral", "diamond", "Committed"],
};
const TURN = { person: ["warning", "user", "Your turn"], agent: ["info", "bot", "The agent's turn"], nobody: ["neutral", "clock", "Nothing waits"] };
const KEYS = [["logins", "Account (login)"], ["labels", "Label"], ["trailers", "Commit trailer"], ["branch_prefixes", "Branch prefix"],
  ["session_links", "Session link"], ["workflows", "Workflow"]];
const KINDS = [["coding_agent", "Coding agent"], ["dependency_bot", "Dependency bot"], ["ci_bot", "CI bot"], ["scheduled", "Scheduled agent"], ["other", "Other"]];
const FOLLOW_DRAFT = { name: "Cloud agents, every 15 minutes", trigger: { kind: "schedule", every: "15m" }, action: { kind: "cloud_follow" } };

function stateChip(s) { const w = STATE[s] || ["neutral", "diamond", s]; return chip(w[0], w[1], w[2]); }
function turnChip(t) { const w = TURN[t] || TURN.nobody; return chip(w[0], w[1], w[2]); }
function what(o) { return o.kind === "pr" ? "PR #" + o.number : o.kind === "branch" ? "Branch " + o.branch : o.kind === "run" ? "Run of " + (o.workflow || "a workflow") : "Commit " + (o.sha12 || o.id); }
function unmeasured(n) { return n === null || n === undefined; }
function figure(n) { return unmeasured(n) ? h("span", { class: "muted" }, pick("not measured", "n/m")) : h("b", null, String(n)); }
function notRead(v) { return (v.cannot_see[0] || {}).said || "GitHub was not read"; }
function needsYouRows(v) {
  return [...v.outputs.filter((o) => o.turn === "person"), ...v.outputs.filter((o) => o.turn !== "person" && o.state === "ci_failed")];
}

export function githubLink(url, label, key) {
  // an address the server rebuilt from the repository and number; it opens outside the cockpit, never with its opener
  return h("a", { href: url, target: "_blank", rel: "noopener noreferrer", class: "btn small", "data-control": "cloud_open_github",
    "data-key": key || "cl-gh:" + url }, icon("link"), h("span", { class: "lbl" }, label || "Open on GitHub"));
}

function jump(id) {
  const el = document.getElementById(id);
  if (!el) return;
  el.scrollIntoView({ block: "start" });
  const first = el.querySelector("button, a, input");
  if (first) first.focus({ preventScroll: true });
}

function kpis(v) {
  const k = v.kpis;
  // each tile jumps to its list; a figure that is not measured says why in its title, never 0
  const tile = (key, n, label, tone, to) => h("button", { type: "button", class: "cl-kpi st-" + (n ? tone : "neutral"), "data-key": "cl-kpi:" + key,
    title: unmeasured(n) ? "Not measured: " + notRead(v) : label + ": show the list", "aria-label": (unmeasured(n) ? "not measured" : n) + " " + label,
    onclick: () => jump(to) }, figure(n), h("small", null, label));
  return h("div", { class: "cl-kpis" }, tile("outputs", k.outputs, "outputs", "info", "cl-list"), tile("you", k.waiting_on_you, "wait on you", "warning", "cl-needs"),
    tile("agent", k.waiting_on_agent, "wait on the agent", "info", "cl-list"), tile("ci", k.ci_failing, "failed CI", "critical", "cl-needs"),
    tile("merged", k.merged, "merged", "good", "cl-list"));
}

function testGithub(key) {
  // Test connection: GitHub, in place: the verdict and its steps (kernel/reach.py doctor "github"); it reads only
  const out = h("div", { class: "rc-out", role: "status", "aria-live": "polite" });
  const box = h("div", { class: "rc-box" });
  fill(box, button("Test connection: GitHub", { icon: "plug", kind: "small", key, control: "reach_test", onclick: () => act(box, async () => {
    const r = await api("POST", "/api/reach", { target: "github" });
    fill(out, reachResult(r, [], out));
  }) }), out);
  return box;
}

function syncNow(pid, repaint) {
  return button("Sync now", { icon: "refresh", kind: "small", key: "cl-fix:sync", control: "data_sync", onclick: (e) => act(e.target.closest(".note"), async () => {
    if (!needPerson()) return;
    const r = await api("POST", "/api/projects/" + enc(pid) + "/data/sync", signed());
    say(r && r.said ? r.said : "Synced.", (r && r.tone) || "good"); repaint();
  }) });
}

function declareFix() {
  return button("Declare an identity", { icon: "plus", kind: "small", key: "cl-fix:declare", control: "cloud_identity_add", onclick: () => {
    jump("cl-ids-h");
    const name = document.querySelector("[data-key='cl-id-name']");
    if (name) name.focus();
  } });
}

function fixFor(pid, c, repaint, reach) {
  if (c.control === "reach_test") return reach ? testGithub("cl-fix:reach") : null;
  if (c.control === "data_sync") return syncNow(pid, repaint);
  return null;
}

function cannotSee(pid, v, repaint, reach) {
  const notes = v.cannot_see.map((c) => h("div", { class: "note warning" }, icon("alert"),
    h("div", null, h("p", null, datum(c.said)), c.fix.length ? h("ul", { class: "small" }, c.fix.map((f) => h("li", null, datum(f)))) : null,
    fixFor(pid, c, repaint, reach))));
  if ((v.unmatched || []).length) {
    notes.push(h("div", { class: "note info" }, icon("info"), h("div", null,
      h("p", null, "Branches such as ", h("code", { "data-ud": "" }, v.unmatched[0]), " matched no agent rule. If an agent made them, declare what names it."),
      declareFix())));
  }
  return notes.length ? h("div", { class: "cl-cannot", "data-control": "cloud_why" }, notes) : null;
}

function seenButton(pid, o, seq, key) {
  // Seen records review_marked on the output's own ledger record (the Review's item); shown only once it is recorded
  if (!seq) return null;
  return button("Seen", { icon: "eye", kind: "small quiet", key, control: "review_mark", onclick: (e) => act(e.target.closest(".btns"), async () => {
    if (!needPerson()) return;
    await api("POST", "/api/review/mark", Object.assign({ items: [pid + "/ledger/" + seq] }, signed()));
    say("Marked seen: " + what(o) + ". The Review shows it reviewed.", "good");
  }) });
}

function needRow(pid, v, o, repaint) {
  return h("li", { class: "cl-need", "data-id": o.id },
    h("p", null, chip("neutral", o.where === "cloud" ? "cloud" : "bot", (o.label || o.agent) + (o.harness ? " · " + o.harness : "") + " · " + o.where), " ",
      h("b", null, what(o)), " ", datum(o.title || ""), " ", stateChip(o.state), " ",
      chip(o.ci === "failed" ? "critical" : "neutral", "diamond", "CI " + (o.ci || "none")), o.at ? h("small", { class: "muted" }, " " + ago(o.at)) : null),
    h("div", { class: "btns" }, o.url ? githubLink(o.url, "Open on GitHub", "cl-need-gh:" + o.id) : null,
      o.kind === "pr" ? button("Reply", { icon: "send", kind: "small", key: "cl-need-reply:" + o.id, control: "cloud_reply", onclick: () => openOutput(pid, o.id, repaint, true) }) : null,
      seenButton(pid, o, (v.recorded || {})[o.id], "cl-seen:" + o.id)));
}

function needsYou(pid, v, repaint) {
  // the outputs whose turn is the person's, then failed CI; pull requests not read are said, never "nothing waits"
  const rows = needsYouRows(v);
  const head = !v.measured.forge ? h("p", { class: "small muted" }, "Pull requests not measured, so what waits on you there is not known. " + notRead(v))
    : rows.length ? null : h("p", { class: "muted small" }, "Nothing from the agents waits on you in this window.");
  return card({ title: "Needs you", icon: "user", id: "cl-needs-card", info: "The agents' outputs whose turn is yours (a review, a merge), then those whose CI failed." },
    h("div", { id: "cl-needs", "data-control": "cloud_waiting" }, head, rows.length ? h("ul", { class: "plain cl-list" }, rows.map((o) => needRow(pid, v, o, repaint))) : null));
}

function outputRow(pid, o, repaint) {
  return h("li", { class: "cl-row", "data-id": o.id },
    h("button", { type: "button", class: "cl-open", "data-control": "cloud_output", "data-key": "cl-open:" + o.id, onclick: () => openOutput(pid, o.id, repaint) },
      h("span", { class: "cl-what" }, h("b", null, what(o)), " ", datum(o.title || "")),
      h("span", { class: "cl-chips" }, stateChip(o.state), " ", turnChip(o.turn))),
    h("p", { class: "small muted" }, datum(o.by), " · ", o.where, " · ", datum(o.matched_by), o.confidence === "inferred" ? " (inferred)" : "",
      o.at ? " · " + ago(o.at) : ""),
    h("div", { class: "btns" }, o.url ? githubLink(o.url) : null,
      o.kind === "pr" && o.state !== "merged" && o.state !== "closed" ? button("Reply to the agent", { icon: "send", kind: "small", key: "cl-reply:" + o.id,
        control: "cloud_reply", onclick: () => openOutput(pid, o.id, repaint, true) }) : null));
}

function trailEl(t) {
  const rows = [...t.records.map((r) => ["Recorded", r.kind.replace(/_/g, " ") + (r.state ? ": " + r.state : ""), r.at]),
    ...t.posts.map((m) => ["Channel " + m.id, m.text, m.at]), ...t.asks.map((a) => ["Ask " + a.id + " (" + a.state + ")", a.text, a.at])];
  if (!rows.length) return h("p", { class: "muted small" }, "Nothing recorded on it yet: Read now records what is new.");
  return h("ol", { class: "td-steps" }, rows.map(([a, b, at]) => h("li", null, h("b", null, a + ": "), datum(b || ""), at ? h("small", { class: "muted" }, " " + ago(at)) : null)));
}

function replyForm(pid, o, repaint) {
  const box = h("div", { class: "cl-reply", "data-control": "cloud_reply" });
  const text = h("textarea", { rows: "4", maxlength: "4000", "data-key": "cl-reply-text", "aria-label": "Your reply to the agent",
    placeholder: "What should the agent do? (for example: add a test for the timeout)" });
  const draftOnly = h("input", { type: "checkbox", "data-key": "cl-reply-draft" });
  const where = h("p", { class: "small muted", "aria-live": "polite" }, "Reading where your reply would go…");
  const out = h("div", null);
  api("GET", "/api/projects/" + enc(pid) + "/cloud/reply-preview?output=" + enc(o.id) + "&person=" + enc(signed().person || ""))
    .then((p) => fill(where, datum(p.output === null ? p.said : p.said + (p.as ? " as " + p.as : "") + ". It is filed as an ask to " + p.to + ".")))
    .catch((e) => fill(where, e.message));
  const send = button("Send the reply", { icon: "send", kind: "primary small", key: "cl-reply-send", control: "cloud_reply", onclick: () => act(box, async () => {
    if (!needPerson()) return;
    const r = await api("POST", "/api/projects/" + enc(pid) + "/cloud/reply", Object.assign({ output: o.id, text: text.value, post: !draftOnly.checked }, signed()));
    say(r.said, r.posted ? "good" : "info");
    fill(out, r.copy ? h("div", null, h("pre", { class: "mono cl-copy", "data-key": "cl-copy-text" }, r.copy),
      button("Copy", { icon: "copy", kind: "small", key: "cl-copy", onclick: () => navigator.clipboard.writeText(r.copy).then(() => say("Copied: paste it as a comment on the pull request.", "good"), () => say("Select the text and copy it yourself.", "warning")) }),
      r.url ? githubLink(r.url, "Open the pull request") : null) : null);
    repaint();
  }) });
  fill(box, h("label", { class: "field" }, h("span", null, "Your reply"), text),
    h("label", { class: "small" }, draftOnly, " Only draft it for me to paste"), where, h("div", { class: "btns" }, send), out);
  return box;
}

function openOutput(pid, id, repaint, reply) {
  openDrawer({ title: id, icon: "cloud", load: true, what: "Reading the output and its trail…" });
  api("GET", "/api/projects/" + enc(pid) + "/cloud/output?id=" + enc(id)).then((d) => {
    const o = d.output;
    if (!o) { openDrawer({ title: id, icon: "cloud", body: () => h("p", { class: "muted" }, d.said) }); return; }
    openDrawer({ title: what(o), sub: o.title || "", icon: "cloud", state: { tone: (STATE[o.state] || ["neutral"])[0], icon: "diamond", text: (STATE[o.state] || [0, 0, o.state])[2] },
      what: (o.by || o.label || "") + " · " + (o.where || "") + " · " + (o.matched_by || "") + (o.ci ? " · CI " + o.ci : "") + (o.review && o.review !== "none" ? " · review " + o.review : ""),
      body: () => h("div", null, h("div", { class: "btns" }, seenButton(pid, o, d.recorded, "cl-td-seen:" + id),
        askButton(o.kind === "pr" ? "Is CI green on PR " + o.number + "?" : "What did the cloud agents do here today?", "Ask Rihma", "cl-td-ask:" + id)),
        h("h3", null, "Its trail"), trailEl(d.trail),
        o.kind === "pr" && o.state !== "merged" && o.state !== "closed" ? h("div", null, h("h3", null, "Reply to the agent"), replyForm(pid, o, repaint)) : null),
      actions: o.url ? [{ label: "Open on GitHub", icon: "link", href: o.url, control: "cloud_open_github" }] : [] });
    if (reply) setTimeout(() => { const t = document.querySelector("[data-key='cl-reply-text']"); if (t) t.focus(); }, 0);
  }).catch((e) => openDrawer({ title: id, icon: "cloud", error: e.message }));
}

// -- who counts as an agent -------------------------------------------------------------------------------------------

function identityRow(pid, x, scope, ignored, repaint) {
  const matches = Object.entries(x.match || {}).map(([k, v]) => ((KEYS.find((p) => p[0] === k) || [0, k])[1] + ": " + v.join(", "))).join("; ");
  const off = ignored.includes(x.name);
  return h("li", { class: "cl-id" + (off ? " off" : ""), "data-id": scope + ":" + x.name },
    h("b", null, x.label || x.name), " ", h("small", { class: "muted" }, datum(matches)), off ? chip("neutral", "x", "Not an agent here") : null,
    scope === "default" || scope === "platform" ? (pid !== "_factory" ? button(off ? "Count it here again" : "Not an agent here", { kind: "small quiet", key: "cl-ignore:" + x.name,
      "data-control": "cloud_identity_ignore", onclick: (e) => act(e.target.closest("li"), async () => {
        if (!needPerson()) return;
        const r = await api("POST", "/api/projects/" + enc(pid) + "/cloud/identities/ignore", Object.assign({ name: x.name, on: !off }, signed()));
        say(r.said, "good"); repaint();
      }) }) : null) : null,
    scope !== "default" ? button("Remove", { icon: "x", kind: "small quiet", key: "cl-forget:" + scope + ":" + x.name, "data-control": "cloud_identity_remove",
      onclick: (e) => act(e.target.closest("li"), async () => {
        if (!needPerson()) return;
        const r = await api("POST", "/api/projects/" + enc(pid) + "/cloud/identities/remove", Object.assign({ name: x.name, scope }, signed()));
        say(r.said, "good"); repaint();
      }) }) : null);
}

function declareForm(pid, home, repaint) {
  const name = h("input", { maxlength: "40", "data-key": "cl-id-name", placeholder: "nightly-bot", "aria-label": "Agent name" });
  const kind = h("select", { "data-key": "cl-id-kind", "aria-label": "Kind" }, KINDS.map(([v, l]) => h("option", { value: v }, l)));
  const key = h("select", { "data-key": "cl-id-key", "aria-label": "What names it" }, KEYS.map(([v, l]) => h("option", { value: v }, l)));
  const value = h("input", { maxlength: "200", "data-key": "cl-id-value", placeholder: "nightly-bot", "aria-label": "Value" });
  const scope = h("select", { "data-key": "cl-id-scope", "aria-label": "For" }, (home ? [["platform", "All projects"]] : [["project", "This project"], ["platform", "All projects"]]).map(([v, l]) => h("option", { value: v }, l)));
  const form = h("div", { class: "cl-declare", "data-control": "cloud_identity_add" });
  const go = button("Count it as an agent", { icon: "plus", kind: "small primary", key: "cl-id-add", control: "cloud_identity_add", onclick: () => act(form, async () => {
    if (!needPerson()) return;
    const identity = { name: name.value.trim(), kind: kind.value, match: { [key.value]: [value.value.trim()] } };
    const r = await api("POST", "/api/projects/" + enc(pid) + "/cloud/identities", Object.assign({ identity, scope: scope.value }, signed()));
    say(r.said, "good"); repaint();
  }) });
  fill(form, h("div", { class: "cl-form" }, name, kind, key, value, scope, go));
  return form;
}

export function identitiesCard(pid, opts) {
  const o = opts || {};
  const body = h("div", { "data-control": "cloud_identities" }, h("p", { class: "muted" }, "Reading who counts as an agent…"));
  const paint = () => api("GET", "/api/projects/" + enc(pid) + "/cloud/identities").then((d) => {
    const sec = (title, rows, scope) => (rows.length || scope !== "project" ? h("div", null, h("h4", null, title),
      rows.length ? h("ul", { class: "plain cl-ids" }, rows.map((x) => identityRow(pid, x, scope, d.ignored, paint))) : h("p", { class: "muted small" }, "None declared.")) : null);
    fill(body, o.home ? null : sec("This project", d.project, "project"), sec("All projects", d.platform, "platform"),
      h("details", null, h("summary", null, "Shipped rules (" + d.default.length + ")"), h("ul", { class: "plain cl-ids" }, d.default.map((x) => identityRow(pid, x, "default", d.ignored, paint)))),
      declareForm(pid, o.home, () => { paint(); if (o.changed) o.changed(); }),
      h("p", { class: "muted small" }, "For all projects: " + d.editors.platform.join(" or ").replace(/_/g, " ") + ". For a project: " + d.editors.project.join(", ").replace(/_/g, " ") + "."));
  }).catch((e) => fill(body, h("p", { class: "note warning" }, e.message)));
  paint();
  return card({ title: o.home ? "Who counts as an agent: all projects" : "Who counts as an agent", icon: "bot", id: o.home ? "cl-ids-home" : "cl-ids",
    info: "An output counts as an agent's when a rule matches it: a session link or trailer in a commit, a bot account, a label or a branch prefix. Declare your own; say a shipped one is not an agent here." }, body);
}

// -- the project view ----------------------------------------------------------------------------------------------

function readNow(pid, repaint, key) {
  return button("Read now", { icon: "refresh", kind: "primary small", key: key || "cl-follow", "data-control": "cloud_follow", onclick: (e) => act(e.target.closest(".btns") || e.target.parentElement, async () => {
    if (!needPerson()) return;
    const r = await api("POST", "/api/projects/" + enc(pid) + "/cloud/follow", signed());
    say(r.said, "good"); repaint();
  }) });
}

function confirmSchedule(pid, draft, slot) {
  // the template's draft, shown before it is set up; Set it up posts it signed (the Automations page lists it)
  if (!needPerson()) return;
  const who = signed();
  const go = button("Set it up", { icon: "check", kind: "primary small", key: "cl-schedule-confirm", control: "cloud_schedule", onclick: (e) => act(e.target.closest(".btns"), async () => {
    await api("POST", "/api/automations", Object.assign({ automation: draft }, signed()));
    closeModal();
    say("The cloud agents are followed every 15 minutes. Automations lists it.", "good");
    fill(slot, h("small", { class: "muted" }, "Followed every 15 minutes by an automation."));
  }) });
  openModal("Follow the cloud agents every 15 minutes", h("div", null,
    h("p", null, "Every 15 minutes, read what cloud and remote agents did on this project: what is new or changed is recorded and posted in the agent channel."),
    h("ul", { class: "small" }, h("li", null, "Name: ", datum(draft.name)), h("li", null, "Runs: every 15 minutes"), h("li", null, "On: this project only"),
      h("li", null, "Signed: ", datum(who.person), " as ", String(who.persona || "").replace(/_/g, " "))),
    h("div", { class: "btns" }, go, button("Cancel", { kind: "small quiet", key: "cl-schedule-cancel", onclick: () => closeModal() }))), { icon: "clock" });
}

function scheduleSlot(pid) {
  // shown only when no automation that follows the cloud agents covers the project, so a click never adds a second
  const slot = h("span", { class: "cl-sched" });
  api("GET", "/api/automations?project=" + enc(pid)).then((d) => {
    const covered = (d.automations || []).some((a) => a.action && a.action.kind === "cloud_follow" && a.state !== "removed");
    if (covered) { fill(slot, h("small", { class: "muted" }, "Followed every 15 minutes by an automation.")); return; }
    const tpl = (d.templates || []).find((t) => t.id === "cloud_follow_15m");
    const draft = Object.assign({}, (tpl && tpl.draft) || FOLLOW_DRAFT, { scope: { kind: "project", projects: [pid] } });
    fill(slot, button("Follow every 15 minutes", { icon: "clock", kind: "small", key: "cl-schedule", "data-control": "cloud_schedule", onclick: () => confirmSchedule(pid, draft, slot) }));
  }).catch(() => fill(slot));
  return slot;
}

function outputsList(pid, v, repaint) {
  const at = { id: "cl-list", "data-control": "cloud_outputs" };
  if (v.outputs.length) return h("ul", Object.assign({ class: "plain cl-list" }, at), v.outputs.map((o) => outputRow(pid, o, repaint)));
  if (!v.measured.git && !v.measured.forge) {
    return h("div", at, emptyState("cloud", testGithub("cl-empty:reach"), { icon: "cloud",
      what: "This project has no repository Rihmasto can read yet.", how: "Attach or adopt its repository, or sign in to GitHub on this computer, then test the connection." }));
  }
  if (!v.measured.forge) return h("div", at);            // pull requests not read: the cannot-see notes lead, never "nothing"
  return h("div", at, emptyState("cloud", readNow(pid, repaint, "cl-empty:follow"), { icon: "cloud" }));
}

function viewBody(pid, v, win, setWin, repaint) {
  const pickWin = h("span", { "data-control": "cloud_window" }, segmented("cl-window", WINDOWS, win, setWin, { label: "Time window" }));
  const lead = !v.measured.forge;                        // pull requests not read: what cannot be seen comes first
  const notes = cannotSee(pid, v, repaint, v.measured.git || v.measured.forge);
  return [h("p", { class: "dv-tells cl-said" }, datum(v.said)),
    h("div", { class: "btns cl-head" }, readNow(pid, repaint), scheduleSlot(pid), askButton("What did the cloud agents do here today?", "Ask Rihma", "cl-ask")),
    lead ? notes : null, needsYou(pid, v, repaint),
    card({ title: "What the agents did", icon: "cloud", id: "cl-outputs", tools: pickWin,
      info: "Pull requests, pushed branches and commits by cloud and remote agents, read from git on this computer and your own GitHub sign-in. A person's own work is never listed." },
    kpis(v), outputsList(pid, v, repaint), v.fresh ? h("p", { class: "muted small" }, datum(v.fresh.said || "")) : null, lead ? null : notes),
    identitiesCard(pid, { changed: repaint })];
}

export function render(p, inbox, ctx) {
  const pid = p.meta.id;
  let win = local.get("gf.cloud.window") || "24h";
  const holder = h("div", { class: "cl-view" }, h("p", { class: "muted", "aria-busy": "true" }, "Reading what the cloud agents did…"));
  let focused = false;
  const repaint = () => api("GET", "/api/projects/" + enc(pid) + "/cloud?window=" + enc(win)).then((v) => {
    fill(holder, viewBody(pid, v, win, (w) => { win = w; local.set("gf.cloud.window", w); repaint(); }, repaint));
    if (ctx && ctx.focus && !focused) { focused = true; openOutput(pid, ctx.focus, repaint); }
  }).catch((e) => fill(holder, h("div", { class: "note critical" }, icon("alert"), h("span", null, "The cloud agents could not be read: " + e.message))));
  repaint();
  return h("div", null, h("div", { class: "q" }, h("h2", { class: "view-h", tabindex: "-1" }, "Cloud agents"),
    h("p", null, pick("What AI agents working outside this computer did: their pull requests, checks and pushes, and what waits on you.",
      "Cloud and remote agents' outputs: PRs, CI, review state and pushed branches, attributed by rule, with whose turn it is."))), holder);
}

// -- Agent activity: across projects ---------------------------------------------------------------------------------

export function cloudAcross() {
  const body = h("div", { "data-control": "cloud_across" }, h("p", { class: "muted" }, "Reading what waits on you from cloud agents…"));
  api("GET", "/api/cloud").then((a) => fill(body, h("p", null, datum(a.said)),
    a.waiting.length ? h("ul", { class: "plain cl-list" }, a.waiting.slice(0, 12).map((w) => h("li", { class: "cl-row", "data-id": w.project + ":" + w.id },
      h("a", { href: "#/p/" + enc(w.project) + "/cloud/" + enc(w.id), "data-key": "cl-across:" + w.project + ":" + w.id },
        h("b", null, w.project_title + ": "), w.number ? "PR #" + w.number : w.id, " ", datum(w.title || "")), " ", stateChip(w.state),
      h("small", { class: "muted" }, " " + (w.label || "") + (w.updated_at ? " · " + ago(w.updated_at) : ""))))) : null,
    a.projects.length ? h("p", { class: "muted small" }, a.projects.map((r) => r.title + ": " + (unmeasured(r.waiting_on_you)
      ? "not measured (" + (r.why || "GitHub was not read") + ")" : plural(r.waiting_on_you, "waiting on you", "waiting on you"))).join(" · ")) : null))
    .catch((e) => fill(body, h("p", { class: "note warning" }, e.message)));
  return card({ title: "Cloud agents: waiting on you", icon: "cloud", id: "cl-across",
    info: "Every project's cloud agent outputs that wait on a person, from what each project's last follow kept." }, body);
}

export function homeIdentitiesCard() { return identitiesCard("_factory", { home: true }); }
