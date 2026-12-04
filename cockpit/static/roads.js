/* Paved roads (kernel/road_settings.py, FR-GCP1): Settings shows every road, ready or exactly what is
   missing, and IT configures a Google Cloud road there (a Cloud Run service, or a Cloud Run job Cloud
   Scheduler runs); a project's Releases view shows where each environment of its plan deploys, a scheduled
   job's last executions, and lets IT choose the road, the workload and the schedule. Settings also lists the
   kinds of systems a capability can reach, the Google Drive connector among them (FR-GDR1). Every write is
   signed with the person and persona; secrets are named, never given. */

import { S, mayAct, h, fill, icon, chip, api, act, say, signed, needPerson, enc, button, card, openModal, closeModal, segmented, empty, link } from "./core.js";
import { pick } from "./words.js";
import { openAssistant, send as askRihma } from "./assistant.js";
import { browseButtons } from "./picker.js";
import { holdsLines } from "./governance_holds.js";

const KIND = { "local-process": "Local process", docker: "Docker", "azure-containerapps": "Azure Container Apps", "gcp-cloudrun": "Google Cloud Run" };

function openMissingModal(r, pid) {
  const title = (r.environment || r.name || "Deployment target") + ": what is missing";
  const items = r.missing || [];
  const body = h("div", { class: "au-body" },
    h("p", null, "This target cannot deploy automatically until the following " + (items.length === 1 ? "item is" : "items are") + " configured:"),
    h("ul", { class: "road-missing", "data-ud": "" }, items.map((m) => h("li", null, m))),
    h("p", { class: "muted small" }, "Local runs and previews still work in Console while cloud deployment waits on these settings."),
    h("div", { class: "btns" },
      h("a", { class: "btn small primary", href: "#/settings", onclick: () => closeModal() }, icon("settings"), "Configure in Settings"),
      pid ? h("a", { class: "btn small", href: link(pid, "console"), onclick: () => closeModal() }, icon("terminal"), "Open Console") : null,
      button("Ask Rihma how to fix", { icon: "sparkles", kind: "small", key: "road-ask-missing", onclick: () => {
        closeModal();
        openAssistant();
        askRihma("[UI focus · Releases] Deployment target '" + (r.environment || r.name || "road")
          + "' says missing: " + items.join("; ") + ". Explain what this means for this project and the simplest way to resolve it or test locally first.");
      } })));
  openModal(title, body, { icon: "alert" });
}

function readyChip(r, pid) {
  if (r.ready) return chip("good", "check-circle", "Ready");
  const label = r.missing.length === 1 ? "1 thing missing" : r.missing.length + " things missing";
  return h("button", { type: "button", class: "chip warning chip-btn", "data-key": "road-missing:" + (r.environment || r.name || "road"),
    "aria-label": label + " — click for details", tip: "Click to see what is missing and how to resolve it",
    onclick: () => openMissingModal(r, pid) }, icon("alert"), h("span", null, label));
}

function missingList(items, id) {
  if (!items || !items.length) return null;
  return h("ul", { class: "road-missing small", id: id || null, "data-ud": "" }, items.map((m) => h("li", null, m)));   // the kernel's own lines (kernel/roads.py)
}

function cloudrunLine(c) {
  if (!c) return null;
  const s = c.schedule;
  const where = c.project_id || Object.values(c.projects || {}).join(", ");
  return h("div", { class: "sig-m" }, h("span", { class: "mono" }, where || "no project"), h("span", null, c.region || "no region"),
    h("span", null, c.workload === "job" ? "a scheduled job" : "a service"),
    s ? h("span", { class: "mono" }, s.cron + " " + (s.time_zone || "")) : null,
    c.runtime_service_account ? h("span", { class: "mono" }, "runs as " + c.runtime_service_account) : null);
}

function roadRow(r) {
  return h("li", { class: "road-row", "data-key": "road:" + r.name },
    h("span", { class: "cat-ic" }, icon(r.kind === "gcp-cloudrun" ? "globe" : r.kind === "docker" ? "package" : "server")),
    h("div", { class: "sig-b" }, h("b", null, r.name + " "), h("span", { class: "muted small" }, KIND[r.kind] || r.kind || "unknown kind"),
      h("div", { class: "sig-m" }, h("span", null, (r.environments || []).join(", ")), r.owner ? h("span", null, r.owner) : null,
        r.builtin ? h("span", null, "built in") : null, r.secrets.length ? h("span", null, "secrets by name: " + r.secrets.join(", ")) : null),
      cloudrunLine(r.cloudrun), missingList(r.missing)),
    readyChip(r));
}

// -- Settings: the roads, and a form for a Google Cloud road ----------------------------------------------

function field(id, label, value, opts) {
  const o = opts || {};
  const input = h(o.area ? "textarea" : "input", { id, maxlength: o.max || "300", autocomplete: "off", spellcheck: "false",
    placeholder: o.placeholder || "", rows: o.area ? "3" : null });
  input.value = value || "";
  return { el: h("div", { class: "field" }, h("label", { for: id }, label), input, o.hint ? h("small", { class: "muted" }, o.hint) : null), input };
}

function secretsOf(text) {
  return text.split("\n").map((l) => l.trim()).filter(Boolean).map((l) => {
    const i = l.indexOf("=");
    return { name: l.slice(0, i).trim(), ref: l.slice(i + 1).trim() };
  });
}

function gcpForm(onSaved) {
  const f = {
    name: field("gcp-name", "The road's name", "gcp-cloudrun"),
    test: field("gcp-test", "Google Cloud project for the test environment (staging)", "", { placeholder: "example-test-123" }),
    prod: field("gcp-prod", "Google Cloud project for production", "", { placeholder: "example-prod-123" }),
    region: field("gcp-region", "Region", "europe-north1"),
    repo: field("gcp-repo", "Artifact Registry repository", "", { placeholder: "europe-north1-docker.pkg.dev/example-build-123/rihmasto" }),
    who: field("gcp-who", "The service account Rihmasto deploys as (impersonated), or a workload identity file", "",
      { placeholder: "deployer@example-prod-123.iam.gserviceaccount.com" }),
    runtime: field("gcp-runtime", "The service account the product runs as (share the Drive folder with it)", "",
      { placeholder: "runtime@example-prod-123.iam.gserviceaccount.com" }),
    cron: field("gcp-cron", "Schedule (cron: minute hour day month weekday)", "0 6 * * *"),
    tz: field("gcp-tz", "Time zone", "Europe/Helsinki"),
    retries: field("gcp-retries", "Retries when a run fails (0 to 5)", "1"),
    sched: field("gcp-sched", "The service account Cloud Scheduler runs the job as", "", { placeholder: "scheduler@example-prod-123.iam.gserviceaccount.com" }),
    egress: field("gcp-egress", "Egress rule IT keeps (shown at the deploy gate)", "Google APIs only, through IT's VPC"),
    connector: field("gcp-connector", "VPC connector (optional; egress then goes through it)", "", { placeholder: "rihmasto-connector" }),
    secrets: field("gcp-secrets", "Secrets from Secret Manager, by name: one NAME=sm:secret:version per line", "",
      { area: true, max: "2000", placeholder: "MODEL_API_KEY=sm:model-api-key:latest", hint: "Never a value: the name of the secret in Secret Manager." }),
  };
  let how = "service_account";
  let workload = "job";
  const job = h("div", { class: "np-part" }, h("div", { class: "row2" }, f.cron.el, f.tz.el), h("div", { class: "row2" }, f.retries.el, f.sched.el));
  const show = () => { job.hidden = workload !== "job"; };
  // A workload identity file is a file on the cockpit's machine: typed, or chosen by browsing (picker.js, FR-PICK1).
  const whoFile = browseButtons({ kind: "file", name: "the workload identity file", title: "Choose the workload identity file",
    start: () => f.who.input.value.trim(), onPick: (p) => { f.who.input.value = p; } });
  whoFile.hidden = true;
  f.who.el.append(whoFile);
  const whoSeg = segmented("gcp-how", [["service_account", "A service account"], ["credential_file", "A workload identity file"], ["ambient", "This host's own login"]],
    how, (v) => { how = v; f.who.input.disabled = v === "ambient"; whoFile.hidden = v !== "credential_file"; }, { label: "How Rihmasto deploys" });
  const wlSeg = segmented("gcp-workload", [["job", "A scheduled job"], ["service", "A service (HTTP)"]], workload, (v) => { workload = v; show(); },
    { label: "What runs" });
  const mats = ["pilot", "production"].map((m) => h("label", { class: "chk", for: "gcp-m-" + m }, h("input", { type: "checkbox", id: "gcp-m-" + m, checked: true }), " " + m));
  show();
  const form = h("form", { class: "np-form", novalidate: true },
    h("p", { class: "note" }, icon("shield"), h("span", null, "Written to paved_roads.json, checked whole first; the factory's ledger records who configured it. "
      + "Deploys run only while gcloud is signed in on this host; until then the road says what is missing.")),
    f.name.el, h("div", { class: "row2" }, f.test.el, f.prod.el), h("div", { class: "row2" }, f.region.el, f.repo.el),
    h("div", { class: "field" }, h("label", null, "How Rihmasto deploys"), whoSeg), f.who.el, f.runtime.el,
    h("div", { class: "field" }, h("label", null, "What runs"), wlSeg), job,
    h("div", { class: "row2" }, f.egress.el, f.connector.el), f.secrets.el,
    h("div", { class: "field" }, h("label", null, "Maturities this road serves"), h("div", { class: "btns" }, mats)),
    h("div", { class: "btns" }, h("button", { type: "submit", class: "btn primary", "data-control": "configure_gcp_road", "data-key": "gcp-save" }, icon("check"), "Save the road")));
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    if (!needPerson()) return;
    const v = (k) => f[k].input.value.trim();
    const road = { kind: "gcp-cloudrun", configured: true, environments: ["staging", "production"],
      projects: { staging: v("test"), production: v("prod") }, region: v("region"), repository: v("repo"),
      deployer: how === "ambient" ? { ambient: true } : { [how]: v("who") }, runtime_service_account: v("runtime"), workload,
      network: Object.assign({ ingress: "internal" }, v("connector") ? { egress: "private-ranges-only", vpc_connector: v("connector") } : {}),
      rules: { region: v("region"), egress: v("egress") }, secrets: secretsOf(f.secrets.input.value) };
    if (workload === "job") road.schedule = { cron: v("cron"), time_zone: v("tz"), retries: Number(v("retries") || 0), service_account: v("sched") };
    const maturity = ["pilot", "production"].filter((m) => document.getElementById("gcp-m-" + m).checked);
    act(form, async () => {
      const out = await api("PUT", "/api/roads/" + enc(v("name")), Object.assign({ road, maturity }, signed()));
      closeModal();
      say("The road " + out.road.name + " is configured" + (out.road.ready ? " and ready." : ". Still missing: " + out.road.missing.join("; ")), out.road.ready ? "good" : "warning");
      await onSaved();
    });
  });
  return form;
}

export function roadsCard() {
  const box = h("div", { class: "roads-box", "data-key": "set:roads" });
  loadRoads(box);
  return box;
}

async function loadRoads(box) {
  let v;
  try { v = await api("GET", "/api/roads"); } catch (e) {
    fill(box, card({ title: "Paved roads", icon: "server" }, h("p", { class: "muted" }, "The roads could not be read: " + e.message)));
    return;
  }
  const may = mayAct(v.deciders || []);
  const tool = may ? button("Configure a Google Cloud road", { icon: "plus", kind: "small primary", "data-control": "configure_gcp_road", key: "road-gcp-new",
    onclick: () => openModal("A Google Cloud road", gcpForm(() => loadRoads(box)), { icon: "globe", wide: true }) })
    : h("span", { class: "muted small" }, icon("user"), " IT configures the roads.");
  fill(box, card({ title: "Paved roads", icon: "server", id: "set-roads", cls: "roads-card", tools: [tool],
    info: "A product deploys only to a road IT configured: a test environment first, then production through IT's deploy gate. A road that is not ready says exactly what is missing." },
  h("p", { class: "note" }, icon("info"), h("span", null, "Kept in ", h("span", { class: "mono" }, v.source), (v.exists ? "" : " (not written yet)")
    + ". Other kinds are edited in that file; see docs/guides/deploying.md.")),
  v.problems.length ? h("p", { class: "note warning" }, icon("alert"), h("span", null, v.problems.join("; "))) : null,
  h("ul", { class: "road-list", "data-control": "paved_roads" }, v.roads.map(roadRow))));
}

// -- Settings: the kinds of systems a capability can reach -----------------------------------------------

export function integrationsCard() {
  const box = h("div", { class: "kinds-box", "data-key": "set:kinds" });
  api("GET", "/api/integration-kinds").then((v) => {
    const g = v.gdrive;
    fill(box, card({ title: "Integrations a capability can reach", icon: "plug", id: "set-kinds",
      info: "A capability declares each system it reads or writes in its plan; IT binds it to the real system on the paved road and approves it. Credentials are named, never held." },
    h("div", { class: "drive-card", "data-control": "drive_connector", "data-key": "kind:gdrive" },
      h("b", null, "Google Drive "), h("span", { class: "muted small" }, "list new files in a folder, download one, upload a result"),
      h("dl", { class: "kv" },
        h("div", null, h("dt", null, "The product imports"), h("dd", { class: "mono" }, g.client)),
        h("div", null, h("dt", null, "Scopes"), h("dd", null, "read: " + g.scopes.read.map((s) => s.split("/").pop()).join(", ")
          + "; read-write: " + g.scopes["read-write"].map((s) => s.split("/").pop()).join(", "))),
        h("div", { class: "wide" }, h("dt", null, "Credentials, by name"), h("dd", { "data-ud": "" }, g.credentials.join("; ")))),
      h("p", { class: "muted small" }, "On Google Cloud, share the folder with the road's runtime service account; no key is needed. Guide: " + g.guide + ".")),
    h("ul", { class: "kinds-list", "data-ud": "" }, v.kinds.map((k) => h("li", { "data-key": "kind:" + k.kind },
      h("b", null, k.kind), " ", h("span", { class: "muted small" }, k.family + " · via " + k.via.join(", ") + " · "
        + (k.client ? "the product imports " + k.client : k.connector)))))));
  }).catch((e) => fill(box, card({ title: "Integrations a capability can reach", icon: "plug" }, h("p", { class: "muted" }, "Not read: " + e.message))));
  return box;
}

// -- a project's Releases view: where it deploys ------------------------------------------------------------

function chooseForm(pid, v, onSaved) {
  const roads = v.roads.length ? v.roads : [];
  const pick = h("select", { id: "rd-road", "aria-label": "The paved road" }, roads.map((r) => h("option", { value: r.name, selected: r.name === v.chosen || null }, r.name + " (" + (KIND[r.kind] || r.kind) + ")")));
  const own = v.cloudrun || {};
  let workload = own.workload || "job";
  const cron = field("rd-cron", "Schedule (cron)", (own.schedule || {}).cron || "0 6 * * *");
  const tz = field("rd-tz", "Time zone", (own.schedule || {}).time_zone || "Europe/Helsinki");
  const retries = field("rd-retries", "Retries (0 to 5)", String((own.schedule || {}).retries ?? 1));
  const sched = field("rd-sched", "Cloud Scheduler's service account", (own.schedule || {}).service_account || "");
  const part = h("div", { class: "np-part" }, h("div", { class: "row2" }, cron.el, tz.el), h("div", { class: "row2" }, retries.el, sched.el));
  const seg = segmented("rd-workload", [["job", "A scheduled job"], ["service", "A service (HTTP)"]], workload, (x) => { workload = x; part.hidden = x !== "job"; }, { label: "What runs" });
  const gcpPart = h("div", null, h("div", { class: "field" }, h("label", null, "What runs"), seg), part);
  const kindOf = () => (roads.find((r) => r.name === pick.value) || {}).kind;
  const show = () => { gcpPart.hidden = kindOf() !== "gcp-cloudrun"; part.hidden = workload !== "job"; };
  pick.addEventListener("change", show);
  show();
  const form = h("form", { class: "np-form", novalidate: true },
    h("div", { class: "field" }, h("label", { for: "rd-road" }, "The paved road"), pick), gcpPart,
    h("div", { class: "btns" }, h("button", { type: "submit", class: "btn primary", "data-control": "choose_road", "data-key": "rd-save" }, icon("check"), "Choose")));
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    if (!needPerson()) return;
    const body = Object.assign({ road: pick.value }, signed());
    if (kindOf() === "gcp-cloudrun") {
      body.workload = workload;
      if (workload === "job") body.schedule = { cron: cron.input.value.trim(), time_zone: tz.input.value.trim(), retries: Number(retries.input.value || 0), service_account: sched.input.value.trim() };
    }
    act(form, async () => {
      await api("PUT", "/api/projects/" + enc(pid) + "/road", body);
      closeModal();
      say("This project now deploys on " + body.road + ".", "good");
      await onSaved();
    });
  });
  return form;
}

function jobStatus(js) {
  if (!js) return null;
  const tone = js.verdict === "passed" ? ["good", "check-circle"] : js.verdict === "failed" ? ["critical", "x-circle"] : ["nm", "dashed"];
  return h("div", { class: "rel-ho" }, h("div", { class: "rs-h" }, icon("clock"), h("b", null, "The job's last executions "), chip(tone[0], tone[1], js.verdict),
    h("span", { class: "muted small" }, (js.health && js.health.reason) || "", js.at ? " · read " + js.at : "")),
  (js.executions || []).length ? h("ul", { class: "road-missing small" }, js.executions.map((x) => h("li", null, (x.name || "?") + ": " + x.state + (x.started ? " at " + x.started : "")))) : null);
}

// The rail from real records (kernel/deploy_rail.py, FR-ITR1): each stop's state and what it rests on; not measured
// is drawn dashed, never as fine. The fixed drawing below stays only for a cockpit that sends no rail.
const RAIL = { ok: ["good", "good", "check-circle", "OK"], look: ["warn", "warning", "alert", "Look"],
  failing: ["warn", "critical", "x-circle", "Failing"], not_measured: ["idle", "nm", "dashed", "Not measured"],
  idle: ["idle", "neutral", "clock", "Not set up"] };
function realRail(rail) {
  return h("div", { class: "pipe-rail", "data-key": "deploy-rail" }, rail.stops.map((s, i) => {
    const t = RAIL[s.state] || RAIL.not_measured;
    return h("a", { class: "rail-stop st-" + t[0], href: s.href, "data-key": "rail:" + s.key, "data-control": "deploy_rail_stop",
      "data-state": s.state }, h("span", { class: "rail-dot" }, String(i + 1)), h("b", null, s.label), chip(t[1], t[2], t[3]),
    h("span", { class: "muted small", "data-ud": "" }, s.said));
  }));
}

function pipelineRail(pid, envs, rail) {
  if (rail && (rail.stops || []).length) return realRail(rail);
  const staging = (envs || []).find((e) => /stag|test/i.test(e.environment || ""));
  const prod = (envs || []).find((e) => /prod/i.test(e.environment || ""));
  const stop = (num, label, state, sub, action) => {
    const cls = "rail-stop st-" + state;
    const inner = [h("span", { class: "rail-dot" }, String(num)), h("b", null, label), h("span", { class: "muted small" }, sub)];
    if (typeof action === "function") return h("button", { type: "button", class: cls, onclick: action }, inner);
    return h("a", { class: cls, href: action }, inner);
  };
  return h("div", { class: "pipe-rail", "data-key": "deploy-rail" },
    stop(1, "Code & Board", "good", "Work & recent updates", link(pid, "board")),
    stop(2, pick("Health & checks", "Health & CI"), "info", "360° checks & audits", link(pid, "checks")),
    stop(3, "Local Preview", "good", pick("Try it locally", "Run live in Console"), link(pid, "console")),
    stop(4, "Staging", staging ? (staging.ready ? "good" : "warn") : "idle",
      staging ? (staging.ready ? "Ready" : (staging.missing.length + " missing")) : "Not mapped",
      staging && !staging.ready ? () => openMissingModal(staging, pid) : "#/settings"),
    stop(5, "Production", prod ? (prod.ready ? "good" : "warn") : "idle",
      prod ? (prod.ready ? "Ready" : (prod.missing.length + " missing")) : "Not mapped",
      prod && !prod.ready ? () => openMissingModal(prod, pid) : "#/settings"));
}

async function openDeoModal(pid) {
  const out = await api("GET", "/api/projects/" + enc(pid) + "/deo");
  const jsonText = JSON.stringify({ deo: out.deo, digest: out.digest, signature: out.signature }, null, 2);
  const copyTxt = async (txt, what) => {
    try { await navigator.clipboard.writeText(txt); say(what + " copied.", "good"); }
    catch (e) { say("Select and copy from the box.", "warning"); }
  };
  const body = h("div", { class: "au-body" },
    h("p", { class: "small" }, "Portable Decision Evidence Object (", h("code", null, "rihmasto.deo.v1"),
      ") with SHA-256 digest ", h("code", null, (out.digest || "").slice(0, 26) + "…"),
      out.ed25519_available ? " (OpenSSL Ed25519 offline signing available)." : "."),
    h("div", { class: "btns" },
      button("Copy DEO JSON", { icon: "copy", kind: "small primary", key: "deo-copy-json", onclick: () => copyTxt(jsonText, "DEO JSON") }),
      button("Copy GitHub PR Gate workflow", { icon: "shield", kind: "small", key: "deo-copy-yml", onclick: () => copyTxt(out.workflow_yaml, "GitHub PR Gate YAML") }),
      button("Copy the verifier (.rihmasto/verify_deo.py)", { icon: "copy", kind: "small", key: "deo-copy-verify", control: "deo_verify_copy", onclick: () => copyTxt(out.verifier || "", "verify_deo.py") }),
      out.pub ? button("Copy public key (.rihmasto/deo.pub)", { icon: "copy", kind: "small", key: "deo-copy-pub", onclick: () => copyTxt(out.pub, "deo.pub") }) : null),
    h("p", { class: "small muted", "data-key": "deo-signing" }, ((out.signing || {}).said || "") + (out.verify_command ? ". The workflow runs " + out.verify_command : "")),   // FR-DEO1
    h("details", { class: "hl-ev", open: true }, h("summary", null, "GitHub Actions PR Merge-Gate (.github/workflows/rihmasto-deo-gate.yml)"),
      h("pre", { class: "con-out", "data-ud": "" }, out.workflow_yaml)),
    h("details", { class: "hl-ev" }, h("summary", null, "Decision Evidence Object JSON (.rihmasto/deo.json)"),
      h("pre", { class: "con-out", "data-ud": "" }, jsonText)));
  body.append(holdsLines(pid));   // the quorum and the path guard (FR-QRM1, FR-PTH1)
  openModal("Decision Evidence Object & GitHub PR Gate", body, { icon: "shield", wide: true });
}

export function deployCard(pid) {
  const box = h("div", { class: "deploy-box", "data-key": "deploy:" + pid });
  const load = async () => {
    let v;
    try { v = await api("GET", "/api/projects/" + enc(pid) + "/roads"); } catch (e) { fill(box); return; }
    const may = mayAct(v.deciders || []) && v.roads.length;
    const deoBtn = button(pick("Export proof & PR check", "Export DEO & GitHub PR Gate"), { icon: "shield", kind: "small",
      key: "deploy-deo", onclick: () => openDeoModal(pid).catch((e) => say(e.message, "warning")) });
    const tool = may ? button("Choose the road", { icon: "server", kind: "small", "data-control": "choose_road", key: "deploy-choose",
      onclick: () => openModal("Where this project deploys", chooseForm(pid, v, load), { icon: "server", wide: true }) })
      : h("span", { class: "muted small" }, icon("user"), v.roads.length ? " IT chooses the road." : " No road is configured yet: IT configures one in Settings.");
    const rows = v.environments.map((e) => h("li", { class: "road-row", "data-key": "deploy-env:" + e.environment },
      h("span", { class: "cat-ic" }, icon("server")),
      h("div", { class: "sig-b" }, h("b", null, e.environment + " "), h("span", { class: "muted small" }, e.road ? e.road + " (" + (KIND[e.kind] || e.kind || "?") + ")" : "no road named"),
        e.cloudrun ? h("div", { class: "sig-m" }, h("span", null, e.cloudrun.workload === "job" ? "a scheduled job" : "a service"),
          e.cloudrun.schedule ? h("span", { class: "mono" }, e.cloudrun.schedule.cron + " " + (e.cloudrun.schedule.time_zone || "")) : null) : null,
        missingList(e.missing)),
      readyChip(e, pid)));
    fill(box, card({ title: "Where it deploys", icon: "server", id: "deploy-roads", cls: "deploy-card", tools: [deoBtn, tool],
      info: "Each environment of the plan and the paved road it lands on. The test environment comes first; production waits for IT's deploy gate." },
    pipelineRail(pid, v.environments, v.rail),
    rows.length ? h("ul", { class: "road-list" }, rows) : empty("server", "This project's maturity deploys nowhere yet."),
    jobStatus(v.job_status)));
  };
  load();
  return box;
}
