/* A project's status (FR-STA1, kernel/project_scan.py, kernel/status_area.py): the "Project status" card on the
   Overview, and the hand-off tracker the Board shares.

   One button, Scan this project, reads the main folder and every part where they are, the project's own work
   structures and its coding agents' to-dos, and feeds the Board. The card then shows, for every persona:
     - the status area's scorecard row (now against what it should have), each cell opening the drill drawer with
       its reason, its evidence and its fix;
     - where the work happens: one row per folder with its activity over 14 days, last change and what is not
       committed, each row opening the folder's details (its last commit, its own structures, a run's phases);
     - the project's own way of working (its work lists, a board kept outside git, owners, decisions, contracts,
       skills and hooks) and where it is delivered (the deploy targets its files declare), each with its file;
     - what is missing, each with how to get it and an Ask Rihma line;
     - every hand-off with its steps: copied, picked up, working, answered, done, or nothing back yet.
   Never scanned, the card says so and offers the scan. Classes only (projectstatus.css), no inline style. */

import { S, h, fill, icon, chip, api, enc, button, say, signed, needPerson, plural, card } from "./core.js";
import { pick, emptyState, localDateTime } from "./words.js";
import { sparkline } from "./charts.js";
import { openDrawer } from "./tracedrawer.js";
import { strip } from "./scorecard.js";
import { openAssistant, send as askRihma, takeThere } from "./assistant.js";
import { isArchived } from "./archived.js";
import { docsChip, docsRows } from "./deliverydocs.js";   // the delivery documents (FR-OBD1-AC-7)
import { openScanSheet } from "./scan_sheet.js";   // what the scan proposes (FR-OBD1-AC-3)
import { watch as watchProgress, progressUrl } from "./progress.js";   // live scan progress (FR-STA1-AC-23)
import { signalChips } from "./structuresignals.js";   // owners, decisions, contracts, agent workflow (AC-20, AC-21)
import { fixActions, unmeasuredRows } from "./missingfix.js";   // starters and File it as a change (AC-15)
import { readinessBlock, proposalsBlock } from "./readiness.js";   // readiness strip and Accept proposals (AC-24, AC-25)
import { extBoardChip } from "./external_board.js";

const CONF = { high: ["good", "Fresh: scanned today"], medium: ["warning", "Scanned this week"],
  low: ["serious", "Old: scanned over a week ago"], none: ["nm", "Never scanned"], nothing: ["nm", "Read nothing: no folder here"] };

export function ask(question, label, key) {
  return button(label || "Ask Rihma", { icon: "sparkles", kind: "small quiet", key, control: "assistant",
    onclick: () => { openAssistant(); askRihma(question); } });
}

export function confidenceChip(conf, at) {
  const c = CONF[conf] || CONF.none;
  return chip(c[0], conf === "none" ? "dashed" : "clock", c[1] + (at ? " · " + localDateTime(at) : ""), { "data-conf": conf || "none" });
}

/* Scan this project: signed, with a live progress strip while the folders are read, then the caller repaints. */
export function scanButton(pid, after, opts) {
  if (isArchived(pid)) return null;      // an archived project takes no scan: it would be refused (FR-SWO1)
  const o = opts || {};
  const slot = h("span", { class: "ps-scan-slot" });
  const b = button(o.label || "Scan this project", { icon: "search", kind: o.kind || "primary", key: o.key || "ps:scan",
    control: "project_scan", tip: "Reads the main folder and every part where they are, and the coding agents' to-dos; writes nothing into them",
    onclick: async () => {
      if (!needPerson()) return;
      b.disabled = true;
      const lbl = b.querySelector(".lbl");
      const was = lbl ? lbl.textContent : "";
      if (lbl) lbl.textContent = "Scanning…";
      const watcher = watchProgress({ url: progressUrl(pid, "scan"), fresh: true, compact: true,
        title: "Scanning " + (o.title || pid), attrs: { "data-control": "scan_progress" } });
      fill(slot, watcher.el);
      try {
        const req = api("POST", "/api/projects/" + enc(pid) + "/scan", signed());
        watcher.release();
        const out = await req;
        say(out.said, "good");
        if (after) after(out);
        openScanSheet(pid, after ? () => after(out) : null, true);   // the sheet of what it proposes, by source
      } catch (e) {
        say("Not scanned: " + e.message, "warning");
      } finally {
        watcher.stop();
        fill(slot);
        b.disabled = false;
        if (lbl) lbl.textContent = was;
      }
    } });
  return h("span", { class: "ps-scan-wrap" }, b, slot);
}

// -- the drawer for a scorecard cell -------------------------------------------------------------------------

function cellDrawer(pid, c, col, again) {
  const actions = [];
  if (c.fix === "status.scan") {
    actions.push({ label: "Scan this project now", icon: "search", kind: "primary", key: "ps-cell-scan", control: "project_scan",
      onclick: (e, d) => { d.close(); document.querySelector('[data-key="ps:scan"]') && document.querySelector('[data-key="ps:scan"]').click(); } });
  }
  if (c.evidence_href) actions.push({ label: "See the evidence", icon: "arrow-right", href: c.evidence_href, key: "ps-cell-ev" });
  actions.push({ label: "Ask Rihma why", icon: "sparkles", key: "ps-cell-ask", control: "assistant",
    onclick: (e, d) => { d.close(); openAssistant(); askRihma("Why is " + col.label.toLowerCase() + " " + (c.label || c.state) + " on this project, and how do I fix it?"); } });
  openDrawer({ title: col.label, sub: col.why, icon: "pulse", state: { tone: TONE[c.state] || "neutral", icon: "dashed", text: c.label || c.state },
    what: c.why, actions, record: c, recordId: col.key });
}
// "1 commit", "3 files changed": a folder's activity in words.
function activityWords(a) {
  const n = a.recent || 0;
  const git = a.unit === "commits";
  const unit = git ? (n === 1 ? pick("saved change", "commit") : pick("saved changes", "commits"))
    : (n === 1 ? "file changed" : "files changed");
  return n + " " + unit + " in 7 days";
}
const TONE = { failing: "critical", look: "warning", not_measured: "nm", gap: "gap", ok: "good", na: "neutral", unavailable: "neutral", suggested: "suggested" };

// -- where the work happens ----------------------------------------------------------------------------------

function phaseTone(p) {
  const d = String(p.decision || p.status || "").toLowerCase();
  if (d.includes("conditional")) return "warning";
  if (d.includes("fail")) return "critical";
  if (d.includes("pass") || d.includes("complete") || d.includes("done")) return "good";
  return "neutral";
}

function rootDrawer(pid, r, structure, cards) {
  const a = r.activity || {};
  const mine = (k) => (structure[k] || []).filter((x) => x.root === r.label);
  const cp = mine("checkpoints")[0];
  const steps = [];
  if (a.last) steps.push({ icon: a.kind === "git" ? "code" : "folder", text: a.kind === "git" ? pick("Last saved change ", "Last commit ") + (a.last.id || "") + ": " + (a.last.subject || "")
    : "Newest file: " + (a.last.path || ""), at: a.last_at, tone: "neutral" });
  (cp ? cp.phases : []).forEach((p) => steps.push({ icon: "diamond", text: "Phase " + p.id + (p.name ? " (" + p.name + ")" : "") + ": " + (p.decision || p.status || "not started"),
    tone: phaseTone(p) }));
  const found = [];
  (structure.sources || []).filter((s) => s.root === r.label).forEach((s) => found.push(h("li", null, h("code", null, s.path), " · " + (s.kind === "stories" ? plural(s.count, "story", "stories") : plural(s.count, "item")))));
  mine("boards").forEach((b) => found.push(h("li", null, "A board kept outside git (" + b.tracker + "): ", h("a", { href: b.url, target: "_blank", rel: "noopener" }, b.url), h("small", { class: "muted" }, " named in " + b.path + ":" + b.line))));
  return () => openDrawer({ title: r.label, sub: r.path, icon: a.kind === "git" ? "code" : "folder",
    state: a.here === false ? { tone: "nm", icon: "dashed", text: "not on this computer" } : { tone: a.recent ? "good" : "neutral", icon: "pulse", text: activityWords(a) },
    what: a.here === false ? a.why : (a.kind === "git" ? pick("A folder that keeps its history", "A git repository") : "A plain folder (its files' dates are read)") + (a.branch ? " on " + a.branch : "")
      + (a.uncommitted ? ", " + plural(a.uncommitted, "change") + " not saved yet" : "") + ". " + plural(cards, "card") + " on the Board come from it.",
    source: { path: r.path, label: "Where it is" }, steps, stepsTitle: cp ? "Its last change and the run's phases" : "Its last change",
    body: found.length ? h("section", { class: "td-sec" }, h("h3", { class: "td-sec-h" }, icon("layers"), h("span", null, "Its own work lists")), h("ul", { class: "plain" }, found)) : null,
    actions: [{ label: "Its cards on the Board", icon: "arrow-right", href: "#/p/" + enc(pid) + "/board?group=part", key: "ps-root-board" }],
    record: r, recordId: r.label });
}

function rootsBlock(pid, s, groups) {
  const byPart = {};
  (groups || []).forEach((g) => { byPart[g.key] = g.total; });
  const rows = (s.roots || []).map((r) => {
    const a = r.activity || {};
    const spark = a.daily ? sparkline(a.daily, { min: 0 }) : null;
    return h("li", null, h("button", { type: "button", class: "ps-root" + (a.here === false ? " away" : ""), "data-key": "ps-root:" + r.label,
      "aria-label": r.label + ": " + (a.here === false ? a.why : activityWords(a)), onclick: rootDrawer(pid, r, s.structure || {}, byPart[r.label] || 0) },
      h("span", { class: "ps-root-t" }, icon(a.kind === "git" ? "code" : "folder"), h("b", null, r.label), r.role === "main" ? chip("accent", null, "main") : null),
      h("span", { class: "ps-root-spark" }, spark || h("span", { class: "muted small" }, a.here === false ? "not here" : "no activity")),
      h("span", { class: "ps-root-m small" }, a.here === false ? a.why : activityWords(a)
        + (a.last_at ? " · last " + localDateTime(a.last_at) : "")),
      h("span", { class: "chips" }, a.uncommitted ? chip("warning", "edit", a.uncommitted + pick(" not saved yet", " uncommitted")) : null,
        chip("neutral", "layers", plural(byPart[r.label] || 0, "card")))));
  });
  return h("div", { class: "ps-sec" }, h("h4", { class: "ps-h" }, pick("Where the work happens", "Activity per folder (14 days)")),
    h("ul", { class: "plain ps-roots" }, rows));
}

// -- its own way of working, and where it is delivered ------------------------------------------------------

function structureBlock(pid, s, prsSummary) {
  const st = s.structure || {};
  const items = [];
  const open = (title, what, rows, rec) => () => openDrawer({ title, icon: "layers", what, record: rec,
    body: h("ul", { class: "plain ps-dl" }, rows), actions: [{ label: "Ask Rihma about it", icon: "sparkles", key: "ps-st-ask", control: "assistant",
      onclick: (e, d) => { d.close(); openAssistant(); askRihma("What does " + title.toLowerCase() + " say about this project?"); } }] });
  const add = (key, label, n, what, rows, rec, control) => items.push(h("li", null, h("button", { type: "button", class: "ps-st",
    "data-key": "ps-st:" + key, "data-control": control || null,
    onclick: open(label, what, rows, rec) }, chip(n ? "good" : "nm", n ? "check-circle" : "dashed", label + (n ? ": " + n : ": none")))));
  add("items", pick("Its own work lists", "Work lists"), st.items || 0, "Task lists and backlogs kept in the project's files.",
    (st.sources || []).map((x) => h("li", null, h("code", null, x.root + ": " + x.path), " · " + x.count)), st.sources);
  add("epics", "Epics", (st.epics || []).length, "Epics with their stage and owner.",
    (st.epics || []).map((e) => h("li", null, h("b", null, e.id), " " + e.title + (e.stage ? " · " + e.stage : "") + (e.owner ? " · " + e.owner : ""), h("small", { class: "muted" }, " " + e.path + (e.line ? ":" + e.line : "")))), st.epics);
  items.push(extBoardChip(pid, st.boards));   // its data model, what was read and Import its export (FR-STA1-AC-18)
  signalChips(st, add, prsSummary);
  items.push(docsChip(pid, s));
  return h("div", { class: "ps-sec" }, h("h4", { class: "ps-h" }, pick("Its own way of working", "Work structures found")), h("ul", { class: "plain chips ps-sts" }, items));
}

function deployBlock(pid, s) {
  const rows = (s.deploy || []).map((d, i) => h("li", null, h("button", { type: "button", class: "ps-dep", "data-key": "ps-dep:" + i,
    onclick: () => openDrawer({ title: d.label, sub: "declared in " + d.folder, icon: "globe", state: { tone: "info", icon: "info", text: "declared, not probed by Rihmasto" },
      what: "The project's own files declare this deploy target. Rihmasto reads it; it does not check it is up.",
      source: { path: (d.paths || [])[0], label: "Where it is declared" }, record: d, recordId: d.kind,
      actions: [{ label: "Destinations", icon: "arrow-right", href: "#/p/" + enc(pid) + "/destinations", key: "ps-dep-go" }] }) },
  icon("globe"), h("b", null, d.label), h("span", { class: "muted small" }, " · " + d.folder + " · " + (d.paths || []).slice(0, 2).join(", ")))));
  return h("div", { class: "ps-sec" }, h("h4", { class: "ps-h" }, pick("Where it is delivered", "Deploy targets declared")),
    rows.length ? h("ul", { class: "plain ps-deps" }, rows) : h("p", { class: "muted small" }, "No deploy target is declared in its files."), docsRows(s));
}

function missingBlock(pid, s, d) {
  const gaps = (d && d.gaps && d.gaps.gaps) || s.missing || [];
  const unm = (d && d.gaps && d.gaps.unmeasured) || [];
  if (!gaps.length) {
    return h("div", { class: "ps-sec" }, h("p", { class: "small ps-ok" }, chip("good", "check-circle", "Nothing a project like this should have is missing")), unmeasuredRows(unm));
  }
  return h("div", { class: "ps-sec" }, h("h4", { class: "ps-h" }, pick("What is missing", "Missing structure")),
    h("ul", { class: "plain ps-miss" }, gaps.map((x) => h("li", { "data-key": "ps-miss:" + x.key }, icon("plus"), " ", h("b", null, x.what),
      h("span", { class: "small" }, ": " + x.how + " "), fixActions(pid, x),
      ask("How do I add " + x.what.replace(/^no /, "") + " to this project, and does Rihmasto need it?", "Ask Rihma", "ps-miss-ask:" + x.key)))),
    unmeasuredRows(unm));
}

// -- the hand-off tracker (FB-0024), shared with the Board ----------------------------------------------------

const STEPS = [["copied", "Copied"], ["picked_up", "Picked up"], ["working", "Working"], ["answered", "Answered"], ["done", "Done"]];

export function handoffTracker(pid, hd, again) {
  const reached = {};
  (hd.steps || []).forEach((s) => { reached[s.id] = s; });
  const list = h("ol", { class: "ho-steps", "aria-label": "Where the hand-off stands" }, STEPS.map(([id, label]) => {
    const s = reached[id];
    // the first step is said as the hand-off was given: Copied, Downloaded, Launched live (FB-0024)
    const word = (s && s.word) || (id === "copied" && hd.via_word) || label;
    const cls = "ho-step" + (s ? (s.inferred ? " ho-inferred" : " ho-on") : "") + (hd.current === id ? " is-current" : "") + (hd.current === id && hd.stale ? " ho-stale" : "");
    return h("li", { class: cls, "aria-current": hd.current === id ? "step" : null, tip: s ? s.evidence : null },
      h("span", { class: "ho-dot", "aria-hidden": "true" }), h("span", { class: "ho-w" }, word + (s && s.inferred ? " (inferred)" : "")),
      h("small", { class: "muted" }, s && s.at ? localDateTime(s.at) : "—"));
  }));
  const acts = (hd.next || []).map((a) => {
    if (a.op === "link_handoff") {
      const reply = (reached.answered || {}).ref;
      return button(a.label, { icon: "link", kind: "small primary", key: "ho-link:" + hd.handoff, "data-control": "handoff_link", onclick: async () => {
        if (!needPerson()) return;
        try {
          await api("POST", "/api/projects/" + enc(pid) + "/handoffs/link", Object.assign({ handoff: hd.handoff, message: reply }, signed()));
          say("Linked: " + reply + " answered " + (hd.task || "the hand-off") + ".", "good");
          if (again) again();
        } catch (e) { say("Not linked: " + e.message, "warning"); }
      } });
    }
    return h("a", { class: "btn small", href: a.href, "data-key": "ho-" + a.id + ":" + hd.handoff }, h("span", { class: "lbl" }, a.label));
  });
  return h("li", { class: "ho-row" + (hd.stale ? " stale" : ""), "data-handoff": hd.handoff },
    h("p", { class: "ho-said" }, icon(hd.stale ? "alert" : "send"), " ", h("span", null, hd.said), hd.copies > 1 ? chip("neutral", null, hd.copies + " copies, merged") : null),
    list, acts.length ? h("div", { class: "btns" }, acts) : null);
}

export function handoffsBlock(pid, rows, again) {
  if (!rows || !rows.length) return null;
  return h("div", { class: "ps-sec", "data-id": "handoffs" }, h("h4", { class: "ps-h" }, pick("Work handed to coding agents", "Hand-offs")),
    h("ul", { class: "plain ho-list" }, rows.slice(0, 6).map((x) => handoffTracker(pid, x, again))));
}

// -- the card ------------------------------------------------------------------------------------------------

// Never scanned and no folder of it on this computer (SW-board-3): the payload says so; the Scanned cell's
// "no folder" with no fix is only the fallback for a server that does not send the flag.
function noFolderHere(d) {
  if (typeof d.no_folder === "boolean") return d.no_folder;
  const row = ((d.scorecard || {}).rows || [])[0];
  const cell = row && row.cells && row.cells.scan;
  return !!(cell && cell.label === "no folder" && !cell.fix);
}

function addFolderHere(pid) {
  return button("Add its folder", { icon: "arrow-right", kind: "primary", key: "ps:add-folder",
    onclick: () => takeThere({ route: "#/p/" + enc(pid) + "/overview", control: "parts" }) });
}

function neverScanned(pid, again, d) {
  if (noFolderHere(d || {})) {
    return emptyState("project_status", h("div", { class: "btns" }, addFolderHere(pid),
      ask("Where does this project live, and how do I add its folder?", "Ask Rihma how", "ps:ask-folder")),
    { icon: "search", what: "No folder of this project is on this computer, so there is nothing to scan yet.",
      how: "Add the folder the project lives in (Overview, What this project is made of), then scan it." });
  }
  return emptyState("project_status", h("div", { class: "btns" }, scanButton(pid, again),
    ask("What does Scan this project read, and what does it change?", "Ask Rihma what it does", "ps:ask-scan")),
  { icon: "search", what: "Not scanned yet: this project's parts, task lists, owners and the agents' to-dos are not on the Board.",
    how: "Scan this project reads the main folder and every part where they are (nothing is written there), and feeds the Board." });
}

function paint(box, pid, again) {
  return api("GET", "/api/projects/" + enc(pid) + "/status").then((d) => {
    if (!box.isConnected) return;
    if (!d.applies) { fill(box); box.hidden = true; return; }
    box.hidden = false;
    const s = d.scan || {};
    const tools = [confidenceChip(s.confidence, s.at), s.scanned ? scanButton(pid, again, { label: "Scan again", kind: "small" }) : null];
    const body = s.scanned ? [
      h("p", { class: "ps-said" }, s.said),
      d.scorecard ? strip(d.scorecard, { control: null, title: "Project status now against what it should be",
        onCell: (c, r, col) => cellDrawer(pid, c, col, again) }) : null,
      proposalsBlock(pid, d.proposals, again),
      readinessBlock(pid, d.readiness),
      rootsBlock(pid, s, d.groups), structureBlock(pid, s, d.prs), deployBlock(pid, s), missingBlock(pid, s, d),
      handoffsBlock(pid, d.handoffs, again),
      h("div", { class: "btns" }, h("a", { class: "btn small", href: "#/p/" + enc(pid) + "/board", "data-key": "ps:board" }, icon("layers"), h("span", { class: "lbl" }, "Open the Board")),
        ask("What is the status of this project, and what should I do first?", "Ask Rihma", "ps:ask-status")),
    ] : [neverScanned(pid, again, d), proposalsBlock(pid, d.proposals, again), readinessBlock(pid, d.readiness),
      handoffsBlock(pid, d.handoffs, again)];
    fill(box, card({ title: "Project status", icon: "pulse", id: "ps", dataId: "project_status", cls: "ps-card", tools }, body));
  }).catch((e) => { if (box.isConnected) fill(box, h("p", { class: "muted small" }, "The project status could not be read: " + e.message)); });
}

export function statusCard(p) {
  const pid = p.meta.id;
  const box = h("div", { class: "ps-holder", "data-control": "project_scan" }, h("p", { class: "muted small" }, "Reading the project status…"));
  const again = () => paint(box, pid, again);
  paint(box, pid, again);
  return box;
}
