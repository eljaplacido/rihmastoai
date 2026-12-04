/* A project's Integrations and data: one line above What the code connects to (FR-ITD1-AC-10; kernel/evidence_controls.py
   detected_summary over kernel/integration_detect.py compare, GET /api/projects/<pid>/integrations/summary): detected
   in the code, declared on the plan, how many are not declared and declared but not seen. When no file of the project
   could be read it says not measured with why, never 0. It unfolds to the rows (integration_detect.js detectedCard:
   evidence file:line, the proposed declaration, Declare and Not an integration). Ask Rihma answers "what does the
   code connect to that is not declared?" the same. Export: detectedLine(pid), on itdata.js's project view. */

import { h, fill, icon, chip, api, enc, button, AuthError } from "./core.js";
import { pick } from "./words.js";
import { openAssistant, send as askRihma } from "./assistant.js";

function unfold() {
  const target = document.getElementById("itd-detected-h");
  const el = target ? target.closest(".card") : null;
  if (!el) return;
  el.scrollIntoView({ block: "start" });
  const first = el.querySelector("button, a, input");
  if (first) first.focus();
}

export function detectedLine(pid) {
  const box = h("p", { class: "itd-line small", "data-control": "itdata_detected", "aria-live": "polite" }, h("span", { class: "muted" }, "Counting what the code connects to…"));
  api("GET", "/api/projects/" + enc(pid) + "/integrations/summary").then((d) => {
    if (!d.applies) { box.hidden = true; return; }
    if (!d.measured) {
      fill(box, chip("nm", "dashed", pick("not measured", "not measured")), h("span", { "data-key": "itd-summary" }, d.line + "."));
      return;
    }
    fill(box, chip(d.state === "ok" ? "good" : "warning", d.state === "ok" ? "check-circle" : "alert", d.state === "ok" ? "all declared" : "needs a look"),
      h("span", { "data-key": "itd-summary" }, d.line + "."),
      d.not_declared || d.not_seen ? button(pick("Show the rows", "Show"), { icon: "arrow-right", kind: "tiny quiet", key: "itd-unfold",
        "data-control": "itdata_detected", onclick: unfold }) : null,
      button("Ask Rihma", { icon: "sparkles", kind: "tiny quiet", key: "itd-line-ask", control: "assistant",
        onclick: () => { openAssistant(); askRihma("What does the code connect to that is not declared?"); } }));
  }).catch((e) => { if (!(e instanceof AuthError)) fill(box, icon("alert"), " Not read: " + e.message + ". Nothing here means none."); });
  return box;
}
