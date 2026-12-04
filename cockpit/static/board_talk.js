/* The project's own questions log (grouped by whom each waits on) and updates feed on the Board
   (FR-STA1-AC-16, AC-22; kernel/work_talk.py). Reading only; Nudge posts to the existing swarm/nudge route.
   Classes only (board_talk.css), no inline styles. */

import { S, h, icon, chip, api, enc, button, say, signed, needPerson, plural } from "./core.js";
import { emptyState } from "./words.js";
import { openDrawer } from "./tracedrawer.js";
import { openAssistant, send as askRihma } from "./assistant.js";

const KIND_TONE = { person: "info", persona: "accent", agent: "warning", unknown: "neutral" };
const PERSONA_WORDS = {
  "business owner": "business_owner", business: "business_owner", bo: "business_owner",
  "product owner": "product_owner", product: "product_owner", po: "product_owner",
  "concept evaluator": "concept_evaluator", "end user": "end_user",
  it: "it", "it admin": "it",
  developer: "developer", dev: "developer",
  operations: "operations", ops: "operations",
  stakeholder: "stakeholder",
  compliance: "compliance", security: "compliance",
  "ai architect": "ai_architect", architect: "ai_architect",
};

function copyText(text, label) {
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(text).then(() => say(label + " copied.", "good"), () => say("Could not copy automatically.", "warning"));
    return;
  }
  say(label + " ready to copy.", "info");
}

function isMine(g) {
  const raw = String(g.who || "").toLowerCase().replace(/^@/, "").trim();
  const person = String(S.person || "").trim().toLowerCase();
  if (person && (raw === person || raw === person.split(" ")[0])) return true;
  if (g.kind === "persona") {
    const norm = raw.replace(/[-_]+/g, " ");
    const mapped = PERSONA_WORDS[norm] || PERSONA_WORDS[norm.replace(/s$/, "")];
    return mapped === S.persona;
  }
  return false;
}

function agentTool(who) {
  const low = String(who || "").toLowerCase();
  if (low.includes("cursor")) return "cursor";
  if (low.includes("codex")) return "codex";
  if (low.includes("opencode")) return "opencode";
  return "claude-code";
}

function nudgeAction(pid, g, q, reload) {
  if (g.kind !== "agent") return null;
  return { label: "Nudge " + g.who, icon: "send", kind: "primary", key: "bq:nudge:" + (q.id || "0"), control: "swarm_nudge",
    onclick: async (e, d) => {
      if (!needPerson()) return;
      try {
        const text = "A question in " + (q.path || "the project") + (q.line ? ":" + q.line : "") + " waits on you: " + q.text;
        const out = await api("POST", "/api/projects/" + enc(pid) + "/swarm/nudge",
          Object.assign({ to: agentTool(g.who), kind: "ask", text }, signed()));
        d.close();
        say(out.said || ("Nudged " + g.who + "."), "good");
        if (reload) reload();
      } catch (err) { say("Not nudged: " + err.message, "warning"); }
    } };
}

function questionDrawer(pid, g, q, reload) {
  const actions = [
    { label: "Copy the question", icon: "copy", key: "bq:copy:" + (q.id || "0"),
      onclick: () => copyText(q.text, "Question") },
    nudgeAction(pid, g, q, reload),
    { label: "Ask Rihma to draft an answer", icon: "sparkles", key: "bq:draft:" + (q.id || "0"), control: "assistant",
      onclick: (e, d) => {
        d.close();
        openAssistant();
        askRihma("Draft an answer to this open question from " + (q.path || "the project") + ": \"" + q.text + "\"");
      } },
  ].filter(Boolean);
  openDrawer({
    title: q.text,
    sub: "Waits on " + g.who + " (" + g.kind + ")" + (q.asked_at ? " · asked " + q.asked_at : ""),
    icon: "info",
    state: { tone: g.who === "not said" ? "nm" : "warning", icon: "clock", text: "open" },
    what: (q.asked_by ? "Asked by " + q.asked_by + ". " : "")
      + (q.refs && q.refs.length ? "Refers to " + q.refs.join(", ") + ". " : "")
      + "Read from the project's own questions log; nothing is written to its files.",
    source: q.path ? { path: q.path, line: q.line || 1, label: "Where it is" } : null,
    record: q, recordId: q.id || q.path, actions,
  });
}

function updateDrawer(u) {
  openDrawer({
    title: u.text,
    sub: (u.at || "undated") + (u.by ? " · " + u.by : ""),
    icon: "pulse",
    state: { tone: "info", icon: "pulse", text: "update" },
    what: (u.refs && u.refs.length ? "Refers to " + u.refs.join(", ") + ". " : "") + "Read from the project's own updates feed.",
    source: u.path ? { path: u.path, line: u.line || 1, label: "Where it is" } : null,
    record: u, recordId: (u.path || "update") + ":" + (u.line || 1),
    actions: [{ label: "Ask Rihma about it", icon: "sparkles", key: "bu:ask", control: "assistant",
      onclick: (e, d) => { d.close(); openAssistant(); askRihma("What does this update mean for the project: \"" + u.text + "\"?"); } }],
  });
}

function questionsCard(pid, talk, reload) {
  const head = h("header", { class: "bt-head" }, icon("info"), h("h4", { class: "bt-h" }, "Questions waiting"),
    talk.measured && talk.questions_found ? chip(talk.open ? "warning" : "good", null, plural(talk.open || 0, "open")) : null);
  if (!talk.measured || !talk.questions_found) {
    return h("section", { class: "bt-card", "data-control": "board_questions_open", "data-key": "bq:card" }, head,
      emptyState("board_questions", null, { icon: "info", what: !talk.measured ? talk.why : undefined, how: talk.how || undefined }));
  }
  const rows = (talk.questions_by_whom || []).slice().sort((a, b) => (isMine(b) ? 1 : 0) - (isMine(a) ? 1 : 0));
  if (!rows.length) {
    return h("section", { class: "bt-card", "data-control": "board_questions_open", "data-key": "bq:card" }, head,
      h("p", { class: "muted small" }, "Every question in the project's log is answered (" + (talk.answered || 0) + " answered)."));
  }
  return h("section", { class: "bt-card", "data-control": "board_questions_open", "data-key": "bq:card" }, head,
    h("ul", { class: "bt-groups" }, rows.map((g, gi) => {
      const mine = isMine(g);
      return h("li", { class: "bt-group" + (mine ? " is-mine" : ""), "data-key": "bq:who:" + gi },
        h("div", { class: "bt-group-h" }, h("b", null, g.who),
          chip(KIND_TONE[g.kind] || "neutral", null, g.kind),
          mine ? chip("warning", "user", "waits on you") : null,
          h("span", { class: "muted" }, plural(g.open, "open") + (g.oldest_at ? " · oldest " + g.oldest_at : ""))),
        h("ul", { class: "bt-qs" }, (g.items || []).slice(0, 6).map((q, qi) => h("li", null,
          h("button", { type: "button", class: "bt-row", "data-key": "bq:q:" + (q.id || (gi + "-" + qi)),
            "data-control": "board_questions_open", onclick: () => questionDrawer(pid, g, q, reload) },
          h("span", { class: "bt-text" }, q.text),
          h("span", { class: "bt-meta" }, q.asked_at ? h("span", null, q.asked_at) : null,
            q.path ? h("code", null, q.path + (q.line ? ":" + q.line : "")) : null,
            (q.refs || []).slice(0, 3).map((r) => chip("neutral", null, r))))))));
    })));
}

function updatesCard(talk) {
  const ups = talk.updates || [];
  const head = h("header", { class: "bt-head" }, icon("pulse"), h("h4", { class: "bt-h" }, "Updates"),
    talk.measured && ups.length ? chip("info", null, plural(ups.length, "update")) : null);
  if (!talk.measured || !ups.length) {
    return h("section", { class: "bt-card", "data-control": "board_updates_open", "data-key": "bu:card" }, head,
      emptyState("board_updates", null, { icon: "pulse", what: !talk.measured ? talk.why : undefined, how: talk.how || undefined }));
  }
  return h("section", { class: "bt-card", "data-control": "board_updates_open", "data-key": "bu:card" }, head,
    h("ul", { class: "bt-ups" }, ups.slice(0, 12).map((u, idx) => h("li", null,
      h("button", { type: "button", class: "bt-row", "data-key": "bu:u:" + idx, "data-control": "board_updates_open",
        onclick: () => updateDrawer(u) },
      h("span", { class: "bt-meta" }, h("b", null, u.at || "undated"), u.by ? chip("info", "user", u.by) : null,
        (u.refs || []).slice(0, 3).map((r) => chip("neutral", null, r))),
      h("span", { class: "bt-text" }, u.text),
      u.path ? h("span", { class: "bt-meta" }, h("code", null, u.path + (u.line ? ":" + u.line : ""))) : null)))));
}

export function talkBlock(pid, talk, reload) {
  const t = talk || { measured: false, questions_by_whom: [], updates: [] };
  return h("div", { class: "bt-wrap", "data-id": "board_talk" }, questionsCard(pid, t, reload), updatesCard(t));
}
