/* Drawers that open from a table row (FR-DAT2-AC-3): every row of Context health and Kept on disk opens what is
   behind it, by click or Enter, named for a screen reader (charts.js dataTable opts.onRow).

   - openHealthRole(row): a role's context size in every project, largest first, each over its budget marked, each
     opening that project's Context;
   - openKept(pid, row): one store of a project kept on disk: its size, files, what it is, how long it is kept, and
     the home's store drawer on Data and context. */

import { h, chip, enc, plural, num } from "./core.js";
import { openDrawer } from "./tracedrawer.js";
import { datum } from "./words.js";

const kb = (n) => (n >= 1 << 20 ? (n / (1 << 20)).toFixed(1) + " MB" : Math.max(1, Math.round((n || 0) / 1024)) + " KB");

export function openHealthRole(row) {
  const by = row.by_project || [];
  const label = row.label || row.role || row.pack || "this role";
  return openDrawer({ title: label, icon: "layers", what: "Its context size in every project, largest first.",
    state: row.worst && row.worst.over_budget ? { tone: "warning", icon: "alert", text: "over its budget in " + datum(row.worst.title) } : null,
    body: () => h("div", { class: "dv-facts", "data-control": "context_health_role" },
      by.length ? h("ul", { class: "plain dv-list" }, by.map((p) => h("li", null,
        h("a", { href: "#/p/" + enc(p.project) + "/context", "data-key": "dr-role:" + p.project },
          h("b", null, datum(p.title || p.project)), " · " + (p.tokens === null || p.tokens === undefined ? "not measured" : num(p.tokens) + " tokens")),
        p.over_budget ? [" ", chip("warning", "alert", "over budget")] : null)))
        : h("p", { class: "muted small" }, "Not measured in any project yet: no pack of this role was audited.")),
    actions: [] });
}

export function openKept(pid, row) {
  const store = row.store || row.name || row.key;
  const homeStore = store === "holdout custody" ? "holdouts" : "projects";
  return openDrawer({ title: datum(row.label || store), icon: "server", what: datum(row.what || row.said || "What this project keeps here."),
    source: { path: "projects/" + pid + "/" + (row.path || store), label: "Where it is kept" },
    body: () => h("dl", { class: "kv" },
      h("div", null, h("dt", null, "Size"), h("dd", null, kb(row.bytes))),
      row.files !== undefined ? h("div", null, h("dt", null, "Files"), h("dd", null, plural(row.files, "file"))) : null,
      row.keep || row.kept ? h("div", null, h("dt", null, "Kept"), h("dd", null, datum(row.keep || row.kept))) : null),
    actions: [{ label: "Open it on Data and context", icon: "arrow-right", href: "#/data?store=" + enc(homeStore), key: "dr-kept:" + store }] });
}
