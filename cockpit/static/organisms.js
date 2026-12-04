/* Inspired by nature (FR-NAT1): each organism Rihmasto borrows a mechanism from, what the mechanism is, and where it
   lives in Rihmasto now, or the open item it waits on. English or Finnish (a switch on the card); each row is a Take
   me there to its view. From GET /api/organisms (kernel/organisms.py), reading only.

   organismsCard()   the card for Settings, next to About and help
*/
import { h, fill, icon, chip, api, card, button, link, S, AuthError } from "./core.js";

const TONE = { built: "good", partly: "warning", "not built yet": "neutral" };
const VIEW_ROUTE = { map: "map", ledger: "ledger", overview: "overview", console: "console", swarm: "swarm", track: "track" };
const TOP = { decide: "#/decide", incidents_all: "#/incidents", health_all: "#/health", runners: "#/runners" };

function hrefFor(view) {
  if (TOP[view]) return TOP[view];
  const pid = ((S.projects || []).find((p) => !p.factory) || {}).id;
  return pid && VIEW_ROUTE[view] ? link(pid, VIEW_ROUTE[view]) : "#/projects";
}

function row(r) {
  return h("li", { class: "org-row", "data-key": "org:" + r.key },
    h("div", { class: "org-h" }, h("b", { "data-ud": "" }, r.name), h("span", { class: "muted small" }, " (" + (r.name === r.en ? r.fi : r.en) + ") "),
      chip(TONE[r.status] || "neutral", r.status === "built" ? "check-circle" : "clock", r.status_said)),
    h("p", { class: "small", "data-ud": "" }, r.mechanism + "."),
    h("p", { class: "small muted", "data-ud": "" }, r.where + (r.open ? " Open: " + r.open + "." : "")),
    h("a", { class: "btn small quiet", href: hrefFor(r.view), "data-key": "org-go:" + r.key }, icon("arrow-right"), h("span", { class: "lbl" }, "Take me there")));
}

export function organismsCard() {
  const box = h("div", { "data-control": "organisms_card" }, h("p", { class: "muted small", role: "status" }, "Reading the organisms…"));
  let lang = "en";
  const draw = () => api("GET", "/api/organisms" + (lang === "fi" ? "?lang=fi" : "")).then((v) => {
    fill(box, h("p", { class: "small" }, v.line),
      h("ul", { class: "plain org-list" }, v.rows.map(row)),
      h("p", { class: "small muted" }, "The guide: ", h("code", null, v.guide)));
  }).catch((e) => { if (!(e instanceof AuthError)) fill(box, h("p", { class: "note warning" }, icon("alert"), h("span", null, "Not read: " + e.message))); });
  draw();
  const sw = button("Suomeksi", { kind: "small quiet", key: "org-lang", "data-control": "organisms_card", onclick: () => {
    lang = lang === "en" ? "fi" : "en";
    sw.querySelector(".lbl").textContent = lang === "en" ? "Suomeksi" : "In English";
    draw();
  } });
  return card({ title: "Inspired by nature", icon: "sparkles", id: "set-organisms", dataId: "organisms_card", tools: [sw],
    info: "Each organism Rihmasto's design borrows a mechanism from, and where it lives now. A mechanism not built yet says so and names its open item." }, box);
}
