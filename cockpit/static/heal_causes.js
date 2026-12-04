/* Open incidents by cause (FR-HEAL1-AC-14; kernel/incident_causes.py): at the top of the Incidents page and a
   project's Incidents tab, the open incidents grouped by the cause of the run that opened them (else by their
   class), worst first. Each group is one row: a bar of its count, its projects and age, and the cause's fix.

     causesCard(pid, again)   GET /api/incidents/causes[?project=]; `again` redraws the page after a resolve

   "Resolve N incidents" (data-control resolve_cause_incidents) resolves them all with one signature; on a project's
   tab only that project's (the POST names it), never another project's of the same cause. While a check
   of the group still fails on its last run, it is disabled with that reason and the row offers "Run its checks
   again" (each failing check's own run, signed) and "Close anyway, saying why". Each group opens to its incidents,
   each linked. Classes only (insights.css), sizes through the CSSOM. */

import { h, fill, icon, chip, button, api, enc, say, needPerson, signed, openModal, closeModal, plural, AuthError } from "./core.js";

const TONE_ICON = { critical: "x-circle", warning: "eye", nm: "dashed", good: "check-circle" };

function noteDialog(title, label, done) {
  const field = h("textarea", { id: "hc-note", rows: 3, "aria-label": label });
  const warn = h("p", { class: "small", role: "alert" });
  const ok = button("Resolve", { kind: "primary", key: "hc-note:ok", "data-control": "resolve_cause_incidents", onclick: async () => {
    ok.disabled = true;
    try { await done(field.value.trim()); closeModal(); } catch (e) { warn.textContent = e.message; ok.disabled = false; }
  } });
  openModal(title, h("div", { class: "form" }, h("label", { for: "hc-note" }, label), field, warn,
    h("div", { class: "btns" }, ok, button("Cancel", { kind: "small", onclick: () => closeModal() }))), { icon: "check" });
}

function resolveGroup(g, pid, anyway, again) {
  if (!needPerson()) return;
  const label = anyway ? "Why close them while the check still fails? (kept with each incident)"
    : "What fixed the cause? Rihmasto proposes it as a remedy for next time.";
  noteDialog((anyway ? "Close anyway: " : "Resolve: ") + g.title, label, async (note) => {
    if (anyway && !note) throw new Error("Say why: closing incidents whose check still fails needs a note.");
    const out = await api("POST", "/api/incidents/causes/" + enc(g.id) + "/resolve", Object.assign({ note, anyway }, pid ? { project: pid } : {}, signed()));
    say(out.said, out.left && out.left.length ? "warning" : "good");
    if (again) again(out);
  });
}

async function runAgain(g, btn, again) {
  if (!needPerson()) return;
  btn.disabled = true;
  const done = [];
  for (const f of g.still_failing) {
    try {
      await api("POST", "/api/projects/" + enc(f.project) + "/checks/" + enc(f.check) + "/run", signed());
      done.push(f.check);
    } catch (e) { say(f.check + " on " + f.project + " did not run: " + e.message, "warning"); }
  }
  if (done.length) say("Ran again: " + done.join(", ") + ". A pass closes its incident; then the rest resolve together.", "good");
  btn.disabled = false;
  if (again) again();
}

function bar(g, most) {
  const share = Math.max(0.06, g.count / (most || 1));
  return h("span", { class: "hc-bar", role: "img", "aria-label": plural(g.count, "incident") + ", " + plural(g.repeats, "occurrence") },
    h("span", { class: "hc-bar-f st-fill st-" + (g.tone || "neutral"), style: { width: Math.round(share * 100) + "%" } }));
}

function groupRow(g, pid, most, again) {
  const failing = g.still_failing || [];
  const resolve = button("Resolve " + plural(g.count, "incident"), { kind: "small primary", key: "hc-resolve:" + g.id,
    "data-control": "resolve_cause_incidents", disabled: g.resolvable ? null : true,
    tip: g.resolvable ? "Every incident of this cause, resolved with one signature" : null,
    onclick: () => resolveGroup(g, pid, false, again) });
  const rerun = failing.length ? button("Run its checks again", { kind: "small", icon: "refresh", key: "hc-rerun:" + g.id, "data-control": "health_run",
    onclick: (e) => runAgain(g, e.currentTarget, again) }) : null;
  const anyway = failing.length ? button("Close anyway, saying why", { kind: "small quiet", key: "hc-anyway:" + g.id, "data-control": "resolve_cause_incidents",
    onclick: () => resolveGroup(g, pid, true, again) }) : null;
  const where = g.projects.map((p) => p.title + " (" + p.ids.length + ")").join(", ");
  return h("li", { class: "hc-row st-" + (g.tone || "neutral"), "data-group": g.id },
    h("div", { class: "hc-head" }, h("span", { class: "hc-ic", "aria-hidden": "true" }, icon(TONE_ICON[g.tone] || "alert")),
      h("b", { class: "hc-t" }, g.title), chip(g.tone || "neutral", null, g.realness_said), bar(g, most),
      h("span", { class: "hc-n" }, plural(g.count, "incident"))),
    h("p", { class: "small muted" }, where + " · " + g.age_said + (g.repeats > g.count ? " · seen " + plural(g.repeats, "time") : "")),
    g.fix ? h("p", { class: "small hc-fix" }, h("b", null, "Fix: "), g.fix) : null,
    failing.length ? h("p", { class: "small hc-why", role: "note" }, icon("alert"), " Still failing on the last run: "
      + failing.map((f) => f.id + " (" + f.check + ")").join(", ") + ". Run it again once the cause is fixed; a pass closes its incident.") : null,
    h("div", { class: "btns" }, resolve, rerun, anyway),
    h("details", { class: "hc-more" }, h("summary", null, "Its " + plural(g.count, "incident")),
      h("ul", { class: "plain small" }, g.incidents.map((i) => h("li", null,
        h("a", { href: i.project ? "#/p/" + enc(i.project) + "/incidents/" + enc(i.id) : "#/incidents", class: "mono" }, i.id), " ",
        i.summary || "", i.count > 1 ? h("span", { class: "muted" }, " · " + plural(i.count, "time")) : null)))));
}

export function causesCard(pid, again) {
  const box = h("section", { class: "card hc", "data-panel": "incident-causes", "aria-labelledby": "hc-h" },
    h("p", { class: "muted small" }, "Grouping the open incidents by cause…"));
  api("GET", "/api/incidents/causes" + (pid ? "?project=" + enc(pid) : "")).then((d) => {
    const rows = d.groups || [];
    if (!rows.length) { box.hidden = true; return; }
    const most = Math.max(...rows.map((g) => g.count));
    fill(box, h("header", { class: "card-head" }, h("h3", { class: "card-t", id: "hc-h" }, icon("layers"), " Open incidents by cause")),
      h("p", { class: "small" }, d.line + " One signature resolves every incident of a cause once it is fixed."),
      h("ol", { class: "plain hc-list" }, rows.map((g) => groupRow(g, pid, most, again))));
  }).catch((e) => { if (!(e instanceof AuthError)) fill(box, h("p", { class: "nm-box" }, icon("alert"), " The causes could not be read: " + e.message + ". Nothing here means zero.")); });
  return box;
}
