/* A record tab's own now vs should (FR-TAB1; kernel/tab_compare.py, tab_compare_rules.py, GET
   /api/projects/<pid>/compare?view=). One generic strip at the top of Questions, Assumptions, Spec & contract, Tasks,
   Inbox, Changes, Alignment, Track, Swarm and Knowledge graph: the tab's records against an explicit target (said in
   the strip, with where it is set), drawn by scorecard.js strip unchanged; each cell opens nowshould.js cellDrawer
   (why, its records, the fix that moves it, Ask Rihma). A view with no comparison of its own (its view already says
   how it stands, or it holds nothing to compare) draws nothing. Not measured is never failed or 0. Ask Rihma answers
   "how do the questions stand against what they should be?" the same.
   Export: tabStrip(pid, view), on project.js's view body. Classes only (the CSP): scorecard.css, readiness.css. */

import { h, fill, api, enc, AuthError } from "./core.js";
import { pick } from "./words.js";
import { strip, legend } from "./scorecard.js";
import { cellDrawer, ask } from "./nowshould.js";

// The views whose comparison the kernel reads (kernel/tab_compare.py READERS); any other view draws nothing.
export const COMPARED = ["questions", "assumptions", "spec", "tasks", "inbox", "changes", "align", "track", "swarm", "graph"];
const plainTc = (s) => pick(String(s || "")
  .replace(/\bSpec & contract\b/g, "Requirements & plan")
  .replace(/\bacceptance criterion\b/g, "acceptance check")
  .replace(/\bCriteria\b/g, "Checks")
  .replace(/\bcriteria\b/g, "checks")
  .replace(/\bcontract tasks merged\b/g, "planned tasks accepted")
  .replace(/\bcontract\b/g, "plan")
  .replace(/\bmerged\b/g, "accepted")
  .replace(/\brepository\b/g, "code"), String(s || ""));

export function tabStrip(pid, view) {
  if (!COMPARED.includes(view)) return null;
  const box = h("section", { class: "tc-box", "data-control": "tab_compare", "data-view": view, "aria-label": "Now against what it should be" });
  const paint = () => api("GET", "/api/projects/" + enc(pid) + "/compare?view=" + enc(view)).then((d) => {
    if (!d.applies) { box.hidden = true; return; }
    const r = d.rows[0];
    const shown = Object.assign({}, d, {
      columns: (d.columns || []).map((c) => Object.assign({}, c, { label: plainTc(c.label) })),
      rows: (d.rows || []).map((row) => Object.assign({}, row, {
        cells: Object.fromEntries(Object.entries(row.cells || {}).map(([k, c]) => [k, c ? Object.assign({}, c, { why: plainTc(c.why) }) : c])),
      })),
    });
    const lbl = plainTc(d.label);
    const hasFix = Object.values((r && r.cells) || {}).some((c) => c && c.fix);
    const fixesP = hasFix ? api("GET", "/api/fixes?project=" + enc(pid)).then((fx) => fx.fixes || []).catch(() => []) : Promise.resolve([]);
    fill(box, h("div", { class: "tc-head" }, h("h3", { class: "label-h" }, lbl + " now against what it should be"),
      h("span", { class: "small muted", "data-key": "tc-target" }, "Target: " + plainTc(d.target.said) + " (" + d.target.source + ")")),
    strip(shown, { title: lbl + " now against what it should be", control: "tab_compare",
      onCell: (c, row, col) => {
        if (!c.fix) { cellDrawer(c, row, col, [], paint); return; }
        fixesP.then((fixes) => cellDrawer(c, row, col, fixes, paint));
      } }),
    legend(shown),
    h("p", { class: "small" }, ask("How do the " + d.label.toLowerCase() + " of " + (r.title || pid) + " stand against what they should be?", "Ask Rihma", "tc-ask:" + view)));
  }).catch((e) => { if (!(e instanceof AuthError)) box.hidden = true; });
  paint();
  return box;
}
