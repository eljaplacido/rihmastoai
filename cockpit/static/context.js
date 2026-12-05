/* The data and context layer (FR-CTX1, docs/guides/context-and-data.md).
   A project's Context view: what Rihmasto knows about the project and where it came from, and what each Rihma
   agent is given right now (its context pack: parts, sources, sizes, budget, what was compressed and what was
   left out), with the compression audit's findings. The Data and context page: the factory home's stores, the
   ledgers' integrity, retention and a signed clean-up, and the Context health per agent role. A pack's content
   is shown only to a persona allowed to read it; holdout content never leaves its custody. */

import { S, h, fill, icon, chip, button, api, enc, empty, fmtAt, card, num, nav } from "./core.js";
import { dataTable } from "./charts.js";
import { sourcesCard, recordsList, openSource, openTrail, renderDataPage, lede } from "./data_view.js";   // FR-DAT1
import { reachCard } from "./context_reach.js";   // what each agent knows (FR-CTX2-AC-1)
import { lanesCard } from "./context_lanes.js";   // freshness lanes with repository drift (FR-CTX2-AC-2)
import { depthCard } from "./context_depth.js";   // reading depth (FR-CTX2-AC-3)
import { governPanel } from "./govern.js";   // now vs should, audit or enforce here (FR-GVA1)
import { codingAgentsCard } from "./agentrules.js";   // what the coding agents are given (FR-AGR1)
import { knowledgeCard } from "./context_knowledge.js";   // what the team told agents (FR-CTX1-AC-9)
import { groupedFindings } from "./context_findings.js";   // findings grouped, each filed on Rihmasto (FR-CTX1-AC-10)
import { captureCard } from "./capture.js";   // what Rihmasto captured, area by area (FR-CAP1)
import { openHealthRole, openKept } from "./drill_tables.js";   // a row opens what is behind it (FR-DAT2-AC-3)

const STAB = { static: ["good", "the same in every call"], project: ["info", "the same for this project"],
  call: ["warning", "changes with each call"] };

function kb(bytes) {
  if (bytes === null || bytes === undefined) return "-";
  if (bytes < 1024) return bytes + " B";
  if (bytes < 1048576) return (bytes / 1024).toFixed(1) + " KB";
  return (bytes / 1048576).toFixed(1) + " MB";
}
function pctOf(r) { return Math.round((r || 0) * 100) + "%"; }
function bar(value, of, over) {
  const w = of ? Math.min(100, Math.round(value / of * 100)) : 0;
  return h("span", { class: "cx-bar" + (over ? " over" : ""), role: "img", "aria-label": num(value) + " of " + num(of) + " tokens" },
    h("span", { class: "cx-fill", style: { width: w + "%" } }));
}
function stabChip(s) { const t = STAB[s] || ["neutral", s]; return chip(t[0], null, s, { title: t[1] }); }
function okChip(ok, yes, no) { return ok ? chip("good", "check-circle", yes) : chip("critical", "x-circle", no); }

// -- what Rihmasto knows -----------------------------------------------------------------------------------

// The graph's contradictions as a link to the nodes that hold them: the Knowledge graph with only its issues shown.
function contradictions(pid, n) {
  return h("a", { href: "#/p/" + enc(pid) + "/graph?issues=1", class: "cx-contra", "data-key": "cx-contradictions" },
    chip("warning", "alert", n + (n === 1 ? " contradiction" : " contradictions")));
}

function knows(m, pid, ex) {
  const g = m.graph || {};
  const counts = (o) => Object.entries(o || {}).map(([k, v]) => k.replace(/_/g, " ") + " " + v).join(", ") || "none";
  return h("div", { class: "cx-grid" },
    card({ title: "Records", icon: "layers", info: "What Rihmasto has recorded about this project. Press any number to see the records behind it." },
      lede(ex["cx-records"]),
      recordsList(pid, m),
      h("dl", { class: "kv" },
        h("div", null, h("dt", null, "Ledger"), h("dd", null, okChip(m.ledger.intact, "intact", "broken at " + m.ledger.broken_seq), " ",
          num(m.ledger.records) + " records · " + kb(m.ledger.bytes))),
        h("div", null, h("dt", null, "Graph"), h("dd", null, g.outcome === "answered"
          ? [counts(g.nodes) + " · ", g.contradictions ? contradictions(pid, g.contradictions) : "no contradictions"]
          : h("span", { class: "nm-text" }, "not measured: " + (g.why || g.outcome)))),
        h("div", null, h("dt", null, "Model runs"), h("dd", null, m.usage.runs + " · " + (Object.keys(m.usage.roles).join(", ") || "none"))))),
    card({ title: "Kept on disk", icon: "server", id: "cx-kept" }, lede(ex["cx-kept"]),
      dataTable([{ label: "Store", value: (r) => r[0] }, { label: "Size", value: (r) => kb(r[1].bytes), num: true }, { label: "Files", value: (r) => String(r[1].files), num: true }],
        Object.entries(m.stores.by_store), "What the project keeps on disk",
        { onRow: (r) => openKept(pid, Object.assign({ store: r[0] }, r[1])), rowLabel: (r) => r[0] })));
}

// -- what each agent is given ---------------------------------------------------------------------------------

function packRows(packs, onOpen) {
  return h("ul", { class: "plain cx-packs", "data-control": "context_pack" }, packs.map((p) => h("li", { class: "cx-pack", "data-pack": p.id },
    h("div", { class: "cx-pt" }, h("b", null, p.label), p.target ? h("span", { class: "muted small" }, " · " + String(p.target).slice(0, 60)) : null),
    p.unavailable ? h("p", { class: "muted small" }, p.unavailable) : h("div", { class: "cx-pm" },
      bar(p.with_system, p.budget, p.over_budget),
      h("span", { class: "small" }, num(p.with_system) + " of " + num(p.budget) + " tokens"),
      p.over_budget ? chip("critical", "alert", "over budget") : null,
      chip("neutral", null, pctOf(p.prefix.ratio) + " cacheable", { title: "the share of a call a prompt cache reuses between calls" }),
      p.violations ? chip("warning", "alert", p.violations + " order issue(s)") : null,
      button("Open", { icon: "eye", kind: "small", key: "cx-open:" + p.id, "aria-label": "Open the " + p.label + " pack", onclick: () => onOpen(p.id) })))));
}

function partRow(x) {
  return h("li", { class: "cx-part" },
    h("details", null, h("summary", null, h("b", null, x.name), " ", stabChip(x.stability),
      h("span", { class: "muted small" }, " " + num(x.chars) + " chars · ~" + num(x.tokens) + " tokens · " + x.source)),
    x.content === null ? h("p", { class: "muted small" }, "Its content is not shown to your persona.")
      : h("pre", { class: "cx-pre" }, x.content)));
}

function drawPack(box, p) {
  if (p.unavailable) { fill(box, h("p", { class: "muted" }, p.label + ": " + p.unavailable)); return; }
  const parts = (p.system ? [p.system] : []).concat(p.parts);
  fill(box, h("div", { class: "cx-detail", "data-pack": p.id },
    h("h3", { class: "label-h" }, icon("eye"), " ", p.label, p.target ? " · " + String(p.target).slice(0, 80) : ""),
    h("p", { class: "small" }, num(p.with_system.chars) + " characters, ~" + num(p.with_system.tokens) + " tokens with the system prompt; budget "
      + num(p.budget.tokens) + " (" + p.budget.why + "). " + pctOf(p.prefix.ratio) + " is reused between calls of this project, "
      + pctOf(p.shared.ratio) + " between every project. Built by " + p.where + "."),
    p.note ? h("p", { class: "muted small" }, p.note) : null,
    p.content_note ? h("p", { class: "toast-inline warning" }, icon("shield"), p.content_note) : null,
    h("ul", { class: "plain cx-parts" }, parts.map(partRow)),
    p.violations.length ? h("div", null, h("h4", null, "Order"), h("ul", { class: "plain" }, p.violations.map((v) =>
      h("li", { class: "small" }, chip("warning", "alert", "order"), " " + v.part + " changes more often than " + num(v.chars_behind) + " characters after it")))) : null,
    h("h4", null, "Compressed"), p.compressed.length ? h("ul", { class: "plain cx-list" }, p.compressed.map((c) =>
      h("li", { class: "small" }, h("b", null, c.what), ": " + c.how + " (" + c.why + ")"))) : h("p", { class: "muted small" }, "Nothing was cut."),
    h("h4", null, "Left out, and why"), h("ul", { class: "plain cx-list" }, p.excluded.map((e) =>
      h("li", { class: "small" }, icon("shield"), " ", h("b", null, e.what), ": " + e.why))),
    p.outputs ? h("div", null, h("h4", null, "Each tool's answer"), dataTable([{ label: "Tool", key: "tool" },
      { label: "Characters", value: (o) => num(o.chars), num: true }, { label: "Tokens", value: (o) => num(o.tokens), num: true },
      { label: "Budget", value: (o) => o.over_budget ? chip("critical", "alert", "over") : chip("good", "check", "within") }], p.outputs, "Each MCP tool's answer")) : null));
}

async function openPack(pid, packId, box) {
  fill(box, h("p", { class: "muted small" }, "Building the pack…"));
  try {
    drawPack(box, await api("GET", "/api/projects/" + enc(pid) + "/context/pack?pack=" + enc(packId) + "&persona=" + enc(S.persona || "")));
    box.scrollIntoView({ block: "nearest" });
  } catch (e) { fill(box, empty("alert", e.message)); }
}

export function viewContext(p) {
  const pid = p.meta.id;
  const body = h("div", { class: "cx-body" }, h("p", { class: "muted small", role: "status" }, "Reading what Rihmasto knows and what each agent is given…"));
  // where its knowledge comes from shows at once: building every agent's pack can take a while on a large project
  const view = h("div", { class: "cx-view" },
    h("div", { class: "q" }, h("h2", { id: "view-title", tabindex: "-1" }, "Context"),
      h("p", null, "What Rihmasto knows about this project and where it came from, and what each of its agents is given right now.")),
    sourcesCard(pid, () => nav.rerender && nav.rerender()), captureCard(pid), codingAgentsCard(pid), knowledgeCard(pid), body, governPanel(pid, "data"));
  // a deep link opens its drawer: ?source=<id> (a scorecard cell) or ?trace=<id> (Ask Rihma's Take me there)
  const q = new URLSearchParams((location.hash.split("?")[1]) || "");
  if (q.get("source")) openSource(pid, q.get("source"));
  else if (q.get("trace")) openTrail(pid, q.get("trace"));
  const url = "/api/projects/" + enc(pid) + "/context-map?persona=" + enc(S.persona || "");
  api("GET", url).then((d) => {
    const detail = h("div", { class: "cx-pack-detail", id: "cx-detail", "aria-live": "polite" });
    const audit = h("div", { "data-control": "context_audit" }, h("p", { class: "muted small" }, "Auditing…"));
    const list = h("div", { class: "cx-pack-list" });
    // right after a restart the rows are the sizes last measured, said so, while the packs are built again
    const show = (got, tries) => {
      fill(list, got.refreshing ? h("p", { class: "muted small", role: "status" }, "Sizes as measured " + fmtAt(got.measured_at) + "; building them again now.") : null,
        packRows(got.packs, (id) => openPack(pid, id, detail)));
      if (got.refreshing && tries > 0) setTimeout(() => list.isConnected && api("GET", url).then((g) => show(g, tries - 1)).catch(() => null), 4000);
    };
    show(d, 8);
    const ex = d.explain || {};
    const redraw = () => nav.rerender && nav.rerender();
    // what each agent knows leads; the freshness lanes and the reading depth sit beside each other (FR-CTX2)
    fill(body, reachCard(pid, q.get("reach")), knows(d.map, pid, ex),
      h("div", { class: "cx-grid" }, lanesCard(pid, ex["cx-fresh"], q.get("lanes"), redraw), depthCard(pid, q.get("depth"))),
      card({ title: "What each agent is given", icon: "bot", id: "cx-packs", info: "Each Rihma agent's context pack: the prompt the code builds now, cut into its parts." },
        lede(ex["cx-packs"]), list, detail),
      card({ title: "Compression findings", icon: "gauge", id: "cx-findings" }, audit));
    api("GET", "/api/projects/" + enc(pid) + "/context/audit?persona=" + enc(S.persona || ""))
      .then((a) => fill(audit, lede(a.explain), groupedFindings(a.groups)))
      .catch((e) => fill(audit, empty("alert", e.message)));
  }).catch((e) => fill(body, empty("alert", e.message)));
  return view;
}

// -- the Data and context page ---------------------------------------------------------------------------------

function health(doc) {
  return card({ title: "Context health", icon: "gauge", id: "cx-health", info: "Per agent role: pack sizes against the budget, and how much of each call a prompt cache reuses." },
    h("div", { "data-control": "context_health" },
      lede(doc.explain),
      dataTable([{ label: "Role", value: (r) => r.label }, { label: "Measured", value: (r) => String(r.measured), num: true },
        { label: "Average", value: (r) => r.measured ? num(r.average_tokens) : null, num: true, none: "-" },
        { label: "Largest", value: (r) => r.measured ? num(r.max_tokens) : null, num: true, none: "-" },
        { label: "Budget", value: (r) => r.budget ? num(r.budget) : null, num: true, none: "-" },
        { label: "Over", value: (r) => r.measured ? (r.over_budget ? chip("critical", "alert", String(r.over_budget)) : chip("good", "check", "0")) : null, none: "-" },
        { label: "Cacheable", value: (r) => r.measured ? pctOf(r.prefix_ratio) : null, num: true, none: "-" }], doc.health, "Context health per agent role",
        { onRow: (r) => openHealthRole(r), rowLabel: (r) => r.label + ": every project's size", control: "context_health_role" }),
      h("h4", null, "Compressed so far"),
      dataTable([{ label: "What", key: "what" }, { label: "How", value: (f) => h("span", { class: "small" }, f.how) },
        { label: "Before", value: (f) => h("span", { class: "mono small" }, JSON.stringify(f.before)) },
        { label: "After", value: (f) => h("span", { class: "mono small" }, JSON.stringify(f.after)) }], doc.fixes, "What was compressed"),
      h("h4", null, "Findings across the factory, grouped"), groupedFindings(doc.groups)));
}

export async function renderData(seq) {
  // Context health measures every project's packs: it loads on its own, so the sources, stores and ledgers show first
  const slot = h("div", { id: "cx-health-slot" }, card({ title: "Context health", icon: "gauge", id: "cx-health" },
    h("p", { class: "muted", role: "status", "aria-busy": "true", "data-loading": "context-health" }, "Measuring each agent's context in every project…")));
  // filled when it comes, whether or not the page around it is drawn yet: the page places this same slot
  api("GET", "/api/context/health?persona=" + enc(S.persona || "")).then((doc) => { if (seq === S.seq) fill(slot, health(doc)); })
    .catch((e) => { if (seq === S.seq) fill(slot, card({ title: "Context health", icon: "gauge" }, h("p", { class: "note critical" }, e.message))); });
  return renderDataPage(seq, slot);   // the page itself (data_view.js, FR-DAT1)
}

