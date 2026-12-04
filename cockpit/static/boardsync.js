/* The External board panel on a project's Board (FR-XBD1; kernel/board_sync.py): keeping the board the project keeps
   outside git in step with Rihmasto's Board.

   Its header chip says "In step", "N differ" or "not measured" when the board was never read (xb_state), with the last
   pull and push and when. Link it / Change (xb_link, extboard.js), Pull now (xb_pull: reads the board, never changes
   it; when it cannot be read it says why, never 0 items). The changes list (xb_preview) is the dry run: each
   difference matched by code, link or title, ours behind theirs (shown, as its card), theirs behind ours (ticked to
   push), only ours (ticked to create), only theirs (Ignore) or changed on both sides (Keep ours / Keep theirs,
   xb_conflict). "Review the changes and push" (xb_push) lists each change to confirm once, signed, then the push runs
   as a job with live progress; a refused change is said on its line and never stops the rest. For a board only an
   agent reaches, the changes go to the agent's outbox (rihma_board_outbox over MCP). Classes only. */

import { h, fill, chip, api, enc, say, signed, needPerson, button, plural, openModal, closeModal } from "./core.js";
import { emptyState, localDateTime } from "./words.js";
import { watch } from "./progress.js";
import { openAssistant, send as askRihma } from "./assistant.js";
import { linkDialog } from "./extboard.js";

const KIND_TONE = { push: "accent", create: "accent", pull: "info", only_theirs: "neutral", conflict: "critical" };
const COL = { backlog: "Backlog", in_progress: "In progress", review: "Review", done: "Done" };

function stateChip(p) {
  if (p.drift === null || p.drift === undefined) return chip("nm", "dashed", "not measured", { "data-control": "xb_state", "data-key": "xb-state" });
  return p.in_step ? chip("good", "check-circle", "In step", { "data-control": "xb_state", "data-key": "xb-state" })
    : chip("warning", "alert", plural(p.drift, "difference"), { "data-control": "xb_state", "data-key": "xb-state" });
}

async function post(pid, path, body, words) {
  if (!needPerson()) return null;
  try {
    const out = await api("POST", "/api/projects/" + enc(pid) + "/board/sync" + path, Object.assign(body || {}, signed()));
    if (words) say(words(out), "good");
    return out;
  } catch (e) { say("Not done: " + e.message, "warning"); return null; }
}

function deltaRow(pid, d, picked, again) {
  const box = d.ticked !== undefined && (d.kind === "push" || d.kind === "create")
    ? h("input", { type: "checkbox", checked: picked.has(d.id) || null, disabled: d.held ? true : null, "aria-label": "Push " + (d.code || d.title), "data-key": "xb-tick:" + d.id }) : null;
  if (box) box.addEventListener("change", () => { if (box.checked) picked.add(d.id); else picked.delete(d.id); });
  const keep = (how, label) => button(label, { kind: "small quiet", key: "xb-keep:" + how + ":" + d.id, control: "xb_conflict",
    onclick: () => post(pid, "/resolve", { delta: d.id, keep: how }, () => label + ": " + (d.code || d.title)).then((o) => { if (o) again(); }) });
  const words = (d.ours ? "ours " + COL[d.ours] : "not ours") + " · " + (d.theirs ? "theirs " + (d.their_word || COL[d.theirs]) : "not on the board")
    + (d.to_word && (d.kind === "push" || d.kind === "create") ? " → it becomes “" + d.to_word + "”" : "");
  return h("li", { class: "xb-delta k-" + d.kind, "data-delta": d.id }, box, chip(KIND_TONE[d.kind], null, d.said),
    h("span", { class: "xb-t" }, d.code ? h("span", { class: "mono" }, d.code + " ") : null, d.title || ""), h("small", { class: "muted" }, " " + words + (d.held ? " (" + d.held + ")" : "")),
    d.kind === "conflict" ? [keep("ours", "Keep ours"), keep("theirs", "Keep theirs")] : null,
    d.kind === "only_theirs" ? keep("ignore", "Ignore") : null);
}

function confirmPush(pid, plan, picked, again) {
  const chosen = plan.deltas.filter((d) => picked.has(d.id));
  if (!chosen.length) { say("Tick the changes to push first.", "warning"); return; }
  const body = h("div", null, h("p", null, "These " + plural(chosen.length, "change") + " go to the board, signed by you, one by one:"),
    h("ul", { class: "plain xb-confirm" }, chosen.map((d) => h("li", null, (d.code ? d.code + " " : "") + (d.title || "") + ": " + (d.kind === "create" ? "created as “" + d.to_word + "”" : "“" + (d.their_word || "") + "” → “" + d.to_word + "”")))),
    h("div", { class: "btns" }, button("Push " + plural(chosen.length, "change"), { kind: "primary", key: "xb-push:confirm", control: "xb_push",
      onclick: () => { closeModal(); post(pid, "", { deltas: chosen.map((d) => d.id) }, (o) => "Pushing " + plural(o.started, "change") + "…").then((o) => { if (o) again(true); }); } }),
    button("Cancel", { kind: "quiet", key: "xb-push:cancel", onclick: () => closeModal() })));
  openModal("Push to the external board", body, { icon: "upload" });
}

/* The panel: reads the plan and the link itself and repaints after each act; ``onChange`` refreshes the Board's cards. */
export function syncPanel(pid, onChange) {
  const box = h("section", { class: "card xb-board", "data-id": "external_board", "aria-labelledby": "xb-h" });
  const picked = new Set();
  const paint = (pushing) => Promise.all([api("GET", "/api/projects/" + enc(pid) + "/board/sync"), api("GET", "/api/projects/" + enc(pid) + "/board/link")]).then(([p, link]) => {
    if (!box.isConnected) return;
    picked.clear();
    p.deltas.filter((d) => d.ticked).forEach((d) => picked.add(d.id));
    const again = (job) => paint(job);
    const refresh = () => { if (onChange) onChange(); else paint(); };
    const head = h("header", { class: "card-head" }, h("h3", { class: "card-t", id: "xb-h" }, "External board"),
      h("span", { class: "card-tools" }, stateChip(p),
        button(link.linked ? "Change" : "Link it", { kind: link.linked ? "small quiet" : "small primary", icon: "link", key: "xb-link", control: "xb_link", onclick: () => linkDialog(pid, link, again) }),
        link.linked ? button("Pull now", { kind: "small", icon: "refresh", key: "xb-pull", control: "xb_pull",
          onclick: () => post(pid, "/pull", {}, (o) => o.pulled.why ? o.pulled.why.replace(/^not read/, "Not read") : "Read " + plural(o.pulled.count, "item") + " from the board.").then((o) => { if (o) refresh(); }) }) : null));
    const facts = h("p", { class: "muted small" }, link.linked ? link.kind_said + " · " + (link.address || "") + " · " + link.direction + " · status map: " + link.status_map_scope : "No board is linked to this project.",
      p.last_pull ? " · last pull " + localDateTime(p.last_pull.at) + (p.last_pull.why ? " (" + p.last_pull.why + ")" : "") : "",
      p.last_push ? " · last push " + localDateTime(p.last_push.at) : "");
    if (!link.linked && p.drift === null) {
      fill(box, head, facts, emptyState("external_board", h("div", { class: "btns" },
        button("Link it", { kind: "primary", icon: "link", key: "xb-link-empty", control: "xb_link", onclick: () => linkDialog(pid, link, again) }),
        button("Ask Rihma how", { kind: "quiet", icon: "sparkles", key: "xb-ask", control: "assistant", onclick: () => { openAssistant(); askRihma("Is the external board in step?"); } })), { icon: "link" }));
      return;
    }
    const list = p.deltas.length ? h("ul", { class: "plain xb-deltas", "data-control": "xb_preview", "data-key": "xb-preview" }, p.deltas.map((d) => deltaRow(pid, d, picked, again)))
      : h("p", { class: "muted small", "data-control": "xb_preview" }, p.drift === null ? p.why + "." : "Nothing differs.");
    const live = pushing || (p.progress && p.progress.state === "running")
      ? watch({ url: "/api/projects/" + enc(pid) + "/board/sync", title: "Keeping the board in step", id: "xb-prg", icon: "upload", control: "xb_push", compact: true, onEnd: () => refresh() }).el : null;
    const pushBtn = p.deltas.some((d) => d.ticked) ? button("Review the changes and push", { kind: "primary", icon: "upload", key: "xb-push", control: "xb_push", onclick: () => confirmPush(pid, p, picked, again) }) : null;
    fill(box, head, facts, live, list, h("div", { class: "btns" }, pushBtn,
      link.kind === "agent" ? h("p", { class: "muted small" }, p.outbox
        ? plural(p.outbox, "change") + " waiting in the agent's outbox (rihma_board_outbox); it reports the board back (rihma_board_report)."
        : "Only your coding agent reaches this board: pushed changes wait in its outbox (rihma_board_outbox) and it reports the board back (rihma_board_report).") : null));
  }).catch((e) => { if (box.isConnected) fill(box, h("p", { class: "muted small" }, "The external board could not be read: " + e.message)); });
  paint();
  return box;
}
