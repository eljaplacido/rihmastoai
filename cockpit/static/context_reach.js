/* What each agent knows (FR-CTX2-AC-1, docs/guides/context-and-data.md): kinds of the project's knowledge (rows)
   by Rihma's agents (columns, each with its budget meter), from GET /api/projects/<pid>/context/reach.

   Each cell is a small button with its state's icon and an aria-label that says it in words (never colour alone):
   given, given but cut, held but not given (a gap), not in the records, not needed, on request through the MCP
   tools, or not built yet. A cell opens the drill drawer: for given or cut, the part that carries it (its name,
   source file, characters and tokens; never its content); for held, where it is held, why it is not given, and
   Ask Rihma how to give it. A row header says how many of the kind the records hold and where, and its gaps.
   ?reach=<kind> scrolls to that row and highlights it. Under 600 pixels the grid becomes a list of kinds.
   Classes only (the CSP): context.css. */

import { S, h, fill, icon, chip, api, enc, card, num } from "./core.js";
import { openDrawer } from "./tracedrawer.js";
import { lede } from "./data_view.js";
import { datum } from "./words.js";

export const STATE = {
  given: { icon: "check-circle", word: "given" }, cut: { icon: "filter", word: "given, cut to fit" },
  held: { icon: "alert", word: "held but not given" }, none: { icon: "dashed", word: "not in the records" },
  na: { icon: null, word: "not needed" }, tool: { icon: "plug", word: "on request (MCP)" },
  unbuilt: { icon: "clock", word: "not built yet" },
};
const SHORT = { intake: "Intake", spec: "Spec", holdout_author: "Holdout", builder: "Builder", verifier: "Verifier",
  assistant: "Ask Rihma", goal: "Goal help", channel: "Channel", handoff: "Hand-off", mcp: "MCP" };

function stateIcon(state) {
  const s = STATE[state] || STATE.na;
  return s.icon ? icon(s.icon) : h("span", { class: "kr-dot", "aria-hidden": "true" });
}

async function askHow(q) {
  const a = await import("./assistant.js");
  a.openAssistant();
  a.send(q);
}

function openCell(pid, kind, pack, c) {
  const s = STATE[c.state] || STATE.na;
  const facts = [];
  if (c.part) facts.push(["Part", c.part], ["Source", c.source], ["Size", num(c.chars) + " characters, ~" + num(c.tokens) + " tokens"]);
  if (c.held_in) facts.push(["Held in", c.held_in]);
  facts.push(["Held", num(kind.held.count) + " in " + kind.held.path]);
  const actions = [];
  if (c.state === "held") {
    actions.push({ label: "Ask Rihma how to give it", icon: "bot", key: "kr-ask:" + kind.kind + ":" + pack.id,
      onclick: (e, dr) => { dr.close(); askHow("How do I give " + kind.label.toLowerCase() + " to the " + pack.label + "?"); } });
  }
  actions.push({ label: "Open the " + pack.label + " pack", icon: "eye", key: "kr-pack:" + pack.id,
    onclick: (e, dr) => { dr.close(); const b = document.querySelector('[data-key="cx-open:' + pack.id + '"]'); if (b) b.click(); } });
  openDrawer({ title: kind.label + " · " + pack.label, icon: "bot",
    state: { tone: c.state === "held" ? "warning" : c.state === "given" ? "good" : c.state === "unbuilt" || c.state === "none" ? "nm" : "neutral",
      icon: s.icon, text: s.word },
    what: c.why,
    source: c.source ? { path: c.source, label: "Where it comes from" } : c.held_in ? { path: "projects/" + pid + "/" + c.held_in, label: "Where it is held" } : null,
    body: () => h("dl", { class: "kv" }, facts.map(([k, v]) => h("div", null, h("dt", null, k), h("dd", null, datum(String(v)))))),
    actions });
}

function cellBtn(pid, kind, pack, c) {
  const s = STATE[c.state] || STATE.na;
  return h("button", { type: "button", class: "kr-cell s-" + c.state, "data-control": "context_reach", "data-kind": kind.kind,
    "data-pack": pack.id, "data-state": c.state, "data-key": "kr:" + kind.kind + ":" + pack.id, role: "gridcell",
    "aria-label": kind.label + " · " + pack.label + ": " + s.word + ". " + c.why, title: s.word + ": " + c.why,
    onclick: () => openCell(pid, kind, pack, c) }, stateIcon(c.state));
}

function meter(p) {
  if (p.unavailable) return h("small", { class: "muted kr-nb" }, "not built");
  const w = p.budget ? Math.min(100, Math.round(p.tokens / p.budget * 100)) : 0;
  return h("span", { class: "cx-bar kr-meter" + (p.over_budget ? " over" : ""), role: "img",
    "aria-label": num(p.tokens) + " of " + num(p.budget) + " tokens" }, h("span", { class: "cx-fill", style: { width: w + "%" } }));
}

function kindHead(k) {
  return h("div", { class: "kr-k", role: "rowheader" }, h("b", null, k.label),
    h("small", { class: "muted" }, k.held.count ? num(k.held.count) + " · " + k.held.path : "none held"),
    k.gaps ? chip("warning", "alert", k.gaps + (k.gaps === 1 ? " gap" : " gaps")) : null);
}

function grid(pid, d) {
  const cols = "minmax(11rem, 14rem) repeat(" + d.packs.length + ", 4.5rem)";
  const head = h("div", { class: "kr-row kr-head", role: "row", style: { gridTemplateColumns: cols } },
    h("span", { class: "kr-corner", role: "columnheader" }, "Kind of knowledge"),
    d.packs.map((p) => h("span", { class: "kr-p", role: "columnheader", title: p.label + (p.unavailable ? ": " + p.unavailable : "") },
      h("span", { class: "kr-pl" }, SHORT[p.id] || p.label), meter(p))));
  const rows = d.kinds.map((k) => h("div", { class: "kr-row", role: "row", "data-reach": k.kind, style: { gridTemplateColumns: cols } },
    kindHead(k), d.packs.map((p) => cellBtn(pid, k, p, d.cells[k.kind][p.id]))));
  return h("div", { class: "kr-wrap" }, h("div", { class: "kr-grid", role: "grid", "aria-label": "What each agent knows" }, head, rows));
}

function list(pid, d) {
  const by = (k, states) => d.packs.filter((p) => states.includes(d.cells[k.kind][p.id].state));
  return h("ul", { class: "plain kr-list", "aria-label": "What each agent knows, by kind" }, d.kinds.map((k) => {
    const given = by(k, ["given", "cut"]);
    const held = by(k, ["held"]);
    return h("li", { class: "kr-li", "data-reach": k.kind }, kindHead(k),
      h("p", { class: "small" }, given.length ? "Given to " + given.map((p) => SHORT[p.id] || p.label).join(", ") + "." : "Given to no agent."),
      held.length ? h("p", { class: "small" }, "Held, not given to: ", held.map((p) => h("button", { type: "button", class: "dv-link",
        "data-control": "context_reach", "aria-label": k.label + " · " + p.label + ": held but not given",
        onclick: () => openCell(pid, k, p, d.cells[k.kind][p.id]) }, SHORT[p.id] || p.label)).reduce((a, b) => a.length ? [...a, ", ", b] : [b], [])) : null);
  }));
}

function legendOf() {
  return h("ul", { class: "plain kr-legend", "aria-label": "What each mark means" }, Object.entries(STATE).map(([k, s]) =>
    h("li", { class: "kr-lg s-" + k }, h("span", { class: "kr-cell s-" + k, "aria-hidden": "true" }, stateIcon(k)), " " + s.word)));
}

function highlight(box, kind) {
  if (!kind) return;
  const rows = box.querySelectorAll('[data-reach="' + CSS.escape(kind) + '"]');
  rows.forEach((r) => r.classList.add("kr-hl"));
  const shown = Array.from(rows).find((r) => r.getClientRects().length);
  if (shown) shown.scrollIntoView({ block: "center" });
}

export function reachCard(pid, focus) {
  const box = h("div", { "data-control": "context_reach", "aria-live": "polite" },
    h("p", { class: "muted small", role: "status" }, "Reading which kinds of knowledge reach which agent…"));
  api("GET", "/api/projects/" + enc(pid) + "/context/reach?persona=" + enc(S.persona || "")).then((d) => {
    fill(box, lede(d.explain), d.refreshing ? h("p", { class: "muted small", role: "status" }, "As measured; measuring again now.") : null,
      grid(pid, d), list(pid, d), legendOf());
    highlight(box, focus);
  }).catch((e) => fill(box, h("p", { class: "note critical" }, e.message)));
  return card({ title: "What each agent knows", icon: "bot", id: "cx-reach",
    info: "Each kind of this project's knowledge against each Rihma agent: whether the agent is given it, given it cut, or not given what the records hold. Names, sizes and paths only." }, box);
}
