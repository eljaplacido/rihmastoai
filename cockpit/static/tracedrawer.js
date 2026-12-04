/* The drill drawer (F5, the chart and drawer kit): one thing in depth, at the side of whichever view it was opened
   from. A mark on a timeline, a cell of a grid, a node of a flow, a row of a list: each opens the same drawer, with
   the same parts in the same order, so a person learns it once.

     openDrawer(o)       opens (or refills) the drawer; returns {close(), update(more)}
     ledgerSteps(recs)   ledger records as served (custody.ledger_record: seq, kind, at, payload) as trail steps
     closeDrawer()

   o: {title, sub, icon, state: {tone, icon, text}, what, source: {path, line, href, label},
       steps: [{icon, text, at, href, tone, id, current}], stepsTitle, body, record, recordId, recordOpen,
       actions: [{label, icon, kind, key, control, onclick, href}], load: async () => more of o}

   Top to bottom: the head (icon, title, its state chip, Close); one sentence of what this is; where it lives (the
   source file and line, as a link); the trail (each step an icon, a sentence, its time and a link to its ledger
   record, card or commit; a step's tone is its status meaning from status.css); any extra body; the record itself
   (custody-safe, folded unless asked); and the actions. With load, the drawer opens at once saying it is reading,
   and fills in when the records come.

   A modal dialog: the focus moves to Close, stays inside while it is open, and goes back to what opened it; Escape
   or a click on the backdrop closes it. At the side on a wide screen, a sheet from the bottom on a phone. Classes
   only (the CSP): status.css and vizkit.css. */

import { h, icon, fill, chip, button } from "./core.js";
import { liftToasts, dropToasts } from "./expandkeep.js";
import { localDateTime } from "./words.js";

let dlg = null;
let opener = null;
let current = null;

function drawerEl() {
  if (dlg && dlg.isConnected) return dlg;
  dlg = h("dialog", { id: "td-drawer", class: "td-drawer", "aria-labelledby": "td-h" });
  dlg.addEventListener("close", () => {
    dropToasts();
    current = null;
    fill(dlg);
    const back = opener;
    opener = null;
    if (back && back.isConnected && typeof back.focus === "function") back.focus();
  });
  dlg.addEventListener("click", (e) => { if (e.target === dlg) dlg.close(); });
  document.body.append(dlg);
  return dlg;
}

function section(title, iconName, ...kids) {
  return h("section", { class: "td-sec" }, h("h3", { class: "td-sec-h" }, iconName ? icon(iconName) : null, h("span", null, title)), ...kids);
}

function sourceEl(src) {
  if (!src || !src.path) return null;
  const where = src.path + (src.line ? ":" + src.line : "");
  return section(src.label || "Where it is", "code", h("p", { class: "td-src" },
    src.href ? h("a", { href: src.href, class: "mono" }, where) : h("code", null, where)));
}

function stepEl(s) {
  const text = s.href ? h("a", { href: s.href }, s.text) : h("span", null, s.text);
  return h("li", { class: "td-step st-" + (s.tone || "neutral") + (s.current ? " is-current" : ""), "data-step": s.id || null,
    "aria-current": s.current ? "step" : null },
    h("span", { class: "td-dot", "aria-hidden": "true" }, icon(s.icon || "diamond")),
    h("div", { class: "td-step-b" }, h("p", null, text),
      s.at || s.id ? h("small", { class: "muted" }, [s.at ? localDateTime(s.at) : null, s.id].filter(Boolean).join(" · ")) : null));
}

function stepsEl(steps, title) {
  if (!steps || !steps.length) return null;
  return section(title || "What happened", "timeline", h("ol", { class: "td-steps" }, steps.map(stepEl)));
}

function recordEl(o) {
  if (!o.record) return null;
  return h("details", { class: "td-rec", open: o.recordOpen || null },
    h("summary", null, "The record" + (o.recordId ? " " + o.recordId : "")),
    h("pre", { class: "mono" }, JSON.stringify(o.record, null, 2)));
}

function actionsEl(actions) {
  if (!actions || !actions.length) return null;
  return h("div", { class: "btns td-acts" }, actions.map((a, i) => (a.href
    ? h("a", { class: "btn" + (a.kind ? " " + a.kind : ""), href: a.href, "data-key": "td:" + (a.key || i), "data-control": a.control || null },
      a.icon ? icon(a.icon) : null, h("span", { class: "lbl" }, a.label))
    : button(a.label, { icon: a.icon, kind: a.kind, key: "td:" + (a.key || i), control: a.control,
      onclick: (e) => a.onclick && a.onclick(e, handle) }))));
}

function draw(d, o) {
  const lifted = d.open;
  if (lifted) dropToasts();
  const close = button("Close", { icon: "x", kind: "small quiet", cls: "td-close", key: "td:close", aria: "Close " + (o.title || "details"),
    onclick: () => d.close() });
  fill(d, h("div", { class: "td-in" },
    h("header", { class: "td-head" }, o.icon ? h("span", { class: "card-ic" }, icon(o.icon)) : null,
      h("div", { class: "td-titles" }, h("h2", { id: "td-h" }, o.title || "Details"), o.sub ? h("p", { class: "muted small" }, o.sub) : null),
      o.state ? chip(o.state.tone, o.state.icon, o.state.text) : null, close),
    o.what ? h("p", { class: "td-what" }, o.what) : null,
    o.loading ? h("p", { class: "muted", "aria-live": "polite" }, "Reading the records…") : null,
    o.error ? h("p", { class: "td-err", role: "alert" }, icon("alert"), h("span", null, o.error)) : null,
    sourceEl(o.source), stepsEl(o.steps, o.stepsTitle),
    typeof o.body === "function" ? o.body() : (o.body || null),
    recordEl(o), actionsEl(o.actions)));
  if (lifted) liftToasts(d);
  return close;
}

const handle = {
  close: () => closeDrawer(),
  update: (more) => {
    if (!current || !dlg || !dlg.open) return;
    Object.assign(current, more || {});
    const had = dlg.contains(document.activeElement);
    const close = draw(dlg, current);
    if (had && !dlg.contains(document.activeElement)) close.focus();
  },
};

export function closeDrawer() { if (dlg && dlg.open) dlg.close(); }

export function openDrawer(opts) {
  const o = Object.assign({}, opts || {});
  const d = drawerEl();
  if (!d.open) {
    const was = document.activeElement;
    opener = was && was !== document.body ? was : null;
  }
  current = o;
  if (o.load) o.loading = true;
  const close = draw(d, o);
  if (!d.open) d.showModal();
  liftToasts(d);
  close.focus();
  if (o.load) {
    Promise.resolve().then(() => o.load()).then((more) => {
      if (current === o) handle.update(Object.assign({}, more || {}, { loading: false }));
    }).catch((err) => { if (current === o) handle.update({ loading: false, error: "Could not read it: " + (err && err.message ? err.message : err) }); });
  }
  return handle;
}

/* Ledger records as trail steps, oldest first: what happened (its kind in words), when, and a link to it. */
export function ledgerSteps(records, opts) {
  const o = opts || {};
  return (records || []).filter(Boolean).slice().sort((a, b) => (a.seq || 0) - (b.seq || 0)).map((r) => ({
    icon: o.icon ? o.icon(r) : "layers",
    text: o.text ? o.text(r) : String(r.kind || "record").replace(/_/g, " "),
    at: r.at, id: r.seq !== undefined ? "L-" + r.seq : null,
    href: o.href ? o.href(r) : null, tone: o.tone ? o.tone(r) : null,
  }));
}
