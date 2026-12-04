/* A team's own settings (kernel/team_settings.py, D-0029, FR-TM8), on Settings > Teams when there is more than one team or
   person. One team chooser; the team's enforcement levels per environment and check family (or a preset), the model per
   role (builder, verifier, assistant) chosen among the models this machine already knows, and the default paved road per
   environment. Every value says where it comes from: "from the team", "all teams" or the shipped default, and the team's
   projects that override it are named. A change shows its preview first, then is signed and recorded; Undo puts the
   earlier settings back. A person working alone with one team never sees this card (FR-TM7). Ask Rihma does the same by
   rule (kernel/team_settings_chat.py). */

import { h, fill, icon, chip, api, enc, card, button, say, signed, needPerson, act, ago, AuthError, mayAct, PROPOSALS } from "./core.js";
import { pick, datum } from "./words.js";

const ROW = { display: "flex", flexWrap: "wrap", alignItems: "center", gap: "6px 8px", margin: "6px 0" };
const LABEL = { flex: "1 1 160px", minWidth: "0", margin: "0" };
const SELECT = { flex: "0 1 220px", minWidth: "0", maxWidth: "100%", width: "auto" };
const LEVEL_WORD = { off: "Off", advise: "Advise", require_review: "Review required", enforce: "Enforce" };
const ENV_WORD = { dev: "Development", test: "Testing", prod: "Production" };

const failed = (holder) => (e) => { if (!(e instanceof AuthError)) fill(holder, h("p", { class: "note warning" }, icon("alert"), h("span", null, e.message))); };
const fromChip = (from) => chip(from === "from the team" ? "accent" : from === "overrides the team" ? "warning" : "neutral",
  from === "from the team" ? "users" : "layers", from, { "data-key": "tss-from" });

function option(value, label, chosen) { return h("option", { value, selected: value === chosen || null }, label); }

function levelSelect(c, own, may) {
  const label = ENV_WORD[c.env] + ", " + c.family;
  return h("select", { "aria-label": label, "data-key": "tss-level:" + c.env + ":" + c.family, "data-env": c.env, "data-family": c.family,
    style: SELECT, disabled: !may || null },
  [option("inherit", pick("As all teams", "Inherit"), own ? null : "inherit")].concat(
    Object.keys(LEVEL_WORD).map((lv) => option(lv, LEVEL_WORD[lv], own))));
}

function levelsBlock(v, may) {
  const own = (v.settings.enforcement || {}).levels || {};
  const preset = h("select", { "aria-label": pick("Start from a preset", "Preset"), "data-key": "tss-preset", style: SELECT, disabled: !may || null },
    [option("", pick("No preset: the cells below", "No preset"), "")].concat(v.meta.presets.map((p) => option(p.id, p.label, ""))));
  const rows = v.cells.map((c) => h("div", { style: ROW, class: "tss-cell" },
    h("span", { style: LABEL }, ENV_WORD[c.env] + " · " + c.family), levelSelect(c, (own[c.env] || {})[c.family], may),
    h("span", { class: "small muted" }, LEVEL_WORD[c.level] + " now, "), fromChip(c.from)));
  return { preset, node: h("details", { class: "as-more tss-levels", open: true },
    h("summary", null, pick("Enforcement levels for the team's projects", "Enforcement levels")),
    h("div", { style: ROW }, h("span", { style: LABEL }, pick("Use a preset", "Preset")), preset), rows) };
}

function modelsBlock(v, may) {
  const own = v.settings.models || {};
  const rows = v.models.map((m) => {
    const chosen = own[m.role] ? own[m.role].model + "@" + own[m.role].endpoint : "inherit";
    const sel = h("select", { "aria-label": "Model of the " + m.role, "data-key": "tss-model:" + m.role, "data-role": m.role, style: SELECT, disabled: !may || null },
      [option("inherit", pick("This machine's", "Inherit"), chosen)].concat(v.model_choices.map((c) => option(c.id, c.model + " at " + c.endpoint, chosen))));
    return h("div", { style: ROW, class: "tss-model" }, h("span", { style: LABEL, tip: m.purpose }, m.role), sel,
      h("span", { class: "small muted" }, (m.model || "none") + " now, "), fromChip(m.from));
  });
  return h("details", { class: "as-more tss-models" }, h("summary", null, pick("Model per role for the team's projects", "Models per role")),
    h("p", { class: "small muted" }, "A team chooses among the models this machine already knows (add one in Models setup). The builder and the verifier of "
      + "its projects' cells and Ask Rihma use it; intake and the factory's own work keep this machine's."), rows);
}

function roadsBlock(v, may) {
  const own = v.settings.roads || {};
  const rows = v.roads.map((r) => {
    const sel = h("select", { "aria-label": "Default road in " + r.env, "data-key": "tss-road:" + r.env, "data-env": r.env, style: SELECT, disabled: !may || null },
      [option("inherit", pick("The project's own, else its maturity's", "Inherit"), own[r.env] || "inherit")]
        .concat(v.road_choices.filter((c) => !c.environments || c.environments.includes(r.env)).map((c) => option(c.id, c.id, own[r.env]))));
    return h("div", { style: ROW, class: "tss-road" }, h("span", { style: LABEL }, r.env), sel, fromChip(r.from));
  });
  return h("details", { class: "as-more tss-roads" }, h("summary", null, pick("Default paved road per environment", "Default roads")), rows);
}

function overrides(v) {
  if (!v.overriding.length) return null;
  return h("p", { class: "small", "data-key": "tss-overrides" }, icon("alert"), " ", pick("These projects set some of it themselves, so the team's value does not reach those: ", "Overridden by: "),
    v.overriding.map((o, i) => h("span", null, i ? "; " : "", datum(o.title), " (" + (o.cells.join(", ") || (o.road ? "its road" : "its reviewers")) + ")")));
}

/* The change the form holds now: every cell, role and road, "inherit" giving it back to the layer below. */
function formChange(root, preset) {
  const levels = {};
  root.querySelectorAll("select[data-family]").forEach((s) => { (levels[s.dataset.env] = levels[s.dataset.env] || {})[s.dataset.family] = s.value; });
  const models = {};
  root.querySelectorAll("select[data-role]").forEach((s) => { models[s.dataset.role] = s.value; });
  const roads = {};
  root.querySelectorAll(".tss-road select").forEach((s) => { roads[s.dataset.env] = s.value; });
  return { enforcement: Object.assign({ levels }, preset.value ? { preset: preset.value, levels: {} } : {}), models, roads };
}

function historyRows(v) {
  const rows = (v.history || []).slice(0, 5);
  return rows.length ? h("details", { class: "as-more" }, h("summary", null, rows.length + " recorded"),
    h("ul", { class: "plain small" }, rows.map((x) => h("li", null, ago(x.at) + ", " + (x.by || "a person") + ": "
      + (x.kind === "team_settings_undone" ? "undid the last change" : (x.changes || []).length + " setting(s) changed"))))) : null;
}

function draw(holder, v, again) {
  const may = mayAct(v.setters);
  const lv = levelsBlock(v, may);
  const reason = h("input", { "data-key": "tss-reason", maxlength: "300", autocomplete: "off", placeholder: pick("Why (needed when a level is loosened)", "Reason"),
    "aria-label": "Reason", disabled: !may || null, style: { flex: "1 1 220px", minWidth: "0" } });
  const out = h("div", { class: "tm-out", role: "status", "aria-live": "polite", "data-key": "tss-preview" });
  const body = h("div", { class: "tss-form" }, lv.node, modelsBlock(v, may), roadsBlock(v, may));
  let shown = null;
  const save = button(pick("Save the team's settings", "Save"), { icon: "check", kind: "small primary", key: "tss-save", "data-control": "team_settings_set", disabled: !may || null,
    onclick: () => act(save.parentNode, async () => {
      if (!needPerson()) return;
      const change = formChange(body, lv.preset);
      const asked = JSON.stringify(change);
      if (shown !== asked) {
        const r = await api("POST", "/api/teams/" + enc(v.team.id) + "/settings/preview", Object.assign({}, change, signed()));
        fill(out, h("ul", { class: "plain tm-lines" }, r.lines.map((l) => h("li", null, icon("arrow-right"), " ", datum(l)))));
        if (!r.changes.length) { shown = null; return; }
        shown = asked;
        save.querySelector(".lbl").textContent = pick("Make this change", "Confirm");
        say(pick("Here is what changes for the team's projects. Press again to make it.", "Preview shown: confirm to save."), "info");
        return;
      }
      const res = await api("POST", "/api/teams/" + enc(v.team.id) + "/settings", Object.assign({ reason: reason.value.trim() }, change, signed()));
      shown = null;
      say(res.lines.join(" ") + " Signed and recorded; Undo puts it back.", "good");
      await again(v.team.id);
    }) });
  body.addEventListener("change", () => { shown = null; if (save.isConnected) save.querySelector(".lbl").textContent = pick("Save the team's settings", "Save"); });
  const undo = button(pick("Undo the last change", "Undo"), { icon: "undo", kind: "small quiet", key: "tss-undo", "data-control": "team_settings_undo",
    disabled: (!may || !(v.history || []).length) || null,
    onclick: () => act(undo.parentNode, async () => {
      if (!needPerson()) return;
      const r = await api("POST", "/api/teams/" + enc(v.team.id) + "/settings/undo", signed());
      say(r.lines.join(" "), "good");
      await again(v.team.id);
    }) });
  fill(holder, h("p", { class: "small" }, pick("For the ", "Applies to the "), String(v.projects.length), pick(" projects of ", " projects of "), h("b", null, datum(v.team.name)),
    pick(". A project's own setting still wins; what the team leaves alone comes from all teams or the shipped default.",
      ". Resolution: project, then team, then all teams, then the shipped default.")),
  overrides(v), body, h("div", { style: ROW }, reason, save, undo), out,
  may ? null : h("p", { class: "muted small" }, icon("user"), " IT changes a team's settings."), historyRows(v));
}

/* The card: a team chooser, and the chosen team's settings. ``teams`` is GET /api/teams. */
export function teamSettingsCard(teams) {
  const inner = h("div", { class: "tss-body" }, h("span", { class: "muted small" }, "Reading the team's settings…"));
  const chooser = h("select", { id: "tss-team", "data-key": "tss-team", "aria-label": pick("The team whose settings to see", "Team"), style: SELECT },
    teams.teams.map((t) => h("option", { value: t.id }, t.name)));
  const again = (tid) => api("GET", "/api/teams/" + enc(tid) + "/settings").then((v) => {
    if (v.solo) { fill(inner, h("p", { class: "small muted" }, v.solo_says)); return; }
    draw(inner, v, again);
  }).catch(failed(inner));
  chooser.addEventListener("change", () => again(chooser.value));
  if (teams.teams.length) again(teams.teams[0].id);
  return h("div", { class: "tss-holder", "data-control": "team_settings" }, card({ title: pick("Team settings", "Team settings"), icon: "sliders", id: "set-team-settings",
    info: "What a team sets for all its projects: enforcement levels, the model per role and the default road per environment. A project's own setting wins; "
      + "the rest comes from all teams or the shipped default. Standing approval rules stay one for every team." },
  h("div", { style: ROW }, h("label", { for: "tss-team", style: LABEL }, pick("Team", "Team")), chooser), inner));
}

/* The Team settings card in its own slot of the Settings page (CO-12, FR-TSL1): it reads /api/teams itself and draws
   the card once there is more than one team or person; working alone there is no team layer, so nothing (FR-TM7). */
export function teamOwnSettingsSlot() {
  const slot = h("div", { class: "tss-slot", "data-key": "tss-slot", style: { display: "contents" } });
  const paint = () => api("GET", "/api/teams").then((d) => fill(slot, d.solo ? null : teamSettingsCard(d))).catch(failed(slot));
  const onChange = () => {
    if (!slot.isConnected) { window.removeEventListener("rihma:teams-changed", onChange); return; }
    paint();
  };
  window.addEventListener("rihma:teams-changed", onChange);
  paint();
  return slot;
}

// -- Ask Rihma's proposals: the same signed routes a click calls ---------------------------------------------------

Object.assign(PROPOSALS, {
  team_settings_set: { words: ["Change the team's settings", "sliders"],
    describe: (a) => ["Change " + (a.team_name || a.team) + "'s settings" + (a.reason ? ". Reason: " + a.reason : "")],
    call: (a) => api("POST", "/api/teams/" + enc(a.team) + "/settings", Object.assign({ enforcement: a.enforcement, models: a.models, roads: a.roads,
      reason: a.reason || "" }, signed())) },
  team_settings_undo: { words: ["Undo the team's settings change", "undo"],
    describe: (a) => ["Undo the last change of " + (a.team_name || a.team) + "'s settings"],
    call: (a) => api("POST", "/api/teams/" + enc(a.team) + "/settings/undo", signed()) },
});
