/* Where it lives (FR-WHR1-AC-7; kernel/where_view.py, cockpit/understood_routes.py GET /api/projects/<pid>/where).
   One read-only card beside What this project is made of: a row per folder (on this computer, or the machine it is
   on), its origin and branches, CI with the machines its runners are on, deploy targets, the agent sessions seen
   (linking to the Swarm) and what Rihmasto cannot see, each with its source; anything not read says "not read" with
   why. The fixes are links: register the machine, label a runner's machine, add a folder as a part. Ask Rihma answers
   the same ("where does this project live?", "which machines run its CI?", "which project is <folder>?"), and the
   MCP tool rihma_which_project finds a folder's project through the same index.
   Export: whereLivesCard(pid), in aitools.js aiTools(). Classes only (the CSP): readiness.css. */

import { h, fill, icon, chip, api, enc, button, card, AuthError } from "./core.js";
import { pick } from "./words.js";
import { openAssistant, send as askRihma, takeThere } from "./assistant.js";

function folderRow(f) {
  return h("li", { class: "wl-row", "data-folder": f.label },
    h("b", null, f.label), h("code", { class: "wl-path small" }, f.path),
    h("span", { class: "wl-chips" }, f.here ? chip("good", "monitor", pick("on this computer", "here"))
      : f.read_over ? chip("accent", "server", "on " + f.machine + ", read over " + f.read_over)
        : chip("nm", "dashed", f.machine ? "on " + f.machine : "not on this computer"),
    f.role ? chip("neutral", "folder", f.role) : null));
}

function originLine(d) {
  const o = d.origin;
  const b = d.branches;
  return h("p", { class: "small", "data-key": "wl-origin" }, h("span", { class: "muted" }, "Origin: "),
    o.kind ? [chip("neutral", "link", o.kind), " ", o.slug || o.url || o.host || "", h("small", { class: "muted" }, " (" + o.source + ")")]
      : h("span", { class: "nm-text" }, o.source),
    h("br"), h("span", { class: "muted" }, "Branches: "),
    b.default || b.adopted || b.current ? ["default " + (b.default || "not read"), ", adopted " + (b.adopted || "not read"), ", current " + (b.current || "not read"),
      h("small", { class: "muted" }, " (" + b.source + ")")] : h("span", { class: "nm-text" }, b.source));
}

function ciLine(d) {
  if (!(d.ci || []).length) return h("p", { class: "small", "data-key": "wl-ci" }, h("span", { class: "muted" }, pick("Automatic checks: ", "CI: ")), h("span", { class: "nm-text" }, pick("no automatic check files read in its folders", "no CI files read in its folders")));
  return h("div", { class: "small", "data-key": "wl-ci" }, h("span", { class: "muted" }, pick("Automatic checks: ", "CI: ")),
    h("ul", { class: "plain" }, d.ci.map((c) => h("li", null, c.label + " (" + (c.files || []).join(", ") + ")",
      (c.runners || []).length ? [": ", c.runners.map((r, i) => [i ? "; " : "", chip(r.hosted === "self-hosted" ? "accent" : "neutral", "server",
        (r.hosted || "runner") + (r.machine ? " on " + r.machine : "") + ((r.labels || []).length ? " [" + r.labels.join(", ") + "]" : ""))])] : null))));
}

function sessionsLine(pid, d) {
  const s = d.sessions || {};
  const part = (name, x) => (!x ? name + ": not read" : x.count === null || x.count === undefined ? name + ": not read" + (x.why ? " (" + x.why + ")" : "")
    : name + ": " + x.count + (x.why ? " (" + x.why + ")" : ""));
  return h("p", { class: "small", "data-key": "wl-sessions" }, h("span", { class: "muted" }, "Agent sessions: "),
    part("Claude Code", s.claude_code), " · ", part("Cursor", s.cursor), " ",
    h("a", { href: "#/p/" + enc(pid) + "/swarm" }, "Open the Swarm"), s.why ? h("small", { class: "muted" }, " " + s.why) : null);
}

function body(pid, d) {
  if (!d.measured) return [h("p", { class: "nm-box small" }, icon("dashed"), " Not read: " + (d.why || "where it lives could not be read") + "."),
    ...(d.cannot_see || []).map((c) => h("p", { class: "small" }, c))];
  return [d.said ? h("p", { class: "small", "data-ud": "" }, d.said) : null,
    h("ul", { class: "wl-rows", "aria-label": "Its folders" }, (d.folders || []).map(folderRow)),
    originLine(d), ciLine(d),
    h("p", { class: "small", "data-key": "wl-deploy" }, h("span", { class: "muted" }, "Deploys: "),
      (d.deploy || []).length ? d.deploy.map((x) => x.label + " (" + x.file + ")").join("; ") : h("span", { class: "nm-text" }, "no deploy files read in its folders")),
    sessionsLine(pid, d),
    (d.cannot_see || []).length ? h("div", { class: "small", "data-key": "wl-cannot" }, h("b", null, pick("What Rihmasto cannot see", "Cannot see")),
      h("ul", null, d.cannot_see.map((c) => h("li", null, c)))) : null,
    (d.fixes || []).length ? h("div", { class: "btns" }, d.fixes.map((x, i) => button(x.label, { icon: "arrow-right", kind: "tiny", key: "wl-fix:" + i,
      "data-control": x.control || "where_lives", onclick: () => takeThere({ route: x.route, control: x.control }) }))) : null,
    h("p", { class: "small" }, button("Ask Rihma where it lives", { icon: "sparkles", kind: "tiny quiet", key: "wl-ask", control: "assistant",
      onclick: () => { openAssistant(); askRihma("Where does this project live, and which machines run its CI?"); } }))];
}

export function whereLivesCard(pid) {
  const holder = h("div", { "data-control": "where_lives" }, h("p", { class: "muted small" }, "Reading where it lives…"));
  const box = card({ title: pick("Where it lives", "Where it lives"), icon: "server", id: "wl-card", dataId: "where_lives",
    info: "Read from its folders, its git settings and its CI files, by rule. Nothing here changes anything." }, holder);
  api("GET", "/api/projects/" + enc(pid) + "/where").then((d) => {
    if (!d.applies) { box.hidden = true; return; }
    fill(holder, ...body(pid, d));
  }).catch((e) => { if (!(e instanceof AuthError)) fill(holder, h("p", { class: "nm-box small" }, icon("alert"), " Not read: " + e.message + ". Nothing here means none.")); });
  return box;
}
