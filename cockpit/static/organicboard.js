/* The organic board (FR-STA1, FB-0020, FB-0023; kernel/organic_board.py): the project's own work as it organically
   happens, at the top of a project's Board, with Rihmasto's own tasks and checks kept as a separate lane below.

   Four columns (Backlog, In progress, Review, Done), each card in the column its own status word puts it in, with
   that word kept on the card. A long board scales: the work is grouped into swimlanes (by part, owner, epic or
   source; Group by), each lane collapsible with its counts per column; a cell shows six cards and "+N more"; Done
   folds to its count past ten; cards turn compact past thirty. Every card opens the drill drawer: where it came
   from (file and line, a session, a memory note), its own status and owner, the branches carrying its code, the
   scan that found it and the actions. The group, the folded lanes and the compact choice are kept per person and
   project on the server (boardprefs.js; this browser keeps a copy). More of the work as it happens (FR-OBD1): commits,
   hosted issues and pull requests, Rihma's proposals and live sessions (organicboard_more.js), a one-click move
   (boardmove.js), a part's Board (organicboard_part.js), the session hooks (boardhooks.js) and what the scan proposes
   (scan_sheet.js). Never scanned: it says so and offers Scan this project. Classes only. */

import { h, fill, icon, chip, api, enc, button, plural } from "./core.js";
import { pick, emptyState, localDateTime } from "./words.js";
import { openDrawer } from "./tracedrawer.js";
import { openAssistant, send as askRihma, takeThere } from "./assistant.js";
import { scanButton, confidenceChip, handoffsBlock, ask } from "./projectstatus.js";
import { loadPrefs, savePrefs as save, keptOnServer } from "./boardprefs.js";
import { SOURCE_MORE, MORE_WORDS, moreChips, moreStep, moreActions, unreadNote, applyButton } from "./organicboard_more.js";
import { moveButton, moveActions, unmoveButton } from "./boardmove.js";
import { partFilter, partFromHash, partQuery, partSaid } from "./organicboard_part.js";
import { hooksChip } from "./boardhooks.js";
import { proposalsChip } from "./scan_sheet.js";
import { talkBlock } from "./board_talk.js";
import { priorityChips, prChips, epicHead, factSummary, prSteps } from "./boardfacts.js";
import { sinceStrip, sinceBadge } from "./boardsince.js";
import { variantControl, boardExtras } from "./discipline_board.js";   // FR-STA2, FR-XBD1
import { governPanel } from "./govern.js";   // now vs should, audit or enforce here (FR-GVA1)

const COLS = ["backlog", "in_progress", "review", "done"];
const COL_TONE = { backlog: "neutral", in_progress: "accent", review: "warning", done: "good" };
const GROUP_WORDS = { part: "Part (folder)", owner: "Owner", epic: "Epic", priority: "Priority", source: "Where it came from", discipline: "Discipline", none: "No grouping" };
const LIM = {};     // the Board's scaling numbers, as the server serves them (kernel/organic_board.py LIMITS)
const SOURCE_ICON = Object.assign({ own: "list", own_source: "file-check", session_todo: "bot", agent_memory: "brain", external_board: "link" }, SOURCE_MORE);

function askAbout(c) {
  return { label: "Ask Rihma about it", icon: "sparkles", key: "ob-ask", control: "assistant",
    onclick: (e, d) => { d.close(); openAssistant(); askRihma("What is " + (c.code ? c.code + " " : "") + "\"" + c.title + "\" and what should happen next with it?"); } };
}

function cardDrawer(pid, b, c) {
  const src = c.source || {};
  const first = moreStep(pid, b, c);    // read live, a commit, a hosted item or Rihma's proposal: not "found by scan"
  const steps = [first || { icon: "search", text: "Found by scan " + (b.scan.id || "") + " on " + localDateTime(b.scan.at), at: b.scan.at, href: "#/p/" + enc(pid) + "/ledger", tone: "neutral" }];
  if (c.at) steps.unshift({ icon: SOURCE_ICON[src.kind] || "list", text: "Its source last changed", at: c.at, tone: c.confidence === "high" ? "good" : c.confidence === "low" ? "serious" : "warning" });
  (c.branches || []).forEach((br) => steps.push({ icon: "merge", text: "Branch " + br + " carries " + c.code, tone: "info" }));
  prSteps(c).forEach((s) => steps.push(s));
  openDrawer({ title: (c.code ? c.code + " · " : "") + c.title, sub: src.said + " · " + c.part, icon: SOURCE_ICON[src.kind] || "list",
    state: { tone: COL_TONE[c.column], icon: c.blocked ? "alert" : "dashed", text: b.columns.find((x) => x.id === c.column).label + (c.status ? " (its own word: " + c.status + ")" : "") },
    what: [c.owner ? "Owner: " + c.owner + "." : "No owner is said.", c.epic ? " Epic: " + c.epic + "." : "", factSummary(c), c.blocked ? " Blocked" + (c.blocked_reason ? ": " + c.blocked_reason : "") + "." : "",
      c.criteria ? " " + plural(c.criteria, pick("check of done", "acceptance criterion"), pick("checks of done", "acceptance criteria")) + "." : "", " Freshness: " + c.confidence + "."].join(""),
    source: src.path ? { path: src.path, line: src.line, label: "Where it is" } : null, steps, stepsTitle: "Where it comes from",
    record: c, recordId: c.id,
    actions: [askAbout(c), ...moreActions(pid, c, b.reload), ...moveActions(pid, c, b.reload), { label: "Group the board by " + (c.epic ? "its epic" : "its part"), icon: "layers", key: "ob-group",
      onclick: (e, d) => { d.close(); b.st.by = c.epic ? "epic" : "part"; save(pid, b.st); b.reload(); } }] });
}

function cardEl(pid, b, c, compact) {
  const facts = compact ? [] : [c.status ? chip("neutral", null, c.status) : null, ...priorityChips(c),
    c.owner ? chip("info", "user", c.owner) : null, c.epic ? chip("accent", "flag", c.epic) : null,
    (c.branches || []).length ? chip("neutral", "merge", plural(c.branches.length, "branch", "branches")) : null,
    ...prChips(c), sinceBadge(c, b.sinceBadges), ...moreChips(c)];
  return h("li", null, h("button", { type: "button", class: "ob-card col-" + c.column + (compact ? " compact" : "") + (c.blocked ? " blocked" : "") + (c.suggested ? " suggested" : ""),
    "data-card": c.id, "data-key": "ob-card:" + c.id, "data-control": "ob_card_open", "aria-label": (c.code ? c.code + " " : "") + c.title + ", " + c.column.replace("_", " ") + ", from " + (c.source || {}).said,
    onclick: () => cardDrawer(pid, b, c) },
  h("span", { class: "ob-card-h" }, h("span", { class: "ob-conf conf-" + c.confidence, "aria-hidden": "true" }), c.code ? h("span", { class: "mono" }, c.code) : null,
    c.blocked ? chip("critical", "alert", "blocked") : null, c.old ? chip("nm", "clock", "maybe old") : null, h("span", { class: "ob-src", "aria-hidden": "true" }, icon(SOURCE_ICON[(c.source || {}).kind] || "list"))),
  h("span", { class: "ob-card-t" }, c.title),
  facts.some(Boolean) ? h("span", { class: "chips" }, facts) : null),
  moveButton(pid, c, b.reload), unmoveButton(pid, c, b.reload), applyButton(pid, c, b.reload));   // one click (FR-OBD1)
}

function opened(st) { return Array.isArray(st.open) ? st.open : Object.keys(st.open || {}).filter((k) => st.open[k]); }   // a map kept earlier

function cellEl(pid, b, cards, col, st, lane, compact) {
  const key = lane + "|" + col;
  const shown = (st.more || {})[key] || LIM.cell;
  if (col === "done" && cards.length > LIM.fold_done_over && !opened(st).includes(key)) {
    return h("div", { class: "ob-cell col-done folded" }, button(plural(cards.length, "done card") + ": show", { kind: "small quiet", key: "ob-done:" + lane,
      onclick: () => { st.open = [...opened(st), key]; save(pid, st); b.redraw(); } }));
  }
  const list = cards.slice(0, shown);
  return h("div", { class: "ob-cell col-" + col, "data-col": col },
    list.length ? h("ul", { class: "plain ob-cards" }, list.map((c) => cardEl(pid, b, c, compact))) : h("p", { class: "ob-none" }, "none"),
    cards.length > shown ? button("+" + (cards.length - shown) + " more", { kind: "small quiet", key: "ob-more:" + key,
      onclick: () => { st.more = Object.assign({}, st.more, { [key]: Math.min(shown + LIM.more, LIM.max_cards) }); save(pid, st); b.redraw(); } }) : null);
}

function laneBar(g) {
  const total = g.total || 1;
  return h("span", { class: "ob-bar", role: "img", "aria-label": COLS.map((c) => g.counts[c] + " " + c.replace("_", " ")).join(", ") },
    COLS.filter((c) => g.counts[c]).map((c) => h("span", { class: "ob-seg col-" + c, style: { flexGrow: String(g.counts[c] / total) } })));
}

function lanes(pid, b, st) {
  const by = b.by;
  const open = b.cards;
  const compact = st.compact === undefined || st.compact === null ? open.length > LIM.compact_over : !!st.compact;
  const keyOf = (c) => (by === "part" ? c.part || "main" : by === "owner" ? c.owner || "no owner said" : by === "epic" ? c.epic || "no epic"
    : by === "priority" ? c.priority || "no priority said" : by === "source" ? (c.source || {}).said : by === "discipline" ? c.discipline || "not said" : "all");
  const head = h("div", { class: "ob-colhead", "aria-hidden": "true" }, h("span", null, ""), COLS.map((c) => h("span", { class: "ob-colname col-" + c },
    b.columns.find((x) => x.id === c).label, h("b", null, " " + (b.counts[c] || 0)))));
  const rows = b.groups.map((g) => {
    const folded = (st.folded || []).includes(g.key);
    const mine = open.filter((c) => keyOf(c) === g.key);
    const toggle = button(g.key, { icon: folded ? "chevron-right" : "chevron-down", kind: "small quiet ob-lane-t", key: "ob-lane:" + g.key, expanded: String(!folded),
      onclick: () => { const f = new Set(st.folded || []); if (f.has(g.key)) f.delete(g.key); else f.add(g.key); st.folded = [...f]; save(pid, st); b.redraw(); } });
    return h("section", { class: "ob-lane" + (folded ? " folded" : ""), "data-group": g.key, "aria-label": g.key + ": " + plural(g.total, "card") },
      h("header", { class: "ob-lane-h" }, toggle, epicHead(b, g), h("span", { class: "muted small" }, plural(g.total, "card") + ", " + (g.total - g.counts.done) + " open"), laneBar(g)),
      folded ? null : h("div", { class: "ob-row" }, COLS.map((c) => h("div", { class: "ob-colwrap" }, h("p", { class: "ob-colmini" }, b.columns.find((x) => x.id === c).label),
        cellEl(pid, b, mine.filter((x) => x.column === c), c, st, g.key, compact)))));
  });
  return h("div", { class: "ob-scroll" }, h("div", { class: "ob-grid" + (compact ? " is-compact" : "") }, head, rows));
}

function controls(pid, b, st, compactNow) {
  const sel = h("select", { "aria-label": "Group the board by", "data-control": "board_group", "data-key": "ob-group-by" },
    b.groups_by.map((g) => h("option", { value: g, selected: g === b.by || null }, GROUP_WORDS[g] || g)));
  sel.addEventListener("change", () => { st.by = sel.value; save(pid, st); b.reload(); });
  const compact = button(compactNow ? "Full cards" : "Compact cards", { icon: "rows-compact", kind: "small quiet", key: "ob-compact",
    onclick: () => { st.compact = !compactNow; save(pid, st); b.redraw(); } });
  return h("div", { class: "ob-controls" }, h("label", { class: "small" }, "Group by ", sel), partFilter(b, st, b.reload), compact,
    h("span", { class: "muted small ob-prefs", "data-control": "board_prefs", "data-key": "ob-prefs" },
      keptOnServer() ? "Kept for you on any browser" : "Kept in this browser only: choose your name to keep it everywhere"));
}

function summary(b) {
  const by = b.scan.by_source || {};
  const words = Object.assign({ own: "from its own lists", own_source: "from sources Rihmasto reads", session_todo: "agents' to-dos", agent_memory: "agents' next steps" }, MORE_WORDS);
  const more = {};
  b.cards.forEach((c) => { const k = (c.source || {}).kind; if (SOURCE_MORE[k]) more[k] = (more[k] || 0) + 1; });
  return h("p", { class: "ob-sum small" }, plural(b.cards.length, "card") + ": ",
    Object.entries(Object.assign({}, by, more)).map(([k, n]) => chip(k === "agent_session" ? "info" : "neutral", SOURCE_ICON[k] || "list", n + " " + (words[k] || k))),
    b.capped ? chip("warning", "alert", "showing " + LIM.max_cards + " of " + (b.total_at_least ? "at least " : "") + b.total_found + "; narrow by Group by") : null);
}

// A scan that read no folder: the next step is adding the folder, never another scan that reads nothing (SW-board-3).
function noFolder(b) { return !!b.no_folder || (b.empty || {}).next === "folder"; }

function addFolder(pid, b, key) {
  if (!noFolder(b)) return null;
  return button("Add its folder", { icon: "arrow-right", kind: "primary", key: key || "ob:add-folder",    // the Overview's parts
    onclick: () => takeThere({ route: "#/p/" + enc(pid) + "/overview", control: "parts" }) });
}

export function organicSection(pid, again) {
  const box = h("section", { class: "card ob-board", "data-id": "organic_board", "aria-labelledby": "ob-h" },
    h("p", { class: "muted small" }, "Reading the project's own work…"));
  const gov = governPanel(pid, "board");   // now vs should, audit or enforce for the board (FR-GVA1)
  const st = {};
  const fromHash = (location.hash.split("?")[1] || "").match(/(?:^|&)group=(\w+)/);
  const prefs = loadPrefs(pid).then((kept) => {      // the person's own choices, from the server (FR-OBD1-AC-4)
    Object.assign(st, kept || {});
    if (fromHash) st.by = fromHash[1];
    st.part = partFromHash();
  });
  const reload = () => prefs.then(() => api("GET", "/api/projects/" + enc(pid) + "/board/organic?by=" + enc(st.by || "") + (st.old ? "&old=1" : "") + partQuery(st))).then((b) => {
    if (!box.isConnected) return;
    Object.assign(LIM, b.limits || {});
    b.reload = reload;
    b.st = st;
    const head = h("header", { class: "card-head" }, h("span", { class: "card-ic" }, icon("layers")),
      h("h3", { class: "card-t", id: "ob-h" }, pick("The project's own work", "The project's own work (organic board)")),
      h("span", { class: "card-tools" }, confidenceChip((b.scan || {}).confidence, (b.scan || {}).at),
        b.scanned ? sinceStrip(pid, (badges) => { b.sinceBadges = badges; if (b.redraw) b.redraw(); }) : null,
        proposalsChip(pid, b, reload), hooksChip(pid), variantControl(pid, reload),
        // no folder of it here: a scan reads nothing, so the next step is its folder (SW-board-3)
        noFolder(b) ? addFolder(pid, b, "ob:add-folder-head") : scanButton(pid, () => { reload(); if (again) again(); }, { label: b.scanned ? "Scan again" : "Scan this project", kind: b.scanned ? "small" : "primary", key: "ob:scan" })));
    const oldNote = b.old ? h("p", { class: "note small ob-old" }, icon("clock"), " ",
      (b.old_shown ? plural(b.old, "card") + " that may be an old plan are shown, marked “maybe old”. "
        : plural(b.old, "card") + " may be an old plan and are left out: "
          + (b.old_why || []).map((r) => r.path + " (" + r.cards + "): " + r.why).join("; ") + ". "),
      button(b.old_shown ? "Hide them" : "Show them", { kind: "small quiet", key: "ob-old", onclick: () => { st.old = !b.old_shown; save(pid, st); reload(); } })) : null;
    if (!b.cards.length && (!b.scanned || b.empty)) {
      fill(box, head, oldNote, boardExtras(pid, reload), emptyState("organic_board", h("div", { class: "btns" }, noFolder(b) || b.scanned ? addFolder(pid, b) : scanButton(pid, () => { reload(); if (again) again(); }, { key: "ob:scan-empty" }),
        ask("Where does this project keep its open work, and how do I get it on the Board?", "Ask Rihma how", "ob:ask-empty")),
      { icon: "layers", what: b.empty.what, how: b.empty.how }), handoffsBlock(pid, b.handoffs, reload), talkBlock(pid, b.talk, reload));
      return;
    }
    const body = h("div", { class: "ob-body" });
    b.redraw = () => {
      const compactNow = st.compact === undefined || st.compact === null ? b.cards.length > LIM.compact_over : !!st.compact;
      fill(body, controls(pid, b, st, compactNow), partSaid(b), lanes(pid, b, st));
    };
    b.redraw();
    const ownNone = b.empty ? h("p", { class: "note small", "data-key": "ob-own-none" }, icon("layers"), " " + b.empty.what + " " + b.empty.how) : null;
    fill(box, head, summary(b), unreadNote(b), ownNone, oldNote, boardExtras(pid, reload), body, handoffsBlock(pid, b.handoffs, reload), talkBlock(pid, b.talk, reload),
      h("p", { class: "muted small" }, pick("Below: Rihmasto's own tasks and checks, kept apart from the project's own work.",
        "Below: Rihmasto's contract tasks, decisions and sessions (the development lanes), never mixed in.")));
  }).catch((e) => { if (box.isConnected) fill(box, h("p", { class: "muted small" }, "The project's own work could not be read: " + e.message)); });
  reload();
  return h("div", { style: { display: "contents" } }, box, gov);
}
