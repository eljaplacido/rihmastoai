/* Agent reviews and audits (FR-ARV1, FR-ARV2, docs/guides/agent-reviews.md).

   A project's "Agent reviews" view: start a review or audit handed to a named agent (on this or another machine), see
   each one's state and hand-off, file the findings report that came back, and decide its findings
   (agentreview_findings.js). A change card that is really a review is offered "File as a review instead". Every write
   is signed by the person and their persona; reads run no git. */

import { h, fill, icon, chip, button, api, enc, card, act, say, signed, needPerson } from "./core.js";
import { pick, datum, emptyState, localDateTime } from "./words.js";
import { openHandoff } from "./goal.js";
import { handoffTracker } from "./projectstatus.js";
import { reachButton } from "./asks.js";
import { findingsBlock } from "./agentreview_findings.js";

const STATE_TONE = { asked: "info", handed: "info", working: "info", answered: "warning", reported: "warning",
  settled: "good", withdrawn: "neutral", expired: "neutral" };
const STATE_WORD = { asked: ["Waiting to be handed over", "asked"], handed: ["Handed to the agent", "handed"],
  working: ["The agent is on it", "working"], answered: ["An answer came back", "answered"],
  reported: ["Findings to decide", "reported"], settled: ["Every finding decided", "settled"],
  withdrawn: ["Withdrawn", "withdrawn"], expired: ["Expired", "expired"] };
const stateWord = (s) => { const w = STATE_WORD[s]; return w ? pick(w[0], w[1]) : s; };

function field(id, label, input) { return h("label", { class: "ak-field", for: id }, h("span", { class: "small" }, label), input); }

function startForm(pid, d, again) {
  const text = h("textarea", { id: "arv-text", rows: "3", maxlength: "4000", "data-key": "arv:text",
    placeholder: "What to review, for example: audit the payment flow for injection and secret handling" });
  const to = h("select", { id: "arv-to", "data-key": "arv:to" },
    Object.entries(d.agents || {}).map(([k, label]) => h("option", { value: k }, label)));
  const machine = h("select", { id: "arv-machine", "data-key": "arv:machine" }, h("option", { value: "" }, "This machine"),
    (d.machines || []).map((m) => h("option", { value: m.name }, m.name + (m.agents.length ? " (" + m.agents.join(", ") + ")" : ""))));
  const reqs = h("input", { id: "arv-reqs", "data-key": "arv:reqs", maxlength: "200", list: "arv-req-list",
    placeholder: "Optional: FR-2, FR-4 (what it should look at)" });
  const list = h("datalist", { id: "arv-req-list" }, (d.requirements || []).map((r) => h("option", { value: r })));
  const go = button("Hand it to the agent", { icon: "send", kind: "primary small", key: "arv:start", "data-control": "agent_review_start",
    onclick: () => act(go.parentNode, async () => {
      if (!needPerson()) return;
      if (!text.value.trim()) { say("Say what to review first.", "warning"); text.focus(); return; }
      const out = await api("POST", "/api/projects/" + enc(pid) + "/agent-reviews", Object.assign({ text: text.value.trim(), to: to.value,
        machine: machine.value, requirements: reqs.value.split(/[,\s]+/).filter(Boolean) }, signed()));
      say(out.said || ("Started " + out.review.id + ": hand it off next."), "good");
      text.value = "";
      again();
    }) });
  return card({ title: "Start a review", icon: "search", id: "arv-start",
    info: pick("An independent look by an AI agent: it reads, it changes nothing, and its findings come back for you to decide. It breaks no requirement, so it is not filed as a defect.",
      "A read-only review or audit as an ask with a brief (kernel/agent_review.py): no requirement is broken, nothing is built; findings come back as a structured report.") },
  h("div", { class: "ak-new" }, field("arv-text", "What to review", text),
    h("div", { class: "ak-fields" }, field("arv-to", "Which agent", to), field("arv-machine", "On which machine", machine),
      field("arv-reqs", pick("Requirements it looks at", "Scope requirements"), reqs)), list, h("div", { class: "btns" }, go)));
}

function suggestBlock(pid, rows, again) {
  if (!rows || !rows.length) return null;
  return card({ title: "Filed as a defect by mistake?", icon: "alert", id: "arv-suggest",
    info: "These open change cards read like a review or an audit. Filing one as a review withdraws the card and its which-requirement question, and keeps its words." },
  h("ul", { class: "ak-list" }, rows.map((c) => h("li", { class: "ak-row", "data-key": "arv-suggest:" + c.card },
    h("div", { class: "ak-head" }, h("b", null, c.card), " ", datum(c.title)),
    h("p", { class: "small muted" }, "Waits on " + c.waits_on + (c.by ? " · filed by " + c.by : "")),
    h("div", { class: "btns" }, button("File as a review instead", { icon: "search", kind: "small", key: "arv-refile:" + c.card,
      "data-control": "agent_review_from_change", onclick: (e) => act(e.currentTarget.parentElement, async () => {
        if (!needPerson()) return;
        const out = await api("POST", "/api/projects/" + enc(pid) + "/agent-reviews/from-change", Object.assign({ card: c.card, to: "generic" }, signed()));
        say(c.card + " is now agent review " + out.review.id + ": hand it to an agent next.", "good");
        again();
      }) }))))));
}

function reportForm(pid, r, again) {
  const text = h("textarea", { id: "arv-report-" + r.id, rows: "6", maxlength: "60000", "data-key": "arv:report:" + r.id,
    "aria-label": "The findings report of " + r.id, placeholder: "Paste the findings report: JSON or Markdown, as the brief asked" });
  const fromAsk = r.state === "answered" ? button("File " + r.ask + "'s answer as the report", { icon: "check", kind: "small primary",
    key: "arv-from-ask:" + r.id, "data-control": "agent_review_report", onclick: () => act(box, async () => {
      if (!needPerson()) return;
      const out = await api("POST", "/api/projects/" + enc(pid) + "/agent-reviews/" + enc(r.id) + "/report", Object.assign({ from_ask: true }, signed()));
      say(out.said, "good");
      again();
    }) }) : null;
  const paste = button("File the findings report", { icon: "upload", kind: "small", key: "arv-paste:" + r.id, "data-control": "agent_review_report",
    onclick: () => act(box, async () => {
      if (!needPerson()) return;
      if (!text.value.trim()) { say("Paste the report first.", "warning"); text.focus(); return; }
      const out = await api("POST", "/api/projects/" + enc(pid) + "/agent-reviews/" + enc(r.id) + "/report", Object.assign({ text: text.value }, signed()));
      say(out.said + (out.review.report && out.review.report.unstructured ? " No findings could be read: accept it whole, or file a clearer one." : ""), "good");
      again();
    }) });
  const box = h("details", { class: "arv-report", open: r.state === "answered" || null },
    h("summary", null, "Paste the findings report"), fromAsk ? h("p", { class: "btns" }, fromAsk) : null,
    r.answer ? h("pre", { class: "ak-text", "data-ud": "" }, r.answer.text) : null, text, h("div", { class: "btns" }, paste));
  return box;
}

// A reply link for an agent elsewhere (another machine, no shared console): its answer comes back on the review's ask,
// once. The link is shown here, once, to pass on.
function replyLink(pid, r) {
  const out = h("div", { class: "arv-link-out", "aria-live": "polite" });
  const go = button("Reply link", { icon: "link", kind: "small quiet", key: "arv-link:" + r.id, "data-control": "ask_link",
    onclick: () => act(go.parentNode, async () => {
      if (!needPerson()) return;
      const l = await api("POST", "/api/projects/" + enc(pid) + "/asks/" + enc(r.ask) + "/link", signed());
      fill(out, h("p", { class: "small" }, datum(l.said)), h("pre", { class: "ak-text", "data-ud": "" }, l.how));
      say("A reply link for " + r.id + " is shown once: pass it to the agent elsewhere.", "good");
    }) });
  return h("span", { class: "arv-link" }, go, out);
}

function reviewActs(pid, r, again) {
  const open = ["asked", "handed", "working", "answered"].includes(r.state);
  return h("div", { class: "btns" },
    open ? button("Hand off", { icon: "send", kind: r.state === "asked" ? "small primary" : "small", key: "arv-hand:" + r.id,
      "data-control": "agent_review_handoff", onclick: () => openHandoff(pid, { change: r.id, to: r.to }) }) : null,
    r.machine && open ? reachButton(r.machine, [], "Test connection to " + r.machine) : null,
    open && r.ask ? replyLink(pid, r) : null,
    open ? button("Withdraw", { icon: "x", kind: "small quiet", key: "arv-withdraw:" + r.id, "data-control": "agent_review_withdraw",
      onclick: (e) => act(e.currentTarget.parentElement, async () => {
        if (!needPerson()) return;
        await api("POST", "/api/projects/" + enc(pid) + "/agent-reviews/" + enc(r.id) + "/withdraw", signed());
        say(r.id + " is withdrawn, and its ask with it.", "good");
        again();
      }) }) : null);
}

function reviewRow(pid, r, again, d) {
  return h("li", { class: "ak-row arv-row", "data-key": "arv:" + r.id, "data-state": r.state },
    h("div", { class: "ak-head" }, h("b", null, r.id), " ", chip(STATE_TONE[r.state] || "neutral", null, stateWord(r.state)), " ",
      h("span", { class: "small muted" }, "to " + r.to + (r.machine ? " on " + r.machine : "") + " · " + localDateTime(r.at)
        + (r.ask ? " · " + pick("its ask", "ask") + " " + r.ask : "") + (r.requirements && r.requirements.length ? " · " + r.requirements.join(", ") : ""))),
    h("p", { class: "ak-q", "data-ud": "" }, r.text),
    h("p", { class: "small" }, icon("clock"), " Waits for ", r.waits_for || "nothing"),
    r.handoff ? h("ul", { class: "plain ho-list" }, handoffTracker(pid, r.handoff, again)) : null,
    reviewActs(pid, r, again),
    ["asked", "handed", "working", "answered", "reported"].includes(r.state) ? reportForm(pid, r, again) : null,
    r.report ? findingsBlock(pid, r, again, d) : null);
}

function body(pid, d, again) {
  const counts = Object.entries(d.states || {}).filter(([, n]) => n).map(([s, n]) => n + " " + stateWord(s).toLowerCase());
  return [
    counts.length ? h("p", { class: "small muted" }, counts.join(" · ")) : null,
    suggestBlock(pid, d.suggest, again),
    startForm(pid, d, again),
    card({ title: "Reviews and audits", icon: "list", id: "arv-list" },
      d.reviews.length ? h("ul", { class: "ak-list", "data-control": "agent_reviews_list" }, d.reviews.map((r) => reviewRow(pid, r, again, d)))
        : h("div", { "data-control": "agent_reviews_list" }, emptyState("agent_reviews", null, { icon: "search" }))),
  ].filter(Boolean);
}

export function render(p) {
  const pid = p.meta.id;
  const holder = h("div", { class: "arv-view" }, h("p", { class: "muted", "aria-busy": "true" }, "Reading the agent reviews…"));
  const again = () => api("GET", "/api/projects/" + enc(pid) + "/agent-reviews").then((d) => fill(holder, ...body(pid, d, again)))
    .catch((e) => fill(holder, h("div", { class: "note critical" }, icon("alert"), h("span", null, "Agent reviews could not be read: " + e.message))));
  const root = h("div", null, h("div", { class: "q" }, h("h2", { class: "view-h", tabindex: "-1" }, "Agent reviews"),
    h("p", null, pick("Ask an AI agent for an independent review or audit. Its findings come back ranked, each checked against the code, and you choose which become changes.",
      "Read-only reviews and audits handed to coding agents: findings parsed, evidence checked at a commit, each accepted into the change loop or dismissed with a reason."))), holder);
  again();
  return root;
}
