/* Your feedback (kernel/feedback_loop.py, FR-FBL1): everything you reported about Rihmasto, tracked until it is
   fixed and running in this cockpit, with the commit that fixed it. Report something new here or in Ask Rihma
   ("feedback: ..."); coding agents on Rihmasto read the open items over MCP and close them with their commit.
   100% CSP-safe (no inline styles or scripts). */

import { h, fill, icon, chip, api, button, say, signed, needPerson, AuthError, FACTORY_PID } from "./core.js";
import { loopChips } from "./try_build.js";   // report, fix commit, CI, shipped, running (FR-SIG1)
import { tracePanel } from "./govern.js";   // a report followed to the commit, CI, release and running here (FR-GOV1)
import { verdicts, selectBox, batchBar } from "./feedback_actions.js";   // confirm, close, reopen, a batch (FR-FBL2)

let LOOP = {};
let REPAINT = () => {};

const TONE = { "received": "neutral", "being fixed": "info", "fixed": "good", "won't fix": "warning", "closed": "good" };

function row(r) {
  const loop = LOOP[r.id];
  const fix = r.fix || {};
  const where = r.state !== "fixed" ? null
    : r.live === true ? chip("good", "check-circle", "Live here")
      : r.live === "on disk" ? chip("warning", "clock", "On disk, not running yet: restart the cockpit")
        : r.live === false ? chip("warning", "clock", "Fixed, not running here yet") : null;
  const last = (r.history || [])[r.history ? r.history.length - 1 : 0] || {};
  return h("li", { class: "fbl-row", "data-key": "fbl:" + r.id },
    h("div", { class: "fbl-top" }, selectBox(r), h("b", null, r.id), chip(TONE[r.state] || "neutral", null, r.state), where,
      h("span", { class: "muted small" }, (r.at || "").slice(0, 16).replace("T", " ") + (r.source ? " · " + r.source : ""))),
    h("p", { class: "fbl-words" }, r.words || ""),
    whereSaid(r.where || {}, r.project),
    r.state === "fixed" ? h("p", { class: "small" }, icon("code"), " ", h("span", { class: "mono" }, (fix.commit || "").slice(0, 10)),
      " " + (fix.summary || "") + (fix.confirmed === false ? " (from its commit message"
        + (fix.commits > 1 ? ", named in " + fix.commits + " commits" : "") + "; not confirmed yet)" : fix.by ? " (by " + fix.by + ")" : "")) : null,
    r.state === "being fixed" ? h("p", { class: "small muted" }, "Taken by " + (last.by || "someone") + " at " + (last.at || "").slice(0, 16).replace("T", " ")) : null,
    r.state === "won't fix" || r.state === "closed" ? h("p", { class: "small muted" }, r.note || "") : null,
    loop ? loopChips(loop.stages, "fbl-loop") : null,
    moves(r), verdicts(r, () => REPAINT()));
}

// A person moves an item on, signed, as a coding agent does over MCP (rihma_feedback_fixed): take it, mark it fixed
// in a commit, confirm a fix read from a commit message, or won't fix with why; a fixed item goes back to being fixed
// with what still happens (Not fixed, FR-FBX1). The kernel refuses what is not whole.
function moves(r) {
  const fix = r.fix || {};
  const open = r.state === "received" || r.state === "being fixed";
  const derived = r.state === "fixed" && fix.confirmed === false;
  if (!open && r.state !== "fixed") return null;
  const move = (body, done) => async () => {
    if (!needPerson()) return;
    try {
      await api("POST", "/api/feedback/loop/" + encodeURIComponent(r.id), Object.assign(body, signed()));
      say(r.id + " " + done, "good");
      REPAINT();
    } catch (e) { say(r.id + " not moved: " + e.message, "warning"); }
  };
  const commit = h("input", { class: "inp fbl-commit", maxlength: "64", placeholder: "commit", "aria-label": "The commit that fixed " + r.id });
  const why = h("input", { class: "inp fbl-why", maxlength: "600", placeholder: "why not", "aria-label": "Why " + r.id + " will not be fixed" });
  const fixed = async () => {
    if (!commit.value.trim()) { say("Name the commit that fixed " + r.id + ".", "warning"); return; }
    await move({ state: "fixed", commit: commit.value.trim() }, "reads fixed in " + commit.value.trim().slice(0, 7))();
  };
  const wont = async () => {
    if (!why.value.trim()) { say("Say why " + r.id + " will not be fixed.", "warning"); return; }
    await move({ state: "won't fix", note: why.value.trim() }, "reads won't fix")();
  };
  const still = h("input", { class: "inp fbl-why", maxlength: "600", placeholder: "what still happens", "aria-label": "What still happens with " + r.id, "data-key": "fbl-still:" + r.id });
  const notFixed = async () => {
    if (!still.value.trim()) { say("Say what still happens with " + r.id + ".", "warning"); still.focus(); return; }
    await move({ state: "being fixed", note: still.value.trim() }, "is back to being fixed, with your note")();
  };
  if (r.state === "fixed" && !derived) {
    return h("div", { class: "btns fbl-moves", "data-key": "fbl-moves:" + r.id }, still,
      button("Not fixed", { icon: "undo", kind: "small quiet", key: "fbl-reopen:" + r.id, "data-control": "fbl_reopen", onclick: notFixed }));
  }
  return h("div", { class: "btns fbl-moves", "data-key": "fbl-moves:" + r.id },
    derived ? button("Confirm fix", { icon: "check-circle", kind: "small", key: "fbl-confirm:" + r.id, "data-control": "fbl_confirm",
      onclick: move({ state: "fixed", commit: fix.commit, summary: fix.summary || "" }, "confirmed fixed in " + String(fix.commit || "").slice(0, 7)) }) : null,
    r.state === "received" ? button("Take it", { icon: "user", kind: "small", key: "fbl-take:" + r.id, "data-control": "fbl_take",
      onclick: move({ state: "being fixed" }, "reads being fixed by you") }) : null,
    open ? commit : null,
    open ? button("Mark fixed", { icon: "code", kind: "small", key: "fbl-fixed:" + r.id, "data-control": "fbl_fixed", onclick: fixed }) : null,
    derived ? still : null,
    derived ? button("Not fixed", { icon: "undo", kind: "small quiet", key: "fbl-reopen:" + r.id, "data-control": "fbl_reopen", onclick: notFixed }) : null,
    why,
    button("Won't fix", { icon: "x", kind: "small quiet", key: "fbl-wont:" + r.id, "data-control": "fbl_wont", onclick: wont }));
}

// What was asked and where, kept with the feedback (SW-feedback-2): the question, the view or route, the project.
function whereSaid(w, project) {
  const parts = [w.question ? "Asked: “" + w.question + "”" : null, w.route || (w.view ? "in " + w.view : null),
    project ? "project " + project : null, w.text && w.question ? "answer: “" + w.text.slice(0, 120) + "”" : null].filter(Boolean);
  return parts.length ? h("p", { class: "small muted fbl-where" }, parts.join(" · ")) : null;
}

export function renderFeedback() {
  const box = h("div", { class: "fbl-view", "data-control": "fb_loop" },
    h("div", { class: "q" }, h("h2", { id: "view-title", tabindex: "-1" }, "Your feedback"),
      h("p", null, "Everything you report about Rihmasto is tracked here until it is fixed and running in this cockpit: who took it, the commit that fixed it, and whether that fix runs here yet.")),
    h("p", { class: "muted" }, "Reading…"));
  const words = h("textarea", { class: "inp fbl-new", rows: "3", maxlength: "2000", placeholder: "What is wrong, missing or unclear? Say where you saw it.", "aria-label": "Your feedback" });
  const send = button("Report it", { icon: "send", kind: "primary small", key: "fbl-report", onclick: async () => {
    if (!needPerson() || !words.value.trim()) return;
    try {
      const item = await api("POST", "/api/feedback/loop", Object.assign({ words: words.value.trim(), source: "cockpit" }, signed()));
      words.value = "";
      say(item.id + " recorded: it is tracked here until it is fixed", "good");
      paint();
    } catch (e) { say("Not recorded: " + e.message, "warning"); }
  } });
  const paint = () => { REPAINT = paint; return Promise.all([api("GET", "/api/feedback/loop"),
    api("GET", "/api/square/loop").catch(() => ({ items: {} }))]).then(([out, loop]) => {
    LOOP = loop.items || {};
    const c = out.counts || {};
    const rows = out.items || [];
    fill(box, box.firstChild,
      h("div", { class: "fbl-counts" }, chip("neutral", null, (c.received || 0) + " received"),
        chip("info", null, (c["being fixed"] || 0) + " being fixed"), chip("good", "check-circle", (c.fixed || 0) + " fixed"),
        chip("good", "check-circle", (c.live || 0) + " live here"), chip("warning", null, (c["won't fix"] || 0) + " won't fix"),
        chip("good", "check-circle", (c.closed || 0) + " closed")),
      h("div", { class: "panel fbl-form" }, words, h("div", { class: "btns" }, send)),
      tracePanel(FACTORY_PID),
      rows.some((r) => r.state === "received" || r.state === "being fixed") ? batchBar(box, () => REPAINT()) : null,
      rows.length ? h("ul", { class: "plain fbl-list" }, rows.map(row))
        : h("p", { class: "note small" }, "Nothing reported yet. Say what is wrong above, or in Ask Rihma: \"feedback: ...\"."));
  }).catch((e) => { if (!(e instanceof AuthError)) fill(box, box.firstChild, h("p", { class: "muted" }, e.message)); }); };
  paint();
  return box;
}
