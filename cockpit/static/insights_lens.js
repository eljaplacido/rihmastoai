/* Insights per persona (FR-INS2; FB-0017, FB-0022, FB-0014; kernel/insights_lens.py): Insights opens on a lens,
   who is asking, defaulting to the person's persona. Each lens answers its 3-5 questions from the records, every
   answer a card: one plain sentence, its impact, a figure, the rows behind it (each opening its records or the drill
   drawer) and the one action that moves the needle most: a fix Rihma applies on one signed confirmation, the place
   it is done, or the play-test record. Ask Rihma answers the same question from the same records.

   Under the questions:
     - the tester's play-test map (playtest.js) and IT's and the developer's "What runs where" (one row per part
       its files say it runs: provider, environments, whether a check watches it, what to change);
     - the lens's fix queue (fixqueue.js), and for the business owner, product owner and compliance the judgement
       quality card at the head (judgement_card.js);
     - "Now vs should" by perspective (insights_matrix.js), the lens's first; under "By area" every area's own
       scorecard, each cell opening the drill drawer with its reason, records and fix; per area a bar of projects.
   The seven dimension tabs stay under "All figures". Classes only (insights.css), no inline styles. */

import { S, h, fill, icon, api, button, chip, enc, AuthError, plural } from "./core.js";
import { openAssistant, send as askRihma } from "./assistant.js";
import { matrix } from "./scorecard.js";
import { openDrawer } from "./tracedrawer.js";
import { confirmFix } from "./fixes.js";
import { playtestSection, recordDialog } from "./playtest.js";
import { TONE, cellDrawer, setUpForMe, areasOf, areaList, ask } from "./nowshould.js";
import { perspectiveMatrix } from "./insights_matrix.js";
import { judgementCard, JUDGEMENT_LENSES } from "./judgement_card.js";   // producer, judges, decider (FR-JDG1)
import { fixQueuePanel } from "./fixqueue.js";   // the lens's fix queue, ranked by impact (FR-FIX1-AC-9)

export const LENSES = [["business_owner", "Business owner"], ["product_owner", "Product owner"], ["developer", "Developer"],
  ["it", "IT and admin"], ["operations", "Operations"], ["compliance", "Compliance"], ["end_user", "Tester"],
  ["ai_architect", "AI architect"]];   // eight lenses (FR-INS2-AC-9)
const LENS_OF = { concept_evaluator: "business_owner", stakeholder: "business_owner" };
const STATE_ICON = { failing: "x-circle", look: "eye", not_measured: "dashed", gap: "plus", suggested: "sparkles",
  ok: "check-circle", na: "info", unavailable: "key", paused: "pause" };

export function lensOf(persona) {
  const p = persona || "business_owner";
  return LENSES.some((l) => l[0] === p) ? p : LENS_OF[p] || "business_owner";
}

// ?lens=<id> in the address (a scorecard cell, Ask Rihma's Take me there) picks the lens.
export function lensFromRoute() {
  const m = /[?&]lens=([a-z_]+)/.exec(location.hash || "");
  return m && LENSES.some((l) => l[0] === m[1]) ? m[1] : null;
}

function figureOf(f) {
  if (!f || f.value === null || f.value === undefined) return null;
  return h("span", { class: "lq-fig" }, h("b", null, String(f.value)), f.of !== undefined ? h("small", null, " of " + f.of) : null,
    f.unit ? h("small", null, " " + f.unit) : null, f.floor ? h("small", null, " at least") : null);
}

function rowDrawer(q, r) {
  const sec = r.security;
  const comp = r.component;
  const body = [];
  if (sec) {
    body.push(h("section", { class: "td-sec" }, h("h3", { class: "td-sec-h" }, icon("shield"), h("span", null, "Secret-scan hits, as Health judges them")),
      h("p", null, sec.said + " (" + sec.source + ")."),
      sec.to_look.length ? h("ul", { class: "plain" }, sec.to_look.map((f) => h("li", null, h("code", null, f.file), " · " + f.said + (f.reason ? ": " + f.reason : "")))) : null));
    if (sec.other.length) {
      body.push(h("section", { class: "td-sec" }, h("h3", { class: "td-sec-h" }, icon("alert"), h("span", null, "Other security findings")),
        h("ul", { class: "plain" }, sec.other.map((f) => h("li", null, chip(f.severity === "high" || f.severity === "critical" ? "critical" : "warning", null, f.severity), " ",
          f.title, f.file ? h("small", { class: "muted mono" }, " " + f.file + (f.line ? ":" + f.line : "")) : null,
          f.suggestion ? h("p", { class: "small muted" }, f.suggestion) : null)))));
    }
  }
  if (comp) {
    body.push(h("section", { class: "td-sec" }, h("h3", { class: "td-sec-h" }, icon("server"), h("span", null, "What it is")),
      h("ul", { class: "plain small" }, [comp.kind_said + (comp.provider ? " on " + comp.provider : ""),
        comp.environments.length ? "Environments: " + comp.environments.join(", ") : "No environment named in its files",
        "Folder: " + comp.folder + (comp.dirs.length ? " · " + comp.dirs.join(", ") : ""),
        comp.checked.by.length ? "Checked by: " + comp.checked.by.join(", ") : (comp.checked.on || []).length ? "Turned on, not measuring yet: " + comp.checked.on.join(", ")
          : comp.checked.would.length ? "Would be checked by: " + comp.checked.would.join(" or ") : "Needs no check"]
        .map((t) => h("li", null, t))),
      comp.stub ? h("p", { class: "td-err" }, icon("alert"), h("span", null, "A placeholder: " + comp.stub.path + ":" + comp.stub.line + " says \"" + comp.stub.text + "\"")) : null,
      comp.findings.length ? h("ul", { class: "plain small" }, comp.findings.map((f) => h("li", null, f.title + " (" + f.file + ":" + (f.line || 1) + ", " + f.assessment + ")"))) : null));
  }
  openDrawer({ title: r.label, sub: q.question, icon: comp ? "server" : sec ? "shield" : "insight",
    state: { tone: TONE[r.state] || "neutral", icon: STATE_ICON[r.state] || "info", text: String(r.value) },
    what: r.why || q.answer, source: comp && comp.source && comp.source.path ? { path: comp.source.path, line: comp.source.line, label: "Where its files say so" } : null,
    body: body.length ? h("div", null, body) : null,
    actions: [r.href ? { label: "Open its records", icon: "arrow-right", href: r.href, key: "lq-row-open" } : null,
      { label: "Ask Rihma about it", icon: "sparkles", key: "lq-row-ask", control: "assistant",
        onclick: (e, d) => { d.close(); openAssistant(); askRihma(q.ask + " (" + r.label + ")"); } }].filter(Boolean),
    record: r.component || r.security ? null : r, recordId: r.label });
}

function actionButton(q, pid, repaint) {
  const a = q.action;
  if (!a) return null;
  if (a.kind === "fix") {
    const f = a.fix;
    const pids = pid ? [pid] : (f.critical ? f.projects.slice(0, 1) : f.projects);
    return button(f.title, { icon: "sparkles", kind: "small primary", key: "lq-fix:" + q.id, control: "fixes_apply",
      tip: f.impact, onclick: () => confirmFix(f, pids, repaint) });
  }
  if (a.kind === "playtest") {
    return button(a.label, { icon: "gamepad", kind: "small primary", key: "lq-play:" + q.id, "data-control": "playtest_record",
      onclick: async () => { const data = await api("GET", "/api/projects/" + enc(a.project) + "/playtest"); recordDialog(a.project, data, null, repaint); } });
  }
  return h("a", { class: "btn small primary", href: a.href, "data-key": "lq-go:" + q.id }, icon("arrow-right"), h("span", { class: "lbl" }, a.label));
}

function questionCard(q, ctx) {
  const st = q.state || "ok";
  return h("article", Object.assign({ class: "card lq st-" + (TONE[st] || "neutral"), "data-question": q.id, "aria-labelledby": "lq-h-" + q.id },
    q.id === "since" ? { "data-control": "insights_since" } : {}),
    h("header", { class: "lq-head" }, h("span", { class: "lq-ic", "aria-hidden": "true" }, icon(STATE_ICON[st] || "info")),
      h("h3", { class: "lq-q", id: "lq-h-" + q.id }, q.question), figureOf(q.figure)),
    h("p", { class: "lq-a", "data-ud": "" }, q.answer),
    q.impact ? h("p", { class: "lq-impact small" }, h("b", null, "Impact: "), q.impact) : null,
    q.rows.length ? h("ul", { class: "plain lq-rows" }, q.rows.map((r) => h("li", null,
      h("button", { type: "button", class: "lq-row st-" + (TONE[r.state] || "neutral"), "data-control": "insights_lens",
        "aria-label": r.label + ": " + r.value, onclick: () => rowDrawer(q, r) },
      h("span", { class: "lq-dot", "aria-hidden": "true" }, icon(STATE_ICON[r.state] || "info")),
      h("span", { class: "lq-l", "data-ud": "" }, r.label), h("span", { class: "lq-v" }, String(r.value)))))) : null,
    h("div", { class: "btns lq-acts" }, actionButton(q, ctx.pid, ctx.repaint),
      ask(q.ask + (ctx.title ? " (" + ctx.title + ")" : ""), "Ask Rihma", "lq-ask:" + q.id)));
}

function infraSection(pid) {
  const box = h("section", { class: "card ifr", "data-panel": "infra", "aria-labelledby": "ifr-h" }, h("p", { class: "muted" }, "Reading what it runs…"));
  api("GET", "/api/projects/" + enc(pid) + "/infra").then((r) => {
    const parts = r.components || [];
    const head = h("header", { class: "card-head" }, h("h3", { class: "card-t", id: "ifr-h" }, icon("server"), " What runs where"),
      h("span", { class: "card-tools" }, (r.environments || []).map((e) => chip("neutral", null, e))));
    if (!parts.length) {
      fill(box, head, h("div", { class: "nm-box" }, icon("dashed"), h("div", null, h("p", null, r.said),
        ask("Where does this project run, and how do I tell Rihmasto?", "Ask Rihma where it runs", "ifr-ask"))));
      return;
    }
    const q = { question: "What runs where, and is it checked?", ask: "What infrastructure does this project run, and is it checked?" };
    const rows = parts.map((c) => {
      const state = c.stub || c.findings.length ? "look" : { checked: "ok", unchecked: "gap", na: "na" }[c.checked.state];
      const row = { label: c.label, value: c.checked.state === "checked" ? "checked by " + c.checked.by.join(", ") : c.checked.state === "na" ? "notes only" : (c.checked.on || []).length ? "on, not measuring yet" : "nothing checks it",
        state, why: [c.provider, c.environments.join(", "), c.stub ? "placeholder at " + c.stub.path + ":" + c.stub.line : null].filter(Boolean).join("; "),
        href: "#/p/" + enc(pid) + "/itops", component: c };
      return h("button", { type: "button", class: "ifr-row st-" + (TONE[state] || "neutral"), "data-control": "insights_lens", onclick: () => rowDrawer(q, row) },
        h("span", { class: "ifr-k" }, icon(c.kind === "multiplayer" ? "gamepad" : c.kind === "database" ? "layers" : c.kind === "network" ? "signal" : "server"), " " + c.kind_said),
        h("span", { class: "ifr-l" }, c.label), h("span", { class: "ifr-e" }, c.environments.length ? c.environments.join(" · ") : "—"),
        h("span", { class: "ifr-c" }, chip(TONE[state] || "neutral", STATE_ICON[state] || "info", row.value)));
    });
    fill(box, head, h("p", { class: "small", "data-ud": "" }, r.said),
      h("div", { class: "ifr-table", role: "list" }, rows),
      (r.concerns || []).length ? h("details", { class: "pt-more" }, h("summary", null, plural(r.concerns.length, "thing") + " to change"),
        h("ul", { class: "plain" }, r.concerns.map((c) => h("li", null, chip(c.tone === "critical" ? "critical" : c.tone === "nm" ? "nm" : "warning", null, c.id.replace("_", " ")), " ",
          c.said, h("small", { class: "muted" }, " · " + c.impact), " ", h("a", { href: c.href }, "Open"))))) : null,
      (r.examples || []).length ? h("p", { class: "small muted" }, plural(r.examples.length, "file") + " in example or output folders left out (not where it runs).") : null);
  }).catch((e) => { if (!(e instanceof AuthError)) fill(box, h("p", { class: "nm-box" }, icon("alert"), " What it runs could not be read: " + e.message + ".")); });
  return box;
}

function nowVsShould(m, ctx) {
  const grid = m.grid;
  const again = ctx.repaint;
  return h("section", { class: "card lq-nvs", "aria-labelledby": "lq-nvs-h", "data-control": "insights_cell" },
    h("header", { class: "card-head" }, h("h3", { class: "card-t", id: "lq-nvs-h" }, icon("gauge"), " Now vs should"),
      h("span", { class: "card-tools small muted" }, "by perspective; the " + m.title.toLowerCase() + "'s first")),
    perspectiveMatrix(m.matrix, ctx),
    h("details", { class: "lq-byarea" }, h("summary", null, "By area: each area's own reading"), ctx.pid ? null : areaList(areasOf(grid)),
      matrix(grid, { control: "insights_cell", title: ctx.pid ? "Area" : "Project", rowHref: (r) => "#/p/" + enc(r.project) + "/insights",
        onCell: (c, r, col) => api("GET", "/api/fixes" + (ctx.pid ? "?project=" + enc(ctx.pid) : "")).then((fx) => cellDrawer(c, r, col, fx.fixes || [], again))
          .catch(() => cellDrawer(c, r, col, [], again)) })));
}

/* The lens bar and everything under it, drawn into `box`; `pid` fixes the scope to one project. */
export async function drawLens(box, pid, opts) {
  const o = opts || {};
  const chosen = o.lens || lensFromRoute() || lensOf(S.persona);
  const redraw = (lens) => drawLens(box, pid, Object.assign({}, o, { lens }));
  const bar = h("div", { class: "ins-seg lq-lenses", role: "group", "aria-label": "Whose questions", "data-control": "insights_lens" },
    LENSES.map(([id, label]) => h("button", { type: "button", class: "seg-b" + (id === chosen ? " on" : ""), "aria-pressed": String(id === chosen),
      "data-lens": id, onclick: () => redraw(id) }, label)));
  fill(box, bar, h("p", { class: "muted" }, "Reading the records…"));
  let m;
  try {
    m = await api("GET", "/api/insights/lens?persona=" + enc(chosen) + (pid ? "&project=" + enc(pid) : ""));
  } catch (e) {
    if (e instanceof AuthError) throw e;
    fill(box, bar, h("div", { class: "nm-box" }, icon("alert"), h("p", null, "This lens could not be read: " + e.message + ". Nothing here means zero.")));
    return null;
  }
  const title = pid ? ((S.projects || []).find((x) => x.id === pid) || {}).title || pid : null;
  const ctx = { pid, title, repaint: () => redraw(chosen) };
  let setup = null;
  if (pid) {
    const fx = await api("GET", "/api/fixes?project=" + enc(pid)).catch(() => ({ fixes: [] }));
    const mine = (fx.fixes || []).filter((f) => !f.critical);
    setup = mine.length ? button("Set it up for me", { icon: "sparkles", kind: "primary", key: "lq-setup", "data-control": "set_up_for_me",
      tip: plural(mine.length, "fix", "fixes") + " Rihma can apply here, signed once", onclick: () => setUpForMe(pid, title, fx.fixes, ctx.repaint) }) : null;
  }
  const tester = m.lens === "end_user" && pid;
  const infra = (m.lens === "it" || m.lens === "developer") && pid;
  fill(box, h("div", { class: "lq-bar" }, bar, setup),
    h("p", { class: "lq-lede" }, h("b", null, m.title + (pid ? " · " + title : " · every project") + ": "), m.line + "."),
    JUDGEMENT_LENSES.includes(m.lens) ? judgementCard(pid) : null,
    h("div", { class: "lq-grid" }, m.questions.map((q) => questionCard(q, ctx))),
    fixQueuePanel(pid, m.lens),
    tester ? playtestSection(pid) : null, infra ? infraSection(pid) : null,
    nowVsShould(m, ctx));
  return m;
}
