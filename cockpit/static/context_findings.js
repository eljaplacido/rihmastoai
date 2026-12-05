/* The compression audit's findings grouped by kind and pack (FR-CTX1-AC-10, kernel/context_findings.py), for a
   project's Context view and the Data page's Context health card. Each group: how many times the kind is found on
   the pack across projects, the code that builds the pack (Rihmasto's own), samples and the proposal, with
   "File as a change on Rihmasto" (POST /api/context/findings/file, signed) or "Filed as C-xxxx" once it is.
   CSP-safe: classes only. */

import { h, fill, chip, button, api, act, say, signed, needPerson, enc } from "./core.js";

const CRITICAL = ["over_budget", "oversized_output"];

function words(kind) { return String(kind || "").replace(/_/g, " "); }

function filedLink(card) {
  return h("a", { href: "#/p/_factory/inbox/" + enc(card), class: "small", "data-key": "cf-card:" + card }, "Filed as " + card);
}

function groupRow(g, after) {
  const slot = h("span", { class: "cf-act" }, g.card ? filedLink(g.card) : button("File as a change on Rihmasto", {
    icon: "send", kind: "small", key: "cf-file:" + g.id, control: "context_findings_file",
    aria: "File " + g.count + " " + words(g.kind) + " on the " + g.where + " pack as one change on Rihmasto",
    onclick: (e) => {
      if (!needPerson()) return;
      act(e.currentTarget.closest(".cf-group"), async () => {
        const out = await api("POST", "/api/context/findings/file", Object.assign({ group: g.id }, signed()));
        g.card = out.card.id;
        fill(slot, filedLink(g.card));
        say(out.already ? g.id + " is filed already as " + g.card + "." : "Filed as " + g.card + " on Rihmasto: the fix reaches every project with this pack.", "good");
        if (after) after(out);
      });
    } }));
  return h("li", { class: "cf-group small", "data-key": "cf-group:" + g.id },
    h("div", { class: "cf-head" }, chip(CRITICAL.includes(g.kind) ? "critical" : "warning", "alert", g.count + " × " + words(g.kind)),
      " on ", h("b", null, g.where), h("span", { class: "mono muted" }, " " + g.code), " ", slot),
    h("p", { class: "muted" }, g.projects.length + (g.projects.length === 1 ? " project" : " projects") + ". For example: " + g.samples.join("; ")),
    h("p", null, "Proposed: " + g.proposal));
}

// The grouped list; ``after(out)`` runs once a group is filed (the caller may redraw).
export function groupedFindings(groups, after) {
  if (!groups || !groups.length) {
    return h("p", { class: "muted small" }, "Nothing found: every pack is within its budget, says each line once, and puts what changes after what does not.");
  }
  return h("ul", { class: "plain cx-list cf-groups", "data-control": "context_findings_file", "aria-label": "Compression findings, grouped" },
    groups.map((g) => groupRow(g, after)));
}
