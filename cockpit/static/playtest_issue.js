/* Report an issue found in play (FR-INS2-AC-10; kernel/playtest_issue.py): from the play-test map's header, a part's
   row and right after a failed play-test, the tester files what went wrong as a defect card for the developer, tied
   to the part and the build, signed with their name (POST /api/projects/<pid>/playtest/issue). The part's row then
   shows "n reported", and the card's state now. Nothing is written into the project's folder. Classes only. */

import { h, icon, api, say, button, chip, enc, needPerson, signed, openModal, closeModal, plural } from "./core.js";

const MAX = 2000;

export function issueDialog(pid, data, part, done, initialText) {
  const sel = h("select", { class: "w-select", id: "pti-part", "data-key": "pti-part" },
    h("option", { value: "*" }, "The whole build"),
    (data.rows || []).filter((r) => !r.area).map((r) => h("option", { value: r.key, selected: r.key === part || null }, r.label)));
  const text = h("textarea", { id: "pti-text", rows: "4", maxlength: String(MAX), "data-key": "pti-text",
    placeholder: "What went wrong, and how to see it again" });
  if (initialText) text.value = String(initialText).slice(0, MAX);
  const go = button("Report it", { icon: "alert", kind: "primary", key: "pti-send", "data-control": "playtest_report", onclick: async () => {
    if (!needPerson()) return;
    if (!text.value.trim()) { say("Say what went wrong first.", "warning"); return; }
    go.disabled = true;
    try {
      const out = await api("POST", "/api/projects/" + enc(pid) + "/playtest/issue",
        Object.assign({ subsystem: sel.value, text: text.value }, signed()));
      closeModal();
      say(out.said, "good");
      if (done) done(out.playtest);
    } catch (e) { go.disabled = false; say("Not reported: " + e.message, "warning"); }
  } });
  openModal("Report an issue", h("div", { class: "pt-form" },
    h("p", { class: "small muted" }, "Filed as a defect card for the developer, tied to the part and build " + ((data.build || {}).revision || "not read")
      + ", signed with your name. Nothing is written into the project's folder."),
    h("label", { for: "pti-part" }, "Where you found it"), sel, h("label", { for: "pti-text" }, "What went wrong"), text,
    h("div", { class: "btns" }, go, button("Cancel", { kind: "small", onclick: () => closeModal() }))), { icon: "alert" });
}

/* The header's button. */
export function reportButton(pid, data, done) {
  return button("Report an issue", { icon: "alert", kind: "small", key: "pti-open", "data-control": "playtest_report",
    onclick: () => issueDialog(pid, data, null, done) });
}

/* "n reported" on a part's row, when any. */
export function reportedChip(r) {
  const n = (r.reported || {}).count || 0;
  return n ? chip("warning", "flag", plural(n, "reported", "reported")) : null;
}

/* What was reported from play, per part, with each card's state now. */
export function reportedList(pid, data) {
  const rows = (data.rows || []).filter((r) => (r.reported || {}).count);
  const whole = (data.reported || {}).whole || [];
  const items = rows.flatMap((r) => r.reported.items.map((i) => Object.assign({ part: r.label }, i)))
    .concat(whole.map((i) => Object.assign({ part: "the whole build" }, i)));
  if (!items.length) return null;
  return h("details", { class: "pt-more", "data-key": "pti-reported" }, h("summary", null, plural(items.length, "issue") + " reported from play"),
    h("ul", { class: "plain" }, items.map((i) => h("li", null, chip(i.state === "open" ? "warning" : "neutral", null, i.state || "open"), " ",
      h("a", { href: i.href }, i.card), " " + i.title, h("small", { class: "muted" }, " · " + i.part)))));
}
