/* Reading a source again, confirmed first (FR-DAT2-AC-1, kernel/data_reread.py): before the drawer's Read again is
   sent, a dialog names what is read, from which folder or revision, what is written in Rihmasto's records, and that
   nothing is sent to a model. Confirm sends the source's own signed request; Cancel sends nothing. A folder that is
   not on this computer says not measured, and Confirm is not offered. */

import { h, icon, button, api, say, needPerson, signed, openModal, closeModal } from "./core.js";
import { datum } from "./words.js";

export function confirmReread(row, after) {
  const r = row.reread;
  if (!r) return;
  const go = async () => {
    if (!needPerson()) return;
    try {
      const out = await api(r.method || "POST", r.path, signed());
      closeModal();
      say(out && out.said ? out.said : r.label + ": done.", (out && out.tone) || "good");
      if (after) after(out);
    } catch (e) { say("Not done: " + e.message, "warning"); }
  };
  const writes = (r.writes || []).length ? h("ul", { class: "plain small" }, r.writes.map((w) => h("li", null, h("code", null, w)))) : h("p", { class: "small muted" }, "Rihmasto's own records of it.");
  openModal(r.label, h("div", { class: "dv-reread", "data-control": "data_reread" },
    h("dl", { class: "kv" },
      h("div", null, h("dt", null, "Reads"), h("dd", null, datum(r.reads || row.plain || row.label))),
      h("div", null, h("dt", null, "From"), h("dd", null, datum(r.from || "where it was read before"))),
      h("div", null, h("dt", null, "Writes"), h("dd", null, writes)),
      h("div", null, h("dt", null, "A model"), h("dd", null, "Nothing is sent to a model."))),
    r.not_measured ? h("p", { class: "note warning small" }, icon("info"), " Not measured: the folder it was read from is not on this computer, so it cannot be read again here.") : null,
    h("p", { class: "small muted" }, "Signed with your name and persona, and recorded in the project's record of events."),
    h("div", { class: "cx-actions" },
      r.not_measured ? null : button("Confirm", { icon: "check", kind: "primary", key: "dv-reread-confirm", "data-control": r.control || "data_reread", onclick: go }),
      button("Cancel", { kind: "quiet", key: "dv-reread-cancel", onclick: () => closeModal() }))), { icon: "refresh" });
}
