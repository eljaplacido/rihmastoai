/* One linked work hierarchy on the Board's Epics (FR-S2-AC-4..6, kernel/epics_own.py, kernel/epics_accept.py):
   - the project's own epics (read from its own files by the scan) beside the canon's, each with where it is (file and
     line), its items resolved to requirements, tasks and commits, and the canon epic it is linked to; a business
     owner or product owner links it to an epic, or brings it in as one, signed (Link);
   - a canon epic's criteria counted (verified, claimed, failing, not measured), and Accept for a product owner or
     business owner: refused while a criterion fails or is not measured unless they say why (accepted with gaps);
     an accepted epic says who accepted it and offers Reopen;
   - the epic_links convention's level (Off, Advise, Enforce) and where it comes from, with what it finds open.
   Ask Rihma does the same by rule ("accept E-1", "link the own epic X to E-1", "enforce epic links"). */

import { S, h, chip, api, enc, button, say, act, needPerson, signed, openModal, closeModal, mayAct, plural } from "./core.js";
import { datum, emptyState } from "./words.js";

const STATE_TONE = { verified: "good", held_out: "good", claimed: "info", failing: "critical", not_measured: "nm" };
const STATE_WORD = { verified: "verified", held_out: "held out", claimed: "claimed", failing: "failing", not_measured: "not measured" };
const LEVEL_TONE = { off: "neutral", advise: "info", enforce: "warning" };
const SCOPE_WORD = { project: "this project", platform: "all projects", default: "Rihmasto's default" };
const ACCEPTERS = ["product_owner", "business_owner"];

const base = (pid) => "/api/projects/" + enc(pid) + "/epics";
const where = (e) => (e.file ? e.file + (e.line ? ":" + e.line : "") : "named by its items");

/* The criteria of a canon epic, counted: never a zero for what nobody measured. */
export function criteriaChips(e) {
  const c = e.criteria;
  if (!c) return null;
  if (!c.measured) return h("span", { class: "chips ep-crit", "data-key": "ep-crit:" + e.id }, chip("nm", "dashed", "Criteria: not measured"));
  return h("span", { class: "chips ep-crit", "data-key": "ep-crit:" + e.id },
    Object.keys(STATE_WORD).filter((k) => c.counts[k]).map((k) => chip(STATE_TONE[k], null, c.counts[k] + " " + STATE_WORD[k])));
}

function acceptForm(pid, e, again) {
  const c = e.criteria || { counts: {}, gaps: [], measured: false };
  const gaps = !c.measured || (c.gaps || []).length > 0;
  const reason = h("input", { id: "ep-accept-reason", "data-key": "ep-accept-reason", autocomplete: "off", maxlength: "500" });
  const ok = button(gaps ? "Accept with gaps" : "Accept", { icon: "check", kind: "primary human", key: "ep-accept-save", "data-control": "epic_accept" });
  const box = h("div", { class: "ep-form" },
    h("p", null, "Accept ", h("b", null, e.id), " ", datum(e.title), "? Its criteria: ", criteriaChips(e) || "none yet", "."),
    gaps ? h("p", { class: "small" }, chip("warning", "alert", "Gaps"), " " + (c.measured ? (c.gaps || []).join(", ") + " failing or not measured." : "Nothing under it is measured yet.")
      + " Say why you accept it anyway: it is recorded with your name.") : null,
    h("div", { class: "field" }, h("label", { for: "ep-accept-reason" }, gaps ? "Why accept it with gaps (required)" : "A note (optional)"), reason),
    h("div", { class: "btns" }, ok));
  ok.addEventListener("click", () => act(box, async () => {
    if (!needPerson()) return;
    const out = await api("POST", base(pid) + "/" + enc(e.id) + "/accept", Object.assign({ reason: reason.value.trim() }, signed()));
    closeModal();
    say("Accepted " + e.id + (out.with_gaps ? " with gaps" : "") + ", signed by " + S.person.trim() + ".", "good");
    again();
  }));
  openModal("Accept " + e.id, box, { icon: "check-circle" });
}

/* A canon epic's acceptance: who accepted it, or Accept for its owners. */
export function acceptBits(pid, e, again) {
  if (e.state === "accepted") {
    const a = e.accepted || {};
    const by = (a.by || {}).person || "someone";
    const reopen = mayAct(ACCEPTERS) ? button("Reopen", { icon: "undo", kind: "small quiet", key: "ep-reopen:" + e.id, "data-control": "epic_reopen",
      onclick: (ev) => act(ev.currentTarget.parentNode, async () => {
        if (!needPerson()) return;
        await api("POST", base(pid) + "/" + enc(e.id) + "/reopen", signed());
        say("Reopened " + e.id + ".", "good");
        again();
      }) }) : null;
    return h("p", { class: "small ep-accepted", "data-key": "ep-accepted:" + e.id }, chip(a.with_gaps ? "warning" : "good", "check-circle",
      "Accepted" + (a.with_gaps ? " with gaps" : "")), " by " + by + (a.reason ? ": " : ""), a.reason ? datum(a.reason) : null, " ", reopen);
  }
  if (!mayAct(ACCEPTERS)) return null;
  return button("Accept", { icon: "check-circle", kind: "small", key: "ep-accept:" + e.id, "data-control": "epic_accept",
    onclick: () => acceptForm(pid, e, again) });
}

function linkForm(pid, e, tree, again) {
  const canon = tree.epics.filter((x) => x.source !== "own");
  const pickEl = h("select", { id: "ep-own-target", "data-key": "ep-own-target" },
    h("option", { value: "" }, "Bring it in as a new epic"),
    canon.map((x) => h("option", { value: x.id, selected: x.id === e.linked_to || null }, x.id + " " + x.title)));
  const save = button("Link", { icon: "check", kind: "primary human", key: "ep-own-save", "data-control": "epic_own_link" });
  const box = h("div", { class: "ep-form" },
    h("p", null, "The project's own epic ", h("b", { "data-ud": "" }, e.code), " (", h("code", { "data-ud": "" }, where(e)), ") holds " + plural(e.counts.items, "item") + "."),
    h("div", { class: "field" }, h("label", { for: "ep-own-target" }, "Link it to"), pickEl),
    h("p", { class: "small muted" }, "Nothing is written to the project's own files; the link is kept in Rihmasto's records, signed."),
    h("div", { class: "btns" }, save));
  save.addEventListener("click", () => act(box, async () => {
    if (!needPerson()) return;
    const out = await api("POST", base(pid) + "/own/" + enc(e.code) + "/link", Object.assign({ epic: pickEl.value || null }, signed()));
    closeModal();
    say((out.brought_in ? "Brought in " + e.code + " as " : "Linked " + e.code + " to ") + out.epic.id + ".", "good");
    again();
  }));
  openModal("Link the own epic " + e.code, box, { icon: "flag" });
}

function itemRow(it) {
  const tasks = (it.tasks || []).map((t) => (t.lane ? t.id + " " + t.lane.replace("_", " ") : t.id));
  return h("li", { class: "ep-own-item", "data-item": it.id },
    it.code ? h("b", { class: "mono", "data-ud": "" }, it.code) : null, " ", datum(it.title), " ",
    it.column ? chip(it.column === "done" ? "good" : "neutral", "dashed", it.status || it.column.replace("_", " ")) : null,
    (it.requirements || []).length ? chip("info", "file-check", it.requirements.join(", ")) : null,
    tasks.length ? chip("accent", "pipeline", tasks.join(", ")) : null,
    it.commits_total ? chip("neutral", "code", plural(it.commits_total, "commit")) : null);
}

/* One of the project's own epics: where it is, its items, the epic it is linked to, and Link. */
export function ownEpicEl(pid, e, tree, again) {
  const link = mayAct(tree.deciders) ? button(e.linked_to ? "Link elsewhere" : "Link", { icon: "edit", kind: "small", key: "ep-own-link:" + e.code,
    "data-control": "epic_own_link", onclick: () => linkForm(pid, e, tree, again) }) : null;
  return h("article", { class: "ep-epic ep-own", "data-epic": e.id, "data-own": e.code },
    h("div", { class: "ep-head" }, h("span", { class: "mono", "data-ud": "" }, e.code), " ", h("b", null, datum(e.title)), " ",
      chip("neutral", "list", "The project's own"), " ",
      e.linked_to ? chip("good", "flag", "Linked to " + e.linked_to) : chip("warning", "alert", "Linked to no epic")),
    h("p", { class: "small muted" }, "Where it is: ", h("code", { "data-ud": "" }, where(e)),
      " · " + plural(e.counts.items, "item") + ", " + e.counts.done + " done" + (e.owner ? " · Owner: " + e.owner : "")),
    (e.items || []).length ? h("ul", { class: "plain ep-reqs" }, e.items.slice(0, 30).map(itemRow))
      : h("p", { class: "muted small" }, "No item of its own names it yet."),
    link);
}

/* The epic_links convention: its level here, where it comes from, and what it finds open. */
export function linksBadge(pid, tree) {
  const l = tree.epic_links;
  if (!l) return null;
  return h("p", { class: "small ep-links", "data-key": "ep-links-level", "data-control": "structure_policy" },
    chip(LEVEL_TONE[l.level] || "neutral", "layers", "Work belongs to an epic: " + l.level.charAt(0).toUpperCase() + l.level.slice(1)),
    " " + SCOPE_WORD[l.scope] + " · " + plural(l.found, "item") + " open · ",
    h("a", { href: "#/p/" + enc(pid) + "/align", "data-key": "ep-links-set" }, "Change it in Rihmasto's structure"));
}

/* The own epics' part of the card: their nodes, or why there are none. */
export function ownSection(pid, tree, again) {
  const mine = tree.epics.filter((e) => e.source === "own");
  const own = tree.own || {};
  if (mine.length) return h("div", { class: "ep-own-list", "data-key": "ep-own-list" }, h("h4", { class: "dv-sub" }, "The project's own epics"),
    mine.map((e) => ownEpicEl(pid, e, tree, again)));
  if (own.scanned === false) return emptyState("epics_own", null, { icon: "list" });
  return null;
}
