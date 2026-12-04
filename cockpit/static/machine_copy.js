/* The official copy of a project (FR-MCH1, FR-MCH2; kernel/machine_copy.py, cockpit/machine_copy_routes.py).

   - copyCard(p): on an adopted project's Overview, where its official copy lives (this computer, or another machine
     and the folder there), when it was read over ssh or why not (not measured, never failed), its head, branches and
     recent commits; Read now (a job whose steps show live), Change official copy (checked read-only first, signed by a
     developer or IT) and where it lived before. Scope: this project.
   - readNow(pid, box, after): Read now from any card (the Work in progress card's Refresh on a machine copy).
   - machineSource(repo, onChange): the New project dialog's "Where is it?" Another machine: a registered ssh machine
     and a folder there, checked read-only; it writes "machine:<name>:<path>" into the dialog's source field.
   Nothing is written on any machine; only Rihmasto's own records change. */

import { h, icon, api, enc, button, act, chip, signed, needPerson, say, segmented, fmtAt, ago, S } from "./core.js";
import { datum, scopeWord, emptyState } from "./words.js";
import { reachButton } from "./asks.js";   // Test connection, the fix and a drafted ask (FR-RCH1)

const BRANCHES_SHOWN = 8;
const POLL_MS = 1500;
const POLLS_MAX = 240;
const STATE_CHIP = { read: ["good", "check"], never: ["neutral", "clock"], unreachable: ["warning", "alert"],
  broken: ["serious", "alert"], here: ["neutral", "folder"] };

function stateWord(r) {
  if (r.state === "read") return "Read " + ago(r.tried || r.at);
  if (r.state === "never") return "Not read yet";
  if (r.state === "unreachable") return "Not measured";
  if (r.state === "broken") return "Needs a fix";
  return "On this computer";
}

function where(c) {
  return c.official.machine
    ? h("p", { class: "copy-where" }, "On ", h("strong", { "data-ud": "" }, c.official.machine), " · ",
      h("code", { "data-ud": "" }, c.official.path || ""), " · ", osOf(c, c.official.machine), " · read over ssh")
    : h("p", { class: "copy-where" }, "On this computer · ", h("code", { "data-ud": "" }, c.official.path || "the folder it was brought in from"));
}

function osOf(c, name) {
  const m = (c.machines || []).find((x) => x.name === name);
  return m ? (m.os || "unknown") : "unknown";
}

function headLine(r) {
  const hd = r.head || {};
  if (!hd.branch && !hd.oid) return null;
  const parts = [hd.branch ? "on " + hd.branch : null,
    hd.tracking ? (hd.ahead || 0) + " ahead and " + (hd.behind || 0) + " behind " + hd.tracking : null,
    hd.oid ? "head " + String(hd.oid).slice(0, 7) : null].filter(Boolean);
  return h("p", { class: "small", "data-key": "copy-head" }, datum(parts.join(", ")));
}

function branches(r) {
  const names = r.branches || [];
  if (!names.length) return null;
  return h("p", { class: "small" }, "Branches: ", ...names.slice(0, BRANCHES_SHOWN).flatMap((b, i) =>
    [i ? ", " : "", h("code", { "data-key": "copy-branch:" + b, "data-ud": "" }, b)]),
  names.length > BRANCHES_SHOWN ? " and " + (names.length - BRANCHES_SHOWN) + " more" : "");
}

function commits(r) {
  const list = r.commits || [];
  if (!list.length) return null;
  return h("ul", { class: "plain small copy-commits" }, list.map((c) =>
    h("li", { "data-key": "copy-commit:" + String(c.sha).slice(0, 7) }, h("code", null, String(c.sha).slice(0, 7)), " ",
      h("span", { class: "muted" }, String(c.at || "").slice(0, 10)), " ", datum(c.subject))));
}

function offline(c, r) {
  if (r.state !== "unreachable" && r.state !== "broken") return null;
  return h("div", { class: "copy-offline" },
    h("p", { class: "small muted" }, "Last seen " + (r.last_seen ? fmtAt(r.last_seen) : "never") + (r.tried ? " · tried " + fmtAt(r.tried) : "")),
    r.fix && r.fix.length ? h("ol", { class: "rc-fix small" }, r.fix.map((s) => h("li", { "data-ud": "" }, s))) : null,
    reachButton(r.machine, [{ id: c.project, title: c.title }], "Test connection"));
}

function history(c) {
  const rows = c.official.history || [];
  if (!rows.length) return null;
  return h("details", { class: "copy-history", "data-key": "copy-history", "data-control": "copy_history" },
    h("summary", null, "Where it lived before (" + rows.length + ")"),
    h("ul", { class: "plain small" }, rows.slice().reverse().map((x, i) => h("li", { "data-key": "copy-history:" + i },
      datum((x.machine ? x.machine + " · " : "this computer · ") + (x.path || "")), " ",
      h("span", { class: "muted" }, (x.since ? fmtAt(x.since) : "?") + " to " + (x.until ? fmtAt(x.until) : "?")
        + (x.by && x.by.person ? " · moved by " + x.by.person : "") + (x.why ? " · " + x.why : ""))))));
}

/* -- Read now: a job whose step lines show live ------------------------------------------------------------------ */

function stepsList(steps, reached, state) {
  return h("ol", { class: "plain small copy-steps" }, steps.map((s, i) => {
    const done = i < reached || state === "done";
    const now = i === reached && state === "running";
    return h("li", { "data-step": s }, chip(done ? "good" : now ? "info" : "neutral", done ? "check" : now ? "clock" : null,
      done ? "done" : now ? "now" : "next"), " ", s.charAt(0).toUpperCase() + s.slice(1));
  }));
}

function reachedOf(steps, tail) {
  let n = 0;
  (tail || []).forEach((line) => {
    const t = String(line).replace(/^official-copy:\s*/, "").trim();
    const i = steps.indexOf(t);
    if (i >= 0) n = Math.max(n, i + 1);
  });
  return n;
}

export async function readNow(pid, box, after) {
  if (!needPerson()) return;
  const out = await api("POST", "/api/projects/" + enc(pid) + "/copy/read", signed());
  const steps = out.steps || [];
  const live = h("div", { class: "copy-progress", "data-key": "copy-progress", role: "status", "aria-live": "polite" },
    stepsList(steps, 0, "running"));
  box.append(live);
  for (let i = 0; i < POLLS_MAX; i++) {
    await new Promise((res) => setTimeout(res, POLL_MS));
    let jobs = [];
    try { jobs = await api("GET", "/api/jobs?project=" + enc(pid)); } catch (e) { continue; }
    const j = (jobs || []).find((x) => x.id === out.job.id);
    if (!j) continue;
    live.replaceChildren(stepsList(steps, reachedOf(steps, j.log_tail), j.state));
    if (j.state !== "running") {
      say(j.state === "done" ? "Read from its machine." : "Read now ended (" + j.state + ").", j.state === "done" ? "good" : "warning");
      break;
    }
  }
  if (after) await after();
}

/* -- Change official copy: Check it first, then Make it official ------------------------------------------------- */

function machineSelect(id, key, machines, withHere, value) {
  const opts = (withHere ? [["this", "This computer"]] : []).concat(machines.map((m) => [m.name, m.name + " (" + (m.os || "unknown") + ")"]));
  return h("select", { id, "data-key": key, "aria-label": "Machine" }, opts.map(([v, l]) => h("option", { value: v, selected: v === value || null }, l)));
}

function probeResult(r) {
  return h("div", { class: "copy-probe", "data-key": "copy-probe" },
    h("p", { class: "small" }, chip(r.ok ? "good" : "warning", r.ok ? "check" : "alert", r.ok ? "answered" : "not measured"), " ", datum(r.said)),
    r.fix && r.fix.length ? h("ol", { class: "rc-fix small" }, r.fix.map((s) => h("li", { "data-ud": "" }, s))) : null);
}

async function probe(name, path) {
  return api("POST", "/api/machines/" + enc(name) + "/probe", Object.assign({ path }, signed()));
}

function changeForm(c, box, redraw) {
  const sel = machineSelect("copy-machine", "copy-machine", c.machines || [], true, c.official.machine || "this");
  const path = h("input", { id: "copy-path", "data-key": "copy-path", type: "text", placeholder: "C:/work/game or ~/src/game", "aria-label": "Folder" });
  const why = h("input", { id: "copy-why", "data-key": "copy-why", type: "text", placeholder: "the work moved to the laptop", "aria-label": "Why" });
  const res = h("div", { role: "status", "aria-live": "polite" });
  const form = h("div", { class: "copy-form" });
  const set = button("Make it official", { icon: "check", kind: "small primary", key: "copy-set", "data-control": "copy_set", disabled: true,
    onclick: () => act(form, async () => {
      if (!needPerson()) return;
      const d = await api("POST", "/api/projects/" + enc(c.project) + "/copy", Object.assign({ machine: sel.value, path: path.value.trim(), why: why.value.trim() }, signed()));
      say(d.read && d.read.said ? d.read.said : "Official copy changed.", "good");
      await redraw();
    }) });
  const preview = h("p", { class: "small muted copy-preview" });
  const check = button("Check it", { icon: "search", kind: "small", key: "copy-check", "data-control": "copy_check",
    onclick: async () => {   // act() puts every button back as it was, so Make it official is enabled after it
      let ok = false;
      set.disabled = true;
      await act(form, async () => {
        const p = path.value.trim();
        if (!p) { say("Name the folder first.", "warning"); return; }
        if (sel.value === "this") {
          res.replaceChildren(h("p", { class: "small" }, "A folder on this computer is checked when you make it official."));
          ok = true;
        } else {
          res.replaceChildren(h("p", { class: "small muted" }, "Checking " + sel.value + ", read-only…"));   // never the last result
          const r = await probe(sel.value, p);
          res.replaceChildren(probeResult(r));
          ok = !!r.ok;
        }
        const to = sel.value === "this" ? "this computer" : sel.value;
        preview.textContent = "Rihmasto will read " + c.title + " from " + to + ":" + p + ". It was read from "
          + (c.official.machine ? c.official.machine + ":" : "") + (c.official.path || "its folder") + " until now. The baseline, "
          + "the contract and every record stay; main is not moved; nothing is written on either machine.";
      });
      set.disabled = !ok;
    } });
  [sel, path].forEach((el) => el.addEventListener("input", () => { set.disabled = true; }));
  form.append(h("div", { class: "ak-fields" },
    h("label", { class: "ak-field", for: "copy-machine" }, h("span", { class: "small" }, "Machine"), sel),
    h("label", { class: "ak-field", for: "copy-path" }, h("span", { class: "small" }, "Folder"), path),
    h("label", { class: "ak-field", for: "copy-why" }, h("span", { class: "small" }, "Why"), why)),
  h("div", { class: "btns" }, check, set), res, preview);
  box.append(form);
}

/* -- the card ----------------------------------------------------------------------------------------------------- */

function render(c, box) {
  const r = c.read || {};
  const [tone, ic] = STATE_CHIP[r.state] || STATE_CHIP.here;
  const mayMove = (c.movers || []).includes(S.persona);
  const body = h("div", { class: "copy-body" });
  const redraw = () => draw(box, c.project);
  const change = button("Change official copy", { icon: "server", kind: "small", key: "copy-change", "data-control": "copy_set",
    disabled: !mayMove || null, tip: mayMove ? null : "a developer or IT moves the official copy",
    onclick: () => { if (!body.querySelector(".copy-form")) changeForm(c, body, redraw); } });
  const read = r.machine ? button("Read now", { icon: "refresh", kind: "small primary", key: "copy-read", "data-control": "copy_read",
    onclick: () => act(body, () => readNow(c.project, body, redraw)) }) : null;
  const lonely = !r.machine && !(c.machines || []).length;
  return h("section", { class: "card copy-card", "aria-labelledby": "copy-h", "data-control": "copy_card", "data-panel": "copy" },
    h("header", { class: "card-head" }, h("span", { class: "card-ic" }, icon("server")),
      h("h3", { class: "card-t", id: "copy-h" }, "Official copy"),
      chip("neutral", null, scopeWord("project")), " ",
      h("span", { "data-key": "copy-state" }, chip(tone, ic, stateWord(r)))),
    where(c),
    lonely ? emptyState("copy", null) : h("p", { class: "copy-said" }, datum(r.said || "")),
    r.state === "never" && r.machine ? emptyState("copy_never", null, { what: "Not read yet from " + r.machine + "." }) : null,
    headLine(r), branches(r), commits(r), offline(c, r), history(c),
    h("div", { class: "btns" }, read, change),
    mayMove ? null : h("p", { class: "small muted" }, "A developer or IT moves the official copy."),
    body);
}

async function draw(box, pid) {
  let c;
  try { c = await api("GET", "/api/projects/" + enc(pid) + "/copy"); } catch (e) {
    box.replaceChildren(h("p", { class: "small muted" }, "The official copy could not be read: " + e.message));
    return;
  }
  box.replaceChildren(render(c, box));
  const wip = document.querySelector(".wip-box[data-panel='wip']");
  if (wip && wip.redraw) wip.redraw();
}

/* For an adopted project's Overview: drawn when its state arrives. */
export function copyCard(p) {
  const box = h("div", { class: "copy-box", "data-panel": "copy-box" });
  draw(box, p.meta.id);
  return box;
}

/* -- adopt from a machine (the New project dialog) ---------------------------------------------------------------- */

export function machineSource(repo, onChange) {
  const box = h("div", { class: "np-machine", hidden: true });
  const res = h("div", { role: "status", "aria-live": "polite" });
  let machines = [];
  const path = h("input", { id: "np-machine-path", "data-key": "np-machine-path", type: "text", placeholder: "C:/work/game or ~/src/game", "aria-label": "Folder on the machine" });
  const sel = h("select", { id: "np-machine", "data-key": "np-machine", "aria-label": "Machine" });
  const write = () => {
    repo.value = sel.value && path.value.trim() ? "machine:" + sel.value + ":" + path.value.trim() : "";
    if (onChange) onChange(sel.value || "");
  };
  [sel, path].forEach((el) => el.addEventListener("input", write));
  const check = button("Check", { icon: "search", kind: "small", key: "np-machine-check", "data-control": "copy_check",
    onclick: () => act(box, async () => {
      if (!sel.value || !path.value.trim()) { say("Choose the machine and name the folder first.", "warning"); return; }
      res.replaceChildren(probeResult(await probe(sel.value, path.value.trim())));
    }) });
  const fill = (list) => {
    machines = (list || []).filter((m) => m.reach === "ssh");
    if (!machines.length) {
      box.replaceChildren(emptyState("copy_machines", h("a", { href: "#/settings", class: "btn small" }, "Settings, Machines")));
      return;
    }
    sel.replaceChildren(...machines.map((m) => h("option", { value: m.name }, m.name + " (" + (m.os || "unknown") + ")")));
    box.replaceChildren(h("div", { class: "ak-fields" },
      h("label", { class: "ak-field", for: "np-machine" }, h("span", { class: "small" }, "Machine"), sel),
      h("label", { class: "ak-field", for: "np-machine-path" }, h("span", { class: "small" }, "Folder there"), path)),
    h("div", { class: "btns" }, check), res,
    h("p", { class: "small muted" }, "Read-only there: its commits are fetched over ssh; what is not committed stays there and is said."));
  };
  api("GET", "/api/machines").then((d) => fill(d.machines)).catch(() => fill([]));
  const seg = segmented("np-where", [["here", "This computer or an address", "folder"], ["machine", "Another machine", "server"]], "here", (v) => {
    box.hidden = v !== "machine";
    if (v === "machine") write(); else { repo.value = ""; if (onChange) onChange(""); }
  }, { label: "Where is it?", control: "adopt_machine" });
  return h("div", { class: "field np-where", "data-control": "adopt_machine" }, h("label", null, "Where is it?"), seg, box);
}
