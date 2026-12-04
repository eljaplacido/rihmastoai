/* Needs attention first (FR-STA1-AC-15; kernel/attention.py, GET /api/attention): at the top of Projects, the
   projects ranked by real problems (a failing check, an open incident, a blocking decision, a failing area, a sync
   alert, an old scan), each with up to three reasons and its first next step; the projects with nothing wrong are
   counted, not listed. "Scan the stale ones" (and a stale row's own Scan it) opens the signed confirmation of the
   status.scan fix (POST /api/fixes/apply, one batch on Jobs), as Ask Rihma proposes it. Not measured is never
   called failing. Ask Rihma answers "which project needs me most?" from the same read. */

import { S, h, icon, api, button, chip, enc, fill, plural, AuthError } from "./core.js";
import { pick } from "./words.js";
import { openAssistant, send as askRihma } from "./assistant.js";
import { confirmFix } from "./fixes.js";

const SHOWN = 5;
const TONE = { failure: "critical", incident: "critical", blocking: "warning", area: "warning", sync: "warning", scan: "neutral" };

// The scan batch as the fix hub's own confirmation: signed once, each project on its own (kernel/status_area.py).
function scanFix(pids, repaint) {
  confirmFix({ id: "status.scan", title: pids.length > 1 ? pick("Scan the out-of-date projects", "Scan the stale projects") : "Scan it again", op: "scan_project",
    impact: "Reads each project's folder again so its picture is current; nothing is written into the folder." }, pids, repaint);
}

function row(r, repaint) {
  return h("li", { class: "att-row st-" + (TONE[r.worst] || "neutral"), "data-project": r.project },
    h("a", { class: "att-t", href: r.href }, r.title),
    h("ul", { class: "plain att-why small" }, r.reasons.map((x) => h("li", { "data-ud": "" }, x)),
      r.more ? h("li", { class: "muted" }, "+" + r.more + " more") : null),
    h("div", { class: "btns" },
      h("a", { class: "btn tiny primary", href: r.next.route, "data-key": "att-next:" + r.project }, icon("arrow-right"),
        h("span", { class: "lbl" }, "Next: " + r.next.label.slice(0, 80))),
      r.fix === "status.scan" ? button("Scan it", { icon: "refresh", kind: "tiny", key: "att-scan:" + r.project, control: "fixes_apply",
        onclick: () => scanFix([r.project], repaint) }) : null));
}

export function attentionStrip() {
  const box = h("section", { class: "card att", "data-control": "project_attention", "aria-labelledby": "att-h" }, h("p", { class: "muted" }, "Reading what needs attention…"));
  const paint = () => api("GET", "/api/attention?persona=" + enc(S.persona || "")).then((d) => {
    const head = h("header", { class: "card-head" }, h("h3", { class: "card-t", id: "att-h" }, icon("alert"), " Needs attention first"),
      h("span", { class: "card-tools" }, d.fine ? chip("good", "check-circle", plural(d.fine, "project") + " look fine") : null,
        d.stale.length ? button(pick("Scan the out-of-date ones", "Scan the stale ones"), { icon: "refresh", kind: "small", key: "att-scan", control: "fixes_apply", onclick: () => scanFix(d.stale, paint) }) : null,
        button("Ask Rihma", { icon: "sparkles", kind: "small", key: "att-ask", onclick: () => { openAssistant(); askRihma("Which project needs me most?"); } })));
    if (!d.rows.length) { fill(box, head, h("p", { class: "small" }, icon("check-circle"), " " + d.line)); return; }
    fill(box, head, h("p", { class: "small", "data-ud": "" }, d.line), h("ol", { class: "plain att-list" }, d.rows.slice(0, SHOWN).map((r) => row(r, paint))));
  }).catch((e) => { if (!(e instanceof AuthError)) fill(box, h("p", { class: "nm-box" }, icon("alert"), " What needs attention could not be read: " + e.message + ".")); });
  paint();
  return box;
}
