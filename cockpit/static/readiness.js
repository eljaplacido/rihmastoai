/* Readiness: now vs should (FR-RDY1; kernel/readiness.py, readiness_now.py, readiness_score.py, readiness_override.py,
   cockpit/readiness_routes.py). A project's Overview card with six rows, one per area (tests, CI, deploy, docs,
   security, structure): the level now from the project's own records (each with its evidence), what it should have,
   why (its kind of work and its maturity), where that is set (the shipped default, all projects or this project)
   and the one next step. Not measured is said with why, never 0 and never "none".

   "Change what it should have" picks the scope (this project or every project), the area and the level (or inherit,
   which gives the area back to the wider scope), needs a reason and shows a preview of each project whose cell moves
   before anything is set; the change is signed and recorded, Undo puts back the last one. Nothing is gated by it.
   Ask Rihma answers the same ("is this project ready?", "set docs to basic for this project").
   Export: readinessCard(pid), on a project's Overview (project.js). Classes only (the CSP): readiness.css. */

import { S, h, fill, icon, chip, api, enc, button, card, say, signed, needPerson, act, AuthError } from "./core.js";
import { pick } from "./words.js";
import { openAssistant, send as askRihma, takeThere } from "./assistant.js";

const TONE = { ok: "good", look: "warning", gap: "critical", not_measured: "nm", na: "neutral" };
const STATE_WORD = { ok: "as it should be", look: "one level under", gap: "under", not_measured: "not measured", na: "nothing expected" };
const SOURCE_WORD = { default: "shipped default", home: "all projects", project: "this project" };
const plainCi = (s) => pick(String(s || "")
  .replace(/\bno CI files\b/g, "no automatic check files")
  .replace(/\bbefore a merge\b/g, "before acceptance")
  .replace(/\ba contract\b/g, "an agreed plan")
  .replace(/\bCI\b/g, "Automatic checks"), String(s || ""));

function nowCell(r) {
  if (!r.now) return h("span", { class: "rdy-nm" }, chip("nm", "dashed", "not measured"), h("small", { class: "muted" }, " " + plainCi(r.now_why)));
  return h("span", null, h("b", null, r.now), h("small", { class: "muted rdy-why" }, " " + plainCi(r.now_why)),
    (r.evidence || []).length ? h("span", { class: "rdy-ev small" }, " · ", r.evidence.map((e, i) =>
      [i ? ", " : "", e.href ? h("a", { href: e.href }, plainCi(e.label)) : plainCi(e.label)])) : null);
}

function row(pid, r) {
  const set = SOURCE_WORD[r.source] || r.source;
  return h("tr", { "data-area": r.area, class: "rdy-row s-" + r.state },
    h("th", { scope: "row" }, plainCi(r.word)),
    h("td", { "data-label": "Now" }, nowCell(r)),
    h("td", { "data-label": "Should" }, h("b", null, r.should), r.should !== "none" ? h("small", { class: "muted" }, " (" + plainCi(r.should_means) + ")") : null,
      " ", chip(TONE[r.state] || "neutral", r.state === "ok" ? "check-circle" : r.state === "not_measured" ? "dashed" : r.state === "na" ? "dashed" : "alert", STATE_WORD[r.state] || r.state)),
    h("td", { "data-label": "Why", class: "small" }, r.why),
    h("td", { "data-label": "Set where", class: "small" }, chip(r.source === "default" ? "neutral" : "accent", r.source === "project" ? "folder" : r.source === "home" ? "layers" : "package", set),
      r.reason ? h("small", { class: "muted" }, " " + r.reason) : null),
    h("td", { "data-label": "Next" }, r.next ? button(plainCi(r.next.label), { icon: "arrow-right", kind: "tiny", key: "rdy-next:" + r.area,
      "data-control": r.next.control || "readiness", onclick: () => takeThere({ route: r.next.route, control: r.next.control }) })
      : h("span", { class: "muted small" }, r.state === "na" ? "nothing to do" : "nothing to raise")));
}

function table(pid, d) {
  return h("div", { class: "tbl rdy-tbl" }, h("table", null, h("caption", { class: "vh" }, "Readiness: each area now against what it should have"),
    h("thead", null, h("tr", null, ["Area", "Now", "Should", "Why", "Set where", "Next step"].map((t) => h("th", { scope: "col" }, t)))),
    h("tbody", null, d.rows.map((r) => row(pid, r)))));
}

function select(label, key, options, value) {
  return h("label", { class: "rdy-f" }, h("span", { class: "small" }, label),
    h("select", { class: "inp small", "data-key": key, "aria-label": label },
      options.map(([v, t]) => h("option", { value: v, selected: v === value || null }, t))));
}

/* Change what it should have: scope, area, level, reason; Preview first, then Set it (signed). */
function changeForm(pid, d, paint) {
  const areas = d.glossary.areas.map((a) => [a.id, a.word]);
  const levels = d.glossary.levels.map((l) => [l, l]).concat([["inherit", "inherit (the wider scope's)"]]);
  const scope = select("For", "rdy-scope", [["project", "this project"], ["home", "every project (platform-wide)"]], "project");
  const area = select("Area", "rdy-area", areas, (d.rows.find((r) => r.state === "gap" || r.state === "look") || d.rows[0]).area);
  const level = select("Should have", "rdy-level", levels, "basic");
  const reason = h("input", { class: "inp small", maxlength: "300", "data-key": "rdy-reason", placeholder: pick("Why (recorded with the change)", "Reason"),
    "aria-label": "Why this changes what it should have" });
  const out = h("div", { class: "rdy-preview", "aria-live": "polite" });
  const val = (el) => el.querySelector("select").value;
  const body = () => ({ area: val(area), level: val(level), reason: reason.value.trim() });
  const preview = () => api("GET", "/api/readiness/preview?area=" + enc(val(area)) + "&level=" + enc(val(level))
    + (val(scope) === "project" ? "&project=" + enc(pid) : "")).then((p) => {
    fill(out, h("p", { class: "small", "data-key": "rdy-said" }, p.said),
      (p.moves || []).length ? h("ul", { class: "small rdy-moves" }, p.moves.map((m) => h("li", { "data-project": m.project }, m.said))) : null,
      p.changes ? button(pick("Set it", "Set"), { icon: "check", kind: "small primary", key: "rdy-set", "data-control": "readiness_expect",
        onclick: (e) => setIt(e.currentTarget) }) : h("p", { class: "muted small" }, "That is what it already has here: nothing changes."));
  }).catch((e) => { if (!(e instanceof AuthError)) say(e.message, "warning"); });
  const setIt = (btn) => {
    if (!needPerson()) return;
    if (!reason.value.trim()) { say("Say why: the reason is recorded with the change.", "warning"); reason.focus(); return; }
    const path = val(scope) === "project" ? "/api/projects/" + enc(pid) + "/readiness/expectations" : "/api/readiness/expectations";
    act(btn, async () => {
      const got = await api("PUT", path, Object.assign(body(), signed()));
      say(got.changed ? "Recorded: " + got.said : "Nothing changed.", got.changed ? "good" : "info");
      paint();
    });
  };
  return h("details", { class: "rdy-change", "data-control": "readiness_expect" },
    h("summary", null, icon("edit"), " ", pick("Change what this project should have", "Change expectation")),
    h("p", { class: "small muted" }, "Pick this project or every project. Every project's level applies where a project has none of its own; "
      + "inherit gives the area back to the wider scope. Nothing is gated by it: it only says what the project should have."),
    h("div", { class: "rdy-form" }, scope, area, level, reason,
      button(pick("Preview", "Preview"), { icon: "eye", kind: "small", key: "rdy-preview", "data-control": "readiness_expect", onclick: preview })),
    out);
}

function undoButton(pid, d, paint) {
  const own = Boolean(pid && d.can_undo);
  const home = Boolean(d.can_undo_home);
  if (!own && !home) return null;
  const run = (scope, btn) => {
    if (!needPerson()) return;
    act(btn, async () => {
      const got = await api("POST", "/api/readiness/expectations/undo", Object.assign(scope === "project" ? { project: pid } : {}, signed()));
      say(got.said, "good");
      paint();
    });
  };
  return h("div", { class: "btns rdy-undo" },
    own ? button(pick("Undo this project's last change", "Undo (project)"), { icon: "undo", kind: "small quiet", key: "rdy-undo:project",
      "data-control": "readiness_undo", onclick: (e) => run("project", e.currentTarget) }) : null,
    home ? button(pick("Undo every project's last change", "Undo (all)"), { icon: "undo", kind: "small quiet", key: "rdy-undo:home",
      "data-control": "readiness_undo", onclick: (e) => run("home", e.currentTarget) }) : null);
}

function body(pid, d, paint) {
  const mayChange = (d.setters || []).includes(S.persona);
  return [h("p", { class: "small", "data-key": "rdy-line" }, plainCi(d.said)),
    h("p", { class: "small muted" }, "What it should have follows " + d.family_why + ", at " + d.maturity + " maturity. "
      + "Set where says whether that is the shipped default, set for every project (platform-wide) or for this project only."),
    table(pid, d),
    mayChange ? changeForm(pid, d, paint)
      : h("p", { class: "small muted" }, "A " + (d.setters || []).join(", ").replace(/_/g, " ") + " changes what a project should have; you are "
        + String(S.persona || "").replace(/_/g, " ") + "."),
    mayChange ? undoButton(pid, d, paint) : null,
    h("p", { class: "small" }, button("Ask Rihma: is this project ready?", { icon: "sparkles", kind: "tiny quiet", key: "rdy-ask", control: "assistant",
      onclick: () => { openAssistant(); askRihma("Is this project ready? Now vs should for each area"); } }))];
}

export function readinessCard(pid) {
  const holder = h("div", { "data-control": "readiness" }, h("p", { class: "muted small" }, "Reading what this project has and should have…"));
  const box = card({ title: pick("Readiness: now vs should", "Readiness"), icon: "gauge", id: "rdy-card", dataId: "readiness",
    info: "Tests, CI, deploy, docs, security and structure, each read from the project's own records against what a project of its kind and maturity should have." }, holder);
  const paint = () => api("GET", "/api/projects/" + enc(pid) + "/readiness").then((d) => {
    if (!d.applies) { box.hidden = true; return; }
    fill(holder, ...body(pid, d, paint));
  }).catch((e) => { if (!(e instanceof AuthError)) fill(holder, h("p", { class: "nm-box" }, icon("alert"), " Readiness could not be read: " + e.message + ". Nothing here means none.")); });
  paint();
  return box;
}

/* Platform-wide readiness expectations on Projects (#/projects), works even before any project exists. */
function homeChangeForm(d, paint) {
  const areas = d.glossary.areas.map((a) => [a.id, a.word]);
  const levels = d.glossary.levels.map((l) => [l, l]).concat([["inherit", "inherit (each project's shipped default)"]]);
  const area = select("Area", "rdy-all-area", areas, areas[0][0]);
  const level = select("Should have", "rdy-all-level", levels, "basic");
  const reason = h("input", { class: "inp small", maxlength: "300", "data-key": "rdy-all-reason", placeholder: pick("Why (recorded with the change)", "Reason"),
    "aria-label": "Why this changes what every project should have" });
  const out = h("div", { class: "rdy-preview", "aria-live": "polite" });
  const val = (el) => el.querySelector("select").value;
  const setIt = (btn) => {
    if (!needPerson()) return;
    if (!reason.value.trim()) { say("Say why: the reason is recorded with the change.", "warning"); reason.focus(); return; }
    act(btn, async () => {
      const got = await api("PUT", "/api/readiness/expectations", Object.assign({ area: val(area), level: val(level), reason: reason.value.trim() }, signed()));
      say(got.changed ? "Recorded: " + got.said : "Nothing changed.", got.changed ? "good" : "info");
      paint();
    });
  };
  const preview = () => api("GET", "/api/readiness/preview?area=" + enc(val(area)) + "&level=" + enc(val(level))).then((p) => {
    fill(out, h("p", { class: "small", "data-key": "rdy-all-said" }, p.said),
      (p.moves || []).length ? h("ul", { class: "small rdy-moves" }, p.moves.map((m) => h("li", { "data-project": m.project }, m.said))) : null,
      p.changes ? button(pick("Set it", "Set"), { icon: "check", kind: "small primary", key: "rdy-all-set", "data-control": "readiness_expect",
        onclick: (e) => setIt(e.currentTarget) }) : h("p", { class: "muted small" }, "That is what every project already has here: nothing changes."));
  }).catch((e) => { if (!(e instanceof AuthError)) say(e.message, "warning"); });
  return h("details", { class: "rdy-change", "data-control": "readiness_expect" },
    h("summary", null, icon("edit"), " ", pick("Change what every project should have", "Change platform-wide expectation")),
    h("p", { class: "small muted" }, "Every project's level applies where a project has none of its own; inherit gives the area back to the shipped default. Nothing is gated by it."),
    h("div", { class: "rdy-form" }, area, level, reason,
      button(pick("Preview", "Preview"), { icon: "eye", kind: "small", key: "rdy-all-preview", "data-control": "readiness_expect", onclick: preview })),
    out);
}

function homeTable(d) {
  const levels = d.home_levels || {};
  return h("div", { class: "tbl rdy-tbl" }, h("table", null, h("caption", { class: "vh" }, "Platform-wide readiness expectations"),
    h("thead", null, h("tr", null, ["Area", "For every project", "Set where"].map((t) => h("th", { scope: "col" }, t)))),
    h("tbody", null, d.glossary.areas.map((a) => {
      const set = levels[a.id];
      return h("tr", { "data-area": a.id },
        h("th", { scope: "row" }, plainCi(a.word)),
        h("td", { "data-label": "For every project" }, set ? [h("b", null, set.level), set.reason ? h("small", { class: "muted" }, " " + set.reason) : null]
          : h("span", { class: "muted small" }, "follows each project's kind and maturity")),
        h("td", { "data-label": "Set where", class: "small" }, set ? chip("accent", "layers", SOURCE_WORD.home) : chip("neutral", "package", SOURCE_WORD.default)));
    }))));
}

export function readinessAllCard() {
  const holder = h("div", { "data-control": "readiness" }, h("p", { class: "muted small" }, "Reading platform-wide readiness expectations…"));
  const box = card({ title: pick("Readiness expectations (all projects)", "Platform-wide readiness"), icon: "gauge", id: "rdy-all-card", dataId: "readiness_all",
    info: "What every project should have across tests, CI, deploy, docs, security and structure unless a project sets its own." }, holder);
  const paint = () => api("GET", "/api/readiness").then((d) => {
    const mayChange = (d.setters || []).includes(S.persona);
    fill(holder,
      h("p", { class: "small muted" }, "Platform-wide defaults apply to every project that has no level of its own. Open a project's Overview to see its level now against what it should have."),
      homeTable(d),
      mayChange ? homeChangeForm(d, paint)
        : h("p", { class: "small muted" }, "A " + (d.setters || []).join(", ").replace(/_/g, " ") + " changes what every project should have; you are "
          + String(S.persona || "").replace(/_/g, " ") + "."),
      mayChange ? undoButton(null, d, paint) : null,
      h("p", { class: "small" }, button("Ask Rihma: how ready is each project?", { icon: "sparkles", kind: "tiny quiet", key: "rdy-all-ask", control: "assistant",
        onclick: () => { openAssistant(); askRihma("How ready is each project?"); } })));
  }).catch((e) => { if (!(e instanceof AuthError)) fill(holder, h("p", { class: "nm-box" }, icon("alert"), " Readiness could not be read: " + e.message + ".")); });
  paint();
  return box;
}

// Re-export scan readiness strip & proposals sheet (FR-STA1-AC-24, AC-25)
export { readinessBlock, proposalsBlock } from "./scan_readiness.js";
