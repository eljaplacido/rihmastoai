/* Governed External Research & Sanity-Check panel (kernel/research.py):
   Lets operators sanity-check architecture, eval rubrics, best models per role, and IDE/MCP/channel
   integrations with citations and 1-click promotion into formal signed change proposals.
   Disabled cleanly on confidential projects. 100% CSP-safe. */

import { h, fill, icon, chip, api, act, say, signed, needPerson, enc, button, card, ago, AuthError } from "./core.js";
import { pick } from "./words.js";
import { openAssistant, send as askRihma } from "./assistant.js";

function reportCard(pid, rep, again) {
  const recs = rep.recommendations || [];
  const refs = rep.references || [];
  return h("li", { class: "card res-rep", "data-key": "res:" + rep.id },
    h("div", { class: "hd" },
      chip("info", "sparkles", rep.topic_label || rep.topic),
      h("span", { class: "mono small muted" }, rep.id),
      h("span", { class: "small muted" }, ago(rep.at) + " · " + (rep.asked_by && rep.asked_by.person ? rep.asked_by.person : ""))),
    h("p", null, rep.summary),
    recs.length ? h("ul", { class: "plain res-recs" }, recs.map((r, idx) =>
      h("li", { class: "res-rec" },
        h("div", null, h("b", null, r.title || "Recommendation"), " ",
          r.priority ? chip(r.priority === "high" ? "warning" : "neutral", null, r.priority) : null,
          r.detail ? h("p", { class: "small muted" }, r.detail) : null),
        button("Turn into proposal", { icon: "send", kind: "tiny", key: "res-prop:" + rep.id + ":" + idx, onclick: (e) =>
          act(e.currentTarget.parentElement, async () => {
            if (!needPerson()) return;
            const out = await api("POST", "/api/projects/" + enc(pid) + "/research/" + enc(rep.id) + "/propose",
              Object.assign({ index: idx }, signed()));
            say("Filed " + out.card + " for human decision.", "good");
            await again();
          }) })))) : null,
    refs.length ? h("p", { class: "small muted" }, "References: ", refs.map((u, i) => [
      i ? " · " : "", /^https?:\/\//.test(u) ? h("a", { href: u, target: "_blank", rel: "noopener noreferrer" }, u) : u])) : null,
    h("div", { class: "btns" },
      button("Discuss with Rihma", { icon: "sparkles", kind: "tiny quiet", key: "res-ask:" + rep.id, onclick: () => {
        openAssistant();
        askRihma("[UI focus · Research " + rep.id + "] Review these sanity-check findings: " + rep.summary
          + ". Which recommendation gives the highest impact here, and should we propose it now?");
      } })));
}

export function researchCard(pid) {
  const targetPid = pid || "_factory";
  const holder = h("div", { class: "res-holder", "data-key": "research:" + targetPid });
  const load = async () => {
    let data;
    try { data = await api("GET", "/api/projects/" + enc(targetPid) + "/research"); } catch (e) {
      if (!(e instanceof AuthError) && holder.isConnected) fill(holder);
      return;
    }
    if (!holder.isConnected) return;
    if (data.confidential) {
      fill(holder, card({ title: "External research & sanity-checks", icon: "search", id: "res-card" },
        h("p", { class: "note" }, icon("shield"), h("span", null, "Disabled for confidential projects so private code and context stay strictly local."))));
      return;
    }
    const topicSel = h("select", { id: "res-topic", "aria-label": "Research topic" },
      (data.topics || []).map((t) => h("option", { value: t.id }, t.label)));
    const queryIn = h("input", { id: "res-query", type: "text", maxlength: "1200",
      placeholder: "Optional: specific question to sanity-check (e.g. eval rubric, model routing, integration)…",
      "aria-label": "Custom sanity-check question" });
    const prog = h("div", { hidden: true },
      h("div", { class: "prog-head" }, icon("sparkles"), h("span", null, "Running sanity-check against project context & best practices (60%)…")),
      h("div", { class: "prog-bar", role: "progressbar", "aria-label": "Running research" }, h("div", { class: "prog-fill is-indet" })));
    const runBtn = button("Run sanity-check", { icon: "sparkles", kind: "small primary", key: "res-run" });
    const form = h("div", { class: "res-form" },
      h("div", { class: "row2" },
        h("div", { class: "field" }, h("label", { for: "res-topic" }, "What to sanity-check"), topicSel),
        h("div", { class: "field" }, h("label", { for: "res-query" }, "Focus question (optional)"), queryIn)),
      prog,
      h("div", { class: "btns" }, runBtn));
    runBtn.addEventListener("click", () => act(form, async () => {
      if (!needPerson()) return;
      prog.hidden = false;
      try {
        const out = await api("POST", "/api/projects/" + enc(targetPid) + "/research",
          Object.assign({ topic: topicSel.value, query: queryIn.value.trim() }, signed()));
        say("Sanity-check " + out.report.id + " complete.", "good");
        await load();
      } finally {
        prog.hidden = true;
      }
    }));
    const reports = data.reports || [];
    fill(holder, card({
      title: pick("External sanity-checks & best practices", "External research & sanity-checks"),
      icon: "search",
      id: "res-card",
      info: "Opt-in, cited sanity-checks evaluating models, evals, integrations, and architecture. Nothing changes automatically: promote any recommendation into a signed proposal for human decision.",
    },
    form,
    reports.length ? h("ul", { class: "plain res-list" }, reports.slice(0, 5).map((r) => reportCard(targetPid, r, load)))
      : h("p", { class: "small muted" }, "No sanity-checks run yet. Pick a topic above to sanity-check models, evals, integrations, or architecture.")));
  };
  load();
  return holder;
}
