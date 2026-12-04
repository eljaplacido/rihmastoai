/* Knowledge coverage across projects (FR-CTX2-AC-4, docs/guides/context-and-data.md), first on the Data and
   context page, from GET /api/context/coverage: tiles (projects with gaps, with stale sources, ledgers intact, disk
   kept), then the scorecard's matrix (scorecard.js): one row per project, one column per condensed kind of
   knowledge (given, cut, held but not given, not needed, not built yet), then its freshness and its ledger. A cell
   opens the project's row of what each agent knows (#/p/<pid>/context?reach=<kind>). Sort by gaps, staleness or
   name; archived projects only when asked. While a project is measured the grid says so and fills in.
   Classes only (the CSP): context.css. */

import { S, h, fill, api, enc, card, num, segmented, link } from "./core.js";
import { pick } from "./words.js";
import { matrix, table as gridTable } from "./scorecard.js";
import { lede, kb } from "./data_view.js";

const SORTS = [["gaps", "Most gaps"], ["stale", "Stalest"], ["name", "Name"]];
const state = { sort: "gaps", archived: false };
const COL_WORD = { "Spec and tasks": ["Requirements and tasks", "Spec and tasks"], Ledger: ["Decision record", "Ledger"] };
const colWord = (l) => (COL_WORD[l] ? pick(COL_WORD[l][0], COL_WORD[l][1]) : l);
const tileWord = (t) => (t.key === "stale" ? pick("Projects with out-of-date sources", t.label) : t.label);

function sorted(rows) {
  const by = {
    gaps: (a, b) => (b.gap_count - a.gap_count) || (b.gaps.length - a.gaps.length) || a.title.localeCompare(b.title),
    stale: (a, b) => (Number(b.stale) - Number(a.stale)) || (b.gap_count - a.gap_count) || a.title.localeCompare(b.title),
    name: (a, b) => a.title.localeCompare(b.title),
  }[state.sort];
  return rows.slice().sort(by);
}

function tiles(d) {
  return h("ul", { class: "plain dv-tiles cv-tiles", "aria-label": "Knowledge coverage in numbers" }, d.tiles.map((t) =>
    h("li", { class: "dv-tile t-" + (t.key === "gaps" && t.value ? "low" : t.key === "stale" && t.value ? "low" : "high"), "data-tile": t.key },
      h("span", { class: "dv-tile-n" }, t.unit === "bytes" ? kb(t.value) : num(t.value) + (t.of !== undefined ? " of " + num(t.of) : "")),
      h("span", { class: "dv-tile-l" }, tileWord(t)), t.note ? h("small", { class: "muted" }, t.note) : null)));
}

function go(href) { if (href) window.location.hash = href.replace(/^#/, ""); }

export function coverageCard(seq) {
  const box = h("div", { "data-control": "data_coverage", "aria-live": "polite" },
    h("p", { class: "muted", role: "status", "aria-busy": "true" }, "Reading what each project's agents know…"));
  let tries = 8;
  const load = () => api("GET", "/api/context/coverage?persona=" + enc(S.persona || "") + (state.archived ? "&archived=1" : "")).then((d) => {
    if (seq !== undefined && seq !== S.seq) return;
    const grid = Object.assign({}, d, { rows: sorted(d.rows), columns: (d.columns || []).map((c) => Object.assign({}, c, { label: colWord(c.label) })) });
    const controls = h("div", { class: "cv-controls" },
      segmented("coverage-sort", SORTS, state.sort, (v) => { state.sort = v; load(); }, { label: "Sort the projects", control: "data_coverage" }),
      h("label", { class: "cv-arch" }, h("input", { type: "checkbox", "aria-label": "Archived projects too", "data-control": "data_coverage", "data-key": "cv-archived",
        checked: state.archived ? true : null, onchange: (e) => { state.archived = e.target.checked; load(); } }), " Archived projects too"));
    fill(box, lede(d.explain), tiles(d), controls,
      d.refreshing ? h("p", { class: "muted small", role: "status" }, "Some projects are being measured now; the grid fills in as each is read.") : null,
      matrix(grid, { title: "Project", control: "data_coverage", rowHref: (r) => link(r.project, "context"),
        onCell: (c) => go(c.evidence_href), empty: "No project yet: bring one in, and what its agents know shows here." }),
      h("details", { class: "dv-twin" }, h("summary", null, "As a table"), gridTable(grid)));
    if (d.refreshing && tries-- > 0) setTimeout(() => box.isConnected && load(), 4000);
  }).catch((e) => fill(box, h("p", { class: "note critical" }, e.message)));
  load();
  return card({ title: "What each project's agents know", icon: "bot", id: "data-coverage",
    info: "One row per project: for each kind of its knowledge, whether it reaches the Rihma agents that need it (given, cut, or held but not given), how fresh its sources are and whether its record of events holds. A cell opens the project's row." }, box);
}
