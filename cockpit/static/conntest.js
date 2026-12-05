/* Test connection wherever a connection is typed (FR-RCH2, FR-RCH3; kernel/conn_test.py, kernel/conn_places.py).
   Beside each field that takes an ssh address, a repository address, a folder, a URL or host:port, one read-only test
   says Works, Needs a fix or Not measured, the steps to fix it for that system, and, for a machine, drafts the ask to
   the agent there. Saving is never blocked: a result that needs a fix is a warning. A changed value clears the result,
   so an old result is never shown for a new value. Test all lists a project's typed connections, each tested by its
   id: the value is read on the server, never sent from here. */

import { h, api, enc, button, act, fill, chip, signed } from "./core.js";
import { datum, technical, emptyState } from "./words.js";
import { draftBlock } from "./asks.js";

const STATE = { works: ["good", "check", "Works"], fix: ["warning", "alert", "Needs a fix"], not_measured: ["nm", "dashed", "Not measured"] };
const LAST = new Map();     // place -> {value, id}: the test a save may keep, only for the value it tested
let seq = 0;

export function stateChip(state, word) {
  const s = STATE[state] || STATE.not_measured;
  return chip(s[0], s[1], word || s[2], { "data-state": state || "not_measured" });
}

export function lastTestId(place, value) {
  const last = LAST.get(place);
  return last && (value === undefined || last.value === String(value).trim()) ? last.id : "";
}

function scopeLine(scope) {
  return scope === "platform" ? "Saved for all projects" : scope === "project" ? "This project only" : "";
}

// The result: the state chip, what was found, in technical mode the detail and the steps, the fix, the notes, the drafted ask.
export function resultView(r, projects, box) {
  const tech = technical() && (r.detail || (r.steps || []).length)
    ? h("p", { class: "small muted ct-detail", "data-ud": "" }, [r.detail].concat((r.steps || []).map((s) => s.what + ": " + s.said)).filter(Boolean).join(" · "))
    : null;
  return h("div", { class: "ct-result", "data-state": r.state, "data-key": "conn-state:" + (r.place || "") },
    h("p", null, stateChip(r.state, r.state_word), " ", datum(r.said)),
    tech,
    r.fix && r.fix.length ? h("ol", { class: "rc-fix small" }, r.fix.map((s) => h("li", { "data-ud": "" }, s))) : null,
    r.notes && r.notes.length ? h("ul", { class: "ct-notes small muted" }, r.notes.map((s) => h("li", { "data-ud": "" }, s))) : null,
    r.draft ? draftBlock(r.draft, projects, box) : null,
    scopeLine(r.scope) ? h("p", { class: "small muted ct-scope" }, scopeLine(r.scope)) : null,
    r.state === "fix" ? h("p", { class: "small muted ct-warn" }, "You can save it now; it reads 'not reachable' until it is tested again.") : null);
}

/* The button and its result. opts: pid, kind (a value or a function, e.g. the Reached by select), kindInput (the
   select, so a change re-checks), draft (a function: {name, agents, os}), input (the field: a change clears the result),
   projects (for the drafted ask), label. A machine reached by hand has nothing to test: the control hides. */
export function testControl(place, getValue, opts) {
  const o = opts || {};
  const id = "ct-out-" + place.replace(/[^a-z0-9]/gi, "-") + "-" + (++seq);
  const out = h("div", { class: "ct-out", id, role: "status", "aria-live": "polite", "data-key": "conn-result:" + place });
  const kindOf = () => (typeof o.kind === "function" ? o.kind() : o.kind) || "auto";
  const valueOf = () => String(getValue() || "").trim();
  let shown = null;
  const b = button(o.label || "Test connection", { icon: "plug", kind: "small", key: "conn-test:" + place, "data-control": "conn_test",
    onclick: () => act(box, async () => {
      const value = valueOf();
      if (!value) return;
      fill(out, h("p", { class: "small muted" }, "Testing…"));
      const body = Object.assign({ value, kind: kindOf(), place, pid: o.pid || "" }, signed(), o.draft ? { draft: o.draft() } : {});
      try {
        const r = await api("POST", "/api/connections/test", body);
        shown = value;
        LAST.set(place, { value, id: r.test_id || "" });
        fill(out, resultView(r, o.projects, out));
      } catch (e) {
        shown = null;
        fill(out, h("p", { class: "small" }, stateChip("not_measured", "Not tested"), " ", datum(e.message)));
      }
    }) });
  b.dataset.place = place;
  const box = h("div", { class: "ct-box", "data-key": "conn-box:" + place }, b, out);
  const sync = () => {
    const v = valueOf();
    box.hidden = kindOf() === "hand";
    b.disabled = !v;
    if (v) b.removeAttribute("title"); else b.setAttribute("title", "Type an address first");
    if (shown !== null && v !== shown) {
      shown = null;
      LAST.delete(place);
      fill(out, h("p", { class: "small muted" }, "The address changed: test again."));
    }
  };
  if (o.input) { o.input.addEventListener("input", sync); o.input.setAttribute("aria-describedby", id); }
  if (o.kindInput) o.kindInput.addEventListener("change", sync);
  sync();
  return box;
}

/* New project's Adopt part: while it says the project is on another machine (repoPart.dataset.where, set by the
   machines area), the tests here would test from this computer, so they hide; that part offers its own. */
export function hideOnMachine(el) {
  const watch = () => {
    const part = el.closest(".np-part");
    if (!part) return;
    const apply = () => { el.hidden = part.dataset.where === "machine"; };
    new MutationObserver(apply).observe(part, { attributes: true, attributeFilter: ["data-where"] });
    apply();
  };
  queueMicrotask(watch);
  return el;
}

// Health's check builder: a test beside each option that takes an address (kernel/conn_places.py check.*).
const OPTIONS = {
  url: (input, pid) => testControl("check.url", () => input.value, { pid, input }),
  api: (input, pid) => testControl("check.api", () => input.value, { pid, input }),
  targets: (input, pid) => testControl("check.targets", () => input.value, { pid, input }),
  hosts: (input, pid) => testControl("check.hosts", () => input.value, { pid, input }),
  endpoint: (input, pid) => testControl("check.endpoint", () => input.value, { pid, input }),
};

export function decorateOptions(form, pid) {
  if (!form) return;
  Object.keys(OPTIONS).forEach((name) => {
    const input = form.querySelector("#hl-o-" + name);
    if (!input || input.dataset.ctDone) return;
    input.dataset.ctDone = "1";
    const field = input.closest(".field");
    if (field) field.append(OPTIONS[name](input, pid)); else input.after(OPTIONS[name](input, pid));
  });
}

// -- a project's typed connections: Test all ------------------------------------------------------------------------

function row(pid, c) {
  const out = h("div", { class: "ct-out", role: "status", "aria-live": "polite" },
    c.last ? h("p", { class: "small muted" }, stateChip(c.last.ok === true ? "works" : c.last.ok === false ? "fix" : "not_measured"),
      " last tested " + String(c.last.at || "").slice(0, 16).replace("T", " ")) : h("p", { class: "small muted" }, "Not tested yet"));
  const run = async () => {
    fill(out, h("p", { class: "small muted" }, "Testing…"));
    const r = await api("POST", "/api/projects/" + enc(pid) + "/connections/test-all", Object.assign({ id: c.id }, signed()));
    fill(out, (r.rows || []).map((x) => resultView(x, null, out)));
  };
  const li = h("li", { class: "ct-row", "data-key": "conn-row:" + c.id },
    h("div", { class: "ct-head" }, h("strong", { "data-ud": "" }, c.label), " ", chip("neutral", null, c.kind), " ",
      h("code", { class: "ct-target", "data-ud": "" }, c.shown || ""),
      c.where ? h("a", { class: "small", href: c.where }, " where it is typed") : null),
    button("Test", { icon: "plug", kind: "small", key: "conn-row-test:" + c.id, onclick: () => act(li, run) }), out);
  li.run = run;
  return li;
}

export function testAll(pid) {
  const holder = h("div", { class: "ct-all", "data-control": "conn_test_all", "data-key": "conn-test-all:" + pid });
  api("GET", "/api/projects/" + enc(pid) + "/connections").then((d) => {
    if (!d.rows.length) { fill(holder, emptyState("conn_all", null, { icon: "plug" })); return; }
    const rows = d.rows.map((c) => row(pid, c));
    const all = button("Test all", { icon: "plug", kind: "small primary", key: "conn-test-all-run:" + pid,
      onclick: () => act(holder, async () => { for (const r of rows) await r.run(); }) });
    fill(holder, h("p", { class: "small" }, datum(d.said)), h("div", { class: "btns" }, all), h("ul", { class: "plain ct-list" }, rows));
  }).catch((e) => fill(holder, h("p", { class: "small muted" }, "Typed connections could not be read: " + e.message)));
  return holder;
}
