/* Linking the board a project keeps outside git (FR-XBD1-AC-1; kernel/board_link.py): the dialog behind "Link it" and
   "Change" on the External board panel (data-control xb_link).

   Its kind (GitHub issues or a GitHub project through gh's own sign-in, GitHub's API, Jira, Linear with a token, a
   board only your coding agent reaches, or an export you import), its address (pre-filled from the board the scan
   found named in a skill or document), the NAME of the environment variable holding its token (never the value:
   whether it is set on this computer is said), its direction (pull, push or both) and its status map (the board's
   own word -> Backlog, In progress, Review, Done). The map is this project's own, or every project's default with
   "Use for every project". Saving is a signed PUT; Unlink keeps what was read. Classes only. */

import { h, api, enc, say, signed, needPerson, button, openModal, closeModal } from "./core.js";

const COLS = ["backlog", "in_progress", "review", "done"];
const TOKEN = ["github_api", "jira", "linear"];

export function mapText(map) { return Object.entries(map || {}).map(([w, c]) => w + " = " + c).join("\n"); }

export function mapOf(text) {
  const out = {};
  String(text || "").split("\n").map((l) => l.trim()).filter(Boolean).forEach((l) => {
    const [w, c] = l.split(/\s*[=:>]+\s*/);
    if (w && c) out[w.trim()] = c.trim().toLowerCase().replace(/\s+/g, "_");
  });
  return out;
}

async function put(pid, body, words, again) {
  if (!needPerson()) return;
  try {
    await api("PUT", "/api/projects/" + enc(pid) + "/board/link", Object.assign(body, signed()));
    closeModal();
    say(words, "good");
    again();
  } catch (e) { say("Not saved: " + e.message, "warning"); }
}

export function unlink(pid, again) { return put(pid, { unlink: true }, "The board is unlinked; what was read stays as it was read.", again); }

/* The link dialog for ``link`` (GET /board/link); ``again`` repaints the panel after a save. */
export function linkDialog(pid, link, again) {
  const sug = link.suggested || {};
  const kind = h("select", { "aria-label": "Kind of board", "data-key": "xb-link:kind" },
    Object.entries(link.kinds).map(([k, said]) => h("option", { value: k, selected: (link.kind || sug.kind || "agent") === k || null }, said)));
  const address = h("input", { type: "text", "aria-label": "Its address", "data-key": "xb-link:address", value: link.address || sug.address || "",
    placeholder: "https://github.com/org/repo, a Jira or Linear project, or the board's URL" });
  const token = h("input", { type: "text", "aria-label": "Token's environment variable", "data-key": "xb-link:token", value: link.token_env || "",
    placeholder: "JIRA_TOKEN (its name, never the token)" });
  const tokenSaid = h("p", { class: "muted small" });
  const direction = h("select", { "aria-label": "Direction", "data-key": "xb-link:direction" },
    link.directions.map((d) => h("option", { value: d, selected: (link.direction || "both") === d || null }, { pull: "Pull: read only", push: "Push: write ours to it", both: "Both ways" }[d])));
  const map = h("textarea", { rows: "5", "aria-label": "Status map", "data-key": "xb-link:map", placeholder: "In Progress = in_progress\nQA = review\nShipped = done" }, mapText(link.own_map));
  const showToken = () => {
    const needs = TOKEN.includes(kind.value);
    token.closest("label").hidden = !needs;
    tokenSaid.textContent = !needs ? "" : link.token && link.token.name ? link.token.name + (link.token.set ? " is set on this computer" : " is not set on this computer: the board cannot be read until it is") + " (" + link.token.from + ")."
      : "Name the environment variable that holds its token; Rihmasto reads it at call time and never keeps it.";
  };
  kind.addEventListener("change", showToken);
  const form = h("form", { class: "xb-form" },
    sug.address && !link.linked ? h("p", { class: "note small" }, "Found named in the project: " + sug.address + " (" + sug.said + ").") : null,
    h("label", { class: "small" }, "Kind ", kind), h("label", { class: "small" }, "Address ", address),
    h("label", { class: "small" }, "Token's environment variable ", token), tokenSaid,
    h("label", { class: "small" }, "Direction ", direction),
    h("label", { class: "small" }, "Status map: the board's word = " + COLS.join(", "), map),
    h("p", { class: "muted small" }, "The link is this project's only. The map now in use: " + link.status_map_scope + "."),
    h("div", { class: "btns" }, button("Save the link", { kind: "primary", type: "submit", key: "xb-link:save", control: "xb_link" }),
      button("Use this map for every project", { kind: "quiet", key: "xb-link:platform", control: "xb_link",
        onclick: (e) => { e.preventDefault(); put(pid, { scope: "platform", status_map: mapOf(map.value) }, "Status map saved for every project (platform-wide).", again); } }),
      link.linked ? button("Unlink", { kind: "quiet", key: "xb-link:unlink", control: "xb_link", onclick: (e) => { e.preventDefault(); unlink(pid, again); } }) : null));
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    put(pid, { kind: kind.value, address: address.value, token_env: TOKEN.includes(kind.value) ? token.value : "", direction: direction.value, status_map: mapOf(map.value) },
      "The board is linked for this project.", again);
  });
  openModal(link.linked ? "Change the board's link" : "Link the external board", form, { icon: "link" });
  showToken();
}
