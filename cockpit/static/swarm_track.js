/* The nudge tracker's own actions (FR-SWM2-AC-6): a nudge goes sent, delivered, Seen (the session read past it),
   answered; here, beside each one on the Swarm's "Did it arrive?" and in its drawer:
   - Send again, when it was withdrawn, never delivered, or delivered and unanswered for 30 minutes (POST
     .../swarm/resend, signed), with why it may be sent again;
   - Read the answer, opening the agent's answer in the channel;
   - Reply, a follow-up threaded under the answer and sent to the session that answered (POST .../swarm/reply).
   Each is the same route Ask Rihma's "send N-0003 again" and "reply to N-0003: ..." propose. */

import { h, icon, api, enc, button, act, say, signed, needPerson, link, openModal, closeModal } from "./core.js";
import { datum } from "./words.js";

export async function resend(pid, t, repaint) {
  if (!needPerson()) return;
  try {
    const out = await api("POST", "/api/projects/" + enc(pid) + "/swarm/resend", Object.assign({ nudge: t.id }, signed()));
    say(out.said, "good");
    if (repaint) repaint();
  } catch (e) { say("Not sent again: " + e.message, "warning"); }
}

function replyDialog(pid, t, repaint) {
  const area = h("textarea", { id: "sw-reply-text", "data-key": "sw-reply-text", rows: "4", maxlength: "2000", placeholder: "Thanks: now run the full suite and report back" });
  const box = h("div", { class: "sw-reply" },
    h("p", { class: "small muted" }, "Your reply is threaded under the agent's answer (" + t.answer.id + ") and sent to the session that answered; it reads it at its next step."),
    h("label", { for: "sw-reply-text", class: "label-h" }, "Your reply"), area);
  box.append(h("div", { class: "btns" }, button("Send the reply", { icon: "send", kind: "small primary", key: "sw-reply-go", control: "swarm_reply", onclick: () => act(box, async () => {
    if (!area.value.trim()) { say("Write the reply first.", "warning"); area.focus(); return; }
    if (!needPerson()) return;
    const out = await api("POST", "/api/projects/" + enc(pid) + "/swarm/reply", Object.assign({ nudge: t.id, text: area.value.trim() }, signed()));
    closeModal();
    say(out.said, "good");
    if (repaint) repaint();
  }) })));
  openModal("Reply to the answer to " + t.id, box, { icon: "message-square" });
}

/* The buttons a tracker item gets: Send again, Read the answer, Reply. Nothing for a channel question or a hand-off. */
export function trackActions(pid, t, repaint) {
  if (t.kind !== "nudge") return [];
  const out = [];
  if (t.resend) out.push(button("Send again", { icon: "refresh", kind: "small", key: "sw-resend:" + t.id, control: "swarm_resend", tip: "It may be sent again: " + t.resend, onclick: () => resend(pid, t, repaint) }));
  if (t.answer && t.answer.id) {
    out.push(h("a", { class: "btn small quiet", href: link(pid, "agents", t.answer.id), "data-key": "sw-answer:" + t.id }, icon("message-square"), h("span", { class: "lbl" }, "Read the answer")));
    out.push(button("Reply", { icon: "send", kind: "small", key: "sw-reply:" + t.id, control: "swarm_reply", onclick: () => replyDialog(pid, t, repaint) }));
  }
  return out;
}

/* The same actions for the item's drawer (tracedrawer.js actions). */
export function drawerActions(pid, t, repaint) {
  if (t.kind !== "nudge") return [];
  return [t.resend ? { label: "Send again", icon: "refresh", key: "sw-item-resend", control: "swarm_resend", onclick: (e, d) => { d.close(); resend(pid, t, repaint); } } : null,
    t.answer && t.answer.id ? { label: "Reply to its answer", icon: "send", key: "sw-item-reply", control: "swarm_reply", onclick: (e, d) => { d.close(); replyDialog(pid, t, repaint); } } : null]
    .filter(Boolean);
}

/* One line under an item sent again: which nudge it repeats. */
export function resendNote(t) {
  return t.resend_of ? h("p", { class: "small muted" }, icon("refresh"), " ", datum("Sent again: it repeats " + t.resend_of + ".")) : null;
}
