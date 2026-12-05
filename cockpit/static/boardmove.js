/* Moving a card on the organic board is one click (FR-OBD1-AC-2, kernel/board_moves.py): signed, ledgered, and the
   project's own source stays master.

   Each of the project's own cards has a one-click "→ <next column>" beside it (data-key ob-move:<id>); its drawer has
   Move to for the three other columns (ob-move-to:<col>) and, once moved, Undo the move. A moved card shows "moved by
   <person> · source still says <word>"; when a later scan reads another word for it, the move lapses and the card
   says so. Every move is a signed POST, then the Board repaints; with no person chosen it says so and asks for the
   name first. Keyboard reachable (plain buttons), classes only. Cards that are not the project's own work (commits,
   hosted issues, Rihma's proposals, live sessions) are not moved here. */

import { h, icon, api, enc, say, signed, needPerson } from "./core.js";

const NEXT = { backlog: "in_progress", in_progress: "review", review: "done", done: null };
const WORDS = { backlog: "Backlog", in_progress: "In progress", review: "Review", done: "Done" };
const NOT_OWN = ["commit", "hosted_issue", "hosted_pr", "rihma_proposal", "agent_session"];

export function movable(c) { return !NOT_OWN.includes((c.source || {}).kind); }

async function send(pid, path, body, done) {
  if (!needPerson()) return;
  try {
    const out = await api("POST", "/api/projects/" + enc(pid) + "/board/organic/" + path, Object.assign(body, signed()));
    say(out.said, "good");
    if (done) done();
  } catch (e) {
    say("Not moved: " + e.message, "warning");
  }
}

export function moveCard(pid, c, to, done) { return send(pid, "move", { card: c.id, to }, done); }

/* The one-click move beside a card, to its next column; null for a Done card or one that is not the project's own. */
export function moveButton(pid, c, done) {
  const to = NEXT[c.column];
  if (!to || !movable(c)) return null;
  const b = h("button", { type: "button", class: "btn small quiet ob-move", "data-control": "board_move", "data-key": "ob-move:" + c.id,
    "aria-label": "Move " + (c.code ? c.code + " " : "") + c.title + " to " + WORDS[to] }, icon("arrow-right"), h("span", { class: "lbl" }, WORDS[to]));
  b.addEventListener("click", () => moveCard(pid, c, to, done));
  return b;
}

/* The drawer's Move to the other columns, and Undo the move once moved. */
export function moveActions(pid, c, done) {
  if (!movable(c)) return [];
  const acts = Object.keys(WORDS).filter((col) => col !== c.column).map((col) => ({ label: "Move to " + WORDS[col], icon: "arrow-right",
    key: "ob-move-to:" + col, control: "board_move", onclick: (e, d) => { d.close(); moveCard(pid, c, col, done); } }));
  if (c.moved || c.move_lapsed) {
    acts.push({ label: "Undo the move", icon: "undo", key: "ob-unmove", control: "board_unmove",
      onclick: (e, d) => { d.close(); send(pid, "unmove", { card: c.id }, done); } });
  }
  return acts;
}

/* The undo beside a moved card, so it is one click back too. */
export function unmoveButton(pid, c, done) {
  if (!c.moved && !c.move_lapsed) return null;
  const b = h("button", { type: "button", class: "btn small quiet", "data-control": "board_unmove", "data-key": "ob-unmove:" + c.id,
    "aria-label": "Undo the move of " + (c.code ? c.code + " " : "") + c.title }, icon("undo"), h("span", { class: "lbl" }, "Undo"));
  b.addEventListener("click", () => send(pid, "unmove", { card: c.id }, done));
  return b;
}
