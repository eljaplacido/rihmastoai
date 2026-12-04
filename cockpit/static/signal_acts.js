/* Acting on one collected signal from its drawer on the Square (FR-SGA1): Mark as told (who told the person who
   reported it, and how), Reopen: it still happens (only a fixed or closed signal), Not noise after all (only a signal
   marked noise). Each is a signed write through the Square's own write() (POST /api/projects/{pid}/signals/told,
   /reopen, /unmark; kernel/signal_marks.py), and the drawer says the marks already made and when the signal joined
   the change made from its theme. 100% CSP-safe: classes only (square.css). */

import { h, icon, enc, say } from "./core.js";

function when(at) {
  return at ? String(at).slice(0, 16).replace("T", " ") : "";
}

function need(input, words) {
  if (input.value.trim()) return true;
  say(words, "warning");
  input.focus();
  return false;
}

// What people did with the signal already: told, reopened, joined the change made from its theme.
function marksSaid(ref, t) {
  const m = t.marks || {};
  const change = (t.theme || {}).change || null;
  const joined = change ? (change.joined_list || []).find((j) => j.ref === ref) : null;
  return [
    m.told ? h("p", { class: "small sqs-mark" }, icon("send"), " Told by " + m.told.by + " (" + when(m.told.at) + "): ", h("span", { "data-ud": "" }, m.told.how)) : null,
    m.reopened ? h("p", { class: "small sqs-mark" }, icon("undo"), " Reopened by " + m.reopened.by + " (" + when(m.reopened.at) + "): ", h("span", { "data-ud": "" }, m.reopened.why)) : null,
    joined ? h("p", { class: "small sqs-mark" }, icon("merge"), " Joined " + change.card + " on " + when(joined.at) + ", after it was made") : null,
  ].filter(Boolean);
}

// The drawer's extra body and actions for one signal: write(path, body, done) is the Square's signed write.
export function traceActs(pid, ref, t, write, done) {
  const r = t.record || {};
  const m = t.marks || {};
  const base = "/api/projects/" + enc(pid) + "/signals/";
  const canReopen = !m.reopened && (r.status === "fixed" || r.status === "closed");
  const how = h("input", { class: "inp", maxlength: "200", "aria-label": "How the person who reported it was told",
    placeholder: "How they were told (replied in the issue, on the call…)", "data-key": "sq-told-how" });
  const why = h("input", { class: "inp", maxlength: "300", "aria-label": t.noise ? "Why it is not noise" : "What still happens",
    placeholder: t.noise ? "Why it is not noise after all" : "What still happens", "data-key": "sq-act-why" });
  // each field sits in its control's own box, so Ask Rihma's "show me" lands on what to fill first
  const body = h("div", { class: "sqs-acts", "data-key": "sq-acts:" + ref }, marksSaid(ref, t),
    m.told ? null : h("div", { "data-control": "signal_told" }, how),
    t.noise ? h("div", { "data-control": "signal_unmark" }, why) : canReopen ? h("div", { "data-control": "signal_reopen" }, why) : null);
  const actions = [
    m.told ? null : { label: "Mark as told", icon: "send", key: "sq-tr-told", control: "signal_told", onclick: () => {
      if (need(how, "Say how they were told first.")) {
        write(base + "told", { signal: ref, how: how.value.trim() }, () => done(ref + ": told, kept with your name."));
      }
    } },
    canReopen ? { label: "Reopen: it still happens", icon: "undo", key: "sq-tr-reopen", control: "signal_reopen", onclick: () => {
      if (need(why, "Say what still happens first.")) {
        write(base + "reopen", { signal: ref, why: why.value.trim() }, () => done(ref + " counts as open again until a newer fix is named."));
      }
    } } : null,
    t.noise ? { label: "Not noise after all", icon: "check", key: "sq-tr-unmark", control: "signal_unmark", onclick: () => {
      if (need(why, "Say why it is not noise first.")) {
        write(base + "unmark", { signal: ref, why: why.value.trim() }, () => done(ref + " counts again; the old mark stays in the ledger."));
      }
    } } : null,
  ].filter(Boolean);
  return { body, actions };
}
