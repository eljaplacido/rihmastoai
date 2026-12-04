/* Hand off into a running session (FR-SWM2-AC-5): the hand-off dialog, a task's hand-off and a Swarm lane offer
   "Send into a running session". It lists the agent's sessions on this project (GET .../swarm/handoff?to=), active
   first, each with whether it hears you (Hears you now, Hears you next session, by ask...), and sends the whole brief
   into the one chosen as a nudge (POST .../swarm/handoff, signed). The sent hand-off shows on the Swarm's tracker:
   sent, delivered, Seen, answered. A session that cannot be reached is shown with its fix and cannot be chosen. */

import { h, icon, api, enc, button, act, chip, say, signed, needPerson, fmtAt, nav } from "./core.js";
import { datum } from "./words.js";

const TONE = { good: "good", warning: "warning", critical: "critical", neutral: "neutral", info: "info" };

function row(s, name, picked) {
  const off = (s.reach || {}).level === "unreachable";
  const id = "hs-" + s.short;
  const radio = h("input", { type: "radio", name, id, value: s.short, disabled: off || null, "data-key": "ho-session:" + s.short });
  if (picked && !off) radio.checked = true;
  return h("li", { class: "hs-row" + (off ? " muted" : "") },
    h("label", { for: id }, radio, " ", h("b", null, (s.harness_label || s.harness) + " " + s.short), " ",
      chip(TONE[(s.reach || {}).tone] || "neutral", null, (s.reach || {}).word || "not measured"), " ",
      s.active ? chip("good", "activity", "active") : h("span", { class: "small muted" }, s.last_active_at ? "last active " + fmtAt(s.last_active_at) : ""),
      s.title ? h("span", { class: "small muted", "data-ud": "" }, " · " + s.title) : null),
    off && s.reach.fix ? h("p", { class: "small muted" }, "First: " + (s.reach.fix.said || s.reach.fix.label || "connect it on the Swarm")) : null);
}

/* The picker: ``o.to`` the tool (claude-code...), ``o.change`` the task or change handed off (when omitted, an optional
   field lets the person name one), ``o.session`` the one to pick first. Returns an element; ``o.done`` is called with
   the route's answer. */
export function sessionPicker(pid, o) {
  const opts = o || {};
  const box = h("div", { class: "hs", "data-control": "handoff_session" }, h("p", { class: "small muted" }, "Reading the running sessions…"));
  const name = "hs-pick-" + Math.random().toString(36).slice(2, 8);
  api("GET", "/api/projects/" + enc(pid) + "/swarm/handoff" + (opts.to && opts.to !== "generic" ? "?to=" + enc(opts.to) : "")).then((d) => {
    const rows = d.sessions || [];
    if (!rows.length) {
      box.replaceChildren(h("p", { class: "small muted" }, icon("info"), " No session of " + (opts.to || "a coding agent") + " is seen on this project. Start one in the project's folder, or copy the brief."));
      return;
    }
    const reachable = (s) => (s.reach || {}).level !== "unreachable";
    const first = rows.find((s) => s.short === opts.session && reachable(s)) || rows.find((s) => s.active && reachable(s));
    const list = h("ul", { class: "plain hs-list" }, rows.slice(0, 8).map((s) => row(s, name, first && s.short === first.short)));
    const changeInput = opts.change === undefined ? h("input", { id: name + "-change", "data-key": "ho-session-change", maxlength: "20", placeholder: "T-002 or C-0004 (optional)", autocomplete: "off" }) : null;
    const changeRow = changeInput ? h("div", { class: "ho-row" }, h("label", { for: name + "-change" }, "Task or change"), changeInput) : null;
    const go = button("Send into this session", { icon: "send", kind: "small primary", key: "ho-session-go", control: "handoff_session", onclick: () => act(box, async () => {
      if (!needPerson()) return;
      const pickd = box.querySelector("input[name='" + name + "']:checked:not(:disabled)");
      if (!pickd) { say("Choose a reachable session to send it into.", "warning"); return; }
      const s = rows.find((x) => x.short === pickd.value);
      const change = opts.change !== undefined ? opts.change : (changeInput ? changeInput.value.trim() : "");
      const out = await api("POST", "/api/projects/" + enc(pid) + "/swarm/handoff", Object.assign({ to: s.harness, session: s.short, change: change || "" }, signed()));
      say(out.said, "good");
      if (opts.done) opts.done(out);
      if (nav.rerender) nav.rerender();
    }) });
    box.replaceChildren(...[h("p", { class: "small" }, "Send the whole brief into a running session: it reads it at its next step, and the Swarm shows it delivered, seen and answered."),
      changeRow, list, h("div", { class: "btns" }, go)].filter(Boolean));
  }).catch((e) => box.replaceChildren(h("p", { class: "small muted" }, "The sessions could not be read: " + datum(e.message))));
  return box;
}
