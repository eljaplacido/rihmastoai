/* The Square's signals (FR-SIG1, FB-0015, FB-0014): where each project's users talk, what Rihma collects from there,
   what it is about and how much of it became a change and a fix. Read from GET /api/square/signals
   (kernel/signal_view.py) and the scorecard's signals area (GET /api/scorecard?area=signals).

   Top to bottom: what this tells you and the next step; Rihma suggests (the signals area's fixes: connect what was
   found, people's own words first, applied to every project at once); Where users are heard (projects by source
   family, a cell opens the family's drawer with Collect, Read now and Stop); how much arrives per week by family (a
   column filters the signals to its week); what it is about (themes, each with Make a change); from what was said
   to what changed (a step filters the signals); the newest signals, each opening its drill drawer (where it came
   from, how it was collected, its theme, what it became and the loop from report to running), and how to start
   listening where nothing is found. A signal's drawer marks it told, reopens it or takes a noise mark off
   (signal_acts.js); a theme's drawer renames, merges or marks it noise, and every open theme becomes a change at once
   (square_theme_edit.js, FR-SGA1). Every write is signed. 100% CSP-safe: classes only (square.css). */

import { S, h, fill, icon, chip, api, button, say, signed, needPerson, plural, enc, link, AuthError, card } from "./core.js";
import { pick, technical } from "./words.js";
import { columns, sparkline, SERIES, dataTable } from "./charts.js";
import { matrix, strip, table } from "./scorecard.js";
import { openDrawer, closeDrawer } from "./tracedrawer.js";
import { fixesPanel } from "./fixes.js";
import { openAssistant, send as askRihma } from "./assistant.js";
import { traceActs } from "./signal_acts.js";   // told, reopen, not noise (FR-SGA1)
import { themeMenu, allThemesButton, joinedSince, staleNote, noiseThemes } from "./square_theme_edit.js";   // FR-SGA1
import { lookAgain, notHere, setupFor, telegramPanel, flowNote } from "./square_signal_tools.js";   // FR-SIG1-AC-4, AC-11, AC-12, AC-15
import { moveControl, movedLine } from "./signal_move.js";   // to the project it is about (FR-SIG1-AC-14)
import { governPanel } from "./govern.js";   // now vs should, audit or enforce here (FR-GVA1)

const FAM_ICON = { people: "users", testers: "gamepad", issues: "flag", chat: "message-square", errors: "activity", rihmasto: "sparkles" };
const FAM_SLOT = { people: 1, testers: 2, issues: 3, chat: 4, errors: 5, rihmasto: 6 };
const STATE = { connected: ["good", "check-circle", "Collected"], built_in: ["good", "check-circle", "Kept by Rihmasto"],
  found: ["suggested", "sparkles", "Found, not collected"], stopped: ["neutral", "pause", "Stopped"],
  dismissed: ["neutral", "x", "Not here"] };
const HOW = { needs_it: ["warning", "key", "Needs IT first"], no_connector: ["neutral", "dashed", "No reader yet"] };
const STEP_TONE = { ok: "good", look: "warning", failing: "critical", not_measured: "nm", waiting: "neutral" };
const STEP_ICON = { reported: "message-square", fix: "code", ci: "check-circle", shipped: "package", running: "server", told: "send" };
const STEP_PLAIN = { reported: "Reported", fix: "Fixed in the code", ci: "Automatic checks", shipped: "In the main version", running: "Running", told: "Said back" };
const STEPS_SHOWN = 30;

export function squareQuery() {
  const raw = (location.hash || "").split("?")[1] || "";
  const out = {};
  new URLSearchParams(raw).forEach((v, k) => { out[k] = v; });
  return out;
}

function titleOf(pid) {
  const p = (S.projects || []).find((x) => x.id === pid);
  return p ? p.title : pid;
}

function setQuery(next) {
  const q = Object.assign(squareQuery(), next);
  Object.keys(q).forEach((k) => { if (!q[k]) delete q[k]; });
  const s = new URLSearchParams(q).toString();
  history.replaceState(null, "", "#/square" + (s ? "?" + s : ""));
}

async function write(path, body, done) {
  if (!needPerson()) return null;
  try {
    const out = await api("POST", path, Object.assign(body || {}, signed()));
    if (done) done(out);
    return out;
  } catch (e) {
    if (!(e instanceof AuthError)) say(e.message, "warning");
    return null;
  }
}

// -- the drawers ----------------------------------------------------------------------------------------------------

// Ask Rihma with the question already asked: the same answer as the chat gives, by rule.
function askLine(question, key) {
  return button("Ask Rihma", { icon: "sparkles", kind: "small quiet", key, control: "assistant",
    onclick: () => { closeDrawer(); openAssistant(); askRihma(question); } });
}

// Where a gap's "how to start" is done: a page, or none (then Ask Rihma walks it through).
const GAP_GO = { people: ["Settings, Embeds", () => "#/settings"], testers: ["Try it", (pid) => link(pid, "try")],
  errors: ["Health", (pid) => link(pid, "checks")] };

function gapActs(g, family) {
  const go = GAP_GO[family];
  const acts = go ? [h("a", { class: "btn small", href: go[1](g.project), "data-key": "sq-gap:" + g.project + ":" + family }, icon("arrow-right"),
    h("span", { class: "lbl" }, "Open " + go[0]))] : [];
  return acts.concat(askLine("Where do my users tell me things about " + g.title + "?", "sq-gap-ask:" + g.project + ":" + family));
}

function findRow(pid, f, repaint) {
  const st = f.state === "found" && HOW[f.how] ? HOW[f.how] : (STATE[f.state] || STATE.found);
  const acts = [];
  if ((f.state === "found" || f.state === "stopped" || f.state === "dismissed") && f.how === "connectable") {
    const label = f.state === "stopped" ? "Collect again"
      : (f.state === "dismissed" ? "Collect anyway" : pick("Collect it", "Connect and collect"));
    acts.push(button(label, { icon: "plus", kind: "small primary", key: "sq-collect:" + f.key,
      "data-control": "signal_collect", onclick: () => write("/api/projects/" + enc(pid) + "/signal-sources", { source: f.key }, (out) => {
        say(f.label + ": collected, " + plural(out.read.count, "signal") + " read; read again every morning"
          + (out.automation ? " (" + out.automation + ")" : ""), "good");
        closeDrawer(); repaint();
      }) }));
  }
  if (f.source && f.state === "connected") {
    acts.push(button("Read now", { icon: "refresh", kind: "small", key: "sq-read:" + f.source, "data-control": "signal_read",
      onclick: () => write("/api/projects/" + enc(pid) + "/signal-sources/" + enc(f.source) + "/read", {}, (out) => {
        say(f.label + ": " + (out.error ? "not read: " + out.error : plural(out.count, "signal") + " read"), out.error ? "warning" : "good");
        closeDrawer(); repaint();
      }) }));
    acts.push(button("Stop", { icon: "pause", kind: "small quiet", key: "sq-stop:" + f.source, "data-control": "signal_stop",
      onclick: () => write("/api/projects/" + enc(pid) + "/signal-sources/" + enc(f.source) + "/stop", { reason: "stopped on the Square" }, () => {
        say(f.label + " is no longer read; its signals stay.", "good");
        closeDrawer(); repaint();
      }) }));
  }
  return h("li", { class: "sqs-find", "data-key": "sq-find:" + f.key },
    h("div", { class: "sqs-find-h" }, h("b", { "data-ud": "" }, f.label), chip(st[0], st[1], st[2]),
      typeof f.count === "number" ? h("span", { class: "muted small" }, plural(f.count, "record")) : null),
    f.said ? h("p", { class: "small", "data-ud": "" }, f.said) : null,
    f.why ? h("p", { class: "small muted", "data-ud": "" }, f.why) : null,
    f.dismissed ? h("p", { class: "small muted", "data-key": "sq-dismissed:" + f.key },
      "Said not here by ", h("span", { "data-ud": "" }, f.dismissed.by || "a person"),
      f.dismissed.why ? [": ", h("span", { "data-ud": "" }, f.dismissed.why)] : null) : null,
    (f.steps || []).length ? h("ol", { class: "small sqs-steps" }, f.steps.map((s) => h("li", { "data-ud": "" }, s))) : null,
    (f.samples || []).length ? h("ul", { class: "plain small sqs-samples" }, f.samples.map((s) => h("li", { "data-ud": "" }, "“" + s + "”"))) : null,
    f.where ? h("p", { class: "small muted" }, "Where: ", h("code", null, f.where)) : null,
    acts.length ? h("div", { class: "btns" }, acts) : null, setupFor(pid, f, repaint), notHere(pid, f, repaint));
}

function openFamily(d, pid, family, repaint) {
  const proj = (d.projects || []).find((p) => p.project === pid);
  const fam = (d.families || []).find((x) => x.key === family) || { label: family, plain: "" };
  if (!proj) return;
  const finds = proj.finds.filter((f) => f.family === family);
  const gap = (d.gaps || []).find((g) => g.project === pid && g.family === family);
  const content = (chat) => h("div", null, finds.length ? h("ul", { class: "plain sqs-finds" }, finds.map((f) => findRow(pid, f, repaint)))
    : h("div", null, h("p", { class: "note small" }, icon("info"), " ", h("span", { "data-ud": "" }, gap ? gap.how
      : fam.label + " does not apply to " + proj.title + (proj.profile ? " (" + proj.profile.replace(/_/g, " ") + ")" : "")
        + ": nothing of this kind is found in its code, and its kind does not call for it.")),
      gap ? h("div", { class: "btns" }, gapActs(gap, family)) : null),
  family === "chat" ? telegramPanel(pid, proj.title, chat, repaint) : null,
  h("p", { class: "small muted" }, "Rihma reads only; nothing is written to the project. A collected source is read every morning by an automation you can see in Automations."));
  const opts = { title: proj.title + ": " + fam.label, icon: FAM_ICON[family] || "signal", sub: fam.plain,
    what: finds.length ? plural(finds.length, "place") + " found where its users talk." : "Nothing found here yet.",
    actions: [{ label: "Show only these signals", icon: "filter", key: "sq-only:" + family, onclick: () => { closeDrawer(); setQuery({ project: pid, family }); repaint(); } }] };
  if (family === "chat") opts.load = async () => {
    const chat = await api("GET", "/api/projects/" + enc(pid) + "/feedback-chat");
    return { body: () => content(chat) };
  };
  else opts.body = () => content(null);
  openDrawer(opts);
}

function loopSteps(loop) {
  return (loop || []).map((s) => ({ icon: STEP_ICON[s.id] || "diamond", tone: STEP_TONE[s.state] || "neutral", at: s.at,
    text: technical() ? s.label + ": " + s.said : (s.plain_label || STEP_PLAIN[s.id] || s.label) + ": " + (s.plain || s.said),
    href: s.href || null, current: s.state !== "ok" }));
}

export function openTrace(pid, ref, repaint) {
  openDrawer({ title: "Signal", icon: "signal", sub: ref, stepsTitle: pick("From what was said to it running", "The loop: report, fix commit, CI, shipped, running"),
    load: async () => {
      const t = await api("GET", "/api/projects/" + enc(pid) + "/signals/trace?ref=" + encodeURIComponent(ref));
      const r = t.record;
      const reason = h("input", { class: "inp", "aria-label": "Why it is noise", placeholder: "Why it is noise (a test, a duplicate…)", "data-key": "sq-noise-why" });
      const theme = t.theme;
      const acts = traceActs(pid, ref, t, write, (words) => { say(words, "good"); closeDrawer(); repaint(); });
      return { title: t.title + ": " + t.family.label, what: r.text,
        source: r.path ? { path: r.path, line: r.line, label: "Where it is kept" } : (r.url ? { path: r.url, href: r.url, label: "Where it is" } : null),
        steps: loopSteps(t.loop),
        body: () => h("div", { class: "sqs-trace" },
          h("p", { class: "small" }, h("b", null, "Collected: "), h("span", { "data-ud": "" }, t.source ? t.source.label + " (" + t.source.id + ")" : (t.moved ? "moved from " + (t.moved.from_title || t.moved.from) + " (" + t.moved.ref + ")" : (r.label || "the reports testers filed on Try it"))),
            t.read && t.read.at ? " · last read " + String(t.read.at).slice(0, 16).replace("T", " ") : "",
            t.automation ? h("span", null, " · ", h("a", { href: "#/automations" }, t.automation.id + " (" + t.automation.state + ")")) : null),
          theme ? h("p", { class: "small" }, h("b", null, "Theme: "), h("span", { "data-ud": "" }, theme.label + " (" + theme.reason + "), " + theme.left + " of " + theme.total),
            theme.change ? h("span", null, " · ", h("a", { href: link(pid, "changes", theme.change.card) }, theme.change.card + " (" + theme.change.state + ")")) : null) : null,
          r.who ? h("p", { class: "small" }, h("b", null, "Said by: "), h("span", { "data-ud": "" }, r.who)) : null,
          t.noise ? h("p", { class: "note small" }, icon("info"), " Marked noise by " + t.noise.by + ": ", h("span", { "data-ud": "" }, t.noise.why)) : h("div", { class: "sqs-noise" }, reason),
          movedLine(t), t.noise || t.moved ? null : moveControl(pid, ref, () => { closeDrawer(); repaint(); }),
          acts.body),
        record: r, recordId: r.id,
        actions: [
          theme && !theme.change && theme.undecided ? { label: "Make a change from its theme", icon: "plus", kind: "primary", key: "sq-tr-change", control: "signal_theme_change",
            onclick: () => themeChange(pid, theme, repaint) } : null,
          !t.noise ? { label: "Mark as noise", icon: "x", key: "sq-tr-noise", control: "signal_mark", onclick: () => {
            if (!reason.value.trim()) { say("Say why it is noise first.", "warning"); reason.focus(); return; }
            write("/api/signals/mark", { signal: ref, verdict: "noise", project: pid, reason: reason.value.trim() }, () => {
              say(ref + " is marked noise; it leaves every count.", "good"); closeDrawer(); repaint();
            });
          } } : null].filter(Boolean).concat(acts.actions) };
    } });
}

function themeChange(pid, t, repaint) {
  return write("/api/projects/" + enc(pid) + "/signal-themes/change", { theme: t.key }, (out) => {
    say(out.card + " is a change from " + out.label + ", naming " + plural(out.signals, "signal") + ".", "good");
    closeDrawer(); repaint();
  });
}

function openTheme(t, repaint, themes) {
  const edit = themeMenu(t, themes, write, (words) => { say(words, "good"); closeDrawer(); repaint(); });
  openDrawer({ title: t.label, icon: "layers", sub: t.project_title, what: t.left + " of " + t.total + " (" + t.reason + ")"
      + (t.no_status ? "; a record with no status (a play-test note keeps none) is left to act on, not open and not fixed" : ""),
    body: () => h("div", null, h("ul", { class: "plain sqs-theme-refs" }, t.refs.slice(0, STEPS_SHOWN).map((ref) =>
      h("li", null, button(ref, { kind: "small quiet", key: "sq-theme-ref:" + ref, "data-control": "signal_trace", onclick: () => openTrace(t.project, ref, repaint) })))),
    edit.body),
    actions: [t.change ? { label: "Open " + t.change.card, icon: "arrow-right", href: link(t.project, "changes", t.change.card), key: "sq-th-open" }
      : !t.undecided ? null : { label: "Make a change from it", icon: "plus", kind: "primary", key: "sq-th-change", control: "signal_theme_change", onclick: () => themeChange(t.project, t, repaint) },
    { label: "Show only these signals", icon: "filter", key: "sq-th-only", onclick: () => { closeDrawer(); setQuery({ project: t.project, theme: t.key }); repaint(); } }].filter(Boolean).concat(edit.actions) });
}

// -- the cards ------------------------------------------------------------------------------------------------------

function tells(d, pid) {
  const next = d.proposals.length ? pick("Next: let Rihma collect what it found, people's own words first (Rihma suggests, below).",
    "Next: connect what Rihma found, end-user feedback first (Rihma suggests, below).")
    : d.themes.some((t) => !t.change && t.undecided) ? "Next: make a change from the theme people raise most (What it is about)."
      : d.gaps.length ? "Next: start listening where nothing is found yet (How to start listening, below)." : "Nothing waits on you here.";
  return h("div", { class: "note info sqs-tells", "data-key": "sqs-tells" }, icon("insight"),
    h("div", null, h("p", null, h("b", null, "What this tells you: "), h("span", { "data-ud": "" }, d.line + "."),
      " " + plural(d.flow.open, "signal") + " open" + (d.flow.no_status ? ", " + d.flow.no_status + " with no status" : "")
        + (pid ? " on this project." : " across your projects.")), h("p", { class: "small" }, next)));
}

function coverageCard(d, grid, pid, repaint) {
  const onCell = (c, row, col) => openFamily(d, row.project, col.key, repaint);
  const body = pid ? strip(grid, { control: "square_coverage", onCell, title: "Where its users are heard" })
    : matrix(grid, { control: "square_coverage", onCell, title: "Project", rowHref: (r) => "#/square?project=" + enc(r.project) });
  const tgBtn = pid ? button("Feedback chat", { icon: "message-square", kind: "small quiet", key: "sq-tg-open",
    "data-control": "signal_telegram", onclick: () => openFamily(d, pid, "chat", repaint) }) : null;
  return card({ title: pick("Where your users are heard", "Where users are heard"), icon: "signal", id: "sq-coverage", cls: "sqs-cov",
    tools: [tgBtn, lookAgain(pid, repaint)].filter(Boolean),
    info: "Each project against the places its users should be heard: collected, found and not collected yet (Collect), needing IT or a reader "
      + "Rihmasto does not have yet (said why), missing (how to start), or not applicable. A cell opens where it was found and what to do." },
  h("div", { "data-control": "square_coverage" }, body), h("details", { class: "small" }, h("summary", null, "As a table"), table(grid)));
}

function volumeCard(d, repaint) {
  const v = d.volume;
  const fams = v.families || [];
  if (!fams.length) {
    return card({ title: "How much arrives", icon: "bar-chart", id: "sq-volume" }, h("p", { class: "muted small" },
      d.proposals.length ? "Nothing is collected yet: collect what Rihma found (above) and each week's signals show here." : "Nothing arrived in the last 12 weeks."));
  }
  const series = fams.map((f) => ({ key: f.key, label: f.label, color: SERIES(FAM_SLOT[f.key] || 1) }));
  const rows = v.weeks.map((w, i) => ({ label: "Week of " + w, short: w.slice(5), values: Object.fromEntries(fams.map((f) => [f.key, v.series[f.key][i]])),
    tipFoot: v.open[i] + " of these still open" + ((v.no_status || [])[i] ? ", " + v.no_status[i] + " with no status" : "") }));
  const chart = columns({ series, rows, height: 150, impact: v.impact, impactKey: "signals" });
  Array.from(chart.querySelectorAll(".col.mark")).forEach((el, i) => {
    el.setAttribute("data-key", "sq-week:" + v.weeks[i]);
    const go = () => { setQuery({ week: v.weeks[i] }); repaint(); };
    el.addEventListener("click", go);
    el.addEventListener("keydown", (e) => { if (e.key === "Enter") go(); });
  });
  return card({ title: "How much arrives", icon: "bar-chart", id: "sq-volume", tools: [sparkline(v.open), h("span", { class: "muted small" }, "open per week")],
    info: "Signals per week over the last 12 weeks, by where they came from. A column shows only that week's signals below." },
  h("div", { "data-control": "square_volume" }, chart), v.undated ? h("p", { class: "small muted" }, plural(v.undated, "signal") + " have no date: counted in the totals, not drawn here.") : null,
  h("details", { class: "small" }, h("summary", null, "As a table"), dataTable([{ label: "Week", key: "label" }].concat(series.map((s) => ({ label: s.label, num: true, value: (r) => r.values[s.key] }))), rows)));
}

function themeRow(t, max, repaint, themes) {
  const act = t.change ? h("a", { class: "btn small", href: link(t.project, "changes", t.change.card), "data-key": "sq-theme-card:" + t.key }, icon("arrow-right"), h("span", { class: "lbl" }, t.change.card + " (" + t.change.state + ")" + joinedSince(t)))
    : !t.undecided ? chip("good", "check", "All fixed")
    : button("Make a change", { icon: "plus", kind: "small", key: "sq-theme-change:" + t.project + ":" + t.key, "data-control": "signal_theme_change", onclick: () => themeChange(t.project, t, repaint) });
  const bar = h("span", { class: "sqs-bar" }, h("span", { class: "sqs-bar-fill", style: { width: Math.max(2, t.undecided / max * 100) + "%" } }));
  return h("li", { class: "sqs-theme", "data-key": "sq-theme:" + t.key },
    h("button", { type: "button", class: "sqs-theme-l", "data-control": "signal_trace", onclick: () => openTheme(t, repaint, themes) },
      h("b", { "data-ud": "" }, t.label), h("small", { class: "muted" }, t.project_title + " · " + t.total + " in all · " + Object.entries(t.kinds).map(([k, n]) => k + " " + n).join(", "))),
    bar, h("span", { class: "sqs-theme-n" }, t.left), sparkline(t.weeks, { min: 0 }), act);
}

function themesCard(d, repaint) {
  const list = d.themes.slice(0, 12);
  const max = Math.max(1, ...list.map((t) => t.undecided));
  return card({ title: "What it is about", icon: "layers", id: "sq-themes", tools: [allThemesButton(d, write, repaint), h("span", { class: "muted small" }, plural(d.themes_total, "theme"))].filter(Boolean),
    info: "Signals grouped by the area their source names, else by the words they share; by rule, never by a model. Most left to act on first (open, or with no status as a play-test note keeps). "
      + "Make a change turns a theme into one change that names every signal it covers." },
  list.length ? h("ul", { class: "plain sqs-themes" }, list.map((t) => themeRow(t, max, repaint, d.themes)))
    : h("p", { class: "muted small" }, "No theme yet: nothing is collected. Collect what Rihma found, above."), staleNote(d),
  noiseThemes(d, write, repaint));
}

function flowStrip(d, repaint) {
  const steps = d.flow.steps;
  const all = steps[0].count || 0;
  const filter = { arrived: { state: "" }, themed: { state: "" }, change: { state: "open" }, fixed: { state: "fixed" }, told: { state: "told" } };
  return card({ title: "From what was said to what changed", icon: "pipeline", id: "sq-flow", dataId: "square_flow",
    info: "Each step's count and how it is counted. Fixed counts what the source's own record says is fixed, even outside Rihmasto." },
  h("ol", { class: "sqs-flow" }, steps.map((s) => h("li", { class: "sqs-step" + (s.count ? "" : " zero") },
    h("button", { type: "button", class: "sqs-step-b", "data-key": "sq-flow:" + s.id, tip: s.basis,
      onclick: () => { setQuery(filter[s.id]); repaint(); } },
    h("span", { class: "sqs-step-n" }, String(s.count)), h("span", { class: "sqs-step-l" }, s.label),
    h("span", { class: "sqs-step-p small muted" }, all ? Math.round(s.count / all * 100) + "%" : "")),
    h("p", { class: "small muted sqs-step-why", "data-ud": "" }, s.basis)))),
  flowNote(d, (q) => { setQuery(q); repaint(); }));
}

function streamCard(d, pid, repaint) {
  const f = d.filters || {};
  const active = Object.entries(f).filter(([, v]) => v);
  const rows = d.stream.map((r) => h("li", { class: "sqs-sig" },
    h("button", { type: "button", class: "sqs-sig-b", "data-control": "signal_trace", "data-key": "sq-sig:" + r.ref, onclick: () => openTrace(r.project, r.ref, repaint) },
      h("span", { class: "sqs-fam", tip: r.family }, icon(FAM_ICON[r.family] || "signal")),
      h("span", { class: "sqs-sig-t", "data-ud": "" }, r.text),
      h("span", { class: "sqs-sig-m small muted" }, (pid ? "" : r.project_title + " · ") + (r.area ? r.area + " · " : "") + (r.at ? String(r.at).slice(0, 10) : "no date")),
      r.status === "open" || r.status === null ? chip("warning", "clock", r.status ? "Open" : "No status") : chip("good", "check", r.status === "wontfix" ? "Won't fix" : "Done"))));
  return card({ title: "The signals", icon: "list", id: "sq-stream", tools: [h("span", { class: "muted small" }, d.stream.length + " of " + d.stream_total)],
    info: "The newest first. Each opens where it came from, how it was collected, its theme, what it became and the loop to running." },
  active.length ? h("p", { class: "small sqs-filters" }, "Showing only: ", active.map(([k, v]) => chip("neutral", "filter", k + " " + v)),
    button("Show all", { kind: "small quiet", key: "sq-filter-clear", onclick: () => { setQuery({ family: "", week: "", state: "", theme: "" }); repaint(); } })) : null,
  rows.length ? h("ul", { class: "plain sqs-stream" }, rows) : h("p", { class: "muted small" }, active.length ? "No signal matches." : "No signal collected yet."));
}

function gapsCard(d) {
  if (!d.gaps.length) return null;
  return card({ title: "How to start listening", icon: "plus", id: "sq-gaps",
    info: "Where a project should hear from its users and nothing is found yet, with how to start." },
  h("ul", { class: "plain sqs-gaps" }, d.gaps.slice(0, 12).map((g) => h("li", { class: "sqs-gap" },
    h("b", null, g.title + ": " + g.label), h("span", { class: "small", "data-ud": "" }, g.how), h("div", { class: "btns" }, gapActs(g, g.family))))),
  d.gaps.length > 12 ? h("p", { class: "small muted" }, (d.gaps.length - 12) + " more: open a project's row above, or ask Rihma where its users talk.") : null);
}

function sourcesCard(d, pid, repaint) {
  if (!pid || !(d.sources || []).length) return null;
  return card({ title: "Collected here", icon: "refresh", id: "sq-sources", info: "The sources this project's signals are collected from, each read every morning." },
    h("ul", { class: "plain sqs-finds" }, d.sources.map((s) => {
      const f = ((d.projects[0] || {}).finds || []).find((x) => x.source === s.id) || Object.assign({ how: "connectable", said: "" }, s, { source: s.id });
      return findRow(pid, Object.assign({}, f, { said: (s.read && s.read.error ? "Last read failed: " + s.read.error : plural(s.records, "signal") + " kept"
        + (s.read && s.read.at ? ", read " + String(s.read.at).slice(0, 16).replace("T", " ") : "")) + (s.automation ? " · collected by " + s.automation : "") }), repaint);
    })));
}

export function signalsSection(pid, opts) {
  const o = opts || {};
  const box = h("div", { class: "sqs", "data-panel": "signals" }, h("p", { class: "muted", "aria-live": "polite" }, "Reading where your users talk…"));
  const repaint = () => paint();
  const gov = pid ? governPanel(pid, "square") : null;   // now vs should, audit or enforce here (FR-GVA1)
  const paint = async () => {
    const q = squareQuery();
    const f = ["family", "week", "state", "theme"].filter((k) => q[k]).map((k) => k + "=" + encodeURIComponent(q[k])).join("&");
    try {
      const [d, grid] = await Promise.all([
        api("GET", "/api/square/signals?" + (pid ? "project=" + enc(pid) + "&" : "") + f),
        api("GET", "/api/scorecard?area=signals" + (pid ? "&project=" + enc(pid) : "") + "&persona=" + enc(S.persona || ""))]);
      fill(box, tells(d, pid), fixesPanel({ area: "signals", project: pid || null, onApplied: repaint }), coverageCard(d, grid, pid, repaint),
        sourcesCard(d, pid, repaint),
        h("div", { class: "sq-cols" }, volumeCard(d, repaint), flowStrip(d, repaint)),
        themesCard(d, repaint), streamCard(d, pid, repaint), gapsCard(d), gov);
      // a need logged on the Square (S-<n>) is focused in its list by the Square itself (screens.js focusHeld)
      if (q.trace && !o.traced && !/^S-\d+$/.test(q.trace)) { o.traced = true; openTrace(pid || q.project, q.trace, repaint); }
    } catch (e) {
      if (!(e instanceof AuthError)) fill(box, h("p", { class: "note warning" }, icon("alert"), " The signals could not be read: " + e.message));
    }
  };
  paint();
  return box;
}
