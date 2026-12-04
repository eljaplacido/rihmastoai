/* Where a change came from (FR-SIG1-AC-17, kernel/change_origin.py): a change made from a Square theme keeps
   payload.theme, payload.theme_label and payload.signals; its card says "From the Square theme “…” (N signals)",
   linking to the theme on the Square. Nothing for a change from no theme. CSP-safe: classes only. */

import { h, enc } from "./core.js";

export function originLine(pid, c) {
  const pl = (c && c.payload) || {};
  if (!pl.theme) return null;
  const n = (pl.signals || []).length;
  const label = pl.theme_label || pl.theme;
  return h("p", { class: "small change-origin", "data-key": "change-origin:" + c.id },
    h("a", { href: "#/square?project=" + enc(pid) + "&theme=" + enc(pl.theme), "data-control": "signal_trace" },
      "From the Square theme “" + label + "” (" + n + (n === 1 ? " signal" : " signals") + ")"));
}
