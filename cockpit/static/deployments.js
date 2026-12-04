/* Followed deployments (FR-DPL1..3): the places a project already runs that Rihmasto did not put there, read
   read-only. The Destinations view shows them in a panel under its head: each card says its state, tier, whether its
   address is up, which commit or version runs and since when, how far that is from the code line, and its recent
   failed deploys and error lines (masked). Check now, What changed, Edit and Stop following are signed with the
   person chip; Check all is a job with live progress. Not measured is hatched with its reason and fix, never red and
   never "0". Ask Rihma proposes the same writes (follow_deployment, unfollow_deployment, check_deployment), which its
   Confirm sends to these routes, signed. */

import { h, fill, icon, chip, api, act, say, signed, needPerson, enc, button, ago, AuthError } from "./core.js";
import { emptyState } from "./words.js";
import { watch } from "./progress.js";
import { followForm } from "./deployments_form.js";

const base = (pid) => "/api/projects/" + enc(pid) + "/deployments";
const STATE = {
  configured: ["info", "settings", "Configured"], healthy: ["good", "check-circle", "Healthy"],
  failing: ["critical", "x-circle", "Failing"], "not measured": ["nm", "dashed", "Not measured"],
};
const TIER = { dev: ["neutral", "flask", "dev"], test: ["info", "flask", "test"], prod: ["warning", "flag", "prod"] };
const READER = { version_url: "version address", gh_deployments: "GitHub Deployments", gh_actions: "GitHub Actions",
  gh_release: "GitHub release", gh_pages: "GitHub Pages", ssh: "SSH" };

const nameOf = (d) => d.id.split(":").slice(1).join(":");

function stateChip(d) {
  const [tone, ic, word] = STATE[d.state] || STATE["not measured"];
  return chip(tone, ic, word, { "data-key": "dpl-state:" + nameOf(d), "data-state": d.state });
}

function tierChip(d) {
  const t = TIER[(d.details || {}).tier] || TIER.prod;
  return chip(t[0], t[1], t[2] + " · " + d.environment, { "data-key": "dpl-tier:" + nameOf(d) });
}

function upLine(d) {
  const up = (d.details || {}).up;
  if (!up) return d.url ? h("p", { class: "dst-line muted small", "data-key": "dpl-up:" + nameOf(d) }, icon("pulse"),
    h("span", null, "Up: not read yet")) : null;
  const words = up.state === "up" ? "Up: " + up.status + " in " + up.ms + " ms" + (up.tls_days ? ", TLS " + up.tls_days + " days" : "")
    : up.state === "down" ? "Down: " + (up.why || "status " + up.status) : "Not measured: " + (up.why || "not read");
  return h("p", { class: "dst-line" + (up.state === "down" ? " bad" : up.state === "up" ? "" : " dpl-nm"),
    "data-key": "dpl-up:" + nameOf(d) }, icon(up.state === "up" ? "check-circle" : up.state === "down" ? "x-circle" : "dashed"),
    h("span", null, words));
}

function deployedLine(d) {
  const dep = (d.details || {}).deployed;
  if (!dep) return null;
  const parts = [(dep.commit || "").slice(0, 7), dep.version, dep.at ? "deployed " + ago(dep.at) : null,
    "via " + (READER[dep.kind] || dep.kind)].filter(Boolean);
  const text = h("span", { class: "dpl-sha" }, "Runs " + parts.join(" · "));
  return h("p", { class: "dst-line", "data-key": "dpl-deployed:" + nameOf(d) }, icon("code"),
    dep.link ? h("a", { href: dep.link, target: "_blank", rel: "noopener noreferrer" }, text) : text);
}

function driftChip(d) {
  const dr = (d.details || {}).drift;
  if (!dr) return null;
  const n = (k) => (dr[k] === null || dr[k] === undefined ? "?" : dr[k]);
  const map = {
    same: ["good", "check", "same as " + dr.branch], behind: ["warning", "clock", n("behind") + " behind " + dr.branch],
    ahead: ["info", "arrow-right", n("ahead") + " ahead of " + dr.branch], diverged: ["warning", "merge", "diverged from " + dr.branch],
  };
  const [tone, ic, words] = map[dr.state] || ["nm", "dashed", "drift not measured"];
  return chip(tone, ic, words, { "data-key": "dpl-drift:" + nameOf(d), title: null, tip: dr.why || null });
}

function failsLine(d) {
  const det = d.details || {};
  const fails = det.failures || [];
  const logs = det.logs;
  if (!fails.length && !logs) return null;
  const said = [fails.length ? fails.length + " failed deploy" + (fails.length === 1 ? "" : "s") : null,
    logs ? logs.errors + " error line" + (logs.errors === 1 ? "" : "s") + " in " + logs.window : null].filter(Boolean).join(" · ");
  return h("details", { class: "dpl-fails", "data-key": "dpl-fails:" + nameOf(d) },
    h("summary", null, icon("alert"), h("span", null, said)),
    h("ul", { class: "plain small" }, fails.map((f) => h("li", null, (f.at ? ago(f.at) + ": " : "") + f.what,
      f.url ? [" ", h("a", { href: f.url, target: "_blank", rel: "noopener noreferrer" }, "open")] : null)),
      ((logs || {}).lines || []).map((ln) => h("li", { class: "mono" }, ln))));
}

function notMeasured(d) {
  if (d.state !== "not measured") return null;
  const det = d.details || {};
  const why = (d.health || {}).why || "not read yet";
  const fix = det.fix || [];
  return h("div", { class: "dpl-nm-box", role: "note" }, h("p", { class: "small" }, icon("dashed"), " ", why),
    fix.length ? h("ol", { class: "small" }, fix.map((s) => h("li", null, s))) : null);
}

async function draftAsk(pid, draft) {
  if (!needPerson()) return;
  await api("POST", "/api/projects/" + enc(pid) + "/asks", Object.assign({ to: draft.to, machine: draft.machine || "",
    text: draft.text, why: draft.why || "", expects: draft.expects || "", source: draft.source || null }, signed()));
  say("The ask to " + draft.to + " is put: it waits on Agents until they answer.", "good");
}

function changesDrawer(pid, d, box) {
  const name = nameOf(d);
  fill(box, h("p", { class: "muted small" }, "Reading what is not live yet…"));
  api("GET", base(pid) + "/changes?name=" + enc(name)).then((c) => {
    const rows = (c.commits || []).map((x) => h("li", null, h("code", null, x.sha), " ", x.subject));
    const fixed = (c.fixed || []).map((x) => h("li", null, x.id + ": " + x.title + " (commit " + x.commit + ")"));
    const gap = c.gap;
    fill(box, h("p", { class: "small" }, h("b", null, c.said)),
      rows.length ? h("ul", { class: "plain small dpl-commits", "aria-label": "Commits not deployed yet" }, rows) : h("p", { class: "muted small" }, "No commit waits."),
      fixed.length ? [h("p", { class: "small" }, "Fixed, not live here yet:"), h("ul", { class: "plain small" }, fixed)] : null,
      gap ? h("p", { class: "small muted" }, gap.state === "measured" ? gap.said : "Promotion gap not measured: " + gap.why) : null);
  }).catch((e) => fill(box, h("p", { class: "small" }, "What changed could not be read: " + e.message)));
}

function actions(pid, d, info, again, host) {
  const name = nameOf(d);
  const det = d.details || {};
  const drawer = h("div", { class: "dpl-drawer", hidden: true, id: "dpl-drawer-" + name });
  const check = button("Check now", { icon: "refresh", kind: "small", key: "dpl-check:" + name, "data-control": "deploy_check",
    aria: "Check " + name + " now" });
  check.addEventListener("click", () => act(check.parentElement, async () => {
    if (!needPerson()) return;
    const row = await api("POST", base(pid) + "/" + enc(name) + "/check", signed());
    say(name + ": " + row.verdict + ". " + row.summary, row.verdict === "passed" ? "good" : row.verdict === "failed" ? "critical" : "info");
    await again();
  }));
  const changes = button("What changed", { icon: "timeline", kind: "small", key: "dpl-changes:" + name, "data-control": "deploy_changes",
    aria: "What changed since " + name + " was deployed", expanded: "false", controls: drawer.id });
  changes.addEventListener("click", () => {
    drawer.hidden = !drawer.hidden;
    changes.setAttribute("aria-expanded", String(!drawer.hidden));
    if (!drawer.hidden) changesDrawer(pid, d, drawer);
  });
  const edit = button("Edit", { icon: "edit", kind: "small", key: "dpl-edit:" + name, "data-control": "deploy_follow", aria: "Edit " + name });
  edit.addEventListener("click", () => followForm(host, pid, info, (info.followed || []).find((f) => f.name === name), again));
  const stop = button("Stop following", { icon: "x", kind: "small", key: "dpl-unfollow:" + name, "data-control": "deploy_unfollow",
    aria: "Stop following " + name });
  stop.addEventListener("click", () => {
    if (stop.dataset.sure !== "1") { stop.dataset.sure = "1"; stop.querySelector(".lbl").textContent = "Confirm: stop following"; return; }
    act(stop.parentElement, async () => {
      if (!needPerson()) return;
      await api("POST", base(pid) + "/" + enc(name) + "/remove", signed());
      say("Stopped following " + name + ": its past readings keep their record.", "good");
      await again();
    });
  });
  const open = d.url ? h("a", { class: "btn small", href: d.url, target: "_blank", rel: "noopener noreferrer", "data-key": "dpl-open:" + name,
    "aria-label": "Open " + name }, icon("external"), h("span", { class: "lbl" }, "Open")) : null;
  const inv = det.incident ? h("a", { class: "btn small warn", href: "#/p/" + enc(pid) + "/inbox", "data-key": "dpl-inv:" + name,
    "data-control": "destinations_investigate", "aria-label": "Investigate " + name }, icon("search"), h("span", { class: "lbl" }, "Investigate")) : null;
  let ask = null;
  if (det.draft) {
    ask = button("Send to the agent on " + (det.draft.machine || "its machine"), { icon: "send", kind: "small", key: "dpl-ask:" + name,
      "data-control": "ask_put", aria: "Ask " + det.draft.to + " about " + name });
    ask.addEventListener("click", () => act(ask.parentElement, () => draftAsk(pid, det.draft)));
  }
  return [h("div", { class: "dst-acts" }, check, changes, open, inv, ask, edit, stop), drawer];
}

function card(pid, d, info, again, host) {
  const name = nameOf(d);
  return h("li", { class: "dst-card dpl-card", "data-key": "dpl:" + name, "data-state": d.state },
    h("div", { class: "dst-top" }, h("b", { class: "dst-label" }, d.label), stateChip(d)),
    h("div", { class: "dst-chips" }, tierChip(d), driftChip(d),
      ((d.details || {}).readers || []).map((k) => chip("neutral", "eye", READER[k] || k))),
    upLine(d), deployedLine(d), failsLine(d), notMeasured(d),
    d.state === "configured" ? h("p", { class: "muted small" }, "Configured: first reading at the next check (every "
      + ((d.details || {}).every || "15m") + "), or Check now.") : null,
    actions(pid, d, info, again, host));
}

function suggestList(pid, info, items, host, again) {
  return h("ul", { class: "plain" }, items.map((s, i) => {
    const use = button("Follow this", { icon: "plus", kind: "small", key: "dpl-suggest-use:" + i, "data-control": "deploy_follow",
      aria: "Follow " + s.fields.name + " (" + s.fields.environment + ")" });
    use.addEventListener("click", () => followForm(host, pid, info, Object.assign({ fresh: true }, s.fields), again));
    return h("li", { class: "dpl-sug" }, h("span", { class: "small" }, s.fields.name + " (" + s.fields.environment + "): " + s.why), use);
  }));
}

/* What could be followed: first the panel's cached list (the project's own files), then GET .../suggest (its deploy
   workflows, and GitHub's Pages and environments through the person's gh sign-in), with why GitHub could not be asked.
   Look again asks GitHub afresh. */
function suggestStrip(pid, info, host, again) {
  const box = h("div", { class: "dpl-suggest", "data-key": "dpl-suggest", "data-control": "deploy_suggest", role: "group",
    "aria-label": "Rihmasto found where it may already run" });
  const draw = (items, note, busy) => {
    const look = button(busy ? "Looking…" : "Look again", { icon: "refresh", kind: "small", key: "dpl-suggest-refresh",
      "data-control": "deploy_suggest", aria: "Look again for where it may already run" });
    look.disabled = !!busy;
    look.addEventListener("click", () => load(true));
    fill(box, h("p", { class: "small" }, icon("sparkles"), items.length ? " Rihmasto found where it may already run:"
      : " Rihmasto found no deploy workflow, Pages site or GitHub environment to suggest."),
    items.length ? suggestList(pid, info, items, host, again) : null,
    note ? h("p", { class: "small muted", "data-key": "dpl-suggest-note" }, icon("info"), " " + note) : null,
    h("div", { class: "btns" }, look));
  };
  const load = (refresh) => {
    draw(info.suggest || [], null, true);
    api("GET", base(pid) + "/suggest" + (refresh ? "?refresh=1" : ""))
      .then((got) => { info.suggest = got.suggestions || []; draw(info.suggest, got.note, false); })
      .catch((e) => draw(info.suggest || [], "Suggestions could not be read: " + e.message, false));
  };
  load(false);
  return box;
}

function watchAll(pid, box, again) {
  const w = watch({ url: base(pid) + "/progress", title: "Reading the followed deployments", id: "dpl-prg", compact: true,
    onEnd: () => again() });
  fill(box, w.el);
}

function checkAll(pid, box, again) {
  const b = button("Check all followed", { icon: "refresh", kind: "small", key: "dpl-check-all", "data-control": "deploy_check",
    aria: "Check every followed deployment now" });
  b.addEventListener("click", () => act(b.parentElement, async () => {
    if (!needPerson()) return;
    await api("POST", base(pid) + "/check", signed());
    watchAll(pid, box, again);
  }));
  return b;
}

/* A reading of every followed deployment still running (started here, from the Destinations head, or before a
   reload) shows its live progress; the view is drawn again when it ends. */
function watchRunning(pid, box, again) {
  api("GET", base(pid) + "/progress").then((got) => {
    if (got && got.progress && got.progress.state === "running" && box.isConnected) watchAll(pid, box, again);
  }).catch(() => { /* no progress to show: the cards say what was read */ });
}

/* Destinations' Check now also reads the followed deployments, each part with its own rights: what it adds to the
   roads' words ({said, tone}), a refusal said in words so the roads' round is never lost. Its progress shows in the
   panel (watchRunning) when the view is drawn again. */
export async function checkFollowed(pid, view) {
  if (!((view && view.groups.deployed) || []).some((d) => d.kind === "followed")) return { said: "", tone: null };
  try {
    const got = await api("POST", base(pid) + "/check", signed());
    return { said: " Reading " + got.started + " followed deployment" + (got.started === 1 ? "" : "s")
      + " now: its progress shows under Followed deployments.", tone: null };
  } catch (e) {
    if (e instanceof AuthError) throw e;
    return { said: " The followed deployments were not read: " + e.message, tone: "warning" };
  }
}

/* The canary's own decisions with the anytime-valid confidence sequence read beside each, in shadow (FR-CAU2,
   kernel/canary_cs.py): the interval for the error-rate difference, its reading and whether the two agree. Reads only;
   the mode is shadow, the platform's default, and says so. */
function canaryBlock(pid) {
  const box = h("div", { class: "dpl-canary", "data-control": "canary_sequence", "data-key": "dpl-canary" });
  api("GET", "/api/projects/" + enc(pid) + "/canary").then((d) => {
    const rows = d.rows || [];
    if (!rows.length) return;
    const mode = d.mode || {};
    fill(box, h("h4", null, icon("gauge"), " Canary confidence"),
      h("p", { class: "muted small" }, "Mode: " + mode.mode + " (" + mode.scope + "): the sequence is read at every look and recorded beside the canary's decision; it decides nothing yet."),
      h("ul", { class: "plain small" }, rows.slice(0, 5).map((r) => {
        const s = r.sequence || {};
        return h("li", { "data-key": "dpl-canary:" + r.release },
          "Release " + r.release + " (" + r.environment + "): canary " + r.decision + " · sequence ",
          chip(s.decision === "abort" ? "critical" : s.decision === "promote" ? "good" : "info", null, s.decision || "not measured"),
          s.interval ? " interval [" + s.interval[0] + ", " + s.interval[1] + "]" : " (" + (s.why || "not measured") + ")",
          s.decision ? (s.agrees ? " · agrees" : " · disagrees") : "");
      })));
  }).catch(() => { /* no canary was read: nothing to show */ });
  return box;
}

/* The panel on Destinations: ``again`` redraws the whole view after a write. */
export function followedPanel(pid, again) {
  const body = h("div", { class: "dpl-body" }, h("p", { class: "muted small" }, "Reading the followed deployments…"));
  const formHost = h("div", { class: "dpl-form-host" });
  const prg = h("div", { class: "dpl-prg" });
  const panel = h("section", { class: "panel dpl-panel", "data-key": "dpl-panel", "data-control": "deploy_list",
    "aria-labelledby": "dpl-h" }, canaryBlock(pid), body);
  const redraw = () => again();
  api("GET", base(pid)).then((info) => {
    const add = button("Follow a deployment", { icon: "plus", kind: "small primary", key: "dpl-new", "data-control": "deploy_follow",
      aria: "Follow a deployment" });
    add.addEventListener("click", () => followForm(formHost, pid, info, null, redraw));
    const rows = info.rows || [];
    fill(body, h("div", { class: "dpl-head" },
      h("h3", { id: "dpl-h" }, icon("server"), " Followed deployments"),
      h("span", { class: "dpl-head-r" }, rows.length ? checkAll(pid, prg, redraw) : null, add)),
    h("p", { class: "muted small", "data-key": "dpl-scope" }, "This project · readers use your gh sign-in and SSH config · machines: all projects (Settings)"),
    prg, formHost, suggestStrip(pid, info, formHost, redraw),
    rows.length ? h("ul", { class: "dst-grid dpl-grid" }, rows.map((d) => card(pid, d, info, redraw, formHost)))
      : emptyState("deployments", null, { icon: "server" }));
    if (rows.length) watchRunning(pid, prg, redraw);
  }).catch((e) => fill(body, h("p", { class: "small", role: "alert" }, icon("alert"), " Followed deployments could not be read: " + e.message)));
  return panel;
}
