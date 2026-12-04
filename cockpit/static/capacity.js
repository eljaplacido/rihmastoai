/* Capacity (FR-F1, FR-QTA1; kernel/yield_sched.py, kernel/shared_quota.py, GET /api/capacity): on Agent operations,
   the yield scheduler in shadow first. Per lane (project, role, model, work class): verified progress per unit
   spent, the model's reliability from gate verdicts (a 90% band; not measured under five gated runs) and the cells
   it would get beside the ones used, with why. The mode in force says where it comes from (platform-wide, a
   project's own, or the default). IT sets shadow or applied, platform-wide or per project, and the shared quota of a
   resource (a GPU box) the homes on this machine share; both signed. Who holds a shared slot, and since when. */

import { S, h, icon, api, say, button, chip, enc, fill, plural, needPerson, signed, mayAct, openModal, closeModal, AuthError } from "./core.js";
import { openAssistant, send as askRihma } from "./assistant.js";

const SETTERS = ["it"];

function rel(r) {
  if (!r.measured) return chip("nm", "dashed", "not measured: " + r.why);
  return chip(r.mean >= 0.7 ? "good" : r.mean < 0.4 ? "critical" : "warning", null,
    Math.round(r.mean * 100) + "% (" + Math.round(r.low * 100) + "-" + Math.round(r.high * 100) + "%, " + r.trials + " runs)");
}

function laneRow(r) {
  const move = r.proposed > r.used ? chip("good", "arrow-right", r.used + " -> " + r.proposed) : r.proposed < r.used
    ? chip("warning", "arrow-right", r.used + " -> " + r.proposed) : chip("neutral", null, "keep " + r.used);
  return h("tr", null, h("td", null, h("a", { href: "#/p/" + enc(r.project) + "/agentops" }, r.title)), h("td", null, r.role),
    h("td", { class: "mono small" }, r.model), h("td", null, r.yield === null ? chip("nm", "dashed", "not measured") : String(r.yield)),
    h("td", null, rel(r.reliability)), h("td", null, move, h("small", { class: "muted" }, " " + r.why)),
    h("td", null, chip(r.mode === "applied" ? "accent" : "neutral", null, r.mode + " · " + (r.scope === "project" ? "this project" : r.scope === "platform" ? "platform-wide" : "default"))));
}

function modeDialog(d, done, pid) {
  const cur = (pid && (d.setting.projects || {})[pid]) || d.setting.mode;
  const sel = h("select", { class: "w-select", id: "cap-mode", "data-key": "cap-mode" },
    [["shadow", "Shadow: only propose"], ["applied", "Applied: the lane pool takes the proposed size"]].map(([v, l]) =>
      h("option", { value: v, selected: v === cur || null }, l)));
  const scope = h("select", { class: "w-select", id: "cap-scope", "data-key": "cap-scope" }, h("option", { value: "" }, "Platform-wide (every project)"),
    (S.projects || []).filter((p) => !p.factory).map((p) => h("option", { value: p.id, selected: p.id === pid || null }, "Only " + p.title)));
  const go = button("Set it, signed", { icon: "check", kind: "primary", key: "cap-mode-set", "data-control": "capacity_mode", onclick: async () => {
    if (!needPerson()) return;
    go.disabled = true;
    try {
      const out = await api("POST", "/api/capacity/mode", Object.assign({ mode: sel.value }, scope.value ? { project: scope.value } : {}, signed()));
      closeModal(); say(out.said, "good"); done();
    } catch (e) { go.disabled = false; say("Not set: " + e.message, "warning"); }
  } });
  openModal("Shadow or applied", h("div", { class: "pt-form" },
    h("p", { class: "small muted" }, "Pool now: " + d.pool.fixed + " lanes; proposed " + d.pool.proposed + "; never more than " + d.pool.max + " (GF_LANES_MAX). Recorded with the proposal of now."),
    h("label", { for: "cap-mode" }, "Mode"), sel, h("label", { for: "cap-scope" }, "Where"), scope,
    h("div", { class: "btns" }, go, button("Cancel", { kind: "small", onclick: () => closeModal() }))), { icon: "gauge" });
}

function quotaDialog(d, done) {
  const first = (d.quota.resources || [])[0] || {};
  const res = h("input", { id: "cap-res", value: first.resource || "gpu-box", "data-key": "cap-res", maxlength: "40" });
  const slots = h("input", { id: "cap-slots", type: "number", min: "0", max: "64", value: String(first.slots || 2), "data-key": "cap-slots" });
  const folder = h("input", { id: "cap-folder", value: d.quota.configured ? d.quota.folder : "", "data-key": "cap-folder", placeholder: "a folder every home on this machine can write" });
  const go = button("Set it, signed", { icon: "check", kind: "primary", key: "cap-quota-set", "data-control": "capacity_quota", onclick: async () => {
    if (!needPerson()) return;
    go.disabled = true;
    try {
      const out = await api("POST", "/api/capacity/quota", Object.assign({ resource: res.value.trim(), slots: Number(slots.value) },
        folder.value.trim() ? { shared: folder.value.trim() } : {}, signed()));
      closeModal(); say(out.said, "good"); done();
    } catch (e) { go.disabled = false; say("Not set: " + e.message, "warning"); }
  } });
  openModal("Shared quota", h("div", { class: "pt-form" },
    h("p", { class: "small muted" }, "The slots are split fairly by each home's yield, at least one each, so no home starves. 0 slots: no limit."),
    h("label", { for: "cap-res" }, "Resource"), res, h("label", { for: "cap-slots" }, "Slots"), slots, h("label", { for: "cap-folder" }, "Shared folder"), folder,
    h("div", { class: "btns" }, go, button("Cancel", { kind: "small", onclick: () => closeModal() }))), { icon: "server" });
}

function quotaBlock(q) {
  if (!q.configured) return h("p", { class: "small muted", "data-ud": "" }, icon("server"), " " + q.said);
  return h("div", { class: "cap-quota" }, h("p", { class: "small" }, icon("server"), " " + q.said),
    h("ul", { class: "plain small" }, q.resources.map((r) => h("li", null, h("b", null, r.resource + ": "),
      r.taken + " of " + (r.slots || "unlimited") + " slots taken",
      r.holders.length ? " · " + r.holders.map((x) => (x.mine ? "this home" : x.home) + " (" + x.holder + ", " + plural(Math.round(x.for_s / 60), "minute") + ")").join("; ") : ""))));
}

export function capacityPanel(pid) {
  const box = h("section", { class: "card cap", "data-control": "capacity_panel", "aria-labelledby": "cap-h" }, h("p", { class: "muted" }, "Reading the lanes…"));
  const paint = () => api("GET", "/api/capacity").then((d) => {
    const lanes = pid ? d.lanes.filter((r) => r.project === pid) : d.lanes;
    const it = mayAct(SETTERS);
    const own = pid && (d.setting.projects || {})[pid];
    const effMode = own || d.setting.mode;
    const effScope = own ? " · this project" : d.setting.scope === "platform" ? " · platform-wide" : " · default";
    const head = h("header", { class: "card-head" }, h("h3", { class: "card-t", id: "cap-h" }, icon("gauge"), " Capacity"),
      h("span", { class: "card-tools" }, chip(effMode === "applied" ? "accent" : "neutral", null, effMode + effScope),
        button("Shadow or applied", { icon: "sliders", kind: "small", key: "cap-mode-open", "data-control": "capacity_mode", disabled: !it || null,
          tip: it ? null : "IT's setting: switch persona, or ask IT", onclick: () => modeDialog(d, paint, pid) }),
        button("Shared quota", { icon: "server", kind: "small", key: "cap-quota-open", "data-control": "capacity_quota", disabled: !it || null,
          tip: it ? null : "IT's setting", onclick: () => quotaDialog(d, paint) }),
        button("Ask Rihma", { icon: "sparkles", kind: "small", key: "cap-ask", onclick: () => { openAssistant(); askRihma("How is capacity shared?"); } })));
    const table = lanes.length ? h("div", { class: "cap-tbl-wrap" }, h("table", { class: "tbl cap-tbl" }, h("thead", null, h("tr", null, ["Project", "Role", "Model", "Verified per unit spent", "Reliability", "Cells", "Mode"].map((t) => h("th", null, t)))),
      h("tbody", null, lanes.map(laneRow)))) : h("p", { class: "nm-box" }, icon("dashed"), " " + d.line);
    fill(box, head, lanes.length ? h("p", { class: "small", "data-ud": "" }, d.line) : null, table, quotaBlock(d.quota));
  }).catch((e) => { if (!(e instanceof AuthError)) fill(box, h("p", { class: "nm-box" }, icon("alert"), " Capacity could not be read: " + e.message + ".")); });
  paint();
  return box;
}
