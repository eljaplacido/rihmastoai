/* More of Health's Explain drawer (FR-HLT2): what a person does from a check's explanation besides marking hits.

     Rotations             a secret confirmed real files a change card to rotate it; each card and its state
     Left out of the scan  each path a person left out of the secret scan, by whom and why, with Read again (signed);
                           and a field to leave one more file or folder out, with why
     Read CI from          when the CI check knows no repository: the repositories GitHub has with the project's name,
                           one press each, or one typed as owner/name; the check is enabled with it and runs once
     Imported results      the tests check read from a results file produced on another machine: where and when
     Open in IDE           beside each file: VS Code or Cursor, chosen once on this computer (nothing is written)
     Hand to a coding agent  the hand-off with the check's own section: cause, files, fix, how to verify

   From GET /api/projects/{pid}/checks/explain (kernel/health_fixes.py explain: rotations, excluded, imported, handoff,
   each file's open link) and GET /api/projects/{pid}/checks/ci/matches. Classes only (health.css). */

import { h, fill, icon, chip, api, enc, say, signed, needPerson, button, ago, local } from "./core.js";
import { openHandoff } from "./goal.js";

const IDE_KEY = "rihma.ide";
const IDE_WORD = { vscode: "VS Code", cursor: "Cursor" };

function sec(title, ic, attrs, ...kids) {
  return h("section", Object.assign({ class: "td-sec hx-sec" }, attrs || {}), h("h3", { class: "td-sec-h" }, icon(ic), h("span", null, title)), ...kids);
}

async function post(path, body, done, again) {
  if (!needPerson()) return;
  try {
    const out = await api("POST", path, Object.assign(body, signed()));
    say(out.said || done, "good");
    again();
  } catch (e) { say("Not done: " + e.message, "warning"); }
}

/* The link that opens a file at its line in the IDE chosen on this computer, or null (a file not on this machine). */
export function ideLink(row) {
  if (!row || !row.open) return null;
  const scheme = local.get(IDE_KEY) === "cursor" ? "cursor" : "vscode";
  const href = scheme === "cursor" ? row.open.replace(/^vscode:/, "cursor:") : row.open;
  return h("a", { href, class: "hx-ide small", "data-control": "health_open_ide", "data-key": "hx-ide:" + (row.file || ""),
    title: "Open in " + IDE_WORD[scheme] }, icon("code"), " Open in " + IDE_WORD[scheme]);
}

function ideChoice(again) {
  const sel = h("select", { id: "hx-ide-choice", class: "hx-ide-choice", "aria-label": "Which IDE opens files" },
    Object.entries(IDE_WORD).map(([k, w]) => h("option", { value: k, selected: (local.get(IDE_KEY) || "vscode") === k || null }, w)));
  sel.addEventListener("change", () => { local.set(IDE_KEY, sel.value); again(); });
  return h("p", { class: "muted small hx-ide-row" }, h("label", { for: "hx-ide-choice" }, "Files open in "), sel, " on this computer (this browser only).");
}

export function rotationSec(d) {
  const rows = d.rotations || [];
  if (d.kind !== "secrets" || !rows.length) return null;
  return sec("Rotations", "refresh", { "data-key": "hx-rotations" }, h("ul", { class: "plain small hx-rot" }, rows.map((r) => h("li", { "data-key": "hx-rot:" + r.file },
    chip(r.state === "done" ? "good" : "warning", r.state === "done" ? "check-circle" : "clock", r.state === "done" ? "rotated" : "open"),
    " ", h("code", { class: "mono" }, r.file), " · ", h("a", { href: "#/p/" + enc(d.project) + "/inbox/" + enc(r.card || "") }, r.card || ""),
    r.at ? h("span", { class: "muted" }, " · started " + ago(r.at) + (r.by ? " by " + r.by : "")) : null))),
    h("p", { class: "muted small" }, "A rotation is done when its card is decided and the scan finds no value on those lines."));
}

function excludedList(d, again) {
  const rows = (d.excluded || []).filter((r) => r.state === "active");
  if (!rows.length) return h("p", { class: "muted small" }, "Nothing is left out by a person: the scan reads every file it can.");
  return h("ul", { class: "plain small hx-excl" }, rows.map((r) => h("li", { "data-key": "hx-excl:" + r.path },
    h("code", { class: "mono" }, r.path), h("span", { class: "muted" }, " · " + (r.by || "?") + " (" + (r.persona || "") + ") " + ago(r.at) + ": " + (r.why || "")),
    " ", button("Read it again", { icon: "undo", kind: "small", key: "hx-unexcl:" + r.path, "data-control": "secret_exclude_revoke",
      onclick: () => post("/api/projects/" + enc(d.project) + "/checks/secrets/excludes/revoke", { path: r.path, why: "read again from Explain" },
        r.path + " is read again from the next scan.", again) }))));
}

export function excludeSec(d, again) {
  if (d.kind !== "secrets") return null;
  const choices = Array.from(new Set((d.files || []).flatMap((f) => [f.file, f.folder ? f.folder + "/" : null]).filter(Boolean)));
  const list = h("datalist", { id: "hx-excl-choices" }, choices.map((c) => h("option", { value: c })));
  const path = h("input", { id: "hx-excl-path", class: "hx-excl-path", list: "hx-excl-choices", autocomplete: "off", placeholder: "tests/fixtures/ or a file" });
  const why = h("input", { id: "hx-excl-why", class: "hx-excl-why", autocomplete: "off", placeholder: "Why it is left out (kept with your name)" });
  return sec("Left out of the scan", "filter", { "data-key": "hx-excluded" }, excludedList(d, again),
    h("div", { class: "field hx-excl-add" }, h("label", { for: "hx-excl-path" }, "Leave out"), path, list,
      h("label", { for: "hx-excl-why" }, "Why"), why,
      button("Leave out of the scan", { icon: "filter", kind: "small", key: "hx-excl-add", "data-control": "secret_exclude", onclick: () => {
        if (!path.value.trim() || why.value.trim().length < 3) { say("Name the path and say why.", "warning"); return; }
        return post("/api/projects/" + enc(d.project) + "/checks/secrets/excludes", { path: path.value.trim(), why: why.value.trim() },
          path.value.trim() + " is left out from the next scan.", again);
      } })),
    h("p", { class: "muted small" }, "Run the scan again to see it without them; the scan's evidence names every path left out."));
}

/* The CI check's repository: the matches GitHub has, one press each, or one typed. Read when Explain opens. */
export function ciMatchSec(d, again) {
  if (d.kind !== "ci" || (d.repo && d.repo.slug)) return null;
  const box = h("div", { class: "hx-ci-match", "aria-live": "polite" }, h("p", { class: "muted small" }, "Looking for the repository on GitHub…"));
  const set = (repo, how) => post("/api/projects/" + enc(d.project) + "/checks/" + enc(d.check) + "/repo", { repo, how },
    "The CI check reads " + repo + " now.", again);
  const typed = h("input", { id: "hx-ci-repo", class: "hx-ci-repo", autocomplete: "off", placeholder: "owner/name" });
  api("GET", "/api/projects/" + enc(d.project) + "/checks/ci/matches").then((m) => {
    fill(box, ...(m.matches || []).slice(0, 6).map((x) => button("Read CI from " + x.repo + (x.how === "similar" ? " (similar name)" : ""),
      { icon: "pipeline", kind: x.repo === m.proposed ? "small primary" : "small", key: "hx-ci:" + x.repo, "data-control": "ci_repo_set",
        onclick: () => set(x.repo, x.how === "name" ? "matched by name" : "a similar name, chosen by a person") })),
    (m.matches || []).length ? null : h("p", { class: "muted small" }, m.why || "No repository has its name."));
  }).catch((e) => box.replaceChildren(h("p", { class: "muted small" }, "GitHub could not be read: " + e.message)));
  return sec("Read CI from", "pipeline", { "data-key": "hx-ci-repo" }, box,
    h("div", { class: "field" }, h("label", { for: "hx-ci-repo" }, "Or name it"), typed,
      button("Read CI from it", { icon: "check", kind: "small", key: "hx-ci-typed", "data-control": "ci_repo_set",
        onclick: () => typed.value.trim() ? set(typed.value.trim(), "named by a person") : say("Type owner/name first.", "warning") })));
}

export function importedSec(d) {
  const i = d.imported;
  if (!i) return null;
  return sec("Imported results", "download", { "data-key": "hx-imported" },
    h("p", { class: "small" }, "Read from results imported from ", h("b", null, i.machine || "another machine"),
      ", produced " + (i.produced_at ? ago(i.produced_at) : "at a time not said") + (i.by ? ", imported by " + i.by : "") + " (" + (i.run || "") + ")."),
    h("p", { class: "muted small" }, "Results older than 14 days are not measured, never failed. Import a newer file from the project's own sources."));
}

/* The hand-off action for a check that does not pass. */
export function handoffAction(d) {
  if (!d.handoff) return null;
  return { label: "Hand to a coding agent", icon: "send", kind: "small", key: "hx-handoff", control: "health_handoff",
    onclick: () => openHandoff(d.project, { to: "claude-code", check: d.check }) };
}

export function moreSections(d, again) {
  return [rotationSec(d), excludeSec(d, again), ciMatchSec(d, again), importedSec(d),
    (d.files || []).some((f) => f.open) ? ideChoice(again) : null];
}
