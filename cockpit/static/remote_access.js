/* Open from another device (kernel/cockpit_address.py, kernel/cockpit_address_steps.py, FR-RMT1): a Settings card that
   says where links made now point (an observer link, an outside reviewer's link, a notice) and why, and walks a person
   through the steps from their own setup: this machine (done), their own devices through an HTTPS front such as
   `tailscale serve` with the cockpit restarted behind it, a teammate through IT's sign-in proxy, and an SSH tunnel as
   the fallback with its warning. The address others use is saved here (https, an origin only), signed; Test fetches it
   once from the cockpit's machine and records nothing. Ask Rihma answers "open Rihmasto on my phone" the same way, by
   rule (kernel/remote_access_chat.py). */

import { h, fill, icon, chip, api, card, button, say, signed, needPerson, act, AuthError, mayAct, PROPOSALS } from "./core.js";
import { pick, datum } from "./words.js";

const ROW = { display: "flex", flexWrap: "wrap", alignItems: "center", gap: "6px 8px", margin: "6px 0" };
const STATE = { done: ["good", "check-circle", "Done"], todo: ["warning", "arrow-right", "To do"], restart: ["warning", "refresh", "Restart needed"],
  fallback: ["neutral", "terminal", "Fallback"] };

const failed = (holder) => (e) => { if (!(e instanceof AuthError)) fill(holder, h("p", { class: "note warning" }, icon("alert"), h("span", null, e.message))); };

async function copy(text) {
  try { await navigator.clipboard.writeText(text); say("Copied: paste it in a terminal on this machine.", "good"); }
  catch (e) { say("Copy it by hand from the box.", "warning"); }
}

function commandRow(cmd) {
  return h("div", { style: ROW, class: "ra-cmd" }, h("code", { "data-ud": "", style: { flex: "1 1 220px", minWidth: "0", overflowWrap: "anywhere" } }, cmd),
    button("Copy", { icon: "link", kind: "small quiet", onclick: () => copy(cmd) }));
}

function stepRow(s, next) {
  const [tone, ic, word] = STATE[s.state] || STATE.todo;
  return h("li", { class: "ra-step" + (s.id === next ? " ra-next" : ""), "data-step": s.id, "data-state": s.state },
    h("div", { style: ROW }, chip(tone, ic, word), h("b", null, s.title), s.id === next ? chip("accent", "arrow-right", pick("Next", "Next")) : null),
    h("p", { class: "small" }, datum(s.says)), (s.commands || []).map(commandRow),
    s.route ? h("p", { class: "small" }, h("a", { href: s.route, "data-key": "ra-open:" + s.id }, pick("Open it", "Open"))) : null);
}

function draw(holder, d, again) {
  const may = mayAct(d.editors);
  const where = h("p", { class: "small", "data-key": "ra-now" }, icon("link"), " ", pick("Links made now point at ", "Links point at "), h("b", null, datum(d.url)),
    " (" + d.source_words + ") ", d.reachable_elsewhere ? chip("good", "globe", pick("Opens elsewhere", "Reachable")) : chip("warning", "alert", pick("Only on this machine", "Loopback only")));
  const input = h("input", { id: "ra-url", "data-key": "ra-url", type: "url", inputmode: "url", autocomplete: "off", maxlength: "300",
    placeholder: "https://your-front.example", value: d.stored || d.public_origin || "", "aria-label": pick("The address others use", "Address"),
    disabled: !may || null, style: { flex: "1 1 240px", minWidth: "0" } });
  const result = h("p", { class: "small", role: "status", "aria-live": "polite", "data-key": "ra-test-result" });
  const save = button(pick("Save the address", "Save"), { icon: "check", kind: "small primary", key: "ra-save", "data-control": "reach_address_set", disabled: !may || null,
    onclick: () => act(save.parentNode, async () => {
      if (!needPerson()) return;
      const r = await api("POST", "/api/reach/address", Object.assign({ url: input.value.trim() }, signed()));
      say(r.lines.join(" ") + (r.saved ? " Signed and recorded." : ""), "good");
      await again();
    }) });
  const clear = d.stored ? button(pick("Remove", "Remove"), { icon: "x", kind: "small quiet", key: "ra-remove", disabled: !may || null,
    onclick: () => act(clear.parentNode, async () => {
      if (!needPerson()) return;
      const r = await api("POST", "/api/reach/address", Object.assign({ url: "" }, signed()));
      say(r.lines.join(" "), "good");
      await again();
    }) }) : null;
  const test = button(pick("Test", "Test"), { icon: "activity", kind: "small", key: "ra-test", "data-control": "reach_address_test",
    onclick: () => act(test.parentNode, async () => {
      fill(result, h("span", { class: "muted" }, "Testing…"));
      const r = await api("POST", "/api/reach/address/test", Object.assign({ url: input.value.trim() }, signed()));
      fill(result, chip(r.ok ? "good" : "warning", r.ok ? "check-circle" : "alert", r.ok ? "Opens" : "Not yet"), " ", datum(r.says));
    }) });
  fill(holder, where, h("ol", { class: "plain ra-steps" }, d.steps.map((s) => stepRow(s, d.next))),
    h("div", { style: ROW }, h("label", { for: "ra-url", class: "vh" }, "The address others use"), input, save, clear, test), result,
    may ? null : h("p", { class: "muted small" }, icon("user"), " " + (d.editors.length > 1 ? "The developer or IT" : "IT") + " saves the address others use."));
}

export function remoteAccessCard() {
  const inner = h("div", { class: "ra-body" }, h("span", { class: "muted small" }, "Reading where links point…"));
  const again = () => api("GET", "/api/reach/address").then((d) => draw(inner, d, again)).catch(failed(inner));
  again();
  return h("div", { class: "ra-holder", "data-control": "reach_address" }, card({ title: pick("Open from another device", "Remote access"), icon: "globe", id: "set-reach",
    info: "The cockpit listens on this machine only. To open it on a phone or another computer, put an HTTPS front before it and save that address here: every "
      + "link Rihmasto makes then points there. Nothing is opened to the network by Rihmasto itself." }, inner));
}

// -- Ask Rihma's proposal: the same signed route a click calls ---------------------------------------------------

Object.assign(PROPOSALS, {
  reach_address_set: { words: ["Save the address others use", "globe"],
    describe: (a) => ["Links made on any machine point at " + a.url + (a.reason ? ". Reason: " + a.reason : "")],
    call: (a) => api("POST", "/api/reach/address", Object.assign({ url: a.url, reason: a.reason || "" }, signed())) },
});
