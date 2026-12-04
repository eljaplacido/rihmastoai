/* Ask Rihma's proposals for agent reviews (kernel/agent_review_chat.py, FR-ARV1, FR-ARV2): each calls the same signed
   route a click in the Agent reviews view calls, after a person confirms it. */

import { api, enc, signed, PROPOSALS } from "./core.js";

const base = (a, pid) => "/api/projects/" + enc(pid || a.project) + "/agent-reviews";
const ids = (a) => (a.findings || []).join(", ");

Object.assign(PROPOSALS, {
  agent_review_start: { words: ["Start the review", "search"],
    describe: (a) => ["Hand an agent review to " + a.to + (a.machine ? " on " + a.machine : "") + ": " + a.text]
      .concat(a.requirements && a.requirements.length ? ["It looks at " + a.requirements.join(", ")] : []),
    call: (a, pid) => api("POST", base(a, pid), Object.assign({ text: a.text, to: a.to, machine: a.machine || "",
      requirements: a.requirements || [] }, signed())) },
  agent_review_from_change: { words: ["File it as a review", "search"],
    describe: (a) => ["File " + a.card + " as an agent review; the card and its which-requirement question are withdrawn"],
    call: (a, pid) => api("POST", base(a, pid) + "/from-change", Object.assign({ card: a.card, to: a.to || "generic" }, signed())) },
  agent_review_report: { words: ["File the findings report", "upload"],
    describe: (a) => [a.from_ask ? "File the answer on " + a.review + "'s ask as its findings report"
      : "File the findings report of " + a.review + " (" + String(a.text || "").length + " characters)"],
    call: (a, pid) => api("POST", base(a, pid) + "/" + enc(a.review) + "/report",
      Object.assign(a.from_ask ? { from_ask: true } : { text: a.text }, signed())) },
  agent_review_accept: { words: ["Accept the findings", "check"],
    describe: (a) => (a.findings || []).map((f) => f + " of " + a.review + " becomes a " + String((a.classes || {})[f] || "change").replace(/_/g, " ")
      + ((a.requirements || {})[f] ? " on " + a.requirements[f] : "")),
    call: (a, pid) => api("POST", base(a, pid) + "/" + enc(a.review) + "/accept", Object.assign({ report: a.report || "",
      findings: a.findings || [], classes: a.classes || {}, requirements: a.requirements || {} }, signed())) },
  agent_review_dismiss: { words: ["Dismiss the findings", "x"],
    describe: (a) => ["Dismiss " + ids(a) + " of " + a.review + " because " + a.reason],
    call: (a, pid) => api("POST", base(a, pid) + "/" + enc(a.review) + "/dismiss", Object.assign({ report: a.report || "",
      findings: a.findings || [], reason: a.reason }, signed())) },
  agent_review_withdraw: { words: ["Withdraw the review", "x"],
    describe: (a) => ["Withdraw " + a.review + " and its ask"],
    call: (a, pid) => api("POST", base(a, pid) + "/" + enc(a.review) + "/withdraw", signed()) },
});
