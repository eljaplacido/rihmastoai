/* Maintain: a project in service, stage 8 maintain and evolve (FR-STG8, FR-CAU1, FR-CAU2, FR-G9,
   docs/guides/project-status.md).

   Read from GET /api/projects/<pid>/maintain (kernel/stage8.py): incidents open, updates waiting, changes in flight,
   the last release's age and whether its evidence still holds (not measured is said so, never 0), the maintenance
   automations and the steps by rule. Did the last release help (GET .../effect): the paired effect and the decision
   ladder. A text checked against the records (POST .../claim-check, it records nothing). The writes are signed by the
   person and persona in the person chip, and the kernel decides whether they stand: Move to maintain, Retire (with a
   confirm and a reason), and a cause of one incident, recorded only as a hypothesis. */

import { h, fill, icon, chip, button, api, enc, card, act, say, signed, needPerson, mayAct, orList, link } from "./core.js";
import { datum, emptyState } from "./words.js";

const base = (pid) => "/api/projects/" + enc(pid);
const NM = "not measured";
const EVIDENCE_TONE = { holds: "good", "no longer holds": "critical", "not measured": "nm" };
const RUNG_TONE = { act: "good", "act with approval": "info", experiment: "warning", refuse: "critical", "measure first": "nm" };

function figure(label, part, ctl) {
  const measured = part && part.state === "measured";
  return h("div", { "data-key": "mnt:" + ctl }, h("dt", null, label),
    h("dd", null, h("b", null, measured ? String(part.count) : NM),
      measured ? null : h("span", { class: "small muted" }, " (" + ((part && part.why) || "it could not be read") + ")")));
}

function releaseLine(rel) {
  if (!rel || rel.release === null || rel.release === undefined) return h("p", { class: "small", "data-key": "mnt:release" }, "Release: " + NM + " (" + ((rel && rel.why) || "none promoted") + ")");
  return h("p", { class: "small", "data-key": "mnt:release" }, "Release " + rel.release + " · "
    + (rel.age_days === null || rel.age_days === undefined ? "age " + NM : rel.age_days + " days in production") + " · its evidence ",
  chip(EVIDENCE_TONE[rel.evidence] || "neutral", null, rel.evidence), " ", h("span", { class: "muted" }, "(" + rel.why + ")"));
}

function causeForm(item, again) {
  const box = h("span", { class: "mnt-cause" });
  const open = button("State a cause (hypothesis)", { kind: "small", icon: "edit", key: "mnt:cause:" + item.id, "data-control": "incident_cause_hypothesis",
    onclick: () => {
      const input = h("input", { id: "mnt-cause-" + item.id, maxlength: "300", "aria-label": "The cause you suspect for " + item.id,
        placeholder: "What you think caused it: kept as a hypothesis, never as its cause" });
      const save = button("Record the hypothesis", { kind: "small primary", key: "mnt:cause-save:" + item.id, "data-control": "incident_cause_hypothesis",
        onclick: () => act(box, async () => {
          if (!needPerson()) return;
          if (!input.value.trim()) { say("Say the cause you suspect first.", "warning"); input.focus(); return; }
          await api("POST", "/api/incidents/" + enc(item.id) + "/cause", Object.assign({ cause: input.value.trim() }, signed()));
          say(item.id + ": recorded as a hypothesis. One incident proves no cause.", "good");
          again();
        }) });
      fill(box, input, save);
      input.focus();
    } });
  box.append(open);
  return box;
}

function incidentList(d, again) {
  const items = (d.incidents && d.incidents.items) || [];
  if (!items.length) return null;
  return h("ul", { class: "plain mnt-incidents" }, items.map((i) => h("li", { "data-key": "mnt:inc:" + i.id },
    h("b", null, i.id), " ", datum(i.title),
    i.cause_hypothesis ? h("span", { class: "small muted" }, " · hypothesis: ", datum(i.cause_hypothesis.text)) : null,
    /^I-\d+$/.test(i.id) ? causeForm(i, again) : null)));
}

function moveButton(pid, d, again) {
  if (d.stage !== 7 || !d.release || d.release.release === null || d.release.release === undefined) return null;
  const movers = ["business_owner", "product_owner", "developer", "it", "operations"];
  if (!mayAct(movers)) return h("p", { class: "small muted" }, "Moving it into maintain is for " + orList(movers) + ".");
  const b = button("Move to maintain", { icon: "refresh", kind: "small primary", key: "mnt:enter", "data-control": "stage_maintain",
    onclick: () => act(b.parentElement, async () => {
      if (!needPerson()) return;
      const reason = d.due ? "moved by a person before a production probe passed: " + d.due : "its production release passed a probe round";
      await api("POST", base(pid) + "/maintain/enter", Object.assign({ reason }, signed()));
      say("It is in maintain and evolve (stage 8).", "good");
      again();
    }) });
  return h("div", { class: "btns" }, b, d.due ? h("span", { class: "small muted" }, " " + d.due) : null);
}

function retireBlock(pid, d) {
  if (d.stage < 7) return null;
  const holder = h("div", { class: "mnt-retire" });
  const ask = button("Retire the project", { icon: "x-circle", kind: "small", key: "mnt:retire", "data-control": "maintain_retire",
    onclick: () => {
      if (!mayAct(d.retirers || [])) { say("Retiring a project is for " + orList(d.retirers || []) + ".", "warning"); return; }
      const reason = h("input", { id: "mnt-retire-reason", maxlength: "500", "aria-label": "Why it is retired",
        placeholder: "Why it is retired: kept with its records" });
      const yes = button("Retire it", { kind: "small primary", key: "mnt:retire-confirm", "data-control": "maintain_retire",
        onclick: () => act(holder, async () => {
          if (!needPerson()) return;
          if (!reason.value.trim()) { say("Say why it is retired first.", "warning"); reason.focus(); return; }
          await api("POST", base(pid) + "/retire", Object.assign({ reason: reason.value.trim() }, signed()));
          say("Retired and archived: hidden from the lists, read-only, restorable, its records kept.", "good");
          location.hash = "#/projects";
        }) });
      const no = button("Keep it in service", { kind: "small", key: "mnt:retire-cancel", onclick: () => fill(holder, ask) });
      fill(holder, h("p", { class: "small", role: "alert" }, "Retiring takes it out of service and archives it. Its records are kept and it can be restored."),
        reason, h("div", { class: "btns" }, yes, no));
      reason.focus();
    } });
  holder.append(ask);
  return holder;
}

function nextSteps(pid, d) {
  return h("ol", { class: "mnt-next", "data-key": "mnt:next" }, (d.next || []).map((n) =>
    h("li", null, h("a", { href: link(pid, n.view) }, n.why))));
}

function automations(d) {
  const a = d.automations || {};
  if (a.state !== "measured") return h("p", { class: "small muted" }, "Maintenance automations: " + NM + " (" + (a.why || "") + ")");
  if (!(a.items || []).length) return null;
  return h("ul", { class: "plain small" }, a.items.map((s) => h("li", { "data-key": "mnt:auto:" + s.id },
    chip(s.state === "offered" ? "warning" : "good", null, s.state), " ", s.label, s.reason ? h("span", { class: "muted" }, " · " + s.reason) : null)));
}

function healthCard(pid, d, again) {
  const where = d.in_maintain ? "In maintain and evolve (stage 8)" : "At stage " + d.stage;
  const entered = d.entered ? " · entered " + (d.entered.by === "rule" ? "by rule" : "by " + (d.entered.person || "a person")) + ": " + d.entered.why : "";
  return card({ title: "How it is in service", icon: "refresh", id: "mnt-health",
    info: "Read from the records, by rule: what is open, what waits, and whether the release's evidence still holds. A part that cannot be read says not measured, never 0. Platform-wide rules, read for this project." },
  h("div", { "data-control": "maintain_health" },
    h("p", null, h("b", null, where), h("span", { class: "small muted" }, entered)),
    h("dl", { class: "kv" }, figure("Incidents open", d.incidents, "incidents"), figure("Updates waiting", d.updates, "updates"),
      figure("Changes in flight", d.changes, "changes")),
    releaseLine(d.release), incidentList(d, again), h("h4", null, "Next"), nextSteps(pid, d), automations(d)),
  moveButton(pid, d, again), retireBlock(pid, d));
}

function effectCard(pid) {
  const body = h("div", { "data-control": "maintain_effect" }, h("p", { class: "small muted", "aria-busy": "true" }, "Reading the effect…"));
  api("GET", base(pid) + "/effect").then((e) => {
    const eff = e.effect || {};
    const rung = (e.ladder || {}).rung || "measure first";
    fill(body, h("p", null, chip(RUNG_TONE[rung] || "neutral", null, rung), " ", eff.why),
      h("p", { class: "small muted" }, (e.ladder || {}).why || ""),
      (e.units || []).length ? h("div", { class: "tbl" }, h("table", { class: "small", "aria-label": "Each check before and after" }, h("thead", null, h("tr", null, h("th", null, "Check"), h("th", null, "Before"), h("th", null, "After"))),
        h("tbody", null, e.units.map((u) => h("tr", null, h("td", null, u.unit), h("td", null, u.before === null ? NM : String(u.before)), h("td", null, u.after === null ? NM : String(u.after))))))) : null);
  }).catch((err) => fill(body, h("p", { class: "small", role: "alert" }, icon("alert"), " The effect could not be read: " + err.message)));
  return card({ title: "Did the last release help", icon: "gauge", id: "mnt-effect",
    info: "The paired effect of the newest release on each production probe check's failure rate against the release before, with its 95 % interval. The ladder says what it lets you do: act, act with approval, experiment with a sized trial, refuse, or measure first." }, body);
}

function claimCard(pid) {
  const text = h("textarea", { id: "mnt-claim", rows: "4", maxlength: "20000", "data-key": "mnt:claim",
    "aria-label": "The text to check", placeholder: "Paste release notes, a postmortem or an agent's summary" });
  const result = h("div", { class: "mnt-claim-out", "aria-live": "polite" });
  const go = button("Check against the records", { icon: "search", kind: "small", key: "mnt:claim-go", "data-control": "claim_check",
    onclick: () => act(go.parentElement, async () => {
      if (!text.value.trim()) { say("Paste the text to check first.", "warning"); text.focus(); return; }
      const out = await api("POST", base(pid) + "/claim-check", { text: text.value });
      fill(result, h("p", null, chip(out.passed ? "good" : "critical", out.passed ? "check" : "alert", out.passed ? "It keeps to the records" : "It does not keep to the records")),
        out.problems.length ? h("ul", { class: "small" }, out.problems.map((p) => h("li", null, p))) : null);
    }) });
  return card({ title: "Check a text against the records", icon: "file-check", id: "mnt-claims",
    info: "Every number must be one the records hold, and every causal word (caused, improved, because of) must cite a measured effect. It records nothing." },
  text, h("div", { class: "btns" }, go), result);
}

function body(pid, d, again) {
  if (d.stage < 7) {
    return [emptyState("maintain", null, { icon: "refresh", what: "Not in service yet: it is at stage " + d.stage + ".",
      how: "A project enters maintain and evolve once a release is promoted to production and a production probe passes." })];
  }
  return [healthCard(pid, d, again), effectCard(pid), claimCard(pid)];
}

export function render(p) {
  const pid = p.meta.id;
  const holder = h("div", { class: "mnt-view" }, h("p", { class: "muted", "aria-busy": "true" }, "Reading how it is in service…"));
  const again = () => api("GET", base(pid) + "/maintain").then((d) => fill(holder, ...body(pid, d, again)))
    .catch((e) => fill(holder, h("div", { class: "note critical" }, icon("alert"), h("span", null, "Maintain could not be read: " + e.message))));
  const root = h("div", null, h("div", { class: "q" }, h("h2", { class: "view-h", tabindex: "-1" }, "Maintain"),
    h("p", null, "A project in service: what is open, whether its last release still holds, what to do next, and retiring it when it is no longer needed.")), holder);
  again();
  return root;
}
