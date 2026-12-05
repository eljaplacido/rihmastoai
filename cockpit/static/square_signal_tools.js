/* The Square's tools for where users are heard (FR-SIG1-AC-4, AC-11, AC-12, AC-15, AC-16).

   lookAgain(pid, repaint)          Look again: GET .../signal-sources?fresh=1 reads the project afresh (nothing is
                                    written) and says what is new and gone since the last look
   notHere(pid, f, repaint)         Not here, with its why: POST .../signal-sources/dismiss; Rihma stops proposing it
   telegramPanel(pid, title, st, repaint)
                                    Feedback chat on Telegram (GET/PUT .../feedback-chat): shows platform-wide bot
                                    token and webhook secret readiness alongside this project's chat id; IT sets,
                                    updates or clears it whether or not a t.me/ link was detected
   setupFor(pid, f, repaint)        a website form (a doorbell, POST .../signal-sources/doorbell): IT does it here,
                                    anyone else reads IT's steps and asks IT; a secret is named by its variable, never
                                    typed here
   flowNote(d, go)                  under the flow: how the reporters were told, fixed and not said back (a link that
                                    shows them), fixed outside Rihmasto, the median days to fixed (not measured when
                                    none has both dates)
*/
import { S, h, chip, api, button, say, signed, needPerson, plural, enc, AuthError } from "./core.js";
import { openAssistant, send as askRihma } from "./assistant.js";
import { closeDrawer } from "./tracedrawer.js";

async function send(method, path, body) {
  if (!needPerson()) return null;
  try {
    return await api(method, path, Object.assign(body || {}, signed()));
  } catch (e) {
    if (!(e instanceof AuthError)) say(e.message, "warning");
    return null;
  }
}

export function lookAgain(pid, repaint) {
  if (!pid) return null;
  return button("Look again", { icon: "refresh", kind: "small", key: "sq-look-again", "data-control": "signal_look_again",
    aria: "Look again where its users talk", onclick: async () => {
      try {
        const out = await api("GET", "/api/projects/" + enc(pid) + "/signal-sources?fresh=1");
        const s = out.since || { new: [], gone: [] };
        await repaint();
        say(s.new.length ? plural(s.new.length, "new place") + " found: " + (s.new_finds || []).map((f) => f.label).join(", ")
          : "Nothing new since the last look" + (s.gone.length ? "; " + plural(s.gone.length, "place") + " no longer there" : "") + ".", s.new.length ? "good" : "info");
      } catch (e) {
        if (!(e instanceof AuthError)) say(e.message, "warning");
      }
    } });
}

export function notHere(pid, f, repaint) {
  if (f.state !== "found") return null;
  const why = h("input", { class: "inp", "aria-label": "Why it is not where its users talk", placeholder: "Why it is not where users talk (an old export, a test file…)",
    "data-key": "sq-nothere-why:" + f.key });
  const b = button("Not here", { icon: "x", kind: "small quiet", key: "sq-nothere:" + f.key, "data-control": "signal_not_here", onclick: async () => {
    if (!why.value.trim()) { say("Say why it is not where its users talk first.", "warning"); why.focus(); return; }
    const out = await send("POST", "/api/projects/" + enc(pid) + "/signal-sources/dismiss", { source: f.key, reason: why.value.trim() });
    if (out) { say(f.label + ": Rihma no longer proposes it. Connecting it later undoes this.", "good"); closeDrawer(); repaint(); }
  } });
  return h("div", { class: "sqs-nothere" }, why, b);
}

function askIT(q, key) {
  return button("Ask Rihma", { icon: "sparkles", kind: "small quiet", key, control: "assistant", onclick: () => { closeDrawer(); openAssistant(); askRihma(q); } });
}

function envReadiness(env, ready) {
  if (!env) return "not named in Settings, Telegram";
  return env + (ready ? " (set)" : " (not set in environment)");
}

export function telegramPanel(pid, title, st, repaint) {
  const name = title || ((S.projects || []).find((p) => p.id === pid) || { title: pid }).title;
  const s = st || {};
  const statusChip = s.ready ? chip("good", "check-circle", "Ready")
    : (s.chat_id ? chip("warning", "key", "Needs platform setup") : chip("neutral", "message-square", "Not set"));
  const body = [
    h("div", { class: "sqs-find-h" }, h("b", null, "Feedback chat on Telegram"), statusChip),
    h("p", { class: "small" }, h("b", null, "Platform-wide (Settings, Telegram): "),
      "bot token ", h("code", null, envReadiness(s.token_env, s.token_present)),
      " · webhook secret ", h("code", null, envReadiness(s.webhook_secret_env, s.webhook_ready))),
    h("p", { class: "small" }, h("b", null, "This project: "),
      s.chat_id ? h("span", null, "chat ", h("code", null, s.chat_id)) : "no feedback chat set yet"),
    (s.missing || []).length ? h("ul", { class: "plain small muted" }, s.missing.map((m) => h("li", null, m))) : null,
  ];
  if (S.persona !== "it") {
    body.push(h("p", { class: "small muted" },
      "IT reads a Telegram group as " + name + "'s feedback once: the bot's token and webhook secret stay platform-wide, the chat is this project's."),
    askIT("Read our Telegram group as feedback for " + name, "sq-tg-ask:" + pid));
  } else {
    const chat = h("input", { class: "inp", value: s.chat_id || "", "aria-label": "The group's numeric chat id",
      placeholder: "Chat id, like -1001234567890", "data-key": "sq-tg-chat:" + pid });
    const acts = [
      button(s.chat_id ? "Update feedback chat" : "Read this Telegram group", { icon: "message-square", kind: "small primary",
        key: "sq-tg-set:" + pid, "data-control": "signal_telegram", onclick: async () => {
          if (!/^-?\d{5,20}$/.test(chat.value.trim())) { say("The chat id is a number, like -1001234567890.", "warning"); chat.focus(); return; }
          const out = await send("PUT", "/api/projects/" + enc(pid) + "/feedback-chat", { chat_id: chat.value.trim() });
          if (out) {
            const miss = (out.status && out.status.missing) || [];
            say("Every message in " + chat.value.trim() + " is collected as " + name + "'s signal" + (miss.length ? ". Still to do: " + miss.join("; ") : "") + ".", miss.length ? "warning" : "good");
            closeDrawer(); repaint();
          }
        } }),
    ];
    if (s.chat_id) {
      acts.push(button("Stop reading this chat", { icon: "x", kind: "small quiet", key: "sq-tg-clear:" + pid,
        "data-control": "signal_telegram", onclick: async () => {
          const out = await send("PUT", "/api/projects/" + enc(pid) + "/feedback-chat", { chat_id: "", reason: "cleared on the Square" });
          if (out) { say(name + " no longer reads its Telegram feedback chat; signals kept stay.", "good"); closeDrawer(); repaint(); }
        } }));
    }
    body.push(h("div", { class: "sqs-setup" }, chat, h("div", { class: "btns" }, acts)));
  }
  return h("section", { class: "sqs-find", "data-key": "sq-tg-panel:" + pid, "data-control": "signal_telegram" }, body);
}

function doorbellSetup(pid, f, repaint) {
  if (S.persona !== "it") {
    return h("div", { class: "sqs-setup", "data-control": "signal_doorbell" }, h("p", { class: "small muted" },
      "IT adds a doorbell for this form once; each verified ring is collected here (ids only)."),
    askIT("Connect the website form of " + ((S.projects || []).find((p) => p.id === pid) || { title: pid }).title, "sq-door-ask:" + pid));
  }
  const id = h("input", { class: "inp", "aria-label": "The doorbell's id", value: (pid + "-form").slice(0, 40), "data-key": "sq-door-id:" + pid });
  const env = h("input", { class: "inp", "aria-label": "The variable that holds its secret", value: "FORM_WEBHOOK_SECRET", "data-key": "sq-door-env:" + pid });
  return h("div", { class: "sqs-setup", "data-control": "signal_doorbell" }, id, env,
    button("Add the doorbell", { icon: "bell", kind: "small primary", key: "sq-door-add:" + pid, "data-control": "signal_doorbell", onclick: async () => {
      const out = await send("POST", "/api/projects/" + enc(pid) + "/signal-sources/doorbell", { id: id.value.trim(), scheme: "standard", secret_env: env.value.trim() });
      if (out) { say(out.address.said + "; " + out.secret.said + ".", "good"); closeDrawer(); repaint(); }
    } }));
}

export function setupFor(pid, f, repaint) {
  if (f.state !== "found" || f.how !== "needs_it") return null;
  if (f.key === "form") return doorbellSetup(pid, f, repaint);
  return null;
}

export function flowNote(d, go) {
  const fl = d.flow || {};
  const by = fl.told_by || {};
  const told = Object.values(by).reduce((a, b) => a + b, 0);
  const days = fl.median_days_to_fixed;
  return h("p", { class: "small sqs-flow-more", "data-control": "square_flow" },
    h("span", null, "Said back: " + plural(told, "reporter") + ". "),
    fl.fixed_not_told ? button(plural(fl.fixed_not_told, "fixed signal") + " not said back yet", { kind: "small quiet", key: "sq-flow-untold",
      "data-control": "square_flow", onclick: () => go({ state: "untold" }) }) : null,
    h("span", null, " Fixed outside Rihmasto: " + (fl.fixed_outside || 0) + ". "),
    h("span", null, "Median days from said to fixed: " + (days === null || days === undefined ? "not measured (no signal has both dates)" : days) + "."));
}
