/* Projects: folders no project claims (FR-PRT1-AC-4/5; kernel/unclaimed_folders.py, unclaimed_routes.py). The folders
   where work happened lately (a Claude Code or Cursor session, a repository beside a project's that changed) that no
   project has as its folder or a part, each with the project it likely belongs to and why, and its question: Add as a
   part of the guessed project, Another project…, Adopt as a new project, or Not a project (signed, never asked again).
   Platform-wide: one list for every project on this machine. Ask Rihma answers the same ("which folders belong to no
   project?"). An empty list says how folders come to appear here. */

import { S, h, fill, icon, chip, api, say, button, enc, needPerson, signed, AuthError } from "./core.js";
import { pick, datum } from "./words.js";

const SEEN = { claude_code: "a Claude Code session", cursor: "a Cursor session", next_to: "a repository beside a project's folder changed" };

function addPart(pid, title, path, done) {
  if (!needPerson()) return;
  api("POST", "/api/projects/" + enc(pid) + "/parts", Object.assign({ path }, signed()))
    .then(() => { say(path + " is now a part of " + title + ".", "good"); done(); })
    .catch((e) => { if (!(e instanceof AuthError)) say(e.message, "warning"); });
}

function another(f, done) {
  const list = (S.projects || []).filter((p) => p.id !== "_factory");
  const sel = h("select", { "aria-label": "The project it belongs to", "data-key": "unc-other:" + f.path },
    h("option", { value: "" }, pick("Choose the project…", "Project…")), list.map((p) => h("option", { value: p.id }, p.title)));
  sel.addEventListener("change", () => {
    const p = list.find((x) => x.id === sel.value);
    if (p) addPart(p.id, p.title, f.path, done);
  });
  return sel;
}

// New project's own option: An existing project, its folder filled (screens.js newProjectModal), never a query that
// could find a row's own Adopt button first
function adopt(path) {
  import("./screens.js").then((m) => m.newProjectModal({ start: "existing", folder: path }));
}

function dismiss(f, done) {
  if (!needPerson()) return;
  api("POST", "/api/folders/unclaimed/dismiss", Object.assign({ path: f.path, reason: "not a project" }, signed()))
    .then(() => { say(f.name + " is not asked about again.", "good"); done(); })
    .catch((e) => { if (!(e instanceof AuthError)) say(e.message, "warning"); });
}

function row(f, done) {
  const g = f.guess;
  const tools = h("div", { class: "btns" },
    g ? button(pick("Add as a part of " + g.title, "Part of " + g.title), { icon: "plus", kind: "small primary", key: "unc-part:" + f.path,
      "data-control": "unclaimed_folder", onclick: () => addPart(g.project, g.title, f.path, done) }) : null,
    another(f, done),
    button(pick("Adopt as a new project", "Adopt"), { icon: "folder", kind: "small", key: "unc-adopt:" + f.path, "data-control": "unclaimed_folder", onclick: () => adopt(f.path) }),
    button(pick("Not a project", "Not a project"), { icon: "x", kind: "small quiet", key: "unc-dismiss:" + f.path, "data-control": "unclaimed_dismiss", onclick: () => dismiss(f, done) }));
  return h("li", { class: "unc-row", "data-key": "unc:" + f.path },
    h("p", null, h("b", null, datum(f.name)), " ", h("span", { class: "muted small mono" }, f.path)),
    h("p", { class: "small" }, chip("neutral", "clock", (SEEN[f.seen] || f.seen) + (f.last_at ? ", " + new Date(f.last_at).toLocaleDateString() : "")),
      " ", g ? [pick("Likely ", "Likely "), h("b", null, datum(g.title)), ": " + g.basis + "."] : pick("No project looks like its owner.", "No guess.")),
    h("p", { class: "small" }, f.question), tools);
}

/* The card under Projects' strips; hidden while it is being read, and when nothing waits it says how folders appear. */
export function unclaimedCard() {
  const box = h("section", { class: "panel unc-box", "data-panel": "unclaimed", "data-control": "unclaimed_folder", "aria-labelledby": "unc-h" },
    h("p", { class: "muted small" }, pick("Reading which folders belong to no project…", "Reading…")));
  const paint = () => api("GET", "/api/folders/unclaimed").then((d) => {
    const head = h("h2", { class: "label-h", id: "unc-h" }, icon("folder"), " " + pick("Folders no project claims", "Unclaimed folders"));
    fill(box, head, h("p", { class: "small" + (d.folders.length ? "" : " muted") }, d.said, " ",
      h("span", { class: "muted" }, pick("For every project on this machine.", "Platform-wide."))),
    d.folders.length ? h("ol", { class: "plain unc-list" }, d.folders.map((f) => row(f, paint)))
      : h("p", { class: "small muted", "data-key": "unc-how" }, d.how));
  }).catch((e) => { if (!(e instanceof AuthError)) fill(box, h("p", { class: "nm-box" }, icon("alert"), " " + pick("The folders could not be read: ", "Not read: ") + e.message + ". Nothing here means none.")); });
  paint();
  return box;
}
