/* A person's verdict on feedback (kernel/feedback_verdict.py, kernel/feedback_close.py, FR-FBL2): a fixed item that
   works is closed with its fix confirmed (It works, close it); an open one is closed without a fix, with why (Close);
   a closed or won't-fix item goes back to received with what still happens (Reopen); open items are selected and
   closed together in one signed batch (Close selected). Each is signed and repaints the page; the kernel refuses what
   is not whole. Ask Rihma does the same ("FB-0012 works", "close FB-0012, duplicate", "reopen FB-0012: still empty",
   "close the received ones that <words>: <why>"). 100% CSP-safe (no inline styles or scripts). */

import { h, chip, api, button, say, signed, needPerson } from "./core.js";

const OPEN = ["received", "being fixed"];
const REOPENS = ["won't fix", "closed"];

async function post(path, body, done, repaint) {
  if (!needPerson()) return;
  try {
    const out = await api("POST", path, Object.assign(body, signed()));
    say(done(out), "good");
    repaint();
  } catch (e) { say("Not moved: " + e.message, "warning"); }
}

const itemPath = (id) => "/api/feedback/loop/" + encodeURIComponent(id);

/* The verdict buttons of one row, by its state; a Done tick on an item a person confirmed. */
export function verdicts(r, repaint) {
  const fix = r.fix || {};
  if (r.state === "closed" && fix.confirmed === true) {
    return h("div", { class: "btns fbl-verdict", "data-key": "fbl-verdict:" + r.id },
      chip("good", "check-circle", "Done: confirmed working by " + (fix.confirmed_by || "a person")), reopen(r, repaint));
  }
  if (r.state === "fixed") {
    return h("div", { class: "btns fbl-verdict", "data-key": "fbl-verdict:" + r.id },
      button("It works, close it", { icon: "check-circle", kind: "small primary", key: "fbl-works:" + r.id, "data-control": "fbl_works",
        onclick: () => post(itemPath(r.id), { state: "confirm" }, () => r.id + " closed: it works, confirmed by you", repaint) }));
  }
  if (OPEN.includes(r.state)) {
    const why = h("input", { class: "inp fbl-why", maxlength: "600", placeholder: "why close it (duplicate, no longer relevant)",
      "aria-label": "Why " + r.id + " is closed without a fix", "data-key": "fbl-close-why:" + r.id });
    return h("div", { class: "btns fbl-verdict", "data-key": "fbl-verdict:" + r.id }, why,
      button("Close", { icon: "x", kind: "small quiet", key: "fbl-close:" + r.id, "data-control": "fbl_close", onclick: () => {
        if (!why.value.trim()) { say("Say why " + r.id + " is closed without a fix.", "warning"); why.focus(); return; }
        post(itemPath(r.id), { state: "close", note: why.value.trim() }, () => r.id + " closed, with your reason", repaint);
      } }));
  }
  return REOPENS.includes(r.state) ? h("div", { class: "btns fbl-verdict", "data-key": "fbl-verdict:" + r.id }, reopen(r, repaint)) : null;
}

function reopen(r, repaint) {
  const still = h("input", { class: "inp fbl-why", maxlength: "600", placeholder: "what still happens",
    "aria-label": "What still happens with " + r.id, "data-key": "fbl-reopen-why:" + r.id });
  return h("span", { class: "fbl-reopen" }, still,
    button("Reopen", { icon: "undo", kind: "small quiet", key: "fbl-reopen-closed:" + r.id, "data-control": "fbl_reopen_closed", onclick: () => {
      if (!still.value.trim()) { say("Say what still happens with " + r.id + ".", "warning"); still.focus(); return; }
      post(itemPath(r.id), { state: "reopen", note: still.value.trim() }, () => r.id + " is received again, with your note", repaint);
    } }));
}

/* Select an open item for the batch below the list. */
export function selectBox(r) {
  if (!OPEN.includes(r.state)) return null;
  return h("label", { class: "fbl-select small" },
    h("input", { type: "checkbox", value: r.id, "data-key": "fbl-select:" + r.id, "data-control": "fbl_select",
      "aria-label": "Select " + r.id + " to close it with others" }), " Select");
}

/* Close selected: the open items ticked above, closed without a fix in one signed batch, with one reason. */
export function batchBar(box, repaint) {
  const why = h("input", { class: "inp fbl-why", maxlength: "600", placeholder: "why close them (duplicates, no longer relevant)",
    "aria-label": "Why the selected items are closed", "data-key": "fbl-batch-why" });
  const go = button("Close selected…", { icon: "x", kind: "small", key: "fbl-batch", "data-control": "fbl_batch", onclick: () => {
    const ids = Array.from(box.querySelectorAll("[data-control=fbl_select]:checked")).map((c) => c.value);
    if (!ids.length) { say("Tick Select on the items to close first.", "warning"); return; }
    if (!why.value.trim()) { say("Say why they are closed: it is kept with each item.", "warning"); why.focus(); return; }
    post("/api/feedback/loop/batch", { ids: ids, state: "closed", note: why.value.trim() }, (out) => out.said || "Closed", repaint);
  } });
  return h("div", { class: "panel fbl-batch", "data-key": "fbl-batch-bar" },
    h("p", { class: "small muted" }, "Close several open items at once: tick Select on each, say why once, and sign once."),
    h("div", { class: "btns" }, why, go));
}
