/* An archived project says so at the top (FR-SWO1): who archived it, when and why, where its work is now, and
   Restore, the one write it takes. The header then offers no write it would refuse (Advance, Pause, Report a change,
   Hand off, Bring someone in); Scan and Rihma suggests stay away too (projectstatus.js, kernel/fixes.py). Read from
   GET /api/projects/<pid> ``archived`` (kernel/archived_state.py). CSP-safe. */

import { S, h, icon, api, act, say, signed, needPerson, nav, enc, button } from "./core.js";
import { datum, localDateTime } from "./words.js";

export function isArchived(pid) {
  const p = S.project;
  return !!(p && p.meta && p.meta.archived && (!pid || p.meta.id === pid));
}

export function archivedBanner(p) {
  const st = p.archived;
  if (!p.meta.archived || !st) return null;
  const pid = p.meta.id;
  const box = h("section", { class: "callout archived-banner", role: "status", "data-panel": "archived", "aria-label": "Archived" });
  const restore = button("Restore", { icon: "undo", kind: "small primary", key: "arch-restore", "data-control": "restore_project",
    onclick: () => act(box, async () => {
      if (!needPerson()) return;
      await api("POST", "/api/projects/" + enc(pid) + "/restore", signed());
      say("Restored: it is listed and writable again.", "good");
      if (nav.rerender) await nav.rerender();
    }) });
  box.append(icon("folder"), h("div", null,
    h("b", null, "Archived: read-only"),
    h("p", { class: "small" }, "Archived by " + (st.by || "a person") + (st.at ? " on " + localDateTime(st.at) : "")
      + (st.reason ? ". Why: " : "."), st.reason ? datum(st.reason) : null),
    h("p", { class: "small muted" }, "Nothing runs on it and its checks do not run; no change is taken until a person restores it."),
    (st.holders || []).length ? h("p", { class: "small" }, "Its work is now in ",
      st.holders.map((x, i) => [i ? " and " : "", h("a", { href: x.route, "data-key": "arch-holder:" + x.id }, x.title)]), ".") : null),
  restore);
  return box;
}
