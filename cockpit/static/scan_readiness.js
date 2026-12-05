/* Project readiness strip (now vs should, platform vs project scope, hatched not-measured cells) and the
   one-signature "Accept N proposals" sheet for detected native sources (FR-STA1-AC-24, AC-25;
   kernel/project_readiness.py, kernel/scan_proposals.py). Classes only (board_talk.css), no inline styles. */

import { h, icon, chip, api, enc, button, say, signed, needPerson, plural } from "./core.js";
import { pick } from "./words.js";
import { openAssistant, send as askRihma } from "./assistant.js";

const STATE_TONE = { ok: "good", look: "warning", failing: "critical", not_measured: "nm" };
const STATE_WORD = { ok: "ok", look: "look at it", failing: "failing", not_measured: "not measured" };
const plainCi = (s) => pick(String(s || "")
  .replace(/\bCI is optional\b/g, "Automatic checks are optional")
  .replace(/\bthe repository's root\b/g, "the code's root")
  .replace(/\bCI\b/g, "Automatic checks"), String(s || ""));

function runFix(area) {
  const fix = area.fix;
  if (!fix) return;
  if (fix.op === "scan_project") {
    const btn = document.querySelector('[data-key="ps:scan"]');
    if (btn) { btn.click(); return; }
  }
  if (fix.op === "map_source") {
    const sheet = document.querySelector('[data-key="ps-scan-accept"]');
    if (sheet) { sheet.scrollIntoView({ behavior: "smooth", block: "center" }); return; }
  }
  openAssistant();
  askRihma("What should be fixed first for " + area.label.toLowerCase() + " on this project?");
}

export function readinessBlock(pid, readiness) {
  if (!readiness || !readiness.areas || !readiness.areas.length) return null;
  return h("div", { class: "ps-sec", "data-id": "project_readiness" },
    h("h4", { class: "ps-h" }, "Readiness: now against what it should have",
      chip("neutral", null, readiness.maturity || "demo")),
    h("ul", { class: "rd-list" }, readiness.areas.map((a) => {
      const st = (a.now || {}).state || "not_measured";
      const nm = st === "not_measured";
      const should = a.should || {};
      const nowCell = nm
        ? h("div", { class: "rd-now rd-nm", "data-state": st }, chip("nm", "dashed", "not measured"),
          h("span", null, (a.now || {}).line || "not measured"))
        : h("div", { class: "rd-now", "data-state": st }, chip(STATE_TONE[st] || "neutral", st === "ok" ? "check-circle" : "alert", STATE_WORD[st] || st),
          h("span", null, (a.now || {}).line || ""));
      return h("li", { class: "rd-row", "data-area": a.id },
        h("span", { class: "rd-area" }, plainCi(a.label)),
        nowCell,
        h("div", { class: "rd-should" },
          h("span", null, plainCi(should.line || "")),
          chip(should.scope === "project" ? "accent" : "neutral", null, should.said || (should.scope === "project" ? "this project" : "platform default"))),
        a.fix ? button(a.fix.label || "Fix", {
          icon: "arrow-right", kind: "small", key: "ps-ready-fix:" + a.id, control: "readiness_fix",
          onclick: () => runFix(a),
        }) : h("span", { class: "muted small" }, "—"));
    })));
}

export function proposalsBlock(pid, proposals, again) {
  if (!proposals || !proposals.length) return null;
  const boxes = new Map();
  const rows = proposals.map((p) => {
    const cb = h("input", { type: "checkbox", checked: true, "data-key": "ps-prop:" + p.key, "aria-label": "Accept " + (p.label || p.kind || p.key) });
    boxes.set(p.key, cb);
    return h("li", { class: "sp-item" },
      h("label", null, cb, " ", h("b", null, p.kind || p.label || p.key),
        p.glob ? [" ", h("code", null, p.glob)] : null,
        p.why ? h("span", { class: "muted" }, " · " + plainCi(p.why)) : null));
  });
  const submit = button("Accept " + plural(proposals.length, "proposal"), {
    icon: "check-circle", kind: "primary small", key: "ps-scan-accept-go", control: "scan_accept",
    onclick: async () => {
      if (!needPerson()) return;
      const keys = [...boxes.entries()].filter(([, cb]) => cb.checked).map(([k]) => k);
      if (!keys.length) { say("Tick at least one proposal to accept.", "warning"); return; }
      submit.disabled = true;
      try {
        const out = await api("POST", "/api/projects/" + enc(pid) + "/scan/accept", Object.assign({ keys }, signed()));
        say(out.said || ("Accepted " + keys.length + " proposal(s)."), "good");
        if (again) again();
      } catch (err) {
        submit.disabled = false;
        say("Not accepted: " + err.message, "warning");
      }
    },
  });
  return h("section", { class: "ps-sec sp-sheet", "data-id": "scan_proposals_sources", "data-key": "ps-scan-accept", "data-control": "scan_accept" },
    h("h4", { class: "ps-h" }, icon("search"), " Accept " + plural(proposals.length, "proposal")),
    h("p", { class: "small muted" }, "Rihmasto found sources this project keeps itself. Accept them with one signature and they are read now and on every scan."),
    h("ul", { class: "sp-items" }, rows),
    h("div", { class: "btns" }, submit));
}
