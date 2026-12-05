/* Priorities: what to do first, per persona, as an Eisenhower matrix (FR-ROL1-AC-1, kernel/eisenhower.py).
   A project view (#/p/<pid>/priorities, in Now). The project's open work (its own items, the Board's tasks, the
   decisions waiting on the persona, open findings and incidents, assumptions coming due) in four quadrants: Do now,
   Schedule, Delegate, Drop. Each item says why it is there (what makes it urgent, what makes it important) and
   opens the thing itself. An item whose urgency cannot be read is listed as not measured, never forced into a
   quadrant. The persona switch reads the matrix for another persona (it changes nothing). Ask Rihma's "what should I
   do first?" answers the same Do now, by rule (kernel/roles_chat.py). Reading writes nothing. */

import { S, h, fill, icon, chip, api, enc, empty, plural, personaLabel } from "./core.js";
import { datum, emptyState } from "./words.js";

const TONE = { do: "critical", schedule: "accent", delegate: "warning", drop: "neutral" };
const ICON = { do: "alert", schedule: "clock", delegate: "users", drop: "x-circle" };
const HINT = { do: "urgent and important", schedule: "important, not urgent", delegate: "urgent, not important", drop: "neither urgent nor important" };
// Laid out through the CSSOM (the strict CSP allows no style attribute): two columns where there is room, one at 390 px.
const GRID = { display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 320px), 1fr))", gap: "12px", alignItems: "start" };
const KIND = { decision: "Decision", task: "Task", own: "Own item", finding: "Finding", incident: "Incident", assumption: "Assumption" };

function itemEl(it) {
  return h("li", { class: "mx-item", "data-item": it.id, "data-kind": it.kind },
    h("a", { href: it.route, "data-control": "matrix_item", "data-key": "mx-item:" + it.id }, datum(it.title)),
    " ", chip("neutral", null, KIND[it.kind] || it.kind),
    h("p", { class: "small muted mx-why" }, datum(it.why + "."), it.source ? " · " + it.source : ""));
}

function quadrant(m, q) {
  const list = m.quadrants[q] || [];
  return h("section", { class: "card mx-q mx-" + q, "data-quadrant": q, "aria-labelledby": "mx-h-" + q },
    h("header", { class: "card-head" }, h("span", { class: "card-ic" }, icon(ICON[q])),
      h("h3", { class: "card-t", id: "mx-h-" + q }, m.words[q]), h("span", { class: "card-tools" }, chip(TONE[q], null, String(list.length)))),
    h("p", { class: "small muted" }, HINT[q]),
    list.length ? h("ul", { class: "plain mx-list" }, list.slice(0, 25).map(itemEl),
      list.length > 25 ? h("li", { class: "muted small" }, "and " + plural(list.length - 25, "more")) : null)
      : h("p", { class: "muted small", "data-empty": "mx-" + q }, "Nothing here."));
}

function personaPick(pid, persona, box) {
  const choices = (S.personas || []).map((p) => h("option", { value: p.id, selected: p.id === persona || null }, p.label));
  const sel = h("select", { id: "mx-persona", "data-key": "mx-persona", "data-control": "matrix_view" }, choices);
  sel.addEventListener("change", () => draw(box, pid, sel.value));
  return h("div", { class: "field mx-persona" }, h("label", { for: "mx-persona" }, "As"), sel);
}

async function draw(box, pid, persona) {
  box.setAttribute("aria-busy", "true");
  const m = await api("GET", "/api/projects/" + enc(pid) + "/matrix?persona=" + enc(persona));
  box.removeAttribute("aria-busy");
  const nm = m.not_measured || [];
  const head = h("div", { class: "mx-head" }, personaPick(pid, persona, box),
    h("p", { class: "small", "data-key": "mx-rules" }, "Urgent: " + m.rules.urgent.join("; ") + ". Important: " + m.rules.important.join("; ") + "."));
  if (!m.measured) return fill(box, head, emptyState("priorities", null, { icon: "check-circle" }));
  fill(box, head,
    h("div", { class: "mx-grid", style: GRID, "data-control": "matrix_view", "data-persona": persona }, ["do", "schedule", "delegate", "drop"].map((q) => quadrant(m, q))),
    nm.length ? h("details", { class: "mx-nm", "data-key": "mx-nm" }, h("summary", null, chip("nm", "dashed", "Not measured"), " " + plural(nm.length, "item") + ": their urgency cannot be read"),
      h("ul", { class: "plain mx-list" }, nm.slice(0, 40).map(itemEl))) : null,
    h("p", { class: "small muted" }, icon("info"), " Read from the records as " + personaLabel(persona) + " when this view opens; nothing is changed."));
}

export function render(p) {
  const pid = p.meta.id;
  const box = h("div", { class: "mx-view", "data-control": "matrix_view" }, h("p", { class: "muted" }, "Reading what is open…"));
  draw(box, pid, S.persona).catch((e) => { box.removeAttribute("aria-busy"); fill(box, empty("alert", e.message)); });
  return box;
}
