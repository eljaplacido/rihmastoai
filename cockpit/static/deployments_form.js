/* The Follow form (FR-DPL1): a name, an environment, its address, and up to four readers of which version runs there
   (a version address, GitHub Deployments, an Actions workflow, a release, a Pages build, or a fixed read-only command
   over SSH on a machine of the Machines list). One signed Save; a refusal says what to give instead. Every input has
   its label; the form takes the full width on a phone. */

import { h, fill, icon, api, act, say, signed, needPerson, enc, button } from "./core.js";

const KINDS = [["", "Choose a reader…"], ["gh_deployments", "GitHub Deployments"], ["gh_actions", "GitHub Actions workflow"], ["gh_release", "GitHub release"],
  ["gh_pages", "GitHub Pages build"], ["version_url", "Version address"], ["ssh", "A read-only command over SSH"]];
const FIELDS = {
  gh_deployments: [["repo", "Repository (owner/name, empty: its origin)"], ["environment", "GitHub environment"]],
  gh_actions: [["repo", "Repository (owner/name, empty: its origin)"], ["workflow", "Workflow file (deploy.yml)"], ["branch", "Branch (optional)"]],
  gh_release: [["repo", "Repository (owner/name, empty: its origin)"], ["tag", "Tag (optional: the latest)"]],
  gh_pages: [["repo", "Repository (owner/name, empty: its origin)"]],
  version_url: [["url", "Version address (https://…/version.json)"], ["key", "JSON field (optional, such as build.commit)"]],
  ssh: [["machine", "Machine"], ["template", "What to read"], ["container", "Container (docker)"], ["unit", "Unit (systemd)"], ["path", "Folder or file (git_head, version_file)"]],
};
const SHORT = { repo: "repo", environment: "env", workflow: "workflow", tag: "tag", url: "url", key: "key", machine: "machine",
  template: "template", container: "container", unit: "unit", path: "path", branch: "branch" };
const TEMPLATES = ["git_head", "docker", "systemd", "version_file"];
let seq = 0;

function field(id, label, input) {
  return h("div", { class: "dpl-field" }, h("label", { for: id }, label), input);
}

function text(key, id, value, opts) {
  const o = opts || {};
  return h("input", { id, type: o.type || "text", "data-key": key, value: value === undefined || value === null ? "" : String(value),
    list: o.list || null, placeholder: o.placeholder || null, autocomplete: "off", spellcheck: "false" });
}

function select(key, id, choices, value) {
  return h("select", { id, "data-key": key }, choices.map(([v, words]) => h("option", { value: v, selected: v === value ? true : null }, words)));
}

function readerRow(i, reader, info, rows) {
  const uid = "dpl-" + (++seq);
  const kind = select("dpl-r-kind:" + i, uid + "-k", KINDS, reader.kind || "");
  const box = h("div", { class: "dpl-reader", "data-reader": String(i) });
  const parts = h("div", { class: "dpl-reader-f" });
  const draw = () => {
    const k = kind.value;
    if (!FIELDS[k]) { fill(parts, h("p", { class: "small muted" }, "Choose what reads which version runs there: a row left unchosen is not saved.")); return; }
    fill(parts, FIELDS[k].map(([name, words]) => {
      const id = uid + "-" + name;
      let input;
      if (name === "machine") input = select("dpl-r-machine:" + i, id, (info.machines || []).map((m) => [m, m]), reader.machine);
      else if (name === "template") input = select("dpl-r-template:" + i, id, TEMPLATES.map((t) => [t, t]), reader.template);
      else input = text("dpl-r-" + SHORT[name] + ":" + i, id, reader[name]);
      input.dataset.name = name;
      return field(id, words, input);
    }), k === "ssh" && !(info.machines || []).length ? h("p", { class: "small muted" },
      "No machine reached over SSH is registered: add one in Settings, Machines (developer or IT).") : null,
    k === "ssh" ? h("p", { class: "small muted" }, "Only a developer or IT adds an SSH reader: it runs one fixed read-only command there.") : null);
  };
  kind.addEventListener("change", () => { reader = { kind: kind.value }; draw(); });
  const del = button("", { icon: "x", kind: "small", key: "dpl-r-del:" + i, aria: "Remove reader " + (i + 1) });
  del.addEventListener("click", () => { box.remove(); rows.splice(rows.indexOf(box), 1); });
  draw();
  fill(box, h("div", { class: "dpl-reader-top" }, field(uid + "-k", "Reader " + (i + 1), kind), del), parts);
  box.read = () => {
    if (!kind.value) return null;   // a row the person did not choose a reader for is left out
    const out = { kind: kind.value };
    parts.querySelectorAll("[data-name]").forEach((el) => { if (el.value.trim()) out[el.dataset.name] = el.value.trim(); });
    if (out.kind !== "ssh") ["machine", "template", "container", "unit", "path"].forEach((k) => delete out[k]);
    return out;
  };
  return box;
}

function values(form, rows) {
  const v = (key) => { const el = form.querySelector('[data-key="' + key + '"]'); return el ? el.value.trim() : ""; };
  // a cleared address is sent empty, so an edit removes it (the kernel takes "" as none, and a missing field as unchanged)
  const out = { name: v("dpl-name"), environment: v("dpl-env"), label: v("dpl-label"), url: v("dpl-url"),
    private: form.querySelector('[data-key="dpl-private"]').checked, branch: v("dpl-branch") || "main",
    every: v("dpl-every"), readers: rows.map((r) => r.read()).filter((r) => r) };
  if (v("dpl-status")) out.expect_status = Number(v("dpl-status"));
  if (v("dpl-ms")) out.max_ms = Number(v("dpl-ms"));
  if (v("dpl-max-behind")) out.max_behind = Number(v("dpl-max-behind"));
  return out;
}

/* The form in ``host``: ``preset`` is a followed deployment to edit, or a suggestion's fields (``fresh``). */
export function followForm(host, pid, info, preset, done) {
  const p = preset || {};
  const editing = !!preset && !p.fresh;
  const uid = "dplf-" + (++seq);
  const rows = [];
  const readersBox = h("div", { class: "dpl-readers" });
  const addReader = (r) => {
    if (rows.length >= 4) { say("A deployment has at most 4 readers.", "info"); return; }
    const row = readerRow(rows.length, r || {}, info, rows);
    rows.push(row);
    readersBox.appendChild(row);
  };
  const add = button("Add a reader", { icon: "plus", kind: "small", key: "dpl-r-add", aria: "Add a reader of which version runs" });
  add.addEventListener("click", () => addReader({}));
  const priv = h("input", { id: uid + "-p", type: "checkbox", "data-key": "dpl-private", checked: p.private ? true : null });
  const save = button(editing ? "Save changes" : "Follow it", { icon: "check", kind: "primary", key: "dpl-save", "data-control": "deploy_follow",
    aria: "Save the followed deployment, signed" });
  const cancel = button("Cancel", { kind: "small", key: "dpl-cancel" });
  const form = h("form", { class: "dpl-form", "data-key": "dpl-form", "data-control": "deploy_follow", "aria-label": "Follow a deployment" },
    h("h4", null, icon("server"), editing ? " Edit " + p.name : " Follow a deployment"),
    h("div", { class: "dpl-grid2" },
      field(uid + "-n", "Name (lower-case, such as web-prod)", text("dpl-name", uid + "-n", p.name, { placeholder: "web-prod" })),
      field(uid + "-e", "Environment", text("dpl-env", uid + "-e", p.environment, { list: uid + "-envs", placeholder: "production" })),
      field(uid + "-l", "Label (plain words, optional)", text("dpl-label", uid + "-l", p.label)),
      field(uid + "-u", "Address to check it is up (optional)", text("dpl-url", uid + "-u", p.url, { placeholder: "https://www.example.org/" })),
      field(uid + "-s", "Expected status", text("dpl-status", uid + "-s", p.expect_status || 200, { type: "number" })),
      field(uid + "-m", "Slowest answer (ms)", text("dpl-ms", uid + "-m", p.max_ms || 2000, { type: "number" }))),
    h("datalist", { id: uid + "-envs" }, ["production", "staging", "preview", "pages"].map((e) => h("option", { value: e }))),
    h("div", { class: "dpl-check" }, priv, h("label", { for: uid + "-p" }, "On a private network (read only from a machine there)")),
    h("p", { class: "small muted" }, "Readers say which version runs there. Rihmasto keeps no credentials: GitHub readers use your gh sign-in, SSH readers your SSH config."),
    readersBox, add,
    h("div", { class: "dpl-grid2" },
      field(uid + "-b", "Code line", text("dpl-branch", uid + "-b", p.branch || "main")),
      field(uid + "-x", "Fail when behind more than (0: never)", text("dpl-max-behind", uid + "-x", p.max_behind || 0, { type: "number" })),
      field(uid + "-v", "Read it every", select("dpl-every", uid + "-v", (info.every || ["15m"]).map((e) => [e, e === "off" ? "only when asked" : e]),
        p.every === null ? "off" : (p.every || "15m")))),
    h("div", { class: "btns" }, save, cancel));
  (p.readers || []).forEach((r) => addReader(r));   // no reader row until one is asked for: an address alone is enough
  if (editing) form.querySelector('[data-key="dpl-name"]').readOnly = true;
  cancel.addEventListener("click", () => fill(host));
  form.addEventListener("submit", (e) => e.preventDefault());
  save.addEventListener("click", () => act(form, async () => {
    if (!needPerson()) return;
    const out = await api("POST", "/api/projects/" + enc(pid) + "/deployments", Object.assign(values(form, rows), signed()));
    say((out.followed ? "Following " : "Changed ") + out.deployment.name + ": its check reads it "
      + (out.deployment.every ? "every " + out.deployment.every : "when asked") + ".", "good");
    fill(host);
    await done();
  }));
  fill(host, form);
  const first = form.querySelector(editing ? '[data-key="dpl-env"]' : '[data-key="dpl-name"]');
  if (first) first.focus();
  return form;
}
