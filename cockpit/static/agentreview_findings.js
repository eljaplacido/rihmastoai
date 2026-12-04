/* An agent review's findings, ranked, and the decision on each (FR-ARV2).

   Each finding: its severity, title, summary, each evidence with its verdict as checked when the report was filed
   (found, not found, not measured, and why), the class proposed and the requirement it names. A batch bar accepts the
   chosen findings as change cards in one signed act, or dismisses them with a reason; a critical or high one is
   dismissed only by a persona that answers for it (the server says so). A report no finding could be read from is
   offered whole. */

import { h, icon, chip, button, api, enc, act, say, signed, needPerson } from "./core.js";
import { pick, datum } from "./words.js";

const SEV_TONE = { critical: "critical", high: "warning", medium: "info", low: "neutral", info: "neutral" };
const VERDICT_TONE = { found: "good", "not found": "warning", "not measured": "nm" };
const CLASSES = [["defect", "Defect"], ["change_request", "Change request"], ["new_requirement", "New requirement"],
  ["infra_change", "Infrastructure change"], ["question", "Question"]];

function evidence(e) {
  return h("li", { class: "small" }, chip(VERDICT_TONE[e.verdict] || "nm", null, e.verdict), " ", h("code", { "data-ud": "" }, e.text),
    e.why ? h("span", { class: "muted" }, " · " + e.why) : null);
}

function decisionChip(d) {
  if (!d) return null;
  return d.verdict === "accepted" ? chip("good", "check", "accepted as " + d.card)
    : chip("neutral", "x", "dismissed: " + (d.reason || ""), { "data-ud": "" });
}

const ON_REQ = ["defect", "change_request"];     // the classes that name a requirement

// The requirement a defect or change request is on: the live requirements, the proposed one first chosen.
function reqSelect(r, f, reqs, cls) {
  const have = Array.from(new Set([].concat(f.proposed.requirement ? [f.proposed.requirement] : [], reqs || [])));
  const sel = h("select", { "data-key": "arv-req:" + r.id + ":" + f.id, "aria-label": "The requirement " + f.id + " is on" },
    h("option", { value: "" }, "no requirement"),
    have.map((q) => h("option", { value: q, selected: q === f.proposed.requirement || null }, q)));
  const wrap = h("span", { class: "arv-req" }, " on ", sel);
  const shown = () => { wrap.hidden = !ON_REQ.includes(cls.value); };
  cls.addEventListener("change", shown);
  shown();
  return { sel, wrap };
}

function findingRow(r, f, picks, reqs) {
  const box = f.decision ? null : h("input", { type: "checkbox", id: "arv-f-" + r.id + "-" + f.id, "data-key": "arv-f:" + r.id + ":" + f.id,
    "aria-label": "Choose " + f.id });
  const cls = f.decision ? null : h("select", { "data-key": "arv-cls:" + r.id + ":" + f.id, "aria-label": "What " + f.id + " becomes" },
    CLASSES.map(([k, w]) => h("option", { value: k, selected: k === f.proposed.class || null }, w)));
  const req = cls ? reqSelect(r, f, reqs, cls) : null;
  if (box) picks.push({ id: f.id, box, cls, req: req.sel, severity: f.severity });
  return h("li", { class: "ak-row arv-f", "data-key": "arv-finding:" + r.id + ":" + f.id, "data-severity": f.severity },
    h("div", { class: "ak-head" }, box, h("b", null, f.id), " ", chip(SEV_TONE[f.severity] || "neutral", null, f.severity), " ",
      h("span", { "data-ud": "" }, f.title), " ", decisionChip(f.decision)),
    f.summary ? h("p", { class: "small", "data-ud": "" }, f.summary) : null,
    f.evidence && f.evidence.length ? h("ul", { class: "plain arv-ev" }, f.evidence.map(evidence))
      : h("p", { class: "small muted" }, "No evidence given: nothing to check."),
    f.suggestion ? h("p", { class: "small" }, h("b", null, "Suggested: "), datum(f.suggestion)) : null,
    cls ? h("p", { class: "small" }, pick("Becomes ", "Class "), cls, req.wrap,
      h("span", { class: "muted" }, " · " + f.proposed.why)) : null);
}

function batchBar(pid, r, picks, again) {
  const reason = h("input", { id: "arv-reason-" + r.id, maxlength: "500", "data-key": "arv-reason:" + r.id, placeholder: "Why you dismiss them (kept with the review)",
    "aria-label": "Reason for dismissing" });
  const chosen = () => picks.filter((x) => x.box.checked);
  const base = "/api/projects/" + enc(pid) + "/agent-reviews/" + enc(r.id);
  const accept = button("Accept selected", { icon: "check", kind: "small primary", key: "arv-accept:" + r.id, "data-control": "agent_review_accept",
    onclick: () => act(bar, async () => {
      const c = chosen();
      if (!c.length) { say("Choose the findings to accept first.", "warning"); return; }
      if (!needPerson()) return;
      const classes = {}; const requirements = {};
      c.forEach((x) => { classes[x.id] = x.cls.value; if (ON_REQ.includes(x.cls.value) && x.req.value) requirements[x.id] = x.req.value; });
      const out = await api("POST", base + "/accept", Object.assign({ report: r.report.sha256.slice(0, 12), findings: c.map((x) => x.id),
        classes, requirements }, signed()));
      say(out.said, "good");
      again();
    }) });
  const dismiss = button("Dismiss selected", { icon: "x", kind: "small", key: "arv-dismiss:" + r.id, "data-control": "agent_review_dismiss",
    onclick: () => act(bar, async () => {
      const c = chosen();
      if (!c.length) { say("Choose the findings to dismiss first.", "warning"); return; }
      if (!reason.value.trim()) { say("Say why they are dismissed.", "warning"); reason.focus(); return; }
      if (!needPerson()) return;
      const out = await api("POST", base + "/dismiss", Object.assign({ report: r.report.sha256.slice(0, 12), findings: c.map((x) => x.id),
        reason: reason.value.trim() }, signed()));
      say(out.said, "good");
      again();
    }) });
  const high = button("Choose critical and high", { icon: "alert", kind: "small quiet", key: "arv-high:" + r.id,
    onclick: () => picks.forEach((x) => { x.box.checked = x.severity === "critical" || x.severity === "high"; }) });
  const bar = h("div", { class: "arv-bar" }, h("div", { class: "btns" }, high, accept), h("div", { class: "ak-fields" }, reason, dismiss));
  return bar;
}

// Put a new ask to the same agent for the findings format the brief gives; its answer is filed here as a report.
function reaskButton(pid, r, format) {
  return button("Ask for the findings format", { icon: "send", kind: "small", key: "arv-reask:" + r.id, "data-control": "ask_put",
    onclick: (e) => act(e.currentTarget.parentElement, async () => {
      if (!needPerson()) return;
      const out = await api("POST", "/api/projects/" + enc(pid) + "/asks", Object.assign({ to: r.to, machine: r.machine || "",
        text: "The findings report of agent review " + r.id + " could not be read. Send it again in this format, read-only as before.\n\n" + (format || ""),
        why: "The findings of " + r.id + " could not be read" }, signed()));
      say((out.said || "Asked.") + " Paste its answer here as the report of " + r.id + " when it comes back.", "good");
    }) });
}

function wholeBlock(pid, r, again, format) {
  if (r.report.whole) return h("p", { class: "small" }, chip("good", "check", "filed whole as " + r.report.whole.card));
  return h("div", { class: "note warning" }, icon("alert"), h("span", null, "No finding could be read from this report. "),
    reaskButton(pid, r, format), " ",
    button("Accept it whole as one change", { icon: "check", kind: "small", key: "arv-whole:" + r.id, "data-control": "agent_review_accept",
      onclick: (e) => act(e.currentTarget.parentElement, async () => {
        if (!needPerson()) return;
        const out = await api("POST", "/api/projects/" + enc(pid) + "/agent-reviews/" + enc(r.id) + "/accept",
          Object.assign({ report: r.report.sha256.slice(0, 12), findings: ["ALL"] }, signed()));
        say(out.said, "good");
        again();
      }) }));
}

export function findingsBlock(pid, r, again, d) {
  const rep = r.report;
  const picks = [];
  const rows = rep.findings.map((f) => findingRow(r, f, picks, (d || {}).requirements));
  return h("section", { class: "arv-findings", "data-control": "agent_review_findings", "aria-label": "Findings of " + r.id },
    h("h4", { class: "ps-h" }, rep.headline),
    h("p", { class: "small muted" }, "Report " + rep.sha256.slice(0, 12) + " (" + rep.via + (rep.agent ? ", " + rep.agent : "") + ") · "
      + (rep.checked_at ? "evidence checked at " + rep.checked_at.slice(0, 12) : "evidence not checked: " + (rep.which || "no commit could be read"))
      + (r.reports > 1 ? " · " + r.reports + " reports, the latest shown" : "") + (rep.more ? " · more findings than shown were cut" : "")),
    rep.unstructured ? wholeBlock(pid, r, again, (d || {}).format) : null,
    rows.length ? h("ul", { class: "ak-list" }, rows) : null,
    picks.length ? batchBar(pid, r, picks, again) : null);
}
