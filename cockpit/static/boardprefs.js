/* The Board's lane choices kept per person on the server (FR-OBD1-AC-4, cockpit/board_prefs_routes.py): the group,
   the folded lanes, "+N more" per cell, the open Done cells, compact cards and old plans shown follow the person to
   any browser (GET and PUT /api/board/prefs, outside every ledger). This browser keeps only a copy to draw from
   while offline. The first load for a person moves what an earlier version kept in this browser ("rihma.ob.<pid>")
   to the server in one save, then forgets the browser's copy (as layoutstore.js does). With no person chosen, the
   choices stay in this browser only, and the Board says so. Saves are debounced (600 ms). */

import { S, api, enc, local, signed } from "./core.js";

const SAVE_MS = 600;
const KEYS = ["by", "folded", "more", "open", "compact", "old"];
const timers = {};

function who() { return (S.person || "").trim(); }
function oldKey(pid) { return "rihma.ob." + pid; }
function cacheKey(pid) { return "rihma.obp." + (who() || "-") + "." + pid; }
function readLocal(key) { try { return JSON.parse(local.get(key) || "null") || null; } catch (e) { return null; } }
function plain(st) {
  const out = {};
  if (!st || typeof st !== "object") return out;
  KEYS.forEach((k) => { if (st[k] !== undefined) out[k] = st[k]; });
  if (out.open && !Array.isArray(out.open)) out.open = Object.keys(out.open).filter((k) => out.open[k]);   // an earlier map
  return out;
}

/* Whether the choices are kept on the server for a named person (else in this browser only). */
export function keptOnServer() { return !!who(); }

/* The person's choices for the project's Board: the server's, else this browser's copy, always in the current shape
   (an earlier version kept the open Done cells as a map). Never throws. */
export async function loadPrefs(pid) {
  if (!who()) return plain(readLocal(oldKey(pid)));
  try {
    const out = await api("GET", "/api/board/prefs?scope=" + enc(pid) + "&person=" + enc(who()));
    const old = readLocal(oldKey(pid));
    if (!out.saved && old && Object.keys(plain(old)).length) {      // an earlier version kept them here: move them once
      await api("PUT", "/api/board/prefs", Object.assign({ scope: pid, prefs: plain(old) }, signed()));
      local.del(oldKey(pid));
      local.set(cacheKey(pid), JSON.stringify(plain(old)));
      return plain(old);
    }
    local.set(cacheKey(pid), JSON.stringify(out.prefs || {}));
    return plain(out.prefs);
  } catch (e) {
    return plain(readLocal(cacheKey(pid)) || readLocal(oldKey(pid)));      // offline: the copy this browser keeps
  }
}

/* Keep the choices: on the server for a named person (debounced), always in this browser's copy. */
export function savePrefs(pid, st) {
  const prefs = plain(st);
  if (!who()) { local.set(oldKey(pid), JSON.stringify(prefs)); return; }
  local.set(cacheKey(pid), JSON.stringify(prefs));
  clearTimeout(timers[pid]);
  timers[pid] = setTimeout(() => {
    api("PUT", "/api/board/prefs", Object.assign({ scope: pid, prefs }, signed())).catch(() => { /* kept in the copy */ });
  }, SAVE_MS);
}
