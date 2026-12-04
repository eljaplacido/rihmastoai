/* Stores against their budgets (FR-DAT2-AC-4..6, kernel/store_budgets.py): on the Data and context page, every store
   of this home and every project's folder as a bar against its limit, worst first, each said platform-wide or this
   project only. No budget set is said as such, never as over. IT and operations set a budget in a dialog that names
   its scope (signed, recorded); anyone else reads who sets them. A row opens its store or the project's Context. */

import { S, h, fill, icon, chip, api, enc, card, button, say, needPerson, signed, openModal, closeModal, nav } from "./core.js";
import { datum, pick } from "./words.js";

const TONE = { over: ["critical", "x-circle", "over"], near: ["warning", "alert", "near"], ok: ["good", "check-circle", "within"],
  no_budget: ["neutral", "dashed", "no budget set"] };
const kb = (n) => (n >= 1 << 30 ? (n / (1 << 30)).toFixed(1) + " GB" : n >= 1 << 20 ? (n / (1 << 20)).toFixed(1) + " MB" : Math.max(1, Math.round(n / 1024)) + " KB");

function scopeWord(r) {
  if (!r.budget) return "no budget";
  return r.scope === "platform" ? "platform-wide" : "this project only";
}

function setDialog(d, row, redraw) {
  const choices = [["store", "This store (platform-wide)"], ["projects_each", "Every project's folder (platform-wide)"], ["project", "This project only"]];
  const first = row ? (row.kind === "store" ? "store" : "project") : "projects_each";
  const size = h("input", { type: "text", id: "sb-size", value: row && row.budget ? kb(row.budget) : "500 MB", "aria-label": "Budget size, for example 500 MB" });
  const allowed = choices.filter(([k]) => (row ? k !== (row.kind === "store" ? "project" : "store") : k === "projects_each"));
  const scope = h("select", { id: "sb-scope", "aria-label": "Where the budget applies" },
    allowed.map(([k, label]) => h("option", { value: k, selected: k === first ? true : null }, label)));
  const go = async () => {
    if (!needPerson()) return;
    try {
      const s = scope.value;
      const target = row && s === "store" ? { store: row.key } : row && s === "project" ? { project: row.key } : { store: "projects_each" };
      const body = Object.assign({ bytes: size.value.trim() }, target, signed());
      const out = await api("PUT", "/api/data/budgets", body);
      closeModal();
      say(out.said || "Budget set.", "good");
      redraw(out.budgets);
    } catch (e) { say("Not set: " + e.message, "warning"); }
  };
  openModal("Set a store budget", h("div", { class: "dv-budget-set" },
    h("p", { class: "small" }, row ? datum(row.said) : "A budget for every project's folder, platform-wide; one project's own budget wins over it."),
    h("label", { for: "sb-size" }, "Budget"), size,
    h("label", { for: "sb-scope" }, "Applies to"), scope,
    h("p", { class: "small muted" }, "Signed with your name and persona and recorded: platform-wide in this home's record, this project only in the project's."),
    h("div", { class: "cx-actions" },
      button("Set the budget", { icon: "check", kind: "primary", key: "sb-confirm", "data-control": "store_budget_set", onclick: go }),
      button("Cancel", { kind: "quiet", key: "sb-cancel", onclick: () => closeModal() }))), { icon: "server" });
}

function rowOf(d, r, redraw, may, onStore) {
  const [tone, ic, word] = TONE[r.state] || TONE.no_budget;
  const pct = r.budget ? Math.min(100, Math.round(r.bytes / r.budget * 100)) : 0;
  return h("li", null,
    h("button", { type: "button", class: "dv-row", "data-key": "sb-row:" + r.key, "aria-label": r.said + ". Open it",
      onclick: () => (r.kind === "store" && onStore ? onStore(r.key) : nav(r.href)) },
      h("span", { class: "dv-src-t" }, h("b", null, datum(r.label)), h("small", { class: "muted" }, r.kind === "store" ? "store" : "project folder")),
      h("span", { class: "dv-track", role: "img", "aria-label": r.budget ? pct + "% of its budget" : "no budget set" },
        r.budget ? h("span", { class: "dv-fill st-" + tone, style: { width: Math.max(0.8, pct) + "%" } }) : null),
      h("span", { class: "dv-src-s" }, h("span", { class: "small" }, kb(r.bytes) + (r.budget ? " of " + kb(r.budget) : "")),
        chip(tone, ic, word), h("small", { class: "muted" }, scopeWord(r)))),
    may ? button("Set", { icon: "edit", kind: "small", key: "sb-set:" + r.key, onclick: () => setDialog(d, r, redraw) }) : null);
}

/* The card on the Data and context page; mounts itself and redraws in place after a budget is set. */
export function budgetsCard(onStore) {
  const box = h("div", { "data-control": "store_budgets" }, h("p", { class: "muted small", "aria-busy": "true" }, "Reading the stores against their budgets…"));
  const openLink = (key, text) => h("a", { href: "#/data?store=" + enc(key || ""),
    onclick: onStore ? (e) => { e.preventDefault(); onStore(key); } : null }, text);
  const draw = (d) => {
    const may = (d.setters || []).includes(S.persona);
    const rows = d.rows.slice(0, 12);
    const can = (d.worst && Array.isArray(d.worst.cleanable) && d.worst.cleanable) || [];
    const canBytes = can.reduce((a, c) => a + (c.bytes || 0), 0);
    fill(box,
      h("p", { class: "small" }, datum(d.tells), " ", h("b", null, datum(d.do))),
      can.length ? h("p", { class: "small" }, icon("refresh"), " " + can.length + " clean-up candidate" + (can.length === 1 ? "" : "s") + " (" + kb(canBytes) + ") in " + datum(d.worst.label) + ". ", openLink(d.worst.key, "Open its store"))
        : d.worst && d.worst.kind === "store" ? h("p", { class: "small" }, icon("arrow-right"), " ", openLink(d.worst.key, "Open " + datum(d.worst.label))) : null,
      h("ul", { class: "plain dv-ledgers" }, rows.map((r) => rowOf(d, r, draw, may, onStore))),
      d.rows.length > rows.length ? h("p", { class: "muted small" }, (d.rows.length - rows.length) + " more within their budget or with none set.") : null,
      h("div", { class: "cx-actions" }, may
        ? button("Set a budget for every project", { icon: "edit", kind: "quiet", key: "sb-set-all", "data-control": "store_budget_set", onclick: () => setDialog(d, null, draw) })
        : h("span", { class: "small muted", "data-control": "store_budget_set" }, "Budgets are set by " + (d.setters || []).join(" or ") + ": switch to that " + pick("role", "persona") + " to set one.")));
  };
  api("GET", "/api/data/budgets").then(draw).catch((e) => box.replaceChildren(h("p", { class: "note critical small" }, e.message)));
  return card({ title: "Stores against their budgets", icon: "server", id: "data-budgets",
    info: "Each store of this home and each project's folder against its budget, worst first. A budget is platform-wide or for one project only; no budget set is never counted as over." }, box);
}
