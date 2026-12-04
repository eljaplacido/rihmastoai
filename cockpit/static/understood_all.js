/* What Rihmasto understood, for your role, per project (FR-UND1, FR-ASK1-AC-41; kernel/understanding_chat.py summary,
   cockpit/understood_routes.py GET /api/understood?persona=). A read-only card on the Projects page: every live project
   in the lens of the person's role (a developer's next steps, security, compliance and privacy, or the goal and the
   business), its biggest gap and Open to close it; projects not understood yet come last and say so. Ask Rihma's
   "what have you captured?" with no project open answers the same lines.
   Export: understoodAll(), on screens.js's Projects page. Classes only (the CSP): readiness.css. */

import { S, h, fill, icon, chip, api, enc, AuthError } from "./core.js";
import { pick } from "./words.js";
import { ask } from "./nowshould.js";

function row(r) {
  return h("li", { class: "ua-row", "data-project": r.project },
    h("a", { href: "#/p/" + enc(r.project) + "/overview", "data-ud": "" }, r.title),
    r.understood ? null : chip("nm", "dashed", "not understood yet"),
    h("span", { class: "ua-gap small", "data-ud": "" }, r.gap),
    h("a", { class: "btn tiny", href: r.route, "data-key": "ua-open:" + r.project, "data-control": "understood_all" }, icon("arrow-right"), h("span", { class: "lbl" }, "Open")));
}

export function understoodAll() {
  const box = h("section", { class: "panel ua", "data-panel": "understood_all", "data-control": "understood_all", "aria-labelledby": "ua-h" },
    h("p", { class: "muted small" }, "Reading what Rihmasto understood of each project…"));
  api("GET", "/api/understood?persona=" + enc(S.persona || "")).then((d) => {
    if (!d.total) { box.hidden = true; return; }
    fill(box, h("h2", { class: "label-h", id: "ua-h" }, icon("eye"), " " + pick("What Rihmasto understood, ", "Understood, ") + d.lens_word),
      h("p", { class: "small muted" }, "Each project in your role's lens, its biggest gap first, with the place that closes it. Read it as another role on a project's Overview."),
      h("ul", { class: "ua-list" }, d.projects.map(row)),
      d.more ? h("p", { class: "small muted" }, "And " + d.more + " more: open a project to see it.") : null,
      h("p", { class: "small" }, ask("What have you captured of my projects?", "Ask Rihma", "ua-ask")));
  }).catch((e) => { if (!(e instanceof AuthError)) fill(box, h("p", { class: "nm-box small" }, icon("alert"), " Not read: " + e.message + ". Nothing here means none.")); });
  return box;
}
