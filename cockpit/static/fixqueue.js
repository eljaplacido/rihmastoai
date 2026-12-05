/* Your fix queue (FR-FIX1-AC-9; kernel/fix_queue.py, GET /api/fixes/queue): every suggested fix ranked by impact
   (its priority, how many projects it reaches and how busy they are), grouped "Set up measurement" or "Fix in the
   project". The lens's own fixes first; the others say who confirms them. Apply opens the same signed confirmation
   as Rihma suggests (fixes.js). Ask Rihma answers "what should I fix first as <role>?" from the same queue. */

import { S, h, icon, api, button, chip, enc, fill, plural, mayAct, mayChoose, nav, AuthError } from "./core.js";
import { confirmFix } from "./fixes.js";
import { openAssistant, send as askRihma } from "./assistant.js";

const SHOWN = 10;
const WORD = { business_owner: "business owner", product_owner: "product owner", end_user: "tester", it: "IT",
  ai_architect: "AI architect" };
const word = (p) => WORD[p] || String(p || "").replace(/_/g, " ");

function row(r, pid, repaint) {
  const pids = pid ? [pid] : (r.critical ? (r.projects || []).slice(0, 1) : r.projects || []);
  const whose = r.yours ? chip("good", "user", "yours") : chip("neutral", "users", "for " + r.may_confirm.map(word).join(" or "));
  const pTone = r.priority === "P1" ? "critical" : r.priority === "P2" ? "warning" : "neutral";
  const areaChip = r.area ? chip("neutral", null, r.area) : null;
  const prioChip = r.priority ? chip(pTone, r.priority === "P1" ? "alert" : null, r.priority) : null;
  const to = (r.may_confirm || []).find((p) => (S.personas || []).some((x) => x.id === p));
  const action = r.yours && (!r.may_confirm.length || mayAct(r.may_confirm))
    ? button("Apply", { icon: "sparkles", kind: "tiny primary", key: "fq-apply:" + r.id, control: "fixes_apply",
      onclick: () => confirmFix(r, pids, repaint) })
    : !r.yours
      ? (mayChoose() && to
        ? button("Switch to " + word(to), { icon: "user", kind: "tiny quiet", key: "fq-switch:" + r.id,
          onclick: () => nav.setPersona(to) })
        : button("Ask Rihma", { icon: "sparkles", kind: "tiny quiet", key: "fq-ask:" + r.id,
          onclick: () => { openAssistant(); askRihma("How do I get \"" + r.title + "\" confirmed?"); } }))
      : null;
  return h("li", { class: "fq-row" + (r.yours ? " mine" : ""), "data-fix": r.id },
    h("span", { class: "fq-rank" }, String(r.rank)),
    h("span", { class: "fq-t", "data-ud": "" }, r.title, h("small", { class: "muted" }, " · " + plural((r.projects || []).length, "project"))),
    areaChip, prioChip,
    h("span", { class: "fq-imp" }, h("span", { class: "fq-bar", "data-impact": String(r.impact) }, h("span", { class: "fq-fill w" + Math.round(r.impact / 10) })),
      h("small", null, " " + r.impact_said)),
    whose, action);
}

export function fixQueuePanel(pid, lens) {
  const box = h("section", { class: "card fq", "data-control": "fix_queue", "aria-labelledby": "fq-h" }, h("p", { class: "muted" }, "Reading the fixes…"));
  const paint = () => api("GET", "/api/fixes/queue?persona=" + enc(lens) + (pid ? "&project=" + enc(pid) : "")).then((q) => {
    const head = h("header", { class: "card-head" }, h("h3", { class: "card-t", id: "fq-h" }, icon("list"), " Fix queue · " + word(lens)),
      h("span", { class: "card-tools" }, chip("neutral", null, plural(q.mine, "yours", "yours")), q.others ? chip("neutral", "users", q.others + " for others") : null,
        button("Ask Rihma", { icon: "sparkles", kind: "small", key: "fq-ask", onclick: () => { openAssistant(); askRihma("What should I fix first as " + word(lens) + "?"); } })));
    if (!q.rows.length) {
      fill(box, head, h("p", { class: "small" }, icon("check-circle"), " " + q.line));
      return;
    }
    const groups = Object.entries(q.groups).map(([g, label]) => {
      const all = q.rows.filter((r) => r.group === g);
      if (!all.length) return null;
      const list = h("ol", { class: "plain fq-list" }, all.slice(0, SHOWN).map((r) => row(r, pid, paint)));
      const more = all.length > SHOWN ? button("Show all " + all.length, { kind: "tiny quiet", key: "fq-more:" + g,
        onclick: (e) => { fill(list, all.map((r) => row(r, pid, paint))); e.currentTarget.remove(); } }) : null;
      return h("div", { class: "fq-group" }, h("h4", { class: "fq-gh" }, label + " (" + q.counts[g] + ")"), list, more);
    });
    fill(box, head, h("p", { class: "small", "data-ud": "" }, q.line), groups);
  }).catch((e) => { if (!(e instanceof AuthError)) fill(box, h("p", { class: "nm-box" }, icon("alert"), " The fix queue could not be read: " + e.message + ".")); });
  paint();
  return box;
}
