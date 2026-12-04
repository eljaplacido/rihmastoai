/* An Inbox card that says what it wants (FR-UXO1). The owner: "Inbox is very unclear, it's not clear where it's
   asking for comments."

   A card leads with one plain line, "Decide: <what, in plain words>: <its choices>". The choices are clear
   options, each with a one-line meaning; nothing is chosen for the person. Once they pick one, "Why? (optional,
   saved with your decision)" opens with Confirm; the reason is part of the decision. Commenting is separate and
   secondary ("Add a comment": it decides nothing). The card's ids, refs and the record's own wording are folded
   under Details. Used by a project's Inbox (project.js) and the Inbox across projects (screens.js). */

import { S, h, fill, icon, chip, needPerson, fmtAt, personaLabel, KIND_LABEL, VERDICT_LABEL, ago, link, button, api, say, signed, enc } from "./core.js";
import { meaning, technical, word, plainCard, cardTitle, pick } from "./words.js";
import { openAssistant, send as askRihma } from "./assistant.js";
import { pjdLine } from "./judgement_card.js";   // producer, judges, decider and Ask a viewpoint (FR-JDG1)

// Viewpoints (lenses) a decision may touch even when that person does not own the project.
const LENS_HINTS = [
  ["customer", "Customer", /\b(customer|user|ux|ui|onboard|checkout|notif|email|message|feedback|beta|experience)\b/i],
  ["business", "Business", /\b(price|pricing|billing|sales|revenue|contract|cost|budget|sla|roadmap|scope|launch)\b/i],
  ["data", "Data", /\b(data|schema|database|sql|table|migration|export|import|analytics|dataset|pii|retention|sync)\b/i],
  ["security", "Security", /\b(auth|token|secret|key|password|oauth|sso|permission|role|encrypt|webhook|public|cve)\b/i],
  ["legal", "Legal & Ethics", /\b(gdpr|privacy|consent|legal|law|licen[cs]e|audit|compliance|policy|terms|ethic|personal)\b/i],
  ["operations", "Operations", /\b(deploy|cloud|docker|ci\/cd|pipeline|monitor|alert|incident|backup|rollback|infra|uptime)\b/i],
  ["architecture", "Architecture", /\b(api|mcp|agent|model|prompt|refactor|module|interface|coupling|dependency|sdk)\b/i],
];

function lensesStrip(c, pid) {
  const txt = [c.title, c.plain, c.body, (c.payload || {}).text].filter(Boolean).join(" ");
  const touched = LENS_HINTS.filter(([, , rx]) => rx.test(txt));
  const labels = touched.map(([, lbl]) => lbl);
  const devil = button(pick("Challenge this choice (Ask Rihma)", "Devil's Advocate (Ask Rihma)"), {
    icon: "sparkles", kind: "tiny quiet", key: (c.id || "card") + ":devil",
    onclick: () => {
      openAssistant();
      askRihma("[UI focus · Judgement check · " + (c.id || "decision") + "] Play Devil's Advocate on \""
        + (c.plain || c.title || "this decision") + "\". "
        + (labels.length ? "Viewpoints touched: " + labels.join(", ") + ". " : "")
        + "What hidden risk, missing viewpoint, or unintended consequence could we overlook if we approve this right now?");
    },
  });
  const invite = pid ? h("a", { class: "btn tiny quiet", href: link(pid, "loop") }, icon("users"),
    pick("Ask another viewpoint", "Pull in a lens")) : null;
  const endorseBtn = (pid && c.id) ? button(pick("Endorse from my viewpoint", "Endorse with lens"), {
    icon: "check-circle", kind: "tiny quiet", key: c.id + ":endorse", control: "quorum_endorse",
    onclick: async () => {
      if (!needPerson()) return;
      const lensId = (touched[0] && touched[0][0]) || "customer";
      try {
        const st = await api("POST", "/api/projects/" + enc(pid) + "/cards/" + enc(c.id) + "/endorse",
          Object.assign({ lens: lensId, verdict: "approve" }, signed()));
        say("Endorsed " + c.id + " (" + lensId + "): " + st.summary, "good");
        heldLine(c, pid, held, endorseBtn);
      } catch (e) {
        say(e.message, "warning");
      }
    },
  }) : null;
  const held = h("p", { class: "dc-held small", "data-key": (c.id || "") + ":held", "data-control": "decision_held", hidden: true });
  heldLine(c, pid, held, endorseBtn);
  return h("div", { class: "lens-strip", "data-key": "lenses:" + (c.id || "") }, held,
    touched.length ? h("span", { class: "small muted" }, pick("Viewpoints touched:", "Lenses touched:")) : null,
    touched.map(([, lbl]) => chip("neutral", "eye", lbl)),
    devil, invite, pjdLine(c, pid));
}

// Held by the project's quorum (FR-QRM1): what approving it still needs, read for the person choosing.
const HELD_KINDS = new Set(["change", "enforcement", "road", "deploy_gate", "approval", "validation"]);
function heldLine(c, pid, el, endorseBtn) {
  if (!pid || !c.id || !HELD_KINDS.has(c.kind)) return;
  api("GET", "/api/projects/" + enc(pid) + "/cards/" + enc(c.id) + "/held" + (S.person ? "?person=" + enc(S.person) : ""))
    .then((st) => { el.hidden = !st.held; if (st.held) fill(el, icon("pause"), " ", st.said, " ", endorseBtn); else fill(el); })
    .catch(() => { el.hidden = true; });
}

// A reason the kernel asks for: parking or rejecting a need is said to the person who raised it.
const REASON_NEEDED = new Set(["concept.park", "concept.reject", "approval.reject"]);
// Approving a blocking enforcement card is an override: its reason is recorded with it (kernel/canon.py, FR-ENF2).
const reasonNeeded = (c, v) => REASON_NEEDED.has(c.kind + "." + v) || (c.kind === "enforcement" && v === "approve" && !!c.blocking);

// "Decide: <what>": the choices are the buttons below, so the line does not list them; where the request came
// from ("From the website chat") is a small tag beside it.
export function decideLine(c) {
  const from = cardTitle(c.title).from;
  return h("span", { class: "dl" }, h("span", { class: "dl-k" }, "Decide:"), " ", plainCard(c),
    from ? [" ", h("span", { class: "chip neutral src-tag" }, from)] : null);
}

// The card's technical facts, folded: its id and kind, the record's own title, refs and who may decide.
export function details(c, extra) {
  const refs = Object.entries(c.refs || {}).map(([k, v]) => h("div", null, h("dt", null, k), h("dd", { class: "mono" }, Array.isArray(v) ? v.join(", ") : String(v))));
  return h("details", { class: "card-details" + (technical() ? " tech" : "") },
    h("summary", null, word("details")),
    h("dl", { class: "kv tight" },
      h("div", null, h("dt", null, "card"), h("dd", { class: "mono" }, c.id + " · " + (KIND_LABEL[c.kind] || c.kind))),
      c.plain && c.title && c.plain !== c.title ? h("div", null, h("dt", null, "recorded as"), h("dd", null, cardTitle(c.title).text)) : null,
      h("div", null, h("dt", null, "opened"), h("dd", null, fmtAt(c.created))),
      h("div", null, h("dt", null, "who may decide"), h("dd", null, (c.deciders || []).map(personaLabel).join(", "))),
      refs),
    extra || null);
}

export function cardTop(c, idAttr, opts) {
  const o = opts || {};
  return [
    h("div", { class: "hd" }, h("span", { class: "dec-ic" }, icon(o.icon || "inbox")), h("span", { class: "label" }, KIND_LABEL[c.kind] || c.kind),
      technical() ? h("span", { class: "mono muted small" }, c.id) : null,
      o.project || null,
      c.blocking ? chip("warning", "alert", technical() ? "Blocking" : "Holds work up") : null,
      h("span", { class: "muted small ib-age" }, icon("clock"), ago(c.created))),
    h("h3", { class: "card-t decide-t", id: idAttr }, decideLine(c)),
  ];
}

/* The choices, then (once one is picked) Why and Confirm. ``key`` prefixes every data-key (the card's id in a
   project, project and id across projects); ``reasonId`` is the reason field's id; ``draft`` keeps what was typed
   across a re-render; ``decide(verdict, reason)`` makes the signed write and returns once it is done. */
export function decideBlock(c, opts) {
  const o = opts || {};
  const key = o.key || c.id;
  let chosen = null;
  const reason = h("textarea", { id: o.reasonId || "reason-" + key, rows: "2", "data-key": key + ":reason", maxlength: "2000" });
  if (o.draft) {
    reason.value = o.draft.get() || "";
    reason.addEventListener("input", () => o.draft.set(reason.value));
  }
  const whyLabel = h("label", { for: reason.id });
  const confirm = h("button", { type: "button", class: "btn primary human", "data-key": key + ":confirm", "data-control": "decide" });
  const change = h("button", { type: "button", class: "btn quiet", "data-key": key + ":unpick" }, "Change my choice");
  const why = h("div", { class: "why-box", hidden: true }, h("div", { class: "field" }, whyLabel, reason), h("div", { class: "btns" }, confirm, change));
  const radios = (c.verdicts || []).map((v) => {
    const b = h("button", { type: "button", role: "radio", "aria-checked": "false", class: "dc-opt", "data-key": key + ":" + v, "data-control": "decide" },
      h("b", null, VERDICT_LABEL[v] || v), meaning(c.kind, v) ? h("span", { class: "dc-m" }, meaning(c.kind, v)) : null);
    b.addEventListener("click", () => pick(v));
    return b;
  });
  const group = h("div", { class: "dc-opts", role: "radiogroup", "aria-label": "Your choice on " + (c.plain || c.title) }, radios);
  group.addEventListener("keydown", (e) => {
    const step = e.key === "ArrowDown" || e.key === "ArrowRight" ? 1 : e.key === "ArrowUp" || e.key === "ArrowLeft" ? -1 : 0;
    const i = radios.indexOf(document.activeElement);
    if (!step || i < 0) return;
    e.preventDefault();
    radios[(i + step + radios.length) % radios.length].focus();
  });
  function pick(v) {
    chosen = v;
    radios.forEach((r) => r.setAttribute("aria-checked", String(r.dataset.key === key + ":" + v)));
    const needed = reasonNeeded(c, v);
    whyLabel.textContent = needed ? "Why? (needed: it is saved with your decision and told to who asked)" : "Why? (optional, saved with your decision)";
    confirm.textContent = "Confirm: " + (VERDICT_LABEL[v] || v);
    why.hidden = false;
    reason.focus();
  }
  change.addEventListener("click", () => {
    chosen = null;
    radios.forEach((r) => r.setAttribute("aria-checked", "false"));
    why.hidden = true;
    if (radios[0]) radios[0].focus();
  });
  confirm.addEventListener("click", async () => {
    if (!chosen) return;
    if (reasonNeeded(c, chosen) && !reason.value.trim()) { reason.focus(); reason.setAttribute("aria-invalid", "true"); return; }
    if (!needPerson()) return;
    await o.decide(chosen, reason.value.trim(), confirm);
  });
  const pid = o.pid || c.project || (S.route && S.route.pid) || (S.project && S.project.meta && S.project.meta.id) || null;
  return h("div", { class: "decide decide2" }, lensesStrip(c, pid), h("p", { class: "dc-h" }, technical() ? "Verdict" : "Your choice"), group, why);
}

// "Add a comment": secondary, separate from the decision, and says it decides nothing.
export function commentRow(onclick, count) {
  const b = h("button", { type: "button", class: "btn tiny quiet comment-btn", "data-control": "comment" },
    icon("comment"), h("span", null, count ? "Comments (" + count + ")" : "Add a comment"));
  b.addEventListener("click", onclick);
  return h("div", { class: "card-foot" }, b, h("span", { class: "muted small" }, "Comments are saved but do not count as a decision."));
}
