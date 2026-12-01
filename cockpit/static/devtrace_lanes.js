/* The trace as swim lanes (the first use of the F5 chart and drawer kit): above the Trace list, one lane per kind of
   actor (people, Rihma, agents, automations, Rihmasto itself) over the chosen window, with a "now" rule. A
   decision or a run is a dot, a channel post a square, an agent session found on this machine a span from its
   start to its last activity. A mark's status says only what its record says: failed or refused is critical,
   escalated or stalled serious, passed, merged or accepted good, the rest neutral. The agents' lane is hatched when
   no agent session was recorded in the window, and says how to capture one, never left empty without a word.
   Clicking a mark (or Enter on it) opens the drill drawer: what happened, the trail of the same task (or of the
   same lane around it), the record itself, and Open the task / Show in the list. */

import { h, icon, link } from "./core.js";
import { timelanes } from "./timelanes.js";
import { openDrawer } from "./tracedrawer.js";
import { pick } from "./words.js";

const WHO = ["person", "rihma", "agent", "automation", "system"];
const WHO_WORDS = { person: "People", rihma: "Rihma", agent: "Agents", automation: "Automations", system: "Rihmasto itself" };
const WHO_ICON = { person: "user", rihma: "sparkles", agent: "bot", automation: "clock", system: "diamond" };
const TONE_RULES = [[/fail|refus|reject|block|broke/, "critical"], [/escalat|stall|late|stuck/, "serious"],
  [/pass|merged|accept|approv|done|resolved/, "good"]];
// the legend in the reader's words (a business owner meets no unexplained jargon)
const LEGEND = () => ({ critical: "failed or refused", serious: pick("handed to a person or stalled", "escalated or stalled"),
  good: pick("passed or accepted", "passed, merged or accepted"), neutral: "anything else" });

function toneOf(i) {
  const said = (String(i.kind || "") + " " + String(i.what || "")).toLowerCase();
  const hit = TONE_RULES.find(([re]) => re.test(said));
  return hit ? hit[1] : "neutral";
}

function markOf(i) {
  const rec = i.record || {};
  const m = { id: i.id, at: i.at, tone: toneOf(i), label: String(i.what || i.kind || "").slice(0, 120), item: i };
  if (i.source === "local_agent" && rec.started_at) return Object.assign(m, { kind: "span", at: rec.started_at, end: rec.last_active_at || i.at, ongoing: !!rec.active });
  return Object.assign(m, { kind: i.source === "channel" ? "square" : "dot" });
}

function windowOf(t) {
  const times = t.items.map((i) => Date.parse(i.at)).filter((x) => !Number.isNaN(x));
  const to = Date.parse(t.now || "") || (times.length ? Math.max(...times) : Date.now());
  let from = t.since ? Date.parse(t.since) : (times.length ? Math.min(...times) : to - 3600e3);
  if (!(to > from)) from = to - 3600e3;
  return { from, to };
}

function trailOf(i, all) {
  const kind = (i.who || {}).kind;
  const same = i.task ? all.filter((x) => x.task === i.task)
    : all.filter((x) => (x.who || {}).kind === kind).sort((a, b) => Math.abs(Date.parse(a.at) - Date.parse(i.at)) - Math.abs(Date.parse(b.at) - Date.parse(i.at))).slice(0, 7);
  return same.slice().sort((a, b) => String(a.at).localeCompare(String(b.at))).map((x) => ({
    icon: WHO_ICON[(x.who || {}).kind] || "diamond", text: String(x.what || x.kind || ""), at: x.at, id: x.id,
    tone: toneOf(x), current: x.id === i.id }));
}

function showInList(id) {
  const li = [...document.querySelectorAll(".dv-item")].find((x) => x.dataset.ref === id);
  if (!li) return;
  const d = li.querySelector("details");
  if (d) d.open = true;
  li.scrollIntoView({ block: "center" });
  const s = li.querySelector("summary");
  if (s) s.focus();
}

function drill(pid, i, all) {
  const who = i.who || {};
  openDrawer({
    title: i.id, sub: (who.name || WHO_WORDS[who.kind] || "") + (i.task ? " · " + i.task : ""), icon: WHO_ICON[who.kind] || "timeline",
    what: String(i.what || ""), steps: trailOf(i, all),
    stepsTitle: i.task ? pick("Everything on " + i.task, "Trail of " + i.task) : pick("Around it in the same lane", "Nearby in this lane"),
    record: i.record, recordId: i.id,
    actions: [i.task ? { label: "Open the task", icon: "arrow-right", key: "open-task", href: link(pid, "tasks", i.task) } : null,
      { label: "Show in the list", icon: "list", key: "in-list", onclick: (e, d) => { d.close(); showInList(i.id); } }].filter(Boolean),
  });
}

export function traceLanes(pid, t) {
  if (!t.items.length) return null;
  const by = {};
  t.items.forEach((i) => { const k = (i.who || {}).kind || "system"; (by[k] = by[k] || []).push(markOf(i)); });
  const rows = WHO.filter((k) => by[k] || k === "agent").map((k) => ({
    key: k, label: WHO_WORDS[k], icon: WHO_ICON[k], marks: by[k] || [], tail: by[k] ? String(by[k].length) : "0",
    off: by[k] ? null : { note: pick("No AI helper session recorded here yet: the session files below capture them",
      "No agent session recorded in this window: the session hooks below capture them") } }));
  const used = new Set(t.items.map(toneOf));
  const w = windowOf(t);
  return h("section", { class: "card dv-lanes", "aria-labelledby": "dv-lanes-h", "data-id": "trace_lanes" },
    h("header", { class: "card-head" }, h("span", { class: "card-ic" }, icon("timeline")),
      h("h3", { class: "card-t", id: "dv-lanes-h" }, pick("When it happened", "Lanes"))),
    timelanes({ from: w.from, to: w.to, now: t.now, rows, table: true, label: pick("Who did what, by time", "The trace as lanes"),
      legend: ["critical", "serious", "good", "neutral"].filter((k) => used.has(k)).map((k) => ({ tone: k, label: LEGEND()[k] })),
      onMark: (m) => drill(pid, m.item, t.items) }));
}
