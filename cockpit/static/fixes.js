/* Rihma suggests (kernel/fixes.py, kernel/fixes_hub.py, F2, FR-FIX1): every area's fixes in one ranked list, each
   with its impact, its evidence (a link to where it shows) and Apply. "Apply to all" applies a fix to every project it
   fits, signed once, after one confirmation that lists each project with what is written there; any project can be
   left out. A critical fix is applied to one project at a time, never in a batch. Ask Rihma answers "what should I
   fix first?" with the same list and the same confirmation. Reusable: fixesPanel({ project }) on any page.
   The batch runs on Jobs while the person goes on, followed by one live line (fixes_job.js). A suggestion that can be
   dismissed has "Dismiss everywhere" beside Apply ("Not now" on one project): one signed confirmation, the same
   project checklist; a dismissed suggestion is not offered there again until set up by hand (kernel/fixes_dismiss.py).
   A group of related projects (kernel/project_groups.py) is one fix: one shared automation, scoped to their tag.
   100% CSP-safe (no inline styles or scripts). */

import { h, fill, icon, chip, api, button, say, signed, needPerson, plural, openModal, closeModal, S, AuthError } from "./core.js";
import { followFixes } from "./fixes_job.js";

const TONE = { P1: "critical", P2: "warning", P3: "neutral" };
// The map's controls (cockpit/ui_map.json): a group of related projects is joined and dismissed by its own.
const CTL = { apply: { "data-control": "fixes_apply" }, join: { "data-control": "project_group_join" },
  dismiss: { "data-control": "fixes_dismiss" }, groupDismiss: { "data-control": "project_group_dismiss" },
  groups: { "data-control": "project_groups" } };
const SHOWN = 5;

function titleOf(pid) {
  const p = (S.projects || []).find((x) => x.id === pid);
  return p && p.title ? p.title : pid;
}

/* The one confirmation for a batch: each project with its checkbox (a critical fix: one project only), what the
   fix writes there, and one Apply (opts.verb "Dismiss": one Dismiss). Sends only the projects left ticked. */
export function confirmFix(fix, pids, done, opts) {
  const dismissing = (opts || {}).verb === "Dismiss";
  const control = dismissing ? CTL.dismiss : fix.kind === "group_watch" ? CTL.join : CTL.apply;
  const critical = !!fix.critical && !dismissing;
  const boxes = pids.map((pid, i) => {
    const input = h("input", { type: critical ? "radio" : "checkbox", name: "fx-pick", value: pid, checked: !critical || i === 0, "data-key": "fx-pick:" + pid });
    const writes = (fix.writes || {})[pid] || [];
    return h("li", { class: "fx-pick" }, h("label", { class: "check" }, input, h("b", null, titleOf(pid))),
      writes.length ? h("ul", { class: "plain fx-writes small muted" }, writes.map((w) => h("li", { class: "mono" }, w)))
        : h("p", { class: "small muted" }, "Writes through " + (dismissing ? fix.dismiss : fix.op).replace(/_/g, " ") + "; nothing outside this project."));
  });
  const go = button(dismissing ? "Dismiss" : "Apply", Object.assign({ icon: dismissing ? "x" : "check", kind: "primary", key: dismissing ? "fx-dismiss-confirm" : "fx-confirm", onclick: async () => {
    if (!needPerson()) return;
    const chosen = Array.from(document.querySelectorAll('input[name="fx-pick"]')).filter((x) => x.checked).map((x) => x.value);
    if (!chosen.length) { say("Tick at least one project, or close this.", "warning"); return; }
    go.disabled = true;
    try {
      const out = await api("POST", dismissing ? "/api/fixes/dismiss" : "/api/fixes/apply", Object.assign({ fixes: [fix.id], projects: chosen, background: true }, signed()));
      closeModal();
      followFixes(out, fix.title, done, dismissing ? "dismissed" : "applied");
    } catch (e) { go.disabled = false; say((dismissing ? "Not dismissed: " : "Not applied: ") + e.message, "warning"); }
  } }, control));
  openModal(fix.title, h("div", { class: "fx-confirm" },
    h("p", null, (fix.evidence || {}).said || fix.impact),
    h("p", { class: "small" }, critical ? "A critical fix is applied to one project at a time. Pick the project."
      : "Signed once by you. Each project is checked on its own: one that refuses is said, the others go on. Untick any to leave it out."
        + " It runs on Jobs while you go on."),
    dismissing ? h("p", { class: "small muted" }, "A dismissed suggestion is not offered again on these projects. Setting it up by hand undoes it.") : null,
    h("ul", { class: "plain fx-picks" }, boxes),
    h("div", { class: "btns" }, go, button("Cancel", { kind: "small", onclick: () => closeModal() }))), { icon: "sparkles", wide: true });
}

// n: the fix's place in the list shown (1, 2, 3 under one area), not its rank across every area
function row(fix, project, repaint, n) {
  const ev = fix.evidence || {};
  const pids = project ? [project] : fix.projects;
  const many = !project && pids.length > 1 && !fix.critical;
  const group = fix.kind === "group_watch";     // related projects, one shared automation (FR-AUM1)
  return h("li", { class: "fx-row", "data-key": "fx:" + fix.id },
    h("div", { class: "fx-top" }, h("b", null, (n || fix.rank) + ". " + fix.title), chip(TONE[fix.priority] || "neutral", fix.priority === "P1" ? "alert" : null, fix.impact),
      fix.critical ? chip("critical", "shield", "Critical: one at a time") : null),
    h("p", Object.assign({ class: "fx-why small" }, group ? CTL.groups : {}), ev.said || "", ev.href ? h("a", { href: ev.href, class: "fx-ev" }, " ", icon("arrow-right"), " See the evidence") : null),
    project || pids.length === 1 ? null : h("p", { class: "small muted" }, pids.map(titleOf).join(", ")),
    h("div", { class: "btns" },
      button(many ? "Apply to all " + pids.length : "Apply", Object.assign({ icon: "check", kind: "small primary", key: "fx-apply:" + fix.id,
        onclick: () => confirmFix(fix, pids, repaint) }, group ? CTL.join : CTL.apply)),
      fix.dismiss ? button(pids.length > 1 ? "Dismiss everywhere" : "Not now", Object.assign({ icon: "x", kind: "small quiet", key: "fx-dismiss:" + fix.id,
        onclick: () => confirmFix(fix, pids, repaint, { verb: "Dismiss" }) }, group ? CTL.groupDismiss : CTL.dismiss)) : null));
}

/* The panel: hidden while there is nothing to suggest, so a page never carries an empty box. opts.area keeps one
   area's fixes only (the Data and context page shows the data area's); opts.onApplied redraws the page around it once
   a fix is applied, so what the fix changed shows at once. */
export function fixesPanel(opts = {}) {
  const project = opts.project || null;
  const area = opts.area || null;
  const box = h("section", { class: "panel fx-panel", "data-panel": "fixes", "data-control": "fixes_apply", hidden: true });
  const applied = () => (opts.onApplied ? opts.onApplied() : paint());
  const paint = () => api("GET", "/api/fixes" + (project ? "?project=" + encodeURIComponent(project) : "")).then((out) => {
    const rows = (out.fixes || []).filter((f) => !area || f.area === area);
    box.hidden = !rows.length;
    if (!rows.length) { fill(box); return; }
    const list = h("ol", { class: "plain fx-list" }, rows.slice(0, SHOWN).map((f, i) => row(f, project, applied, i + 1)));
    // the rest one press away, in place: every fix stays reachable from the page, not only through Ask Rihma
    const more = rows.length > SHOWN ? h("p", { class: "small muted fx-more" }, (rows.length - SHOWN) + " more. ",
      button("Show all " + rows.length, { icon: "chevron-down", kind: "small quiet", key: "fx-more", "data-control": "fixes_apply",
        onclick: () => { rows.slice(SHOWN).forEach((f, i) => list.append(row(f, project, applied, SHOWN + i + 1))); more.remove(); } })) : null;
    fill(box, h("h2", { class: "label-h" }, icon("sparkles"), " Rihma suggests"),
      h("p", { class: "small muted" }, plural(rows.length, "fix", "fixes") + (project ? " for this project" : " across your projects") + ", most important first."),
      list, more);
  }).catch((e) => { if (!(e instanceof AuthError)) { box.hidden = true; fill(box); } });
  paint();
  return box;
}
