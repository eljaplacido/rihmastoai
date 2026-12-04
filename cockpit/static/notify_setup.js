/* The first notification channel (FR-NOT1, kernel/notify_setup.py). When no channel exists and something would alert
   a person (a suggestion that only logs a square signal, an automation set that way, a watch waiting), the Automations
   view says so in a banner with "Set up a notification channel". The wizard: pick Teams, Slack, a webhook or email,
   name the environment variable that holds the address (never the address: it is the secret), choose every project
   or this project only, Add (signed by IT), Test now, then switch the automations that log square signals to it.
   Another persona sees that IT adds it, with Ask Rihma to ask IT. */

import { S, mayAct, h, fill, icon, chip, api, act, say, signed, needPerson, enc, button, card, empty, openModal, closeModal } from "./core.js";
import { openAssistant } from "./assistant.js";

const SINK_HELP = {
  teams: "A Teams workflow webhook. Its address holds its own secret: put it in an environment variable on this machine and name the variable here.",
  slack: "A Slack incoming webhook. Its address holds its own secret: put it in an environment variable and name the variable here.",
  webhook: "Your own receiver: an https address (or a variable that holds it), signed with a secret named by its variable.",
  email: "IT's mail relay: its host, a sender and recipients; a password only by its variable's name.",
};

function field(id, label, input, hint) {
  return h("div", { class: "field" }, h("label", { for: id }, label), input, hint ? h("p", { class: "muted small" }, hint) : null);
}

function input(id, key, value, placeholder) {
  return h("input", { id, "data-key": key, value: value || "", placeholder: placeholder || null, autocomplete: "off", spellcheck: "false" });
}

function bodyOf(sink, f, pid) {
  const b = { sink };
  if (sink === "email") {
    b.mail = { host: f.host.value.trim(), port: Number(f.port.value || 25), from: f.from.value.trim(),
      to: f.to.value.split(",").map((s) => s.trim()).filter(Boolean), starttls: f.tls.checked,
      password_env: f.pass.value.trim() || undefined, user_env: f.user.value.trim() || undefined };
  } else if (sink === "webhook" && f.url.value.trim()) b.url = f.url.value.trim();
  else b.url_env = f.env.value.trim();
  if (sink === "webhook") b.secret_env = f.secret.value.trim();
  if (f.scope.value === "project" && pid) b.projects = [pid];
  return b;
}

async function switchAll(st, after) {
  if (!needPerson()) return;
  const ids = (st.switchable || []).map((a) => a.id);
  const out = await api("POST", "/api/notify/switch", Object.assign({ automations: ids }, signed()));
  say(out.said, out.switched.length ? "good" : "info");
  closeModal();
  if (after) after();
}

/* After Add: Test now, and the automations to switch from square signals to this channel. */
function added(out, st, after) {
  const sub = out.channel.id;
  const result = h("p", { class: "muted small", "data-ud": "", role: "status" }, out.said);
  const test = button("Test now", { icon: "send", kind: "primary", "data-control": "notify_test", key: "ntf-test:" + sub });
  test.addEventListener("click", () => act(test.parentNode, async () => {
    if (!needPerson()) return;
    const t = await api("POST", "/api/notify/channels/" + enc(sub) + "/test", signed());
    fill(result, chip(t.outcome === "delivered" ? "good" : t.outcome === "failed" ? "critical" : "warning",
      t.outcome === "delivered" ? "check-circle" : "alert", t.outcome), " " + t.said);
  }));
  const n = (out.switchable || []).length;
  const sw = n ? button("Switch " + n + " automation" + (n === 1 ? "" : "s") + " from signals to this channel",
    { icon: "refresh", "data-control": "notify_switch", key: "ntf-switch:" + sub }) : null;
  if (sw) sw.addEventListener("click", () => act(sw.parentNode, () => switchAll(out, after)));
  return h("div", { class: "ntf-done" }, h("p", null, icon("check-circle"), h("span", null, " " + sub + " added (" + out.channel.scope + ").")),
    result, n ? h("ul", { class: "plain small" }, out.switchable.map((a) => h("li", null, a.id + " " + a.name))) : null,
    h("div", { class: "btns" }, test, sw, button("Done", { kind: "quiet", key: "ntf-close", onclick: () => { closeModal(); if (after) after(); } })));
}

/* The wizard, in a modal. ``st`` is GET /api/notify/setup's answer; ``pid`` the project the view is on, if any. */
export function openNotifySetup(st, pid, after) {
  let sink = "teams";
  const f = {
    env: input("ntf-env", "ntf:env", "TEAMS_URL", "TEAMS_URL"), url: input("ntf-url", "ntf:url", "", "https://receiver.example.org/in"),
    secret: input("ntf-secret", "ntf:secret", "WEBHOOK_SECRET"), host: input("ntf-host", "ntf:host", "", "smtp.example.org"),
    port: input("ntf-port", "ntf:port", "587"), from: input("ntf-from", "ntf:from", "", "rihmasto@example.org"),
    to: input("ntf-to", "ntf:to", "", "it@example.org"), user: input("ntf-user", "ntf:user", "", "SMTP_USER"),
    pass: input("ntf-pass", "ntf:pass", "", "SMTP_PASSWORD"),
    tls: h("input", { id: "ntf-tls", type: "checkbox", "data-key": "ntf:tls", checked: true }),
    scope: h("select", { id: "ntf-scope", "data-key": "ntf:scope" }, h("option", { value: "every" }, "Every project (platform-wide)"),
      pid ? h("option", { value: "project" }, "This project only (" + pid + ")") : null),
  };
  const help = h("p", { class: "muted small", "data-ud": "" }, SINK_HELP.teams);
  const parts = h("div", { class: "ntf-parts" });
  const draw = () => {
    help.textContent = SINK_HELP[sink];
    if (sink === "email") {
      fill(parts, field("ntf-host", "Mail relay host", f.host), field("ntf-port", "Port", f.port), field("ntf-from", "Sender", f.from),
        field("ntf-to", "Recipients (separate with commas)", f.to), h("label", { class: "check" }, f.tls, " STARTTLS"),
        field("ntf-user", "User name's variable (optional)", f.user), field("ntf-pass", "Password's variable (optional)", f.pass));
    } else if (sink === "webhook") {
      fill(parts, field("ntf-url", "https address (or leave empty and name a variable)", f.url), field("ntf-env", "Or the variable that holds it", f.env),
        field("ntf-secret", "The signing secret's variable", f.secret));
    } else {
      if (!f.env.value || /_URL$/.test(f.env.value)) f.env.value = sink.toUpperCase() + "_URL";
      fill(parts, field("ntf-env", "Environment variable that holds the address", f.env, "Only the name is kept; set the variable on the machine that runs Rihmasto."));
    }
  };
  const sinks = h("div", { class: "seg ntf-sinks", role: "radiogroup", "aria-label": "Where alerts go" },
    st.sinks.map((k) => h("button", { type: "button", role: "radio", class: "seg-b", "aria-checked": String(k === sink), "data-key": "ntf-sink:" + k,
      onclick: (e) => { sink = k; e.currentTarget.parentNode.querySelectorAll("button").forEach((b) => b.setAttribute("aria-checked", String(b === e.currentTarget))); draw(); } },
    st.sink_words[k] || k)));
  const box = h("div", { class: "ntf-wizard" });
  const add = button("Add the channel", { icon: "plus", kind: "primary", "data-control": "notify_setup", key: "ntf-add" });
  add.addEventListener("click", () => act(add.parentNode, async () => {
    if (!needPerson()) return;
    const out = await api("POST", "/api/notify/channels", Object.assign(bodyOf(sink, f, pid), signed()));
    say(out.said, out.missing.length ? "warning" : "good");
    fill(box, added(out, st, after));
  }));
  fill(box, sinks, help, parts, field("ntf-scope", "Which projects' alerts use it", f.scope, "Platform-wide reaches every project; this project only keeps it to " + (pid || "one project") + "."),
    h("div", { class: "btns" }, add));
  draw();
  openModal("Set up a notification channel", box, { icon: "bell" });
}

function askIt(pid) {
  openAssistant("Ask IT to set up a notification channel" + (pid ? " for " + pid : "") + ": alerts go to the Square as signals and nobody is told.");
}

function setupUrl(pid) {
  return "/api/notify/setup?persona=" + enc(S.persona || "") + (pid ? "&project=" + enc(pid) : "");
}

/* Open the wizard after reading GET /api/notify/setup (used from suggestions, HITL, Morning digest and Settings). */
export async function openNotifySetupFor(pid, after, beforeOpen) {
  const st = await api("GET", setupUrl(pid));
  if (beforeOpen) beforeOpen();
  openNotifySetup(st, pid, after);
}

/* Reusable button: IT opens the wizard; any other persona asks IT in Ask Rihma. */
export function notifyAction(pid, after, opts) {
  const o = opts || {};
  const it = mayAct(["it"]);
  if (it) {
    return button(o.label || "Set up a notification channel", {
      icon: "bell", kind: o.kind || "small primary", "data-control": "notify_setup",
      key: o.key || ("ntf-open" + (pid ? ":" + pid : "")),
      onclick: () => openNotifySetupFor(pid, after, o.beforeOpen).catch((e) => say(e.message, "warning")),
    });
  }
  return button(o.askLabel || "Ask IT in Ask Rihma", {
    icon: "sparkles", kind: o.kind || "small", "data-control": "notify_setup",
    key: o.key || ("ntf-ask" + (pid ? ":" + pid : "")),
    onclick: () => { if (o.beforeOpen) o.beforeOpen(); askIt(pid); },
  });
}

function channelRow(c, mayAdd, draw) {
  const envChip = c.variable
    ? (c.variable_set ? chip("good", "check-circle", c.variable + " set")
      : chip("warning", "alert", c.variable + " not set on this machine"))
    : ((c.missing || []).length ? chip("warning", "alert", "missing: " + c.missing.join(", "))
      : chip("good", "check-circle", "configured"));
  const lt = c.last_test;
  const lastChip = lt ? chip(lt.outcome === "delivered" ? "good" : lt.outcome === "failed" ? "critical" : "warning",
    lt.outcome === "delivered" ? "check-circle" : "alert",
    "last test: " + lt.outcome + (lt.error ? " (" + lt.error + ")" : "")) : null;
  const tools = h("div", { class: "mdl-tools" });
  if (mayAdd) {
    const testBtn = button("Test now", { icon: "send", kind: "small", "data-control": "notify_test", key: "ntf-card-test:" + c.id });
    testBtn.addEventListener("click", () => act(tools, async () => {
      if (!needPerson()) return;
      const t = await api("POST", "/api/notify/channels/" + enc(c.id) + "/test", signed());
      say(t.said, t.outcome === "delivered" ? "good" : t.outcome === "failed" ? "critical" : "warning");
      await draw();
    }));
    tools.append(testBtn);
  }
  const scopeText = c.scope + ((c.projects || []).length ? " (" + c.projects.join(", ") + ")" : "");
  return h("li", { class: "mdl-row", "data-key": "ntf-chan:" + c.id },
    h("div", { class: "mdl-main", "data-ud": "" },
      h("b", null, c.id + " "), h("span", { class: "muted small" }, c.words || c.sink), " ",
      chip("info", "globe", scopeText), " ", envChip, lastChip ? " " : null, lastChip),
    tools);
}

/* Settings > Integrations: list channels with scope, env-var status, Test now, Switch fallbacks and Add. */
export function notifyChannelsCard() {
  const box = h("div", { class: "ntf-settings-box", "data-key": "set:notify" });
  const draw = async () => {
    let st;
    try { st = await api("GET", setupUrl(null)); } catch (e) {
      fill(box, card({ title: "Notification channels", icon: "bell", id: "set-notify" }, h("p", { class: "muted" }, "Not read: " + e.message)));
      return;
    }
    const it = st.may_add !== false;
    const tool = it ? button("Add a channel", { icon: "plus", kind: "small primary", "data-control": "notify_setup", key: "ntf-card-add",
      onclick: () => openNotifySetup(st, null, draw) })
      : button("Ask IT in Ask Rihma", { icon: "sparkles", kind: "small", "data-control": "notify_setup", key: "ntf-card-ask", onclick: () => askIt(null) });
    const swList = st.switchable || [];
    let swBox = null;
    if ((st.channels || []).length && swList.length) {
      const n = swList.length;
      const swBtn = it ? button("Switch " + n + " automation" + (n === 1 ? "" : "s") + " from signals to a channel",
        { icon: "refresh", kind: "small", "data-control": "notify_switch", key: "ntf-card-switch" }) : null;
      if (swBtn) swBtn.addEventListener("click", () => act(swBtn.parentNode, () => switchAll(st, draw)));
      swBox = h("div", { class: "note warning ntf-fallbacks", "data-key": "ntf-card-fallbacks" }, icon("bell"),
        h("div", null, h("p", null, n + " automation" + (n === 1 ? "" : "s") + " still log Square signals for want of a channel."),
          swBtn ? h("div", { class: "btns" }, swBtn) : null));
    }
    const list = (st.channels || []).length
      ? h("ul", { class: "emb-list ntf-chan-list", "data-ud": "" }, st.channels.map((c) => channelRow(c, it, draw)))
      : empty("bell", (st.waiting || []).length
        ? "No notification channel yet: " + st.waiting.length + " alert(s) go to the Square as signals and nobody is told."
        : "No notification channel yet.");
    fill(box, card({ title: "Notification channels", icon: "bell", id: "set-notify", cls: "ntf-card", tools: [tool],
      info: "Where failure alerts and notices go: Teams, Slack, a webhook or email, platform-wide (every project) or for one project only. Secrets are named by environment variable, never stored." },
    swBox, list));
  };
  draw();
  return box;
}

/* The Automations view's banner: only when no channel exists and something waits for one. */
export function notifyBanner(pid) {
  const slot = h("div", { "data-slot": "ntf-banner" });
  const url = setupUrl(pid);
  const draw = () => api("GET", url).then((st) => {
    if (!slot.isConnected && slot.parentNode) return;
    if (st.has_channel || !(st.waiting || []).length) { fill(slot); return; }
    const it = st.may_add !== false;
    const go = it ? button("Set up a notification channel", { icon: "bell", kind: "primary", "data-control": "notify_setup", key: "ntf-open" + (pid ? ":" + pid : ""),
      onclick: () => openNotifySetup(st, pid, draw) })
      : button("Ask IT in Ask Rihma", { icon: "sparkles", "data-control": "notify_setup", key: "ntf-ask" + (pid ? ":" + pid : ""), onclick: () => askIt(pid) });
    fill(slot, h("div", { class: "note warning ntf-banner", role: "region", "aria-label": "Notification channel" }, icon("bell"),
      h("div", null, h("p", null, h("b", null, "Failure alerts go to the Square as signals: nobody is told. "), it ? "" : "IT adds a channel."),
        h("ul", { class: "plain small ntf-waiting" }, st.waiting.slice(0, 5).map((w) => h("li", null, chip("warning", "bell", "needs a channel"), " ", h("span", { "data-ud": "" }, w.what)))),
        h("div", { class: "btns" }, go))));
  }).catch(() => fill(slot));
  draw();
  return slot;
}
