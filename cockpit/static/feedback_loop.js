/* Your feedback (kernel/feedback_loop.py, FR-FBL1): everything you reported about Rihmasto, tracked until it is
   fixed and running in this cockpit, with the commit that fixed it. Report something new here or in Ask Rihma
   ("feedback: ..."); coding agents on Rihmasto read the open items over MCP and close them with their commit.
   100% CSP-safe (no inline styles or scripts). */

import { h, fill, icon, chip, api, button, say, signed, needPerson, AuthError, FACTORY_PID } from "./core.js";
import { loopChips } from "./try_build.js";   // report, fix commit, CI, shipped, running (FR-SIG1)
import { tracePanel } from "./govern.js";   // a report followed to the commit, CI, release and running here (FR-GOV1)

let LOOP = {};

const TONE = { "received": "neutral", "being fixed": "info", "fixed": "good", "won't fix": "warning" };

function row(r) {
  const loop = LOOP[r.id];
  const fix = r.fix || {};
  const where = r.state !== "fixed" ? null
    : r.live === true ? chip("good", "check-circle", "Live here")
      : r.live === false ? chip("warning", "clock", "Fixed, not running here yet") : null;
  const last = (r.history || [])[r.history ? r.history.length - 1 : 0] || {};
  return h("li", { class: "fbl-row", "data-key": "fbl:" + r.id },
    h("div", { class: "fbl-top" }, h("b", null, r.id), chip(TONE[r.state] || "neutral", null, r.state), where,
      h("span", { class: "muted small" }, (r.at || "").slice(0, 16).replace("T", " ") + (r.source ? " · " + r.source : ""))),
    h("p", { class: "fbl-words" }, r.words || ""),
    whereSaid(r.where || {}, r.project),
    r.state === "fixed" ? h("p", { class: "small" }, icon("code"), " ", h("span", { class: "mono" }, (fix.commit || "").slice(0, 10)),
      " " + (fix.summary || "") + (fix.confirmed === false ? " (from its commit message"
        + (fix.commits > 1 ? ", named in " + fix.commits + " commits" : "") + "; not confirmed yet)" : fix.by ? " (by " + fix.by + ")" : "")) : null,
    r.state === "being fixed" ? h("p", { class: "small muted" }, "Taken by " + (last.by || "someone") + " at " + (last.at || "").slice(0, 16).replace("T", " ")) : null,
    r.state === "won't fix" ? h("p", { class: "small muted" }, r.note || "") : null,
    loop ? loopChips(loop.stages, "fbl-loop") : null);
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
  const paint = () => Promise.all([api("GET", "/api/feedback/loop"),
    api("GET", "/api/square/loop").catch(() => ({ items: {} }))]).then(([out, loop]) => {
    LOOP = loop.items || {};
    const c = out.counts || {};
    const rows = out.items || [];
    fill(box, box.firstChild,
      h("div", { class: "fbl-counts" }, chip("neutral", null, (c.received || 0) + " received"),
        chip("info", null, (c["being fixed"] || 0) + " being fixed"), chip("good", "check-circle", (c.fixed || 0) + " fixed"),
        chip("good", "check-circle", (c.live || 0) + " live here"), chip("warning", null, (c["won't fix"] || 0) + " won't fix")),
      h("div", { class: "panel fbl-form" }, words, h("div", { class: "btns" }, send)),
      tracePanel(FACTORY_PID),
      rows.length ? h("ul", { class: "plain fbl-list" }, rows.map(row))
        : h("p", { class: "note small" }, "Nothing reported yet. Say what is wrong above, or in Ask Rihma: \"feedback: ...\"."));
  }).catch((e) => { if (!(e instanceof AuthError)) fill(box, box.firstChild, h("p", { class: "muted" }, e.message)); });
  paint();
  return box;
}
