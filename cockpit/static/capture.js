/* What Rihmasto captured of this project, area by area (FR-CAP1-AC-3, kernel/capture_checklist.py), on a project's
   Context view. Each area: captured, proposed, missing or not measured (never missing when nothing was looked at),
   what it says, the file it came from, the roles it matters most to (yours first), and one next step: read the
   repository, accept the proposed context items (both signed), or a link to the page that does it. This project;
   the areas and their rules are the platform's defaults. CSP-safe: classes only. */

import { h, fill, chip, button, api, enc, empty, card, say, act, signed, needPerson, S } from "./core.js";

const DIRECT = {
  align_scan: (pid) => ["POST", "/api/projects/" + enc(pid) + "/repo-alignment/scan", {}],
  decide_alignment: (pid, args) => ["POST", "/api/projects/" + enc(pid) + "/repo-alignment/decide", { items: args.items, verdict: args.verdict || "accept" }],
  ide_connect: (pid, args) => ["POST", "/api/projects/" + enc(pid) + "/ide/connect", { tool: args.tool || "claude" }],
};

function nextStep(pid, a, redraw) {
  const step = a.next;
  if (!step) return null;
  const direct = DIRECT[step.op];
  if (direct) {
    const icon = step.op === "align_scan" ? "refresh" : step.op === "ide_connect" ? "terminal" : "check";
    return button(step.label, { icon, kind: "small", key: "cap-next:" + a.id, control: "capture_next",
      aria: step.label + " (" + a.label + ")", onclick: (e) => {
        if (!needPerson()) return;
        act(e.currentTarget.closest(".cap-area"), async () => {
          const [method, path, body] = direct(pid, step.args || {});
          await api(method, path, Object.assign(body, signed()));
          say(a.label + ": done. The checklist reads it again.", "good");
          redraw();
        });
      } });
  }
  return step.route ? h("a", { href: step.route, class: "small cap-link", "data-control": step.control || "capture_next", "data-key": "cap-go:" + a.id }, step.label) : null;
}

function areaRow(pid, a, redraw) {
  const mine = a.roles.includes(S.persona);
  return h("li", { class: "cap-area cap-" + a.state + (mine ? " cap-mine" : ""), "data-key": "cap-area:" + a.id },
    h("div", { class: "cap-head" }, chip(a.tone === "nm" ? "neutral" : a.tone, a.icon, a.word), " ", h("b", null, a.label),
      mine ? h("span", { class: "muted small" }, " · yours") : null),
    h("p", { class: "small" }, a.said + (a.source ? " (" + a.source + ")" : "")),
    a.state === "missing" || a.state === "not_measured" ? h("p", { class: "muted small" }, "Would show: " + a.would + ".") : null,
    h("div", { class: "cap-act" }, nextStep(pid, a, redraw)));
}

export function captureCard(pid) {
  const body = h("div", { class: "cap-body", "data-control": "capture_checklist" }, h("p", { class: "muted small", role: "status" }, "Reading what was captured…"));
  const draw = () => api("GET", "/api/projects/" + enc(pid) + "/capture?persona=" + enc(S.persona || "")).then((d) => {
    fill(body, h("p", { class: "small" }, d.line),
      h("p", { class: "muted small" }, "Scope: " + d.scope + "."),
      h("ul", { class: "plain cap-areas", "aria-label": "Captured context, area by area" }, d.areas.map((a) => areaRow(pid, a, draw))));
  }).catch((e) => fill(body, empty("alert", e.message)));
  draw();
  return card({ title: "What was captured", icon: "file-check", id: "cx-capture",
    info: "Every area of this project's context: captured, proposed for a person to accept, missing, or not measured yet, with the next step." }, body);
}
