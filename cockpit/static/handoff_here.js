/* A hand-off's tracker where the hand-off is (FR-HOF1): on the task's panel and under the channel message that gave
   it, the same steps the Board shows (projectstatus.js handoffTracker): handed off, picked up, working, answered,
   merged, with its next step (Link this reply, Open the Swarm). And who holds a task now (FR-LND1-AC-10). Reads only
   (GET /api/projects/{pid}/handoffs?task=|message=); Link this reply is the Board's own signed route. */

import { h, icon, api, enc, chip, fmtAt } from "./core.js";
import { pick, datum } from "./words.js";
import { handoffTracker } from "./projectstatus.js";

const KIND_WORD = { rihma: "Rihma's builder", agent: "a coding agent", person: "a person" };

/* The hand-offs of one task, under its actions on the panel; nothing when it was never handed off. */
export function taskHandoffs(pid, tid) {
  const box = h("section", { class: "td-s ho-here", "data-control": "handoff_tracker", "aria-label": "Hand-offs of " + tid });
  const again = () => api("GET", "/api/projects/" + enc(pid) + "/handoffs?task=" + enc(tid)).then((d) => {
    const rows = d.handoffs || [];
    if (!rows.length) { box.replaceChildren(); box.hidden = true; return; }
    box.hidden = false;
    box.replaceChildren(h("h4", { class: "label-h" }, pick("Handed to coding agents", "Hand-offs")),
      h("ul", { class: "plain ho-list" }, rows.slice(0, 4).map((x) => handoffTracker(pid, x, again))));
  }).catch(() => { box.hidden = true; });
  box.hidden = true;
  again();
  return box;
}

/* The tracker under a channel message of kind handoff: read from current hand-off states on each render. */
export function channelTracker(pid, m) {
  if (!m || m.kind !== "handoff") return null;
  const box = h("div", { class: "ho-here ho-in-channel", "data-control": "handoff_tracker" });
  const draw = (rows) => {
    if (!rows.length) { box.hidden = true; return; }
    box.hidden = false;
    box.replaceChildren(h("ul", { class: "plain ho-list" }, rows.slice(0, 1).map((x) => handoffTracker(pid, x, load))));
  };
  const load = () => {
    api("GET", "/api/projects/" + enc(pid) + "/handoffs?message=" + enc(m.id)).then((d) => draw(d.handoffs || []))
      .catch(() => { box.hidden = true; });
  };
  box.hidden = true;
  load();
  return box;
}

/* Who holds the task now, one chip: its holder, since when, and its Swarm lane when it has one. */
export function holderChip(pid, holder) {
  if (!holder) return chip("neutral", null, "nobody holds it", { title: "No person, session, hand-off or builder holds it now", "data-control": "task_holder" });
  const words = "held by " + holder.label + (holder.stale ? " (looks stalled)" : "");
  const tip = (KIND_WORD[holder.kind] || "") + (holder.since ? " since " + fmtAt(holder.since) : "") + (holder.why ? ": " + holder.why : "");
  const c = chip(holder.stale ? "warning" : holder.kind === "person" ? "info" : "good", holder.kind === "person" ? "user" : "bot", words, { title: tip });
  return holder.href ? h("a", { href: holder.href, class: "td-holder", "data-control": "task_holder", "data-key": "td-holder:" + (holder.lane || "") }, c)
    : h("span", { class: "td-holder", "data-control": "task_holder" }, c);
}

/* The panel's holder line: who, since when, why, and Open its lane. */
export function holderLine(pid, d) {
  const holder = d.holder;
  return h("p", { class: "small td-holder-line", "data-control": "task_holder" }, icon(holder && holder.kind === "person" ? "user" : "bot"), " ",
    holder ? h("span", null, h("b", null, "Held by " + holder.label), holder.since ? " since " + fmtAt(holder.since) : "", ". ", datum(holder.why || ""),
      holder.stale ? h("span", { class: "muted" }, ". It looks stalled: nudge it on the Swarm.") : null,
      holder.href ? h("a", { href: holder.href, class: "btn tiny", "data-key": "td-holder-lane" }, " Open its lane") : null)
      : h("span", { class: "muted" }, "Nobody holds it now: start it, or hand it to a coding agent."));
}

/* A Swarm lane's drawer: the tasks this session holds now, each opening its panel (FR-LND1-AC-10). */
export function laneTasks(pid, tasks) {
  return h("section", { class: "td-sec", "data-control": "task_holder" }, h("h3", { class: "td-sec-h" }, icon("list"), h("span", null, "Tasks it holds")),
    (tasks || []).length ? h("ul", { class: "plain small" }, tasks.map((t) => h("li", null, h("a", { href: "#/p/" + enc(pid) + "/tasks/" + enc(t), "data-key": "sw-held:" + t }, t))))
      : h("p", { class: "muted small" }, "No task names this session now: its branch, title, prompt and to-do list name none, and nothing was handed into it that is still open."));
}

/* The Console's "Who holds what": every task someone or something holds now, and Open its lane (FR-LND1-AC-10).
   ``keep`` is called with the holders by task, for the Recent runs' "held by" words. */
export function heldStrip(pid, keep) {
  const box = h("div", { class: "con-held", "data-control": "task_holder" }, h("p", { class: "small muted" }, "Reading who holds each task…"));
  api("GET", "/api/projects/" + enc(pid) + "/tasks").then((d) => {
    const held = (d.tasks || []).filter((t) => t.holder);
    if (keep) keep(Object.fromEntries((d.tasks || []).map((t) => [t.id, t.holder])));
    box.replaceChildren(held.length ? h("ul", { class: "plain small" }, held.slice(0, 12).map((t) => h("li", null,
      h("a", { href: "#/p/" + enc(pid) + "/tasks/" + enc(t.id), "data-key": "con-held:" + t.id, class: "mono" }, t.id), " ",
      holderChip(pid, t.holder), " ", h("span", { class: "muted", "data-ud": "" }, t.title || ""))))
      : h("p", { class: "small muted" }, "Nobody holds a task now: no person started one, no session names one, nothing handed off waits."));
  }).catch(() => box.replaceChildren(h("p", { class: "small muted" }, "Who holds each task could not be read.")));
  return box;
}

/* A console run's task, and who holds it. */
export function runTask(pid, task, holder) {
  if (!task) return null;
  return h("span", { class: "small" }, " · for ", h("a", { href: "#/p/" + enc(pid) + "/tasks/" + enc(task), "data-key": "con-task:" + task, class: "mono" }, task),
    holder ? h("span", { class: "muted" }, " · held by " + holder.label) : null);
}
