/* Now vs when you last looked (FR-REV2-AC-1, kernel/review_scorecard.py): on the Review page and a project's Review
   tab, each project's area whose state moved since the person last marked the review seen, worst first, as a
   was-to-now pair of chips (glyph and word, never colour alone) with Open (its evidence) and Fix where it has one.
   Not measured is said as measured now or no longer measured, never as failing. Before any snapshot it says that
   this first review has nothing to compare yet. */

import { h, icon, chip, enc } from "./core.js";
import { datum } from "./words.js";

const TONE = { failing: ["critical", "x-circle"], look: ["warning", "alert"], gap: ["warning", "dashed"], not_measured: ["neutral", "dashed"],
  ok: ["good", "check-circle"], suggested: ["info", "sparkles"], paused: ["neutral", "clock"], unavailable: ["neutral", "dashed"] };
const DIR = { worse: "got worse", new_problem: "a new problem", better: "got better", resolved: "resolved",
  measured_now: "measured now", no_longer_measured: "no longer measured" };

function stateChip(state, word) {
  const [tone, ic] = TONE[state] || ["neutral", null];
  return chip(tone, ic, word || state);
}

export function scorecardMoves(m) {
  if (!m) return null;
  const rows = m.rows || [];
  return h("section", { class: "rv-group rv-moves", "data-control": "review_scorecard", "aria-labelledby": "rv-g-moves" },
    h("h2", { class: "rv-gh", id: "rv-g-moves" }, icon("activity"), h("span", null, "Now vs when you last looked")),
    h("p", { class: "small" }, datum(m.said)),
    rows.length ? h("ul", { class: "plain dv-list" }, rows.slice(0, 20).map((r) => h("li", { class: "rv-move" },
      h("b", null, datum(r.title)), " · " + r.area_label + ": ",
      stateChip(r.was, r.was_word), " ", icon("arrow-right"), " ", stateChip(r.now, r.now_word),
      h("small", { class: "muted" }, " " + (DIR[r.direction] || r.direction) + (r.why ? ": " + r.why : "")), " ",
      r.evidence_href ? h("a", { class: "btn tiny", href: r.evidence_href, "data-key": "rv-move-open:" + r.project + ":" + r.area }, "Open") : null, " ",
      // its fix waits in Rihma suggests on the project's Overview, applied there signed
      r.fix ? h("a", { class: "btn tiny primary", href: "#/p/" + enc(r.project) + "/overview", "data-key": "rv-move-fix:" + r.project + ":" + r.area }, "Fix in Rihma suggests") : null)))
      : null);
}
