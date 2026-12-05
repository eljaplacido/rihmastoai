/* Health's Explain drawer (FR-HLT1, FB-0016): one check of one project in depth, from GET
   /api/projects/{pid}/checks/explain?check={key} (kernel/health_fixes.py explain). It answers, top to bottom:

     What this means     the cause in plain words, and whether it is real (a real failure, needs a look, a setup gap
                         Rihma can fix, or judged not real)
     Is it real?         for the secret scan: the hits by realness (a bar) and one row per value with its copies (a
                         line repeated in each copy of a part is one value), then the files judged not secret, each
                         with the rule's reason; tick rows and mark them fixtures (with why) or confirm them real
     How far it reaches  the GitHub repository and who shares it, where the hits sit, a confidential project
     The fix             the fixes that fit (Rihma applies them on one confirmation), Run again, Ask Rihma
     How it ran          when, where, by whom, the folder and the repository read, the CI runs it saw

   Opened from a Health map cell, a cause's project, a check card, or a link with ?explain=<check>. Uses the shared
   drill drawer (tracedrawer.js). Classes only (health.css). */

import { h, icon, chip, api, enc, say, signed, needPerson, button, ago, plural } from "./core.js";
import { pick } from "./words.js";
import { openDrawer } from "./tracedrawer.js";
import { segbar, STATUS_MARK } from "./charts.js";
import { confirmFix } from "./fixes.js";
import { openAssistant, send as askRihma } from "./assistant.js";
import { coverageSection, leaveOut } from "./health_coverage.js";   // what the scan read, every file skipped (FR-SCV1)
import { moreSections, ideLink, handoffAction } from "./health_explain_more.js";   // exclusions, CI, hand-off (FR-HLT2)

const TONE_ICON = { critical: "x-circle", warning: "eye", nm: "dashed", good: "check-circle", neutral: "info" };
const REAL_TONE = { real: "critical", look: "warning", noise: "good" };
const STATE_WORD = { ok: "ok", failing: "real failure", look: "needs a look", not_measured: "not measured", gap: "missing" };

function stateChip(d) {
  const c = d.cause;
  if (!c) return { tone: d.state === "ok" ? "good" : "nm", icon: d.state === "ok" ? "check-circle" : "dashed", text: STATE_WORD[d.state] || d.state };
  return { tone: c.tone, icon: TONE_ICON[c.tone] || "info", text: c.realness_said };
}

function sec(title, ic, ...kids) {
  return h("section", { class: "td-sec hx-sec" }, h("h3", { class: "td-sec-h" }, icon(ic), h("span", null, title)), ...kids);
}

function realBar(t) {
  if (!t || !t.total) return null;
  return segbar({ parts: [
    { label: "Confirmed real", value: t.real, color: STATUS_MARK.critical, icon: "x-circle" },
    { label: "Needs a look", value: t.look, color: STATUS_MARK.warning, icon: "eye" },
    { label: "Judged not secret by rule", value: t.by_rule, color: STATUS_MARK.good, icon: "check-circle" },
    { label: "Marked a fixture by a person", value: t.by_person, color: STATUS_MARK.good, icon: "user" },
  ] });
}

function fileRow(f) {
  const box = h("input", { type: "checkbox", class: "hx-pick", value: f.file, "aria-label": "Choose " + f.file,
    checked: f.realness === "look" || null });
  return h("li", { class: "hx-file r-" + f.realness, "data-key": "hx-file:" + f.file },
    h("label", { class: "hx-file-h" }, box, chip(REAL_TONE[f.realness] || "neutral", TONE_ICON[REAL_TONE[f.realness]] || null, f.said),
      h("code", { class: "mono" }, f.file + (f.lines && f.lines.length ? ":" + f.lines.slice(0, 4).join(",") : "")),
      h("span", { class: "muted small" }, " " + plural(f.count, "hit"))), ideLink(f),
    h("p", { class: "small hx-why" }, f.reason || ""));
}

// One row per value (a line repeated in each copy of a part is one value), its copies listed; ticking it ticks
// every file it is in, so one mark covers all its copies.
function groupRow(g) {
  const files = g.files || [g.file];
  const box = h("input", { type: "checkbox", class: "hx-pick", value: g.file, "data-files": JSON.stringify(files),
    "aria-label": "Choose " + g.file + (files.length > 1 ? " and its copies" : ""),
    checked: g.realness === "look" || null });
  return h("li", { class: "hx-file r-" + g.realness, "data-key": "hx-group:" + g.file + ":" + (g.line || "") },
    h("label", { class: "hx-file-h" }, box, chip(REAL_TONE[g.realness] || "neutral", TONE_ICON[REAL_TONE[g.realness]] || null, g.said),
      h("code", { class: "mono" }, g.file + (g.line ? ":" + g.line : "")),
      h("span", { class: "muted small" }, files.length > 1 ? " one value in " + plural(files.length, "file") : "")), ideLink(g),
    files.length > 1 ? h("p", { class: "small hx-copies" }, "Copies: " + files.slice(1, 6).join(", ") + (files.length > 6 ? " and " + (files.length - 6) + " more" : "")) : null,
    h("p", { class: "small hx-why" }, g.reason || ""));
}

function hitFolders(d, again) {
  const covered = new Set(((d.coverage && d.coverage.folders) || []).map((f) => f.folder));
  const active = new Set((d.excluded || []).filter((r) => r.state === "active").map((r) => r.path));
  const folders = Array.from(new Set((d.files || []).map((f) => f.folder).filter(Boolean)))
    .filter((folder) => !covered.has(folder) && !active.has(folder) && !active.has(folder + "/**"));
  if (!folders.length) return null;
  return h("ul", { class: "plain small hx-hit-folders", "data-key": "hx-hit-folders" },
    folders.map((folder) => h("li", { class: "hx-cov-folder", "data-key": "hx-hit-folder:" + folder },
      h("code", { class: "mono" }, folder + "/"), " ", leaveOut(d, folder, again))));
}

function marks(d, again) {
  const files = d.files || [];
  if (!files.length) return null;
  const groups = d.groups || [];
  const rows = groups.length ? groups.map(groupRow).concat(files.filter((f) => f.realness === "noise").map(fileRow)) : files.map(fileRow);
  const reason = h("input", { id: "hx-reason", class: "hx-reason", autocomplete: "off", placeholder: "Why these are fixtures (kept with the mark)" });
  const send = async (verdict) => {
    if (!needPerson()) return;
    const picked = Array.from(document.querySelectorAll(".hx-pick")).filter((x) => x.checked);
    const chosen = Array.from(new Set(picked.flatMap((x) => (x.dataset.files ? JSON.parse(x.dataset.files) : [x.value]))));
    if (!chosen.length) { say("Tick the files first.", "warning"); return; }
    try {
      const out = await api("POST", "/api/projects/" + enc(d.project) + "/checks/secrets/marks",
        Object.assign({ files: chosen, verdict, reason: reason.value.trim() }, signed()));
      const rot = (out.rotation || []).map((r) => r.card + " (" + r.file + ")").join(", ");   // a rotation filed (FR-HLT2)
      say(plural(chosen.length, "file") + (verdict === "fixture" ? " marked fixtures" : " confirmed real") + ". Now: " + out.said + "."
        + (rot ? " Rotation started: " + rot + "." : ""), "good");
      again();
    } catch (e) { say("Not marked: " + e.message, "warning"); }
  };
  return sec(groups.length ? "Is it real? Each value and its copies" : "Is it real? The hits by file", "shield", realBar(d.judged),
    h("ul", { class: "plain hx-files" }, rows),
    hitFolders(d, again),
    h("div", { class: "field" }, h("label", { for: "hx-reason" }, "Reason (needed to mark fixtures)"), reason),
    h("div", { class: "btns", "data-control": "health_secret_mark" },
      button("Mark ticked as fixtures", { icon: "check", kind: "small primary", key: "hx-fixture", "data-control": "health_mark_fixture", onclick: () => send("fixture") }),
      button("Confirm ticked real", { icon: "alert", kind: "small", key: "hx-real", "data-control": "health_confirm_real", onclick: () => send("real") })),
    h("p", { class: "muted small" }, "A mark covers only the lines marked; a value added later is judged again. The Assessment page reads the same marks."));
}

function runner(d) {
  if (!d.runner) return null;
  const roots = d.runner.roots || [];
  const prop = d.runner.proposal;
  return sec("Where the tests run", "terminal", h("p", { class: "small" }, d.runner.words),
    roots.length ? h("ul", { class: "plain small" }, roots.map((r) => h("li", null, h("code", null, r.command), " in ", h("code", null, r.cwd || "the repository's root")))) : null,
    prop ? h("p", { class: "small hx-prop" }, icon("sparkles"), pick(" The project's own automatic checks say: ", " The project's own CI says: "), h("code", null, prop.command),
      " in ", h("code", null, (prop.roots[0] || {}).cwd || "the root"), " (" + prop.note + ").") : null);
}

function repoRead(d) {
  if (!d.repo) return null;
  return sec(pick("Where its automatic checks are read from", "Where CI is read from"), "pipeline", h("p", { class: "small", "data-ud": "" },
    d.repo.slug ? "GitHub " + d.repo.slug + (d.repo.source ? " (" + d.repo.source + ")" : "") : d.repo.why || "no GitHub repository is known"));
}

function ciRuns(d) {
  if (!(d.runs || []).length) return null;
  return sec(pick("Runs read", "CI runs read"), "pipeline", h("ul", { class: "plain small" }, d.runs.slice(0, 5).map((r) => h("li", null,
    chip(r.conclusion === "success" ? "good" : r.conclusion ? "critical" : "nm", null, r.conclusion || r.status || "running"),
    " " + r.name + " " + (r.commit || "") + (r.at ? " · " + ago(r.at) : ""),
    r.url ? h("a", { href: r.url, target: "_blank", rel: "noopener", class: "hx-ext" }, " open on GitHub") : null))));
}

function how(d) {
  const w = d.how || {};
  if (!w.at) return sec("How it ran", "clock", h("p", { class: "muted small" }, "Not run yet: " + (d.what || "") + "."));
  const bits = [["When", ago(w.at)], ["By", (w.person || "?") + (w.persona ? " (" + w.persona + ")" : "")], ["Via", w.via],
    ["Machine", w.machine], ["Took", w.seconds !== undefined && w.seconds !== null ? w.seconds + " s" : null],
    ["Folder", w.cwd || null], ["Repository", w.repo ? w.repo + (w.repo_how ? " (" + w.repo_how + ")" : "") : w.repo_how]];
  return sec("How it ran", "clock", h("dl", { class: "kv hx-kv" }, bits.filter((b) => b[1]).map((b) => h("div", null, h("dt", null, b[0]), h("dd", null, String(b[1]))))),
    (d.evidence || []).length ? h("details", { class: "hl-ev" }, h("summary", null, "Evidence lines"), h("pre", { class: "code" }, d.evidence.join("\n"))) : null);
}

function body(d, again) {
  const c = d.cause || {};
  return h("div", { class: "hx", "data-control": "health_explain" },
    d.summary ? h("p", { class: "hx-sum" }, d.summary) : null,
    c.id ? sec("What to do", "sparkles", h("p", null, c.fix),
      c.platform ? h("p", { class: "muted small" }, "This is a gap in how Rihmasto measures, not a fault in the project.") : null) : null,
    (d.blast || []).length ? sec("How far it reaches", "globe", h("div", { class: "mdl-chips" }, d.blast.map((b) => chip("neutral", null, b)))) : null,
    marks(d, again), ...moreSections(d, again), coverageSection(d, again), runner(d), repoRead(d), ciRuns(d), how(d));
}

function actions(d, again) {
  const out = (d.fixes || []).map((f) => ({ label: f.title, icon: "sparkles", kind: "small primary", key: "hx-fix:" + f.id, control: "fixes_apply",
    onclick: () => confirmFix(f, [d.project], again) }));
  if (d.state !== "gap") {
    out.push({ label: "Run again", icon: "play", kind: "small", key: "hx-run", control: "health_run", onclick: async () => {
      if (!needPerson()) return;
      say("Running " + d.label + "…", "info");
      try {
        const res = await api("POST", "/api/projects/" + enc(d.project) + "/checks/" + enc(d.check) + "/run", signed());
        say(d.label + ": " + res.result.summary, res.result.verdict === "passed" ? "good" : "warning");
        again();
      } catch (e) { say("Not run: " + e.message, "warning"); }
    } });
  }
  const hand = handoffAction(d);
  if (hand) out.push(hand);
  out.push({ label: "Ask Rihma", icon: "message-square", kind: "small", key: "hx-ask", onclick: () => {
    openAssistant();
    askRihma("Why is " + d.check + " " + (STATE_WORD[d.state] || d.state) + " on this project, is it real, and what should I do?");
  } });
  return out;
}

/* Open the drawer on one check of a project; onChange runs after a mark, a fix or a run (the page repaints). */
export function openExplain(pid, key, onChange) {
  const again = () => { if (onChange) onChange(); openExplain(pid, key, onChange); };
  openDrawer({ title: key, sub: "Reading…", icon: "pulse", load: async () => {
    const d = await api("GET", "/api/projects/" + enc(pid) + "/checks/explain?check=" + enc(key));
    const c = d.cause || {};
    return { title: d.label + " (" + d.check + ")", sub: c.title || (d.state === "ok" ? "Passed" : ""), state: stateChip(d),
      what: c.means || d.what, body: () => body(d, again), actions: actions(d, again) };
  } });
}

/* The check named by the route's query (#/p/<pid>/checks?explain=<check>), or null. */
export function explainFromRoute() {
  const q = (window.location.hash || "").split("?")[1] || "";
  return new URLSearchParams(q).get("explain");
}
