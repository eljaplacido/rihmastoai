/* Telegram replies to an ask (kernel/telegram_threads.py, FR-ITR1): a reply in the Telegram group to the bot's message
   for an ask, or naming its id, is a proposed answer. A Telegram user is not signed in, so it answers nothing until a
   person accepts it here, signed as the persona the ask was put to. The row says "n Telegram replies · Accept as
   answer"; nothing shows when no reply waits. CSP-safe. */

import { h, fill, api, act, say, signed, needPerson, enc, button, chip } from "./core.js";
import { datum } from "./words.js";

let kept = { pid: null, at: 0, got: null };

function replies(pid) {
  const now = Date.now();
  if (kept.pid !== pid || now - kept.at > 5000 || !kept.got) {
    kept = { pid, at: now, got: api("GET", "/api/projects/" + enc(pid) + "/telegram/replies").then((d) => d.replies || []).catch(() => []) };
  }
  return kept.got;
}

export function telegramReplies(pid, a, again) {
  const holder = h("div", { class: "hl-tg", "data-key": "tg-replies:" + a.id });
  replies(pid).then((rows) => {
    const mine = rows.filter((r) => (r.asks || []).includes(a.id));
    if (!mine.length || !holder.isConnected) return;
    fill(holder, h("p", { class: "small" }, chip("info", "comment", mine.length + " Telegram repl" + (mine.length === 1 ? "y" : "ies"))),
      h("ul", { class: "plain small" }, mine.map((r) => {
        const opts = a.kind === "decision" && Array.isArray(a.options) && a.options.length ? a.options : null;
        const sel = opts ? h("select", { "aria-label": "Choice for " + a.id, "data-key": "tg-opt:" + r.id },
          opts.map((o) => h("option", { value: o, selected: o.toLowerCase() === String(r.words || "").trim().toLowerCase() || null }, o))) : null;
        return h("li", { "data-key": "tg-reply:" + r.id },
          h("b", null, r.from), ": ", datum(r.words), " ", sel, sel ? " " : null,
          button("Accept as answer", { icon: "check", kind: "tiny", key: "tg-accept:" + r.id, "data-control": "telegram_reply_accept",
            onclick: (e) => act(e.currentTarget.parentElement, async () => {
              if (!needPerson()) return;
              const body = sel ? Object.assign({ answer: sel.value }, signed()) : signed();
              const out = await api("POST", "/api/projects/" + enc(pid) + "/telegram/replies/" + enc(r.id) + "/accept", body);
              kept = { pid: null, at: 0, got: null };
              say(out.said, "good");
              await again();
            }) }));
      })));
  });
  return holder;
}
