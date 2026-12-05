/* Move a signal to the project it is about (FR-SIG1-AC-14).

   moveControl(pid, ref, onDone)   a project picker, a reason and Move: a collected signal (SS-n:<id>, tryit:C-n) is
                                   moved with POST /api/signals/mark {verdict: "move", project, to, reason}; a need held
                                   on the Square (S-n, held:S-n) is said about the project ({verdict: "project", to}).
                                   The server refuses with why (a need routed to a change already, an archived project);
                                   the words are shown as they come back.
   movedLine(rec)                  "Moved here from <project> by <person>: <why>", for a moved signal's trace.
*/
import { S, h, api, button, say, signed, needPerson, AuthError } from "./core.js";

function others(pid) {
  return (S.projects || []).filter((p) => p.id !== pid && !String(p.id).startsWith("_") && !p.archived);
}

export function moveControl(pid, ref, onDone) {
  const held = /^(held:)?S-\d+$/.test(ref);
  const list = others(pid);
  if (!list.length) return null;
  const pickTo = h("select", { class: "inp", "aria-label": "The project " + ref + " is about", "data-key": "sq-move-to:" + ref },
    h("option", { value: "" }, "Move to the project it is about…"), list.map((p) => h("option", { value: p.id }, p.title || p.id)));
  const why = h("input", { class: "inp", "aria-label": "Why it is about that project", placeholder: "Why (it names the other game, its area…)", "data-key": "sq-move-why:" + ref });
  const go = button("Move", { icon: "arrow-right", kind: "small", key: "sq-move:" + ref, "data-control": "signal_move", onclick: async () => {
    if (!pickTo.value) { say("Pick the project it is about first.", "warning"); pickTo.focus(); return; }
    if (!why.value.trim()) { say("Say why it is about that project first.", "warning"); why.focus(); return; }
    if (!needPerson()) return;
    const body = held ? { signal: ref.replace(/^held:/, ""), verdict: "project", to: pickTo.value, reason: why.value.trim() }
      : { signal: ref, verdict: "move", project: pid, to: pickTo.value, reason: why.value.trim() };
    try {
      const out = await api("POST", "/api/signals/mark", Object.assign(body, signed()));
      const title = (list.find((p) => p.id === pickTo.value) || {}).title || pickTo.value;
      say(ref + " is about " + title + " now: it counts there" + (out && out.moved ? " (" + out.moved + ")" : "") + ".", "good");
      if (onDone) onDone(out);
    } catch (e) {
      if (!(e instanceof AuthError)) say(e.message, "warning");
    }
  } });
  return h("div", { class: "sqs-move", "data-control": "signal_move" }, pickTo, why, go);
}

export function movedLine(rec) {
  const m = rec && rec.moved;
  if (!m) return null;
  return h("p", { class: "small", "data-key": "sq-moved-from" }, h("b", null, "Moved here from: "),
    h("span", { "data-ud": "" }, (m.from_title || m.from) + " (" + m.ref + ") by " + m.by + (m.why ? ": " + m.why : "")));
}
