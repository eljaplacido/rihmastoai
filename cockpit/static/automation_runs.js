/* Runs over time, and one run traced (kernel/automation_runs.py, kernel/automation_trace.py, FR-AUM1, FB-0014): the
   last two weeks as lanes on the kit's time axis (one lane per automation and per scheduled check on a project; one
   lane per project across them), the expected runs of a schedule as faint ticks and a missed one in warning, and
   each lane's cadence in words. The window runs a day past now: a lane's next planned run is a hollow diamond right
   of the now rule (it opens the lane, not a trace), and a CI workflow is a lane of its own runs.
   A mark opens its trace: why it exists, what fired it, its guard and limits, whose
   rights, where it ran and what it read, its outcome, the records it wrote (each linked to its ledger record), who
   was told and the next step, with Run again, Pause and Ask Rihma about this run.

     runsCard(opts)      the timeline card ({project, again})
     openTrace(run)      a run's trace drawer
   Classes only (automations.css, vizkit.css, status.css). */

import { pick } from "./words.js";
import { h, fill, icon, api, card, button, enc, say, signed, needPerson, segmented } from "./core.js";
import { timelanes } from "./timelanes.js";
import { openDrawer } from "./tracedrawer.js";
import { openAssistant, send as askRihma } from "./assistant.js";

const LEGEND = [{ tone: "good", label: "ran fine", icon: "check-circle" }, { tone: "critical", label: "failed", icon: "x-circle" },
  { tone: "nm", label: "not measured", icon: "dashed" }, { tone: "neutral", label: "nothing to do", icon: "info" },
  { tone: "info", label: "would have run (audit only or dry run)", icon: "eye" },
  { tone: "info", label: "next planned run", icon: "diamond" }];
const NEXT = "next:";
const FILTERS = [["all", "All"], ["failing", "Failed"], ["nm", "Not measured"], ["never", "No run yet"]];
let filter = "all";

function keep(lane) {
  if (filter === "failing") return lane.marks.some((m) => m.failed);   // a run that needs a look never failed
  if (filter === "nm") return lane.marks.some((m) => m.tone === "nm");
  if (filter === "never") return !lane.marks.length;
  return true;
}

// The next planned run, when it falls between now and the window's end: a hollow diamond that opens its lane.
function nextOf(lane, data) {
  const at = lane.next_at ? Date.parse(lane.next_at) : NaN;
  const now = Date.parse(data.now);
  const until = Date.parse(data.until || data.to);
  if (isNaN(at) || isNaN(now) || at < now || at > until) return [];
  return [{ id: NEXT + lane.key, at: lane.next_at, kind: "diamond", hollow: true, tone: "info", label: "next planned run", href: lane.href }];
}

function rowOf(lane, data) {
  return { key: lane.key, label: lane.label, icon: lane.icon, href: lane.href,
    sub: lane.waiting || null, tail: lane.tail, slots: lane.slots || [],
    marks: (lane.marks || []).map((m) => ({ id: m.run, at: m.at, end: m.end && m.end !== m.at ? m.end : undefined,
      kind: m.end && m.end !== m.at ? "span" : "dot", tone: m.tone, label: m.said || m.outcome.replace("_", " "), run: m.run,
      href: m.url || undefined }))
      .concat(nextOf(lane, data)) };
}

function onMark(m, o) {
  if (String(m.id || "").startsWith(NEXT)) { if (m.href) location.hash = m.href; return; }
  openTrace(m.run || m.id, o);   // a CI run too: its trace, with Open the run on GitHub (FR-AUM1-AC-14)
}

export function runsCard(opts) {
  const o = opts || {};
  const box = h("div", { class: "amr", "data-control": "automations_trace", "aria-live": "polite" }, h("p", { class: "muted" }, "Reading the runs…"));
  const url = "/api/automations/runs" + (o.project ? "?project=" + enc(o.project) : "");
  let data = null;
  const draw = () => {
    const lanes = (data.lanes || []).filter(keep);
    const fig = timelanes({ from: data.from, to: data.until || data.to, now: data.now, label: "Runs of the last " + data.days + " days, and the next planned",
      rows: lanes.map((l) => rowOf(l, data)), legend: LEGEND, table: true,
      none: data.lanes.length ? "No lane matches this filter." : (o.project ? "Nothing runs by itself on this project yet."
        : "No project runs anything by itself yet."),
      onMark: (m) => onMark(m, o) });
    // the lanes' names and cadence are the records' own words (an automation's name, its schedule)
    if (fig.querySelectorAll) fig.querySelectorAll(".tl-n, .tl-tail").forEach((el) => el.setAttribute("data-ud", ""));
    fill(box, h("p", { class: "amr-said", "data-ud": "" }, data.said),
      segmented("amr-f", FILTERS, filter, (v) => { filter = v; draw(); }, { label: "Show lanes" }), fig);
  };
  api("GET", url).then((d) => { data = d; draw(); })
    .catch((e) => fill(box, h("p", { class: "note warning" }, icon("alert"), h("span", null, "The runs could not be read: " + e.message))));
  return card({ title: "Runs, the last two weeks", icon: "timeline", id: "amr-card",
    info: "Each mark is one run; a faint tick is a run a schedule expected, in warning when none came. A mark opens how, why and where it ran." }, box);
}

// -- a run traced ------------------------------------------------------------------------------------------------

async function copyText(text, what) {
  try { await navigator.clipboard.writeText(text); say(what + " copied.", "good"); } catch (e) { say("Copy it by hand from the box.", "warning"); }
}

// What the run printed, masked when it was kept (kernel/run_output.py): the last 8 KB, with Copy.
function outputEl(t) {
  const out = t.output;
  if (!out || !(out.lines || []).length) return null;
  const text = out.lines.join("\n");
  return h("section", { class: "td-sec amt-out-sec" }, h("h3", { class: "td-sec-h" }, icon("terminal"),
    h("span", null, "Output" + (out.cut ? " (the last 8 KB)" : ""))),
  h("pre", { class: "amt-out", "data-ud": "", tabindex: "0", "aria-label": "What the run printed" }, text),
  h("div", { class: "btns" }, button("Copy the output", { icon: "copy", kind: "small", key: "amt-copy:" + t.run,
    "data-control": "automations_trace_output", onclick: () => copyText(text, "The output") })));
}

function changedEl(t, o) {
  if (!t.changed || !t.changed.length) return null;
  return h("section", { class: "td-sec" }, h("h3", { class: "td-sec-h" }, icon("layers"),
    h("span", null, pick("What it changed", "Records it wrote") + (t.approximate ? " (approximate: stamped while it ran)" : ""))),
  h("ol", { class: "plain amt-changed" }, t.changed.map((c) => h("li", null,
    button("#" + c.seq, { kind: "small quiet", icon: "layers", key: "amt-rec:" + c.id, onclick: () => openTrace(c.id, o) }), " ",
    h("span", { "data-ud": "" }, c.what || c.kind)))));
}

function traceActions(t, o) {
  const aid = (t.actions || {}).automation;
  const out = [];
  if (aid) {
    out.push({ label: "Run again", icon: "play", kind: "small primary", control: "automations_run", key: "amt-run:" + aid, onclick: async () => {
      if (!needPerson()) return;
      const res = await api("POST", "/api/automations/" + enc(aid) + "/run", Object.assign({ project: t.project || undefined }, signed()));
      say(res.ran === false ? res.why : aid + " runs now; it shows on the timeline when it ends.", res.ran === false ? "warning" : "good");
      if (o && o.again) setTimeout(o.again, 3000);
    } });
    if (t.actions.state === "active") out.push({ label: "Pause", icon: "pause", kind: "small", control: "automations_pause", key: "amt-pause:" + aid, onclick: async (e, d) => {
      if (!needPerson()) return;
      await api("POST", "/api/automations/" + enc(aid) + "/pause", Object.assign({ reason: "paused from a run's trace" }, signed()));
      say(aid + " paused.", "good");
      d.close();
      if (o && o.again) o.again();
    } });
  }
  if (t.url) out.push({ label: "Open the run on GitHub", icon: "external", kind: "small", control: "automations_trace_github", "data-control": "automations_trace_github", key: "amt-gh:" + t.run,
    onclick: () => window.open(t.url, "_blank", "noopener") });
  if ((t.actions || {}).folder) out.push({ label: "Copy the folder's path", icon: "folder", kind: "small", control: "automations_trace_folder", "data-control": "automations_trace_folder",
    key: "amt-folder:" + t.run, onclick: () => copyText(t.actions.folder, "The folder's path") });
  if ((t.actions || {}).check && t.project) out.push({ label: "Open on Health", icon: "pulse", kind: "small", href: "#/p/" + enc(t.project) + "/checks", key: "amt-health" });
  out.push({ label: "Ask Rihma about this run", icon: "sparkles", kind: "small", key: "amt-ask:" + t.run, onclick: () => {
    openAssistant();
    askRihma("Trace " + t.run);
  } });
  return out;
}

export function openTrace(run, opts) {
  const d = openDrawer({ title: "Run " + run, icon: "timeline", stepsTitle: "How, why and where",
    load: async () => {
      const t = await api("GET", "/api/automations/trace?run=" + enc(run));
      return { title: t.title + " · " + run, sub: (t.project_title || t.project || "") + (t.machine ? " · on " + t.machine : ""),
        state: { tone: t.tone, icon: null, text: t.said || String(t.outcome || "").replace("_", " ") },
        what: (t.kind === "record" ? "A record this run wrote. " : "A step with a link opens its record. ") + (t.approximate ? "This run was recorded before runs kept their written range: what it changed is approximate." : ""),
        steps: t.steps,
        body: () => h("div", null, outputEl(t), changedEl(t, opts)), record: t.record, recordId: t.seq != null ? t.ledger + ":L-" + t.seq : null, actions: traceActions(t, opts) };
    } });
  return d;
}
