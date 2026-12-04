/* Set it up (FR-SWM2-AC-2): the steps that make an agent hear a nudge, from where it stands, each with its button.

   GET /api/projects/<pid>/swarm/setup?to=&session= reads them (kernel/swarm_setup.py); Connect applies the swarm's own
   fix, signed; a configuration or a command is copied; a machine not listed is registered, signed. */
import { h, icon, chip, api, enc, button, say, signed, needPerson, openModal, closeModal } from "./core.js";

async function copy(text) {
  try { await navigator.clipboard.writeText(text); say("Copied.", "good"); }
  catch (e) { say("Could not copy here: select the text and copy it yourself.", "warning"); }
}

async function signedPost(path, body, done) {
  if (!needPerson()) return;
  try {
    const out = await api("POST", path, Object.assign(body, signed()));
    closeModal();
    say(out.said || "Done.", out.refused && out.refused.length ? "warning" : "good");
    if (done) done(out);
  } catch (e) { say("Not done: " + e.message, "warning"); }
}

function actionButton(pid, a, i, repaint, onCopyMessage) {
  const key = "sw-setup-act:" + i;
  if (a.kind === "connect") return a.fix ? button(a.label, { icon: "plug", kind: "small primary", key, control: "fixes_apply",
    onclick: () => signedPost("/api/fixes/apply", { fixes: [a.fix], projects: [pid] }, repaint) })
    : button(a.label, { icon: "plug", kind: "small primary", key, control: "ide_connect",
      onclick: () => signedPost("/api/projects/" + enc(pid) + "/ide/connect", { tool: a.tool }, repaint) });
  if (a.kind === "register_machine") return button(a.label, { icon: "server", kind: "small", key, control: "connect_machine",
    onclick: () => signedPost("/api/connect/machine", { project: pid }, repaint) });
  if (a.kind === "copy_config" || a.kind === "copy_command") return button(a.label, { icon: "copy", kind: "small", key, onclick: () => copy(a.text) });
  if (a.kind === "copy_message") return onCopyMessage ? button(a.label, { icon: "copy", kind: "small", key, onclick: () => { closeModal(); onCopyMessage(); } }) : null;
  return null;
}

/* The panel: how it hears you now, the numbered steps, and the buttons that do them. */
export async function setupPanel(pid, to, session, repaint, onCopyMessage) {
  let o;
  try { o = await api("GET", "/api/projects/" + enc(pid) + "/swarm/setup?to=" + enc(to || "claude-code") + (session ? "&session=" + enc(session) : "")); }
  catch (e) { say("Could not read how it hears you: " + e.message, "warning"); return; }
  const steps = o.steps.length ? h("ol", { class: "sw-setup-steps", "data-key": "sw-setup-steps" }, o.steps.map((s) => h("li", null, s.said)))
    : h("p", { class: "sw-ok" }, icon("check-circle"), " Nothing to set up: it hears you.");
  const copies = o.actions.filter((a) => a.kind === "copy_config").map((a) => h("pre", { class: "sw-preview small" }, a.text));
  openModal("Set it up: " + (o.tool === "agy" ? "Antigravity CLI" : to), h("div", { class: "sw-setup", "data-control": "swarm_setup" },
    h("p", null, chip(o.tone || "neutral", "signal", o.word), " ", o.said),
    steps, copies,
    h("div", { class: "btns" }, o.actions.map((a, i) => actionButton(pid, a, i, repaint, onCopyMessage)).filter(Boolean),
      button("Close", { kind: "small", onclick: () => closeModal() }))), { icon: "plug", wide: true });
}

/* A lane that does not hear you live gets 'Set it up' beside its Nudge. */
export function setupButton(pid, l, repaint) {
  const level = (l.reach || {}).level;
  if ((!l.harness && level !== "unreachable") || !level || level === "live") return null;
  return button("Set it up", { icon: "settings", kind: "small", key: "sw-setup:" + l.key, control: "swarm_setup",
    onclick: () => setupPanel(pid, l.harness || "claude-code", l.session ? String(l.session).slice(0, 8) : null, repaint) });
}
