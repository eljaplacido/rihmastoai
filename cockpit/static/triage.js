/* Decide what matters (FR-NVL1, FR-NVL2, FR-DEC1; FB-0014): what waits on a decision, in a project (#/p/<pid>/triage)
   and in every project (#/decide).

   Both pages are the same view (decidequeue.js): the numbers that filter it, what is missing with its fix, the
   wait-age chart grouped by cause with what holds work up first (each row opening its record in the drill drawer),
   Rihma's proposals ticked in their rows and settled in one signed batch with live progress, each project's row now
   against what it should be, Rihma suggests, and the standing rules (only audit and trace, or apply by a rule).
   A project's page adds the assumptions that grew in importance as work touched them, with their trigger. The same
   answers come from Ask Rihma ("which decisions wait on me?", "settle what you can"). */

import { S, $, h, fill, icon, chip, api, enc, link, pageHead } from "./core.js";
import { pick, datum, emptyState } from "./words.js";
import { decideQueue } from "./decidequeue.js";

function head(title, sub) {
  return h("div", { class: "q" }, h("h2", { class: "view-h", tabindex: "-1" }, title), sub ? h("p", null, sub) : null);
}

function grewRow(pid, g) {
  return h("li", { class: "nvl-grew", "data-id": g.id }, h("b", null, g.id + " "), datum(g.text || ""),
    h("p", { class: "small" }, chip(g.blocking ? "warning" : "info", "pulse", g.blocking ? "Blocks the next step" : "Grew in importance"),
      " reconsider: ", datum(g.trigger || ""), g.blocks ? [" · ", datum(g.blocks)] : null),
    h("p", { class: "small muted" }, "Weight " + g.weight + ": ", datum(g.triggers.map((t) => t.said).join("; "))),
    h("a", { href: link(pid, "assumptions", g.id), class: "btn small", "data-control": "assumption_grew", "data-key": "grew:" + g.id }, "Confirm or correct it"));
}

/* The assumptions that grew in importance (kernel/assumption_weight.py), read from the project's triage. */
function grewSection(pid) {
  const box = h("section", { class: "card", "aria-labelledby": "nvl-g-h" }, h("h3", { class: "card-t", id: "nvl-g-h" }, "Assumptions that grew in importance"),
    h("p", { class: "muted small", "aria-busy": "true" }, "Reading the assumptions…"));
  api("GET", "/api/projects/" + enc(pid) + "/triage?persona=" + enc(S.persona || "")).then((t) => {
    fill(box, box.firstChild, t.grew.length ? h("ul", { class: "nvl-list" }, t.grew.map((g) => grewRow(pid, g)))
      : emptyState("triage", null, { what: "No assumption has grown in importance.",
        how: "An assumption grows as work touches it: a task, change, test or release on its requirement, an overdue review, or a failed check. It comes back here to reconsider." }));
  }).catch((e) => fill(box, box.firstChild, h("p", { class: "note warning" }, icon("alert"), " " + e.message)));
  return box;
}

export function render(p) {
  const pid = p.meta.id;
  return h("div", { class: "nvl-view" }, head("Decide what matters", pick("What waits on a decision here, what holds work up first and for how long; Rihma settles the rest for you on one yes.",
    "Open cards, agent actions, asks and repository proposals by cause and wait age; Rihma's rule-based proposals applied in one signed batch.")),
  decideQueue({ project: pid }), grewSection(pid));
}

export async function renderDecide(seq) {
  if (seq !== undefined && seq !== S.seq) return;
  document.title = "Decide what matters · Rihmasto";
  fill($("#main"), pageHead("Decide what matters", pick("What waits on a decision in every project, what holds work up first and for how long; Rihma settles the rest for you on one yes.",
    "Every project's open cards, agent actions, asks and repository proposals by cause and wait age; Rihma's rule-based proposals in one signed batch."), { icon: "list" }),
  h("div", { class: "nvl-view" }, decideQueue({ project: null })));
}
