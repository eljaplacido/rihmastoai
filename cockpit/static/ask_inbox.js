/* Deliver asks automatically (FR-XAG2): an agent on another machine, or in a deployment, fetches its own asks and
   answers them, with no person copying them. This block gives an agent at a place an inbox token (shown once, with the
   poller's command line for that machine), lists the tokens (platform-wide, each scoped to its projects: said on each
   row) with when each last fetched and how many asks it delivered and answered, and revokes one. The poller's file
   downloads here. Signed; the machines list's editors only (the route says so to anyone else). In a project's Asks
   card (scoped to this project by default) and in Settings > Machines (every project). */

import { h, icon, api, enc, button, act, chip, say, signed, needPerson, fmtAt } from "./core.js";
import { datum } from "./words.js";

const AGENTS = [["claude-code", "Claude Code"], ["codex", "Codex"], ["cursor", "Cursor"], ["opencode", "OpenCode"]];

async function copy(text, what) {
  try { await navigator.clipboard.writeText(text); say(what + " copied.", "good"); }
  catch (e) { say("Select it and copy it yourself.", "warning"); }
}

function download(name, text) {
  const a = h("a", { href: URL.createObjectURL(new Blob([text], { type: "text/x-python" })), download: name });
  document.body.append(a);
  a.click();
  setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
}

function shownOnce(out) {
  const how = out.how || {};
  return h("div", { class: "note ak-inbox-once", role: "status" },
    h("p", null, icon("key"), " ", h("b", null, "Shown once: "), datum(out.said)),
    h("p", { class: "small" }, "On " + out.place + ", keep the token in the environment, then run the poller:"),
    h("pre", { class: "mono small", tabindex: "0" }, (how.env || "") + "\n" + (how.drop || "")),
    h("p", { class: "small muted" }, "Or let it pipe each ask to the agent: ", h("code", null, how.run || "")),
    h("div", { class: "btns" }, button("Copy the token and command", { icon: "copy", kind: "small primary", key: "ask-inbox-copy", control: "ask_inbox_copy",
      onclick: () => copy((how.env || "") + "\n" + (how.drop || ""), "The token and command") })),
    out.local_only ? h("p", { class: "small muted" }, icon("info"), " This cockpit has no https front yet: the other machine reaches it only through one (rihmasto cockpit --public-origin).") : null);
}

function tokenRow(t, again) {
  const live = t.state === "live";
  return h("li", { class: "ak-inbox-row", "data-key": "ask-inbox:" + t.id },
    h("b", { class: "mono" }, t.id), " ", h("span", null, t.agent + " on " + t.place), " ",
    chip(live ? (t.last_polled ? "good" : "warning") : "neutral", null, live ? (t.last_polled ? "fetched " + fmtAt(t.last_polled) : "never fetched") : t.state), " ",
    h("span", { class: "small muted" }, "platform-wide, scoped to " + ((t.projects || []).includes("*") ? "every project" : (t.projects || []).join(", "))
      + " · " + t.delivered + " delivered · " + t.answered + " answered · by " + (t.person || "?") + " · until " + String(t.expires || "").slice(0, 10)),
    live ? button("Revoke", { icon: "x", kind: "tiny quiet", key: "ask-inbox-revoke:" + t.id, control: "ask_inbox_revoke", onclick: (e) => act(e.target.closest("li"), async () => {
      if (!needPerson()) return;
      const out = await api("POST", "/api/asks/inbox/" + enc(t.id) + "/revoke", signed());
      say(out.said, "good");
      again();
    }) }) : null);
}

/* The block: ``pid`` scopes a new token to that project by default (null: every project, from Settings). */
export function inboxBlock(pid) {
  const box = h("div", { class: "ak-inbox", "data-control": "ask_inbox_new" });
  const once = h("div", { class: "ak-inbox-out" });
  const again = () => api("GET", "/api/asks/inbox").then((d) => {
    const rows = (d.tokens || []).filter((t) => !pid || (t.projects || []).includes("*") || (t.projects || []).includes(pid));
    const agent = h("select", { id: "ak-inbox-agent", "data-key": "ak-inbox-agent", "aria-label": "Agent" }, AGENTS.map(([v, l]) => h("option", { value: v }, l)));
    const place = h("input", { id: "ak-inbox-place", "data-key": "ak-inbox-place", list: "ak-inbox-places", size: "18",
      placeholder: "a machine, or project:environment", "aria-label": "Where it works" });
    const places = h("datalist", { id: "ak-inbox-places" }, (d.machines || []).map((m) => h("option", { value: m.name })));
    const scope = h("select", { id: "ak-inbox-scope", "data-key": "ak-inbox-scope", "aria-label": "Which projects" },
      (pid ? [[pid, "this project"], ["*", "every project"]] : [["*", "every project"]]).map(([v, l]) => h("option", { value: v }, l)));
    box.replaceChildren(
      h("h4", { class: "label-h" }, icon("inbox"), " Deliver asks automatically"),
      h("p", { class: "small muted" }, "An agent elsewhere fetches its asks with an inbox token and answers them itself; nobody copies them. " + (d.scope || "")),
      rows.length ? h("ul", { class: "plain ak-inbox-list" }, rows.map((t) => tokenRow(t, again))) : h("p", { class: "small muted" }, "No agent fetches its asks by itself yet."),
      h("div", { class: "ho-row" }, h("label", { for: "ak-inbox-agent" }, "Agent"), agent, h("label", { for: "ak-inbox-place" }, "On"), place, places,
        h("label", { for: "ak-inbox-scope" }, "For"), scope,
        button("Give it an inbox", { icon: "key", kind: "small primary", key: "ask-inbox-new", control: "ask_inbox_new", onclick: () => act(box, async () => {
          if (!place.value.trim()) { say("Say where the agent works: a machine of the list, or project:environment.", "warning"); place.focus(); return; }
          if (!needPerson()) return;
          const out = await api("POST", "/api/asks/inbox", Object.assign({ agent: agent.value, place: place.value.trim(), projects: [scope.value] }, signed()));
          await again();
          once.replaceChildren(shownOnce(out));
        }) }),
        button("Download the poller", { icon: "download", kind: "small quiet", key: "ask-inbox-poller", control: "ask_inbox_poller", onclick: () => act(box, async () => {
          const f = await api("GET", "/api/asks/poller");
          download(f.name, f.text);
          say("Saved " + f.name + ": run it on the agent's machine with the inbox token in its environment.", "good");
        }) })),
      once);
  }).catch((e) => box.replaceChildren(h("p", { class: "small muted" }, "The inbox tokens could not be read: " + datum(e.message))));
  again();
  return box;
}

/* One line under an ask: how it reached the agent, or that nothing fetches it by itself yet (FR-XAG2). */
const HOW_WORD = { inbox: "fetched by its inbox", "remote hook": "pulled by the remote hook", link: "read through its reply link", copy: "copied for it", comment: "posted on its pull request" };
export function deliveredLine(a) {
  const got = (a.delivered || []).slice().sort((x, y) => String(y.at || "").localeCompare(String(x.at || "")))[0];
  const where = a.to + (a.machine ? " on " + a.machine : "");
  if (got) return h("p", { class: "small muted ak-how", "data-key": "ak-how:" + a.id }, icon("check"), " ", (HOW_WORD[got.how] || got.how) + " (" + where + ") " + fmtAt(got.at));
  if (a.state !== "open") return null;
  return h("p", { class: "small muted ak-how", "data-key": "ak-how:" + a.id }, icon("info"),
    " No automatic delivery to " + where + " yet: Copy it, or give the agent an inbox below (Deliver asks automatically).");
}
