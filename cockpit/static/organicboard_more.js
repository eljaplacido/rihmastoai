/* More of a project's work on the organic board (FR-OBD1-AC-1, AC-6; kernel/board_more_cards.py, kernel/board_live.py):
   its commits, its hosted issues and pull requests, Rihma's proposals and the coding-agent sessions working now.

   Each kind has its icon. A proposal is marked "suggested by Rihma" (a dashed chip) and never looks like the project's
   own work; its drawer has Apply, which opens the fix's own confirmation (fixes.js confirmFix, the same signed apply as
   the Fixes panel). A commit opens its commit in the drawer; an issue or a pull request opens where it is hosted (a
   new tab, noopener). A live session card opens its lane in the Swarm. What could not be read (gh not signed in, an
   origin not on GitHub) is one muted line saying why and how to connect: not measured, never 0. Classes only. */

import { h, chip, enc, icon } from "./core.js";
import { confirmFix } from "./fixes.js";

export const SOURCE_MORE = { commit: "code", hosted_issue: "comment", hosted_pr: "merge", rihma_proposal: "sparkles", agent_session: "play" };
export const MORE_WORDS = { commit: "commits", hosted_issue: "hosted issues", hosted_pr: "pull requests", rihma_proposal: "Rihma's proposals",
  agent_session: "read live from active sessions" };

/* The chips a card of one of these kinds carries on the Board. */
export function moreChips(c) {
  const out = [];
  if (c.suggested) out.push(chip("nm", "sparkles", "suggested by Rihma"));
  if (c.live) out.push(chip("info", "play", "live"));
  if ((c.commits || []).length) out.push(chip("neutral", "code", c.commits.length + (c.commits.length === 1 ? " commit" : " commits")));
  if (c.moved) out.push(chip("accent", "arrow-right", "moved by " + (c.moved.by || "someone") + " · source still says " + (c.moved.source_says || "")));
  if (c.move_lapsed) out.push(chip("warning", "undo", "move lapsed: " + c.move_lapsed.said));
  return out;
}

/* The first step of a card's drawer when it is not from the scan, or null. */
export function moreStep(pid, b, c) {
  if (c.live) return { icon: "play", text: "Read live from the session on this machine" + (c.doing ? " (now: " + c.doing + ")" : ""), at: c.at, tone: "info" };
  if (c.source && c.source.kind === "commit") return { icon: "code", text: "Commit " + c.code + " by " + (c.author || "someone") + " in " + c.part, at: c.at, tone: "good" };
  if (c.url) return { icon: SOURCE_MORE[c.source.kind], text: "Open " + (c.source.kind === "hosted_pr" ? "pull request " : "issue ") + c.code + " where it is hosted", at: c.at, tone: "info" };
  if (c.suggested) return { icon: "sparkles", text: "Proposed by Rihma (" + ((c.fix || {}).impact || "impact not said") + "): not the project's own work", tone: "info" };
  return null;
}

/* The drawer's actions for these cards. */
export function moreActions(pid, c, repaint) {
  const acts = [];
  if (c.live) acts.push({ label: "Open its lane in the Swarm", icon: "bot", key: "ob-swarm", onclick: (e, d) => { d.close(); location.hash = "#/p/" + enc(pid) + "/swarm"; } });
  if (c.url) acts.push({ label: "Open where it is hosted", icon: "external", key: "ob-hosted", onclick: () => window.open(c.url, "_blank", "noopener") });
  if (c.suggested && c.fix && c.fix.id) acts.push({ label: "Apply", icon: "check", kind: "primary", key: "ob-proposal-apply", control: "ob_proposal_apply",
    onclick: (e, d) => { d.close(); confirmFix(c.fix, [pid], repaint); } });
  (c.commits || []).slice(0, 3).forEach((m, i) => acts.push({ label: "Commit " + m.sha + ": " + String(m.subject || "").slice(0, 40), icon: "code", key: "ob-commit:" + i,
    onclick: (e, d) => { d.close(); location.hash = "#/p/" + enc(pid) + "/trace"; } }));
  return acts;
}

/* What the Board could not read, with why and how to connect, or null. */
export function unreadNote(b) {
  const rows = b.unread || [];
  if (!rows.length) return null;
  return h("p", { class: "muted small ob-unread", "data-key": "ob-unread" }, icon("info"), " Not read: ",
    rows.map((u) => u.why).join("; ") + (rows.some((u) => /gh /.test(u.why)) ? " (sign in with gh auth login)" : "") + ".");
}

/* A proposal's Apply beside its card: the fix's own confirmation (what it writes, for which project), then signed. */
export function applyButton(pid, c, repaint) {
  if (!c.suggested || !c.fix || !c.fix.id) return null;
  const b = h("button", { type: "button", class: "btn small quiet", "data-control": "ob_proposal_apply", "data-key": "ob-apply:" + c.id,
    "aria-label": "Apply Rihma's proposal: " + c.title }, icon("check"), h("span", { class: "lbl" }, "Apply"));
  b.addEventListener("click", () => confirmFix(c.fix, [pid], repaint));
  return b;
}
