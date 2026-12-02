/* "Waiting on you" on a project's Overview (FR-SWO1): read from the one source Decide what matters reads
   (GET /api/decide?project=<pid>, kernel/decide_queue.py), so it never says "Nothing needs you right now" while Decide
   lists an ask, an action or a card as yours. Each row opens where it is decided; the counts under it are Decide's.
   Proposals read from the project's own plans are counted apart, as Decide counts them. CSP-safe. */

import { S, h, fill, api, enc, link, plural, personaLabel, inboxPersona } from "./core.js";
import { datum } from "./words.js";
import { isArchived } from "./archived.js";

const SHOWN = 6;
const VERB = { card: "decide", action: "decide", ask: "answer", assumption: "confirm" };

function row(i) {
  return h("li", { "data-key": "wt:" + i.key, "data-source": i.source },
    h("a", { href: i.href }, i.ref), " ",
    h("span", { class: "muted small" }, (VERB[i.source] || "open") + (i.wait_h !== null ? ", waited " + i.wait_said : "") + ": "),
    datum(i.title || i.why || ""));
}

function paint(box, pid, q, cards) {
  const mine = (q.items || []).filter((i) => i.yours && i.source !== "repo");
  // each proposal once, as Decide's "From its own plans" counts them: a row there holds many (FR-SWO1)
  const plans = (q.stats || {}).repo || 0;
  fill(box, h("h3", { class: "label-h" }, "Waiting on you as " + personaLabel(S.persona)),
    mine.length ? h("ul", { class: "plain" }, mine.slice(0, SHOWN).map(row))
      : h("p", { class: "muted" }, "Nothing needs you right now."),
    mine.length > SHOWN ? h("p", { class: "small muted" }, (mine.length - SHOWN) + " more in Decide what matters.") : null,
    plans ? h("p", { class: "small muted" }, plural(plans, "proposal") + " from its own plans wait too.") : null,
    h("p", null, h("a", { href: link(pid, "triage") }, "Decide what matters (" + mine.length + ")"),
      " · ", h("a", { href: link(pid, "inbox") }, "Open the Inbox (" + cards + ")")));
}

export function waitingPanel(pid, inbox) {
  const box = h("div", { class: "panel", "data-panel": "waiting" },
    h("h3", { class: "label-h" }, "Waiting on you as " + personaLabel(S.persona)), h("p", { class: "muted small" }, "Reading what waits…"));
  if (isArchived(pid)) {     // read-only: nothing here can be decided until it is restored
    fill(box, h("h3", { class: "label-h" }, "Waiting on you"), h("p", { class: "muted" }, "Nothing: it is archived, so what is open here is decided once a person restores it."));
    return box;
  }
  const who = inboxPersona();
  api("GET", "/api/decide?project=" + enc(pid) + (who === "*" ? "" : "&persona=" + enc(who)))
    .then((q) => paint(box, pid, q, inbox.cards.length))
    .catch((e) => fill(box, h("h3", { class: "label-h" }, "Waiting on you"), h("p", { class: "muted small" }, "What waits could not be read: " + e.message)));
  return box;
}
