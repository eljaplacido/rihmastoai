/* Producer, judges and decider (FR-JDG1; kernel/judgement.py, kernel/judgement_roles.py, kernel/quorum.py).

   - judgementCard(pid): "Judgement quality" at the head of Insights for the business owner, product owner and
     compliance lenses (and under All figures): whether decisions are judged or rubber-stamped, and the open
     decisions that miss a viewpoint, each opening its card on Decide. Ask Rihma answers the same by rule.
   - pjdLine(c, pid): on a decision card, who produced it, which viewpoints judged it and which are missing, and who
     decides; "Ask a viewpoint" endorses it from a viewpoint the person holds (signed), or says whose it is. A solo
     home is told no approval is needed. Classes only (insights.css). */

import { h, icon, api, button, chip, enc, card, say, signed, needPerson, mayAct, fill, AuthError } from "./core.js";
import { pick } from "./words.js";
import { openAssistant, send as askRihma } from "./assistant.js";

export const JUDGEMENT_LENSES = ["business_owner", "product_owner", "compliance"];

export function judgementCard(pid) {
  const holder = h("div", { class: "jg-holder", "data-key": "judgement-card", "data-control": "judgement_card" });
  const url = pid ? "/api/projects/" + enc(pid) + "/judgement" : "/api/judgement";
  api("GET", url).then((data) => {
    if (!holder.isConnected) return;
    const q = data.quality || {};
    const tone = q.risk === "high" ? "critical" : q.risk === "watch" ? "warning" : q.risk === "healthy" ? "good" : "neutral";
    const word0 = q.risk === "high" ? "Rubber-stamp risk" : q.risk === "watch" ? "Watch closely" : q.risk === "healthy" ? "Substantive" : "Building history";
    const openLenses = (data.open_lenses || []).filter((o) => (o.missing || []).length).slice(0, 4);
    fill(holder, card({
      title: pick("Decision quality & viewpoints", "Judgement quality & missing lenses"), icon: "eye", id: "ins-judgement",
      tools: [chip(tone, q.risk === "healthy" ? "check-circle" : "alert", word0),
        button("Ask Rihma", { icon: "sparkles", kind: "small", key: "jg-ask", onclick: () => {
          openAssistant(); askRihma("Are we rubber-stamping decisions, and which viewpoints are missing?"); } })],
    },
    h("p", null, q.headline || "Judgement quality is tracked as decisions are recorded."),
    q.recommendation ? h("p", { class: "muted small" }, q.recommendation) : null,
    q.measured ? h("div", { class: "mdl-chips" },
      chip("neutral", null, q.decided_total + " decided"),
      chip("neutral", null, q.rejection_rate_pct + "% revised/rejected"),
      chip(q.fast_rate_pct >= 50 ? "warning" : "neutral", "clock", q.fast_rate_pct + "% approved under 60s without note"))
      : chip("nm", "dashed", "not measured: no decision recorded yet"),
    openLenses.length ? h("div", { class: "jg-open" },
      h("p", { class: "small muted" }, "Open decisions that miss a viewpoint:"),
      h("ul", { class: "plain" }, openLenses.map((it) => h("li", { class: "small" },
        h("a", { href: "#/p/" + enc(it.project) + "/inbox?card=" + enc(it.card), "data-ud": "" }, it.card + " " + it.title), " ",
        (it.missing || []).map((m) => chip("warning", "eye", "Missing: " + m.label)))))) : null));
  }).catch(() => {});
  return holder;
}

function endorse(pid, cid, lens, done) {
  if (!needPerson()) return;
  api("POST", "/api/projects/" + enc(pid) + "/cards/" + enc(cid) + "/endorse", Object.assign({ lens, verdict: "approve" }, signed()))
    .then((st) => { say("Endorsed " + cid + " from the " + lens + " viewpoint: " + st.summary, "good"); done(); })
    .catch((e) => say("Not endorsed: " + e.message, "warning"));
}

export function pjdLine(c, pid) {
  const box = h("div", { class: "jg-pjd", "data-key": "pjd:" + (c.id || "") });
  if (!pid || !c.id) return box;
  const paint = () => api("GET", "/api/projects/" + enc(pid) + "/judgement/pjd?card=" + enc(c.id)).then((d) => {
    const j = d.judges;
    const views = j.viewpoints || [];
    const mine = views.filter((v) => j.missing.includes(v.id) && mayAct(v.personas));
    const ask = mine.length
      ? button("Endorse as " + mine[0].label, { icon: "check-circle", kind: "tiny quiet", key: c.id + ":viewpoint",
        "data-control": "quorum_endorse", onclick: () => endorse(pid, c.id, mine[0].id, paint) })
      : button("Ask a viewpoint", { icon: "users", kind: "tiny quiet", key: c.id + ":viewpoint",
        "data-control": "quorum_endorse", onclick: () => {
          const whose = views.find((v) => j.missing.includes(v.id));
          say(whose ? "The " + whose.label + " viewpoint is for " + whose.personas.join(" or ").replace(/_/g, " ") + ": ask one of them, or switch persona."
            : "Every viewpoint this decision touches has judged it.", "info");
        } });
    fill(box, h("p", { class: "small", "data-ud": "" }, icon("users"), " " + d.line),
      mine.length ? h("p", { class: "small muted" }, pick("You review from the ", "You judge from the ") + mine[0].label + " viewpoint: " + mine[0].question) : null, ask);
  }).catch((e) => { if (!(e instanceof AuthError)) fill(box, h("p", { class: "small muted" }, "Who produced and judged it could not be read.")); });
  paint();
  return box;
}
