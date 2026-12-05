/* "Since yesterday" / "This week" changes on the organic board (FR-STA1-AC-17; kernel/scan_history.py).
   Fetches GET /api/projects/{pid}/board/since?hours=24|168 (read only), draws the summary chips opening the drill
   drawer, and gives each card its "new" or "moved from ..." badge. Classes only, no inline styles. */

import { h, fill, chip, api, enc, button, plural } from "./core.js";
import { openDrawer } from "./tracedrawer.js";
import { openAssistant, send as askRihma } from "./assistant.js";

function openList(title, items, baseSaid) {
  openDrawer({
    title,
    sub: baseSaid || "Compared with the baseline scan",
    icon: "pulse",
    state: { tone: "info", icon: "pulse", text: plural(items.length, "card") },
    what: items.length ? "Cards that changed since the baseline scan." : "No card in this group since the baseline scan.",
    body: items.length ? h("ul", { class: "plain ps-dl" }, items.map((c) => h("li", null,
      c.code ? h("b", { class: "mono" }, c.code + " ") : null, c.title || c.id,
      h("span", { class: "muted small" }, " · " + String(c.column || "").replace("_", " ")
        + (c.from ? " (from " + String(c.from).replace("_", " ") + ")" : "")
        + (c.gone ? " (removed)" : ""))))) : null,
    record: items,
    actions: [{ label: "Ask Rihma what changed", icon: "sparkles", key: "bs-ask", control: "assistant",
      onclick: (e, d) => { d.close(); openAssistant(); askRihma("What changed on the board since yesterday?"); } }],
  });
}

function chipBtn(tone, text, key, onclick) {
  return h("button", { type: "button", class: "bs-chip", "data-key": key, "data-control": "board_since", onclick },
    chip(tone, null, text));
}

export function sinceBadge(c, badges) {
  const b = badges && badges[c.id];
  if (!b) return null;
  return chip(b === "new" ? "good" : "info", null, b, { "data-since-badge": b });
}

export function sinceStrip(pid, onBadges) {
  const box = h("span", { class: "bs-strip", "data-id": "board_since" });
  let hours = 24;
  const load = () => api("GET", "/api/projects/" + enc(pid) + "/board/since?hours=" + hours).then((d) => {
    if (!box.isConnected) return;
    if (onBadges) onBadges(d.badges || {});
    const toggle = button(hours >= 168 ? "This week" : "Since yesterday", {
      icon: "clock", kind: "small quiet", key: "ob-since-window", control: "board_since_window",
      onclick: () => { hours = hours >= 168 ? 24 : 168; load(); },
    });
    if (!d.measured) {
      fill(box, chip("nm", "dashed", d.why || "not measured", { "data-control": "board_since", "data-key": "ob-since:nm" }), toggle);
      return;
    }
    const c = d.counts || {};
    const baseSaid = d.baseline && (d.baseline.said || ("Baseline " + d.baseline.id));
    fill(box,
      chipBtn("good", "+" + (c.new || 0) + " new", "ob-since:new", () => openList("New cards (" + d.window + ")", d.new || [], baseSaid)),
      chipBtn("info", (c.moved || 0) + " moved", "ob-since:moved", () => openList("Moved cards (" + d.window + ")", d.moved || [], baseSaid)),
      chipBtn("neutral", (c.closed || 0) + " done", "ob-since:done", () => openList("Done or gone (" + d.window + ")", d.closed || [], baseSaid)),
      toggle);
  }).catch(() => { if (box.isConnected) fill(box); });
  load();
  return box;
}
