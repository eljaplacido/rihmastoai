/* A project's Integrations and data: what its code connects to that its plan does not declare (FR-ITD1-AC-9;
   kernel/integration_detect.py, integration_detect_routes.py). Each item with its evidence (file:line), what it would be
   declared as, Declare (on the open plan; once the plan is compiled it is filed as a change) and Not an integration
   (with a reason, remembered). Declared but not seen in the code, matched ones and the project's own faces are said
   beside; what could not be measured says why, never 0 or "all declared". Ask Rihma answers the same ("what does the
   code connect to that is not declared?"). Export: detectedCard(pid), on a project's Integrations and data view
   (itdata.js). */

import { h, fill, icon, chip, api, say, button, enc, needPerson, signed, card, AuthError } from "./core.js";
import { pick, datum } from "./words.js";

function post(pid, item, verb, body, done) {
  if (!needPerson()) return;
  // the key is a plain id (setting:ORDERS_DB): its colon is sent as it is, as Ask Rihma's proposal sends it
  api("POST", "/api/projects/" + enc(pid) + "/integrations/detected/" + enc(item.key).replace(/%3A/gi, ":") + "/" + verb, Object.assign(body, signed()))
    .then((out) => {
      say(verb === "dismiss" ? item.what + " is noted as not an integration." : out.how === "change"
        ? "Filed as a change for the compiled plan (" + out.card + ")." : "Declared " + out.declared.name + " on the plan.", "good");
      done();
    }).catch((e) => { if (!(e instanceof AuthError)) say(e.message, "warning"); });
}

function row(pid, i, open, done) {
  const p = i.proposal;
  const name = p ? h("input", { value: p.name, maxlength: "31", "aria-label": "The integration's name", "data-key": "itd-name:" + i.key, class: "inp small" }) : null;
  const reason = h("input", { maxlength: "300", placeholder: pick("Why it is not one (needed to dismiss)", "Reason"), "aria-label": "Why it is not an integration", class: "inp small" });
  return h("li", { class: "itd-row", "data-key": "itd:" + i.key },
    h("p", null, h("b", null, datum(i.what)), " ", p ? chip("accent", "plug", p.kind + " via " + p.via) : chip("nm", "dashed", i.note || "not declarable yet")),
    h("p", { class: "small muted mono" }, i.evidence.join(", ")),
    p && p.credentials.length ? h("p", { class: "small" }, pick("Credentials by name: ", "Credentials: "), p.credentials.join(", "), pick(" (never their values)", "")) : null,
    h("div", { class: "btns" }, name,
      p ? button(open ? pick("Declare", "Declare") : pick("File as a change", "Change"), { icon: "check", kind: "small primary", key: "itd-declare:" + i.key,
        "data-control": "integrations_detected_declare", onclick: () => post(pid, i, "declare", { name: name.value.trim() }, done) }) : null,
      reason, button(pick("Not an integration", "Dismiss"), { icon: "x", kind: "small quiet", key: "itd-dismiss:" + i.key, "data-control": "integrations_detected_dismiss",
        onclick: () => (reason.value.trim() ? post(pid, i, "dismiss", { reason: reason.value.trim() }, done) : say("Say why it is not an integration.", "warning")) })));
}

function body(pid, d, paint) {
  const todo = d.detected_not_declared || [];
  // nothing read: not measured, said with why and the next step, never "everything is declared"
  if (d.measured === false) {
    return [h("p", { class: "nm-box small", "data-key": "itd-nm" }, icon("dashed"), " " + pick("Not measured: ", "Not measured: ") + (d.not_measured_why || []).join("; ") + ". ",
      h("a", { href: "#/p/" + enc(pid) + "/overview", "data-control": "parts" }, pick("Add its folder as a part", "Add a part")), ".")];
  }
  return [h("p", { class: "small" }, todo.length ? todo.length + pick(" thing(s) the code connects to are not declared on the plan.", " undeclared.")
    : pick("Everything the code shows it connects to is declared or dismissed.", "All declared."),
  d.plan_open ? "" : pick(" The plan is compiled: a declaration is filed as a change.", " Compiled: filed as a change.")),
  todo.length ? h("ol", { class: "plain itd-list" }, todo.map((i) => row(pid, i, d.plan_open, paint))) : null,
  (d.declared_not_seen || []).length ? h("p", { class: "small", "data-key": "itd-unseen" }, pick("Declared, not seen in the code: ", "Not seen: "),
    d.declared_not_seen.map((x) => x.name + " (" + x.kind + ")").join(", "), ".") : null,
  (d.matched || []).length ? h("p", { class: "small muted" }, pick("Matched: ", "Matched: "), d.matched.map((x) => x.declared).join(", "), ".") : null,
  (d.faces || []).length ? h("p", { class: "small muted" }, pick("Its own faces: ", "Faces: "), d.faces.map((x) => x.what).join("; "), ".") : null,
  (d.not_measured_why || []).map((w) => h("p", { class: "nm-box small" }, icon("dashed"), " " + pick("Not measured: ", "Not measured: ") + w))];
}

export function detectedCard(pid) {
  const holder = h("div", { "data-control": "integrations_detected_declare" }, h("p", { class: "muted small" }, pick("Reading what the code connects to…", "Reading…")));
  const paint = () => api("GET", "/api/projects/" + enc(pid) + "/integrations/detected").then((d) => fill(holder, body(pid, d, paint)))
    .catch((e) => { if (!(e instanceof AuthError)) fill(holder, h("p", { class: "nm-box" }, icon("alert"), " " + e.message + ". Nothing here means none.")); });
  paint();
  return card({ title: pick("What the code connects to", "Detected integrations"), icon: "plug", id: "itd-detected", dataId: "integrations_detected_declare",
    info: "Read from the project's own files: Compose images, the setting names of its example environment, drivers in its dependencies. Values are never read." }, holder);
}
