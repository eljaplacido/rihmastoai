/* The Board in a coding agent's session (FR-OBD1-AC-8, kernel/board_hooks.py): the "Session hooks" chip on the
   Board's header says whether a starting session reads the Board's open cards and whether an ending one rescans the
   project, the last thing a hook did (or why it did nothing), and whether live hooks are installed at all.

   Its drawer has the two toggles (data-key board-hooks:start, board-hooks:end), each a signed PUT of this project's
   own setting (the platform default is on, said beside it). With no live hooks, it says so and points to Connect on
   the Overview. Classes only. */

import { h, chip, api, enc, say, signed, needPerson, button } from "./core.js";
import { localDateTime } from "./words.js";
import { openDrawer, closeDrawer } from "./tracedrawer.js";
import { takeThere } from "./assistant.js";

function onOff(v) { return v ? "on" : "off"; }

async function toggle(pid, key, value, again) {
  if (!needPerson()) return;
  try {
    await api("PUT", "/api/projects/" + enc(pid) + "/board/hooks", Object.assign({ [key]: value }, signed()));
    say("Session hooks: " + key.replace(/_/g, " ") + " " + onOff(value) + " for this project.", "good");
    again();
  } catch (e) { say("Not changed: " + e.message, "warning"); }
}

function drawer(pid, st, again) {
  const last = st.last || null;
  const row = (key, control, dataKey, label) => h("li", null, h("b", null, label + ": " + onOff(st[key])), h("span", { class: "muted small" }, " (" + st[key + "_from"] + ") "),
    button(st[key] ? "Turn off" : "Turn on", { kind: "small", key: dataKey, control, onclick: () => { closeDrawer(); toggle(pid, key, !st[key], again); } }));
  openDrawer({ title: "Session hooks", icon: "bot", sub: st.scope,
    state: { tone: st.live_hooks ? "good" : "nm", icon: st.live_hooks ? "check-circle" : "dashed", text: st.live_hooks ? "live hooks installed" : "no live hooks yet" },
    what: "A coding-agent session connected to Rihmasto reads the Board's open cards when it starts, and rescans the project when it ends (signed by "
      + (st.signer ? st.signer[0] + " as " + st.signer[1] : "the person who connects it") + ").",
    body: h("div", null, h("ul", { class: "plain ps-dl" },
      row("inject_on_start", "board_hooks_start", "board-hooks:start", "Open cards at session start"),
      row("rescan_on_end", "board_hooks_end", "board-hooks:end", "Rescan at session end")),
    last ? h("p", { class: "small muted" }, "Last hook: " + last.event + " " + last.did + " " + localDateTime(last.at) + (last.why ? " (" + last.why + ")" : "")) : null),
    actions: st.live_hooks ? [] : [{ label: "Connect a coding agent", icon: "plug", key: "board-hooks:connect",
      onclick: (e, d) => { d.close(); takeThere({ route: "#/p/" + enc(pid) + "/overview", control: "ide_connect" }); } }] });
}

/* The chip on the Board's header; it reads the setting itself and repaints after a change. */
export function hooksChip(pid) {
  const holder = h("span", { class: "ob-hooks", "data-control": "board_hooks_end" });
  const paint = () => api("GET", "/api/projects/" + enc(pid) + "/board/hooks").then((st) => {
    const on = st.inject_on_start && st.rescan_on_end;
    const b = h("button", { type: "button", class: "btn small quiet", "data-control": "board_hooks_start", "data-key": "board-hooks",
      "aria-label": "Session hooks: open cards at start " + onOff(st.inject_on_start) + ", rescan at end " + onOff(st.rescan_on_end) },
    chip(st.live_hooks ? (on ? "good" : "warning") : "nm", "bot", "Session hooks: " + (st.live_hooks ? (on ? "on" : "start " + onOff(st.inject_on_start) + ", end " + onOff(st.rescan_on_end)) : "not connected")));
    b.addEventListener("click", () => drawer(pid, st, paint));
    holder.replaceChildren(b);
  }).catch(() => { holder.replaceChildren(); });
  paint();
  return holder;
}
