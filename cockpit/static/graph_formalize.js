/* What a person does with a cluster or a gap on the Knowledge graph (FR-GRV2): the cluster's panel, Formalize, the
   fixes for what is missing, and a node's depth (its links, what it rests on, what rests on it, its trail).

     clusterPanel(st, c, ui)   the aside for one cluster: why its records are together, its coverage, its members,
                               Show on the map, Formalize (name it as a group, propose it as requirements, make an
                               epic of its requirements and its own rules), its fix, Ask Rihma, and (FR-GRV3) Expand or Collapse it on
                               the map, Expand all, Collapse all. ui: {focusCluster(cid), select(id), reload(change),
                               bubbles: {collapsed(cid), expand(cid), collapse(cid), all(open)}}
     confirmFix(st, ids, pids, title)   the fix Rihma proposes, shown before it runs (what it does, where, what it
                               writes), applied with one signed confirmation (POST /api/fixes/apply)
     nodeDepth(st, n, ui)      a node's whole neighbourhood from GET /api/projects/<pid>/graph/node, filled in when read,
                               with the clusters it is in for each grouping (FR-GRV3): a chip opens that grouping and
                               the cluster's panel (ui.openCluster(mode, cid)); ui.unpin when the node is pinned

   Every write is signed by the person and persona of the cockpit, and the kernel checks it again (an epic is a
   business owner's or product owner's). Classes only (the CSP). */

import { S, h, fill, icon, chip, api, say, button, enc, openModal, closeModal, needPerson, signed, fmtAt, AuthError } from "./core.js";
import { meter } from "./charts.js";

const DECIDERS = ["business_owner", "product_owner"];

function pidOf(st, id) { return st.pid || String(id).split("/")[0]; }
function local(st, id) { return st.pid ? id : String(id).split("/").slice(1).join("/"); }

async function ask(text) {
  const { openAssistant, send } = await import("./assistant.js");
  openAssistant();
  send(text);
}

// -- fixes: shown first, applied once ---------------------------------------------------------------------

export async function confirmFix(st, ids, pids, title) {
  const projects = pids || (st.pid ? [st.pid] : null);
  let rows = [];
  try {
    const out = await api("GET", "/api/fixes" + (projects && projects.length === 1 ? "?project=" + enc(projects[0]) : ""));
    rows = (out.fixes || []).filter((f) => ids.includes(f.id));
  } catch (e) { if (e instanceof AuthError) throw e; }
  if (!rows.length) { say("That fix is not needed any more: the graph is read again.", "good"); st.reload(); return; }
  const fix = rows[0];
  const where = (projects || fix.projects).filter((p) => fix.projects.includes(p));
  const go = button("Confirm", { kind: "primary", icon: "check", "data-control": "graph_fix", onclick: async () => {
    if (!needPerson()) return;
    go.disabled = true;
    try {
      const out = await api("POST", "/api/fixes/apply", Object.assign({ fixes: [fix.id], projects: where }, signed()));
      closeModal();
      say(fix.title + ": " + out.said, out.refused && out.refused.length ? "warning" : "good");
      st.reload();
    } catch (e) { go.disabled = false; if (!(e instanceof AuthError)) say("Not done: " + e.message, "warning"); }
  } });
  openModal(title || fix.title, h("div", { class: "gf-confirm" },
    h("p", null, (fix.evidence || {}).said || fix.impact),
    h("dl", { class: "kv" }, h("div", null, h("dt", null, "What Rihma does"), h("dd", null, fix.title + " (" + fix.op.replace(/_/g, " ") + ")")),
      h("div", null, h("dt", null, "Where"), h("dd", null, where.join(", "))),
      h("div", null, h("dt", null, "What it writes"), h("dd", { class: "mono" }, where.map((p) => ((fix.writes || {})[p] || []).join(", ")).filter(Boolean).join("; ") || "nothing outside these projects"))),
    h("p", { class: "small muted" }, "Signed by you as " + (S.persona || "your role").replace(/_/g, " ") + "; each project is recorded on its own."),
    h("div", { class: "btns" }, go, button("Cancel", { kind: "small", onclick: () => closeModal() }))), { icon: "sparkles" });
}

// -- formalize ---------------------------------------------------------------------------------------------

function members(st, c) { return (c.members || []).filter((m) => !/(^|\/)gap:/.test(m)); }

function oneProject(st, c) {
  const pids = [...new Set(members(st, c).map((m) => pidOf(st, m)))];
  return pids.length === 1 ? pids[0] : null;
}

export function nameGroup(st, c) {
  const pid = oneProject(st, c);
  const name = h("input", { type: "text", maxlength: "80", value: c.label.slice(0, 80), "aria-label": "Name of the group" });
  const about = h("textarea", { rows: "2", maxlength: "400", "aria-label": "What the group is", placeholder: "What these records have in common (optional)" });
  const go = button("Name the group", { kind: "primary", icon: "check", "data-control": "graph_formalize", onclick: async () => {
    if (!needPerson() || !name.value.trim()) { name.focus(); return; }
    go.disabled = true;
    try {
      const out = await api("POST", "/api/projects/" + enc(pid) + "/graph/groups", Object.assign({ name: name.value.trim(),
        description: about.value.trim(), members: members(st, c).map((m) => local(st, m)).slice(0, 500) }, signed()));
      closeModal();
      say("Named “" + out.group.name + "” (" + out.group.id + ", " + out.group.members.length + " records). Group by: Named group shows it.", "good");
      st.reload({ cluster: "group" });
    } catch (e) { go.disabled = false; if (!(e instanceof AuthError)) say("Not named: " + e.message, "warning"); }
  } });
  openModal("Name this group", h("div", { class: "gf-form" }, h("label", null, h("span", null, "Name"), name), h("label", null, h("span", null, "About"), about),
    h("p", { class: "small muted" }, members(st, c).length + " records in " + pid + ". A group is your reading of the records: it decides nothing. Kept in the project's history, signed by you."),
    h("div", { class: "btns" }, go)), { icon: "layers" });
}

export function drafted(c, list) {
  const rules = list.filter((m) => /(^|\/)rule:/.test(m)).map((m) => m.split("rule:")[1]);
  const rids = [...new Set(list.map((m) => (m.match(/(?:^|\/)(R-\d+)@v\d+$/) || [])[1]).filter(Boolean))];
  const held = rules.length ? rules.length + " of the project's own rules (" + rules.slice(0, 8).join(", ") + (rules.length > 8 ? "..." : "") + ")"
    : list.length + " records" + (rids.length ? " (" + rids.slice(0, 8).join(", ") + ")" : "");
  return ("Capture '" + c.label + "' as requirements: the cluster holds " + held + ". Decide which become requirements, and the tests that show each works.").slice(0, 2000);
}

export function propose(st, c) {
  const pid = oneProject(st, c);
  const text = h("textarea", { rows: "5", maxlength: "2000", "aria-label": "The change to file" });
  text.value = drafted(c, members(st, c));
  const go = button("File the change", { kind: "primary", icon: "check", "data-control": "graph_propose", onclick: async () => {
    if (!needPerson()) return;
    go.disabled = true;
    try {
      const out = await api("POST", "/api/projects/" + enc(pid) + "/changes", Object.assign({ text: text.value.trim() }, signed()));
      closeModal();
      say("Filed as " + out.card.id + " for the deciders: the Inbox has it.", "good");
    } catch (e) { go.disabled = false; if (!(e instanceof AuthError)) say("Not filed: " + e.message, "warning"); }
  } });
  openModal("Propose these as requirements", h("div", { class: "gf-form" }, text,
    h("p", { class: "small muted" }, "One change for the whole cluster, never one per record. It goes to " + pid + "'s Inbox for a business owner or product owner."),
    h("div", { class: "btns" }, go)), { icon: "sparkles" });
}

// The records an epic can hold: the spec's requirements (R-n) and the project's own rules by ref (FR-S2-AC-7).
export function epicHolds(list) {
  const rids = [...new Set(list.map((m) => (m.match(/(?:^|\/)(R-\d+)@v\d+$/) || [])[1]).filter(Boolean))];
  const rules = [...new Set(list.filter((m) => /(^|\/)rule:/.test(m)).map((m) => m.split("rule:")[1]))];
  return { rids, rules };
}

function heldWords(rids, rules) {
  return [rids.length ? rids.slice(0, 8).join(", ") + (rids.length > 8 ? "..." : "") : null,
    rules.length ? rules.length + " of the project's own rules: " + rules.slice(0, 8).join(", ") + (rules.length > 8 ? "..." : "") : null]
    .filter(Boolean).join(" and ");
}

export function epic(st, c) {
  const pid = oneProject(st, c);
  const { rids, rules } = epicHolds(members(st, c));
  if (!DECIDERS.includes(S.persona)) {
    say("Only a business owner or product owner can make an epic; you can propose it as a change.", "warning");
    propose(st, c);
    return;
  }
  const title = h("input", { type: "text", maxlength: "200", value: c.label, "aria-label": "Title of the epic" });
  const go = button("Create the epic", { kind: "primary", icon: "check", "data-control": "epic_new", onclick: async () => {
    if (!needPerson()) return;
    go.disabled = true;
    try {
      const out = await api("POST", "/api/projects/" + enc(pid) + "/epics", Object.assign({ title: title.value.trim(), requirements: rids, native_refs: rules }, signed()));
      closeModal();
      say("Epic " + (out.epic || out).id + " holds " + heldWords(rids, rules) + "; the Board shows it.", "good");
    } catch (e) { go.disabled = false; if (!(e instanceof AuthError)) say("Not created: " + e.message, "warning"); }
  } });
  openModal("Make an epic of these", h("div", { class: "gf-form" }, h("label", null, h("span", null, "Title"), title),
    h("p", { class: "small" }, "It holds " + heldWords(rids, rules) + "."), h("div", { class: "btns" }, go)), { icon: "layers" });
}

// -- the cluster's panel -------------------------------------------------------------------------------------

// Expand or collapse the cluster in place on the map, or all of them (FR-GRV3, M-221).
function bubbleButtons(c, b) {
  if (!b) return null;
  const shut = b.collapsed(c.id);
  return h("div", { class: "btns gv-bub-btns", role: "group", "aria-label": "Bubbles on the map" },
    button(shut ? "Expand" : "Collapse", { kind: "small", icon: shut ? "plus" : "layers", "data-control": "graph_expand",
      aria: (shut ? "Expand " : "Collapse ") + c.label + " on the map", onclick: () => (shut ? b.expand(c.id) : b.collapse(c.id)) }),
    button("Expand all", { kind: "small quiet", "data-control": "graph_expand", onclick: () => b.all(true) }),
    button("Collapse all", { kind: "small quiet", "data-control": "graph_expand", onclick: () => b.all(false) }));
}

export function clusterPanel(st, c, ui) {
  const byId = new Map((st.model.nodes || []).map((n) => [n.id, n]));
  const shown = members(st, c).filter((m) => byId.has(m));
  const pid = oneProject(st, c);
  const held = epicHolds(members(st, c));
  const fixes = (c.fixes || []).filter(Boolean);
  const nums = [["Records", String(c.size)], ["Tested", c.testable ? c.tested + " of " + c.testable : "nothing to test"],
    ["Contradictions", String(c.critical)], ["Need a look", String(c.warning)], ["Moved in 30 days", c.activity_30d ? c.activity_30d + " changes" : "—"],
    ["Failed checks", String(c.failed_checks)], ["Missing", String(c.ghosts)]];
  const formal = pid ? h("div", { class: "btns" },
    button("Name this group", { kind: "small", icon: "layers", "data-control": "graph_formalize", onclick: () => nameGroup(st, c) }),
    button("Propose as requirements", { kind: "small", icon: "sparkles", "data-control": "graph_propose", onclick: () => propose(st, c) }),
    held.rids.length || held.rules.length ? button("Make an epic", { kind: "small", icon: "check", "data-control": "epic_new", onclick: () => epic(st, c) }) : null)
    : h("p", { class: "small muted" }, "These records are in several projects: formalize them from each project's own map.");
  return h("aside", { class: "gv-details gv-cluster card", "aria-labelledby": "gv-c-h", "data-cluster": c.id },
    h("header", { class: "card-head" }, h("span", { class: "gc-sw c-" + (c.slot || 0), "aria-hidden": "true" }),
      h("h3", { class: "card-t", id: "gv-c-h", tabindex: "-1" }, c.label),
      h("span", { class: "card-tools" }, h("button", { type: "button", class: "icon-btn tiny", "aria-label": "Close the cluster", onclick: () => ui.close() }, icon("x")))),
    h("p", { class: "gv-d-label" }, c.why || ""),
    c.testable ? h("p", { class: "gc-meter" }, meter(c.tested, c.testable, { color: c.tested === c.testable ? "var(--good-mark)" : "var(--warning-mark)" }), h("span", { class: "small" }, " " + c.tested + " of " + c.testable + " that can be tested are tested")) : null,
    h("dl", { class: "kv gc-nums" }, nums.map(([k, v]) => h("div", null, h("dt", null, k), h("dd", null, v)))),
    h("p", { class: "small muted" }, (c.kinds || []).slice(0, 5).map((k) => k.count + " " + k.kind.replace(/_/g, " ")).join(" · ")),
    fixes.length ? h("div", { class: "gc-fix" }, chip("gap", "plus", "Missing here"), button(ui.fixTitle(fixes[0]), { kind: "small primary", icon: "sparkles", "data-control": "graph_fix",
      onclick: () => confirmFix(st, fixes, pid ? [pid] : null, ui.fixTitle(fixes[0])) })) : null,
    h("h4", { class: "gv-d-sub" }, "Formalize"), formal,
    h("h4", { class: "gv-d-sub" }, "In it" + (shown.length < c.size ? " (" + shown.length + " of " + c.size + " drawn)" : "")),
    h("ul", { class: "plain gv-links" }, shown.slice(0, 15).map((m) => h("li", null, h("button", { type: "button", class: "linkish", onclick: () => ui.select(m) }, byId.get(m).short),
      h("span", { class: "muted" }, " " + (byId.get(m).kind || "").replace(/_/g, " "))))),
    shown.length > 15 ? h("p", { class: "small muted" }, (shown.length - 15) + " more on the map") : null,
    bubbleButtons(c, ui.bubbles),
    h("div", { class: "btns" }, button("Show on the map", { kind: "small", icon: "eye", onclick: () => ui.focusCluster(c.id) }),
      // its mode and id name this very cluster, so Rihma finds it in any grouping (M-228)
      button("Ask Rihma", { kind: "small quiet", icon: "message-square", onclick: () => ask("Why are the records of the " + c.label + " cluster together" + (c.mode ? " (grouped by " + c.mode + ", " + c.id + ")" : "") + "?") })));
}

// -- a node in depth -------------------------------------------------------------------------------------------

function chipList(st, items, more, ui) {
  if (!items.length) return h("p", { class: "small muted" }, "nothing");
  return h("p", { class: "gv-chain" }, items.map((x) => h("button", { type: "button", class: "chip neutral gv-cc", onclick: () => ui.select(st.pid ? x.id : x.id) }, x.short)),
    more ? h("span", { class: "small muted" }, " +" + more + " more") : null);
}

// The cluster the node is in for each grouping: a chip opens the map in that grouping with the cluster's panel.
function inClusters(list, ui) {
  if (!list.length) return h("p", { class: "small muted" }, "Not measured now: the graph's clusters could not be read.");
  return h("p", { class: "gv-chain gv-in" }, list.map((c) => h("button", { type: "button", class: "chip neutral gv-cc", "data-control": "graph_cluster",
    "aria-label": "Group by " + c.mode_label + " and open " + c.label + " (" + c.size + " records)",
    onclick: () => ui.openCluster && ui.openCluster(c.mode, c.id) }, c.mode_label + ": " + c.label)));
}

export function nodeDepth(st, n, ui) {
  const box = h("div", { class: "gv-depth" }, h("p", { class: "small muted" }, "Reading all its links…"));
  if (n.family === "gap") {
    const d = n.detail || {};
    fill(box, h("p", null, d.why || n.label),      // fill drops a null; replaceChildren would write "null"
      d.fix ? button(d.title || "Fix it", { kind: "small primary", icon: "sparkles", "data-control": "graph_fix", onclick: () => confirmFix(st, [d.fix], [n.pid], d.title) }) : null);
    return box;
  }
  const pid = n.pid || st.pid;
  api("GET", "/api/projects/" + enc(pid) + "/graph/node?id=" + enc(n.node)).then((d) => {
    if (d.outcome !== "answered") { box.replaceChildren(h("p", { class: "small muted" }, d.why || "Not found in the graph now.")); return; }
    const prefix = (id) => (st.pid ? id : pid + "/" + id);
    const fix = (list) => list.map((x) => Object.assign({}, x, { id: prefix(x.id) }));
    const groups = {};
    d.links.forEach((l) => { const k = l.rel.replace(/_/g, " ") + (l.dir === "in" ? " (to this)" : ""); (groups[k] = groups[k] || []).push(l); });
    fill(box,
      h("h4", { class: "gv-d-sub" }, "In clusters"), inClusters(d.clusters || [], ui),
      h("h4", { class: "gv-d-sub" }, "Rests on"), chipList(st, fix(d.upstream), d.upstream_more, ui),
      h("h4", { class: "gv-d-sub" }, "Rests on it"), chipList(st, fix(d.downstream), d.downstream_more, ui),
      h("h4", { class: "gv-d-sub" }, "All its links (" + d.links_total + ")"),
      d.links.length ? h("ul", { class: "plain gv-links" }, Object.entries(groups).map(([rel, list]) => h("li", null, h("span", { class: "muted" }, rel + ": "),
        list.slice(0, 8).map((l, i) => [i ? ", " : "", h("button", { type: "button", class: "linkish", onclick: () => ui.select(prefix(l.other.id)) }, l.other.short)]),
        list.length > 8 ? h("span", { class: "muted" }, " +" + (list.length - 8)) : null))) : h("p", { class: "small muted" }, d.empty || "Nothing links to this yet."),
      h("h4", { class: "gv-d-sub" }, "Its history"),
      d.trail.length ? h("ol", { class: "plain gv-trail" }, d.trail.map((t) => h("li", null, h("a", { href: "#/p/" + enc(pid) + "/ledger?seq=" + t.seq }, "#" + t.seq),
        " " + String(t.kind || "").replace(/_/g, " ") + (t.person ? ", " + t.person + (t.persona ? " as " + String(t.persona).replace(/_/g, " ") : "") : "") + (t.at ? " · " + fmtAt(t.at) : ""))))
        : h("p", { class: "small muted" }, n.context ? "Read by rule from " + (d.source.path || "the project's files") + "; it has no history of its own." : "Nothing in its history names it yet."),
      d.source.path ? h("p", { class: "small muted mono" }, icon("book"), " " + d.source.path + (d.source.line ? ":" + d.source.line : "")) : null);
  }).catch((e) => { if (!(e instanceof AuthError)) box.replaceChildren(h("p", { class: "small muted" }, "Its links could not be read: " + e.message)); });
  return box;
}
