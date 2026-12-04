/* The board kept outside git, on a project's status card (FR-STA1-AC-18; kernel/external_board.py): the "Board kept
   elsewhere" chip opens its drawer.

   The drawer says the board's data model as the skill or document that names it says it: its collections and their
   fields, its status words and epic stages, its item codes, and that the board is the status master (its own words
   are kept on each card, never a parallel status) (extboard_model). What was last read or imported of it and when.
   "Import its export" (extboard_import) takes the board's export pasted or chosen as a file (JSON, or CSV with a
   header row): its items become Board cards, each in the column its own word puts it in by the link's status map,
   else the data model; a word nothing maps is put in Backlog and said. "Keep it in step" goes to the External board
   panel on the Board. Classes only. */

import { h, chip, api, enc, say, signed, needPerson, button, plural, openModal, closeModal } from "./core.js";
import { pick, localDateTime } from "./words.js";
import { openDrawer } from "./tracedrawer.js";
import { takeThere } from "./assistant.js";

function modelRows(m) {
  const master = h("li", null, chip("info", "flag", "The board is the status master"), " its own words are kept, never a parallel status");
  if (!m) return [h("li", { class: "muted" }, "No data model is read: no skill or document of the project names the board with its collections and statuses."), master];
  return [
    h("li", null, "Read from ", h("code", null, m.path + (m.line ? ":" + m.line : ""))),
    ...(m.collections || []).map((c) => h("li", null, h("b", null, c.name), ": " + (c.fields || []).join(", "))),
    ...Object.entries(m.statuses || {}).map(([k, v]) => h("li", null, "Statuses (" + k + "): " + v.join(" · "))),
    (m.stages || []).length ? h("li", null, "Epic stages: " + m.stages.join(" → ")) : null,
    m.code_pattern ? h("li", null, "Item codes look like " + m.code_pattern) : null,
    master,
  ];
}

async function importIt(pid, text, format, again) {
  if (!needPerson()) return;
  try {
    const out = await api("POST", "/api/projects/" + enc(pid) + "/board/external/import", Object.assign({ data: text, format }, signed()));
    closeModal();
    say(out.said || "Imported " + plural(out.imported, "item") + ".", "good");
    if (again) again();
  } catch (e) { say("Not imported: " + e.message, "warning"); }
}

/* Import its export: paste it, or choose its file; JSON or CSV with a header row. */
export function importDialog(pid, again) {
  const text = h("textarea", { rows: "8", "aria-label": "The board's export", "data-key": "extboard:text", placeholder: "[{\"id\": \"12\", \"title\": \"Hero sprite\", \"status\": \"In Progress\"}]" });
  const file = h("input", { type: "file", accept: ".json,.csv,application/json,text/csv", "aria-label": "Its file", "data-key": "extboard:file" });
  const format = h("select", { "aria-label": "Format", "data-key": "extboard:format" }, h("option", { value: "" }, "Tell by its content"), h("option", { value: "json" }, "JSON"), h("option", { value: "csv" }, "CSV"));
  file.addEventListener("change", () => {
    const f = file.files && file.files[0];
    if (!f) return;
    f.text().then((t) => { text.value = t; if (/\.csv$/i.test(f.name)) format.value = "csv"; });
  });
  const form = h("form", { class: "xb-form" }, h("label", { class: "small" }, "Paste it ", text), h("label", { class: "small" }, "or choose its file ", file),
    h("label", { class: "small" }, "Format ", format),
    h("div", { class: "btns" }, button("Import", { kind: "primary", type: "submit", key: "extboard:import", control: "extboard_import" })));
  form.addEventListener("submit", (e) => { e.preventDefault(); importIt(pid, text.value, format.value, again); });
  openModal("Import the board's export", form, { icon: "download" });
}

function drawer(pid, v, found) {
  const snap = v.snapshot;
  const last = v.last_import;
  openDrawer({ title: pick("Board kept elsewhere", "External board"), icon: "link", sub: v.link.linked ? v.link.kind_said : "not linked",
    state: snap ? { tone: "info", icon: "check-circle", text: plural(snap.count || 0, "item") + " read " + localDateTime(snap.at) + " (" + snap.via + ")" } : { tone: "nm", icon: "dashed", text: "not read yet" },
    what: "A board the project keeps outside git." + (v.link.linked ? " Linked: " + v.link.address + "." : " Link it on the Board to keep it in step, or import its export here."),
    body: h("div", { "data-control": "extboard_model", "data-key": "extboard-model" },
      h("h4", { class: "ps-h" }, "Its data model"), h("ul", { class: "plain ps-dl" }, modelRows(v.model)),
      found.length ? [h("h4", { class: "ps-h" }, "Named in the project"), h("ul", { class: "plain ps-dl" }, found.map((b) => h("li", null, b.tracker + ": ", h("a", { href: b.url, target: "_blank", rel: "noopener" }, b.url),
        h("small", { class: "muted" }, " in " + b.path + ":" + b.line))))] : null,
      last ? h("p", { class: "muted small" }, "Last import " + localDateTime(last.at) + ": " + plural(last.count, "item") + (last.unknown && last.unknown.length ? "; unmapped words: " + last.unknown.join(", ") : "")) : null),
    record: v, actions: [
      { label: "Import its export", icon: "download", key: "extboard-import", control: "extboard_import", onclick: (e, d) => { d.close(); importDialog(pid); } },
      { label: "Keep it in step", icon: "arrow-right", key: "extboard-sync", control: "xb_state", onclick: (e, d) => { d.close(); takeThere({ route: "#/p/" + enc(pid) + "/board", control: "xb_state" }); } }] });
}

/* The status card's chip (replaces the "cannot read it itself" chip): opens the drawer with the model and the import. */
export function extBoardChip(pid, boards) {
  const found = boards || [];
  const b = h("button", { type: "button", class: "ps-st", "data-key": "ps-st:boards", "data-control": "extboard_model" },
    chip(found.length ? "good" : "nm", found.length ? "check-circle" : "dashed", pick("Board kept elsewhere", "External board") + (found.length ? ": " + found.length : ": none")));
  b.addEventListener("click", () => api("GET", "/api/projects/" + enc(pid) + "/board/external").then((v) => drawer(pid, v, found))
    .catch((e) => say("The external board could not be read: " + e.message, "warning")));
  return h("li", null, b);
}
