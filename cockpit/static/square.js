/* The Delivery square made understandable (FR-UXO1). The owner: "Delivery Square view is unclear: how are you
   even supposed to view it? By project? On the whole platform level?"

   The square says in one line what it is ("How needs move from arriving to production") and switches between all
   projects and one project. The five count-only lanes it opened with are gone: the signals' flow strip
   (square_signals.js, FR-SIG1-AC-4) says each step with its count and how it is counted. */

import { S, h, icon, store, enc, plural } from "./core.js";

const KEY = "gf.square.scope";
export function squarePid() { return store.get(KEY) || ""; }
export function setSquarePid(pid) { if (pid) store.set(KEY, pid); else store.del(KEY); }

// The square seen for one project (or all): the signals routed to it, its place in the pipeline, its feedback
// and production. Concepts are not a project yet, so a project's square has none.
export function squareScope(sq, pid) {
  if (!pid) return { sq, pid: "" };
  const bands = ((sq.pipeline || {}).bands || []).map((b) => Object.assign({}, b, {
    stages: b.stages.map((s) => Object.assign({}, s, { projects: s.projects.filter((p) => p.id === pid) })) }));
  const total = bands.reduce((n, b) => n + b.stages.reduce((m, s) => m + s.projects.length, 0), 0);
  // a need held about the project (FR-SIG1-AC-10) or routed to it
  const signals = (sq.signals_list || []).filter((s) => (s.project || (s.routed_to || {}).project) === pid);
  const feedback = (sq.feedback || []).filter((f) => f.project === pid);
  return { pid, sq: Object.assign({}, sq, {
    signals_list: signals, signals: { new: signals.filter((s) => s.state === "new").length, total: signals.length }, signals_all: true,
    concepts: [], pipeline: Object.assign({}, sq.pipeline, { bands, total }), feedback,
    production: (sq.production || []).filter((p) => p.project === pid),
    end_user_feedback_open: feedback.filter((f) => f.state === "open").length, end_user_feedback_untriaged: null }) };
}

export function scopeSwitch(pid, onChange) {
  const products = (S.projects || []).filter((p) => !p.factory);
  const sel = h("select", { id: "sq-scope", "data-control": "square_scope", "data-key": "sq:scope", "aria-label": "Show the square for" },
    h("option", { value: "", selected: !pid }, "All projects"),
    products.map((p) => h("option", { value: p.id, selected: p.id === pid }, p.title)));
  sel.addEventListener("change", () => onChange(sel.value));
  return h("label", { class: "sq-scope" }, h("span", null, "Show"), sel);
}

export function scopeLine(sc) {
  if (!sc.pid) return null;
  const p = (S.projects || []).find((x) => x.id === sc.pid);
  return h("p", { class: "callout sq-one" }, icon("folder"), h("span", null, "Showing one project: ", h("b", null, p ? p.title : sc.pid),
    ". " + plural((sc.sq.signals_list || []).length, "signal") + " routed to it."),
  h("a", { class: "callout-go", href: "#/p/" + enc(sc.pid) }, "Open the project"));
}
