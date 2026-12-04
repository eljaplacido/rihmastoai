/* Product: the product owner's view (FR-ROL1-AC-2, AC-3; kernel/product_view.py, kernel/link_suggest.py).
   A project view (#/p/<pid>/product, in Now, where a product owner lands). Goals (the project's own, then each goal
   an epic names), the epics under each (the canon's and the project's own) and the requirements under each with
   their acceptance state; each level rolled up from its criteria: verified, held out, claimed, failing, and not
   measured said as such, never a 0. Beside it, what waits on the product owner (an epic ready to accept, one that
   does not qualify, the cards they decide), the backlog order, and suggested links: an epic for each requirement or
   own item under none, with its confidence and why, and Link for a business owner or product owner, signed through
   the epic's own route. A canon epic carries the Board's Accept (and Reopen once accepted) for its owners. Ask Rihma
   answers "how are we doing against our goals?" and "suggest links" the same way. */

import { S, h, fill, icon, chip, api, enc, button, say, act, needPerson, signed, mayAct, empty, plural } from "./core.js";
import { datum, emptyState } from "./words.js";
import { acceptBits } from "./epics_own.js";   // Accept an epic here as on the Board's Epics (FR-S2-AC-6)

const TONE = { verified: "good", held_out: "good", claimed: "info", failing: "critical", not_measured: "nm" };
// Laid out through the CSSOM (the strict CSP allows no style attribute): goals beside the side column where there is room.
const GRID = { display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 360px), 1fr))", gap: "12px", alignItems: "start" };
const WORD = { verified: "verified", held_out: "held out", claimed: "claimed", failing: "failing", not_measured: "not measured" };

function rollUp(x, key) {
  if (!x.measured) return h("span", { class: "chips pv-roll", "data-key": key }, chip("nm", "dashed", "Not measured"));
  return h("span", { class: "chips pv-roll", "data-key": key },
    Object.keys(WORD).filter((k) => x.counts[k]).map((k) => chip(TONE[k], null, x.counts[k] + " " + WORD[k])), " of " + plural(x.total, "criterion", "criteria"));
}

function reqEl(r) {
  return h("li", { class: "pv-req", "data-req": r.id }, h("b", { class: "mono" }, r.id), " ", datum(r.statement || ""), " ",
    chip(TONE[r.state] || "neutral", null, WORD[r.state] || r.state),
    r.next_task ? h("span", { class: "muted small" }, " · next: " + r.next_task.id + " (" + String(r.next_task.lane).replace("_", " ") + ")") : null);
}

function epicEl(pid, e, again) {
  const own = e.source === "own";
  return h("li", { class: "pv-epic", "data-epic": e.id },
    h("p", null, h("span", { class: "mono" }, own ? e.id.replace(/^own:/, "") : e.id), " ", h("b", null, datum(e.title)), " ",
      own ? chip("neutral", "list", "The project's own") : null, " ", rollUp(e, "pv-roll:" + e.id)),
    own ? null : acceptBits(pid, e, again),
    e.requirements.length ? h("ul", { class: "plain pv-reqs" }, e.requirements.map(reqEl)) : h("p", { class: "muted small" }, "No requirement under it yet."));
}

function goalEl(pid, g, again) {
  return h("section", { class: "card pv-goal", "data-goal": g.id, "aria-labelledby": "pv-h-" + g.id },
    h("header", { class: "card-head" }, h("span", { class: "card-ic" }, icon("flag")),
      h("h3", { class: "card-t", id: "pv-h-" + g.id }, datum(g.text)), h("span", { class: "card-tools" }, rollUp(g, "pv-roll:" + g.id))),
    g.measured ? null : h("p", { class: "small muted" }, datum(g.why + ".")),
    g.epics.length ? h("ul", { class: "plain pv-epics" }, g.epics.map((e) => epicEl(pid, e, again))) : h("p", { class: "muted small" }, "No epic serves this goal yet."));
}

function waitsEl(v) {
  if (!v.waits.length) return h("p", { class: "small" }, chip("good", "check-circle", "Nothing waits on the product owner now"));
  return h("ul", { class: "plain pv-waits", "data-key": "pv-waits" }, v.waits.map((w) => h("li", null,
    h("a", { href: w.route, "data-key": "pv-wait:" + w.id }, w.id), " ", datum(w.what))));
}

function backlogEl(v) {
  if (!v.backlog.length) return h("p", { class: "small muted" }, "Every requirement is verified: nothing left in the backlog.");
  return h("ol", { class: "pv-backlog", "data-key": "pv-backlog" }, v.backlog.slice(0, 20).map((b) => h("li", { "data-req": b.id },
    h("b", { class: "mono" }, b.id), " ", datum(b.statement || ""), " ", chip(TONE[b.state] || "neutral", null, WORD[b.state] || b.state),
    h("span", { class: "muted small" }, (b.priority ? " · " + b.priority : "") + (b.epic ? " · " + b.epic : " · under no epic")))));
}

function suggestionEl(pid, s, may, again) {
  const go = may && s.propose ? button("Link", { icon: "check", kind: "small human", key: "pv-link:" + s.item.id, "data-control": "link_suggest_accept",
    onclick: (ev) => act(ev.currentTarget.parentNode, async () => {
      if (!needPerson()) return;
      await api("POST", "/api/projects/" + enc(pid) + "/epics/" + enc(s.epic), Object.assign({ requirements: s.propose.args.requirements }, signed()));
      say("Put " + s.item.requirement + " under " + s.epic + ", signed by " + S.person.trim() + ".", "good");
      again();
    }) }) : null;
  return h("li", { class: "pv-sug", "data-item": s.item.id },
    h("p", null, h("b", { "data-ud": "" }, datum(s.item.title)), " → ", h("span", { class: "mono" }, s.epic), " ", datum(s.epic_title), " ",
      chip(s.confidence === "high" ? "good" : s.confidence === "medium" ? "info" : "neutral", null, s.confidence + " (" + s.score + ")")),
    h("p", { class: "small muted" }, datum(s.why + "."), s.no_op ? " " + s.no_op + "." : ""), go);
}

function suggestionsEl(pid, sg, again) {
  if (!sg.measured) return emptyState("product_links", null, { icon: "link" });
  if (!sg.suggestions.length) return h("p", { class: "small muted" }, "Nothing under no epic is close enough to one to suggest.");
  const may = mayAct(sg.deciders);
  return h("ul", { class: "plain pv-sugs", "data-key": "pv-sugs" }, sg.suggestions.map((s) => suggestionEl(pid, s, may, again)));
}

async function draw(box, pid) {
  const again = () => draw(box, pid);
  box.setAttribute("aria-busy", "true");
  const [v, sg] = await Promise.all([api("GET", "/api/projects/" + enc(pid) + "/product"), api("GET", "/api/projects/" + enc(pid) + "/link-suggestions")]);
  box.removeAttribute("aria-busy");
  const side = h("section", { class: "card pv-side", "aria-labelledby": "pv-side-h" },
    h("header", { class: "card-head" }, h("span", { class: "card-ic" }, icon("user")), h("h3", { class: "card-t", id: "pv-side-h" }, "Waits on the product owner")),
    waitsEl(v), h("h4", { class: "dv-sub" }, "Backlog order"), backlogEl(v));
  const links = h("section", { class: "card pv-links", "aria-labelledby": "pv-links-h", "data-control": "link_suggest_accept" },
    h("header", { class: "card-head" }, h("span", { class: "card-ic" }, icon("link")), h("h3", { class: "card-t", id: "pv-links-h" }, "Suggested links")),
    suggestionsEl(pid, sg, again));
  const goals = v.goals.filter((g) => g.epics.length || g.source === "canon");
  fill(box, h("p", { class: "small", "data-key": "pv-total" }, "All criteria: ", rollUp(v.roll_up, "pv-roll:all")),
    h("div", { class: "pv-grid", style: GRID, "data-control": "product_view" }, h("div", { class: "pv-goals" }, goals.map((g) => goalEl(pid, g, again)),
      v.unlinked.length ? h("details", { class: "pv-loose" }, h("summary", null, plural(v.unlinked.length, "requirement") + " serve no goal yet (under no epic)"),
        h("ul", { class: "plain pv-reqs" }, v.unlinked.map(reqEl))) : null),
    h("div", { class: "pv-aside" }, side, links)));
}

export function render(p) {
  const pid = p.meta.id;
  const box = h("div", { class: "pv-view", "data-control": "product_view" }, h("p", { class: "muted" }, "Reading the goals and epics…"));
  draw(box, pid).catch((e) => { box.removeAttribute("aria-busy"); fill(box, empty("alert", e.message)); });
  return box;
}
