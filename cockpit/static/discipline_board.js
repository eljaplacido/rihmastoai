/* Board variants and the discipline board (FR-STA2; kernel/board_variants.py, kernel/discipline_board.py).

   On a project's Board header, the "Board variant" control (data-control board_variant) says which variant applies
   (Standard: one Board for the whole project; Disciplines: one board per discipline, game studio or product team
   preset, or the project's own disciplines) and whether it is this project's own choice or every project's default.
   Its dialog sets either, signed; "Use the platform default here" drops this project's own choice.

   With the disciplines variant, the discipline boards sit above the project's own work: one collapsible lane per
   discipline with its cards per column and owners (board_disciplines), the needs between disciplines, late first
   for production (board_needs), each discipline's heartbeat: fresh, medium, stale or "no heartbeat read", never
   quiet (board_heartbeats), and its handbook or the gap with how to add it (board_handbooks). Every row opens its
   source or asks Rihma. The Board's Group by gains Discipline. Classes only. */

import { S, h, fill, chip, api, enc, say, signed, needPerson, button, plural, openModal, closeModal } from "./core.js";
import { emptyState, localDateTime } from "./words.js";
import { openDrawer } from "./tracedrawer.js";
import { openAssistant, send as askRihma } from "./assistant.js";
import { syncPanel } from "./boardsync.js";

const COLS = ["backlog", "in_progress", "review", "done"];
const COL_WORDS = { backlog: "Backlog", in_progress: "In progress", review: "Review", done: "Done" };
const BEAT = { fresh: ["good", "activity"], medium: ["warning", "clock"], stale: ["serious", "clock"], not_measured: ["nm", "dashed"] };
const NEED = { late: ["critical", "alert"], open: ["warning", "clock"], met: ["good", "check-circle"] };

function ask(q) { openAssistant(); askRihma(q); }

// -- the variant: which applies, and the dialog that sets it -------------------------------------------------------

async function setVariant(pid, body, again) {
  if (!needPerson()) return;
  const platform = body.scope === "platform";
  try {
    const out = await api("PUT", "/api/projects/" + enc(pid) + "/board/variant", Object.assign(body, signed()));
    closeModal();
    say("Board variant: " + out.variant + " (" + out.scope_said + ")" + (platform ? ", the default for every project." : "."), "good");
    again();
  } catch (e) { say("Not changed: " + e.message, "warning"); }
}

function customRows(text) {
  return String(text || "").split("\n").map((l) => l.trim()).filter(Boolean).map((l) => {
    const [label, folders] = l.split(":");
    return { label: label.trim(), folders: (folders || "").split(",").map((f) => f.trim()).filter(Boolean) };
  });
}

function variantDialog(pid, v, again) {
  const radio = (name, value, label, on) => h("label", { class: "dv-opt" }, h("input", { type: "radio", name, value, checked: on || null, "data-key": "dv:" + name + ":" + value }), " " + label);
  const preset = h("select", { "aria-label": "Disciplines preset", "data-key": "dv:preset" },
    Object.entries(v.presets).map(([id, label]) => h("option", { value: id, selected: (v.preset || "game_studio") === id || null }, label)),
    h("option", { value: "custom", selected: (!v.preset && v.custom.length) || null }, "Our own disciplines only"));
  const custom = h("textarea", { rows: "4", "aria-label": "Your own disciplines", "data-key": "dv:custom",
    placeholder: "One per line, with its folders: Level art: Levels/Art, Assets/Levels" },
  (v.custom || []).map((d) => d.label + ": " + (d.folders || []).join(", ")).join("\n"));
  const form = h("form", { class: "dv-form" },
    h("fieldset", null, h("legend", null, "Variant"),
      radio("variant", "standard", "Standard: one Board for the whole project", v.variant === "standard"),
      radio("variant", "disciplines", "Disciplines: one board per discipline", v.variant === "disciplines")),
    h("label", { class: "small" }, "Preset ", preset),
    h("label", { class: "small dv-custom" }, "Add or rename disciplines (a preset's name changes it, a new name adds one)", custom),
    h("fieldset", null, h("legend", null, "Applies to"),
      radio("scope", "project", "This project only", true),
      h("span", { "data-control": "board_variant_platform" }, radio("scope", "platform", "Every project (the platform default)", false))),
    h("p", { class: "muted small" }, "Now: " + v.variant + " · " + v.scope_said + ". Platform default: " + v.platform.variant
      + (v.platform.preset ? " (" + v.presets[v.platform.preset] + ")" : "") + ". Chosen by a product owner, developer or IT; signed and recorded."),
    h("div", { class: "btns" },
      button("Save", { kind: "primary", type: "submit", key: "dv:save", control: "board_variant" }),
      v.scope === "project" ? button("Use the platform default here", { kind: "quiet", key: "dv:inherit", control: "board_variant",
        onclick: (e) => { e.preventDefault(); setVariant(pid, { inherit: true, variant: "standard", scope: "project" }, again); } }) : null));
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    const val = (n) => (form.querySelector("input[name=" + n + "]:checked") || {}).value;
    const body = { variant: val("variant"), scope: val("scope"), preset: preset.value, disciplines: customRows(custom.value) };
    setVariant(pid, body, again);
  });
  openModal("Board variant", form, { icon: "layers" });
}

/* The header's control: which variant applies and where it comes from; a click opens the dialog. */
export function variantControl(pid, again) {
  const holder = h("span", { class: "dv-ctl" });
  api("GET", "/api/projects/" + enc(pid) + "/board/variant").then((v) => {
    const words = v.variant === "disciplines" ? "Disciplines" + (v.preset ? " · " + v.presets[v.preset] : " · our own") : "Standard";
    holder.replaceChildren(button("Board: " + words, { kind: "small quiet", icon: "layers", key: "board-variant", control: "board_variant",
      aria: "Board variant: " + words + ", " + v.scope_said, onclick: () => variantDialog(pid, v, again) }),
    chip(v.scope === "project" ? "info" : "neutral", null, v.scope === "project" ? "this project" : "every project"));
  }).catch(() => holder.replaceChildren());
  return holder;
}

// -- the discipline boards -----------------------------------------------------------------------------------------

function laneEl(pid, d, st) {
  const folded = st.folded.has(d.id);
  const toggle = button(d.label, { icon: folded ? "chevron-right" : "chevron-down", kind: "small quiet", key: "db-lane:" + d.id, expanded: String(!folded),
    onclick: () => { if (folded) st.folded.delete(d.id); else st.folded.add(d.id); st.redraw(); } });
  const cells = COLS.map((c) => h("div", { class: "db-cell col-" + c, "data-col": c }, h("p", { class: "db-colmini" }, COL_WORDS[c] + " " + d.counts[c]),
    h("ul", { class: "plain" }, d.cards.filter((x) => x.column === c).slice(0, 6).map((x) => h("li", null, h("button", { type: "button", class: "db-card", "data-key": "db-card:" + x.id,
      onclick: () => openDrawer({ title: (x.code ? x.code + " · " : "") + x.title, icon: "layers", sub: d.label,
        what: "In " + d.label + " because " + x.discipline_by + "." + (x.owner ? " Owner: " + x.owner + "." : "") + (x.status ? " Its own word: " + x.status + "." : ""),
        record: x, recordId: x.id, actions: [{ label: "Ask Rihma about it", icon: "sparkles", key: "db-ask", control: "assistant",
          onclick: (e, dr) => { dr.close(); ask("What does " + d.label + " need for " + (x.code || x.title) + "?"); } }] }) },
    x.code ? h("span", { class: "mono" }, x.code + " ") : null, x.title))))));
  return h("section", { class: "db-lane" + (folded ? " folded" : ""), "data-discipline": d.id, "aria-label": d.label + ": " + plural(d.total, "card") },
    h("header", { class: "db-lane-h" }, toggle, h("span", { class: "muted small" }, plural(d.total, "card") + (d.owners.length ? " · " + d.owners.join(", ") : " · no owner said"))),
    folded ? null : h("div", { class: "db-row" }, cells));
}

function needsEl(v, st) {
  const label = Object.fromEntries(v.variant.disciplines.map((d) => [d.id, d.label]));
  const nv = v.needs_view || {};
  const open = (v.needs || []).filter((n) => n.state !== "met");
  const hasMine = nv.focus === "mine" && open.some((n) => n.on_mine);
  const rows = (st.onlyMine && hasMine ? open.filter((n) => n.on_mine) : open).slice(0, 12);
  const note = nv.said ? h("span", { class: "muted small" }, " · " + nv.said) : null;
  const mineBtn = hasMine ? button(st.onlyMine ? "Show all disciplines" : "Only my discipline", {
    kind: "small quiet", key: "db-needs-mine", onclick: () => { st.onlyMine = !st.onlyMine; st.redraw(); }
  }) : null;
  return h("div", { class: "db-sec", "data-control": "board_needs", "data-key": "db-needs" },
    h("div", { class: "db-sec-h" }, h("h4", { class: "ps-h" }, "Needs between disciplines" + (v.late ? " · " + v.late + " late" : ""), note), mineBtn),
    rows.length ? h("ul", { class: "plain db-needs" }, rows.map((n, i) => h("li", null, h("button", { type: "button", class: "db-need" + (n.on_mine ? " is-mine" : ""), "data-key": "db-need:" + i,
      onclick: () => openDrawer({ title: (label[n.from] || n.from) + " needs " + n.what, icon: "link", sub: "from " + (label[n.to] || n.to),
        state: { tone: NEED[n.state][0], icon: NEED[n.state][1], text: n.state + (n.due ? " · due " + n.due : "") },
        what: n.open_said + ". Written in " + n.source + " (" + n.kind + ").", source: { path: String(n.source).split(/[:#]/)[0], line: Number(String(n.source).split(":")[1]) || null, label: "Where it is written" },
        record: n, actions: [{ label: "Ask Rihma what to do", icon: "sparkles", key: "db-need-ask", control: "assistant",
          onclick: (e, d) => { d.close(); ask("What does " + (label[n.from] || n.from) + " need from " + (label[n.to] || n.to) + "?"); } }] }) },
    chip(NEED[n.state][0], NEED[n.state][1], n.state), n.on_mine ? [" ", chip("accent", null, "your discipline")] : null,
    " " + (label[n.from] || n.from) + " → " + (label[n.to] || n.to) + ": " + n.what, h("small", { class: "muted" }, " · " + n.open_said)))))
      : h("p", { class: "muted small" }, "No open need between disciplines is written down (items' needs fields, NEEDS.md, questions waiting on a discipline in UPDATES.md)."));
}

function beatsEl(v) {
  return h("div", { class: "db-sec", "data-control": "board_heartbeats", "data-key": "db-beats" }, h("h4", { class: "ps-h" }, "Heartbeat per discipline"),
    h("ul", { class: "plain chips db-beats" }, (v.heartbeats || []).map((b) => h("li", { title: null }, chip(BEAT[b.state][0], BEAT[b.state][1], b.label + ": " + (b.state === "not_measured" ? "no heartbeat read" : b.state), { "data-key": "db-beat:" + b.id, "aria-label": b.label + ": " + b.said })))));
}

function booksEl(v) {
  return h("div", { class: "db-sec", "data-control": "board_handbooks", "data-key": "db-books" }, h("h4", { class: "ps-h" }, "Handbooks"),
    h("ul", { class: "plain db-books" }, (v.handbooks || []).map((b) => h("li", null, b.found
      ? h("button", { type: "button", class: "db-book", "data-key": "db-book:" + b.id,
        onclick: () => openDrawer({ title: b.label + " handbook", icon: "book", sub: b.root,
          state: { tone: "good", icon: "book", text: "Found" },
          what: b.label + "'s handbook is in " + b.root + " at " + b.path + (b.line ? ":" + b.line : "") + ".",
          source: { path: b.path, line: b.line || null, label: "Where it is" }, record: b,
          actions: [{ label: "Ask Rihma about it", icon: "sparkles", key: "db-book-ask", control: "assistant",
            onclick: (e, d) => { d.close(); ask("Where is the " + b.label + " handbook?"); } }] }) },
      chip("good", "book", b.label), " ", h("code", null, b.root + ": " + b.path + (b.line ? ":" + b.line : "")))
      : [chip("nm", "dashed", b.label + ": no handbook"), " ", button("How to add it", { kind: "small quiet", key: "db-book-how:" + b.id,
        onclick: () => openDrawer({ title: b.label + " handbook", icon: "book", what: b.how, actions: [{ label: "Ask Rihma how", icon: "sparkles", key: "db-book-ask", control: "assistant",
          onclick: (e, d) => { d.close(); ask("Where is the " + b.label + " handbook, and how do I write one?"); } }] }) })]))));
}

/* The discipline boards, or nothing when the project's Board is the standard one. */
export function disciplinePanel(pid) {
  const box = h("section", { class: "card db-board", "data-id": "board_disciplines", "data-control": "board_disciplines", "aria-labelledby": "db-h" });
  const st = { folded: new Set(), onlyMine: false };
  const qs = "?persona=" + enc(S.persona || "") + "&person=" + enc(S.person || "");
  api("GET", "/api/projects/" + enc(pid) + "/board/disciplines" + qs).then((v) => {
    if (!box.isConnected || !v.applies) { box.remove(); return; }
    const head = h("header", { class: "card-head" }, h("h3", { class: "card-t", id: "db-h" }, "Discipline boards"),
      h("span", { class: "card-tools" }, chip(v.variant.scope === "project" ? "info" : "neutral", null, v.variant.scope_said),
        v.scan ? h("span", { class: "muted small" }, " read " + localDateTime(v.scan.at)) : null));
    if (!v.scanned) {
      fill(box, head, emptyState("discipline_board", null, { icon: "layers" }));
      return;
    }
    st.redraw = () => fill(box, head, h("div", { class: "db-lanes" }, v.disciplines.map((d) => laneEl(pid, d, st))), beatsEl(v), needsEl(v, st), booksEl(v));
    st.redraw();
  }).catch((e) => { if (box.isConnected) fill(box, h("p", { class: "muted small" }, "The discipline boards could not be read: " + e.message)); });
  return box;
}

/* What the Board shows above the project's own work: the discipline boards and the external board kept in step. */
export function boardExtras(pid, reload) { return [disciplinePanel(pid), syncPanel(pid, reload)]; }
