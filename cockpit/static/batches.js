/* Batches across projects, item by item (FR-DEC1, FR-PRG1; FB-0014 for Jobs): the Jobs page's own section.

   A console run, an adoption or a build is a process with a log, and Jobs always listed those. A batch Rihma runs
   inside the cockpit (its fixes applied to every project they fit, its proposed decisions settled across projects,
   a scan, an assessment) is listed here too, from GET /api/jobs/batches (kernel/batch_jobs.py): each batch with how
   far it is (items done of all, a segmented meter), what runs now, and every item in order with its state (a glyph
   and a word, never colour alone), what it did in its own words, why it failed or was left, and the link to its
   record. A running batch can be stopped after the item that runs now (signed). Below, the past batches the factory's
   own record keeps: who signed each, what it applied and left, each record opening in the drill drawer.

   While a batch runs the section reads it again every second and a half, in place. Classes only (the CSP):
   decide.css. */

import { h, fill, icon, chip, button, api, enc, plural, say, signed, needPerson, AuthError } from "./core.js";
import { pick, datum, localDateTime } from "./words.js";
import { openDrawer } from "./tracedrawer.js";

const POLL_MS = 1500;
const GLYPH = { waiting: "dashed", running: "refresh", done: "check-circle", failed: "x-circle", skipped: "arrow-right" };
const WORD = { waiting: "Waiting", running: "Running", done: "Done", failed: "Failed", skipped: "Not started" };
const TONE = { waiting: "neutral", running: "info", done: "good", failed: "critical", skipped: "nm" };
const END = { running: ["info", "refresh", "Running"], done: ["good", "check-circle", "Finished"],
  failed: ["critical", "x-circle", "Stopped by a failure"], cancelled: ["warning", "pause", "Stopped by a person"] };

function itemRow(b, it) {
  const what = it.state === "failed" || it.state === "skipped" ? it.why : it.said;
  const label = h("span", { class: "bt-l" }, datum(it.label));
  return h("li", { class: "bt-item st-" + TONE[it.state], "data-state": it.state, "data-step": it.id },
    h("span", { class: "bt-glyph", "aria-hidden": "true" }, icon(GLYPH[it.state] || "dashed")),
    h("span", { class: "vh" }, WORD[it.state] + ": "),
    h("div", { class: "bt-b" },
      it.href ? h("a", { href: it.href, class: "bt-link", "data-key": "bt:" + b.id + ":" + it.id }, label) : label,
      it.group && b.projects.length > 1 ? h("span", { class: "muted small" }, " · ", datum(it.group)) : null,
      what ? h("p", { class: "small" + (it.state === "failed" ? " bt-why" : " muted") }, datum(what)) : null),
    h("span", { class: "bt-state small" }, WORD[it.state] || it.state,
      it.took_s !== null && it.took_s !== undefined ? " · " + it.took_s + " s" : ""));
}

function meter(b) {
  const total = Math.max(1, b.steps_total);
  const seg = (state) => h("span", { class: "bt-seg st-fill st-" + TONE[state], style: { "--w": ((b.counts[state] || 0) / total * 100) + "%" } });
  return h("div", { class: "bt-meter", role: "img", "aria-label": b.steps_done + " of " + b.steps_total + " items done" },
    seg("done"), seg("failed"), seg("skipped"), seg("running"));
}

/* One batch: its head (kind, title, state), the meter, what runs now, Stop while it runs, and its items. */
export function batchCard(b, onStop) {
  const end = END[b.state] || END.done;
  const stop = b.may_stop ? button(b.cancel_asked ? "Stopping after this item…" : "Stop the batch", { icon: "stop", kind: "small",
    key: "bt-stop:" + b.id, "data-control": "batch_cancel", disabled: b.cancel_asked || null, onclick: async (e) => {
      if (!needPerson()) return;
      e.currentTarget.disabled = true;
      try {
        const out = await api("POST", "/api/jobs/batches/cancel", Object.assign({ batch: b.id }, signed()));
        say(out.said, "good");
      } catch (err) { if (!(err instanceof AuthError)) say("Not stopped: " + err.message, "warning"); }
      if (onStop) onStop();
    } }) : null;
  const res = b.result || {};
  return h("article", { class: "card bt-card", "data-batch": b.id, "data-kind": b.kind, "aria-label": b.title },
    h("div", { class: "hd" }, h("span", { class: "card-ic" }, icon(b.kind === "decide" ? "inbox" : b.kind === "fixes" ? "sparkles" : "refresh")),
      h("b", null, datum(b.title)), chip(end[0], end[1], end[2]), h("span", { class: "muted small" }, b.kind_said)),
    h("p", { class: "small" }, plural(b.steps_done, "item") + " of " + b.steps_total + " done",
      b.projects.length > 1 ? " across " + plural(b.projects.length, "project") : "",
      b.started_at ? " · started " + localDateTime(b.started_at) : "",
      b.state !== "running" && (res.applied !== undefined) ? " · " + res.applied + " applied" + (res.left || res.refused ? ", " + (res.left || res.refused) + " left" : "") : ""),
    meter(b),
    b.state === "running" ? h("p", { class: "bt-now small", "aria-live": "polite" }, icon("refresh"), " ", datum(b.now)) : null,
    b.why && b.state !== "done" ? h("p", { class: "note warning small" }, icon("alert"), " ", datum(b.why)) : null,
    stop ? h("div", { class: "btns" }, stop) : null,
    b.items.length ? h("ol", { class: "plain bt-items", "aria-label": "Each item of " + b.title }, b.items.map((it) => itemRow(b, it)))
      : h("p", { class: "muted small" }, "It had nothing to do."));
}

// A decisions batch counts what it settled (one row of a repository's proposals is many decisions), not its rows.
function appliedSaid(p) {
  return typeof p.decisions === "number" ? plural(p.decisions, "decision") + " in " + plural(p.applied.length, "row") : plural(p.applied.length, "item");
}

function pastRecord(p) {
  return openDrawer({ title: (p.batch || "A batch") + " · " + (p.kind === "decide" ? "Rihma's proposed decisions" : "Rihma's fixes"),
    icon: p.kind === "decide" ? "inbox" : "sparkles", load: async () => {
      const d = await api("GET", "/api/projects/_factory/trail?ref=" + enc(p.record));
      return { what: appliedSaid(p) + " " + (p.did || "applied") + " and " + p.left.length + " left, signed by " + (p.person || "someone")
        + (p.persona ? " as " + String(p.persona).replace(/_/g, " ") : "") + ".",
      source: { path: "projects/_factory/ledger.jsonl" + (d.line ? ":" + d.line : ""), label: pick("Where it is kept", "Ledger record") },
      body: () => h("div", { class: "bt-past-b" },
        h("h4", null, p.did === "dismissed" ? "Dismissed" : "Applied"), p.applied.length ? h("ul", { class: "plain small" }, p.applied.map((k) => h("li", null, h("code", null, k)))) : h("p", { class: "muted small" }, "Nothing."),
        h("h4", null, "Left, with why on each project's own record"), p.left.length ? h("ul", { class: "plain small" }, p.left.map((k) => h("li", null, h("code", null, k)))) : h("p", { class: "muted small" }, "Nothing.")),
      record: d.record, recordId: p.record };
    } });
}

function pastList(past) {
  if (!past.length) return null;
  return h("section", { class: "section", "aria-labelledby": "bt-past-h" }, h("h3", { class: "label-h", id: "bt-past-h" }, "Earlier batches"),
    h("ul", { class: "plain bt-past" }, past.map((p) => h("li", null,
      h("button", { type: "button", class: "dq-link", "data-control": "record_trail", "data-key": "bt-past:" + p.record,
        "aria-label": "Open the record of " + (p.batch || p.record), onclick: () => pastRecord(p) },
      h("b", null, p.batch || p.record), " · ", p.kind === "decide" ? "decisions" : p.did === "dismissed" ? "fixes dismissed" : "fixes"),
      " ", h("span", { class: "small" }, appliedSaid(p) + " " + (p.did || "applied") + (p.left.length ? ", " + p.left.length + " left" : "")
        + " · " + (p.person || "") + (p.at ? " · " + localDateTime(p.at) : ""))))));
}

/* The section on the Jobs page: live batches (read again while one runs) and the earlier ones. */
export function batchesSection() {
  const box = h("section", { class: "section bt-section", "aria-labelledby": "bt-h", "data-panel": "batches" },
    h("h2", { class: "label-h", id: "bt-h" }, pick("Batches across projects", "Batches (in-process jobs)")),
    h("p", { class: "muted small", "aria-busy": "true" }, "Reading the batches…"));
  let timer = null;
  const paint = async () => {
    clearTimeout(timer);
    let d;
    try { d = await api("GET", "/api/jobs/batches"); } catch (e) {
      if (e instanceof AuthError) return;
      fill(box, box.firstChild, h("p", { class: "note warning" }, icon("alert"), " The batches could not be read: " + e.message));
      return;
    }
    if (!box.isConnected && timer !== null) return;
    const live = d.live || [];
    fill(box, box.firstChild,
      live.length ? h("div", { class: "cards bt-list" }, live.map((b) => batchCard(b, paint)))
        : h("div", { class: "empty teach", "data-empty": "batches" }, h("p", { class: "empty-t" }, "No batch has run since the cockpit started."),
          h("p", { class: "empty-how" }, "A batch appears here, item by item, when Rihma's fixes or its proposed decisions are applied to several projects, or a project is scanned. ",
            h("a", { href: "#/decide", "data-key": "bt-to-decide" }, "See what Rihma would settle for you"))),
      pastList(d.past || []));
    if (live.some((b) => b.state === "running")) timer = setTimeout(() => { if (box.isConnected) paint(); }, POLL_MS);
  };
  paint();
  return box;
}

/* Follow the one batch of ``kind`` that runs now into ``slot`` until it ends (the Decide page, while it settles). */
export function followBatch(kind, slot) {
  let stopped = false;
  const tick = async () => {
    if (stopped || !slot.isConnected) return;
    try {
      const d = await api("GET", "/api/jobs/batches");
      const b = (d.live || []).find((x) => x.kind === kind);
      if (b && !stopped) fill(slot, batchCard(b));
    } catch (e) { if (e instanceof AuthError) return; }
    setTimeout(tick, 700);
  };
  tick();
  return () => { stopped = true; };
}
