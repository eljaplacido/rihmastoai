/* A project's own requirements against its contract (FR-SRC1-AC-10..12, kernel/own_vs_contract.py), at the top of
   the Alignment view. The funnel (stated, in the contract, naming a test, the test ran, passed) as a bar, each
   segment with its glyph and word, not colour alone; the requirements not in the contract with their source
   path:line and why; and "Import them (N)", signed, which accepts them with their criteria through the alignment
   (POST .../own-requirements/import). A requirement a person rejected stays rejected. Not measured (no requirements
   source of its own mapped) says so, never 0. This project. CSP-safe: classes only. */

import { h, fill, chip, button, api, enc, card, say, act, signed, needPerson } from "./core.js";
import { pick } from "./words.js";
import { meter } from "./charts.js";

const GLYPH = { stated: "file-check", in_contract: "check-circle", has_test: "flask", ran: "play", passed: "check" };
const STATE = { proposed: ["info", "dashed", "proposed"], not_proposed: ["neutral", "clock", "not proposed yet"],
  rejected: ["neutral", "x-circle", "rejected by a person"] };

function funnel(d) {
  const top = Math.max(1, d.funnel.stated);
  return h("ol", { class: "plain or-funnel", "aria-label": "Its own requirements, stage by stage" },
    d.stages.map(([id, word]) => {
      const n = d.funnel[id];
      return h("li", { class: "or-stage or-" + id, "data-key": "or-stage:" + id },
        chip("neutral", GLYPH[id], n + " " + word), " ", meter(n, top));
    }));
}

function notIn(rows) {
  if (!rows.length) return h("p", { class: "small" }, chip("good", "check-circle", "all in"), " Every one of its own requirements is in the contract.");
  return h("div", { class: "tbl or-table" }, h("table", { class: "small" },
    h("thead", null, h("tr", null, h("th", null, "Requirement"), h("th", null, "Where"), h("th", null, "State"), h("th", null, "Why"))),
    h("tbody", null, rows.slice(0, 40).map((r) => {
      const [tone, ic, word] = STATE[r.state] || STATE.not_proposed;
      return h("tr", { "data-key": "or-row:" + r.ref }, h("td", null, h("b", null, r.ref || "?"), " " + r.title),
        h("td", { class: "mono" }, r.path + ":" + (r.line || 1)), h("td", null, chip(tone, ic, word)), h("td", { class: "muted" }, r.why));
    }))));
}

export function ownReqsCard(pid, after) {
  const body = h("div", { class: "or-body", "data-control": "own_reqs" }, h("p", { class: "muted small", role: "status" }, "Comparing its own requirements with the contract…"));
  const draw = () => api("GET", "/api/projects/" + enc(pid) + "/own-requirements").then((d) => {
    if (!d.measured) { fill(body, h("p", { class: "small" }, chip("nm", "dashed", "not measured"), " " + d.why + ".")); return; }
    const imp = d.importable ? button("Import them (" + d.importable + ")", { icon: "download", key: "or-import", control: "own_reqs_import",
      aria: "Accept " + d.importable + " of its own requirements into the contract, signed", onclick: (e) => {
        if (!needPerson()) return;
        act(e.currentTarget.closest(".or-body"), async () => {
          const out = await api("POST", "/api/projects/" + enc(pid) + "/own-requirements/import", signed());
          say(out.said, "good");
          draw();
          if (after) after(out);
        });
      } }) : null;
    fill(body, h("p", { class: "small" }, d.line), funnel(d), notIn(d.not_in), imp,
      d.contract_only.length ? h("p", { class: "muted small" }, d.contract_only.length + " in the contract from Rihmasto alone: "
        + d.contract_only.slice(0, 6).map((r) => r.id).join(", ") + (d.contract_only.length > 6 ? "…" : "") + ".") : null);
  }).catch((e) => fill(body, h("p", { class: "muted small" }, e.message)));
  draw();
  return card({ title: pick("Its own requirements vs the agreed plan", "Its own requirements vs the contract"), icon: "file-check", id: "al-own-reqs",
    info: "The requirements its own source states, which are in the contract, which have a test that ran and passed, and those still outside it." }, body);
}
