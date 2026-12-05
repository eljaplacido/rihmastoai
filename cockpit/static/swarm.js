/* The agent swarm (FR-SWM1, kernel/swarm.py): every agent that works on a project as a lane, what each is doing, whether
   it can hear you, and whether what you sent arrived. Not a chat log.

   Top to bottom: one sentence and the window (24 hours, 7 or 30 days); the key figures (active now, waiting on you,
   need you, open nudges with the oldest one's age, what Rihma's agents cost); "Needs you", each item with its fix;
   the lanes on one time axis with a now rule (timelanes.js): people, each coding agent session (Claude Code, Codex,
   each Cursor workspace), Rihma's agents and the pipelines, a tool with no session and a folder on another computer
   said in their lane with Connect it; the roster, one row per session with what it is doing, its to-dos, its context
   and whether it hears you, with Nudge or Connect it on every row; the delivery tracker, every nudge, question and
   hand-off step by step (sent, delivered, answered; handed, picked up, answered), a stalled step with why and its
   fix; and what cannot be seen. A session opens in the drill drawer: its to-do list, what it does now, its context,
   the files it touched, its reach and the nudges sent to it.

   The swarm seen whole (FR-SWV1, FR-SWM2, read from kernel/swarm_plus.py): the strip's tiles filter the agents
   (swarm_strip.js, ?filter=); Needs you takes a choice per item, batches and standing rules (swarm_attention.js);
   the roster and the lanes are one card with a lead per row, heartbeats, idle lines and hand-off arrows
   (swarm_agents.js); Lanes | Hand-off graph and group by goal (swarm_graph.js, ?view=graph, ?group=goal); who hands
   off to whom as a layered flow (handoff_flow.js); a session's drawer says why it is flagged, its tokens per day and
   cost (swarm_usage.js) and what it knows (swarm_known.js); reachMatrix() leads with every agent across projects
   (swarm_across.js).

   Nudge posts to /api/projects/{pid}/swarm/nudge, signed, after a preview of exactly what the agent will read and
   when it arrives. Connect it applies the swarm's own fix through /api/fixes/apply after one confirmation listing
   the files it writes. reachMatrix() is the projects-by-tool grid for the Agent activity page (the scorecard's swarm
   area), with Connect all. Classes only (swarm.css); the page re-reads every 10 seconds while it is in view. */

import { S, h, fill, icon, chip, api, enc, button, say, signed, needPerson, openModal, closeModal, segmented, link, AuthError } from "./core.js";
import { pick, localDateTime } from "./words.js";
import { askButton } from "./devboard.js";
import { timelanes } from "./timelanes.js";
import { openDrawer } from "./tracedrawer.js";
import { meter, segbar, SERIES } from "./charts.js";
import { matrix as scoreMatrix } from "./scorecard.js";
import { strip, filtered, filterFromRoute, routeQuery, keepInRoute } from "./swarm_strip.js";
import { needsCard } from "./swarm_attention.js";
import { agentsCard } from "./swarm_agents.js";
import { viewControls, graphCard, goalCards } from "./swarm_graph.js";
import { flowCard } from "./handoff_flow.js";
import { usageTile, usageSection, flagsSection, worstTone } from "./swarm_usage.js";
import { knownSections } from "./swarm_known.js";
import { acrossCard } from "./swarm_across.js";
import { laneActions, laneNote, heldChip, rerunAction, connectAll, MATRIX_TITLE, MATRIX_SAID } from "./swarm_connect.js";   // FR-SWM2
import { setupButton, setupPanel } from "./swarm_setup.js";   // Set it up (FR-SWM2-AC-2)
// >>> w5-agent-delivery-asks: Send again, Reply, hand off into a session, held tasks, other machines (FR-SWM2, RMN1)
import { trackActions, drawerActions, resendNote, resend as resendNudge } from "./swarm_track.js";
import { sessionPicker } from "./handoff_session.js";
import { laneTasks } from "./handoff_here.js";
import { remoteCard } from "./swarm_remote.js";
// <<< w5-agent-delivery-asks

const F = { window: "24h", view: "lanes", group: "none", filter: null };
const POLL_MS = 10000;
const TOOL_WORD = { "claude-code": "Claude Code", cursor: "Cursor", codex: "Codex", opencode: "OpenCode", agy: "Antigravity CLI", "coding-agent": "any coding agent" };
const STATE_WORD = { active: "working now", idle: "idle", long_step: "on a long step", waiting_on_you: "waiting on you", not_seen: "no session yet", unreachable: "out of reach",
  waiting_first: "waiting for its first heartbeat", older: "nothing in this window" };
const STATE_TONE = { active: "good", idle: "neutral", long_step: "info", waiting_on_you: "warning", not_seen: "neutral", unreachable: "critical", waiting_first: "info", older: "neutral" };
const STEP_TONE = (s, stalled) => (s.done ? "good" : stalled && stalled.step === s.key ? "serious" : "neutral");

const laneWord = (label) => (label === "CI" ? pick("Build checks", "CI") : label === "Automations and CI" ? pick("Automations and checks", "Automations and CI") : label);

// -- acting: nudge, connect, copy -----------------------------------------------------------------------------

function preview(o, kind, text) {
  const who = S.person.trim() || "you";
  return "[Rihmasto] " + who + (kind === "ask" ? " asks" : " tells") + " you, through Rihmasto: " + (text || "…") +
    "\nAnswer in the project's agent channel, as a reply to this message.";
}

/* The composer: ask or tell, the text, what the agent will read, where and when it arrives; Send is signed. */
export function openNudge(pid, o, done) {
  let kind = o.kind || "ask";
  const ta = h("textarea", { rows: 3, maxlength: 2000, "data-key": "sw-text", "aria-label": "What to ask or tell the agent", placeholder: "What are you working on, and what is left?" });
  ta.value = o.text || "";   // prefilled (an idle lane's carry-on, a hand-off's missing context): the person still sends it
  const pre = h("pre", { class: "sw-preview", "data-ud": "" }, preview(o, kind, ta.value.trim()));
  ta.addEventListener("input", () => { pre.textContent = preview(o, kind, ta.value.trim()); });
  const tabs = segmented("sw-kind", [["ask", "Ask"], ["instruct", "Tell it"]], kind, (v) => { kind = v; pre.textContent = preview(o, kind, ta.value.trim()); }, { label: "Ask or tell" });
  const reach = o.reach || {};
  const send = button("Send", { icon: "send", kind: "primary", key: "sw-send", "data-control": "swarm_nudge", onclick: async () => {
    if (!needPerson()) return;
    const text = ta.value.trim();
    if (!text) { say("Say what to ask or tell the agent.", "warning"); return; }
    send.disabled = true;
    try {
      const out = await api("POST", "/api/projects/" + enc(pid) + "/swarm/nudge",
        Object.assign({ to: o.to, session: o.session || undefined, kind, text, refs: o.refs || undefined }, signed()));
      closeModal();
      const live = out.reach && out.reach.level === "live";
      say(out.said + (live || o.to === "coding-agent" ? "" : " Not live yet: Set it up on its lane."), live ? "good" : "warning");   // FR-SWM2-AC-2
      if (done) done(out);
    } catch (e) { send.disabled = false; say("Not sent: " + e.message, "warning"); }
  } });
  openModal("Nudge " + (o.label || TOOL_WORD[o.to] || o.to), h("div", { class: "sw-compose" },
    h("p", { class: "sw-reach" }, chip(reach.tone || "neutral", "signal", reach.word || "Delivery unknown"), " ", h("span", null, reach.said || ""),
      reach.delivery ? h("span", { class: "sw-delivery small" }, " Delivery: " + reach.delivery + ".") : null,
      reach.level && reach.level !== "live" && o.to !== "coding-agent" ? button("Set it up", { icon: "settings", kind: "small quiet", key: "sw-setup-nudge", control: "swarm_setup",
        onclick: () => { closeModal(); setupPanel(pid, o.to, o.session, done, () => openNudge(pid, o, done)); } }) : null),
    tabs, ta, h("p", { class: "small muted" }, "What the agent reads:"), pre,
    h("div", { class: "btns" }, send, button("Cancel", { kind: "small", onclick: () => closeModal() }))), { icon: "send" });
  setTimeout(() => ta.focus(), 0);
}

async function connect(pid, tool, done) {
  if (!needPerson()) return;
  let fx;
  try { fx = await api("GET", "/api/fixes?project=" + enc(pid)); } catch (e) { say("Could not read the fixes: " + e.message, "warning"); return; }
  const fix = (fx.fixes || []).find((f) => f.area === "swarm" && f.kind === "connect_" + ({ cursor: "cursor", codex: "codex", opencode: "opencode", agy: "agy" }[tool] || "claude"));
  if (!fix) { say("Nothing to connect here now: it may be connected already. The lanes say how each agent hears you.", "good"); if (done) done(); return; }
  confirmFix(fix, [pid], done);
}

function confirmFix(fix, pids, done) {
  const boxes = pids.map((pid) => h("li", { class: "sw-pick" },
    h("label", { class: "check" }, h("input", { type: "checkbox", name: "sw-pick", value: pid, checked: true, "data-key": "sw-pick:" + pid }),
      h("b", null, ((S.projects || []).find((x) => x.id === pid) || {}).title || pid)),
    h("ul", { class: "plain small muted" }, ((fix.writes || {})[pid] || []).map((w) => h("li", { class: "mono" }, w)))));
  const go = button(pids.length > 1 ? "Connect " + pids.length : "Connect it", { icon: "plug", kind: "primary", key: "sw-connect-go", control: "fixes_apply", onclick: async () => {
    const chosen = Array.from(document.querySelectorAll('input[name="sw-pick"]')).filter((x) => x.checked).map((x) => x.value);
    if (!chosen.length) { say("Tick at least one project, or close this.", "warning"); return; }
    go.disabled = true;
    try {
      const out = await api("POST", "/api/fixes/apply", Object.assign({ fixes: [fix.id], projects: chosen }, signed()));
      closeModal();
      say(fix.title + ": " + out.said + " A session already running hears you from its next session.", out.refused && out.refused.length ? "warning" : "good");
      if (done) done(out);
    } catch (e) { go.disabled = false; say("Not connected: " + e.message, "warning"); }
  } });
  openModal(fix.title, h("div", { class: "sw-confirm" },
    h("p", null, (fix.evidence || {}).said || ""),
    h("p", { class: "small" }, "Rihma writes only these, in your name; your other settings stay. Untick any project to leave it out."),
    h("ul", { class: "plain sw-picks" }, boxes),
    h("div", { class: "btns" }, go, button("Cancel", { kind: "small", onclick: () => closeModal() }))), { icon: "plug", wide: true });
}

async function copyText(text) {
  try { await navigator.clipboard.writeText(text); say("Copied: paste it into the agent's own window.", "good"); }
  catch (e) { say("Could not copy here: select the text and copy it yourself.", "warning"); }
}

function fixButton(pid, fix, item, repaint) {
  if (!fix) return null;
  if (fix.kind === "cloud") return h("a", { class: "btn small primary", href: fix.href, "data-key": "sw-fix-cloud:" + (item.item || item.key) }, icon("cloud"), h("span", { class: "lbl" }, fix.label));   // cld
  if (fix.kind === "connect") return button(fix.label || "Connect it", { icon: "plug", kind: "small primary", key: "sw-fix-connect:" + (item.id || item.key), control: "swarm_connect", onclick: () => connect(pid, fix.tool, repaint) });
  if (fix.kind === "send_live") return button("Send it live", { icon: "send", kind: "small primary", key: "sw-fix-live:" + item.id, control: "swarm_nudge",
    onclick: () => openNudge(pid, { to: fix.to || "claude-code", kind: "instruct", reach: item.reach, refs: { handoff: item.id, tasks: item.change || undefined } }, repaint) });
  if (fix.kind === "copy") return button("Copy for the agent", { icon: "copy", kind: "small", key: "sw-fix-copy:" + (item.id || item.key),
    onclick: () => copyText((item.nudge && item.nudge.text) || item.title || "") });
  if (fix.kind === "resend") return button(fix.label || "Send again", { icon: "refresh", kind: "small primary", key: "sw-fix-resend:" + (fix.nudge || item.id || item.key), control: "swarm_resend",
    onclick: () => resendNudge(pid, { id: fix.nudge || item.id }, repaint) });
  if (fix.kind === "remote_hook") return button(fix.label || "Install the remote hook", { icon: "key", kind: "small primary", key: "sw-fix-remote:" + (item.id || item.key), control: "swarm_pull_token_new",
    onclick: () => { const el = document.querySelector('[data-id="sw-remote"]'); if (el) el.scrollIntoView({ block: "start", behavior: "smooth" }); if (fix.said) say(fix.said, "info"); } });
  return null;
}

// -- the parts of the view --------------------------------------------------------------------------------------

function laneRows(pid, v, repaint) {
  return v.lanes.map((l) => {
    const off = l.off ? { note: l.off.note, action: l.reach && l.reach.fix && l.reach.fix.kind === "connect"
      ? fixButton(pid, l.reach.fix, { key: l.key }, repaint) : l.off.ask ? askButton(l.off.ask, "Ask Rihma", "sw-off-ask:" + l.key) : null } : null;
    return { key: l.key, band: l.band, label: laneWord(l.label), sub: l.sub || null, icon: l.icon || "bot", marks: l.marks || [],
      tail: l.reach ? l.reach.word : l.tail || null, off, item: l };
  });
}

function onMark(pid, v, m, row, repaint) {
  const lane = row.item || {};
  if (lane.session) openLane(pid, lane.key, repaint);
  else if (lane.key === "people") openItem(pid, v.tracker.find((t) => t.id === m.id), repaint);
  else if (lane.band === "cloud") location.hash = "#/p/" + enc(pid) + "/cloud" + (m && m.id ? "/" + enc(m.id) : "");   // cld
  else openRecord(pid, m, lane);
}

/* Nudge on a lane, or for a session on another machine an ask to the agent there (FR-DEV3). */
function nudgeButton(pid, l, repaint) {
  const reach = l.reach || {};
  return reach.level === "by_ask"
    ? button("Ask the agent there", { icon: "send", kind: "small", key: "sw-ask-there:" + l.key, control: "ask_put",
      onclick: () => import("./devlive.js").then((m) => m.askThere(pid, (reach.fix || {}).machine || l.machine, l.harness, "", repaint)) })
    : button("Nudge", { icon: "send", kind: "small", key: "sw-nudge:" + l.key, control: "swarm_nudge",
      onclick: () => openNudge(pid, { to: l.harness, session: l.session ? String(l.session).slice(0, 8) : null, label: laneWord(l.label), reach }, repaint) });
}

function stepper(t) {
  return h("ol", { class: "plain sw-steps", "aria-label": "Delivery steps" }, t.steps.map((s) => h("li", { class: "sw-step st-" + STEP_TONE(s, t.stalled) + (s.done ? " done" : "") },
    h("span", { class: "sw-dot", "aria-hidden": "true" }, s.done ? icon("check") : t.stalled && t.stalled.step === s.key ? icon("clock") : null),
    h("span", { class: "sw-step-w" }, s.word), h("span", { class: "sw-step-s small muted" }, s.said + (s.at ? " · " + localDateTime(s.at) : "")))));
}

function trackerItem(pid, t, repaint) {
  const acts = [];
  if (t.stalled && !(t.kind === "nudge" && t.resend && t.stalled.fix && t.stalled.fix.kind === "resend")) acts.push(fixButton(pid, t.stalled.fix, t, repaint));
  if (t.kind === "nudge" && t.state === "sent") acts.push(button("Withdraw", { icon: "undo", kind: "small quiet", key: "sw-withdraw:" + t.id, "data-control": "swarm_withdraw", onclick: () => withdraw(pid, t.id, repaint) }));
  acts.push(...trackActions(pid, t, repaint));   // Send again, Read the answer, Reply (FR-SWM2-AC-6)
  acts.push(button("Details", { icon: "eye", kind: "small quiet", key: "sw-item:" + t.id, onclick: () => openItem(pid, t, repaint) }));
  return h("li", { class: "sw-item" + (t.stalled ? " is-stalled" : ""), "data-key": "sw-track:" + t.id },
    h("div", { class: "sw-item-head" }, h("b", { "data-ud": "" }, t.title), chip(t.stalled ? "serious" : t.state === "answered" ? "good" : "neutral", null, t.state)),
    stepper(t), resendNote(t), t.stalled ? h("p", { class: "sw-why small" }, icon("alert"), " ", t.stalled.why) : null,
    h("div", { class: "btns" }, acts.filter(Boolean)));
}

function trackerCard(pid, v, repaint) {
  return h("section", { class: "card sw-tracker", "data-id": "sw-tracker", "aria-labelledby": "sw-tracker-h" },
    h("header", { class: "card-head" }, h("span", { class: "card-ic" }, icon("send")), h("h3", { class: "card-t", id: "sw-tracker-h" }, "Did it arrive?")),
    v.tracker.length ? h("ul", { class: "plain sw-items" }, v.tracker.slice(0, 20).map((t) => trackerItem(pid, t, repaint)))
      : h("p", { class: "muted" }, "Nothing was sent to a coding agent here yet. Nudge any agent above, or ask Rihma \"nudge Claude Code: what are you working on?\"."));
}

function cannotCard(v) {
  if (!v.cannot_see.length) return null;
  return h("section", { class: "card sw-cannot", "data-id": "sw-cannot" },
    h("header", { class: "card-head" }, h("span", { class: "card-ic" }, icon("eye")), h("h3", { class: "card-t" }, "What Rihmasto cannot see here")),
    h("ul", { class: "plain small" }, v.cannot_see.map((c) => h("li", null, c))),
    askButton("Which of my agents can Rihmasto not see on this project, and how do I fix it?", "Ask Rihma how to fix it", "sw-cannot-ask"));
}

async function withdraw(pid, nid, repaint) {
  if (!needPerson()) return;
  try { await api("POST", "/api/projects/" + enc(pid) + "/swarm/withdraw", Object.assign({ nudge: nid }, signed())); say(nid + " withdrawn: no agent will read it.", "good"); repaint(); }
  catch (e) { say("Not withdrawn: " + e.message, "warning"); }
}

// -- the drawers ------------------------------------------------------------------------------------------------

function todoList(todos) {
  if (!todos || !todos.length) return h("p", { class: "muted small" }, "No to-do list in this session's recent work.");
  const mark = { completed: "check-circle", in_progress: "play", pending: "dashed" };
  return h("ul", { class: "plain sw-todos" }, todos.map((t) => h("li", { class: "sw-todo st-" + (t.status === "completed" ? "good" : t.status === "in_progress" ? "info" : "neutral") },
    icon(mark[t.status] || "dashed"), h("span", { "data-ud": "" }, t.content), h("span", { class: "small muted" }, " " + String(t.status).replace("_", " ")))));
}

function sessionBody(d, pid, repaint) {
  const s = d.session;
  const ctx = s.context;
  const tools = Object.entries(s.tools || {}).sort((a, b) => b[1] - a[1]).slice(0, 6).map(([k, n], i) => ({ label: k, value: n, color: SERIES(i + 1) }));
  const nudges = d.nudges || [];
  return h("div", { class: "sw-drawer", "data-control": "swarm_drawer" }, flagsSection(d, pid, A, repaint),
    h("section", { class: "td-sec" }, h("h3", { class: "td-sec-h" }, icon("play"), h("span", null, "Now")),
      h("p", null, s.now_doing ? h("span", { class: "mono" }, s.now_doing.tool + (s.now_doing.target ? " " + s.now_doing.target : "")) : "No tool call in its recent work.",
        s.last_prompt ? h("span", { class: "small muted", "data-ud": "" }, " · asked: " + s.last_prompt) : null)),
    h("section", { class: "td-sec" }, h("h3", { class: "td-sec-h" }, icon("list"), h("span", null, "Its to-do list")), todoList(s.todos)),
    h("section", { class: "td-sec" }, h("h3", { class: "td-sec-h" }, icon("gauge"), h("span", null, "Context")),
      ctx ? h("p", null, ctx.pct ? meter(ctx.pct, 100) : null, " ",
        Number(ctx.tokens).toLocaleString("en-US") + " tokens at its last turn" + (ctx.window ? " of " + Number(ctx.window).toLocaleString("en-US") + " (" + ctx.pct + "%)" : "; its model's window is unknown") + (ctx.model ? " · " + ctx.model : ""))
        : h("p", { class: "muted small" }, "Not read: no turn with a token count in its recent work.")),
    tools.length ? h("section", { class: "td-sec" }, h("h3", { class: "td-sec-h" }, icon("bar-chart"), h("span", null, "Tools it used lately")), segbar({ parts: tools })) : null,
    h("section", { class: "td-sec" }, h("h3", { class: "td-sec-h" }, icon("file-check"), h("span", null, "Files it touched")),
      (s.files_touched || []).length ? h("ul", { class: "plain small mono" }, s.files_touched.map((f) => h("li", null, f))) : h("p", { class: "muted small" }, "None in its recent work.")),
    h("section", { class: "td-sec" }, h("h3", { class: "td-sec-h" }, icon("signal"), h("span", null, "Can it hear you?")),
      h("p", null, chip(d.reach.tone, "signal", d.reach.word), " ", d.reach.said), laneNote(d),
      d.presence ? h("p", { class: "small muted" }, "Its hook last heard it at " + localDateTime(d.presence.at) + " (" + d.presence.event + ").") : null),
    h("section", { class: "td-sec" }, h("h3", { class: "td-sec-h" }, icon("send"), h("span", null, "Nudges to it")),
      nudges.length ? h("ul", { class: "plain small" }, nudges.slice(0, 8).map((n) => h("li", null, h("b", null, n.id), " " + n.state + ": ", h("span", { "data-ud": "" }, n.text))))
        : h("p", { class: "muted small" }, "None yet.")),
    h("p", { class: "small muted" }, "Matched by " + (s.matched_by || "its folder") + (s.branch ? " · branch " + s.branch : "") + " · started " + localDateTime(s.started_at)),
    usageSection(d), ...knownSections(d, pid, A, repaint));
}

function openLane(pid, key, repaint) {
  openDrawer({ title: key, icon: "bot", what: "One coding agent session: what it is doing, its own to-do list, how full its context is, and whether it hears you.",
    load: async () => {
      const d = await api("GET", "/api/projects/" + enc(pid) + "/swarm/lane?lane=" + enc(key));
      const held = await api("GET", "/api/projects/" + enc(pid) + "/swarm/held?lane=" + enc(key)).catch(() => ({ tasks: [] }));   // LND1-AC-10
      const s = d.session;
      const fix = d.reach.fix;
      const short = String(s.id).slice(0, 8);
      return { title: (TOOL_WORD[s.harness] || s.harness) + " " + short, sub: s.title || s.folder || "",
        state: (d.flags || []).length ? { tone: worstTone(d.flags), icon: "alert", text: d.flags.length + " flag(s): " + d.reach.word } : { tone: d.reach.tone, icon: "signal", text: d.reach.word },
        body: () => h("div", null, laneTasks(pid, held.tasks), sessionBody(Object.assign({ lane: key }, d), pid, repaint)),
        source: s.transcript ? { path: s.transcript, label: "Its session file" } : null,
        actions: [{ label: "Nudge this session", icon: "send", key: "sw-drawer-nudge", control: "swarm_nudge",
          onclick: (e, dr) => { dr.close(); openNudge(pid, { to: s.harness, session: String(s.id).slice(0, 8), label: (TOOL_WORD[s.harness] || s.harness) + " " + String(s.id).slice(0, 8), reach: d.reach }, repaint); } },
        { label: "Hand off into this session", icon: "arrow-right", key: "sw-drawer-handoff", control: "handoff_session",   // FR-SWM2-AC-5
          onclick: (e, dr) => { dr.close(); openModal("Hand off into " + (TOOL_WORD[s.harness] || s.harness) + " " + short, sessionPicker(pid, { to: s.harness, session: short, done: () => { closeModal(); repaint(); } }), { icon: "send", wide: true }); } },
        fix && fix.kind === "connect" ? { label: "Connect it", icon: "plug", key: "sw-drawer-connect", control: "swarm_connect", onclick: (e, dr) => { dr.close(); connect(pid, fix.tool, repaint); } } : null,
        fix && fix.kind === "copy" ? { label: "Copy its session id", icon: "copy", key: "sw-drawer-copy", onclick: () => copyText(String(s.id)) } : null,
        ...laneActions(pid, d, repaint)].filter(Boolean) };
    } });
}

function openItem(pid, t, repaint) {
  if (!t) return;
  openDrawer({ title: t.id, sub: t.title, icon: t.kind === "handoff" ? "arrow-right" : "send",
    state: { tone: t.stalled ? "serious" : t.state === "answered" ? "good" : "neutral", text: t.state },
    what: t.kind === "handoff" ? "A hand-off: how it was given, whether an agent picked it up, and whether it reported back."
      : "A message to a coding agent: when it was sent, which session got it and by which hook, and its answer.",
    steps: t.steps.map((s) => ({ icon: s.done ? "check-circle" : "dashed", text: s.word + ": " + s.said, at: s.at, tone: STEP_TONE(s, t.stalled),
      href: s.ref ? link(pid, "agents", s.ref) : null, id: s.ref || null })), stepsTitle: "Step by step",
    body: t.stalled ? h("p", { class: "sw-why" }, icon("alert"), " ", t.stalled.why) : null,
    actions: [...drawerActions(pid, t, repaint), t.stalled && t.stalled.fix && t.stalled.fix.kind === "send_live" ? { label: "Send it live", icon: "send", key: "sw-item-live", control: "swarm_nudge",
      onclick: (e, d) => { d.close(); openNudge(pid, { to: t.to || "claude-code", kind: "instruct", reach: t.reach, refs: { handoff: t.id, tasks: t.change || undefined } }, repaint); } } : null,
    t.stalled && t.stalled.fix && t.stalled.fix.kind === "connect" ? { label: "Connect it", icon: "plug", key: "sw-item-connect", control: "swarm_connect", onclick: (e, d) => { d.close(); connect(pid, t.stalled.fix.tool, repaint); } } : null,
    { label: "Open in the channel", icon: "message-square", key: "sw-item-channel", href: link(pid, "agents", t.message || t.id) }].filter(Boolean) });
}

function openRecord(pid, m, lane) {
  openDrawer({ title: m.id, sub: laneWord(lane.label || ""), icon: lane.icon || "timeline", what: m.label,
    steps: [{ icon: "diamond", text: m.label, at: m.at, id: m.id, current: true }], stepsTitle: "The record",
    actions: [{ label: "Open the trace", icon: "timeline", key: "sw-rec-trace", href: link(pid, "trace") },
      lane.key && lane.key.startsWith("au:") ? { label: "Open the automation", icon: "clock", key: "sw-rec-au", href: link(pid, "automations") } : null,
      lane.key === "ci" || lane.key === "checks" ? { label: "Open Health", icon: "pulse", key: "sw-rec-health", href: link(pid, "checks") } : null,
      rerunAction(pid, m, lane)].filter(Boolean) });
}

// -- the view ---------------------------------------------------------------------------------------------------

export function render(p) {
  const pid = p.meta.id;
  const holder = h("div", { class: "sw-body", "aria-live": "polite" }, h("p", { class: "muted" }, "Reading every agent's sessions…"));
  const said = h("p", { class: "lede sw-said", "data-ud": "" });
  const q = routeQuery();
  F.filter = filterFromRoute();
  F.view = q.get("view") === "graph" ? "graph" : "lanes";
  F.group = q.get("group") === "goal" ? "goal" : "none";
  const win = segmented("sw-window", [["24h", "24 hours"], ["7d", "7 days"], ["30d", "30 days"]], F.window, (v) => { F.window = v; paint(); }, { label: "Time window" });
  let controls = null;
  const setSeg = (name, val) => {
    if (!controls) return;
    controls.querySelectorAll('[data-key^="' + name + ':"]').forEach((el) => {
      el.setAttribute("aria-checked", String(el.getAttribute("data-key") === name + ":" + val));
    });
  };
  const change = (key, value) => {
    F[key] = value;
    keepInRoute(key, value === "lanes" || value === "none" ? null : value);
    if (key === "group" && value === "goal" && F.view !== "lanes") {
      F.view = "lanes";
      keepInRoute("view", null);
      setSeg("sw-view", "lanes");
    }
    last = "";
    paint();
  };
  controls = viewControls(F, change);
  const setFilter = (f) => { F.filter = f; keepInRoute("filter", f); last = ""; paint(); };
  const tokens = usageTile(pid);
  const box = h("div", { class: "sw-view", "data-id": "swarm" },
    h("div", { class: "sw-head" }, h("h2", { class: "sw-title" }, icon("bot"), " Agent swarm"), win, controls,
      askButton("What are my agents doing on this project?", "Ask Rihma", "sw-ask")), said, holder);
  let last = "";
  let opened = false;
  let remote = null;   // Agents on other machines: read once, kept across repaints (swarm_remote.js, FR-RMN1)
  async function paint(quiet) {
    let v;
    try { v = await api("GET", "/api/projects/" + enc(pid) + "/swarm?window=" + enc(F.window)); }
    catch (e) {
      if (e instanceof AuthError || !box.isConnected) return;
      fill(holder, h("p", { class: "td-err" }, icon("alert"), " The swarm could not be read: " + e.message), askButton("Why can the swarm not be read?", "Ask Rihma why", "sw-ask-error"));
      return;
    }
    const key = JSON.stringify([v.summary, v.tracker.map((t) => t.state), v.lanes.map((l) => [l.key, l.marks.length, l.state, (l.heartbeat || {}).said]), (v.quieted || []).length]);
    if (quiet && key === last) return;
    last = key;
    said.textContent = v.said;
    const again = () => { last = ""; paint(); };
    const shown = filtered(v, F.filter);
    const agents = F.view === "graph" ? graphCard(pid, v, again, A) : F.group === "goal" ? goalCards(pid, shown, again, A) : agentsCard(pid, shown, again, A);
    fill(holder, strip(v, F.filter, setFilter, [tokens]), needsCard(pid, shown, again, A), agents,
      trackerCard(pid, v, again), flowCard(pid, v, A, again), remote || (remote = remoteCard(pid)), cannotCard(v));
    const focus = (S.route && S.route.focus) || q.get("focus");   // #/p/<pid>/swarm/<lane>, or Ask Rihma's ?focus=<lane>
    if (!opened && focus && v.lanes.some((l) => l.key === focus && l.session)) { opened = true; openLane(pid, focus, () => paint()); }
  }
  paint();
  const timer = setInterval(() => {
    if (!box.isConnected) { clearInterval(timer); return; }
    if (document.visibilityState === "visible") paint(true);
  }, POLL_MS);
  return box;
}

/* What the swarm's parts act through (swarm_agents.js, swarm_attention.js, swarm_graph.js, ...): passed, not imported,
   so no part imports this module back. */
const A = { openNudge, openLane, openItem, openRecord, fixButton, connect, copyText, laneWord, laneRows, nudgeButton, onMark, timelanes, agentsCard,
  heldChip, setupButton, TOOL_WORD, STATE_WORD, STATE_TONE };

/* Across projects: every agent with its state and cost (swarm_across.js), then whether each project's coding agents
   hear you (the scorecard's swarm area), with Connect all. */
export function reachMatrix() {
  return h("div", { class: "sw-across-wrap" }, acrossCard(A), reachGrid());
}

function reachGrid() {
  const box = h("section", { class: "card sw-matrix", "data-id": "sw-matrix", "data-control": "swarm_matrix", "aria-labelledby": "sw-matrix-h" },
    h("header", { class: "card-head" }, h("span", { class: "card-ic" }, icon("signal")), h("h3", { class: "card-t", id: "sw-matrix-h" }, MATRIX_TITLE)),
    h("p", { class: "muted" }, "Reading every project's agents…"));
  const paint = () => Promise.all([api("GET", "/api/scorecard?area=swarm&persona=" + enc(S.persona || "")), api("GET", "/api/fixes")]).then(([grid, fx]) => {
    const conn = (fx.fixes || []).filter((f) => f.area === "swarm");
    fill(box, box.firstChild,
      h("p", { class: "small muted" }, MATRIX_SAID),
      scoreMatrix(grid, { title: "Project", rowHref: (r) => link(r.project, "swarm") }),
      conn.length ? h("div", { class: "btns" }, connectAll(paint), h("details", { class: "sw-one-tool" }, h("summary", { class: "small" }, "or one tool at a time"),
        h("div", { class: "btns" }, conn.map((f) => button(f.title + " (" + f.projects.length + ")", { icon: "plug", kind: "small", key: "sw-connect-all:" + f.id, control: "swarm_connect",
          onclick: () => { if (needPerson()) confirmFix(f, f.projects, paint); } }))))) : null);
  }).catch((e) => { if (!(e instanceof AuthError)) fill(box, box.firstChild, h("p", { class: "muted" }, "The agents' reach could not be read: " + e.message)); });
  paint();
  return box;
}
