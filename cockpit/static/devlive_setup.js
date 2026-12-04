/* Development now's set-up (FR-DEV3, FR-DEV4): turning reading on for an ssh machine, a relay token shown once, an
   import by hand, forgetting a machine's reading, a folder on a machine made a project's, the relay tokens and
   "Report from any tool". Every write is signed with the person and persona of the person chip and goes to the
   kernel's own routes (cockpit/devlive_routes.py); the kernel decides whether it stands. Ask Rihma's proposals
   (kernel/devlive_chat.py) call the same routes through PROPOSALS. */

import { h, icon, api, enc, button, act, fill, chip, say, signed, needPerson, openModal, closeModal, PROPOSALS } from "./core.js";
import { datum, pick, localDateTime } from "./words.js";

async function copyOut(text, what) {
  try { await navigator.clipboard.writeText(text); say(what + " copied.", "good"); }
  catch (e) { say("Copy it by hand from the box.", "warning"); }
}

function field(id, label, el) {
  return h("label", { class: "dl-field", for: id }, h("span", { class: "small" }, label), el);
}

// -- the writes -----------------------------------------------------------------------------------------------------

export const call = {
  reading: (machine, on) => api("POST", "/api/devlive/reading", Object.assign({ machine, on: !!on }, signed())),
  token: (machine, projects, days) => api("POST", "/api/devlive/tokens", Object.assign({ machine, projects, days }, signed())),
  revoke: (id, why) => api("POST", "/api/devlive/tokens/revoke", Object.assign({ id, why: why || "" }, signed())),
  importLines: (machine, lines) => api("POST", "/api/devlive/import", Object.assign({ machine, lines }, signed())),
  forget: (machine) => api("POST", "/api/devlive/forget", Object.assign({ machine }, signed())),
  folder: (pid, machine, path) => api("POST", "/api/projects/" + enc(pid) + "/devlive/folder", Object.assign({ machine, path }, signed())),
  pull: (machine) => api("GET", "/api/devlive/pull?machine=" + enc(machine)),
};

export function readingButton(m, again) {
  const on = !!(m.reading && m.reading.on);
  return button(on ? "Turn off reading" : "Turn on reading", { icon: on ? "pause" : "play", kind: "small", key: "dl-reading:" + m.machine,
    "data-control": "devlive_reading", onclick: (e) => act(e.currentTarget.parentElement, async () => {
      if (!needPerson()) return;
      const out = await call.reading(m.machine, !on);
      say(out.said, "good");
      again();
    }) });
}

export function readNowButton(m, again) {
  return button("Read now", { icon: "refresh", kind: "small", key: "dl-read:" + m.machine, "data-control": "devlive_pull",
    onclick: (e) => act(e.currentTarget.parentElement, async () => {
      const out = await call.pull(m.machine);
      say(out.said, out.verdict === "ok" ? "good" : "warning");
      again();
    }) });
}

export function forgetButton(m, again) {
  return button("Forget this machine's reading", { icon: "x", kind: "small quiet", key: "dl-forget:" + m.machine, "data-control": "devlive_forget",
    onclick: () => {
      const go = button("Forget " + m.events + " events", { icon: "x", kind: "small danger", key: "dl-forget-ok",
        onclick: (e) => act(e.currentTarget.parentElement, async () => {
          if (!needPerson()) return;
          const out = await call.forget(m.machine);
          closeModal();
          say(out.said, "good");
          again();
        }) });
      openModal("Forget " + m.machine + "'s reading?", h("div", null,
        h("p", null, "The " + m.events + " development events read from " + m.machine + " are removed from Rihmasto. Nothing on " + m.machine + " changes; it is signed and recorded with the count only."),
        h("div", { class: "btns" }, go)), { icon: "x" });
    } });
}

export function importButton(m, again) {
  const file = h("input", { type: "file", accept: ".jsonl,.json,.txt", id: "dl-import-file-" + m.machine, "data-key": "dl-import-file:" + m.machine,
    "aria-label": "The probe's output for " + m.machine });
  return button("Import a reading", { icon: "upload", kind: "small", key: "dl-import:" + m.machine, "data-control": "devlive_import",
    onclick: () => {
      const out = h("div", { role: "status", "aria-live": "polite" });
      const go = button("Import", { icon: "upload", kind: "small primary", key: "dl-import-ok",
        onclick: (e) => act(e.currentTarget.parentElement, async () => {
          if (!needPerson() || !file.files || !file.files[0]) { say("Pick the file the probe printed first.", "warning"); return; }
          const got = await call.importLines(m.machine, await file.files[0].text());
          fill(out, h("p", null, datum(got.said)), got.refused && got.refused.length
            ? h("ul", { class: "small" }, got.refused.slice(0, 10).map((r) => h("li", null, "line " + r.line + ": " + r.why))) : null);
          again();
        }) });
      openModal("Import a reading of " + m.machine, h("div", null,
        h("ol", { class: "small" }, h("li", null, "Download the probe below (Report from any tool) and copy it to " + m.machine + "."),
          h("li", null, h("span", null, "Run it there: "), h("code", null, "python devprobe.py --print > dev.jsonl")),
          h("li", null, "Pick that file here and Import.")),
        field("dl-import-file-" + m.machine, "The file", file), h("div", { class: "btns" }, go), out), { icon: "upload" });
    } });
}

// -- the relay token, shown once ------------------------------------------------------------------------------------

function shownOnce(got) {
  const how = got.how || {};
  const ways = [["relay", "The relay"], ["otel", "OpenTelemetry"], ["curl", "curl"], ["mcp", "MCP"]].filter(([k]) => how[k]);
  return h("div", { class: "dl-once" },
    h("p", null, chip("warning", "alert", "shown once"), " ", datum(got.said)),
    h("pre", { class: "dl-token mono", "data-ud": "" }, got.token),
    h("div", { class: "btns" }, button("Copy the token", { icon: "copy", kind: "small primary", key: "dl-token-copy", "data-control": "devlive_token_copy",
      onclick: () => copyOut(got.token, "The token") })),
    got.local_only ? h("p", { class: "small muted" }, "This cockpit is reached on this computer only: a relay elsewhere needs its trusted https front.") : null,
    ways.map(([k, label]) => h("details", { class: "dl-how" }, h("summary", null, label), h("pre", { class: "mono small", "data-ud": "" }, how[k]),
      button("Copy", { icon: "copy", kind: "small", key: "dl-token-how:" + k, onclick: () => copyOut(how[k], label) }))));
}

export function tokenNewButton(machines, projects, again, preset) {
  return button("New token", { icon: "key", kind: "small primary", key: "dl-token-new", "data-control": "devlive_token_new",
    onclick: () => {
      const mSel = h("select", { id: "dl-token-machine", "data-key": "dl-token-machine" },
        machines.filter((m) => !m.here && m.registered).map((m) => h("option", { value: m.machine, selected: m.machine === preset ? true : null }, m.machine)));
      const pSel = h("select", { id: "dl-token-projects", "data-key": "dl-token-projects" },
        h("option", { value: "*" }, "All projects"), (projects || []).map((p) => h("option", { value: p.id }, p.title || p.id)));
      const days = h("input", { id: "dl-token-days", "data-key": "dl-token-days", type: "number", min: "1", max: "90", value: "30" });
      const out = h("div", { role: "status", "aria-live": "polite" });
      const go = button("Issue the token", { icon: "key", kind: "small primary", key: "dl-token-issue",
        onclick: (e) => act(e.currentTarget.parentElement, async () => {
          if (!needPerson()) return;
          const got = await call.token(mSel.value, [pSel.value], Number(days.value) || 30);
          fill(out, shownOnce(got));
          again();
        }) });
      openModal("A relay token", h("div", null,
        h("p", { class: "small" }, "A relay token lets one machine report its development to this cockpit for one person and the projects you pick. It is shown once and kept only as a hash."),
        machines.some((m) => !m.here && m.registered) ? [field("dl-token-machine", "Machine", mSel), field("dl-token-projects", "Projects", pSel),
          field("dl-token-days", "Days (1 to 90)", days), h("div", { class: "btns" }, go)]
          : h("p", { class: "muted" }, "Add the machine first in Settings, Machines."), out), { icon: "key", wide: true });
    } });
}

export function tokensCard(tokens, machines, projects, again) {
  const rows = (tokens || []).map((t) => h("li", { class: "dl-token-row", "data-key": "dl-token:" + t.id },
    h("b", { class: "mono" }, t.id), " ", h("span", null, t.machine), " ",
    chip(t.state === "live" ? "good" : "neutral", null, t.state || "active"),
    h("span", { class: "small muted" }, " " + ((t.projects || []).includes("*") ? "all projects" : (t.projects || []).join(", "))
      + " · until " + localDateTime(t.expires) + " · " + (t.last_used_at ? "last used " + localDateTime(t.last_used_at) : "never used")
      + " · " + t.received + " received, " + t.refused + " refused" + (t.claimed_other ? ", " + t.claimed_other + " claimed another" : "")),
    t.state === "live" ? button("Revoke", { icon: "x", kind: "small quiet", key: "dl-token-revoke:" + t.id, "data-control": "devlive_token_revoke",
      onclick: (e) => act(e.currentTarget.parentElement, async () => {
        if (!needPerson()) return;
        const out = await call.revoke(t.id);
        say(out.said, "good");
        again();
      }) }) : null));
  return h("section", { class: "card dl-tokens", "data-key": "dl-tokens", "aria-labelledby": "dl-tokens-h" },
    h("header", { class: "card-head" }, h("span", { class: "card-ic" }, icon("key")), h("h3", { class: "card-t", id: "dl-tokens-h" }, "Relay tokens"),
      h("span", { class: "card-tools" }, chip("info", null, "All projects"), tokenNewButton(machines, projects, again))),
    rows.length ? h("ul", { class: "dl-list" }, rows)
      : h("p", { class: "muted" }, "No relay token. A token lets a machine report to this cockpit; it is shown once."));
}

// -- Report from any tool -------------------------------------------------------------------------------------------

export function intakeHelp(intake, pid) {
  const tok = "<relay token>";
  const proj = pid || "<project>";
  const ways = {
    relay: "python devprobe.py --post " + (intake.front || "<this cockpit>") + "/i/v1/events --token-env RIHMA_RELAY_TOKEN --every 60",
    otel: ["CLAUDE_CODE_ENABLE_TELEMETRY=1", "OTEL_LOGS_EXPORTER=otlp", "OTEL_EXPORTER_OTLP_PROTOCOL=http/json",
      "OTEL_EXPORTER_OTLP_LOGS_ENDPOINT=" + intake.logs, "OTEL_EXPORTER_OTLP_HEADERS=Authorization=Bearer " + tok,
      "OTEL_RESOURCE_ATTRIBUTES=rihmasto.project=" + proj].join("\n"),
    curl: "curl -sS -X POST " + intake.events + " -H 'X-Rihmasto-Token: " + tok + "' -H 'Content-Type: application/x-ndjson' --data-binary @dev.jsonl",
    mcp: "rihma_dev_report pid=" + proj + " event=tool.completed summary='what I did'",
  };
  const probe = button("Download the probe", { icon: "download", kind: "small", key: "dl-probe-download", "data-control": "devlive_probe_download",
    onclick: (e) => act(e.currentTarget.parentElement, async () => {
      const got = await api("GET", "/api/devlive/probe");
      const a = h("a", { href: URL.createObjectURL(new Blob([got.text], { type: "text/x-python" })), download: got.name });
      document.body.append(a); a.click(); a.remove();
    }) });
  return h("details", { class: "card dl-intake", "data-key": "dl-intake-help", "data-control": "devlive_intake_help" },
    h("summary", null, icon("plug"), " Report from any tool"),
    h("p", { class: "small" }, intake.local_only ? chip("warning", null, "this computer only") : chip("good", null, "reachable from other machines"),
      " ", datum(intake.said || ("Tools post to " + intake.events + " with a relay token."))),
    [["relay", "The relay (the probe, posting)"], ["otel", "An agent's own OpenTelemetry logs"], ["curl", "Any tool: dev-event/1 lines"], ["mcp", "An agent through Rihma's MCP server"]]
      .map(([k, label]) => h("div", { class: "dl-way" }, h("p", { class: "small" }, h("b", null, label)),
        h("pre", { class: "mono small", "data-ud": "" }, ways[k]),
        button("Copy", { icon: "copy", kind: "small quiet", key: "dl-intake-copy:" + k, onclick: () => copyOut(ways[k], label) }))),
    h("p", { class: "small muted" }, pick("Rihmasto writes none of this anywhere: you set it up where the tool runs.",
      "Rihmasto writes none of this into a repository or onto the other machine.")), h("div", { class: "btns" }, probe));
}

// -- This is the project ---------------------------------------------------------------------------------------------

export function unattributedCard(items, projects, again) {
  const rows = (items || []).map((u) => {
    const sel = h("select", { id: "dl-unattr-pid-" + u.key, "data-key": "dl-unattr-pid:" + u.key, "aria-label": "The project of " + u.cwd },
      [...(u.suggestions || []).map((pid) => (projects || []).find((p) => p.id === pid)).filter(Boolean),
        ...(projects || []).filter((p) => !(u.suggestions || []).includes(p.id))].map((p) => h("option", { value: p.id }, p.title || p.id)));
    const ok = button("This is the project", { icon: "check", kind: "small primary", key: "dl-unattr-ok:" + u.key, "data-control": "devlive_folder",
      onclick: (e) => act(e.currentTarget.parentElement, async () => {
        if (!needPerson() || !sel.value) return;
        const out = await call.folder(sel.value, u.machine, u.cwd);
        say(out.said, "good");
        again();
      }) });
    return h("li", { class: "dl-unattr-row", "data-key": "dl-unattr:" + u.key },
      h("div", null, h("b", null, u.machine), " · ", h("span", { class: "mono", "data-ud": "" }, u.cwd)),
      h("div", { class: "small muted" }, (u.harnesses || []).join(", ") + " · " + u.sessions + " session" + (u.sessions === 1 ? "" : "s")
        + (u.last_at ? " · last " + localDateTime(u.last_at) : "")),
      h("div", { class: "btns" }, sel, ok));
  });
  return h("section", { class: "card dl-unattr", "data-key": "dl-unattr", "aria-labelledby": "dl-unattr-h" },
    h("header", { class: "card-head" }, h("span", { class: "card-ic" }, icon("info")), h("h3", { class: "card-t", id: "dl-unattr-h" }, "Not attributed yet")),
    rows.length ? h("ul", { class: "dl-list" }, rows) : h("p", { class: "muted" }, "Every session is attributed to a project."));
}

// -- Ask Rihma's proposals: the same signed routes a click calls -------------------------------------------------------

Object.assign(PROPOSALS, {
  dev_reading_set: { words: ["Turn on reading", "play"],
    describe: (a) => [(a.on === false ? "Stop reading" : "Read") + " development on " + a.machine + " over ssh (read-only, every five minutes)"],
    call: (a) => call.reading(a.machine, a.on !== false) },
  dev_token_issue: { words: ["Issue the relay token", "key"],
    describe: (a) => ["A relay token for " + a.machine + ", " + ((a.projects || ["*"]).includes("*") ? "all projects" : a.projects.join(", ")) + ", " + (a.days || 30) + " days: shown once"],
    call: async (a) => {
      const got = await call.token(a.machine, a.projects || ["*"], a.days || 30);
      openModal("A relay token", shownOnce(got), { icon: "key", wide: true });
      return got;
    } },
  dev_token_revoke: { words: ["Revoke the token", "x"], describe: (a) => ["Revoke relay token " + a.id], call: (a) => call.revoke(a.id, a.why) },
  dev_folder_map: { words: ["This is the project", "check"],
    describe: (a) => ["The folder " + a.path + " on " + a.machine + " becomes " + (a.project || "this project") + "'s, signed"],
    call: (a, pid) => call.folder(a.project || pid, a.machine, a.path) },
  dev_reading_forget: { words: ["Forget the reading", "x"], describe: (a) => ["Forget what was read from " + a.machine], call: (a) => call.forget(a.machine) },
});
