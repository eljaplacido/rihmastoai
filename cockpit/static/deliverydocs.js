/* A scan's delivery documents (FR-OBD1-AC-7, kernel/scan_delivery.py) on the Project status card.

   docsChip: the chip "Delivery documents: n" among the project's own way of working; its drawer lists each document
   (deploy, architecture, QA, runbook, changelog...) with its folder and path as the source, and an Ask Rihma button
   for each. docsRows: the same documents under "Where it is delivered", beside the deploy targets; with none, the
   empty state says what to add. A scan kept before the documents were read says "not read in this scan: scan again"
   (not measured, never "none"). Classes only. */

import { h, chip, icon } from "./core.js";
import { openDrawer } from "./tracedrawer.js";
import { openAssistant, send as askRihma } from "./assistant.js";

const LABELS = { readme: "Read me", deploy: "Deployment", architecture: "Architecture", config: "Configuration", qa: "Quality and testing",
  changelog: "Change log", handover: "Hand-over", sync: "Sync", contributing: "Contributing", security: "Security", runbook: "Runbook",
  release: "Release", operations: "Operations" };

/* The documents of the scan summary: [{kind, label, root, path}], or null when the scan did not read them. */
export function docsOf(s) {
  const st = (s && s.structure) || {};
  if (!("docs" in st)) return null;
  const out = [];
  (st.docs || []).forEach((row) => Object.keys(row.files || {}).sort().forEach((kind) => {
    const k = kind.toLowerCase();
    out.push({ kind: k, label: LABELS[k] || kind, root: row.root, path: row.files[kind] });
  }));
  return out;
}

function ask(pid, d, title) {
  return { label: "Ask Rihma about " + d.label.toLowerCase(), icon: "sparkles", key: "ps-doc:" + d.kind, control: "assistant",
    onclick: (e, dr) => { dr.close(); openAssistant(); askRihma("What does the " + d.label.toLowerCase() + " document (" + d.path + ") of " + title + " say, and is it up to date?"); } };
}

function open(pid, docs) {
  const rows = (docs || []).map((d) => h("li", { "data-doc": d.kind }, h("b", null, d.label), " ", h("code", null, d.root + ": " + d.path)));
  openDrawer({ title: "Delivery documents", icon: "book", what: docs === null ? "Not read in this scan: scan again to read its delivery documents."
    : docs.length ? "The project's own files that say how it is delivered, each with its folder and path." : "No delivery document in its folders yet.",
  body: h("ul", { class: "plain ps-dl" }, rows),
  source: docs && docs[0] ? { path: docs[0].path, label: "Where it is" } : null,
  actions: (docs || []).slice(0, 6).map((d) => ask(pid, d, "this project")).concat([{ label: "Which delivery documents does it have?", icon: "sparkles",
    key: "ps-doc-ask", control: "assistant", onclick: (e, dr) => { dr.close(); openAssistant(); askRihma("Which delivery documents does this project have?"); } }]) });
}

/* The chip among the project's own way of working (an <li>, as the others). */
export function docsChip(pid, s) {
  const docs = docsOf(s);
  const n = docs ? docs.length : 0;
  const word = docs === null ? "Delivery documents: not read" : "Delivery documents: " + (n || "none");
  return h("li", null, h("button", { type: "button", class: "ps-st", "data-key": "ps-st:docs", "data-control": "scan_delivery_docs", onclick: () => open(pid, docs) },
    chip(n ? "good" : "nm", n ? "check-circle" : "dashed", word)));
}

/* The documents under "Where it is delivered", or the empty state that says what to add. */
export function docsRows(s) {
  const docs = docsOf(s);
  if (docs === null) return h("p", { class: "muted small", "data-key": "ps-docs-nm" }, icon("dashed"), " Delivery documents: not read in this scan, scan again.");
  if (!docs.length) return h("p", { class: "muted small", "data-key": "ps-docs-none" }, "No delivery document: add a DEPLOY.md (how it is deployed and rolled back), a RUNBOOK.md and an ARCHITECTURE.md beside the code.");
  return h("ul", { class: "plain ps-deps ps-docs" }, docs.map((d) => h("li", { "data-doc": d.kind }, icon("book"), h("b", null, " " + d.label),
    h("span", { class: "muted small" }, " · " + d.root + " · " + d.path))));
}
