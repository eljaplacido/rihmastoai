/* External research (kernel/research.py, kernel/research_sources.py, FR-RSH1): a run reads the topic's public
   sources and says what is new since the last read, each recommendation with its address. Each report lists its
   sources (address, fetched at, changed, unchanged or failed) and its mode: read by rule, summarised by a model, or
   not measured when no source could be read. Schedule weekly sets an automation you own; Sources (IT and the AI
   architect) sets the platform-wide catalogue. A recommendation becomes a signed change only when a person promotes
   it. Disabled cleanly on confidential projects. 100% CSP-safe. */

import { h, fill, icon, chip, api, act, say, signed, needPerson, enc, button, card, ago, AuthError, mayAct, openModal, closeModal } from "./core.js";
import { pick } from "./words.js";
import { openAssistant, send as askRihma } from "./assistant.js";

const MODE = { fetched_rules: ["info", "list", "Read by rule"], fetched_model: ["info", "sparkles", "Summarised by a model"],
  not_measured: ["nm", "dashed", "Not measured"], rule_baseline: ["nm", "dashed", "Older report (fixed text)"],
  ai_model: ["info", "sparkles", "Older report (model)"] };
const STATE = { changed: ["good", "Changed"], unchanged: ["neutral", "Unchanged"], failed: ["nm", "Not measured"] };
const SCOPE = "The sources are platform-wide (every project); the topics run and the schedule are this project's.";

const href = (u) => /^https:\/\//.test(u || "") ? h("a", { href: u, target: "_blank", rel: "noopener noreferrer" }, u) : (u || "");

function sourcesList(rep) {
  const rows = rep.sources || [];
  if (!rows.length) return null;
  return h("details", { class: "as-more", "data-key": "res-src:" + rep.id }, h("summary", null, rows.length + " source(s) read"),
    h("ul", { class: "plain small" }, rows.map((s) => {
      const t = STATE[s.state] || STATE.failed;
      return h("li", null, chip(t[0], s.state === "failed" ? "dashed" : null, t[1]), " ", h("b", null, s.label || s.id), " · ",
        href(s.url), h("span", { class: "muted" }, " · " + (s.at ? ago(s.at) : "") + (s.said ? " · " + s.said : "")));
    })));
}

function reportCard(pid, rep, again) {
  const recs = rep.recommendations || [];
  const refs = rep.references || [];
  const mode = MODE[rep.mode] || MODE.not_measured;
  return h("li", { class: "card res-rep", "data-key": "res:" + rep.id },
    h("div", { class: "hd" },
      chip("info", "sparkles", rep.topic_label || rep.topic), chip(mode[0], mode[1], mode[2]),
      h("span", { class: "mono small muted" }, rep.id),
      h("span", { class: "small muted" }, ago(rep.at) + " · " + (rep.asked_by && rep.asked_by.person ? rep.asked_by.person : "") + (rep.via ? " · " + rep.via : ""))),
    h("p", null, rep.summary),
    recs.length ? h("ul", { class: "plain res-recs" }, recs.map((r, idx) =>
      h("li", { class: "res-rec" },
        h("div", null, h("b", null, r.title || "Recommendation"), " ",
          r.priority ? chip(r.priority === "high" ? "warning" : "neutral", null, r.priority) : null,
          r.detail ? h("p", { class: "small muted" }, r.detail) : null,
          r.link ? h("p", { class: "small" }, href(r.link)) : null),
        button("Turn into proposal", { icon: "send", kind: "tiny", key: "res-prop:" + rep.id + ":" + idx, onclick: (e) =>
          act(e.currentTarget.parentElement, async () => {
            if (!needPerson()) return;
            const out = await api("POST", "/api/projects/" + enc(pid) + "/research/" + enc(rep.id) + "/propose",
              Object.assign({ index: idx }, signed()));
            say("Filed " + out.card + " for human decision.", "good");
            await again();
          }) })))) : null,
    sourcesList(rep),
    refs.length ? h("p", { class: "small muted" }, "References: ", refs.map((u, i) => [i ? " · " : "", href(u)])) : null,
    rep.dropped ? h("p", { class: "small muted" }, rep.dropped + " reference(s) the model gave outside the sources read were left out.") : null,
    h("div", { class: "btns" },
      button("Ask Rihma about it", { icon: "sparkles", kind: "tiny quiet", key: "res-ask:" + rep.id, onclick: () => {
        openAssistant();
        askRihma("When did research last run, and what failed to fetch?");
      } })));
}

// The platform's catalogue: each source on or off, and sources added (IT and the AI architect sign it).
async function openSources(onSaved) {
  const cat = await api("GET", "/api/research/sources");
  const may = mayAct(cat.editors || []);
  const boxes = cat.sources.map((s) => {
    const box = h("input", { type: "checkbox", id: "res-src-" + s.id, "data-key": "res-src-on:" + s.id, checked: s.on || null, disabled: !may || null });
    return { s, box, row: h("li", null, box, " ", h("label", { for: "res-src-" + s.id }, h("b", null, s.label), " ", chip("neutral", null, s.origin)),
      h("div", { class: "small muted" }, href(s.url), " · " + (s.topics || []).join(", "))) };
  });
  const id = h("input", { id: "res-new-id", type: "text", maxlength: "40", placeholder: "an id, like vendor_changelog", "aria-label": "Source id" });
  const url = h("input", { id: "res-new-url", type: "url", maxlength: "400", placeholder: "https://… (an Atom feed, JSON or a page)", "aria-label": "Source address" });
  const save = button("Save the sources", { icon: "check", kind: "small primary", key: "res-src-save", disabled: !may || null });
  const body = h("div", { class: "form" },
    h("p", { class: "small" }, "Platform-wide: every project's research reads these. Each is read over https, at most 512 KB, no redirect to another host, no cookies or keys."),
    h("ul", { class: "plain" }, boxes.map((b) => b.row)),
    may ? h("div", { class: "row2" }, h("div", { class: "field" }, h("label", { for: "res-new-id" }, "Add a source: id"), id),
      h("div", { class: "field" }, h("label", { for: "res-new-url" }, "Address"), url)) : h("p", { class: "muted small" }, icon("user"), " IT or the AI architect set the sources."),
    h("div", { class: "btns" }, save));
  save.addEventListener("click", () => act(body, async () => {
    if (!needPerson()) return;
    const added = boxes.filter((b) => b.s.origin === "added" && b.box.checked).map((b) => ({ id: b.s.id, label: b.s.label, url: b.s.url, topics: b.s.topics, areas: b.s.areas }));
    if (id.value.trim() && url.value.trim()) added.push({ id: id.value.trim(), label: id.value.trim(), url: url.value.trim() });
    const off = boxes.filter((b) => b.s.origin === "default" && !b.box.checked).map((b) => b.s.id);
    await api("PUT", "/api/research/sources", Object.assign({ sources: added, off }, signed()));
    closeModal();
    say("Research sources saved for every project.", "good");
    if (onSaved) await onSaved();
  }));
  openModal("Research sources (every project)", body, { icon: "search", wide: true });
}

function scheduleButton(pid, data, topicSel, load) {
  if (data.scheduled) {
    return h("span", { class: "small muted", "data-key": "res-scheduled" }, icon("clock"), " Runs weekly (" + data.scheduled.id + "): change it on Automations.");
  }
  return button("Schedule weekly", { icon: "clock", kind: "small", key: "res-schedule", "data-control": "research_schedule", onclick: (e) =>
    act(e.currentTarget.parentElement, async () => {
      if (!needPerson()) return;
      const out = await api("POST", "/api/projects/" + enc(pid) + "/research/schedule", Object.assign({ topic: topicSel.value }, signed()));
      say(out.said, "good");
      await load();
    }) });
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
      fill(holder, card({ title: "External research", icon: "search", id: "res-card" },
        h("p", { class: "note" }, icon("shield"), h("span", null, "Disabled for confidential projects so private code and context stay strictly local."))));
      return;
    }
    const topicSel = h("select", { id: "res-topic", "aria-label": "Research topic" },
      (data.topics || []).map((t) => h("option", { value: t.id }, t.label)));
    const queryIn = h("input", { id: "res-query", type: "text", maxlength: "1200",
      placeholder: "Optional: what to look for in what the sources published…", "aria-label": "Focus question" });
    const prog = h("div", { hidden: true },
      h("div", { class: "prog-head" }, icon("search"), h("span", null, "Reading the public sources for this topic…")),
      h("div", { class: "prog-bar", role: "progressbar", "aria-label": "Running research" }, h("div", { class: "prog-fill is-indet" })));
    const runBtn = button("Read the sources now", { icon: "search", kind: "small primary", key: "res-run", "data-control": "research_run" });
    const srcBtn = button("Sources", { icon: "list", kind: "small", key: "res-sources", "data-control": "research_sources",
      onclick: () => openSources(load).catch((e) => say(e.message, "warning")) });
    const form = h("div", { class: "res-form" },
      h("div", { class: "row2" },
        h("div", { class: "field" }, h("label", { for: "res-topic" }, "Topic"), topicSel),
        h("div", { class: "field" }, h("label", { for: "res-query" }, "Focus (optional)"), queryIn)),
      prog,
      h("div", { class: "btns" }, runBtn, scheduleButton(targetPid, data, topicSel, load), srcBtn),
      h("p", { class: "small muted", "data-key": "res-scope" }, SCOPE));
    runBtn.addEventListener("click", () => act(form, async () => {
      if (!needPerson()) return;
      prog.hidden = false;
      try {
        const out = await api("POST", "/api/projects/" + enc(targetPid) + "/research",
          Object.assign({ topic: topicSel.value, query: queryIn.value.trim() }, signed()));
        say("Research " + out.report.id + ": " + out.report.summary, out.report.mode === "not_measured" ? "warning" : "good");
        await load();
      } finally {
        prog.hidden = true;
      }
    }));
    const reports = data.reports || [];
    fill(holder, card({
      title: pick("What is new upstream", "External research"),
      icon: "search",
      id: "res-card",
      info: "Reads cited public sources (releases, specifications, advisories) on request or every week, and says what is new since the last read. Nothing changes automatically: promote a recommendation into a signed proposal for a person to decide.",
    },
    form,
    reports.length ? h("ul", { class: "plain res-list" }, reports.slice(0, 5).map((r) => reportCard(targetPid, r, load)))
      : h("p", { class: "small muted" }, "Not run yet. Read the sources now for a topic, or schedule it weekly.")));
  };
  load();
  return holder;
}
