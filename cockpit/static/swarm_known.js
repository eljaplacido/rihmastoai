/* What a coding agent session knows (FR-SWV1-AC-6, kernel/swarm_context.py), in its drawer.

     knownSections(d, pid, A, again)   "What it knows": the rule files its tool loaded on its folder path (with where
                                       each lives), the personal files named and never read, the specs and contracts
                                       it read with when, the skills and Rihma tools it used and its token budget;
                                       "Hand-off context": each key of the newest brief it took, carried and seen,
                                       dropped, or seen but not carried, with "Hand it the missing context", which
                                       opens the nudge composer with the dropped items for the person to send, signed.

   Reading only: the composer sends nothing until the person presses Send. Classes only (swarm.css). */

import { h, icon, chip } from "./core.js";
import { localDateTime } from "./words.js";

const STATE = { carried_seen: ["good", "check-circle", "carried and seen"], dropped: ["serious", "x-circle", "carried but dropped"],
  seen_not_carried: ["info", "eye", "seen, not in the brief"] };

function list(rows, none, each) {
  return rows && rows.length ? h("ul", { class: "plain small sw-known-l" }, rows.map(each)) : h("p", { class: "muted small" }, none);
}

function knows(k) {
  const b = k.budget || {};
  return h("section", { class: "td-sec sw-known", "data-control": "swarm_known", "aria-labelledby": "sw-known-h" },
    h("h3", { class: "td-sec-h", id: "sw-known-h" }, icon("book"), h("span", null, "What it knows")),
    k.said ? h("p", { class: "small" }, k.said) : null,
    h("h4", { class: "sw-known-t" }, "Rules it loaded"),
    k.rules_why ? h("p", { class: "muted small" }, "Not read: " + k.rules_why + ".")
      : list(k.rules, "No rule file on its folder path that its tool reads.", (r) => h("li", { class: "mono" },
        h("span", { "data-ud": "" }, r.path), r.why ? h("span", { class: "muted" }, " · " + r.why) : null, r.rihmasto ? h("span", { class: "muted" }, " · " + r.rihmasto) : null)),
    (k.personal || []).length ? h("p", { class: "small muted" }, icon("eye"), " Its own files, personal, never read: ",
      k.personal.map((p) => h("span", { class: "mono" }, p.path + " ")), "(Rihmasto names them and never opens them)") : null,
    h("h4", { class: "sw-known-t" }, "Specs and contracts it read"),
    list(k.specs, "None in its recent work.", (s) => h("li", { class: "mono" }, h("span", { "data-ud": "" }, s.path),
      h("span", { class: "muted" }, " · first read " + (s.first_at ? localDateTime(s.first_at) : "at an unknown time") + (s.tool ? " (" + s.tool + ")" : "")))),
    h("h4", { class: "sw-known-t" }, "Skills and Rihma tools"),
    (k.skills || []).length || (k.mcp_tools || []).length
      ? h("p", { class: "small" }, (k.skills || []).map((s) => chip("neutral", "sparkles", s)), (k.mcp_tools || []).map((t) => chip("info", "plug", t)))
      : h("p", { class: "muted small" }, "None used in its recent work."),
    h("h4", { class: "sw-known-t" }, "Token budget"),
    h("p", { class: "small" }, b.tokens ? Number(b.tokens).toLocaleString("en-US") + " tokens in context" + (b.window ? " of " + Number(b.window).toLocaleString("en-US") + " (" + b.pct + "%)" : "; its window is not known") : "Not read: no turn with a token count."));
}

function missingText(diff) {
  const keys = diff.dropped || [];
  return "From " + diff.handoff + ", these did not reach your work yet: " + keys.join(", ") +
    ". Read them (the criteria in contract/contract.json, the convention files) and say in the agent channel how you will cover each.";
}

function handoffSection(diff, d, pid, A, again) {
  const s = d.session || {};
  if (!diff || !diff.handoff) {
    return h("section", { class: "td-sec sw-handctx" }, h("h3", { class: "td-sec-h" }, icon("arrow-right"), h("span", null, "Hand-off context")),
      h("p", { class: "muted small" }, (diff && diff.said) || "No hand-off reached this session."));
  }
  const give = (diff.dropped || []).length ? h("button", { type: "button", class: "btn small primary", "data-key": "sw-known-missing", "data-control": "swarm_nudge",
    onclick: () => A.openNudge(pid, { to: s.harness, session: String(s.id).slice(0, 8), label: A.laneWord(d.lane || s.harness), reach: d.reach, kind: "instruct",
      text: missingText(diff), refs: { handoff: diff.handoff } }, again) }, icon("send"), h("span", { class: "lbl" }, "Hand it the missing context")) : null;
  return h("section", { class: "td-sec sw-handctx", "aria-labelledby": "sw-handctx-h" },
    h("h3", { class: "td-sec-h", id: "sw-handctx-h" }, icon("arrow-right"), h("span", null, "Hand-off context")),
    h("p", { class: "small" }, diff.said, diff.inferred ? h("span", { class: "muted" }, " (it took it by inference: it started right after the brief was copied)") : null),
    h("div", { class: "tbl" }, h("table", null, h("caption", { class: "vh" }, "What the brief carried and what the session took in"),
      h("thead", null, h("tr", null, h("th", { scope: "col" }, "Item"), h("th", { scope: "col" }, "Kind"), h("th", { scope: "col" }, "State"))),
      h("tbody", null, (diff.rows || []).map((r) => {
        const [tone, ic, word] = STATE[r.state] || ["neutral", "info", r.state];
        return h("tr", null, h("th", { scope: "row", class: "mono" }, r.key), h("td", { "data-label": "Kind" }, r.kind), h("td", { "data-label": "State" }, chip(tone, ic, word)));
      })))),
    give ? h("div", { class: "btns" }, give) : null);
}

export function knownSections(d, pid, A, again) {
  if (!d.known && !d.handoff_diff) return [];
  return [d.known ? knows(d.known) : null, handoffSection(d.handoff_diff, d, pid, A, again)];
}
