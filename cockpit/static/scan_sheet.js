/* What a scan proposes, accepted or dismissed (FR-OBD1-AC-3, kernel/scan_proposals.py,
   cockpit/scan_proposals_routes.py).

   After Scan this project, and from the Board header's chip "N proposed by the scan", a sheet lists the latest scan's
   cards nobody accepted or dismissed yet, grouped by the file or session they came from. Each card has Accept and Not
   this (a reason is optional); a whole source can be "Not this source"; Accept all takes them all. Whether the
   project's own records show on the Board without acceptance is said (the platform default, or this project's own
   setting) and can be changed here. Dismissed cards stay off the Board on every later scan; Restore brings them back.
   Every decision is a signed POST; then the Board repaints. Classes only. */

import { h, chip, api, enc, say, signed, needPerson, button, plural } from "./core.js";
import { openDrawer, closeDrawer } from "./tracedrawer.js";

const SHOWN = 12;

async function decide(pid, body, done) {
  if (!needPerson()) return;
  try {
    const out = await api("POST", "/api/projects/" + enc(pid) + "/scan/proposals", Object.assign(body, signed()));
    closeDrawer();
    if (done) await done();
    say(out.said, "good");
  } catch (e) { say("Not decided: " + e.message, "warning"); }
}

async function restore(pid, sources, done, ids) {
  if (!needPerson()) return;
  try {
    const out = await api("POST", "/api/projects/" + enc(pid) + "/scan/proposals/restore", Object.assign({ sources, ids: ids || [] }, signed()));
    closeDrawer();
    if (done) await done();
    say(out.said, "good");
  } catch (e) { say("Not restored: " + e.message, "warning"); }
}

function reasonInput(id) {
  return h("input", { type: "text", class: "small", id, "aria-label": "Why not (optional)", placeholder: "why not (optional)", maxlength: "300" });
}

function cardRow(pid, c, done) {
  const why = reasonInput("ss-why-" + c.id);
  return h("li", { class: "ss-card", "data-card": c.id }, h("b", null, (c.code ? c.code + " " : "") + c.title),
    h("span", { class: "muted small" }, " · " + String(c.column || "").replace("_", " ") + (c.part ? " · " + c.part : "")), " ",
    button("Accept", { kind: "small", key: "ss-accept:" + c.id, control: "scan_proposals", onclick: () => decide(pid, { accept: [c.id] }, done) }),
    button("Not this", { kind: "small quiet", key: "ss-not:" + c.id, "data-control": "scan_proposals_dismiss",
      onclick: () => decide(pid, { dismiss: [c.id], reason: why.value }, done) }), why);
}

function groupEl(pid, g, done) {
  return h("li", { class: "ss-group", "data-source": g.source }, h("p", null, h("b", null, g.said || g.source), h("span", { class: "muted small" }, " " + g.source + " · " + plural(g.count, "card")), " ",
    button("Not this source", { kind: "small quiet", key: "ss-not-source:" + g.source, "data-control": "scan_proposals_source",
      onclick: () => decide(pid, { dismiss_source: [g.source], reason: "not this source" }, done) })),
  h("ul", { class: "plain ps-dl" }, g.cards.slice(0, SHOWN).map((c) => cardRow(pid, c, done))),
  g.count > SHOWN ? h("p", { class: "muted small" }, (g.count - SHOWN) + " more from this source: Accept all or Not this source decides them too.") : null);
}

function paint(pid, s, done) {
  const autoBtn = button(s.auto_own ? "Show only accepted cards" : "Show the project's own records without accepting", { kind: "small quiet", key: "ss-auto",
    "data-control": "scan_proposals_auto", onclick: () => decide(pid, { auto_own: !s.auto_own }, done) });
  const dismissed = (s.dismissed_sources || []).length ? h("div", { class: "ss-dismissed" }, h("p", { class: "small" }, "Dismissed sources: "),
    h("ul", { class: "plain ps-dl" }, s.dismissed_sources.map((k) => h("li", null, h("code", null, k), " ",
      button("Restore", { kind: "small quiet", key: "ss-restore:" + k, "data-control": "scan_proposals_restore", onclick: () => restore(pid, [k], done) }))))) : null;
  openDrawer({ title: "Proposed by the scan", icon: "search", sub: s.scan || "",
    state: { tone: s.proposed ? "info" : "good", icon: s.proposed ? "list" : "check-circle", text: plural(s.proposed || 0, "card") + " not decided" },
    what: s.said,
    body: h("div", { class: "ss-sheet", "data-id": "scan_sheet" },
      h("p", { class: "small" }, chip(s.auto_own ? "good" : "nm", "layers", "The project's own records " + (s.auto_own ? "show without accepting" : "show only when accepted")),
        " (" + s.auto_own_from + ") ", autoBtn),
      (s.groups || []).length ? h("ul", { class: "plain ss-groups" }, s.groups.map((g) => groupEl(pid, g, done))) : h("p", { class: "muted small" }, "Nothing waits: every card is accepted or dismissed."),
      (s.missing || []).length ? h("div", null, h("p", { class: "small" }, h("b", null, "Missing, proposed to add:")),
        h("ul", { class: "plain ps-dl" }, s.missing.map((m) => h("li", { class: "small" }, m.what + ": " + m.how)))) : null,
      dismissed,
      (s.dismissed_ids || []).length ? h("p", { class: "small" }, plural(s.dismissed_ids.length, "card") + " dismissed one by one ",
        button("Restore them", { kind: "small quiet", key: "ss-restore-cards", "data-control": "scan_proposals_restore",
          onclick: () => restore(pid, [], done, s.dismissed_ids) })) : null),
    actions: s.proposed ? [{ label: "Accept all", icon: "check", kind: "primary", key: "ss-accept-all", control: "scan_proposals",
      onclick: () => decide(pid, { accept: "all" }, done) }] : [] });
}

/* Open the sheet: read the proposals, then the drawer. ``done`` repaints whatever shows the Board; ``afterScan``
   opens it only when something waits for a decision. */
export function openScanSheet(pid, done, afterScan) {
  return api("GET", "/api/projects/" + enc(pid) + "/scan/proposals").then((s) => {
    if (afterScan && (!s.scanned || !s.proposed)) return;
    if (!s.scanned) { say(s.said, "info"); return; }
    paint(pid, s, done);
  }).catch((e) => say("The scan's proposals could not be read: " + e.message, "warning"));
}

/* The Board header's chip "N proposed by the scan", or null when nothing waits. */
export function proposalsChip(pid, b, done) {
  if (!b.scanned || !b.proposed) return null;
  const btn = h("button", { type: "button", class: "btn small quiet", "data-control": "scan_proposals", "data-key": "ob-proposed",
    "aria-label": plural(b.proposed, "card") + " proposed by the scan: open the sheet" }, chip("info", "list", b.proposed + " proposed by the scan"));
  btn.addEventListener("click", () => openScanSheet(pid, done));
  return btn;
}

