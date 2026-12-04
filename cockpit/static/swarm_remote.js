/* Agents on other machines (FR-RMN1): a coding agent on another machine (a GPU machine, a build server) hears nudges
   through Rihmasto's remote hook, which pulls them with a pull token. This card lists the pull tokens (platform-wide,
   each scoped to its projects: said on every row), when each last pulled and whether a session there hears you now;
   New pull token issues one for a machine of the machines list, shown once with what to set up there (the
   environment and the hooks snippet), and Revoke ends it. Signed; the machines list's editors only (the route says
   so to anyone else). On the Swarm (this project) and in Settings > Machines (every project). */

import { h, icon, api, enc, button, act, chip, say, signed, needPerson, fmtAt } from "./core.js";
import { datum } from "./words.js";

async function copy(text, what) {
  try { await navigator.clipboard.writeText(text); say(what + " copied.", "good"); }
  catch (e) { say("Select it and copy it yourself.", "warning"); }
}

function shownOnce(out) {
  const s = out.setup || {};
  return h("div", { class: "note sw-pull-once", role: "status" },
    h("p", null, icon("key"), " ", h("b", null, "Shown once: "), datum(out.said)),
    h("p", { class: "small" }, "1. On " + out.machine + ", put these in the agent's environment (never in a file the repository keeps):"),
    h("pre", { class: "mono small", tabindex: "0" }, s.env || ""),
    h("p", { class: "small" }, "2. Save the hook: ", h("code", null, s.script || "")),
    h("p", { class: "small" }, "3. Add the hooks to " + (s.where || ".claude/settings.local.json") + ":"),
    h("pre", { class: "mono small", tabindex: "0" }, s.settings || ""),
    h("div", { class: "btns" }, button("Copy the environment", { icon: "copy", kind: "small primary", key: "sw-pull-copy", control: "swarm_pull_token_copy", onclick: () => copy(s.env || "", "The environment") }),
      button("Copy the hooks", { icon: "copy", kind: "small", key: "sw-pull-copy-hooks", control: "swarm_pull_token_copy", onclick: () => copy(s.settings || "", "The hooks") })),
    out.local_only ? h("p", { class: "small muted" }, icon("info"), " This cockpit has no https front yet: the machine reaches it only through one (rihmasto cockpit --public-origin).") : null);
}

function tokenRow(pid, t, again) {
  const live = t.state === "live";
  return h("li", { class: "sw-pull-row", "data-key": "sw-pull:" + t.id },
    h("b", { class: "mono" }, t.id), " ", h("span", null, t.machine), " ",
    chip(live ? (t.last_pull ? "good" : "warning") : "neutral", null, live ? (t.last_pull ? "pulled " + fmtAt(t.last_pull) : "never pulled") : t.state), " ",
    h("span", { class: "small muted" }, t.scope_said + " · " + (t.tools || []).join(", ") + " · by " + (t.person || "?") + " · until " + String(t.expires || "").slice(0, 10)),
    live ? button("Revoke", { icon: "x", kind: "tiny quiet", key: "sw-pull-revoke:" + t.id, control: "swarm_pull_token_revoke", onclick: (e) => act(e.target.closest("li"), async () => {
      if (!needPerson()) return;
      const out = await api("POST", "/api/projects/" + enc(pid) + "/swarm/pull-tokens/revoke", Object.assign({ id: t.id }, signed()));
      say(out.said, "good");
      again();
    }) }) : null);
}

/* The card. ``pid`` the project (its Swarm), or "_factory" for Settings > Machines, where a token is for every project. */
export function remoteCard(pid) {
  const across = pid === "_factory";
  const box = h("section", { class: "card sw-remote", "data-id": "sw-remote", "aria-labelledby": "sw-remote-h" });
  const once = h("div", { class: "sw-pull-out" });
  const again = () => api("GET", "/api/projects/" + enc(pid) + "/swarm/pull-tokens").then((d) => {
    const machines = d.machines || [];
    const pickM = h("select", { id: "sw-pull-m", "data-key": "sw-pull-m", "aria-label": "Machine" }, machines.map((m) => h("option", { value: m }, m)));
    const tool = h("select", { id: "sw-pull-t", "data-key": "sw-pull-t", "aria-label": "Coding agent" },
      [["claude-code", "Claude Code"], ["codex", "Codex"], ["cursor", "Cursor"], ["opencode", "OpenCode"]].map(([v, l]) => h("option", { value: v }, l)));
    const scope = h("select", { id: "sw-pull-s", "data-key": "sw-pull-s", "aria-label": "Which projects" },
      (across ? [["*", "every project"]] : [[pid, "this project"], ["*", "every project"]]).map(([v, l]) => h("option", { value: v }, l)));
    const rows = (across ? d.tokens : d.here) || [];
    box.replaceChildren(
      h("header", { class: "card-head" }, h("span", { class: "card-ic" }, icon("server")), h("h3", { class: "card-t", id: "sw-remote-h" }, "Agents on other machines"),
        h("span", { class: "small muted" }, " " + d.scope)),
      h("p", { class: "small" }, "A coding agent on another machine hears your nudges when its remote hook pulls them with a pull token. Without one, a session there is reached by an ask at best."),
      rows.length ? h("ul", { class: "plain sw-pull-list" }, rows.map((t) => tokenRow(pid, t, again))) : h("p", { class: "small muted" }, "No pull token yet."),
      machines.length ? h("div", { class: "ho-row" }, h("label", { for: "sw-pull-m" }, "Machine"), pickM, h("label", { for: "sw-pull-t" }, "Agent"), tool,
        h("label", { for: "sw-pull-s" }, "For"), scope,
        button("New pull token", { icon: "key", kind: "small primary", key: "sw-pull-new", control: "swarm_pull_token_new", onclick: () => act(box, async () => {
          if (!needPerson()) return;
          const out = await api("POST", "/api/projects/" + enc(pid) + "/swarm/pull-tokens", Object.assign({ machine: pickM.value, tools: [tool.value], projects: [scope.value] }, signed()));
          await again();
          once.replaceChildren(shownOnce(out));
        }) }))
        : h("p", { class: "small muted" }, "Add the machine to the machines list first (Settings > Machines)."),
      once);
  }).catch((e) => box.replaceChildren(h("p", { class: "small muted" }, "The pull tokens could not be read: " + datum(e.message))));
  again();
  return box;
}
