/* What the secret scan read (FR-SCV1), in Health's Explain drawer: how many files of how many, the rule in words (95%
   read gives a verdict, naming every file skipped; less is not measured, never failed), and every file skipped,
   grouped by folder with the most first, each with why. From kernel/checks/scan_coverage.py ``of``, carried by
   GET /api/projects/{pid}/checks/explain?check=secrets as ``coverage``. Run again reads it anew. Classes only. */

import { h, icon, chip, plural, api, enc, say, signed, needPerson, button } from "./core.js";
import { meter, STATUS_MARK } from "./charts.js";

const pctOf = (share) => (Math.round(share * 1000) / 10) + "%";

/* Leave one folder out of the scan (FR-HLT2): the button opens a why field, Confirm signs it. */
export function leaveOut(d, folder, again) {
  if (!d || !again || !folder || folder.startsWith("(")) return null;
  const box = h("span", { class: "hx-cov-leave" });
  const why = h("input", { class: "hx-cov-why", autocomplete: "off", "aria-label": "Why " + folder + " is left out", placeholder: "Why (kept with your name)" });
  const confirm = button("Confirm", { icon: "check", kind: "small primary", key: "hx-leave-ok:" + folder, "data-control": "health_exclude_folder", onclick: async () => {
    if (!needPerson()) return;
    if (why.value.trim().length < 3) { say("Say why it is left out.", "warning"); return; }
    try {
      const out = await api("POST", "/api/projects/" + enc(d.project) + "/checks/" + enc(d.check) + "/exclude", Object.assign({ folder, reason: why.value.trim() }, signed()));
      say(out.said, "good");
      again();
    } catch (e) { say("Not left out: " + e.message, "warning"); }
  } });
  box.append(button("Leave this folder out", { icon: "filter", kind: "small", key: "hx-leave:" + folder, "data-control": "health_exclude_folder",
    onclick: () => box.replaceChildren(why, confirm) }));
  return box;
}

function folderRows(cov, d, again) {
  const by = new Map();
  for (const g of cov.skipped || []) {
    if (!by.has(g.folder)) by.set(g.folder, []);
    by.get(g.folder).push(g);
  }
  return (cov.folders || []).map((f) => h("li", { class: "hx-cov-folder", "data-key": "hx-cov-folder:" + f.folder },
    h("details", null,
      h("summary", null, h("code", { class: "mono" }, f.folder), h("span", { class: "muted small" }, " · " + plural(f.count, "file") + " skipped")),
      h("ul", { class: "plain small hx-cov-files" }, (by.get(f.folder) || []).map((g) => h("li", { "data-key": "hx-cov-file:" + g.file },
        h("code", { class: "mono" }, g.file), h("span", { class: "muted" }, " · " + g.why))))), leaveOut(d, f.folder, again)));
}

/* The section, or null when the check is not the secret scan or nothing was recorded. ``again`` runs the scan again. */
export function coverageSection(d, again) {
  const cov = d && d.coverage;
  if (!d || d.kind !== "secrets" || !cov || cov.of === undefined || cov.of === null) return null;
  const share = cov.share === undefined ? (cov.of ? cov.checked / cov.of : 1) : cov.share;
  const need = Math.round((cov.threshold || 0.95) * 100) + "%";
  const given = cov.verdict_given !== undefined ? cov.verdict_given : share >= (cov.threshold || 0.95);
  const total = cov.skipped_total !== undefined ? cov.skipped_total : (cov.skipped || []).length;
  const listed = Array.isArray(cov.skipped);
  return h("section", { class: "td-sec hx-sec hx-cov", "data-control": "health_scan_coverage", "data-key": "hx-coverage" },
    h("h3", { class: "td-sec-h" }, icon("file-check"), h("span", null, "What the scan read")),
    h("div", { class: "hx-cov-meter" }, meter(cov.checked, cov.of, { color: given ? STATUS_MARK.good : STATUS_MARK.warning }),
      h("span", { class: "small" }, cov.checked + " of " + cov.of + " files read (" + pctOf(share) + ")")),
    given
      ? h("p", { class: "small" }, "A verdict needs " + need + " of the files read; this scan read enough"
        + (total ? ", and names the " + plural(total, "file") + " it skipped." : ", and skipped none."))
      : h("p", { class: "small hx-cov-short" }, chip("nm", "dashed", "not measured"),
        " too few files read for a verdict (" + pctOf(share) + ", needs " + need + "). A real secret found still fails it."),
    listed && total ? h("ul", { class: "plain hx-cov-folders" }, folderRows(cov, d, again)) : null,
    listed && total > (cov.skipped || []).length ? h("p", { class: "muted small" }, (total - cov.skipped.length) + " more skipped files are counted, not listed.") : null,
    !listed && cov.skipped ? h("p", { class: "muted small" }, "Skipped (as an older run kept it): " + cov.skipped) : null);
}
