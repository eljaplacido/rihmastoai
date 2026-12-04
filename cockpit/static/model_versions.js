/* Model versions: a project's model register (FR-MLO1, FR-MLO3, docs/guides/model-versions.md).

   Read from GET /api/projects/<pid>/model-versions (kernel/model_versions.py): each version with its weights digest,
   datasets pinned by sha256 and their data cards, run record, evaluation report, model card and eval gate; what runs
   in production, what a rollback restores, who may do what, and the drift reading (kernel/model_drift.py). The writes
   are signed by the person and persona in the person chip and the kernel decides whether they stand: Register a
   version (a run record, pasted or as a file), Promote one step when its gate holds, Roll back in one step, Record
   a measurement, and Check for drift, which files a retrain proposal a person decides. */

import { h, fill, icon, chip, button, api, enc, card, act, say, signed, needPerson, mayAct, orList, short } from "./core.js";
import { datum, emptyState } from "./words.js";

const base = (pid) => "/api/projects/" + enc(pid) + "/model-versions";
const NM = "not measured";
const STAGE_TONE = { candidate: "info", staging: "warning", production: "good", superseded: "neutral", rolled_back: "neutral" };
const NEXT = { candidate: "staging", staging: "production" };

function whoMay(list, what) {
  return h("p", { class: "small muted" }, what + " is for " + orList(list || []) + ".");
}

function registerCard(pid, d, again) {
  if (!mayAct(d.registrars)) return card({ title: "Register a version", icon: "upload", id: "mv-register" }, whoMay(d.registrars, "Registering a version"));
  const text = h("textarea", { id: "mv-record", rows: "5", maxlength: "200000", "data-key": "mv:record", "aria-label": "The run record",
    placeholder: "Paste the run record a training run wrote (run/run-record.json, app/run_record.py)" });
  const file = h("input", { type: "file", id: "mv-file", accept: ".json,application/json", "aria-label": "The run record file", "data-key": "mv:file" });
  file.addEventListener("change", () => { const f = file.files && file.files[0]; if (f) f.text().then((t) => { text.value = t; }); });
  const go = button("Register it as a candidate", { icon: "upload", kind: "small primary", key: "mv:register", "data-control": "model_version_register",
    onclick: () => act(go.parentElement, async () => {
      if (!needPerson()) return;
      let record;
      try { record = JSON.parse(text.value); } catch (e) { say("The run record is not JSON: " + e.message, "warning"); text.focus(); return; }
      const out = await api("POST", base(pid) + "/register", Object.assign({ record }, signed()));
      say("Registered version " + out.version + " as a candidate" + (out.gate.holds ? ": its eval gate holds." : ": " + out.gate.why.join("; ")), "good");
      again();
    }) });
  return card({ title: "Register a version", icon: "upload", id: "mv-register",
    info: "Its weights digest, every dataset pinned by sha256 with its data card (source, licence, personal data, retention), the run record (config hash, seed, command), the evaluation and the model card. A dataset without its card is refused." },
  text, file, h("div", { class: "btns" }, go));
}

function promoteButton(pid, d, v, again) {
  const to = NEXT[v.stage];
  if (!to) return null;
  if (!v.gate.holds) return h("p", { class: "small" }, chip("warning", "alert", "Its eval gate does not hold"), " ", v.gate.why.join("; "));
  const who = (d.promoters || {})[to] || [];
  if (!mayAct(who)) return whoMay(who, "Promoting to " + to);
  const reason = h("input", { id: "mv-reason-" + v.version, maxlength: "500", "aria-label": "Why version " + v.version + " goes to " + to,
    placeholder: "Why it goes to " + to });
  const b = button("Promote to " + to, { icon: "arrow-right", kind: "small primary", key: "mv:promote:" + v.version, "data-control": "model_version_promote",
    onclick: () => act(b.parentElement, async () => {
      if (!needPerson()) return;
      if (!reason.value.trim()) { say("Say why it is promoted first.", "warning"); reason.focus(); return; }
      await api("POST", base(pid) + "/" + v.version + "/promote", Object.assign({ to, reason: reason.value.trim() }, signed()));
      say("Version " + v.version + " is in " + to + ".", "good");
      again();
    }) });
  return h("div", { class: "btns" }, reason, b);
}

function measureForm(pid, d, v, again) {
  if (!["staging", "production"].includes(v.stage) || !mayAct(d.measurers)) return null;
  const value = h("input", { id: "mv-value-" + v.version, inputmode: "decimal", maxlength: "20", "aria-label": "The measured value of version " + v.version,
    placeholder: (v.evaluation || {}).metric || "value" });
  const b = button("Record a measurement", { icon: "flask", kind: "small", key: "mv:measure:" + v.version, "data-control": "model_version_measure",
    onclick: () => act(b.parentElement, async () => {
      if (!needPerson()) return;
      const n = Number(value.value);
      if (!value.value.trim() || Number.isNaN(n)) { say("Give the measured value as a number.", "warning"); value.focus(); return; }
      await api("POST", base(pid) + "/" + v.version + "/measure", Object.assign({ value: n, source: "recorded in the cockpit" }, signed()));
      say("Recorded " + n + " for version " + v.version + ".", "good");
      again();
    }) });
  return h("div", { class: "btns" }, value, b);
}

function versionRow(pid, d, v, again) {
  const ev = v.evaluation || {};
  const value = v.gate.value === null || v.gate.value === undefined ? NM : String(v.gate.value);
  return h("li", { class: "ak-row", "data-key": "mv:" + v.version, "data-stage": v.stage },
    h("div", { class: "ak-head" }, h("b", null, "Version " + v.version), " ", chip(STAGE_TONE[v.stage] || "neutral", null, v.stage.replace("_", " ")), " ",
      chip(v.gate.holds ? "good" : "warning", v.gate.holds ? "check" : "alert", v.gate.holds ? "gate holds" : "gate does not hold")),
    h("p", { class: "small" }, (ev.metric || "metric") + " " + value + " against " + (ev.threshold === null || ev.threshold === undefined ? NM : ev.threshold)
      + " · holdout " + (ev.holdout || NM) + " · base " + v.base_model + " · weights " + short(v.weights_sha256)),
    h("p", { class: "small muted" }, "Datasets: " + (v.datasets || []).map((x) => x.name + " " + short(x.sha256) + " (" + x.card.licence
      + (x.card.personal_data ? ", personal data" : "") + ")").join(", ") + " · seed " + (v.run || {}).seed + " · " + ((v.run || {}).command || "")),
    h("details", null, h("summary", null, "Model card"), h("p", { class: "small" }, datum(v.model_card))),
    promoteButton(pid, d, v, again), measureForm(pid, d, v, again));
}

function productionCard(pid, d, again) {
  const drift = d.drift || {};
  const rows = [];
  rows.push(h("p", null, d.production ? "Version " + d.production + " runs in production." : "No version runs in production yet."));
  rows.push(h("p", { class: "small", "data-key": "mv:drift" }, chip(drift.drifting ? "critical" : drift.measured ? "good" : "nm", null,
    drift.drifting ? "drifts" : drift.measured ? "holds" : NM), " ", drift.why || ""));
  const btns = h("div", { class: "btns" });
  if (d.rollback_to && mayAct(d.rollers)) {
    const rb = button("Roll back to version " + d.rollback_to, { icon: "undo", kind: "small", key: "mv:rollback", "data-control": "model_version_rollback",
      onclick: () => act(btns, async () => {
        if (!needPerson()) return;
        const out = await api("POST", base(pid) + "/rollback", Object.assign({ reason: "rolled back from the cockpit: version " + d.production + " is withdrawn" }, signed()));
        say("Rolled back from version " + out.from + " to " + out.to + ".", "good");
        again();
      }) });
    btns.append(rb);
  }
  if (d.production && mayAct(d.checkers)) {
    const dc = button("Check for drift", { icon: "pulse", kind: "small", key: "mv:drift-check", "data-control": "model_drift_check",
      onclick: () => act(btns, async () => {
        if (!needPerson()) return;
        const out = await api("POST", base(pid) + "/drift-check", signed());
        say(out.card ? "It drifts: retrain proposal " + out.card + " waits on a decision in the Inbox." : out.why, out.card ? "warning" : "good");
        again();
      }) });
    btns.append(dc);
  }
  rows.push(btns);
  return card({ title: "In production", icon: "server", id: "mv-prod",
    info: "A rollback puts the previous production version back in one step. A drift check reads the re-measurements and end-user feedback; when it drifts it files a retrain proposal a person decides. Nothing retrains on its own." }, ...rows);
}

function body(pid, d, again) {
  const list = d.versions.length
    ? h("ul", { class: "ak-list", "data-control": "model_versions_list" }, d.versions.map((v) => versionRow(pid, d, v, again)))
    : h("div", { "data-control": "model_versions_list" }, emptyState("model_versions", null, { icon: "brain",
      what: "No model version is registered yet.", how: "Run the training template's python -m app.run_record, then register run/run-record.json here or with rihmasto model-version register." }));
  return [productionCard(pid, d, again), card({ title: "Versions", icon: "layers", id: "mv-list" }, list), registerCard(pid, d, again)];
}

export function render(p) {
  const pid = p.meta.id;
  const holder = h("div", { class: "mv-view" }, h("p", { class: "muted", "aria-busy": "true" }, "Reading the model versions…"));
  const again = () => api("GET", base(pid)).then((d) => fill(holder, ...body(pid, d, again)))
    .catch((e) => fill(holder, h("div", { class: "note critical" }, icon("alert"), h("span", null, "Model versions could not be read: " + e.message))));
  const root = h("div", null, h("div", { class: "q" }, h("h2", { class: "view-h", tabindex: "-1" }, "Model versions"),
    h("p", null, "Each trained version with what makes it reproducible and judgeable. A person promotes it one step at a time, only when its eval gate holds, and can roll back in one step.")), holder);
  again();
  return root;
}
