/* The swarm's attention queue (FR-SWV1-AC-5, kernel/swarm_attention.py): "Needs you" with a choice per item, acting
   on many at once, and standing rules that quiet what a person decided not to be told about.

     needsCard(pid, v, again, A)   each item with a checkbox, its fix and Ask Rihma, and "Quiet this kind…"; Select
                                   all; the batch bar: Apply N fixes (one confirmation listing what each writes),
                                   Withdraw N nudges, Snooze N for a day; "Quieted by your rules (n)" with each item's
                                   rule and Undo; the rules in force, platform-wide apart from this project's.

   Every write is the person's, signed: a rule and a snooze go to /api/projects/{pid}/swarm/rules and
   /api/projects/{pid}/swarm/attention, a fix through /api/fixes/apply after its confirmation. A rule quiets Needs you
   items only: the agent's lane stays, so an agent that cannot be heard is never hidden. Classes only (swarm.css). */

import { h, icon, chip, api, enc, button, say, signed, needPerson, plural, openModal, closeModal, segmented } from "./core.js";
import { askButton } from "./devboard.js";

const SCOPE_WORD = { platform: "on every project (platform-wide)", project: "on this project only" };

async function batch(pid, action, items, again, extra) {
  if (!needPerson() || !items.length) return null;
  try {
    const out = await api("POST", "/api/projects/" + enc(pid) + "/swarm/attention", Object.assign({ action, items }, extra || {}, signed()));
    if (action !== "fix") { say(out.said, out.refused && out.refused.length ? "warning" : "good"); again(); }
    return out;
  } catch (e) { say("Not done: " + e.message, "warning"); return null; }
}

async function applyFixes(pid, items, again) {
  const got = await batch(pid, "fix", items, again);
  if (!got) return;
  if (!got.fixes.length) { say(got.said, "good"); return; }
  let fx;
  try { fx = await api("GET", "/api/fixes?project=" + enc(pid)); } catch (e) { say("Could not read the fixes: " + e.message, "warning"); return; }
  const fixes = (fx.fixes || []).filter((f) => got.fixes.includes(f.id));
  const go = button("Apply " + plural(fixes.length, "fix", "fixes"), { icon: "check", kind: "primary", key: "sw-batch-apply-go", control: "fixes_apply", onclick: async () => {
    go.disabled = true;
    try {
      const out = await api("POST", "/api/fixes/apply", Object.assign({ fixes: fixes.map((f) => f.id), projects: [pid] }, signed()));
      closeModal(); say(out.said, out.refused && out.refused.length ? "warning" : "good"); again();
    } catch (e) { go.disabled = false; say("Not applied: " + e.message, "warning"); }
  } });
  openModal("Apply " + plural(fixes.length, "fix", "fixes"), h("div", { class: "sw-confirm" },
    h("p", { class: "small" }, "Rihma writes only these, in your name, in one go:"),
    h("ul", { class: "plain sw-picks" }, fixes.map((f) => h("li", null, h("b", null, f.title),
      h("ul", { class: "plain small muted" }, ((f.writes || {})[pid] || []).map((w) => h("li", { class: "mono" }, w)))))),
    h("div", { class: "btns" }, go, button("Cancel", { kind: "small", onclick: () => closeModal() }))), { icon: "check", wide: true });
}

/* The rule form: which kind, for this lane, this tool or any, on this project or every project, until when. */
export function openRuleForm(pid, item, v, again) {
  const kinds = (v.rules && v.rules.kinds) || { context_high: "context warnings", waiting_on_you: "waiting on you", not_hearing: "nudges not heard", not_picked_up: "hand-offs not picked up", failing: "failing runs" };
  const lane = String(item.lane || "");
  const tool = lane.split(":")[0];
  let kind = kinds[item.rule] ? item.rule : Object.keys(kinds)[0];
  let match = lane.includes(":") ? "lane:" + lane : tool ? "tool:" + tool : "any";
  let scope = "project";
  const kindSel = h("select", { "data-key": "sw-rule-kind", "aria-label": "What to quiet" }, Object.entries(kinds).map(([k, w]) => h("option", { value: k, selected: k === kind || null }, w)));
  kindSel.addEventListener("change", () => { kind = kindSel.value; thr.hidden = kind !== "context_high"; });
  const days = h("input", { type: "number", min: 1, max: 90, value: 30, "data-key": "sw-rule-days", "aria-label": "For how many days" });
  const pct = h("input", { type: "number", min: 50, max: 99, placeholder: "e.g. 90", "data-key": "sw-rule-threshold", "aria-label": "Quiet only below this context per cent" });
  const thr = h("label", { class: "field small", hidden: kind !== "context_high" || null }, "Quiet only below ", pct, " % (leave empty to quiet every context warning)");
  const matches = [["any", "Any agent"]];
  if (tool) matches.unshift(["tool:" + tool, "This tool (" + tool + ")"]);
  if (lane.includes(":")) matches.unshift(["lane:" + lane, "This session"]);
  const where = h("p", { class: "small sw-rule-where" }, "It holds " + SCOPE_WORD[scope] + ".");
  const save = button("Keep this rule", { icon: "check", kind: "primary", key: "sw-rule-save", control: "swarm_rule", onclick: async () => {
    if (!needPerson()) return;
    save.disabled = true;
    try {
      const out = await api("POST", "/api/projects/" + enc(pid) + "/swarm/rules", Object.assign({ kind, match, scope, days: Number(days.value) || 30,
        threshold: kind === "context_high" && pct.value ? Number(pct.value) : undefined }, signed()));
      closeModal(); say(out.said, "good"); again();
    } catch (e) { save.disabled = false; say("Not kept: " + e.message, "warning"); }
  } });
  openModal("Quiet this kind", h("div", { class: "sw-rule-form" },
    h("p", { class: "small" }, "A rule quiets Needs you items only: the agent's lane stays on the Swarm, and you can undo it any time."),
    h("label", { class: "field" }, "What to quiet ", kindSel), thr,
    segmented("sw-rule-match", matches, match, (x) => { match = x; }, { label: "For which agents" }),
    segmented("sw-rule-scope", [["project", "This project"], ["platform", "Every project"]], scope, (x) => { scope = x; where.textContent = "It holds " + SCOPE_WORD[scope] + "."; }, { label: "Where it holds" }),
    where, h("label", { class: "field small" }, "For ", days, " days (1 to 90)"),
    h("div", { class: "btns" }, save, button("Cancel", { kind: "small", onclick: () => closeModal() }))), { icon: "bell" });
}

async function removeRule(pid, rule, again) {
  if (!needPerson()) return;
  try { const out = await api("POST", "/api/projects/" + enc(pid) + "/swarm/rules/remove", Object.assign({ rule }, signed())); say(out.said, "good"); again(); }
  catch (e) { say("Not removed: " + e.message, "warning"); }
}

function rulesList(pid, v, again) {
  const r = v.rules || {};
  const row = (x) => h("li", { class: "sw-rule", "data-key": "sw-rule:" + x.id }, chip(x.scope === "platform" ? "info" : "neutral", "bell", x.id),
    h("span", null, " " + ((r.kinds || {})[x.kind] || x.kind) + (x.threshold ? " below " + x.threshold + "%" : "") + ", " + (x.match === "any" ? "any agent" : x.match) +
      ", until " + String(x.until).slice(0, 10) + " · " + SCOPE_WORD[x.scope] + " · by " + x.by),
    button("Remove", { icon: "x", kind: "small quiet", key: "sw-rule-rm:" + x.id, control: "swarm_rule_remove", onclick: () => removeRule(pid, x.id, again) }));
  const all = (r.platform || []).concat(r.project || []);
  if (!all.length) return null;
  return h("details", { class: "sw-rules" }, h("summary", null, icon("bell"), " Rules in force: " + (r.said || all.length)),
    h("h4", { class: "sw-known-t" }, "Platform-wide (every project)"), (r.platform || []).length ? h("ul", { class: "plain small" }, r.platform.map(row)) : h("p", { class: "muted small" }, "None."),
    h("h4", { class: "sw-known-t" }, "This project only"), (r.project || []).length ? h("ul", { class: "plain small" }, r.project.map(row)) : h("p", { class: "muted small" }, "None."));
}

function quietedFold(pid, v, again) {
  const q = v.quieted || [];
  if (!q.length) return null;
  return h("details", { class: "sw-quieted" }, h("summary", null, icon("eye"), " Quieted by your rules (" + q.length + ")"),
    h("ul", { class: "plain small" }, q.map((x, i) => h("li", { "data-key": "sw-quiet:" + i }, h("span", null, x.said + " — " + x.quieted.said + " "),
      x.quieted.rule ? button("Undo", { icon: "undo", kind: "small quiet", key: "sw-quiet-undo:" + i, control: "swarm_rule_remove", onclick: () => removeRule(pid, x.quieted.rule, again) }) : null))));
}

export function needsCard(pid, v, again, A) {
  const head = h("header", { class: "card-head" }, h("span", { class: "card-ic" }, icon("alert")), h("h3", { class: "card-t", id: "sw-stuck-h" }, "Needs you"));
  if (!v.stuck.length) {
    return h("section", { class: "card sw-stuck", "data-id": "sw-stuck", "aria-labelledby": "sw-stuck-h" }, head,
      h("p", { class: "sw-ok" }, icon("check-circle"), " Nothing needs you now: every nudge arrived or is still within its time."),
      quietedFold(pid, v, again), rulesList(pid, v, again));
  }
  const boxes = [];
  const picked = () => boxes.filter((b) => b.box.checked).map((b) => b.item);
  const bar = h("div", { class: "btns sw-batch", role: "group", "aria-label": "Act on the items ticked" });
  const paintBar = () => {
    const sel = picked();
    const nudges = sel.filter((x) => String(x.item || "").startsWith("N-"));
    const withFix = sel.filter((x) => x.fix && x.fix.kind === "connect");
    bar.replaceChildren(
      button("Apply " + plural(withFix.length, "fix", "fixes"), { icon: "check", kind: "small primary", key: "sw-batch-fix", control: "swarm_batch", disabled: !withFix.length,
        onclick: () => applyFixes(pid, withFix.map((x) => x.item || x.lane), again) }),
      button("Withdraw " + plural(nudges.length, "nudge"), { icon: "undo", kind: "small", key: "sw-batch-withdraw", control: "swarm_batch", disabled: !nudges.length,
        onclick: () => batch(pid, "withdraw", nudges.map((x) => x.item), again) }),
      button("Snooze " + sel.length + " for a day", { icon: "clock", kind: "small", key: "sw-batch-snooze", control: "swarm_snooze", disabled: !sel.length,
        onclick: () => batch(pid, "snooze", sel.map((x) => x.item || x.lane), again, { hours: 24 }) }));
  };
  const all = h("input", { type: "checkbox", "data-key": "sw-select-all", "aria-label": "Select every item" });
  all.addEventListener("change", () => { boxes.forEach((b) => { b.box.checked = all.checked; }); paintBar(); });
  const items = v.stuck.map((x, i) => {
    const item = v.tracker.find((t) => t.id === x.item) || { id: x.item, key: x.lane };
    const box = h("input", { type: "checkbox", "data-key": "sw-pick-item:" + i, "aria-label": "Select: " + x.said });
    box.addEventListener("change", paintBar);
    boxes.push({ box, item: x });
    return h("li", { class: "sw-stuck-i", "data-key": "sw-stuck:" + i },
      h("label", { class: "check sw-stuck-t" }, box, h("span", null, x.said)),
      h("span", { class: "btns" }, A.fixButton(pid, x.fix, item, again),
        button("Quiet this kind…", { icon: "bell", kind: "small quiet", key: "sw-quiet-kind:" + i, control: "swarm_rule", onclick: () => openRuleForm(pid, x, v, again) }),
        askButton("Why is " + (x.lane || "this agent") + " stuck on this project, and what do I do?", "Ask Rihma", "sw-stuck-ask:" + i)));
  });
  paintBar();
  return h("section", { class: "card sw-stuck", "data-id": "sw-stuck", "aria-labelledby": "sw-stuck-h" }, head,
    h("div", { class: "sw-batch-row" }, h("label", { class: "check small" }, all, h("span", null, " Select all")), bar),
    h("ol", { class: "plain sw-stuck-list" }, items), quietedFold(pid, v, again), rulesList(pid, v, again));
}
