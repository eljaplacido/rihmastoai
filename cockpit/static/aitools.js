/* "AI tools in this project" and "Work on it from your IDE" (FR-AGC1, docs/guides/ide-and-rihmasto.md), on the
   overview of an adopted or attached project. The first card says how the team's AI coding tools are set up:
   its instructions (CLAUDE.md, AGENTS.md, Cursor rules and the rest), skills, subagents, slash commands, hooks
   and permissions and MCP servers, each with where it is; nothing found is run. The second gives ready-to-paste
   MCP configuration for Claude Code, Cursor and Codex pointing at Rihmasto's own MCP server, how a developer's
   change comes back, and the section to paste into their own AGENTS.md or CLAUDE.md: Rihmasto never writes
   into the person's folder. Both read GET /api/projects/<pid>/ai-tools, which records nothing. */

import { S, h, fill, icon, chip, api, enc, card, button, say, plural, withName, signed, needPerson, AuthError } from "./core.js";
import { pick, technical, emptyState } from "./words.js";
import { obsToolsGroup } from "./agentobs.js";
// >>> conn: Test connection everywhere (FR-RCH2, FR-RCH3)
import { testControl } from "./conntest.js";
// <<< conn
// >>> pru: where it lives, beside what it is made of (FR-WHR1-AC-7)
import { whereLivesCard } from "./wherelives.js";
// <<< pru

const GROUPS = [
  ["instructions", "Project instructions", "file-check"],
  ["skills", "Skills", "sparkles"],
  ["agents", "Subagents", "bot"],
  ["commands", "Slash commands", "terminal"],
  ["settings", "Hooks and permissions", "shield"],
  ["mcp", "MCP servers", "plug"],
  ["personal", "Personal settings", "user"],
];

async function copyText(text, what) {
  try { await navigator.clipboard.writeText(text); say(what + " copied.", "good"); } catch (e) { say("Copy it by hand from the box.", "warning"); }
}

function saveText(text, name) {
  const a = h("a", { href: URL.createObjectURL(new Blob([text], { type: "text/markdown" })), download: name, class: "vh" });
  document.body.append(a);
  a.click();
  setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
}

const path = (p) => h("code", { class: "ait-path" }, p);
// `code` in a line of text, as code.
const md = (text) => String(text).split(/`([^`]+)`/).map((part, i) => (i % 2 ? h("code", null, part) : part));

function line(e) {
  const bits = [path(e.path), h("span", { class: "ait-tool" }, e.tool || "")];
  if (e.sub === "instructions") bits.push(h("small", { class: "ait-why" }, (/^when /.test(e.applies_to) ? "Applies " : "Applies to ")
    + e.applies_to + (e.description ? ". " + e.description : "")));
  else if (e.sub === "skill") bits.push(h("small", { class: "ait-why" }, e.name + ": " + (e.description || "no description")
    + (e.files && e.files.length ? " · " + plural(e.files.length, "bundled file") + ", listed, never run" : "")));
  else if (e.sub === "agent") bits.push(h("small", { class: "ait-why" }, e.name + ": " + (e.description || "no description") + (e.tools ? " · tools: " + e.tools : "")));
  else if (e.sub === "command") bits.push(h("small", { class: "ait-why" }, e.name + (e.description ? ": " + e.description : "")));
  else if (e.sub === "settings") {
    const hooks = (e.hooks || []).map((x) => x.event + (x.matchers.length ? " on " + x.matchers.join(", ") : "")).join("; ") || "no hooks";
    const rules = Object.entries(e.permissions || {}).filter(([, v]) => v.length).map(([k, v]) => k + ": " + v.join(", ")).join(" · ");
    bits.push(h("small", { class: "ait-why" }, "Hooks: " + hooks + ". " + (rules || "No permission rules.")
      + (e.rules_not_shown ? " " + plural(e.rules_not_shown, "rule") + " not shown: may hold a secret." : "")
      + " Hook commands and environment values are never read or run."));
  } else if (e.sub === "mcp") {
    bits.push(h("small", { class: "ait-why" }, (e.servers || []).map((s) => s.name + " (" + s.transport
      + (s.command ? ", " + s.command : s.host ? ", " + s.host : "") + ")").join(", ") || "no servers"));
  } else if (e.sub === "personal") bits.push(h("small", { class: "ait-why" }, "One person's: listed, never read."));
  return h("li", { class: "ait-row" }, bits);
}

function toolsCard(ctx, extra) {
  const groups = GROUPS.map(([key, label, ic]) => {
    const rows = ctx[key] || [];
    if (!rows.length) return null;
    return h("div", { class: "ait-group" }, h("h4", null, icon(ic), label, h("span", { class: "ait-n" }, String(rows.length))),
      h("ul", { class: "plain ait-list" }, rows.map(line)));
  });
  const stated = (ctx.stated || []).length ? h("div", { class: "ait-group" }, h("h4", null, icon("play"), "Commands the instructions state"),
    h("ul", { class: "plain ait-list" }, ctx.stated.map((s) => h("li", { class: "ait-row" }, h("span", { class: "ait-tool" }, s.kind),
      h("code", { class: "ait-path" }, s.command), h("small", { class: "ait-why" }, s.file + ", line " + s.line))))) : null;
  const notRead = (ctx.not_read || []).length ? h("p", { class: "small muted" }, "Not read: "
    + ctx.not_read.map((x) => x.path + " (" + x.not_read + ")").join("; ")) : null;
  const body = ctx.found ? [groups, stated, notRead,
    (ctx.skills || []).length || (ctx.mcp || []).length ? h("p", { class: "note ait-note" }, icon("info"), h("span", null, ctx.catalogue_note)) : null]
    : [emptyState("aitools", null, { what: pick("The team has not set up instructions for AI coding tools in this code.",
      "No AI tool configuration was found in the repository: no CLAUDE.md, AGENTS.md, Cursor rules, skills or MCP servers.") })];
  return card({ title: "AI tools in this project", icon: "bot", id: "ait", cls: "ait-card", dataId: "ai_tools",
    info: "How the team's AI coding tools are set up, read by rule from the committed repository. Rihmasto's panels and builders follow the same conventions; nothing found is ever run." },
  h("div", { "data-control": "ai_tools" }, body, extra || null, h("p", { class: "small muted" }, "Read from ", h("span", { "data-ud": "" }, ctx.read_from || "the code"), ".")));
}

function snippet(label, text, key) {
  return h("div", { class: "ait-snip" },
    h("div", { class: "ait-snip-h" }, h("span", null, label), button("Copy", { icon: "copy", kind: "small quiet", key: "ide-copy:" + key,
      onclick: () => copyText(text, label) })),
    h("pre", { class: "code snippet", tabindex: "0", "aria-label": label }, text));
}

function ideCard(out) {
  const ide = out.ide;
  const who = ide.signed_as.person === "<your name>" ? h("p", { class: "small muted" }, icon("user"),
    " Say who you are in the person menu to have your name in it; until then it reads <your name>.") : null;
  const tools = [
    ["claude", "Claude Code", [snippet(ide.claude_code.file + " in your clone", JSON.stringify(ide.claude_code.json, null, 2), "claude-json"),
      snippet("or from the command line", ide.claude_code.command, "claude-cmd")]],
    ide.antigravity ? ["antigravity", "Antigravity CLI (agy)", [
      snippet("from the command line", ide.antigravity.command, "agy-cmd"),
      snippet("or " + ide.antigravity.file, JSON.stringify(ide.antigravity.json, null, 2), "agy-json")]] : null,
    ["cursor", "Cursor", [snippet(ide.cursor.file, JSON.stringify(ide.cursor.json, null, 2), "cursor-json")]],
    ["codex", "Codex", [snippet(ide.codex.file, ide.codex.toml, "codex-toml")]],
  ].filter(Boolean).map(([key, label, body], i) => h("details", { class: "ait-ide", open: i === 0 || null, "data-key": "ide:" + key },
    h("summary", null, label), body));
  const section = out.section;
  // A developer's setup: in plain sight for a technical reader, folded for a business reader (words.js).
  const fold = (body) => (technical() ? body : h("details", { class: "ait-ide" }, h("summary", null,
    "For developers: connect their AI coding tools to this project"), body));
  return card({ title: technical() ? "Work on it from your IDE" : "Work on it from a developer's own tools", icon: "code", id: "ide", cls: "ait-card", dataId: "ide_setup",
    info: "The IDE and the terminal are the inner loop; Rihmasto is the outer loop. They meet in the repository, over Rihmasto's MCP server and in your conventions file." },
  fold(h("div", { "data-control": "ide_setup" },
    connectRow(out),
    h("p", { class: "small" }, "Point your IDE's agent at Rihmasto's MCP server: it sees the contract and what waits on a decision, and can file a change. It decides nothing."),
    who, tools, h("p", { class: "small muted" }, ide.note),
    h("h4", { class: "ait-sub" }, "How your change comes back"),
    h("ul", { class: "ait-back" }, out.comes_back.map((x) => h("li", null, md(withName(x))))),
    h("h4", { class: "ait-sub" }, out.section_title),
    h("p", { class: "small" }, "Paste it into your project's AGENTS.md or CLAUDE.md yourself: Rihmasto never writes into your folder or repository."),
    h("div", { class: "chips", "data-control": "ide_section" },
      button("Copy the section", { icon: "copy", kind: "small", key: "ide-section:copy", onclick: () => copyText(section, "The section") }),
      button("Download it", { icon: "download", kind: "small quiet", key: "ide-section:download", onclick: () => saveText(section, out.section_file) })),
    h("details", { class: "ait-ide" }, h("summary", null, "Show the section"),
      h("pre", { class: "code snippet", tabindex: "0", "aria-label": out.section_title }, section)))));
}

// Connect it for me (FR-IDE2): Rihmasto adds its MCP server (Claude Code's local scope, or your own Cursor settings)
// and Claude Code's session-start hook in the project's folder, in your name. Ask Rihma does the same.
function connectRow(out) {
  const pid = out.pid || (S.route && S.route.pid);
  const said = h("p", { class: "small", "aria-live": "polite", "data-key": "ide-connect-said" });
  const go = (tool, label) => button(label, { icon: "plug", kind: "small primary", key: "ide-connect:" + tool, onclick: async () => {
    if (!needPerson()) return;
    fill(said, "Connecting " + label.replace("Connect ", "") + "…");
    try {
      const r = await api("POST", "/api/projects/" + enc(pid) + "/ide/connect", Object.assign({ tool }, signed()));
      fill(said, chip("good", "check-circle", "Done"), " MCP: " + r.mcp + (r.hook ? "; session-start hook: " + r.hook : "") + " in " + r.folder + ". " + r.next);
      say(label.replace("Connect ", "") + " is connected to Rihmasto", "good");
    } catch (e) {
      fill(said, chip("warning", "alert", "Not connected"), " " + e.message);
    }
  } });
  return h("div", { class: "ait-connect", "data-control": "ide_connect" },
    h("p", { class: "small" }, h("b", null, "Let Rihmasto set it up: "), "it connects your coding agent in this project's folder, in your name, without touching the repository's committed files."),
    h("div", { class: "chips" }, go("claude", "Connect Claude Code"), go("cursor", "Connect Cursor")),
    said);
}

// What the project is made of (FR-PRT1): its main source and the other repositories and folders added as parts,
// each with where work happened in the last week; a folder is added here, signed, or by asking Rihma.
function partsCard(pid) {
  const body = h("div", { "data-control": "parts" }, h("p", { class: "muted small" }, "Reading the parts…"));
  const paint = () => api("GET", "/api/projects/" + enc(pid) + "/parts").then((out) => {
    const rows = (out.parts || []).map((r) => h("li", { class: "ait-part", "data-key": "part:" + r.label },
      h("b", null, r.main ? "Main source" : r.label), " ", h("span", { class: "muted small mono" }, r.path),
      h("div", { class: "small" }, !r.reachable ? (r.why || "not on this machine")
        : r.kind === "git" ? plural(r.commits_recent || 0, pick("saved change", "commit")) + " this week" + (r.last_commit ? ", last: " + r.last_commit.subject : "") + (r.uncommitted ? "; " + r.uncommitted + " not committed" : "")
          : plural(r.changed_recent || 0, "file") + " changed this week" + ((r.newest || []).length ? "; newest: " + r.newest.slice(0, 3).join(", ") : "")),
      r.main ? null : removePart(pid, r, paint)));
    const path = h("input", { type: "text", class: "inp", placeholder: "C:\\path\\to\\another\\repo-or-folder", "aria-label": "A folder this project is made of" });
    const add = button("Add as a part", { icon: "plus", kind: "small", key: "part-add", onclick: async () => {
      if (!needPerson() || !path.value.trim()) return;
      try {
        await api("POST", "/api/projects/" + enc(pid) + "/parts", Object.assign({ path: path.value.trim() }, signed()));
        say("Added as a part", "good");
        paint();
      } catch (e) { say("Not added: " + e.message, "warning"); }
    } });
    fill(body, h("ul", { class: "plain ait-parts" }, rows), h("div", { class: "chips" }, path, add,
      // >>> conn: is the folder there, and may it be read? (FR-RCH2)
      testControl("parts.folder", () => path.value, { pid, input: path, label: "Test the folder" }),
      // <<< conn
    ));
  }).catch((e) => { if (!(e instanceof AuthError)) fill(body, h("p", { class: "muted small" }, e.message)); });
  paint();
  return card({ title: "What this project is made of", icon: "layers", id: "parts", cls: "ait-card", dataId: "parts",
    info: "A product often lives in several repositories and folders. Rihmasto reads each where it is and copies nothing." }, body);
}

// Take a part out of the project, signed; its folder is untouched (the same as asking Rihma "remove the <name> part").
function removePart(pid, r, paint) {
  return button("Remove", { icon: "x", kind: "small quiet", key: "part-remove:" + r.label, "data-control": "parts_remove",
    aria: "Remove the part " + r.label + " (its folder is untouched)", onclick: async () => {
      if (!needPerson()) return;
      try {
        await api("POST", "/api/projects/" + enc(pid) + "/parts", Object.assign({ remove: r.path }, signed()));
        say("Removed the part " + r.label + "; its folder is untouched", "good");
        paint();
      } catch (e) { say("Not removed: " + e.message, "warning"); }
    } });
}

// The two cards, filled in once the project's repository is read; null for a project Rihmasto builds itself.
export function aiTools(p) {
  const kind = p.meta.source_kind;
  if (kind !== "adopted" && kind !== "attached") return null;
  const holder = h("div", { class: "two ait", "aria-busy": "true" }, h("p", { class: "muted small" }, "Reading how the AI tools here are set up…"));
  const q = "?persona=" + enc(S.persona) + "&person=" + enc((S.person || "").trim());
  api("GET", "/api/projects/" + enc(p.meta.id) + "/ai-tools" + q).then((out) => {
    holder.removeAttribute("aria-busy");
    if (!out.applies) { fill(holder); holder.hidden = true; return; }
    fill(holder, partsCard(p.meta.id), whereLivesCard(p.meta.id), toolsCard(out.context, obsToolsGroup(p.meta.id, out.agent_observability)), ideCard(out));   // FR-OBS1, FR-PRT1
  }).catch((e) => {
    if (e instanceof AuthError) return;
    holder.removeAttribute("aria-busy");
    fill(holder, h("p", { class: "muted small" }, chip("warning", "alert", "Not read"), " " + e.message));
  });
  return holder;
}

// The material map's group for these files: "How AI tools here are set up" (scan.js).
export const SUB_LABEL = { instructions: "project instructions", skill: "skill", skill_file: "a skill's bundled file",
  agent: "subagent", command: "slash command", settings: "hooks and permissions", mcp: "MCP servers", personal: "personal settings" };
