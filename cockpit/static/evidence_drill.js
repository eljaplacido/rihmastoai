/* What proves a control (FR-BIZ1-AC-12; kernel/evidence_controls.py drill, cockpit/evidence_routes.py
   GET /api/projects/<pid>/attestation/control?id=). On a project's Evidence each control's name is a button that opens
   the drill drawer: its status chip (evidenced, partly evidenced or not evidenced, never "compliant": a reviewer judges
   conformity), What proves it (the records behind it, each a link into the Ledger, the Inbox or Health), What is
   missing with the one step that raises it, and Ask Rihma "What proves <control> on this project?".
   Exports: openControl(pid, row) and controlButton(pid, row), used by project.js VIEW_FN.evidence. */

import { h, icon, api, enc, button } from "./core.js";
import { openDrawer } from "./tracedrawer.js";
import { openAssistant, send as askRihma, takeThere } from "./assistant.js";

const TONE = { evidenced: ["good", "check-circle"], partial: ["warning", "alert"], no: ["nm", "dashed"] };

function section(title, iconName, ...kids) {
  return h("section", { class: "td-sec" }, h("h3", { class: "td-sec-h" }, icon(iconName), h("span", null, title)), ...kids);
}

function recordsEl(d) {
  if (!(d.records || []).length) return section("What proves it", "file-check", h("p", { class: "small nm-text" }, "No record proves it yet."));
  return section("What proves it", "file-check", h("ul", { class: "evd-list small", "data-key": "evd-records" }, d.records.map((r) => h("li", null,
    r.href ? h("a", { href: r.href }, r.what) : r.what,
    r.person ? h("small", { class: "muted" }, " · " + r.person + (r.persona ? " (" + String(r.persona).replace(/_/g, " ") + ")" : "")) : null,
    r.at ? h("small", { class: "muted" }, " · " + r.at) : null))));
}

function missingEl(d) {
  if (!(d.missing || []).length) return null;
  return section("What is missing", "alert", h("ul", { class: "evd-list small", "data-key": "evd-missing" }, d.missing.map((m, i) => h("li", null, m.what,
    m.step ? [" ", button(m.step.label, { icon: "arrow-right", kind: "tiny", key: "evd-step:" + i, "data-control": m.step.control || "evidence_control",
      onclick: () => takeThere({ route: m.step.route, control: m.step.control }) })] : null))));
}

export function openControl(pid, row) {
  const s = TONE[row.status] || ["nm", "dashed"];
  openDrawer({ title: row.control + " · " + (row.topic || ""), sub: "What proves it on this project", icon: "file-check",
    state: { tone: s[0], icon: s[1], text: row.word || row.status },
    what: "The records behind this control, read from the same files the attestation reads. Evidenced, partial or not: a reviewer judges conformity.",
    load: () => api("GET", "/api/projects/" + enc(pid) + "/attestation/control?id=" + enc(row.control)).then((d) => {
      if (!d.found) return { error: d.why };
      const t = TONE[d.status] || ["nm", "dashed"];
      return { state: { tone: t[0], icon: t[1], text: d.word }, what: d.by ? "Evidenced by: " + d.by + ". " + d.note + "." : d.note + ".",
        body: () => h("div", null, recordsEl(d), missingEl(d)) };
    }),
    actions: [{ label: "Ask Rihma", icon: "sparkles", key: "evd-ask", control: "assistant",
      onclick: (e, dr) => { dr.close(); openAssistant(); askRihma("What proves " + row.control + " on this project?"); } }],
    record: row, recordId: row.control });
}

// The Control cell of the Evidence table: the control's name as a button that opens its drill.
export function controlButton(pid, row) {
  return h("button", { type: "button", class: "btn tiny quiet ev-control mono nowrap", "data-key": "ev-control:" + row.control,
    "data-control": "evidence_control", "aria-label": "What proves " + row.control, onclick: () => openControl(pid, row) }, row.control);
}
