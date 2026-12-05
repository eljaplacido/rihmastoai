/* Health over 30 days (FR-HLT2; kernel/health_timeline.py), from GET /api/projects/{pid}/health/trend?days=30 and,
   for the Health map, GET /api/checks/trend?days=30.

     timelineCard   a project's Health tab: each day's checks passed, failing for real, to look at and not measured
                    (hatched, never zero or failed), stacked; pressing a day opens Explain on its worst check; the
                    events that moved it, each opening its ledger record; Target met: n of m; the same as a table;
                    with fewer than two runs, the words of why there is no chart yet and Run all checks now
     mapSparks      the Health map's rows: each project's real problems per day as a sparkline, with now

   Reads only. Classes only (health.css). */

import { h, api, enc, card, plural } from "./core.js";
import { pick } from "./words.js";
import { columns, sparkline, dataTable, meter, STATUS_MARK } from "./charts.js";
import { openExplain } from "./health_explain.js";

const SERIES = [
  { key: "passed", label: "Passed", color: STATUS_MARK.good, icon: "check-circle" },
  { key: "real", label: "Failing for real", color: STATUS_MARK.critical, icon: "x-circle" },
  { key: "look", label: "To look at", color: STATUS_MARK.warning, icon: "eye" },
  { key: "not_measured", label: "Not measured", hatch: true, icon: "dashed" },
];
const WORST = ["real", "look", "not_measured"];

function worstCheck(day) {
  for (const s of WORST) {
    const key = Object.entries(day.checks || {}).find(([, v]) => v === s);
    if (key) return key[0];
  }
  return null;
}

function eventRow(pid, events) {
  if (!events.length) return h("p", { class: "muted small" }, "No event moved it in these days: no check turned on or off, no secret marked, nothing left out.");
  return h("ol", { class: "plain small hl-tl-events", "data-key": "hl-tl-events" }, events.slice(-12).reverse().map((e) =>
    h("li", { "data-key": "hl-tl-ev:" + (e.ledger ? e.ledger + ":" : "") + e.ref },
      h("time", { class: "muted", datetime: e.at }, e.day), " ",
      h("a", { href: "#/p/" + enc(e.ledger || pid) + "/ledger?seq=" + enc(String(e.ref || "").replace(/^L-/, "")), title: "Open the ledger record " + e.ref }, e.said))));
}

function chart(pid, s, again) {
  const days = s.days.slice(-30);
  const fig = columns({ series: SERIES, height: 140, maxLabels: 6, rows: days.map((d) => ({ label: d.day, short: d.day.slice(5),
    values: { passed: d.passed, real: d.real, look: d.look, not_measured: d.not_measured },
    tipFoot: d.ran ? plural(d.ran, "run") + " that day" : "no run that day: the last state carried" })) });
  fig.querySelectorAll(".col.mark").forEach((col, i) => {
    const key = worstCheck(days[i]);
    if (!key) return;
    col.classList.add("hl-tl-press");
    col.setAttribute("aria-label", col.getAttribute("aria-label") + ". Press to explain " + key);
    const go = () => openExplain(pid, key, again);
    col.addEventListener("click", go);
    col.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); go(); } });
  });
  return fig;
}

function table(s) {
  return h("details", { class: "hl-tl-table" }, h("summary", null, "The same as a table"),
    dataTable([{ label: "Day", key: "day" }, { label: "Passed", key: "passed", num: true }, { label: "Failing for real", key: "real", num: true },
      { label: "To look at", key: "look", num: true }, { label: "Not measured", key: "not_measured", num: true }],
    s.days.slice(-30), "Health per day"));
}

function body(pid, s, again) {
  const t = s.target || { met: 0, of: 0, kinds: [] };
  const target = h("p", { class: "small hl-tl-target", "data-key": "hl-tl-target" }, h("b", null, "Target met: " + t.met + " of " + t.of), " ",
    meter(t.of ? t.met : null, t.of, { color: STATUS_MARK.good, why: "no check is suggested for this kind of project" }),
    h("span", { class: "muted" }, t.of ? " the checks suggested for its kind (" + t.kinds.map((k) => (k === "ci" ? pick("automatic checks", "ci") : k)).join(", ") + ") passing now" : ""));
  if (s.empty) {
    return [h("p", { class: "hl-tl-empty", "data-key": "hl-tl-empty" }, s.empty), target,
      h("p", { class: "muted small" }, "Run all checks now (above) gives the next run.")];
  }
  return [chart(pid, s, again), target, h("h4", { class: "small" }, "What moved it"), eventRow(pid, s.events || []), table(s)];
}

/* The project's Health over 30 days, read when the tab draws. */
export function timelineCard(pid, again) {
  const box = h("div", { class: "hl-tl", "data-control": "health_timeline", "aria-live": "polite" }, h("p", { class: "muted small" }, "Reading 30 days…"));
  api("GET", "/api/projects/" + enc(pid) + "/health/trend?days=30").then((s) => {
    box.replaceChildren(h("p", { class: "small", "data-ud": "" }, s.said + "."), ...body(pid, s, again));
  }).catch((e) => box.replaceChildren(h("p", { class: "muted small" }, "Not read: " + e.message)));
  return card({ title: "Health over 30 days", icon: "activity", id: "hl-timeline",
    info: "Each day's checks: passed, failing for real, to look at, and not measured (hatched: never counted as failed or as zero). "
      + "A check counts its last result until it runs again. Press a day to explain its worst check." }, box);
}

/* Each project's real problems per day, beside the Health map. */
export function mapSparks() {
  const box = h("div", { class: "hl-sparks", "data-control": "health_timeline", "aria-live": "polite" });
  api("GET", "/api/checks/trend?days=30").then((f) => {
    const rows = (f.projects || []).filter((r) => r.runs);
    if (!rows.length) { box.replaceChildren(h("p", { class: "muted small" }, "No check ran in the last 30 days.")); return; }
    box.replaceChildren(h("h4", { class: "small" }, "Real problems, last 30 days"), h("ul", { class: "plain hl-spark-list" }, rows.map((r) =>
      h("li", { "data-key": "hl-spark:" + r.project },
        h("a", { href: "#/p/" + enc(r.project) + "/checks", "data-ud": "" }, r.title), " ",
        sparkline(r.days.map((d) => d.real), { min: 0 }) || h("span", { class: "muted small" }, "one day so far"),
        h("span", { class: "small " + (r.real_now ? "hl-spark-bad" : "muted") }, " " + r.real_now + " now")))));
  }).catch(() => box.replaceChildren());
  return box;
}
