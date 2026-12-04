/* Development now (FR-DEV3): who works on what, where, now, on this computer and on every machine a person registered.
   The project's view (#/p/<pid>/devlive) and the top page (#/devlive, grouped by project) draw the same parts, top to
   bottom: the sentence and the window, the key figures, the machines strip (each machine's reading level, when it
   was last read and how, and only the actions that apply), the sessions, what is not committed yet, the branches,
   the IDE windows, then on the top page what is not attributed yet, the relay tokens and Report from any tool; last,
   what cannot be seen and why. Re-read every 15 s while in view; a re-read never reads a machine over ssh. A business
   owner sees plain words: no tokens, commands or paths. */

import { S, h, fill, icon, chip, api, enc, button, say, signed, needPerson, plural, openModal, closeModal, segmented, act, AuthError } from "./core.js";
import { datum, pick, emptyState, localDateTime, technical } from "./words.js";
import { askButton } from "./devboard.js";
import { reachButton } from "./asks.js";
import { wipReading } from "./wip.js";
import { readingButton, readNowButton, forgetButton, importButton, tokenNewButton, tokensCard, intakeHelp, unattributedCard, call } from "./devlive_setup.js";

const POLL_MS = 15000;
const F = { window: "24h" };
const OUTCOME_TONE = { passed: "good", failed: "critical", unknown: "neutral" };

function base(path) { return String(path || "").split(/[\\/]/).filter(Boolean).pop() || String(path || ""); }

// -- an ask to the agent on another machine ------------------------------------------------------------------------

export function askThere(pid, machine, to, text, again) {
  if (!pid) { say("Map the folder to a project first: an ask belongs to a project.", "warning"); return; }
  const box = h("textarea", { id: "dl-ask-text", "data-key": "dl-ask-text", rows: "4", "aria-label": "The ask" }, text || "");
  const go = button("Put the ask", { icon: "send", kind: "small primary", key: "dl-ask-put", control: "ask_put",
    onclick: (e) => act(e.currentTarget.parentElement, async () => {
      if (!needPerson() || !box.value.trim()) return;
      const out = await api("POST", "/api/projects/" + enc(pid) + "/asks", Object.assign({ to: to || "coding-agent", machine, text: box.value.trim(),
        why: "", expects: "" }, signed()));
      closeModal();
      say(out.said, "good");
      if (again) again();
    }) });
  openModal("Ask " + (to || "the agent") + " on " + machine, h("div", null,
    h("p", { class: "small" }, "The ask waits in the project's agent channel: copy it into the session on " + machine + ", or give it a reply link."),
    box, h("div", { class: "btns" }, go)), { icon: "send" });
}

// -- the parts ----------------------------------------------------------------------------------------------------

function figures(v, top) {
  const f = v.figures || {};
  const nm = (x) => (x === null || x === undefined ? "not measured" : String(x));
  const t = f.tests;
  const tile = (key, label, value, sub) => h("div", { class: "dl-fig", "data-key": "dl-fig:" + key },
    h("span", { class: "dl-fig-v" }, value), h("span", { class: "small" }, label), sub ? h("span", { class: "small muted" }, sub) : null);
  return h("div", { class: "dl-figs" },
    tile("active", "Working now", String(f.active || 0)),
    tile("machines", "Machines read", (f.machines_read || 0) + " of " + (f.machines_known || 0)),
    tile("uncommitted", "Uncommitted changes", nm(f.uncommitted)),
    tile("tests", "Tests", t ? t.outcome : "not measured", t ? (t.machine ? "on " + t.machine + ", " : "") + localDateTime(t.at) : null),
    tile("waiting", "Waiting on a person", String(f.waiting || 0)),
    top ? tile("unattributed", "Not attributed", String(f.unattributed || 0)) : null);
}

function facet(name, f) {
  return h("li", { class: "small" }, f.measured ? icon("check") : icon("dashed"), " " + name + (f.measured ? "" : ": " + (f.why || "not measured")));
}

function machineCard(m, ctx) {
  const acts = m.actions || [];
  const tech = technical();
  const btn = [];
  if (tech && acts.includes("read")) btn.push(readNowButton(m, ctx.again));
  if (tech && acts.includes("reading")) btn.push(readingButton(m, ctx.again));
  if (tech && acts.includes("relay")) btn.push(tokenNewButton(ctx.machines, ctx.projects, ctx.again, m.machine));
  if (tech && acts.includes("import")) btn.push(importButton(m, ctx.again));
  if (tech && acts.includes("test")) btn.push(reachButton(m.machine, ctx.projects, "Test connection"));
  if (acts.includes("ask")) btn.push(button("Ask the agent there", { icon: "send", kind: "small quiet", key: "dl-ask:" + m.machine, control: "ask_put",
    onclick: () => askThere(ctx.pid || (m.draft && m.draft.project), m.machine, "coding-agent", m.draft ? m.draft.text : "", ctx.again) }));
  if (tech && acts.includes("forget")) btn.push(forgetButton(m, ctx.again));
  const when = m.here ? "now" : m.last_at ? localDateTime(m.last_at) + (m.how ? " (" + m.how + ")" : "") : "never";
  return h("li", { class: "dl-machine", "data-key": "dl-machine:" + m.machine },
    h("div", { class: "dl-machine-h" }, icon(m.here ? "monitor" : "server"), h("b", null, m.machine + (m.here ? " (this computer)" : "")),
      chip(m.tone || "neutral", null, m.word)),
    h("p", { class: "small", "data-ud": "" }, m.said),
    h("p", { class: "small muted" }, "Last read: " + when),
    tech ? h("ul", { class: "dl-facets" }, facet("sessions", m.facets.sessions), facet("git", m.facets.git), facet("IDE", m.facets.ide)) : null,
    m.fix && m.fix.length ? h("ol", { class: "small dl-fix" }, m.fix.map((s) => h("li", { "data-ud": "" }, s))) : null,
    m.draft ? button("Send to the agent on " + m.machine, { icon: "send", kind: "small", key: "dl-draft:" + m.machine, control: "ask_put",
      onclick: () => askThere(ctx.pid || m.draft.project, m.machine, m.draft.to, m.draft.text, ctx.again) }) : null,
    btn.length ? h("div", { class: "btns" }, btn) : null);
}

function machinesStrip(v, ctx) {
  return h("section", { class: "card dl-machines", "aria-labelledby": "dl-machines-h" },
    h("header", { class: "card-head" }, h("span", { class: "card-ic" }, icon("server")), h("h3", { class: "card-t", id: "dl-machines-h" }, "Machines"),
      h("span", { class: "card-tools" }, chip("info", null, pick("All projects", "All projects (platform-wide)")))),
    h("ul", { class: "dl-machine-list" }, (v.machines || []).map((m) => machineCard(m, ctx))));
}

function sessionRow(r, ctx) {
  const tech = technical();
  const where = tech ? [r.folder, r.branch].filter(Boolean).join(" · ") : base(r.folder);
  const t = r.test;
  const files = r.files_count ? h("details", { class: "small", "data-key": "dl-files:" + r.lane },
    h("summary", null, plural(r.files_count, "file") + " touched"), h("ul", null, (r.files || []).map((f) => h("li", { class: "mono", "data-ud": "" }, f)))) : null;
  const pid = r.project || ctx.pid;
  const open = r.href ? h("a", { href: r.href, class: "btn small quiet", "data-key": "dl-lane:" + r.lane }, icon("bot"), h("span", { class: "lbl" }, "Open in the Swarm")) : null;
  const ask = !r.here ? button("Ask the agent there", { icon: "send", kind: "small", key: "dl-ask-lane:" + r.lane, control: "ask_put",
    onclick: () => askThere(pid, r.machine, r.harness, r.waiting ? "You are waiting on a person: what do you need?" : "", ctx.again) }) : null;
  return h("li", { class: "dl-row" + (r.active ? " on" : ""), "data-key": "dl-row:" + r.lane },
    h("div", { class: "dl-row-who" }, h("b", null, (r.person ? r.person + " · " : "") + r.harness_label), h("span", { class: "small muted" }, " on " + r.machine)),
    h("div", { class: "dl-row-where small", "data-ud": "" }, where || "", r.matched_by && tech ? h("span", { class: "muted" }, " (" + r.matched_by + ")") : null),
    h("div", { class: "dl-row-now small" }, r.waiting ? chip("warning", "alert", "waits on a person") : null,
      datum(r.now || r.last_prompt || (r.active ? "working" : "idle"))),
    h("div", { class: "dl-row-tests small" }, t ? chip(OUTCOME_TONE[t.outcome] || "neutral", null, "tests " + t.outcome) : h("span", { class: "muted" }, "no test run read"),
      t && tech ? h("span", { class: "mono muted" }, " " + (t.command || "")) : null, files),
    h("div", { class: "dl-row-when small muted" }, r.last_active_at ? "last " + localDateTime(r.last_active_at) : ""),
    h("div", { class: "dl-row-reach small" }, r.reach ? chip(r.reach.tone || "neutral", "signal", r.reach.word) : null),
    h("div", { class: "btns" }, open, ask));
}

function rowsCard(rows, ctx, grouped) {
  const body = grouped
    ? grouped.map((g) => h("div", { class: "dl-group" }, h("h4", null, h("a", { href: g.href }, g.title), " ", h("span", { class: "small muted" }, plural(g.active, "active session"))),
      h("ul", { class: "dl-rows" }, g.rows.map((r) => sessionRow(r, ctx)))))
    : h("ul", { class: "dl-rows" }, rows.map((r) => sessionRow(r, ctx)));
  return h("section", { class: "card dl-sessions", "data-key": "dl-rows", "aria-labelledby": "dl-rows-h" },
    h("header", { class: "card-head" }, h("span", { class: "card-ic" }, icon("bot")), h("h3", { class: "card-t", id: "dl-rows-h" }, "Who is working on what, where, now")),
    rows.length ? body : emptyState(ctx.pid ? "devlive" : "devlive_all"));
}

function wipCardOf(v, ctx) {
  if (!v.wip || !v.wip.length) return null;
  return h("section", { class: "card dl-wip", "data-key": "dl-wip", "aria-labelledby": "dl-wip-h" },
    h("header", { class: "card-head" }, h("span", { class: "card-ic" }, icon("edit")), h("h3", { class: "card-t", id: "dl-wip-h" }, "Not committed yet")),
    v.wip.map((g) => {
      const box = h("div", { class: "dl-wip-one" });
      wipReading(ctx.pid, g.reading, box);
      return h("div", { "data-key": "dl-wip:" + g.machine }, h("p", { class: "small" }, h("b", null, g.machine), " · ", datum(technical() ? g.folder : base(g.folder))), box,
        g.machine !== ctx.here ? button("Ask the agent to commit", { icon: "send", kind: "small", key: "dl-commit-ask:" + g.machine, control: "ask_put",
          onclick: () => askThere(ctx.pid, g.machine, "coding-agent", "Commit what is ready" + (g.branch ? " on " + g.branch : "") + " and say what is left.", ctx.again) }) : null);
    }));
}

function branchLine(b) {
  const bits = [b.last_commit_at ? localDateTime(b.last_commit_at) : "", b.ahead !== undefined && b.ahead !== null ? b.ahead + " ahead" : "",
    b.behind !== undefined && b.behind !== null ? b.behind + " behind" : "", b.session ? "session " + b.session : ""].filter(Boolean);
  return h("li", null, h("span", { class: "mono" }, b.name), " ", h("span", { class: "muted" }, bits.join(" · ")));
}

function branchesCard(v) {
  if (!v.branches || !v.branches.length || !technical()) return null;
  return h("section", { class: "card dl-branches", "data-key": "dl-branches", "aria-labelledby": "dl-branches-h" },
    h("header", { class: "card-head" }, h("span", { class: "card-ic" }, icon("merge")), h("h3", { class: "card-t", id: "dl-branches-h" }, "Branches")),
    v.branches.map((g) => h("div", null, h("p", { class: "small" }, h("b", null, g.machine), " · ", datum(g.folder)),
      h("ul", { class: "dl-list small" }, (g.branches || []).map(branchLine)))));
}

function ideCard(v) {
  if (!v.ide || !v.ide.length) return null;
  return h("section", { class: "card dl-ide", "data-key": "dl-ide", "aria-labelledby": "dl-ide-h" },
    h("header", { class: "card-head" }, h("span", { class: "card-ic" }, icon("code")), h("h3", { class: "card-t", id: "dl-ide-h" }, "IDE windows")),
    h("ul", { class: "dl-list small" }, v.ide.map((w) => h("li", null, h("b", null, w.app || w.name || "IDE"), " · ", datum(technical() ? (w.folder || w.cwd || "") : base(w.folder || w.cwd)),
      " · ", h("span", { class: "muted" }, (w.machine ? w.machine + " · " : "") + (w.at || w.last_at ? localDateTime(w.at || w.last_at) : ""))))));
}

function cannotCard(v) {
  const lines = v.cannot_see || [];
  if (!lines.length) return null;
  return h("section", { class: "card dl-cannot", "data-key": "dl-cannot", "aria-labelledby": "dl-cannot-h" },
    h("header", { class: "card-head" }, h("span", { class: "card-ic" }, icon("eye")), h("h3", { class: "card-t", id: "dl-cannot-h" }, "What cannot be seen")),
    h("ul", { class: "dl-list small" }, lines.map((l) => h("li", { "data-ud": "" }, l))));
}

// -- the views ----------------------------------------------------------------------------------------------------

function shell(title, top, read, draw) {
  const said = h("p", { class: "lede dl-said", "data-key": "dl-said", "data-ud": "" });
  const holder = h("div", { class: "dl-body", "aria-live": "polite" }, h("p", { class: "muted" }, "Reading development on every machine…"));
  const win = h("span", { class: "dl-win", "data-control": "devlive_window" },
    segmented("dl-window", [["now", "Now"], ["24h", "24 hours"], ["7d", "7 days"]], F.window, (v) => { F.window = v; paint(); },
      { label: "Time window" }));
  const readAll = h("span", { class: "dl-read-all" });
  const box = h("div", { class: "dl-view", "data-id": top ? "devlive_all" : "devlive" },
    h("div", { class: "dl-head" }, h("h2", { class: "dl-title" }, icon("activity"), " " + title), win, readAll,
      askButton(top ? "Who is working on what, across my machines?" : "Who is working on this project now?", "Ask Rihma", "dl-ask-rihma")), said, holder);
  let last = "";
  async function paint(quiet) {
    let v;
    try { v = await read(); }
    catch (e) {
      if (e instanceof AuthError || !box.isConnected) return;
      fill(holder, h("p", { class: "td-err" }, icon("alert"), " Development now could not be read: " + e.message));
      return;
    }
    const key = JSON.stringify([v.said, v.figures, (v.machines || []).map((m) => [m.level, m.last_at]), (v.rows || []).map((r) => [r.lane, r.last_active_at])]);
    if (quiet && key === last) return;
    last = key;
    said.textContent = v.said;
    const ssh = (v.machines || []).filter((m) => (m.actions || []).includes("read"));
    fill(readAll, ssh.length && technical() ? button("Read machines now", { icon: "refresh", kind: "small", key: "dl-read-all", "data-control": "devlive_pull",
      onclick: (e) => act(e.currentTarget.parentElement, async () => {
        for (const m of ssh) { const out = await call.pull(m.machine); say(out.said, out.verdict === "ok" ? "good" : "warning"); }
        paint();
      }) }) : null);
    fill(holder, draw(v, () => paint()));
  }
  paint();
  const timer = setInterval(() => {
    if (!box.isConnected) { clearInterval(timer); return; }
    if (document.visibilityState === "visible") paint(true);
  }, POLL_MS);
  return box;
}

async function projectsList() {
  try {
    const got = await api("GET", "/api/projects");
    return (Array.isArray(got) ? got : got.projects || []).filter((p) => !String(p.id).startsWith("_")).map((p) => ({ id: p.id, title: p.title }));
  }
  catch (e) { return []; }
}

export function render(p) {
  const pid = p.meta.id;
  let projects = null;
  return shell("Development now", false, () => api("GET", "/api/projects/" + enc(pid) + "/devlive?window=" + enc(F.window)), (v, again) => {
    const ctx = { pid, again, machines: v.machines || [], projects: projects || [{ id: pid, title: v.title }], here: (v.machines || []).find((m) => m.here) };
    if (!projects) projectsList().then((x) => { projects = x; });
    ctx.here = ctx.here ? ctx.here.machine : null;
    return [figures(v, false), machinesStrip(v, ctx), rowsCard(v.rows || [], ctx), wipCardOf(v, ctx), branchesCard(v), ideCard(v), cannotCard(v)];
  });
}

export async function renderDevlive(seq) {
  const main = document.querySelector("#main");
  if (!main) return;
  document.title = "Development now · Rihmasto";
  const projects = await projectsList();
  if (seq !== undefined && seq !== S.seq) return;
  const persona = enc(S.persona || "");
  fill(main, shell("Development now", true, () => api("GET", "/api/devlive?window=" + enc(F.window) + "&persona=" + persona), (v, again) => {
    const ctx = { pid: null, again, machines: v.machines || [], projects, here: null };
    const tech = technical() && v.technical;
    return [figures(v, true), machinesStrip(v, ctx), rowsCard(v.rows || [], ctx, v.projects || []),
      unattributedCard(v.unattributed, projects, again), tech ? tokensCard(v.tokens, v.machines || [], projects, again) : null,
      tech && v.intake ? intakeHelp(v.intake, null) : null, cannotCard(v)];
  }));
}
