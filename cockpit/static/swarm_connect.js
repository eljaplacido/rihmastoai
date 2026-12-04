/* The swarm's controls over a lane (FR-SWM2): Pause, Resume, Resume headless, Disconnect, Re-run, and Connect all.

   swarm.js calls these from a session's drawer (laneActions), a pipeline record's drawer (rerunAction) and the matrix
   across projects (connectAll). Every write is signed with the person and persona chosen; each says what it did. */
import { h, fill, icon, chip, api, enc, button, say, signed, needPerson, openModal, closeModal } from "./core.js";

const WORD = { "claude-code": "Claude Code", cursor: "Cursor", codex: "Codex", opencode: "OpenCode", agy: "Antigravity CLI" };
const base = (pid) => "/api/projects/" + enc(pid) + "/swarm/";
const who = (s) => (WORD[s.harness] || s.harness) + " " + String(s.id).slice(0, 8);

async function post(path, body, okWord, done) {
  if (!needPerson()) return null;
  try {
    const out = await api("POST", path, Object.assign(body, signed()));
    closeModal();
    say(out.said || okWord, "good");
    if (done) done(out);
    return out;
  } catch (e) { say("Not done: " + e.message, "warning"); return null; }
}

/* Pause: what it does, an optional reason, then signed. */
function confirmPause(pid, s, d, repaint) {
  const why = h("input", { type: "text", maxlength: 300, "data-key": "sw-pause-reason", "aria-label": "Why (optional)", placeholder: "Why (optional): it is shown on the lane" });
  const go = button("Pause it", { icon: "pause", kind: "primary", key: "sw-pause-go", control: "swarm_pause",
    onclick: () => post(base(pid) + "pause", { lane: d.lane, reason: why.value.trim() }, "Paused.", repaint) });
  openModal("Pause " + who(s), h("div", { class: "sw-confirm" },
    h("p", null, (d.reach.pause || {}).said ? "It " + d.reach.pause.said + ", and stays stopped until you resume it." : ""),
    h("p", { class: "small muted" }, "Recorded with your name and persona; anyone on the project sees it is paused and by whom."),
    why, h("div", { class: "btns" }, go, button("Cancel", { kind: "small", onclick: () => closeModal() }))), { icon: "pause" });
}

/* Resume headless: the exact command first, the instruction typed, then a console job. */
export function confirmHeadless(pid, s, d, repaint) {
  const offer = d.reach.resume || {};
  const ta = h("textarea", { rows: 3, maxlength: 2000, "data-key": "sw-headless-text", "aria-label": "What it should do next", placeholder: "What it should do next" });
  const go = button("Resume headless", { icon: "play", kind: "primary", key: "sw-headless-go", control: "swarm_resume_headless", onclick: async () => {
    if (!ta.value.trim()) { say("Say what it should do next.", "warning"); return; }
    const out = await post(base(pid) + "resume", { lane: d.lane, text: ta.value.trim() }, "Resumed headless.", repaint);
    if (out && out.job) location.hash = "#/p/" + enc(pid) + "/console";
  } });
  openModal("Resume " + who(s) + " headless", h("div", { class: "sw-confirm" },
    h("p", null, "It carries on without its window, in its own folder, as a console job you can follow and stop."),
    h("p", { class: "small" }, "Runs: ", h("code", { "data-key": "sw-headless-cmd" }, offer.command || "")),
    ta, h("div", { class: "btns" }, go, button("Cancel", { kind: "small", onclick: () => closeModal() }))), { icon: "play", wide: true });
}

function confirmDisconnect(pid, d, repaint) {
  const x = d.reach.disconnect;
  const go = button("Disconnect", { icon: "x-circle", kind: "primary", key: "sw-disconnect-go", control: "swarm_disconnect",
    onclick: () => post("/api/connect/disconnect", { project: pid, item: x.item, reason: "from the swarm" }, "Disconnected.", repaint) });
  openModal("Disconnect", h("div", { class: "sw-confirm" }, h("p", null, "This " + x.said + "."),
    h("p", { class: "small muted" }, "Signed, on the ledger. Connect it again from the lane at any time."),
    h("div", { class: "btns" }, go, button("Cancel", { kind: "small", onclick: () => closeModal() }))), { icon: "x-circle" });
}

/* The drawer's actions for one session, from its real state: paused or not, can be paused, ended, connected. */
export function laneActions(pid, d, repaint) {
  const s = d.session || {};
  const r = d.reach || {};
  const out = [];
  if (r.held) out.push({ label: "Resume", icon: "play", key: "sw-drawer-unpause", control: "swarm_unpause",
    onclick: (e, dr) => { dr.close(); post(base(pid) + "unpause", { lane: d.lane }, "Resumed.", (res) => { if (res && res.how === "resume_headless" && (r.resume || {}).can) confirmHeadless(pid, s, d, repaint); else if (repaint) repaint(); }); } });
  else if ((r.pause || {}).can) out.push({ label: "Pause", icon: "pause", key: "sw-drawer-pause", control: "swarm_pause", onclick: (e, dr) => { dr.close(); confirmPause(pid, s, d, repaint); } });
  if (!s.active && !r.held && (r.resume || {}).can) out.push({ label: "Resume headless", icon: "play", key: "sw-drawer-headless", control: "swarm_resume_headless",
    onclick: (e, dr) => { dr.close(); confirmHeadless(pid, s, d, repaint); } });
  if (r.disconnect) out.push({ label: "Disconnect", icon: "x-circle", key: "sw-drawer-disconnect", control: "swarm_disconnect", onclick: (e, dr) => { dr.close(); confirmDisconnect(pid, d, repaint); } });
  return out;
}

/* Why it is paused, or why it cannot be, shown in the drawer's reach section. */
export function laneNote(d) {
  const r = d.reach || {};
  if (r.held) return h("p", { class: "sw-held small", "data-key": "sw-held" }, icon("pause"), " Paused: " + r.held.said);
  if (r.pause && !r.pause.can) return h("p", { class: "small muted", "data-key": "sw-nopause" }, "Pause: " + r.pause.said);
  if (r.resume && !r.resume.can && r.resume.why_not) return h("p", { class: "small muted", "data-key": "sw-noresume" }, "Resume headless: " + r.resume.why_not);
  return null;
}

/* 'Paused by X since T' on a roster row, so a hold is never forgotten (FR-SWM2-AC-10). */
export function heldChip(l) {
  const held = (l.reach || {}).held;
  return held ? h("span", { class: "sw-held-chip", "data-key": "sw-held:" + l.key }, chip("warning", "pause", held.said)) : null;
}

/* Re-run, on a pipeline record's drawer: what it would do (or why not) is read first. */
export function rerunAction(pid, m, lane) {
  if (!lane.key || !(lane.key.startsWith("au:") || lane.key === "ci" || lane.key === "checks")) return null;
  return { label: "Re-run", icon: "refresh", key: "sw-rec-rerun", control: "swarm_rerun", onclick: async (e, dr) => {
    let t;
    try { t = await api("GET", base(pid) + "rerun?lane=" + enc(lane.key) + "&mark=" + enc(m.id || "")); } catch (err) { say("Could not read it: " + err.message, "warning"); return; }
    if (t.why_not) { say("Not re-run: " + t.why_not + ".", "warning"); return; }
    dr.close();
    const go = button(t.label, { icon: "refresh", kind: "primary", key: "sw-rerun-go", control: "swarm_rerun",
      onclick: () => post(base(pid) + "rerun", { lane: t.lane, mark: t.of }, "Re-run.", null) });
    openModal(t.label, h("div", { class: "sw-confirm" }, h("p", null, "Its last record " + t.of + (t.outcome ? " (" + t.outcome + ")" : "") + ": the same path a click on " +
      (t.kind === "automation" ? "Automations" : "Health") + " takes, with its own persona rules."),
      h("div", { class: "btns" }, go, button("Cancel", { kind: "small", onclick: () => closeModal() }))), { icon: "refresh" });
  } };
}

/* Connect all: every swarm fix across projects, as one signed batch; what each writes per project first. */
function confirmAll(plan, done) {
  const byPid = {};
  plan.rows.forEach((r) => { (byPid[r.project] = byPid[r.project] || { title: r.title, rows: [] }).rows.push(r); });
  const boxes = Object.entries(byPid).map(([pid, g]) => h("li", { class: "sw-pick" },
    h("label", { class: "check" }, h("input", { type: "checkbox", name: "sw-all", value: pid, checked: true, "data-key": "sw-all:" + pid }), h("b", null, g.title)),
    h("ul", { class: "plain small muted" }, g.rows.map((r) => h("li", null, r.label, r.writes.length ? h("span", { class: "mono" }, ": " + r.writes.join(", ")) : null)))));
  const go = button("Connect all", { icon: "plug", kind: "primary", key: "sw-all-go", control: "swarm_connect_all", onclick: async () => {
    const chosen = Array.from(document.querySelectorAll('input[name="sw-all"]')).filter((x) => x.checked).map((x) => x.value);
    if (!chosen.length) { say("Tick at least one project, or close this.", "warning"); return; }
    go.disabled = true;
    await post("/api/fixes/apply", { fixes: plan.fixes, projects: chosen }, "Connected.", done);
    go.disabled = false;
  } });
  openModal("Connect all agents", h("div", { class: "sw-confirm" }, h("p", null, plan.said + ", in one batch signed once."),
    h("p", { class: "small" }, "Rihma writes only these, in your name; your other settings stay. Archived projects are left out."),
    h("ul", { class: "plain sw-picks" }, boxes), h("div", { class: "btns" }, go, button("Cancel", { kind: "small", onclick: () => closeModal() }))), { icon: "plug", wide: true });
}

export function connectAll(paint) {
  const holder = h("span", { class: "sw-all" });
  api("GET", "/api/swarm/connect-all").then((plan) => {
    if (!plan.fixes.length) return;
    fill(holder, button("Connect all (" + plan.projects.length + (plan.projects.length === 1 ? " project)" : " projects)"), { icon: "plug", kind: "small primary", key: "sw-connect-all", control: "swarm_connect_all",
      onclick: () => { if (needPerson()) confirmAll(plan, paint); } }));
  }).catch(() => {});
  return holder;
}

export const MATRIX_TITLE = "Your agents across projects";
export const MATRIX_SAID = "Per project: whether each coding agent hears you, who works now, what is stuck, today's model cost and on which machine. Not measured is said, never 0. Click an entry to open that project's swarm.";

