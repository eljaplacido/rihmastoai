/* Actions for every gap a scan finds (FR-STA1-AC-15; kernel/scan_missing.py, kernel/scan_starters.py):
   Copy a starter (modal with path and text), File it as a change (signed POST /changes), and after filing
   Hand it to a coding agent (goal.js openHandoff). Nothing is written into the project's folders.
   Classes only (board_talk.css), no inline styles. */

import { h, icon, api, enc, button, say, signed, needPerson, openModal, closeModal } from "./core.js";
import { openHandoff } from "./goal.js";

function copyStarter(st) {
  const copyBtn = button("Copy", { icon: "copy", kind: "primary", key: "ps-miss-copy-go", onclick: () => {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(st.text).then(() => say("Starter copied for " + st.path, "good"),
        () => say("Select and copy the starter text.", "warning"));
    } else {
      say("Select and copy the starter text.", "info");
    }
  } });
  openModal("Starter: " + st.path, h("div", null,
    h("p", { class: "small muted" }, "Copy this into ", h("code", null, st.path), " in the project's folder. Rihmasto never writes into the project's folders."),
    h("pre", { class: "mf-pre", tabindex: "0" }, st.text),
    h("div", { class: "btns" }, copyBtn, button("Close", { kind: "small quiet", key: "ps-miss-copy-close", onclick: closeModal }))));
}

const FILED = new Map();

function handoffBtn(pid, key, cid) {
  return button("Hand it to a coding agent", {
    icon: "send", kind: "small primary", key: "ps-miss-hand:" + key,
    onclick: () => openHandoff(pid, { change: cid || "" }),
  });
}

export function fixActions(pid, x) {
  const fix = x && x.fix;
  if (!fix) return null;
  const wrap = h("span", { class: "mf-acts" });
  if (fix.starter) {
    wrap.append(button("Copy a starter", {
      icon: "copy", kind: "small quiet", key: "ps-miss-copy:" + x.key, control: "scan_missing_starter",
      onclick: () => copyStarter(fix.starter),
    }));
  }
  if (fix.change) {
    const fk = pid + ":" + x.key;
    if (FILED.has(fk)) {
      wrap.append(handoffBtn(pid, x.key, FILED.get(fk)));
      return wrap;
    }
    const fileBtn = button("File it as a change", {
      icon: "plus", kind: "small", key: "ps-miss-file:" + x.key, control: "scan_missing_file",
      onclick: async () => {
        if (!needPerson()) return;
        fileBtn.disabled = true;
        try {
          const out = await api("POST", "/api/projects/" + enc(pid) + "/changes",
            Object.assign({ text: fix.change }, signed()));
          const cid = out && out.card && out.card.id;
          FILED.set(fk, cid || "");
          say("Filed as change " + (cid || "") + ".", "good");
          fileBtn.replaceWith(handoffBtn(pid, x.key, cid));
        } catch (err) {
          fileBtn.disabled = false;
          say("Not filed: " + err.message, "warning");
        }
      },
    });
    wrap.append(fileBtn);
  }
  return wrap;
}

export function unmeasuredRows(unmeasured) {
  if (!unmeasured || !unmeasured.length) return null;
  return h("div", { class: "mf-unm", "data-id": "scan_unmeasured" },
    unmeasured.map((u) => h("p", { class: "small" }, icon("dashed"), " ", h("b", null, "Not measured: "),
      u.what + " — " + u.why + ".")));
}
