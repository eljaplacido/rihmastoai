/* What the team told agents (FR-CTX1-AC-9, kernel/context_knowledge.py), on a project's Context view.
   A card lists the notes given to this project's agents (retired ones said so) and the section the hand-off brief
   carries. "Do the agents know this term?" checks the packs and the records (GET .../context/knowledge/draft) and
   offers "Give it to the agents" with a note drafted from the record that holds it. A note is given (term, text,
   surfaces, with a preview of the brief's section) or retired, each signed with the person and persona
   (POST .../context/knowledge, .../context/knowledge/<K-n>/retire). This project only. CSP-safe: classes only. */

import { h, fill, chip, button, api, enc, empty, card, say, act, signed, needPerson, fmtAt } from "./core.js";

const SURFACES = [["handoff", "The hand-off brief"], ["mcp", "The MCP tools"], ["assistant", "Ask Rihma"]];

function preview(term, text, surfaces) {
  if (!surfaces.includes("handoff")) return "Not in the hand-off brief: " + (surfaces.length ? "only " + surfaces.join(", ") : "no surface") + ".";
  return "## What the team told agents\n\n- **" + (term || "…") + "**: " + (text || "…");
}

function noteRow(pid, n, redraw) {
  const gone = !!n.retired;
  return h("li", { class: "ck-note" + (gone ? " ck-retired" : ""), "data-key": "ck-note:" + n.id },
    h("div", { class: "ck-head" }, h("b", null, n.term), " ",
      gone ? chip("neutral", "dashed", "retired") : chip("good", "check", "given"),
      h("span", { class: "muted small" }, " " + n.id + " · from " + n.source + " · " + (n.surfaces || []).join(", ") + " · by "
        + ((n.by || {}).person || "?") + " " + fmtAt(n.at))),
    h("p", { class: "small", "data-ud": "" }, n.text),
    gone ? h("p", { class: "muted small" }, "Retired by " + n.retired.person + " " + fmtAt(n.retired.at) + (n.retired.reason ? ": " + n.retired.reason : ""))
      : button("Retire", { icon: "x-circle", kind: "small", key: "ck-retire:" + n.id, control: "context_knowledge_retire",
        aria: "Stop giving " + n.term + " to the agents", onclick: (e) => {
          if (!needPerson()) return;
          act(e.currentTarget.closest(".ck-note"), async () => {
            await api("POST", "/api/projects/" + enc(pid) + "/context/knowledge/" + enc(n.id) + "/retire", Object.assign({ reason: "retired on the Context view" }, signed()));
            say(n.id + " is no longer given to the agents; it stays in the records, said retired.", "good");
            redraw();
          });
        } }));
}

function form(pid, redraw) {
  const term = h("input", { class: "inp", maxlength: "120", "aria-label": "The term", placeholder: "The term (the night shift)", "data-key": "ck-term" });
  const text = h("textarea", { class: "inp", maxlength: "1000", rows: "3", "aria-label": "What the agents should know", placeholder: "What it means, in a sentence or two", "data-key": "ck-text" });
  const boxes = SURFACES.map(([id, label]) => h("label", { class: "ck-surface" },
    h("input", { type: "checkbox", value: id, checked: id !== "assistant", "aria-label": label, "data-key": "ck-surface:" + id }), " " + label));
  const pre = h("pre", { class: "cx-pre ck-preview", "aria-live": "polite" });
  const picked = () => boxes.map((b) => b.querySelector("input")).filter((i) => i.checked).map((i) => i.value);
  let source = null;
  const show = () => { pre.textContent = preview(term.value.trim(), text.value.trim(), picked()); };
  [term, text, ...boxes].forEach((x) => x.addEventListener("input", show));
  show();
  const give = button("Give it to the agents", { icon: "send", key: "ck-give", control: "context_knowledge_add", onclick: (e) => {
    if (!needPerson()) return;
    if (!term.value.trim() || !text.value.trim()) { say("Name the term and say what it means first.", "warning"); term.focus(); return; }
    act(e.currentTarget.closest(".ck-form"), async () => {
      const out = await api("POST", "/api/projects/" + enc(pid) + "/context/knowledge",
        Object.assign({ term: term.value.trim(), text: text.value.trim(), surfaces: picked(), source: source || "a person" }, signed()));
      say(out.note.id + ": the agents get “" + out.note.term + "” from now on, this project only.", "good");
      redraw();
    });
  } });
  const fillFrom = (d) => { term.value = d.term || ""; text.value = d.text || ""; source = d.source || null; show(); text.focus(); };
  return { node: h("div", { class: "ck-form", "data-control": "context_knowledge_add" },
    h("h4", null, "Give the agents a piece of knowledge"), term, text, h("div", { class: "ck-surfaces", role: "group", "aria-label": "Who gets it" }, boxes),
    h("p", { class: "muted small" }, "The hand-off brief will carry:"), pre, give), fillFrom };
}

function check(pid, fillFrom) {
  const q = h("input", { class: "inp", maxlength: "120", "aria-label": "A term to check", placeholder: "A term (the night shift)", "data-key": "ck-check-term" });
  const out = h("div", { class: "ck-check-out", "aria-live": "polite" });
  const run = (e) => act(e.currentTarget.closest(".ck-check"), async () => {
    if (!q.value.trim()) { say("Type the term to check first.", "warning"); q.focus(); return; }
    const d = await api("GET", "/api/projects/" + enc(pid) + "/context/knowledge/draft?term=" + enc(q.value.trim()));
    const said = d.in_packs.length ? "Given to: " + d.in_packs.join(", ") + "."
      : d.in_records.length ? "In " + d.in_records.join(", ") + ", but in no agent's pack." : "In no record and no pack: no agent could know it.";
    fill(out, h("p", { class: "small" }, chip(d.in_packs.length ? "good" : "warning", d.in_packs.length ? "check" : "alert", d.in_packs.length ? "known" : "not known"), " " + said),
      d.refused ? h("p", { class: "note warning small" }, d.refused) : null,
      d.text ? h("p", { class: "small muted", "data-ud": "" }, "From " + d.source + ": " + d.text) : null,
      d.in_packs.length || d.refused ? null : button("Give it to the agents", { icon: "send", kind: "small", key: "ck-check-give", control: "context_knowledge_add",
        onclick: () => fillFrom(d) }));
  });
  return h("div", { class: "ck-check", "data-control": "context_knowledge_check" }, h("h4", null, "Do the agents know this term?"),
    h("div", { class: "ck-row" }, q, button("Check", { icon: "search", kind: "small", key: "ck-check", control: "context_knowledge_check", onclick: run })), out);
}

export function knowledgeCard(pid) {
  const body = h("div", { class: "ck-body" }, h("p", { class: "muted small", role: "status" }, "Reading what the team told the agents…"));
  const draw = () => api("GET", "/api/projects/" + enc(pid) + "/context/knowledge").then((d) => {
    const f = form(pid, draw);
    const given = d.notes.filter((n) => !n.retired);
    fill(body, h("p", { class: "small muted" }, "This project only. Given by a developer, product owner, business owner or IT; a credential is never given."),
      check(pid, f.fillFrom),
      d.notes.length ? h("ul", { class: "plain ck-notes", "aria-label": "Notes given to the agents" }, d.notes.map((n) => noteRow(pid, n, draw)))
        : empty("bot", "Nothing given yet: the agents know what the records hold. Check a term below, or give one: it joins the hand-off brief and the MCP tools."),
      given.length ? h("p", { class: "muted small" }, given.length + " given now.") : null, f.node);
  }).catch((e) => fill(body, empty("alert", e.message)));
  draw();
  return card({ title: "What the team told agents", icon: "bot", id: "cx-knowledge",
    info: "Knowledge a person gave this project's agents beyond its records: it joins the hand-off brief (and the MCP tools, or Ask Rihma) until retired." }, body);
}
