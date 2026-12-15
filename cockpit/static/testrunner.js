/* The project's one test-runner record on the Assessment view's tests card (FR-TRN1-AC-5; kernel/runner_record.py).

   GET /api/projects/<pid>/test-runner reads it from every place a test command is said or found: the roots (each a
   folder of the repository and the command run there), whether Rihmasto's tests check runs it here or reads the
   results produced elsewhere, who or what says so, the other places (each agreeing or not), the last result (hatched
   when nothing was measured) and what the project's own CI proposes, as one signed button. The form below maps it:
   up to twenty folders, each with its command, here or elsewhere, the results file and a note, signed and posted to
   /assessment/runner. A folder outside the repository is refused at its field (400), a persona that maps no runner
   is told whose it is (403), and the card is drawn again from the record the answer returns. */

import { pick } from "./words.js";
import { S, h, fill, icon, chip, api, say, signed, needPerson, enc, cap, button } from "./core.js";

const MAX_ROOTS = 20;
// The words kernel/runner_record.py RUNS_SAID gives for each choice.
const RUNS_SAID = {
  here: "Rihmasto's tests check runs it in the project's workspace",
  elsewhere: "where the project runs it (its own machine or pipeline): Rihmasto reads its results, never runs it",
};
const runnerUrl = (pid) => "/api/projects/" + enc(pid) + "/assessment/runner";
const kernelText = (tag, cls, text) => h(tag, { class: cls, "data-ud": "" }, text);
const norm = (s) => String(s || "").split(/\s+/).filter(Boolean).join(" ");
const where = (cwd) => (cwd ? "in " + cwd : pick("in the code's main folder", "in the repository's root"));

// As kernel/runner_chat.py agrees(): the same first folder and command, and as many roots.
export function agrees(rec, o) {
  return norm(o.command) === norm(rec.command) && (o.cwd || "") === (rec.cwd || "") && Number(o.roots || 1) === (rec.roots || []).length;
}

// As kernel/runner_ci.py folder(): a folder inside the repository, or null.
function folderOk(v) {
  const rel = String(v || "").trim().replace(/\\/g, "/");
  if (rel.includes("$") || rel.startsWith("/") || rel.includes(":")) return false;
  return !rel.split("/").includes("..");
}

function rootsTable(rec) {
  return h("div", { class: "tbl" }, h("table", { class: "trn-roots" },
    h("caption", { class: "vh" }, "The folders its tests run in"),
    h("thead", null, h("tr", null, h("th", { scope: "col" }, "Folder"), h("th", { scope: "col" }, "Command"),
      h("th", { scope: "col" }, pick("Results file", "Results")))),
    h("tbody", null, rec.roots.map((r) => h("tr", null,
      h("td", { class: "mono" }, kernelText("span", null, r.cwd || pick("the code's root folder", "."))),
      h("td", null, kernelText("code", null, r.command)),
      h("td", { class: "mono" }, r.results ? kernelText("span", null, r.results) : h("span", { class: "muted" }, "none")))))));
}

function lastLine(rec) {
  const l = rec.last;
  if (!l) {
    return h("p", { class: "small trn-last" }, chip("nm hatch", "dashed", "Not measured"),
      h("span", { class: "muted" }, " No run of its tests is recorded yet: nothing here is a failure."));
  }
  const tone = l.verdict === "passed" ? "good" : l.verdict === "failed" ? "critical" : "nm hatch";
  return h("p", { class: "small trn-last" }, chip(tone, l.verdict === "passed" ? "check-circle" : l.verdict === "failed" ? "x-circle" : "dashed", cap(String(l.verdict || "not measured"))),
    kernelText("span", null, " from " + l.from + (l.at ? ", " + String(l.at).slice(0, 16).replace("T", " ") : "") + (l.summary ? ": " + l.summary : "")));
}

function othersList(rec) {
  const rows = rec.others || [];
  if (!rows.length) return h("p", { class: "small muted" }, "No other place states a test command.");
  return h("ul", { class: "plain trn-others" }, rows.map((o) => {
    const same = agrees(rec, o);
    return h("li", { class: "small", "data-kind": o.kind }, chip(same ? "good" : "warning", same ? "check" : "alert", same ? "agrees" : "differs"), " ",
      kernelText("span", null, o.said + ": "), kernelText("code", null, o.command), kernelText("span", "muted", " " + where(o.cwd)
        + (o.roots > 1 ? " and " + (o.roots - 1) + " more" : "")));
  }));
}

// What Rihmasto runs now, beside the CI's proposal: as kernel/runner_chat.py runs_now().
function runsNow(rec) {
  if (!rec.chosen || rec.runs !== "here" || !rec.command) return [". Rihmasto does not run it here yet. "];
  return [". Rihmasto runs ", kernelText("code", null, rec.command), " " + where(rec.cwd) + " instead. "];
}

function proposalBlock(pid, prop, rec, kit, after) {
  if (!prop) return null;
  const use = button(pick("Use the test command it names", "Map this test command"), { icon: "check", kind: "small primary", key: "trn-use-ci",
    "data-control": "assessment_runner_map" });
  use.addEventListener("click", () => send(pid, Object.assign({}, prop), use, use.parentNode, kit, after, null));
  return h("div", { class: "note trn-prop" }, icon("info"),
    h("span", null, pick("Its own files name the test command ", "Its own files state "), kernelText("code", null, prop.command), " " + where((prop.roots[0] || {}).cwd) + " ",
      kernelText("span", "muted", "(" + prop.note + ")"), ...runsNow(rec)), use);
}

// One signed post of map_runner's arguments; a 400 is shown at its field, a 403 says whose it is.
async function send(pid, body, btn, box, kit, after, fields) {
  if (!needPerson()) return;
  await kit.run(btn, box, async () => {
    let out;
    try {
      out = await api("POST", runnerUrl(pid), Object.assign(body, signed()));
    } catch (e) {
      if (e.status === 400 && fields) { fields.bad(e.message); return; }
      if (e.status === 403) { say(cap(e.message) + ".", "warning"); if (fields) fields.bad(e.message, true); return; }
      throw e;
    }
    after({ record: out.record, proposal: null });
    say("Mapped, signed by " + S.person.trim() + ". Next: " + out.next + ".", "good");
    await kit.settle(["#asp-trn-h"]);
  });
}

function rowEl(i, r, onRemove) {
  const cwd = h("input", { id: "asp-run-cwd" + (i ? "-" + i : ""), type: "text", value: r.cwd || "", maxlength: 300, "data-key": "asp-run:cwd:" + i,
    placeholder: "agent", "aria-label": "Folder " + (i + 1) + " (empty: the repository's root)" });
  const cmd = h("input", { id: "asp-run-command" + (i ? "-" + i : ""), type: "text", value: r.command || "", maxlength: 300, "data-key": i ? "asp-run:command:" + i : "asp-run:command",
    "aria-label": i ? "Command run in folder " + (i + 1) : pick("The command the team runs its tests with", "The project's own test command") });
  const rm = i ? button(null, { icon: "x", kind: "small ghost", key: "asp-run-rm:" + i, aria: "Remove folder " + (i + 1), onclick: () => onRemove(i) }) : null;
  return h("li", { class: "trn-row field", "data-row": String(i) }, cwd, cmd, rm);
}

function editForm(pid, start, kit, after) {
  let rows = (start.roots && start.roots.length ? start.roots : [{ cwd: start.cwd || "", command: start.command || "" }]).map((r) => ({ cwd: r.cwd || "", command: r.command || "" }));
  let touched = false;
  const list = h("ol", { class: "plain trn-rows" });
  const err = h("p", { id: "asp-run-err", class: "small note warning", role: "alert", hidden: true });
  const read = () => [...list.querySelectorAll("li")].map((li) => ({ cwd: li.querySelector("input[id^='asp-run-cwd']").value.trim(),
    command: li.querySelector("input[id^='asp-run-command']").value.trim() }));
  const draw = () => {
    fill(list, rows.map((r, i) => rowEl(i, r, (at) => { rows = read(); rows.splice(at, 1); draw(); })));
    add.disabled = rows.length >= MAX_ROOTS || null;
  };
  const add = button("Add a folder", { icon: "plus", kind: "small ghost", key: "asp-run-add", onclick: () => {
    rows = read(); if (rows.length < MAX_ROOTS) rows.push({ cwd: "", command: "" }); touched = true; draw();
    const last = list.querySelector("li:last-child input"); if (last) last.focus(); } });
  const radio = (v, label) => h("label", { class: "as-check", for: "asp-run-runs-" + v },
    h("input", { type: "radio", name: "asp-run-runs", id: "asp-run-runs-" + v, value: v, "data-key": "asp-run:runs:" + v, checked: (start.runs || "elsewhere") === v || null }), label);
  const field = (k, label, val, help) => h("p", { class: "small" }, h("label", { for: "asp-run-" + k }, label),
    h("input", { id: "asp-run-" + k, type: "text", value: val || "", "data-key": "asp-run:" + k, maxlength: 300, "aria-describedby": help ? "asp-run-" + k + "-h" : null }),
    help ? h("span", { id: "asp-run-" + k + "-h", class: "muted" }, " " + help) : null);
  const save = button("Map its test runner", { icon: "play", kind: "small primary", key: "asp-run-save", type: "submit", "data-control": "assessment_runner_map" });
  const form = h("form", { class: "form asp-run", novalidate: true, "aria-label": "Map its test runner" },
    h("p", { class: "small", id: "asp-run-rows-l" }, pick("Where it runs: each folder and the command run there (empty folder: the code's root folder)",
      "Roots: folder and command, at most 20")),
    list, err, h("div", { class: "btns" }, add),
    h("fieldset", { class: "trn-runs" }, h("legend", { class: "small" }, "Who runs it"),
      radio("here", "Here: Rihmasto's tests check runs it"), radio("elsewhere", "Elsewhere: Rihmasto reads its results file")),
    field("results", pick("Where the results are saved", "Its results file in the repository"), start.results,
      pick("for example build/test-results.xml", "JUnit XML or JSON counts, read at the assessed revision")),
    field("note", "Note", start.note), h("div", { class: "btns" }, save));
  form.addEventListener("input", () => { touched = true; });
  draw();
  const fields = {
    bad(message, whose) {
      err.hidden = false;
      err.textContent = cap(message) + ".";
      form.querySelectorAll("[aria-invalid]").forEach((x) => x.removeAttribute("aria-invalid"));
      if (whose) return;
      const target = /result/i.test(message) ? form.querySelector("#asp-run-results")
        : /folder|root/i.test(message) ? ([...form.querySelectorAll("input[id^='asp-run-cwd']")].find((x) => !folderOk(x.value)) || form.querySelector("#asp-run-cwd"))
          : form.querySelector("#asp-run-command");
      if (target) { target.setAttribute("aria-invalid", "true"); target.setAttribute("aria-describedby", "asp-run-err"); target.focus(); }
    },
  };
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    const got = read().filter((r, i) => i === 0 || r.cwd || r.command);
    const first = got[0] || { cwd: "", command: "" };
    if (first.command.length < 2) { say("Name the command first.", "warn"); fields.bad("the first row needs its command"); return; }
    const roots = got.map((r) => ({ cwd: r.cwd, command: r.command || first.command }));
    const runs = (form.querySelector("input[name='asp-run-runs']:checked") || {}).value || "elsewhere";
    const v = (k) => form.querySelector("#asp-run-" + k).value.trim();
    send(pid, { command: first.command, roots, cwd: first.cwd, runs, results: v("results"), note: v("note") }, save, form, kit, after, fields);
  });
  // Once the record is read: a form nobody touched takes what a person last mapped.
  form.prefill = (rec) => {
    if (touched || !rec.chosen || !rec.roots.length || (start.command && start.command.trim())) return;
    rows = rec.roots.map((r) => ({ cwd: r.cwd || "", command: r.command || "" }));
    draw();
    const r = form.querySelector("#asp-run-runs-" + (rec.runs || "elsewhere"));
    if (r) r.checked = true;
    const results = form.querySelector("#asp-run-results");
    if (rec.results && !results.value.trim()) results.value = rec.results;
  };
  return form;
}

function recordBody(pid, d, kit, after) {
  const rec = d.record;
  if (!rec.command) {
    return [h("p", { class: "small" }, chip("nm hatch", "dashed", "Not stated"), kernelText("span", null, " " + cap(rec.source.said) + ".")),
      proposalBlock(pid, d.proposal, rec, kit, after), othersList(rec), lastLine(rec)];
  }
  const runs = rec.runs ? RUNS_SAID[rec.runs] : "where it runs is not yet chosen by a person";
  return [
    rootsTable(rec),
    h("p", { class: "small trn-runs-said" }, chip(rec.runs === "here" ? "info" : "neutral", rec.runs === "here" ? "play" : "eye",
      rec.runs === "here" ? "Runs here" : rec.runs === "elsewhere" ? "Runs elsewhere" : "Not chosen"), " ", h("span", null, cap(runs) + ".")),
    h("p", { class: "small trn-source" }, h("b", null, pick("Source of truth: ", "Source: ")), kernelText("span", null, rec.source.said + "."),
      rec.agree ? null : h("span", null, " ", chip("warning", "alert", "places people said disagree"))),
    proposalBlock(pid, d.proposal, rec, kit, after),
    h("h4", { class: "small" }, "Other places"), othersList(rec),
    lastLine(rec),
  ];
}

/* The record card: read, drawn, and drawn again from a returned record. */
export function runnerRecordCard(pid, a, kit) {
  const body = h("div", { "data-control": "test_runner_record", "aria-live": "polite" }, h("p", { class: "muted small", "aria-busy": "true" }, "Reading where its tests run…"));
  const r = a.runner || {};
  const start = { command: r.command || "", results: r.results || "", note: r.note || "", cwd: r.cwd || "", runs: r.where || "elsewhere",
    roots: (r.roots || []).map((x) => ({ cwd: x.cwd || "", command: x.command || "" })) };
  let form = null;
  const paint = (d) => {
    fill(body, recordBody(pid, d, kit, paint));
    if (form && form.prefill) form.prefill(d.record);
  };
  form = editForm(pid, start, kit, paint);
  api("GET", "/api/projects/" + enc(pid) + "/test-runner").then(paint)
    .catch((e) => fill(body, h("p", { class: "note warning" }, icon("alert"), h("span", null, "Where its tests run could not be read: " + e.message))));
  return h("section", { class: "trn", "aria-labelledby": "asp-trn-h" },
    h("h3", { class: "small", id: "asp-trn-h", tabindex: "-1" }, pick("Where its tests run", "Test-runner record")), body,
    h("details", { class: "trn-edit", open: true }, h("summary", { "data-key": "asp-run-edit" }, pick("Change where and how they run", "Map the runner")), form));
}

