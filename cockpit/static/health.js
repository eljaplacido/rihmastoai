/* Health (kernel/checks/, FR-CHK1; FR-HLT1): the checks a project runs for maintenance and administration, each
   with its last result, its cause (what it means, whether it is real, its fix), its trend and when it last ran, Run
   now, Explain, and a builder to enable one; the project's now-vs-target strip; the factory-wide Health page (a
   headline split by realness, the cause board and the Health map); and Home's card when something needs a person.
   A result is passed, failed or not measured with why: not measured is never shown as passed, and a fixture or a
   missing link is never shown as a failure. */

import { pick, emptyState, technical } from "./words.js";
import { S, $, h, fill, icon, chip, api, act, say, signed, needPerson, enc, button, card, empty, pageHead, skeleton,
  ago, link, nav, openModal, closeModal, plural } from "./core.js";
import { segbar, STATUS_MARK, impactLine } from "./charts.js";
import { matrix, strip, table } from "./scorecard.js";      // the Health map and the now-vs-target strip (FR-SCO1)
import { confirmFix } from "./fixes.js";                     // one confirmation for a fix on every project it fits
import { openExplain, explainFromRoute } from "./health_explain.js";   // meaning, realness, blast radius, fix
import { projectSweepBar, runCauseButton, everywhereBar } from "./health_sweep.js";   // checks as one job (FR-HLT2)
import { timelineCard, mapSparks } from "./health_timeline.js";   // Health over 30 days (FR-HLT2)
import { openAssistant, send as askRihma } from "./assistant.js";
import { evalsCard, evalsFactoryCard } from "./evals.js";
import { itopsCard } from "./itops.js";   // what IT checks here and why (FR-ITO1)
import { governPanel } from "./govern.js";   // now vs should, audit or enforce here (FR-GVA1)

const VERDICT = {
  passed: ["good", "check-circle", "Passed"], failed: ["critical", "x-circle", "Failed"],
  "not measured": ["nm", "dashed", "Not measured"], "not run yet": ["neutral", "clock", "Not run yet"],
  "needs a look": ["warning", "eye", "Needs a look"],
};
// What a check stands at from its cause (kernel/checks/health.py standing): a setup gap is not measured, not failed
const stood = (c) => c.standing || c.state;
const EVERY = [["", "On demand only"], ["15m", "Every 15 minutes"], ["1h", "Every hour"], ["6h", "Every 6 hours"],
  ["1d", "Every day"]];
const TREND_CLASS = { passed: "ok", failed: "bad", "not measured": "nm" };
const TONE_ICON = { critical: "x-circle", warning: "eye", nm: "dashed", good: "check-circle", neutral: "info" };

export function verdictChip(state) {
  const [tone, ic, word] = VERDICT[state] || VERDICT["not measured"];
  return chip(tone, ic, word, { "data-verdict": state });
}

const checksOf = (pid) => "/api/projects/" + enc(pid) + "/checks";
const keyPath = (pid, key) => checksOf(pid) + "/" + enc(key);

function trend(rows) {
  return h("span", { class: "hl-trend", role: "img", "aria-label": "Last results: " + (rows.map((t) => t.verdict).join(", ") || "none") },
    rows.map((t) => h("span", { class: "hl-sq " + (TREND_CLASS[t.verdict] || "nm"), tip: t.verdict + " · " + ago(t.at) })));
}

function settingsLine(c) {
  const parts = Object.entries(c.config || {}).map(([k, v]) => k + ": " + (Array.isArray(v) ? v.join(", ") : String(v)));
  if (c.every) parts.push("every " + c.every + (c.paused ? " (paused: its schedule waits for Resume)" : ""));
  if ((c.on_fail || []).length) parts.push("on failure: " + c.on_fail.join(" and "));
  return parts.join(" · ");
}

function openCheckDetail(pid, c, again) {
  const last = c.last || null;
  const rows = (c.trend || []).slice().reverse();
  const body = h("div", { class: "au-body" },
    h("div", { class: "mdl-chips" }, verdictChip(stood(c)),
      last ? h("span", { class: "muted small" }, "Last run " + ago(last.at) + (last.via ? " · " + last.via : "")) : h("span", { class: "muted small" }, "Not run yet")),
    last ? h("p", null, last.summary) : h("p", { class: "muted" }, c.what),
    h("dl", { class: "kv" },
      h("div", null, h("dt", null, "What this checks"), h("dd", null, c.what || c.label)),
      settingsLine(c) ? h("div", null, h("dt", null, "Settings"), h("dd", null, settingsLine(c))) : null),
    last && (last.evidence || []).length
      ? h("div", null, h("b", null, "Full evidence output"), h("pre", { class: "con-out" }, last.evidence.join("\n")))
      : h("p", { class: "muted small" }, "No raw evidence log recorded for the last run."),
    rows.length ? h("div", null, h("b", null, "Recent runs (" + rows.length + ")"),
      h("ul", { class: "plain" }, rows.map((t) => h("li", { class: "small" }, verdictChip(t.verdict), " ", h("span", { class: "muted" }, ago(t.at) + " (" + t.at + ")"))))) : null,
    h("div", { class: "btns" },
      button("Ask Rihma about this result", { icon: "sparkles", kind: "small primary", key: "health-ask:" + c.check, onclick: () => {
        openAssistant();
        askRihma("[UI focus · Health check " + c.check + "] State: " + c.state + ". Summary: "
          + (last ? last.summary : c.what) + (last && (last.evidence || []).length ? ". Evidence: " + last.evidence.slice(0, 8).join(" | ") : "")
          + ". Explain what happened, whether it matters for this project, and what you recommend next.");
      } }),
      button("Run again now", { icon: "play", kind: "small", key: "health-rerun-modal:" + c.check, onclick: () => act(body, async () => {
        if (!needPerson()) return;
        const out = await api("POST", keyPath(pid, c.check) + "/run", signed());
        say(c.label + ": " + out.result.verdict + ". " + out.result.summary, out.result.verdict === "passed" ? "good" : "warning");
        await again();
      }) })));
  openModal(c.label + " (" + c.check + ")", body, { icon: "pulse", wide: true });
}

function checkRow(pid, c, again) {
  const last = c.last || null;
  const tools = h("div", { class: "mdl-tools" });
  const detail = button("View result", { icon: "eye", kind: "small", key: "health-detail:" + c.check,
    aria: "View full result for " + c.label, onclick: () => openCheckDetail(pid, c, again) });
  const run = button(c.running ? "Running" : "Run now", { icon: "play", kind: "small", key: "health-run:" + c.check,
    "data-control": "health_run", disabled: c.running, aria: "Run " + c.label + " now" });
  run.addEventListener("click", () => act(tools, async () => {
    if (!needPerson()) return;
    say("Running " + c.label + "…", "info");
    const out = await api("POST", keyPath(pid, c.check) + "/run", signed());
    say(c.label + ": " + (VERDICT[out.result.verdict] || [0, 0, out.result.verdict])[2] + ". " + out.result.summary,
      out.result.verdict === "passed" ? "good" : out.result.verdict === "failed" ? "warning" : "info");
    await again();
  }));
  // Pause keeps the settings, schedule and what a failure does (Resume turns it back on); removing them is its own,
  // confirmed act (FR-CHK1)
  const paused = c.paused || null;
  const ctl = paused ? { "data-control": "checks_resume" } : { "data-control": "checks_pause" };
  const hold = button(paused ? "Resume" : "Pause", Object.assign({ icon: paused ? "play" : "pause", kind: "small", key: "health-pause:" + c.check,
    aria: (paused ? "Resume " : "Pause ") + c.label }, ctl));
  hold.addEventListener("click", () => act(tools, async () => {
    if (!needPerson()) return;
    await api("POST", keyPath(pid, c.check) + (paused ? "/resume" : "/pause"),
      Object.assign(paused ? {} : { reason: "paused on Health" }, signed()));
    say(paused ? c.label + " resumed: it runs on its schedule again." : c.label + " paused: its settings are kept; Resume turns it back on.", "good");
    await again();
  }));
  const off = button("Remove its settings", { icon: "x", kind: "small quiet", key: "health-disable:" + c.check,
    "data-control": "health_disable", aria: "Remove " + c.label + " and its settings" });
  off.addEventListener("click", () => {
    const sure = button("Remove " + c.label, { icon: "x", kind: "small primary", key: "health-disable-sure:" + c.check,
      "data-control": "health_disable", onclick: () => act(sure, async () => {
        if (!needPerson()) return;
        await api("POST", keyPath(pid, c.check) + "/disable", signed());
        closeModal();
        say(c.label + " removed with its settings.", "good");
        await again();
      }) });
    openModal("Remove " + c.label + "?", h("div", null,
      h("p", null, "This turns the check off and removes its settings, its schedule and what a failure does; turning it on again means entering them again. Its past results stay in the ledger."),
      h("p", { class: "muted small" }, "To stop it for a while and keep its settings, use Pause instead."),
      h("div", { class: "btns" }, sure, button("Keep it", { kind: "small", key: "health-disable-keep:" + c.check, onclick: () => closeModal() }))),
    { icon: "alert" });
  });
  const explain = button("Explain", { icon: "info", kind: "small primary", key: "health-explain:" + c.check,
    "data-control": "health_explain", aria: "What " + c.label + " means, whether it is real and how to fix it", onclick: () => openExplain(pid, c.check, again) });
  tools.append(explain, detail, run, hold, off);
  const cause = c.cause || null;
  return h("li", { class: "mdl-row" + (cause ? " r-" + cause.realness : "") + (paused ? " paused" : ""), "data-key": "check:" + c.check },
    h("div", { class: "mdl-main", "data-ud": "" },      // each check's name and summary are the catalogue's (kernel)
      h("b", null, c.label), h("span", { class: "mono muted small" }, " " + c.check),
      h("div", { class: "mdl-chips" }, verdictChip(stood(c)), cause ? chip(cause.tone, TONE_ICON[cause.tone] || null, cause.realness_said, { "data-realness": cause.realness }) : null,
        paused ? chip("warning", "pause", "paused", { "data-paused": "", tip: "Paused by " + paused.person + " " + ago(paused.at) + (paused.why ? ": " + paused.why : "") }) : null,
        last ? h("span", { class: "muted small" }, "ran " + ago(last.at) + (last.via ? " · " + last.via : "")) : null, trend(c.trend || [])),
      cause ? h("p", { class: "hl-cause-line", "data-cause": cause.id }, h("b", null, cause.title + ". "), cause.means + " ",
        h("span", { class: "hl-cause-fix" }, "Fix: " + cause.fix)) : null,
      last ? h("p", { class: "hl-sum" }, last.summary) : h("p", { class: "muted small" }, c.what),
      settingsLine(c) ? h("p", { class: "muted small" }, settingsLine(c)) : null,
      last && (last.evidence || []).length ? h("details", { class: "hl-ev" }, h("summary", null, "Evidence"),
        h("pre", { class: "code" }, last.evidence.join("\n"))) : null),
    tools);
}

// -- the builder: enable a check -------------------------------------------------------------------------

function optionInput(name) {
  const id = "hl-o-" + name;
  return h("div", { class: "field", "data-option": name }, h("label", { for: id }, name === "deny"
    ? "deny (licences, comma between)" : name), h("input", { id, autocomplete: "off", spellcheck: "false" }));
}

function readOptions(form, check) {
  const config = {};
  (check.options || []).forEach((name) => {
    const el = form.querySelector("#hl-o-" + name);
    const v = el ? el.value.trim() : "";
    if (!v) return;
    if (name === "deny" || name === "exclude") config[name] = v.split(",").map((s) => s.trim()).filter(Boolean);
    else if (/^\d+$/.test(v)) config[name] = parseInt(v, 10);
    else if (v === "true" || v === "false") config[name] = v === "true";
    else config[name] = v;
  });
  return config;
}

// A check's name for a business reader: what it tells them, with the technical name in brackets where it helps.
const CHECK_PLAIN = { ci: "Automatic checks on each change", dependencies: "Known weaknesses in the parts it uses",
  licences: "Licences of the parts it uses", sbom: "Software parts list (SBOM)", probe: "Is it online?",
  executions: "Did its scheduled jobs run?", secrets: "Passwords or keys left in the code", repo_gate: "Quality check on new code",
  security_gate: "Security check on new code", tests: "Its own tests", custom: "A check of your own (IT)", deployment: "Is each deployment up and current?" };
export function checkLabel(c) { return technical() ? c.label : CHECK_PLAIN[c.kind] || c.label; }
export function enableForm(catalogue, onEnable, opts) {
  const o = opts || {};
  // The checks suggested for the solution type first, marked (kernel/checks/recommend.py), then the rest.
  const rec = o.recommended || { kinds: [], missing: [] };
  const ranked = rec.kinds.map((k) => catalogue.find((c) => c.kind === k)).filter(Boolean)
    .concat(catalogue.filter((c) => !rec.kinds.includes(c.kind)));
  const kind = h("select", { id: "hl-kind" }, ranked.map((c) => h("option", { value: c.kind },
    checkLabel(c) + (rec.kinds.includes(c.kind) ? " (recommended for " + rec.label + ")" : ""))));
  if (rec.missing.length) kind.value = rec.missing[0];
  const name = h("input", { id: "hl-name", autocomplete: "off", spellcheck: "false", placeholder: "prod" });
  const every = h("select", { id: "hl-every" }, EVERY.map(([v, l]) => h("option", { value: v }, l)));
  const sig = h("input", { type: "checkbox", id: "hl-f-signal" });
  const chg = h("input", { type: "checkbox", id: "hl-f-change" });
  const what = h("p", { class: "muted small", id: "hl-what" });
  const opts2 = h("div", { class: "hl-opts" });
  // the command, timeout and shell fields are an IT person's: folded for anyone else, never removed
  const optsBox = technical() ? opts2 : h("details", { class: "hl-adv" }, h("summary", null, "Advanced (IT)"), opts2);
  const form = h("div", { class: "hl-form" });
  const pick = () => catalogue.find((c) => c.kind === kind.value) || catalogue[0];
  const show = () => {
    const c = pick();
    fill(what, c.what + (c.needs.length ? " Needs: " + c.needs.join(", ") + "." : ""));
    fill(opts2, (c.options || []).map(optionInput));
    // >>> conn: Test connection beside each option that takes an address (FR-RCH3)
    import("./conntest.js").then((m) => m.decorateOptions(opts2, o.pid || (location.hash.match(/^#\/p\/([^/?]+)/) || [])[1] || "")).catch(() => {});
    // <<< conn
    if (c.every && !o.keepEvery) every.value = c.every;
  };
  kind.addEventListener("change", show);
  const save = button(o.label || "Enable the check", { icon: "check", kind: "primary", key: o.key || "health-enable",
    "data-control": o["data-control"] || "health_enable" });
  save.addEventListener("click", () => act(form, async () => {
    if (!needPerson()) return;
    const c = pick();
    const key = c.kind + (name.value.trim() ? ":" + name.value.trim().toLowerCase().replace(/[^a-z0-9-]+/g, "-") : "");
    await onEnable(key, { config: readOptions(form, c), every: every.value || null,
      on_fail: [sig.checked ? "signal" : null, chg.checked ? "change" : null].filter(Boolean) });
  }));
  fill(form, h("div", { class: "row2" }, h("div", { class: "field" }, h("label", { for: "hl-kind" }, "Check"), kind),
    h("div", { class: "field" }, h("label", { for: "hl-name" }, "Name (optional, for several of one kind)"), name)),
  what, optsBox, h("div", { class: "field" }, h("label", { for: "hl-every" }, "Schedule"), every),
  h("fieldset", { class: "hl-fs" }, h("legend", null, "When it fails"),
    h("label", { class: "chk", for: "hl-f-signal" }, sig, technical() ? " Log a signal in the delivery square" : " Log a new request on Flow of work"),
    h("label", { class: "chk", for: "hl-f-change" }, chg, " Open a change proposal")),
  o.extra || null, h("div", { class: "btns" }, save));
  show();
  return form;
}

// -- a project's Health tab -----------------------------------------------------------------------------

export function viewChecks(p) {
  const pid = p.meta.id;
  const box = h("div", { class: "hl-tab" }, checksHead(), h("p", { class: "muted" }, "Loading…"));
  drawChecks(box, pid).catch((e) => { if (box.isConnected) fill(box, checksHead(), empty("alert", e.message)); });
  return h("div", { style: { display: "contents" } }, box, governPanel(pid, "health"));
}

function checksHead() {
  return h("div", { class: "q" }, h("h2", { id: "view-title", tabindex: "-1" }, "Health"),
    h("p", null, pick("Is this project still healthy after it shipped? Its checks: tests, automatic checks on each change, the software "
      + "it depends on, leaked passwords, licences, whether it answers, and its quality checks, each passed, failed or not measured with why.",
    "Is this project still healthy after it shipped? Its checks: tests, CI/CD, dependencies, secrets, "
      + "licences, probes and gates, each passed, failed or not measured with why.")));
}

const GOAL_PRESETS = [
  { key: "code", icon: "check-circle", title: "Code & automated tests", kinds: ["tests", "ci", "repo_gate"],
    desc: "Verify tests and automatic checks pass on every change." },
  { key: "sec", icon: "shield", title: "Secrets & security", kinds: ["secrets", "security_gate"],
    desc: "Catch leaked API keys, passwords, or risky code changes." },
  { key: "deps", icon: "package", title: "Libraries & licences", kinds: ["dependencies", "licences", "sbom"],
    desc: "Flag vulnerable packages or restricted open-source licences." },
  { key: "live", icon: "globe", title: "Live URL uptime", kinds: ["probe", "executions"],
    desc: "Confirm your running service answers HTTP requests or scheduled jobs ran." },
];

function goalPresets(catalogue, form) {
  const avail = new Set((catalogue || []).map((c) => c.kind));
  const choose = (preset) => {
    const pickKind = preset.kinds.find((k) => avail.has(k));
    const sel = form.querySelector("#hl-kind");
    if (sel && pickKind) {
      sel.value = pickKind;
      sel.dispatchEvent(new Event("change"));
      sel.focus();
      say("Selected '" + pickKind + "' for " + preset.title + ". Review options below and click Enable.", "info");
    }
  };
  return h("div", { class: "hl-guide", "data-key": "hl-presets" },
    h("div", { class: "hd" },
      h("span", { class: "small muted" }, "Not sure what to test? Pick a goal to pre-fill the right check:"),
      button("Ask Rihma what to test", { icon: "sparkles", kind: "small", key: "hl-ask-suggest", onclick: () => {
        openAssistant();
        askRihma("[UI focus · Health] Look at this project's codebase and solution type. Which health checks should I enable first, what specific thing should each one test, and which ones are not needed yet?");
      } })),
    h("div", { class: "hl-presets" }, GOAL_PRESETS.filter((p) => p.kinds.some((k) => avail.has(k))).map((p) =>
      h("button", { type: "button", class: "hl-preset", "data-key": "hl-goal:" + p.key, onclick: () => choose(p) },
        h("b", null, icon(p.icon), p.title),
        h("span", null, p.desc)))));
}

async function drawChecks(box, pid) {
  const data = await api("GET", checksOf(pid));
  if (!box.isConnected) return;
  const again = () => drawChecks(box, pid);
  const form = enableForm(data.catalogue || [], async (key, body) => {
    await api("POST", keyPath(pid, key) + "/enable", Object.assign(body, signed()));
    say(key + " enabled.", "good");
    await again();
  }, { recommended: data.recommended });
  const c = data.counts || {};
  const grid = await api("GET", "/api/scorecard?area=health&project=" + enc(pid)).catch(() => null);
  if (!box.isConnected) return;
  fill(box, checksHead(),
    h("p", { class: "hl-line", id: "hl-line" }, icon(data.failing.length ? "alert" : "pulse"), h("span", null, cap(data.line) + ".")),
    grid && (grid.rows || []).length ? card({ title: pick("Now against what it should have", "Now vs target"), icon: "gauge", id: "hl-strip",
      info: "The checks this kind of project should have, each as it stands now. Press one to see what it means and how to fix it." },
    h("div", { id: "hl-strip-tiles", "data-ud": "" }, strip(Object.assign({}, grid, { columns: (grid.columns || []).map((x) => Object.assign({}, x, { label: checkLabel({ kind: x.key, label: x.label }) })) }),
      { onCell: (cell, r, col) => openExplain(pid, (/[?&]explain=([^&]+)/.exec(cell.evidence_href || "") || [0, col.key])[1], again) }))) : null,
    projectSweepBar(pid, data, again),
    h("div", { class: "mdl-chips hl-counts" }, verdictChip("passed"), h("span", null, String(c.passed || 0)), verdictChip("failed"),
      h("span", null, String(c.failed || 0)), c["needs a look"] ? verdictChip("needs a look") : null,
      c["needs a look"] ? h("span", null, String(c["needs a look"])) : null, verdictChip("not measured"), h("span", null, String(c["not measured"] || 0))),
    data.impact ? impactLine(data.impact, "health") : null,
    card({ title: "Checks", icon: "pulse", id: "hl-list-card" }, h("ul", { class: "emb-list", id: "hl-list",
      "data-control": data.checks.length ? null : "health_run" },
      data.checks.length ? data.checks.map((x) => checkRow(pid, x, again))
        : h("li", null, emptyState("checks", null, { icon: "pulse", what: "No check enabled yet.",
          how: pick("Turn one on below; its result appears here after its first run.", "Enable one below; its result and last run appear here.") })))),
    timelineCard(pid, again),                        // Health over 30 days (health_timeline.js, FR-HLT2)
    card({ title: "Enable a check", icon: "plus", id: "hl-new", info: "A check that runs the project's own code (tests, "
      + "a custom command, the repo gate) is enabled by a persona the console allows here." }, recLine(data), goalPresets(data.catalogue || [], form), h("div", { "data-control": "health_enable" }, form)),
    evalsCard(pid),                                  // Gnomon's audits and evals (evals.js, FR-EVL1)
    itopsCard(pid),                                  // the IT check set, by solution type (itops.js, FR-ITO1)
    h("p", { class: "small" }, h("a", { href: "#/health", "data-key": "hl-all:" + pid }, "Health across every project")));
  if (nav.refreshShell) nav.refreshShell();
  const asked = explainFromRoute();          // #/p/<pid>/checks?explain=<check>: open that check's Explain
  if (asked && !box.dataset.explained) { box.dataset.explained = asked; openExplain(pid, decodeURIComponent(asked), again); }
}

// What the solution type starts from, and which of it is not on yet.
function recLine(data) {
  const rec = data.recommended;
  if (!rec || !rec.kinds.length) return null;
  const name = (k) => checkLabel((data.catalogue || []).find((c) => c.kind === k) || { kind: k, label: k });
  return h("p", { class: "small", id: "hl-rec", "data-key": "hl-rec" }, h("b", null, "Recommended for " + rec.label + ": "),
    rec.kinds.map(name).join(", ") + ". " + (rec.missing.length ? "Not on yet: " + rec.missing.map(name).join(", ") + "." : "All of them are on."));
}

function cap(s) { s = String(s || ""); return s.charAt(0).toUpperCase() + s.slice(1); }

// -- the factory-wide Health page (FR-HLT1) ---------------------------------------------------------------
// A headline split by realness, the Health map (projects x check kinds, each cell opening its Explain drawer) and
// the cause board (why things are red or grey, grouped across projects, each with its fix). Nothing here counts a
// fixture as a leak or a missing link as a failure.

const REALNESS = [["real", "critical", "x-circle", "Real failures"], ["look", "warning", "eye", "Need a look"],
  ["setup", "nm", "dashed", "Setup gaps"], ["noise", "good", "check-circle", "Judged not real"]];

function explainKey(cell, col) {
  const m = /[?&]explain=([^&]+)/.exec((cell && cell.evidence_href) || "");
  return m ? decodeURIComponent(m[1]) : col.key;
}

function headlineCard(data) {
  const hd = data.headline || {};
  const tiles = REALNESS.map(([k, tone, ic, label]) => {
    const n = k === "noise" ? hd.noise : hd[k];
    const sub = k === "setup" && hd.fixable ? hd.fixable + " Rihma can fix" : k === "noise" ? "secret hits" : "";
    return h("a", { class: "card hl-kpi hl-real r-" + k, href: "#/health", "data-key": "hl-kpi:" + k, "aria-label": label + ": " + (n || 0),
      onclick: (e) => { e.preventDefault(); const el = document.querySelector('[data-realness="' + k + '"]'); if (el) { el.scrollIntoView({ block: "center" }); el.focus(); } } },
      h("span", { class: "muted small" }, chip(tone, ic, label)), h("b", { class: "hl-kpi-n" }, String(n || 0)),
      sub ? h("span", { class: "muted small" }, sub) : null);
  });
  const parts = (data.causes || []).reduce((acc, g) => { acc[g.realness] = (acc[g.realness] || 0) + g.count; return acc; }, {});
  return h("div", { class: "hl-head" },
    h("p", { class: "hl-line", id: "hl-failing" }, icon(hd.real ? "alert" : "pulse"), h("span", { "data-ud": "" }, cap(data.line) + ".")),
    h("div", { class: "kpi-strip hl-kpis" }, tiles),
    segbar({ parts: REALNESS.map(([k, tone, ic, label]) => ({ label: label + " (project checks)", value: parts[k] || 0,
      color: STATUS_MARK[tone === "nm" ? "neutral" : tone], icon: ic, hatch: tone === "nm" })), none: "Nothing is red or grey.",
    impact: data.impact, impactKey: "health" }));
}

function realFailures(data) {
  const real = (data.causes || []).filter((g) => g.realness === "real");
  if (!real.length) return null;
  return card({ title: pick("What is really broken", "Real failures"), icon: "alert", id: "hl-real" },
    h("ul", { class: "plain", id: "hl-failing-list" }, real.flatMap((g) => g.projects.map((m) => h("li", { "data-key": "hl-fail:" + m.project + ":" + m.check },
      chip("critical", "x-circle", g.realness_said), " ", h("a", { href: m.href, "data-ud": "" }, m.title + ": " + labelOf(data, m.check)),
      h("span", { class: "muted small", "data-ud": "" }, " " + m.said))))));
}

function labelOf(data, key) {
  for (const p of data.projects || []) {
    const c = (p.checks || []).find((x) => x.check === key);
    if (c) return c.label;
  }
  return key;
}

function fixesOf(fixes, g) {
  return fixes.filter((f) => f.area === "health" && (f.cause === g.id || String(f.cause).startsWith(g.id + ":")));
}

function causeRow(g, max, fixes, again) {
  const mine = fixesOf(fixes, g);
  const tone = g.tone === "nm" ? "neutral" : g.tone;
  const bar = h("span", { class: "hl-bar-track" }, h("span", { class: "hl-bar st-fill st-" + (g.tone || "neutral"),
    style: { width: Math.max(4, g.count / max * 100) + "%" } }));
  const hits = g.hits && (g.hits.look || g.hits.noise || g.hits.real)
    ? " · " + [g.hits.real ? g.hits.real + " real" : "", g.hits.look ? plural(g.hits.look, "value") + " to look at" : "",
      g.hits.repeats ? "repeated in " + plural(g.hits.repeats, "more copy", "more copies") : "",       // one value, its copies
      g.hits.noise ? g.hits.noise + " judged not secret" : ""].filter(Boolean).join(", ") : "";
  const shared = Object.keys(g.shared || {}).length ? " · " + Object.entries(g.shared).map(([r, ps]) => ps.length + " projects share one copy of the code").join("; ") : "";
  const list = h("ul", { class: "plain hl-cause-projects" }, g.projects.map((m) => h("li", { "data-key": "hl-cm:" + g.id + ":" + m.project },
    h("a", { href: m.href, "data-ud": "" }, m.title), " ", h("span", { class: "muted small", "data-ud": "" }, m.said),
    button("Explain", { icon: "eye", kind: "small quiet", key: "hl-explain:" + m.project + ":" + m.check,
      "data-control": "health_explain", onclick: () => openExplain(m.project, m.check, again) }))));
  return h("li", { class: "hl-cause r-" + g.realness, "data-key": "hl-cause:" + g.id, "data-realness": g.realness, tabindex: "-1" },
    h("div", { class: "hl-cause-top" }, chip(tone, TONE_ICON[g.tone] || "info", g.realness_said),
      h("b", { "data-ud": "" }, g.title), h("span", { class: "hl-cause-n" }, plural(g.count, "project")), bar),
    h("p", { class: "small", "data-ud": "" }, g.means + hits + shared),
    h("p", { class: "small hl-cause-fix" }, icon("sparkles"), h("span", { "data-ud": "" }, " " + g.fix)),
    h("div", { class: "btns" },
      mine.map((f) => kernelWords(button((f.projects.length > 1 ? "Apply to " + f.projects.length + ": " : "") + f.title, { icon: "check", kind: "small primary",
        key: "hl-cause-fix:" + f.id, control: "fixes_apply", onclick: () => confirmFix(f, f.projects, again) }))),
      runCauseButton(g, again),                      // the cause's checks again, as one job (FR-HLT2)
      button("Ask Rihma", { icon: "message-square", kind: "small", key: "hl-cause-ask:" + g.id, onclick: () => {
        openAssistant();
        askRihma("Why are my projects showing \"" + g.title + "\"? Is it real, and what should I do?");
      } })),
    h("details", { class: "hl-cause-more" }, h("summary", null, "The " + plural(g.count, "project") + " it reaches"), list));
}

// A button whose words are the kernel's (a fix's own title): shown as written, like any record's text.
function kernelWords(el) { el.setAttribute("data-ud", ""); return el; }

function causeBoard(data, fixes, again) {
  const groups = data.causes || [];
  if (!groups.length) {
    return h("p", { class: "hl-line" }, icon("check-circle"), h("span", null, "Nothing is red or grey: every enabled check measured and passing."));
  }
  const max = Math.max(...groups.map((g) => g.count), 1);
  return h("ol", { class: "plain hl-causes", id: "hl-causes-list" }, groups.map((g) => causeRow(g, max, fixes, again)));
}

function plainColumns(grid) {
  return Object.assign({}, grid, { columns: (grid.columns || []).map((c) => Object.assign({}, c, { label: checkLabel({ kind: c.key, label: c.label }) })) });
}

function mapCard(grid, again) {
  if (!(grid.rows || []).length) {
    return card({ title: "Health map", icon: "table", id: "hl-map" }, h("p", { class: "muted" }, "No project yet: add or adopt one, and its checks appear here."));
  }
  const shown = plainColumns(grid);
  return card({ title: "Health map", icon: "table", id: "hl-map", info: "Each project against the checks its kind of project should have. "
    + "Press a cell to see what it means, whether it is real and how to fix it." },
  h("div", { id: "hl-map-grid" }, matrix(shown, { title: "Project", control: null,
    onCell: (c, r, col) => openExplain(r.project, explainKey(c, col), again) })),
  h("details", { class: "hl-map-table" }, h("summary", null, "The same as a table"), table(shown)),
  mapSparks());                                      // each project's real problems over 30 days (FR-HLT2)
}

export async function renderHealth(seq) {
  const main = $("#main");
  const done = skeleton(main, "Health");
  let data, grid, fixes;
  try {
    [data, grid, fixes] = await Promise.all([api("GET", "/api/checks"),
      api("GET", "/api/scorecard?area=health" + (S.persona ? "&persona=" + enc(S.persona) : "")),
      api("GET", "/api/fixes").catch(() => ({ fixes: [] }))]);
  } finally { done(); }
  if (seq !== S.seq) return;
  document.title = "Health · Rihmasto";
  const again = () => renderHealth(S.seq);
  const none = !data.projects || data.projects.every((p) => !p.checks.length);
  const healthFixes = (fixes.fixes || []).filter((f) => f.area === "health");
  const enableAll = healthFixes.filter((f) => f.kind === "enable");
  fill(main, pageHead("Health", pick("Is anything really broken, or just noisy? Every project's checks, each problem with what it means, "
    + "whether it is real and the one fix Rihma can do for you.",
  "Every project's checks by cause: real failures, values to look at, setup gaps Rihma can fix, and hits judged not real."), { icon: "pulse" }),
  none ? h("div", { class: "note hl-none", "data-key": "hl-none" }, icon("info"), h("span", null, pick("No health checks are on yet, so nothing is measured. "
    + "Rihma can turn on the checks each kind of project should have.", "No check is enabled on any project, so nothing is measured.")),
  enableAll.length ? button("Rihma: turn on the suggested checks", { icon: "sparkles", kind: "small primary", key: "hl-enable-target", control: "fixes_apply",
    onclick: () => confirmFix(enableAll[0], enableAll[0].projects, again) }) : null) : null,
  headlineCard(data),
  everywhereBar(data, again),                        // every failing check, every project's, as one job (FR-HLT2)
  realFailures(data),
  card({ title: pick("Why things are red or grey", "Causes, worst first"), icon: "alert", id: "hl-causes" }, causeBoard(data, healthFixes, again)),
  mapCard(grid, again),
  card({ title: "By project", icon: "folder", id: "hl-projects" }, projectsTable(data.projects || [])),
  card({ title: "Enable a check on several projects", icon: "plus", id: "hl-all-new" }, severalForm(data, again)),
  evalsFactoryCard());                               // every project's latest Gnomon audits (FR-EVL1)
}

function projectsTable(projects) {
  if (!projects.length) return empty("folder", "No project yet.");
  return h("div", { class: "tbl" }, h("table", null,
    h("thead", null, h("tr", null, h("th", null, "Project"), h("th", null, "Checks"), h("th", null, "Last run"))),
    h("tbody", null, projects.map((p) => {
      const ran = p.checks.map((x) => x.last && x.last.at).filter(Boolean).sort().pop();
      return h("tr", { "data-key": "hl-p:" + p.project },
        h("th", null, h("a", { href: link(p.project, "checks") }, p.title || p.project)),
        h("td", null, p.checks.length ? h("div", { class: "mdl-chips" }, p.checks.map((x) => h("span", { class: "hl-cell" },
          verdictChip(stood(x)), h("span", { class: "small" }, " " + x.label)))) : h("span", { class: "muted" }, "none enabled")),
        h("td", null, ran ? ago(ran) : h("span", { class: "muted" }, "never")));
    }))));
}

function severalForm(data, again) {
  const picks = h("div", { class: "hl-picks", role: "group", "aria-label": "Projects" }, (data.projects || []).map((p) =>
    h("label", { class: "chk", for: "hl-pp-" + p.project }, h("input", { type: "checkbox", id: "hl-pp-" + p.project, value: p.project,
      class: "hl-pp" }), " " + (p.title || p.project))));
  return enableForm(data.catalogue || [], async (key, body) => {
    const projects = [...document.querySelectorAll(".hl-pp")].filter((x) => x.checked).map((x) => x.value);
    if (!projects.length) { say("Tick the projects first.", "warning"); return; }
    await api("POST", "/api/checks/enable", Object.assign(body, { check: key, projects }, signed()));
    say(key + " enabled on " + projects.length + " project" + (projects.length === 1 ? "" : "s") + ".", "good");
    await again();
  }, { label: "Enable on these projects", key: "health-enable-all", "data-control": "health_enable_all",
    extra: h("fieldset", { class: "hl-fs" }, h("legend", null, "Projects"), picks) });
}

// -- Home: checks failing or not measured ----------------------------------------------------------------

export async function healthCard(box) {
  if (!box) return;
  let data;
  try { data = await api("GET", "/api/checks"); } catch (e) { return; }
  const hd = data.headline || {};
  // Home nudges only when a check failed, needs a look or cannot measure; a suggested check
  // not yet on, or a project with no code yet, is Health's to say
  const blocked = (data.causes || []).some((g) => g.realness === "setup" && !["target_gap", "no_code"].includes(g.id));
  if (!box.isConnected || (!hd.real && !hd.look && !blocked)) { if (box.isConnected) fill(box); return; }
  // a failing check is named once; then the causes that are not real failures
  const failing = (data.failing || []).slice(0, 3).map((f) => h("li", null,
    chip("critical", TONE_ICON.critical, "failing"), " ", h("span", { "data-ud": "" }, f)));
  const top = (data.causes || []).filter((g) => g.realness !== "noise" && !(failing.length && g.realness === "real"))
    .slice(0, Math.max(1, 3 - failing.length));
  fill(box, card({ title: cap(data.line), icon: hd.real ? "alert" : "pulse", id: "home-health-card", cls: "setup-card" },
    h("ul", { class: "plain small" }, failing.concat(top.map((g) => h("li", null, chip(g.tone, TONE_ICON[g.tone] || null, g.realness_said), " ",
      h("span", { "data-ud": "" }, g.title + " (" + plural(g.count, "project") + ")"))))),
    h("div", { class: "btns" }, h("a", { href: "#/health", class: "btn primary", "data-key": "home:health" }, icon("pulse"),
      h("span", { class: "lbl" }, "Open Health")))));
}
