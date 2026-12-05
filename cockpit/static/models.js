/* Models setup (kernel/models_setup.py): which model answers for each of Rihmasto's roles, with a Test that
   sends a tiny prompt, and a form to point a role at an OpenAI-compatible endpoint. A key is given as the
   name of an environment variable or stored outside the repository; it is never shown again. Home shows a
   "Set up a model" card while no model Rihma talks with is reachable.

   Each role says the preset it is on and its last Test (kept by kernel/model_status.py: when, by whom, how fast or
   the error), and a role never tested, failed or tested long ago says so; "Not priced" lists each model whose runs
   have no price with what Rihma fills in itself (mark it local, covered by its plan) on one signed click, or asks
   for the two figures only a person knows (FR-CNX1, FB-0021). */

import { S, $, h, fill, icon, chip, api, act, say, signed, needPerson, enc, button, card, pageHead, skeleton, openModal, closeModal, segmented } from "./core.js";
import { harnessCard, harnessChip, harnessHomeLine } from "./harness.js";
import { pick, tw } from "./words.js";
import { roleEvalsCard } from "./evals.js";

const READY = {
  ready: ["good", "check-circle", "Answers"], configured: ["info", "key", "Key set"], no_key: ["warning", "alert", "No key"],
  unreachable: ["critical", "x-circle", "Not reachable"], unknown: ["nm", "dashed", "Not checked"],
  maybe_key: ["info", "key", "Gnomon may have a key"],
};
const HOME = { at: 0, view: null };
const HOME_MS = 60000;

// A key Gnomon holds (`gnomon key set`) counts as set: Rihmasto sees only its name, never the value.
function keyChip(k) {
  if (!k.name) return chip("neutral", "key", "No key needed");
  if (k.kind === "gnomon_maybe") return chip("info", "key", "Gnomon may have its own key for this host", { tip: "Gnomon's credential store exists; Rihmasto never opens it. `gnomon key list` names the keys it holds." });
  const word = k.kind === "stored" ? "stored key " + k.name : k.kind === "gnomon" ? "key set by Gnomon (" + k.name + ")"
    : k.set ? k.name + " is set" : k.name + " is not set";
  return chip(k.set ? "good" : "warning", "key", word, { tip: "The key itself is never shown." });
}

const TEST_WORD = { answered: ["good", "check-circle"], failed: ["critical", "x-circle"], stale: ["warning", "clock"], untested: ["nm", "dashed"] };

function testLine(st) {
  if (!st) return null;
  const [tone, ic] = TEST_WORD[st.state] || TEST_WORD.untested;
  return h("p", { class: "mdl-last small", "data-key": "mdl-last:" + st.role, "data-state": st.state },
    chip(tone, ic, st.state === "answered" ? "Last Test passed" : st.state === "failed" ? "Last Test failed" : st.state === "stale" ? "Tested long ago" : "Never tested"),
    " ", h("span", { "data-ud": "" }, st.state === "untested" && !st.test ? "press Test: it sends the model a tiny prompt" : st.said), st.test && st.test.at ? h("span", { class: "muted" }, " · " + (st.test.by ? st.test.by + ", " : "") + new Date(st.test.at).toLocaleString()) : null,
    st.preset ? [" · ", chip("accent", "sparkles", "Preset: " + st.preset.label.replace(/ \(.*\)$/, ""))] : st.plan ? [" · ", chip("neutral", "coins", st.plan)] : null);
}

/* A failed Test's cause and fix, by rule (kernel/model_diagnose.py, FR-MDL1-AC-11): what went wrong said plainly, the
   steps, and Apply the fix, which opens Change filled with the corrected base URL or model and tests again once saved.
   Ask Rihma does the same in the chat ("fix the analyst's model"). For every project on this machine. */
function fixBlock(r, diag) {
  if (!diag || !diag.cause) return null;
  const p = diag.proposal;
  const apply = p ? button("Apply the fix", { icon: "check", kind: "small primary", key: "mdl-fix:" + r.role, "data-control": "models_fix",
    onclick: () => openSet(Object.assign({}, r, { base_url: p.base_url || r.base_url, model: p.model || r.model }), { retest: true }) }) : null;
  const askIt = button("Ask Rihma", { icon: "sparkles", kind: "small quiet", key: "mdl-fix-ask:" + r.role, "data-control": "assistant",
    onclick: () => import("./assistant.js").then((m) => { m.openAssistant(); m.send("Fix the " + r.label.toLowerCase() + "'s model endpoint"); }) });
  return h("div", { class: "mdl-fix note warning", "data-control": "models_fix", "data-key": "mdl-fix-box:" + r.role, "data-cause": diag.cause },
    icon("alert"), h("div", null, h("p", { class: "small" }, h("b", null, "Why: "), diag.said),
      (diag.fix || []).length ? h("ol", { class: "small" }, diag.fix.map((step) => h("li", null, step))) : null,
      p ? h("p", { class: "small muted" }, "The fix: " + Object.keys(p).map((k) => k.replace("_", " ") + " " + p[k]).join(", ") + ". Applies to every project on this machine.") : null,
      h("div", { class: "btns" }, apply, askIt)));
}

function roleRow(r) {
  const st = READY[r.readiness.state] || READY.unknown;
  const status = HOME.view && HOME.view.status ? Object.assign({ role: r.role }, HOME.view.status.roles[r.role] || {}) : null;
  const result = h("p", { class: "mdl-result muted small", id: "mdl-res-" + r.role, "aria-live": "polite" });
  const test = button("Test", { icon: "play", kind: "small", "data-control": "models_test", key: "mdl-test:" + r.role, aria: "Test the " + r.label.toLowerCase() + "'s model" });
  test.addEventListener("click", () => {
    if (!needPerson()) return;
    fill(result, icon("clock"), " Sending a tiny prompt…");
    act(test.parentNode, async () => {
      // through the connection's Test (FR-CNX1): the role's tiny prompt, its result kept and recorded
      const got = await api("POST", "/api/connect/test", Object.assign({ item: "model:*", role: r.role }, signed()));
      const out = Object.assign({ ok: got.ok, latency_ms: got.latency_ms, error: got.why }, got.probe || {});
      got.kept = { ok: got.ok, latency_ms: got.latency_ms, error: out.error, at: got.at, by: got.person };
      fill(result, out.ok ? chip("good", "check-circle", "Answered in " + out.latency_ms + " ms") : chip("critical", "x-circle", "Failed"),
        " ", out.ok ? (out.reply ? "It said: " + out.reply : "") : out.error);
      const was = document.querySelector('[data-key="mdl-fix-box:' + r.role + '"]');
      if (was) was.remove();
      if (!out.ok && out.diagnosis) result.after(fixBlock(r, out.diagnosis));
      const last = document.querySelector('[data-key="mdl-last:' + r.role + '"]');
      if (last && got.kept) last.replaceWith(testLine({ role: r.role, state: got.kept.ok ? "answered" : "failed", test: got.kept,
        said: got.kept.ok ? "answered in " + got.kept.latency_ms + " ms" : "failed its last Test: " + (got.kept.error || "no answer"),
        preset: status && status.preset, plan: status && status.plan }));
    });
  });
  const change = button("Change", { icon: "edit", kind: "small", "data-control": "models_set", key: "mdl-set:" + r.role, aria: "Change the " + r.label.toLowerCase() + "'s model", onclick: () => openSet(r) });
  const back = r.set_here ? button("Back to shipped", { icon: "undo", kind: "small", "data-control": "models_remove", key: "mdl-remove:" + r.role, aria: "Take the " + r.label.toLowerCase() + " back to the shipped routing" }) : null;
  if (back) {
    back.addEventListener("click", () => {
      if (!needPerson()) return;
      act(back.parentNode, async () => {
        await api("POST", "/api/models/" + enc(r.role) + "/remove", signed());
        say(r.label + " uses the shipped routing again.", "good");
        HOME.at = 0;
        await renderModels(S.seq);
      });
    });
  }
  return h("li", { class: "mdl-row", "data-key": "model:" + r.role },
    h("div", { class: "mdl-main" },
      h("b", { "data-ud": "" }, r.role === "holdout_author" ? pick("Hidden-test writer", r.label) : r.label),
      h("span", { class: "muted small", "data-ud": "" }, " " + r.purpose),   // the role as the routing names it
      h("div", { class: "sig-m" }, h("span", { class: "mono" }, r.model), h("span", null, "family " + r.family),
        h("span", { class: "mono" }, r.harness ? r.harness.label + " on this machine" : r.host || "(no host)"), r.fallback ? h("span", null, "fallback " + r.fallback.model + " at " + (r.fallback.host || "?")) : null),
      h("div", { class: "mdl-chips" }, chip(r.local ? "info" : "accent", r.local ? "server" : "globe", r.local ? "Local" : "Hosted"),
        harnessChip(r), r.harness ? null : keyChip(r.key), chip(st[0], st[1], st[2], { tip: r.readiness.why }), r.set_here ? chip("accent", "edit", "Set on this machine") : chip("neutral", "package", "Default", { tip: "The routing Rihmasto ships with" })),
      testLine(status), result, status && status.state === "failed" && status.test ? fixBlock(r, status.test.diagnosis) : null),
    h("div", { class: "mdl-tools" }, test, change, back));
}

function keyPart(r) {
  const env = h("input", { id: "mdl-key-env", maxlength: "64", value: r.key.kind !== "stored" && r.key.name ? r.key.name : "", autocomplete: "off",
    spellcheck: "false", placeholder: "MY_PROVIDER_API_KEY", "aria-label": "The environment variable's name" });
  const key = h("input", { id: "mdl-key", type: "password", maxlength: "4000", autocomplete: "off", "aria-label": "The key, stored outside the repository" });
  const envF = h("div", { class: "field" }, h("label", { for: "mdl-key-env" }, "The NAME of the environment variable that holds the key"), env);
  const keyF = h("div", { class: "field" }, h("label", { for: "mdl-key" }, "The key: stored in " + (HOME.view ? HOME.view.secrets_file : "a file outside the repository") + ", never shown again"), key);
  let how = r.key.kind === "stored" ? "store" : r.key.name ? "env" : "none";
  const show = () => { envF.hidden = how !== "env"; keyF.hidden = how !== "store"; };
  const seg = segmented("mdl-key-how", [["none", "No key"], ["env", "An environment variable"], ["store", "Store a key"]], how,
    (v) => { how = v; show(); }, { label: "How the key is found" });
  show();
  return { el: h("div", null, h("div", { class: "field" }, h("label", null, "The API key"), seg), envF, keyF),
    value: () => (how === "env" ? { key_env: env.value.trim() } : how === "store" ? { key: key.value } : {}),
    set: (p) => { env.value = p.key_env || ""; how = p.key_env ? "env" : "none"; seg.querySelectorAll(".seg-b").forEach((b) => b.setAttribute("aria-checked", String(b.dataset.key === "mdl-key-how:" + how))); show(); } };
}

function openSet(r, opts) {
  const presets = (HOME.view && HOME.view.presets) || [];
  const preset = h("select", { id: "mdl-preset", "data-control": "models_preset", "aria-label": "Start from a preset" },
    h("option", { value: "" }, "Keep what is there"), presets.map((p) => h("option", { value: p.id }, p.label)));
  const base = h("input", { id: "mdl-base", maxlength: "500", value: r.base_url, autocomplete: "off", spellcheck: "false", "aria-label": "Base URL" });
  const model = h("input", { id: "mdl-model", maxlength: "200", value: r.model, autocomplete: "off", spellcheck: "false", "aria-label": "Model name" });
  const family = h("input", { id: "mdl-family", maxlength: "64", value: "", placeholder: r.family, autocomplete: "off", "aria-label": "Model family (optional)" });
  const keep = h("input", { type: "checkbox", id: "mdl-keep", checked: true });
  const priv = h("input", { type: "checkbox", id: "mdl-private", "data-control": "models_private", checked: !!r.local });
  const key = keyPart(r);
  preset.addEventListener("change", () => {
    const p = presets.find((x) => x.id === preset.value);
    if (!p) return;
    base.value = p.base_url;
    if (p.model) model.value = p.model;
    key.set(p);
  });
  const form = h("form", { class: "np-form", novalidate: true },
    h("p", { class: "note" }, icon("shield"), h("span", null, "Written to ", h("code", null, "kernel/routing.local.json"), " on this machine, never to the shipped ",
      h("code", null, "routing.json"), ". The " + tw("ledger") + " records who set which role to which host; never the key.")),
    h("div", { class: "field" }, h("label", { for: "mdl-preset" }, "Preset"), preset),
    h("div", { class: "field" }, h("label", { for: "mdl-base" }, "Base URL (OpenAI-compatible, for example http://127.0.0.1:8080/v1)"), base),
    h("div", { class: "row2" }, h("div", { class: "field" }, h("label", { for: "mdl-model" }, "Model name"), model),
      h("div", { class: "field" }, h("label", { for: "mdl-family" }, "Model family (optional)"), family)),
    key.el,
    h("div", { class: "field" }, h("label", { class: "chk", for: "mdl-private" }, priv,
      " On my own network (this machine, a tailnet or a VPN): confidential projects may use it"),
      h("small", { class: "muted" }, "An address like 127.0.0.1, 192.168.x.x or 100.x.x.x counts already; tick this for a host reached by name.")),
    r.fallback ? h("div", { class: "field" }, h("label", { class: "chk", for: "mdl-keep" }, keep, " Keep the fallback (" + r.fallback.model + " at " + (r.fallback.host || "?") + ")")) : null,
    h("div", { class: "btns" }, h("button", { type: "submit", class: "btn primary", "data-control": "models_set", "data-key": "mdl-save" }, icon("check"), "Save")));
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    if (!needPerson()) return;
    act(form, async () => {
      const out = await api("PUT", "/api/models/" + enc(r.role), Object.assign({ base_url: base.value.trim(), model: model.value.trim(),
        family: family.value.trim(), keep_fallback: !r.fallback || keep.checked, private: priv.checked }, key.value(), signed()));
      closeModal();
      say(r.label + " now uses " + out.role.model + " at " + out.role.host + "." + (out.role.note ? " " + out.role.note : ""),
        out.role.note ? "warning" : "good");
      HOME.at = 0;
      await renderModels(S.seq);
      if (opts && opts.retest) {      // Apply the fix: test again at once, so the row says whether it answers now
        const again = document.querySelector('[data-key="mdl-test:' + r.role + '"]');
        if (again) again.click();
      }
    });
  });
  openModal("The " + r.label.toLowerCase() + "'s model", form, { icon: "cpu", wide: true });
}

/* One-click presets (FR-STA1, FB-0021; kernel/models_presets.py): pick OpenCode Go or Zen, OpenRouter, Ollama,
   llama.cpp, LM Studio or a GPU machine on your network; Find models lists what its endpoint offers; Use for all roles points every role
   at it in one signed step (the verifier on another model family than the builder), then Test every role. */
const ONE_CLICK = ["opencode_go", "opencode_zen", "openrouter", "ollama", "llama_cpp", "lm_studio", "gpu_machine"];

function presetPanel(data, p, out) {
  const found = h("div", { class: "mdl-found", "aria-live": "polite" });
  const main = h("select", { "aria-label": "The builder's and the analyst's model", "data-key": "mdl-main" }, h("option", { value: "" }, p.model || "the preset's model"));
  const other = h("select", { "aria-label": "The verifier's model (another family)", "data-key": "mdl-other" }, h("option", { value: "" }, p.other || "another family, chosen for you"));
  const find = button("Find models", { icon: "search", kind: "small", "data-control": "models_list", key: "mdl-find:" + p.id, onclick: async () => {
    fill(found, icon("clock"), " Asking " + p.label + " for its models…");
    try {
      const got = await api("GET", "/api/models/list?preset=" + enc(p.id));
      if (!got.ok) { fill(found, chip("warning", "alert", "Could not list them"), " " + got.error); return; }
      const opts = (sel, keep) => fill(sel, h("option", { value: "" }, keep), got.models.map((m) => h("option", { value: m }, m)));
      opts(main, p.model || "the preset's model");
      opts(other, p.other || "another family, chosen for you");
      fill(found, chip("good", "check-circle", got.count + " model(s) at " + got.host));
    } catch (e) { fill(found, chip("critical", "x-circle", "Failed"), " " + e.message); }
  } });
  const use = button("Use for all roles", { icon: "check", kind: "primary small", "data-control": "models_preset_all", key: "mdl-use:" + p.id, onclick: () => {
    if (!needPerson()) return;
    act(use.parentNode, async () => {
      const models = {};
      if (main.value) { models.builder = main.value; models.analyst = main.value; models.assistant = main.value; }
      if (other.value) { models.verifier = other.value; models.holdout_author = other.value; }
      const res = (await api("PUT", "/api/models/presets/use", Object.assign({ preset: p.id, roles: "all" }, Object.keys(models).length ? { models } : {}, signed()))).preset;
      say(res.said, res.kept && res.kept.length ? "warning" : "good");
      HOME.at = 0;
      await renderModels(S.seq);
      const first = document.querySelector('[data-key="mdl-test-all"]');
      if (first) first.focus();
    });
  } });
  fill(out, h("div", { class: "mdl-preset-panel", "data-key": "mdl-panel:" + p.id },
    h("p", { class: "small" }, h("b", null, p.label), " · ", h("span", { class: "mono" }, p.base_url),
      p.key_env ? " · key in " + p.key_env : " · no key needed", p.private ? " · on your own network" : ""),
    h("div", { class: "row2" }, h("div", { class: "field" }, h("label", null, "Builder, analyst and assistant"), main),
      h("div", { class: "field" }, h("label", null, "Verifier and hidden-test writer"), other)),
    h("div", { class: "btns" }, find, use), found));
}

function presetsCard(data) {
  const out = h("div", { class: "mdl-preset-out" });
  const shown = ONE_CLICK.map((id) => (data.presets || []).find((p) => p.id === id)).filter(Boolean);
  const pickBtns = shown.map((p) => button(p.label.replace(/ \(.*\)$/, ""), { kind: "small", key: "mdl-pick:" + p.id,
    onclick: (e) => { document.querySelectorAll(".mdl-presets .btn").forEach((b) => b.setAttribute("aria-pressed", String(b === e.currentTarget))); presetPanel(data, p, out); } }));
  pickBtns.forEach((b) => b.setAttribute("aria-pressed", "false"));
  const testAll = button("Test every role", { icon: "play", kind: "small", "data-control": "models_test", key: "mdl-test-all", onclick: () => {
    document.querySelectorAll('[data-key^="mdl-test:"]').forEach((b) => b.click());
  } });
  return card({ title: "One-click presets", icon: "sparkles", id: "mdl-presets-card",
    info: "Point every role at a provider in one step. Find models lists the endpoint's own models; the verifier always stays on another model family than the builder." },
  h("div", { class: "chips mdl-presets", role: "group", "aria-label": "Presets" }, pickBtns), out, h("div", { class: "btns" }, testAll));
}

/* Not priced (FR-CNX1): each model whose runs have no price, and what Rihma fills in from where it runs. */
function pricedCard(u) {
  if (!u) return null;
  const setPrice = (body, box, msg) => act(box, async () => {
    if (!needPerson()) return;
    await api("POST", "/api/agent-ops/prices", Object.assign({}, body, signed()));
    say(msg, "good");
    HOME.at = 0;
    await renderModels(S.seq);
  });
  const priceForm = (m) => {
    const inp = h("input", { type: "number", min: "0", step: "0.01", class: "input small mdl-price", "aria-label": "Input price per million tokens of " + m.model, placeholder: "input" });
    const out = h("input", { type: "number", min: "0", step: "0.01", class: "input small mdl-price", "aria-label": "Output price per million tokens of " + m.model, placeholder: "output" });
    const box = h("span", { class: "itd-rot" }, inp, out, h("span", { class: "small muted" }, u.currency + " per million tokens"));
    box.append(button("Save the price", { icon: "check", kind: "small", key: "mdl-price-save:" + m.model, "data-control": "agent_ops_price",
      onclick: () => {
        if (!inp.value.trim() || !out.value.trim()) { say("Enter both input and output prices first.", "warning"); inp.focus(); return; }
        setPrice({ model: m.model, input: inp.value, output: out.value }, box, m.model + " is priced: its runs have a cost from now on.");
      } }));
    return box;
  };
  const rows = u.models.map((m) => {
    const s = m.suggest;
    const box = h("div", { class: "itd-acts" });
    if (s.args) box.append(button(s.label, { icon: s.kind === "local" ? "server" : "coins", kind: "small primary", key: "mdl-price:" + m.model, "data-control": "agent_ops_price",
      onclick: () => setPrice(s.args, box, m.model + ": " + s.label.toLowerCase() + ".") }));
    else if (s.kind === "ask") box.append(priceForm(m));
    return h("li", { class: "mdl-row", "data-key": "mdl-unpriced:" + m.model },
      h("div", { class: "mdl-main" }, h("b", { class: "mono" }, m.model), " ", chip("warning", "coins", m.unpriced + " of " + m.runs + " runs not priced"),
        m.no_tokens ? chip("nm", "dashed", m.no_tokens + " recorded no tokens") : null,
        h("p", { class: "small", "data-ud": "" }, s.said), box));
  });
  return card({ title: "Not priced", icon: "coins", id: "mdl-unpriced",
    info: "A run without a price makes the cost not measured on Agent operations, Home's Spend and every agent's lane. Rihma fills in what it can tell from where the model runs; a hosted model's price per million tokens is the one thing only you know." },
  h("p", { class: "small", "data-key": "mdl-unpriced-line" }, u.line),
  rows.length ? h("ul", { class: "emb-list mdl-list" }, rows) : null,
  h("p", { class: "small muted" }, h("a", { href: "#/agentops" }, "See every model's price on Agent operations")));
}

export async function renderModels(seq) {
  const main = $("#main");
  const done = skeleton(main, "the models");
  let data;
  try { data = await api("GET", "/api/models?status=1"); } finally { done(); }
  if (seq !== S.seq) return;
  HOME.view = data;
  HOME.at = Date.now();
  document.title = "Models · Rihmasto";
  fill(main,
    pageHead("Models", "Which model answers for each of Rihmasto's roles. Point a role at any OpenAI-compatible endpoint: a server on this machine or a hosted provider.", { icon: "cpu" }),
    data.gnomon ? null : h("p", { class: "note warning", "data-key": "mdl-no-gnomon" }, icon("alert"), h("span", null, h("b", null, "Gnomon was not found on this machine. "),
      "Every model call goes through it, except a role a coding agent answers (below): install it or set GNOMON_CMD, then start the cockpit again. Test still checks an endpoint directly.")),
    h("p", { class: "note" }, icon("info"), h("span", null, "Changes are saved in ", h("span", { class: "mono" }, data.overlay.path),
      (data.overlay.present ? "" : " (not written yet)") + pick(", on top of the settings Rihmasto ships with. Stored keys are kept in ",
        ", merged over the shipped routing. Stored keys are kept in "), h("span", { class: "mono" }, data.secrets_file),
      pick(", apart from the code.", ", outside the repository."))),
    presetsCard(data),                               // one click per provider, every role (FR-STA1)
    card({ title: "Roles", icon: "cpu", id: "mdl-roles", info: "The verifier must be another model family than the builder and its fallback; a change that breaks this is refused." },
      data.status ? h("p", { class: "small", "data-key": "mdl-status-line" }, data.status.line) : null,
      h("ul", { class: "emb-list mdl-list" }, data.roles.map(roleRow))),
    pricedCard(data.unpriced),                       // the runs with no price, and Rihma's fill-in (FR-CNX1)
    card({ title: "Use the coding agent you already have", icon: "terminal", id: "mdl-harness",
      info: "Claude Code, Codex or OpenCode answers the text roles, run headless with no tools; each call is recorded as run by it, not through Gnomon's lane." },
    harnessCard(data, async () => { HOME.at = 0; await renderModels(S.seq); })),
    roleEvalsCard());                                // Rihma's own evals per role, comparing models (FR-EVL1)
}

// Home's card while no model Rihma talks with (the analyst or the assistant) answers. Read at most once a minute.
export async function modelSetupCard(box) {
  if (!box) return;
  try {
    if (!HOME.view || Date.now() - HOME.at > HOME_MS) { HOME.view = await api("GET", "/api/models"); HOME.at = Date.now(); }
  } catch (e) { return; }
  if (!box.isConnected || HOME.view.ready) { fill(box); return; }
  const why = HOME.view.gnomon ? "No model Rihma talks with answers yet: the analyst and the assistant have no reachable endpoint or no key."
    : "Gnomon was not found on this machine, and every model call but a coding agent's goes through it.";
  fill(box, card({ title: "Set up a model", icon: "cpu", id: "home-setup-card", cls: "setup-card" },
    h("p", null, why, " Point the analyst at a model on this machine or a hosted one, and test it."),
    harnessHomeLine(HOME.view, async () => { HOME.at = 0; HOME.view = null; await modelSetupCard(box); }),
    h("div", { class: "btns" }, h("a", { href: "#/models", class: "btn primary", "data-control": "models_open", "data-key": "home:models" }, icon("cpu"),
      h("span", { class: "lbl" }, "Open Models setup")))));
}
