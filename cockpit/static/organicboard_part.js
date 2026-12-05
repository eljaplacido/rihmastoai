/* One part's work on the organic board (FR-OBD1-AC-5, kernel/organic_board_part.py): a "Part" select beside Group by
   narrows the Board to one part's cards (GET .../board/organic?part=<label>), with "showing part X: N cards".

   The parts listed are the Board's own (its groups by part, or the parts the server says it has when one is chosen),
   plus "All parts". The choice is read from "part=" in the address (Ask Rihma's Take me there sends it) and kept in
   the Board's state. Classes only. */

import { h } from "./core.js";

/* The part the address names, or "". */
export function partFromHash() {
  const m = (location.hash.split("?")[1] || "").match(/(?:^|&)part=([^&]+)/);
  try { return m ? decodeURIComponent(m[1]) : ""; } catch (e) { return ""; }
}

/* The query the Board's request adds for the chosen part. */
export function partQuery(st) { return st.part ? "&part=" + encodeURIComponent(st.part) : ""; }

/* The part kept in the address (so a reload or a shared link opens the same Board), without a new route. */
function keepInAddress(part) {
  const [path, query] = location.hash.split("?");
  const rest = (query || "").split("&").filter((kv) => kv && !kv.startsWith("part="));
  if (part) rest.push("part=" + encodeURIComponent(part));
  history.replaceState(null, "", path + (rest.length ? "?" + rest.join("&") : ""));
}

/* The Part select, or null when the Board has one part only and none is chosen. */
export function partFilter(b, st, reload) {
  const parts = b.parts || [];
  if (!st.part && parts.length < 2) return null;
  const sel = h("select", { "aria-label": "Show one part", "data-control": "board_part", "data-key": "ob-part" },
    h("option", { value: "", selected: !st.part || null }, "All parts"),
    parts.map((p) => h("option", { value: p, selected: p === st.part || null }, p)));
  sel.addEventListener("change", () => { st.part = sel.value; keepInAddress(st.part); reload(); });
  return h("label", { class: "small" }, "Part ", sel);
}

/* "showing part X: N cards", or null when no part is chosen. */
export function partSaid(b) {
  return b.part_said ? h("p", { class: "small muted ob-part-said", "data-key": "ob-part-said" }, b.part_said) : null;
}
