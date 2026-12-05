/* Project status drawers for Owners, Decisions, Contracts and Agent workflow (FR-STA1-AC-20, AC-21).
   Mounted in projectstatus.js structureBlock; read only; classes only, no inline styles. */

import { h, chip, plural } from "./core.js";
import { pick } from "./words.js";

function ownerRows(owners) {
  const rows = [];
  (owners || []).forEach((o) => {
    const co = o.codeowners;
    if (co) {
      rows.push(h("li", null, h("b", null, o.root + ": "), h("code", null, co.path),
        " · " + plural(co.rules || 0, "rule"),
        co.generated ? chip("info", null, "generated from " + (co.generated_from || "a registry")) : null));
      (co.patterns || []).slice(0, 15).forEach((r) => rows.push(h("li", null, h("code", null, r.pattern),
        " → " + (r.owners || []).join(", "))));
    }
    (o.owner_files || []).forEach((f) => rows.push(h("li", null, h("b", null, o.root + ": "),
      h("code", null, f.path), " · " + (f.owners || []).join(", "))));
    (o.registry || []).forEach((r) => rows.push(h("li", null, h("b", null, o.root + ": "),
      h("code", null, r.path), " reviewers: " + (r.owners || []).join(", "))));
    if ((o.team_folders || []).length) {
      rows.push(h("li", null, h("b", null, o.root + ": "), "team folders: " + o.team_folders.join(", ")));
    }
  });
  return rows;
}

function decisionRows(decisions) {
  const rows = [];
  (decisions || []).forEach((d) => {
    rows.push(h("li", null, h("b", null, (d.root || "main") + ": "),
      plural(d.ids || 0, "decision id") + ", " + plural(d.adr_files || 0, "ADR file") + ", "
      + plural(d.handover_count || 0, "hand-over note")));
    (d.adrs || []).forEach((a) => rows.push(h("li", null, chip("accent", null, "ADR " + a.number), " ",
      h("b", null, a.title), h("small", { class: "muted" }, " " + a.path))));
    (d.handovers || []).slice(0, 5).forEach((ho) => rows.push(h("li", null, chip("neutral", null, "hand-over"), " ",
      h("code", null, ho))));
  });
  return rows;
}

function contractRows(contracts) {
  const byKind = {};
  let gate = null;
  (contracts || []).forEach((c) => {
    if (c.kind === "verify") { gate = c; return; }
    const k = c.kind || "contract";
    byKind[k] = byKind[k] || [];
    byKind[k].push(c);
  });
  const rows = [];
  if (gate) {
    rows.push(h("li", null, chip(gate.stop_hook ? "good" : "warning", null, gate.stop_hook ? "verify gate (Stop hook)" : "verify gate (no Stop hook)"),
      " ", h("code", null, (gate.root ? gate.root + ": " : "") + gate.path)));
  }
  Object.entries(byKind).forEach(([k, list]) => {
    rows.push(h("li", null, chip("info", null, k), " ",
      list.slice(0, 6).map((c) => h("code", null, (c.root ? c.root + ": " : "") + c.path + " "))));
  });
  return rows;
}

function agentRows(agent, prs, prsSummary) {
  const rows = [];
  let prsRead = 0;
  let prsWhy = "";
  let prsMeasured = false;
  (agent || []).forEach((a) => {
    const bits = [(a.skills || []).map((x) => x.name).join(", "), (a.hooks || []).join(", "), (a.rules || []).join(", ")].filter(Boolean);
    if (bits.length) rows.push(h("li", null, h("b", null, a.root + ": "), bits.join(" · ")));
    (a.evals || []).forEach((e) => rows.push(h("li", null, chip("accent", null, "eval: " + e.kind), " ",
      h("code", null, e.path), e.cases ? " (" + e.cases + " cases)" : "")));
    (a.tools || []).forEach((t) => rows.push(h("li", null, chip("info", null, "tools"), " ",
      h("code", null, t.path), t.count ? " (" + t.count + " tools)" : "")));
    if (a.pr_template) {
      rows.push(h("li", null, chip("good", null, "PR template"), " ", h("code", null, a.pr_template.path)));
      (a.pr_template.lines || []).slice(0, 8).forEach((ln) => rows.push(h("li", { class: "small muted" }, ln)));
    }
    if (a.prs_read) {
      if (a.prs_read.measured) { prsMeasured = true; prsRead += a.prs_read.count || 0; }
      else if (!prsWhy) { prsWhy = a.prs_read.why || "gh not signed in"; }
    }
  });
  const hasCards = prsSummary && typeof prsSummary.linked_cards === "number";
  const linked = hasCards ? prsSummary.linked_cards : new Set((prs || []).flatMap((p) => p.codes || [])).size;
  const unit = hasCards ? plural(linked, "card") : plural(linked, "item code");
  rows.push(h("li", null, chip(prsMeasured ? "good" : "nm", null, "PRs"), " ",
    prsMeasured ? ("PRs read: " + prsRead + ", linked to " + unit) : ("Not read: " + (prsWhy || "no GitHub remote"))));
  return rows;
}

function agentCount(agent) {
  return (agent || []).reduce((n, a) => n + (a.skills || []).length + (a.hooks || []).length + (a.rules || []).length
    + (a.evals || []).length + (a.tools || []).length + (a.pr_template ? 1 : 0), 0);
}

export function signalChips(st, add, prsSummary) {
  add("owners", "Owners", (st.owners || []).length, "CODEOWNERS rules, owner files, registry reviewers and team folders.",
    ownerRows(st.owners), st.owners, { control: "ps_owners" }.control);
  add("decisions", "Decisions", (st.decisions || []).reduce((n, d) => n + (d.ids || 0) + (d.adr_files || 0) + (d.handover_count || 0), 0),
    "Decision ids, ADR files and hand-over notes.", decisionRows(st.decisions), st.decisions, { control: "ps_decisions" }.control);
  add("agent", pick("Agent skills and hooks", "Agent workflow"), agentCount(st.agent),
    "Skills, hooks, rules, evals, tools, PR template and linked pull requests.", agentRows(st.agent, st.prs, prsSummary), st.agent, { control: "ps_agent" }.control);
  add("contracts", pick("Agreements between parts", "Contracts"), (st.contracts || []).length,
    "Contract registries, schemas, fixtures, snapshots and verify gate.", contractRows(st.contracts), st.contracts, { control: "ps_contracts" }.control);
}
