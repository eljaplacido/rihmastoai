/* What kind of problem a project is, Cynefin as advice only (FR-CYN1; kernel/cynefin.py, cockpit/cynefin_routes.py).
   A small line on a project's Overview: the rule's proposal (clear, complicated, complex, chaotic or disorder) with
   its reasons and the posture that fits it, the last person's confirmation, and the shadow measure (how often people
   kept the proposal; not measured until enough confirmations). A person may keep or change it, signed and recorded;
   no card asks for it, and nothing routes, gates or blocks on it. Ask Rihma answers "what kind of problem is this?"
   the same and offers the same confirmation. Export: cynefinLine(pid). Classes only (the CSP): readiness.css. */

import { S, h, fill, icon, chip, api, enc, button, say, signed, needPerson, act, AuthError } from "./core.js";
import { pick } from "./words.js";
import { openAssistant, send as askRihma } from "./assistant.js";

const TONE = { clear: "good", complicated: "accent", complex: "warning", chaotic: "critical", disorder: "nm" };

function confirmForm(pid, d, paint) {
  const pickEl = h("select", { class: "inp small", "data-key": "cyn-domain", "aria-label": "What kind of problem it is" },
    d.domains.map((x) => h("option", { value: x, selected: x === d.proposed.domain || null }, x)));
  const note = h("input", { class: "inp small", maxlength: "300", "data-key": "cyn-note", placeholder: pick("Note (optional)", "Note"),
    "aria-label": "A note with the confirmation" });
  const go = (btn) => {
    if (!needPerson()) return;
    act(btn.parentElement, async () => {
      const got = await api("POST", "/api/projects/" + enc(pid) + "/cynefin/confirm", Object.assign({ domain: pickEl.value, note: note.value.trim() }, signed()));
      say(got.confirmed.agreed ? "Kept as " + got.confirmed.chosen + "." : "Recorded as " + got.confirmed.chosen + ", not the rule's " + got.confirmed.proposed + ".", "good");
      paint();
    });
  };
  return h("div", { class: "cyn-form" }, pickEl, note,
    button(pick("Confirm", "Confirm"), { icon: "check", kind: "small", key: "cyn-confirm", "data-control": "cynefin_confirm", onclick: (e) => go(e.currentTarget) }));
}

function body(pid, d, paint) {
  const p = d.proposed;
  const c = d.confirmed;
  const a = d.agreement;
  return [h("p", { class: "cyn-line" }, h("span", { class: "small muted" }, pick("What kind of problem (advice only): ", "Cynefin: ")),
    chip(TONE[p.domain] || "neutral", "diamond", p.domain), h("span", { class: "small", "data-ud": "" }, p.reasons.join("; ") + "."),
    h("span", { class: "small cyn-posture" }, pick("Approach: ", "Posture: ") + p.posture + ".")),
  h("p", { class: "small muted", "data-key": "cyn-last" }, c ? "Last confirmed by " + c.person + " (" + String(c.persona).replace(/_/g, " ") + ") as " + c.chosen
    + (c.agreed ? ", as the rule proposed." : ", where the rule proposed " + c.proposed + ".") : "No person has confirmed it yet; no card asks for it.",
  " Shadow measure: " + (a.measured ? a.why : "not measured (" + a.why + ")") + ". " + pick(String(d.note || "").replace(/\bgates\b/g, "stops"), d.note) + "."),
  (d.confirmers || []).includes(S.persona) ? confirmForm(pid, d, paint) : null,
  h("p", { class: "small" }, button("Ask Rihma what kind of problem this is", { icon: "sparkles", kind: "tiny quiet", key: "cyn-ask", control: "assistant",
    onclick: () => { openAssistant(); askRihma("What kind of problem is this?"); } }))];
}

export function cynefinLine(pid) {
  const box = h("section", { class: "panel cyn", "data-panel": "cynefin", "data-control": "cynefin_card", "aria-label": "What kind of problem" },
    h("p", { class: "muted small" }, "Reading what kind of problem this is…"));
  const paint = () => api("GET", "/api/projects/" + enc(pid) + "/cynefin").then((d) => {
    if (!d.applies) { box.hidden = true; return; }
    fill(box, ...body(pid, d, paint));
  }).catch((e) => { if (!(e instanceof AuthError)) fill(box, h("p", { class: "nm-box small" }, icon("alert"), " Not read: " + e.message + ".")); });
  paint();
  return box;
}
