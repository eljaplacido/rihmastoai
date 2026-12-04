/* Clarity by view (kernel/view_rubric.py, FR-CLR1): every view of the cockpit scored against seven criteria (its
   purpose said, something to do, an empty state in words, its scope, not measured never 0, Ask Rihma by rule, a
   guide). The card lists the views that miss one, least clear first, with the one next step for each, and Ask Rihma
   files a view's gaps as feedback. On Insights for the developer and the AI architect (or one holding every
   persona). Read only; CSP-safe. */

import { h, fill, api, chip, button, card, S, everything, plural } from "./core.js";
import { openAssistant, send as askRihma } from "./assistant.js";

const FOR = ["developer", "ai_architect"];
const SHOWN = 8;

export function clarityCard() {
  if (!everything() && !FOR.includes(S.persona)) return null;
  const holder = h("div", { "data-key": "view-clarity" });
  api("GET", "/api/views/clarity").then((d) => {
    if (!holder.isConnected) return;
    const rows = (d.views || []).filter((r) => r.missing.length);
    fill(holder, card({ title: "Clarity by view", icon: "eye", id: "clarity-card",
      info: "Each view scored against seven criteria, read from the cockpit's own files: its purpose said for a person, something to do, an empty state in words, platform-wide or this project's said, not measured never 0, Ask Rihma by rule, and a guide. Platform-wide." },
    rows.length ? h("ul", { class: "plain small" }, rows.slice(0, SHOWN).map((r) => h("li", { "data-key": "clarity:" + r.view },
      chip(r.score >= 6 ? "info" : "warning", null, r.score + "/7"), " ", h("b", null, r.label), ": ",
      h("span", { class: "muted" }, "misses " + r.missing.map((k) => k + " (" + d.criteria[k] + ")").join(", ") + ". "),
      h("span", null, "Next: " + r.fix + " "),
      button("Ask Rihma", { icon: "sparkles", kind: "tiny quiet", key: "clarity-ask:" + r.view, "data-control": "view_clarity",
        onclick: () => { openAssistant(); askRihma("How clear is the " + r.label + " view?"); } }))))
      : h("p", { class: "small muted" }, "Every view meets all seven criteria."),
    rows.length > SHOWN ? h("p", { class: "small muted" }, plural(rows.length - SHOWN, "more view") + ": python tools/view_rubric.py lists them all.") : null));
  }).catch(() => fill(holder));
  return holder;
}
