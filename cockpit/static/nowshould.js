/* Now vs should across areas (FR-INS2, on the scorecard FR-SCO1 and the fixes FR-FIX1): the thin views that read
   every area's own verdict through GET /api/scorecard (no area in the query: one column per area, each cell the
   area's worst) and Rihma's fixes through GET /api/fixes, and never compute a verdict of their own.

     projectsStrips()       the Projects page: one strip per project, the most gaps first, each with "Set it up for me"
     homeCard(box)          Home: for the person's lens, per area how many projects stand where, each to its matrix
     overviewStrip(pid)     a project's Overview: its strip, a cell opening the drill drawer, "Set it up for me"
     cellDrawer(...)        the drill drawer of one cell: its reason, its evidence, its fix, Ask Rihma
     setUpForMe(pid, fixes) one signed batch of every fix Rihma has for the project (a critical fix stays apart)

   Every cell is a button with its icon and word (scorecard.js), every row and area links to its records, and a
   missing reading says so with the fix. Classes only (insights.css); sizes through the CSSOM. */

import { S, h, fill, icon, api, say, button, chip, enc, needPerson, signed, AuthError, openModal, closeModal, plural } from "./core.js";
import { asOf, cell as scoreCell, legend, STATES } from "./scorecard.js";
import { openDrawer } from "./tracedrawer.js";
import { openAssistant, send as askRihma } from "./assistant.js";

export const TONE = { failing: "critical", look: "warning", not_measured: "nm", gap: "gap", suggested: "suggested",
  paused: "warning", unavailable: "neutral", ok: "good", na: "neutral" };
const PROBLEMS = ["failing", "look", "not_measured", "gap"];
// Where each area's own matrix is, across projects (an area not named here opens Insights).
export const AREA_PAGES = { health: "#/health", swarm: "#/agents", data: "#/data", graph: "#/graph", status: "#/projects",
  insights: "#/insights", automations: "#/automations", signals: "#/square", decide: "#/decide", connect: "#/connections",
  context: "#/agentops", govern: "#/govern" };
const ORDER = ["failing", "look", "not_measured", "gap", "suggested", "paused", "unavailable", "ok", "na"];

export function ask(question, label, key) {
  return button(label || "Ask Rihma", { icon: "sparkles", kind: "small quiet", key, control: "assistant",
    onclick: () => { openAssistant(); askRihma(question); } });
}

/* How the projects stand, counted over the projects only: Rihmasto's own records are not a project, so the line
   says the same number as the strips under it (the scorecard's own line counts every row). */
// Each project counted once, by its worst problem, so the parts add up to the whole (FR-SCO1-AC-7, as
// kernel/scorecard.py line says it): "15 projects: 2 failing, 12 need a look, 1 with no problem found".
const LINE_WORDS = { failing: ["failing", "failing"], look: ["needs a look", "need a look"],
  not_measured: ["not measured", "not measured"], gap: ["missing something", "missing something"] };

export function lineOf(grid) {
  const rows = (grid.rows || []).filter((r) => !r.own);
  if (!rows.length) return grid.line || "";
  const worst = (r) => PROBLEMS.find((s) => (r.tally || {})[s]);
  const said = PROBLEMS.map((s) => [s, rows.filter((r) => worst(r) === s).length]).filter((x) => x[1])
    .map(([s, n]) => n + " " + LINE_WORDS[s][n === 1 ? 0 : 1]);
  const rest = rows.length - rows.filter(worst).length;
  if (said.length && rest) said.push(rest + " with no problem found");
  return plural(rows.length, "project") + ": " + (said.length ? said.join(", ") : "everything measured is as it should be");
}

export function gaps(row) { return PROBLEMS.reduce((n, s) => n + ((row.tally || {})[s] || 0), 0); }

/* One signed batch: every fix Rihma has for the project, each with what it writes and a box to leave it out. */
export function setUpForMe(pid, title, fixes, done) {
  const batch = (fixes || []).filter((f) => !f.critical && (f.projects || []).includes(pid));
  const held = (fixes || []).filter((f) => f.critical && (f.projects || []).includes(pid));
  if (!batch.length) { say("Rihma has nothing to set up for " + title + " now.", "info"); return; }
  const rows = batch.map((f) => {
    const writes = (f.writes || {})[pid] || [];
    return h("li", { class: "fx-pick" }, h("label", { class: "check" },
      h("input", { type: "checkbox", name: "nvs-pick", value: f.id, checked: true, "data-key": "nvs-pick:" + f.id }),
      h("b", null, f.title)), h("p", { class: "small muted" }, (f.evidence || {}).said || f.impact),
    writes.length ? h("ul", { class: "plain fx-writes small muted" }, writes.map((w) => h("li", { class: "mono" }, w))) : null);
  });
  const go = button("Set it up", { icon: "check", kind: "primary", key: "nvs-confirm", "data-control": "set_up_for_me", onclick: async () => {
    if (!needPerson()) return;
    const boxes = Array.from(document.querySelectorAll('input[name="nvs-pick"]'));
    const chosen = boxes.filter((x) => x.checked).map((x) => x.value);
    if (!chosen.length) { say("Tick at least one fix, or close this.", "warning"); return; }
    go.disabled = true;
    try {
      const out = await api("POST", "/api/fixes/apply", Object.assign({ fixes: chosen, projects: [pid] }, signed()));
      closeModal();
      say(title + ": " + out.said, out.refused && out.refused.length ? "warning" : "good");
      if (done) done(out);
    } catch (e) { go.disabled = false; say("Not set up: " + e.message, "warning"); }
  } });
  openModal("Set up " + title, h("div", { class: "fx-confirm" },
    h("p", null, plural(batch.length, "fix", "fixes") + " Rihma can apply here, signed once by you. Each runs through its own "
      + "route, which checks your rights again; one that refuses is said and the others go on. Untick any to leave it out."),
    h("ul", { class: "plain fx-picks" }, rows),
    held.length ? h("p", { class: "small" }, icon("shield"), " " + plural(held.length, "critical fix", "critical fixes")
      + " stay apart: each is confirmed on its own in Rihma suggests.") : null,
    h("div", { class: "btns" }, go, button("Cancel", { kind: "small", onclick: () => closeModal() }))), { icon: "sparkles", wide: true });
}

/* The drill drawer of one cell: what it says, where the evidence is, the fix that moves it, and Ask Rihma. */
export function cellDrawer(c, row, col, fixes, again) {
  const fix = c.fix ? (fixes || []).find((f) => f.id === c.fix) : null;
  const actions = [];
  if (fix) {
    actions.push({ label: "Fix it: " + fix.title, icon: "check", kind: "primary", key: "nvs-cell-fix", control: "set_up_for_me",
      onclick: (e, d) => { d.close(); setUpForMe(row.project, row.title, [fix], again); } });
  }
  if (c.evidence_href) actions.push({ label: "Open its records", icon: "arrow-right", href: c.evidence_href, key: "nvs-cell-ev" });
  actions.push({ label: "Ask Rihma why", icon: "sparkles", key: "nvs-cell-ask", control: "assistant", onclick: (e, d) => {
    d.close(); openAssistant(); askRihma("Why is " + col.label + " " + ((STATES[c.state] || {}).word || c.state) + " on " + row.title + ", and what moves it?");
  } });
  openDrawer({ title: col.label + " · " + row.title, sub: col.why || "", icon: "gauge",
    state: { tone: TONE[c.state] || "neutral", icon: (STATES[c.state] || {}).icon || "dashed", text: c.label || (STATES[c.state] || {}).word },
    what: c.why || "Nothing says how it stands.", body: fix ? h("section", { class: "td-sec" },
      h("h3", { class: "td-sec-h" }, icon("sparkles"), h("span", null, "What Rihma would do")),
      h("p", null, (fix.evidence || {}).said || fix.impact), h("p", { class: "small muted" }, fix.impact)) : null,
    actions, record: c, recordId: col.key });
}

function stripRow(r, cols, fixes, repaint) {
  const mine = (fixes || []).filter((f) => !f.critical && (f.projects || []).includes(r.project));
  const n = gaps(r);
  return h("li", { class: "nvs-prow", "data-project": r.project },
    h("div", { class: "nvs-prow-h" }, h("a", { href: "#/p/" + enc(r.project) + "/insights", class: "nvs-prow-t", "data-ud": "" }, r.title),
      n ? chip("warning", "alert", plural(n, "gap")) : chip("good", "check-circle", "as it should be")),
    h("div", { class: "nvs-prow-cells", role: "group", "aria-label": r.title + ": every area", "data-control": "insights_cell" }, cols.map((c) =>
      h("span", { class: "nvs-pc" }, h("span", { class: "nvs-pc-l" }, c.label),
        scoreCell(r.cells[c.key] || { state: "na" }, { control: "insights_cell", rowLabel: r.title, colLabel: c.label,
          onCell: (x) => cellDrawer(x, r, c, fixes, repaint) })))),
    mine.length ? button("Set it up for me", { icon: "sparkles", kind: "small primary", key: "nvs-setup:" + r.project,
      "data-control": "set_up_for_me", tip: plural(mine.length, "fix", "fixes") + " Rihma can apply here, signed once",
      onclick: () => setUpForMe(r.project, r.title, mine, repaint) })
      : h("span", { class: "small muted" }, n ? "Nothing Rihma can set up: open a square to see why and who can" : ""));
}

/* The Projects page: one strip per project, the most gaps first. */
export function projectsStrips() {
  const box = h("section", { class: "panel nvs-projects", "data-panel": "nvs-projects", "aria-labelledby": "nvs-proj-h" },
    h("p", { class: "muted small" }, "Reading how every project stands…"));
  const paint = () => Promise.all([api("GET", "/api/scorecard?persona=" + enc(S.persona || "")),
    api("GET", "/api/fixes").catch(() => ({ fixes: [] }))]).then(([grid, fx]) => {
    const rows = (grid.rows || []).filter((r) => !r.own).sort((a, b) => gaps(b) - gaps(a) || a.title.localeCompare(b.title));
    if (!rows.length) { box.hidden = true; return; }
    fill(box, h("h2", { class: "label-h", id: "nvs-proj-h" }, icon("gauge"), " Now vs should, every project"),
      h("p", { class: "small muted" }, lineOf(grid) + ". Each square is one area's own reading; open one for why, its records and its fix.", asOf(grid)),
      h("ol", { class: "plain nvs-plist" }, rows.map((r) => stripRow(r, grid.columns || [], fx.fixes || [], paint))),
      legend(grid));
  }).catch((e) => { if (!(e instanceof AuthError)) fill(box, h("p", { class: "nm-box" }, icon("alert"), " How projects stand could not be read: " + e.message + ". Nothing here means zero.")); });
  paint();
  return box;
}

function areaBar(a) {
  const total = Object.values(a.counts).reduce((x, y) => x + y, 0) || 1;
  const parts = ORDER.filter((s) => a.counts[s]);
  return h("span", { class: "nvs-abar", role: "img", "aria-label": parts.map((s) => a.counts[s] + " " + (STATES[s] || {}).word).join(", ") },
    parts.map((s) => h("span", { class: "nvs-abar-p st-fill st-" + (TONE[s] || "neutral"), style: { flexGrow: String(a.counts[s]) },
      tip: a.counts[s] + " " + (STATES[s] || {}).word }, a.counts[s] / total >= 0.12 ? String(a.counts[s]) : "")));
}

export function areasOf(grid) {
  return (grid.columns || []).map((c) => {
    const counts = {};
    (grid.rows || []).filter((r) => !r.own).forEach((r) => { const s = (r.cells[c.key] || {}).state || "na"; counts[s] = (counts[s] || 0) + 1; });
    const worst = ORDER.find((s) => counts[s]) || "na";
    return { area: c.key, label: c.label, focus: c.focus, counts, worst, href: AREA_PAGES[c.key] || "#/insights",
      problems: PROBLEMS.reduce((n, s) => n + (counts[s] || 0), 0) };
  });
}

/* Per area, how many projects stand where: a stacked bar each, the area's own matrix one click away. */
export function areaList(areas) {
  return h("ul", { class: "plain nvs-areas" }, areas.map((a) => h("li", { class: "nvs-area" + (a.focus ? " focus" : "") },
    h("a", { href: a.href, class: "nvs-area-t", "data-control": "insights_lens" }, a.label),
    areaBar(a),
    h("span", { class: "small " + (a.problems ? "" : "muted") }, a.problems ? plural(a.problems, "project") + " to act on" : "as it should be"))));
}

/* Home: now vs should for the person's lens. */
export function homeCard(box) {
  if (!box) return;
  api("GET", "/api/scorecard?persona=" + enc(S.persona || "")).then((grid) => {
    if (!box.isConnected) return;
    const areas = areasOf(grid);
    if (!(grid.rows || []).some((r) => !r.own)) { fill(box); return; }
    fill(box, h("section", { class: "card nvs-home", "aria-labelledby": "nvs-home-h" },
      h("header", { class: "card-head" }, h("h3", { class: "card-t", id: "nvs-home-h" }, icon("gauge"), " Now vs should"),
        h("a", { class: "btn small", href: "#/insights", "data-control": "insights_lens" }, icon("insight"), h("span", { class: "lbl" }, "Open your lens"))),
      h("p", { class: "small muted" }, lineOf(grid) + ". The areas your role looks at first lead; each opens its own page.", asOf(grid)),
      areaList(areas.sort((x, y) => (y.focus ? 1 : 0) - (x.focus ? 1 : 0) || y.problems - x.problems))));
  }).catch((e) => { if (!(e instanceof AuthError) && box.isConnected) fill(box); });
}

/* A project's Overview: its strip across areas, with Set it up for me. */
export function overviewStrip(pid) {
  const box = h("section", { class: "panel nvs-ov", "data-panel": "nvs-overview", "aria-labelledby": "nvs-ov-h" },
    h("p", { class: "muted small" }, "Reading how this project stands…"));
  const paint = () => Promise.all([api("GET", "/api/scorecard?project=" + enc(pid) + "&persona=" + enc(S.persona || "")),
    api("GET", "/api/fixes?project=" + enc(pid)).catch(() => ({ fixes: [] }))]).then(([grid, fx]) => {
    const r = (grid.rows || [])[0];
    if (!r) { box.hidden = true; return; }
    fill(box, h("h2", { class: "label-h", id: "nvs-ov-h" }, icon("gauge"), " Now vs should"),
      h("p", { class: "small muted" }, lineOf(grid) + ".", asOf(grid)),
      h("ol", { class: "plain nvs-plist" }, stripRow(r, grid.columns || [], fx.fixes || [], paint)),
      h("p", { class: "small" }, h("a", { href: "#/p/" + enc(pid) + "/insights", "data-control": "insights_lens" }, "Open this project's lens in Insights")));
  }).catch((e) => { if (!(e instanceof AuthError)) fill(box, h("p", { class: "nm-box" }, icon("alert"), " Could not be read: " + e.message + ".")); });
  paint();
  return box;
}
